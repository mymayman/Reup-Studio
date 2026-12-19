"""Tải từng luồng vào thư mục tạm, xác minh MP4 rồi mới lưu và ghi lịch sử."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
import hashlib
from io import BytesIO
import os
from pathlib import Path
import re
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
import unicodedata

from requests.exceptions import RequestException

from database import Database
from engine import FF
from net_safety import Cancelled, NetworkError, request
from source_models import MAX_BYTES, DownloadResult, Progress, Quality, VideoInfo

MAX_SECONDS = 30 * 60
FFMPEG_SECONDS = 120
TOO_LARGE = "Tổng dung lượng video và âm thanh vượt giới hạn 1 GiB."
INVALID_MEDIA = "Tệp không phải MP4 hợp lệ, thiếu dữ liệu hoặc không có hình ảnh."
_PARENTS = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"stsd", b"moof", b"traf"}
_ENCRYPTED = {b"pssh", b"encv", b"enca", b"senc"}


class _Rejected(Exception):
    """Lỗi đã có thông báo an toàn để hiển thị và ghi vào SQLite."""


def _inspect(stream, size, *, partial=False, check=None):
    """Chỉ đọc tiêu đề hộp ISO BMFF, bỏ qua dữ liệu nén trong mdat."""
    found = set()
    count = 0

    def scan(offset, end, depth):
        nonlocal count
        if depth > 8:
            raise _Rejected(INVALID_MEDIA)
        while offset < end:
            count += 1
            if count > 100_000:
                raise _Rejected(INVALID_MEDIA)
            if check and count % 256 == 0:
                check()
            stream.seek(offset)
            header = stream.read(8)
            length = int.from_bytes(header[:4], "big")
            kind = header[4:]
            minimum = 8
            if length == 1:
                length = int.from_bytes(stream.read(8), "big")
                minimum = 16
            elif length == 0:
                length = end - offset
            stop = offset + length
            if length < minimum or end - offset < minimum or (stop > end and not partial):
                raise _Rejected(INVALID_MEDIA)
            if kind in _ENCRYPTED:
                return True
            if not depth and kind in (b"moov", b"mdat") and length > minimum:
                found.add(kind)
            if kind in _PARENTS:
                # stsd có thêm phiên bản, cờ và số lượng mẫu trước hộp encv/enca.
                start = offset + minimum + (8 if kind == b"stsd" else 0)
                if scan(start, min(stop, end), depth + 1):
                    return True
            offset = stop
        return False

    encrypted = scan(0, size, 0)
    if not partial and not encrypted and len(found) != 2:
        raise _Rejected(INVALID_MEDIA)
    return encrypted


def contains_drm(prefix: bytes, *, complete=False) -> bool:
    """Cho phép dừng giữa một hộp chỉ khi máy chủ còn dữ liệu ngoài phần xem trước."""
    try:
        return _inspect(BytesIO(prefix), len(prefix), partial=not complete)
    except _Rejected:
        if complete:
            raise ValueError(INVALID_MEDIA) from None
        return False


def _check_container(path: Path, check):
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise _Rejected(TOO_LARGE)
    with path.open("rb") as stream:
        head = stream.read(12)
        brands = (b"iso", b"mp4", b"avc1", b"dash", b"m4v ", b"m4a ", b"cmfc", b"cmfs")
        if head[4:8] != b"ftyp" or not head[8:12].lower().startswith(brands):
            raise _Rejected(INVALID_MEDIA)
        if _inspect(stream, size, check=check):
            raise _Rejected("Không tải video có DRM hoặc luồng được mã hóa.")


def _local_input(path: Path) -> list[str]:
    # Không tự nhận dạng playlist và không cho phép tham chiếu tới tệp khác.
    return ["-threads", "1", "-max_pixels", "16777216",
            "-protocol_whitelist", "file", "-format_whitelist", "mov",
            "-f", "mov", "-enable_drefs", "0", "-use_absolute_path", "0", "-i", str(path)]


def _publish(staged: Path, folder: Path, title: str) -> Path:
    name = unicodedata.normalize("NFC", title)
    name = "".join(c for c in name if not unicodedata.category(c).startswith("C"))
    name = re.sub(r'[<>:"/\\|?*]+', " ", name)
    name = " ".join(name.split())[:90].strip(" .") or "Video"
    if re.fullmatch(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]",
                    name.split(".")[0].rstrip(), re.IGNORECASE):
        name = "_" + name
    for number in range(1, 10001):
        suffix = "" if number == 1 else f" ({number})"
        target = folder / f"{name}{suffix}.mp4"
        try:
            # rename trên Windows và hardlink trên POSIX đều từ chối đích có sẵn.
            if os.name == "nt":
                staged.rename(target)
            else:
                target.hardlink_to(staged)
            return target
        except FileExistsError:
            continue
    raise _Rejected("Không tìm được tên tệp trống trong thư mục tải.")


class _Transfer:
    """Dùng chung hạn mức cho cả luồng hình và luồng tiếng của một video."""

    def __init__(self, quality, cancel, progress):
        self.quality = quality
        self.cancel = cancel
        self.progress = progress
        self.started = monotonic()
        self.received = 0
        self.total = quality.size
        self.last_update = None

    def check(self):
        if self.cancel.is_set():
            raise Cancelled()
        if monotonic() - self.started >= MAX_SECONDS:
            raise _Rejected("Đã quá thời gian tải 30 phút.")

    def notify(self, force=False):
        now = monotonic()
        if not force and self.last_update is not None and now - self.last_update < 0.2:
            return
        self.last_update = now
        speed = self.received / max(now - self.started, 0.001)
        total = self.total if self.total and self.total >= self.received else None
        eta = (total - self.received) / speed if total and speed else None
        self.progress(Progress(self.received, total, speed, eta))

    def fetch(self, url: str, path: Path, last: bool):
        self.check()
        before = self.received
        with request(url, headers=self.quality.headers, cancel=self.cancel) as response:
            if response.status_code != 200:
                raise _Rejected(f"Máy chủ không gửi toàn bộ tệp (HTTP {response.status_code}).")
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise _Rejected("Không hỗ trợ luồng tải đã nén.")
            length = response.headers.get("Content-Length")
            expected = None
            if length is not None:
                if not re.fullmatch(r"[0-9]{1,20}", length.strip()):
                    raise _Rejected("Máy chủ báo kích thước tệp không hợp lệ.")
                expected = int(length)
                if before + expected > MAX_BYTES:
                    raise _Rejected(TOO_LARGE)
                if last:
                    self.total = before + expected
            prefix = bytearray()
            with path.open("xb") as output:
                for chunk in response.iter_content(chunk_size=65536):
                    self.check()
                    self.received += len(chunk)
                    if self.received > MAX_BYTES:
                        raise _Rejected(TOO_LARGE)
                    if expected is not None and self.received - before > expected:
                        raise _Rejected(INVALID_MEDIA)
                    if len(prefix) < 8:
                        prefix.extend(chunk[:8 - len(prefix)])
                        if len(prefix) == 8 and prefix[4:] != b"ftyp":
                            raise _Rejected(INVALID_MEDIA)
                    output.write(chunk)
                    self.notify()
                    self.check()
            if expected is not None and self.received - before != expected:
                raise _Rejected("Tải bị gián đoạn. Tệp nhận được không đủ dữ liệu.")
        self.notify(force=True)
        self.check()
        _check_container(path, self.check)

    def ffmpeg(self, args: list[str]):
        self.check()
        deadline = monotonic() + FFMPEG_SECONDS
        command = [FF, "-nostdin", "-n", "-v", "error", "-xerror", "-abort_on",
                   "empty_output_stream", "-max_alloc", "67108864", *args]
        with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
            try:
                while process.poll() is None:
                    self.check()
                    if monotonic() >= deadline:
                        raise _Rejected("Quá thời gian kiểm tra hoặc ghép video.")
                    self.cancel.wait(0.1)
            finally:
                if process.poll() is None:
                    process.kill()
            if process.returncode:
                raise _Rejected(INVALID_MEDIA)

    def media(self, temp: Path) -> Path:
        if self.total and self.total > MAX_BYTES:
            raise _Rejected(TOO_LARGE)
        video = temp / "video.mp4"
        audio_url = self.quality.audio_url
        self.fetch(self.quality.url, video, last=not audio_url)
        if audio_url:
            audio = temp / "audio.m4a"
            self.fetch(audio_url, audio, last=True)
            merged = temp / "merged.mp4"
            self.ffmpeg([*_local_input(video), *_local_input(audio), "-map", "0:V:0",
                         "-map", "1:a:0", "-map_metadata", "-1", "-map_chapters", "-1",
                         "-c", "copy", str(merged)])
            _check_container(merged, self.check)
            video = merged
        # Giải mã một khung hình thật. Quét các gói còn lại mà không mã hóa lại.
        self.ffmpeg([*_local_input(video), "-map", "0:V:0", "-frames:v", "1", "-f", "null", "-",
                     "-map", "0:V:0", "-map", "0:a:0" if audio_url else "0:a:0?",
                     "-c", "copy", "-f", "null", "-"])
        return video

    def digest(self, path: Path) -> str:
        sha = hashlib.sha256()
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                self.check()
                sha.update(chunk)
        return sha.hexdigest()


def download(db: Database, info: VideoInfo, quality: Quality, folder: Path, cancel: Event,
             progress: Callable[[Progress], None]) -> DownloadResult:
    """Chạy trên luồng nền, chỉ ghi lịch sử khi đã biết kết quả cuối cùng."""
    created = datetime.now().astimezone().isoformat()
    job = _Transfer(quality, cancel, progress)
    size = None
    try:
        job.check()
        folder = Path(folder).resolve()
        folder.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=folder) as tmp:
            staged = job.media(Path(tmp))
            digest = job.digest(staged)
            size = staged.stat().st_size
            previous = db.find_download(file_hash=digest)
            old = Path(previous["file_path"]) if previous and previous["file_path"] else None
            if old and old.is_file() and old.stat().st_size == size and job.digest(old) == digest:
                result = DownloadResult("duplicate", old, "Video trùng nội dung. Đã giữ tệp cũ.", digest)
            else:
                job.check()
                path = _publish(staged, folder, info.title)
                result = DownloadResult("success", path, file_hash=digest)
    except Cancelled:
        result = DownloadResult("cancelled", message="Đã hủy tải video.")
    except _Rejected as exc:
        result = DownloadResult("failed", message=str(exc))
    except (NetworkError, RequestException):
        result = DownloadResult("failed", message="Mất kết nối hoặc nguồn không cho phép tải video.")
    except sqlite3.Error:
        result = DownloadResult("failed", message="Không kiểm tra được lịch sử tải trong SQLite.")
    except (OSError, ValueError):
        result = DownloadResult("failed", message="Không thể xử lý tệp. Kiểm tra quyền ghi và dung lượng đĩa.")

    try:
        db.log_download(
            source_url=info.source_url, platform=info.platform, source_video_id=info.source_video_id,
            title=info.title, author=info.author, duration=info.duration, resolution=quality.label,
            file_path=str(result.path or ""), file_size=size if result.path else None,
            file_hash=result.file_hash, status=result.status, error_message=result.message,
            created_at=created,
        )
    except (sqlite3.Error, OSError, ValueError):
        message = result.message or "Đã lưu MP4."
        result = replace(result, message=f"{message} Không ghi được lịch sử tải.")
    return result
