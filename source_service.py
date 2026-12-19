"""Phân tích một liên kết công khai, không ghi metadata hoặc media lên đĩa."""
from io import BytesIO
import math
from pathlib import PurePosixPath
import re
import subprocess
from threading import Event
from time import monotonic
from urllib.parse import parse_qs, unquote, urlsplit

from PIL import Image

from downloader import contains_drm
from engine import FF
from net_safety import Cancelled, NetworkError, public_url, request, validate_url
from source_models import MAX_BYTES, Quality, VideoInfo, public_text
from yt_adapter import SourceError, extract, read_limited


DIRECT = "MP4 trực tiếp"
PLATFORMS = {
    "YouTube": (("youtube.com", "youtube-nocookie.com", "youtu.be"), "Youtube"),
    "TikTok": (("tiktok.com",), "TikTok"),
    "Bilibili": (("bilibili.com", "b23.tv"), "BiliBili"),
    "Douyin": (("douyin.com",), "Douyin"),
    "Kuaishou": (("kuaishou.com", "gifshow.com"), None),
    "Xiaohongshu": (("xiaohongshu.com", "xhslink.com"), "XiaoHongShu"),
}
_SHORT = {"b23.tv", "www.b23.tv", "xhslink.com", "www.xhslink.com",
          "v.douyin.com", "vm.tiktok.com", "vt.tiktok.com"}
_PREVIEW_BYTES = 1024 * 1024


def identify_platform(url):
    parts = urlsplit(validate_url(url))
    if parts.path.lower().endswith(".mp4"):
        return DIRECT
    for name, (domains, _) in PLATFORMS.items():
        if any(parts.hostname == d or parts.hostname.endswith("." + d) for d in domains):
            return name
    return DIRECT


def _number(value):
    if type(value) in (int, float) and 0 < value < 2**63 and math.isfinite(value):
        return value
    return None


def _text(value, fallback=""):
    text = " ".join(str(value or "").replace("\0", "").split())
    return public_text(text)[:200] or fallback


def _png(data):
    """Giải mã ảnh nhỏ trong worker. Tk chỉ nhận PNG đã thu gọn."""
    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > 8_000_000:
                return None
            image.thumbnail((196, 110))
            buf = BytesIO()
            image.convert("RGB").save(buf, format="PNG")
            return buf.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def _thumbnail(url, cancel, deadline):
    if not url or monotonic() >= deadline:
        return None
    try:
        with request(url, cancel=cancel, timeout=5) as response:
            if response.status_code == 200:
                return _png(read_limited(response, 2 * 1024 * 1024, cancel, deadline))
    except (NetworkError, SourceError, OSError):
        pass
    return None


def _preview(data):
    # Giới hạn FFmpeg ở dữ liệu trong pipe. Không chuyển URL cho FFmpeg.
    args = [FF, "-nostdin", "-hide_banner", "-protocol_whitelist", "pipe",
            "-f", "mov", "-enable_drefs", "0", "-use_absolute_path", "0",
            "-threads", "1", "-max_pixels", "16777216", "-i", "pipe:0", "-map", "0:V:0",
            "-frames:v", "1", "-vf", "scale=196:110:force_original_aspect_ratio=decrease",
            "-threads", "1", "-c:v", "png", "-f", "image2pipe", "pipe:1"]
    try:
        probe = subprocess.run(args, input=data, capture_output=True, timeout=6,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return None, None, None
    log = probe.stderr.decode("utf-8", "replace")
    dimensions = re.search(r"^  Stream #0:[^\r\n]*?Video:[^\r\n]*?\b(\d{2,5})x(\d{2,5})\b", log, re.M)
    duration = re.search(r"^  Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", log, re.M)
    seconds = None
    if duration:
        hours, minutes, secs = duration.groups()
        seconds = int(hours) * 3600 + int(minutes) * 60 + float(secs)
    label = " × ".join(dimensions.groups()) if dimensions else None
    return label, seconds, _png(probe.stdout)


def _direct(url, cancel, deadline):
    with request(url, headers={"Range": f"bytes=0-{_PREVIEW_BYTES - 1}"}, cancel=cancel) as response:
        if response.status_code not in (200, 206):
            raise SourceError(f"Máy chủ trả về HTTP {response.status_code}. Hãy kiểm tra quyền truy cập.")
        if response.status_code == 206:
            total = response.headers.get("Content-Range", "").partition("/")[2]
        else:
            total = response.headers.get("Content-Length", "")
        size = int(total) if total.isdecimal() and len(total) < 20 else None
        if size and size > MAX_BYTES:
            raise SourceError("Video vượt quá giới hạn 1 GiB.")
        prefix = read_limited(response, _PREVIEW_BYTES, cancel, deadline, prefix=True)
    if len(prefix) < 16 or prefix[4:8] != b"ftyp":
        raise SourceError("Liên kết không trả về MP4 trực tiếp. Hãy chọn một URL video được hỗ trợ.")
    complete = size == len(prefix) or (response.status_code == 200 and len(prefix) < _PREVIEW_BYTES)
    if complete and size is not None and len(prefix) != size:
        raise SourceError("Máy chủ trả về tệp MP4 không đầy đủ.")
    try:
        encrypted = contains_drm(prefix, complete=complete)
    except ValueError as exc:
        raise SourceError(str(exc)) from None
    if encrypted:
        raise SourceError("Không tải video chứa dấu hiệu mã hóa hoặc DRM.")
    label, duration, thumb = _preview(prefix)
    if complete and not label:
        raise SourceError("Tệp MP4 không có luồng hình ảnh hợp lệ.")
    safe = public_url(url)
    title = PurePosixPath(unquote(urlsplit(safe).path)).stem
    return VideoInfo(safe, DIRECT, _text(title, "Video MP4"),
                     (Quality(label or "Bản gốc MP4", url, size),), duration=duration, thumbnail=thumb)


def _formats(info):
    usable = []
    for item in info.get("formats") or [info]:
        if (not isinstance(item, dict) or item.get("has_drm") or item.get("is_drm")
                or item.get("fragments")):
            continue
        if item.get("protocol") not in (None, "https", "http") or item.get("manifest_url"):
            continue
        try:
            url = validate_url(item.get("url"))
        except NetworkError:
            continue
        if urlsplit(url).path.lower().endswith((".m3u8", ".m3u", ".mpd", ".ism")):
            continue
        ext = item.get("ext") or PurePosixPath(urlsplit(url).path).suffix.lstrip(".").lower()
        if ext in ("mp4", "m4a"):
            usable.append(dict(item, ext=ext))
    audio = max((f for f in usable if f.get("vcodec") == "none" and f.get("acodec") != "none"),
                key=lambda f: _number(f.get("abr")) or 0, default=None)
    choices = {}
    for video in usable:
        if video.get("vcodec") == "none" or video.get("ext") != "mp4":
            continue
        separate = audio if video.get("acodec") == "none" else None
        silent = video.get("acodec") == "none" and not separate
        height = _number(video.get("height"))
        label = f"{int(height)}p" if height else "Bản gốc MP4"
        if silent:
            label += " · không tiếng"
        size = _number(video.get("filesize")) or _number(video.get("filesize_approx"))
        if size and size > MAX_BYTES:
            continue
        if separate:
            audio_size = _number(separate.get("filesize")) or _number(separate.get("filesize_approx"))
            if audio_size and audio_size > MAX_BYTES:
                continue
            size = (size + audio_size) if size and audio_size else None
        if size and size > MAX_BYTES:
            continue
        headers = dict(info.get("http_headers") or {})
        headers.update(video.get("http_headers") or {})
        headers = {k: v for k, v in headers.items() if k.lower() in ("user-agent", "referer", "origin")}
        choice = Quality(label, video["url"], int(size) if size else None,
                         separate["url"] if separate else "", headers)
        # Ưu tiên MP4 có sẵn âm thanh ở cùng độ phân giải.
        score = (not separate, _number(video.get("tbr")) or 0)
        if label not in choices or score > choices[label][0]:
            priority = (silent, height not in (720, 1080), height != 720, -(height or 0))
            choices[label] = score, priority, choice
    return tuple(row[2] for row in sorted(choices.values(), key=lambda row: row[1]))


def _platform(url, name, cancel, deadline):
    key = PLATFORMS[name][1]
    if not key:
        raise SourceError(f"Chưa có trình trích xuất {name} trong bản yt-dlp này. "
                          "Hãy dùng URL MP4 trực tiếp nếu được phép.")
    parts = urlsplit(url)
    if parts.hostname in _SHORT or (name == "TikTok" and parts.path.startswith("/t/")):
        with request(url, cancel=cancel) as response:
            url = response.url
        if identify_platform(url) != name:
            raise SourceError("Liên kết rút gọn chuyển sang nền tảng khác.")
        parts = urlsplit(url)
    if name == "YouTube" and ("list" in parse_qs(parts.query) or parts.path.startswith("/playlist")):
        raise SourceError("Chỉ nhập một video. Hãy bỏ danh sách phát khỏi liên kết.")
    raw = extract(url, key, cancel, deadline)
    if not isinstance(raw, dict) or raw.get("_type", "video") != "video" or raw.get("entries"):
        raise SourceError("Chỉ nhận một video cụ thể, không nhận danh sách hoặc kênh.")
    if raw.get("is_live") or raw.get("live_status") in ("is_live", "is_upcoming", "post_live"):
        raise SourceError("Không hỗ trợ video đang hoặc sắp phát trực tiếp.")
    age_limit = raw.get("age_limit") or 0
    if (raw.get("has_drm") or raw.get("availability") not in (None, "public", "unlisted")
            or raw.get("is_drm") or not str(age_limit).isdecimal() or int(age_limit) >= 18):
        raise SourceError("Video có DRM hoặc bị hạn chế truy cập. Hãy chọn video công khai khác.")
    choices = _formats(raw)
    if not choices:
        raise SourceError(f"{name} không cung cấp luồng MP4 trực tiếp phù hợp trong giới hạn 1 GiB. "
                          "Không tải nội dung có DRM hoặc yêu cầu đăng nhập.")
    identifier = str(raw.get("id") or "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", identifier):
        identifier = ""
    return VideoInfo(public_url(url), name, _text(raw.get("title"), "Video " + name), choices,
                     identifier, _text(raw.get("uploader") or raw.get("creator") or raw.get("channel")),
                     _number(raw.get("duration")), _thumbnail(raw.get("thumbnail"), cancel, deadline))


def analyze(url, cancel=None):
    """Chỉ gọi trong worker. URL có tham số tạm không dùng làm thông tin nguồn lưu lâu dài."""
    cancel = cancel or Event()
    if cancel.is_set():
        raise Cancelled()
    url = validate_url(url.strip())
    name = identify_platform(url)
    deadline = monotonic() + 45
    result = (_direct(url, cancel, deadline) if name == DIRECT
              else _platform(url, name, cancel, deadline))
    if cancel.is_set():
        raise Cancelled()
    return result
