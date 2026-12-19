"""Không truy cập mạng. Ghép, đọc và đối chiếu tệp MP4 thật trong thư mục tạm."""

import hashlib
from io import BytesIO
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import imageio_ffmpeg
import requests

from database import Database
from downloader import contains_drm, download
from engine import FF
from net_safety import NetworkError
from source_models import Quality, VideoInfo


def response(content, *, status=200, chunked=False):
    result = requests.Response()
    result.status_code = status
    result.raw = BytesIO(content)
    if chunked:
        result.headers["Transfer-Encoding"] = "chunked"
    else:
        result.headers["Content-Length"] = str(len(content))
    return result


def box(kind, data):
    return (8 + len(data)).to_bytes(4, "big") + kind + data


class DownloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            video = Path(tmp) / "Video mẫu.mp4"
            audio = Path(tmp) / "Âm thanh.m4a"
            args = [FF, "-nostdin", "-v", "error", "-n", "-f", "lavfi", "-i"]
            subprocess.run([*args, "testsrc2=s=320x180:d=1", "-threads", "1", "-c:v", "libx264",
                            "-movflags", "+faststart", str(video)], check=True)
            subprocess.run([*args, "sine=d=1", "-c:a", "aac", str(audio)], check=True)
            cls.video, cls.audio = video.read_bytes(), audio.read_bytes()

    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.folder = root / "Tải xuống"
        self.db = Database(root / "Dữ liệu.db")
        self.cancel = Event()
        self.events = []
        self.title = "Buổi sáng ở Đà Nẵng"
        self.url = "https://example.com/video.mp4"

    def fetch(self, *responses, progress=None, size=None, separate=False):
        quality = Quality("180p", self.url + "?sig=PRIVATE", size=size,
                          audio_url="https://example.com/audio.m4a" if separate else "")
        info = VideoInfo(self.url, "MP4", self.title, (quality,), "v1", "Mỹ", 1.0)
        with patch("downloader.request", side_effect=responses):
            return download(self.db, info, quality, self.folder, self.cancel, progress or self.events.append)

    def test_mp4_checksum_progress_and_history(self):
        result = self.fetch(response(self.video))
        self.assertEqual(result.status, "success", result.message)
        self.assertEqual(result.path.name, self.title + ".mp4")
        self.assertEqual(result.path.read_bytes(), self.video)
        self.assertEqual(result.file_hash, hashlib.sha256(self.video).hexdigest())
        event = self.events[-1]
        self.assertEqual((event.received, event.total, event.eta), (len(self.video), len(self.video), 0))
        self.assertGreater(event.speed, 0)
        row, = self.db.download_history()
        self.assertEqual(row["source_url"], self.url)
        self.assertEqual((row["title"], row["author"], row["source_video_id"]), (self.title, "Mỹ", "v1"))
        self.assertEqual((row["status"], row["file_hash"]), ("success", result.file_hash))
        self.assertEqual((row["file_path"], row["file_size"]), (str(result.path), len(self.video)))
        self.assertLessEqual(row["created_at"], row["completed_at"])
        self.assertNotIn("PRIVATE", repr(row))

    def test_real_mux_of_separate_mp4_and_m4a(self):
        result = self.fetch(response(self.video), response(self.audio), separate=True)
        self.assertEqual(result.status, "success", result.message)
        self.assertEqual(self.events[-1].received, len(self.video) + len(self.audio))
        self.assertEqual(self.events[-1].total, self.events[-1].received)
        self.assertEqual(result.file_hash, hashlib.sha256(result.path.read_bytes()).hexdigest())
        self.assertEqual(list(self.folder.iterdir()), [result.path])
        stream = imageio_ffmpeg.read_frames(str(result.path))
        try:
            metadata = next(stream)
            self.assertEqual((metadata["size"], metadata["audio_codec"]), ((320, 180), "aac"))
        finally:
            stream.close()

    def test_duplicate_checks_disk_and_preserves_existing_files(self):
        first = self.fetch(response(self.video))
        self.url = "https://example.com/second.mp4"
        same = self.fetch(response(self.video))
        self.assertEqual((same.status, same.path), ("duplicate", first.path))
        self.assertEqual(self.db.download_history()[0]["status"], "duplicate")
        self.assertEqual(list(self.folder.iterdir()), [first.path])
        moved = self.folder / "Đã di chuyển.mp4"
        first.path.rename(moved)
        new = self.fetch(response(self.video))
        self.assertEqual(new.status, "success")
        self.assertEqual(moved.read_bytes(), self.video)

    def test_windows_names_and_unknown_length(self):
        self.title = "../CON.txt:*?<>|. "
        self.folder.mkdir()
        old = self.folder / "_CON.txt.mp4"
        old.write_bytes(b"existing")
        result = self.fetch(response(self.video, chunked=True))
        self.assertEqual(result.status, "success", result.message)
        self.assertEqual(result.path, self.folder / "_CON.txt (2).mp4")
        self.assertEqual(old.read_bytes(), b"existing")
        self.assertIsNone(self.events[0].total)
        self.assertIsNone(self.events[0].eta)

    def test_rejects_playlists_corrupt_audio_only_and_short_downloads(self):
        short = response(self.video)
        short.headers["Content-Length"] = str(len(self.video) + 1)
        # mdat có độ dài 0 nghĩa là kéo đến cuối tệp. Cần quét gói bằng FFmpeg
        # để phát hiện phần bị cắt khi cả HTTP và hộp MP4 đều không báo độ dài.
        truncated = bytearray(self.video[:-10])
        pos = truncated.index(b"mdat")
        truncated[pos - 4:pos] = bytes(4)
        for data in (response(b"#EXTM3U\nhttp://localhost/"), response(b"<html>502</html>"),
                     response(self.audio), response(self.video[:-10], chunked=True),
                     response(truncated, chunked=True), short):
            with self.subTest(length=data.headers.get("Content-Length")):
                result = self.fetch(data)
                self.assertEqual(result.status, "failed")
                self.assertEqual(list(self.folder.iterdir()), [])
                self.assertEqual(self.db.download_history()[0]["file_path"], "")

    def test_drm_boxes_after_payload_and_in_partial_metadata(self):
        prefix = box(b"ftyp", b"isom" + bytes(4)) + box(b"mdat", b"pssh encv enca senc")
        self.assertFalse(contains_drm(prefix))
        self.assertFalse(contains_drm(prefix[:-1]))
        for kind in (b"encv", b"enca"):
            stsd = box(b"stsd", bytes(8) + box(kind, bytes(32)))
            encrypted = prefix + box(b"moov", box(b"trak", stsd))
            self.assertTrue(contains_drm(encrypted[:-1]))
            with patch("downloader.subprocess.Popen") as launch:
                result = self.fetch(response(encrypted))
                launch.assert_not_called()
            self.assertEqual(result.status, "failed")
            self.assertIn("DRM", result.message)
            self.assertEqual(list(self.folder.iterdir()), [])
        self.assertTrue(contains_drm(prefix + box(b"moov", box(b"pssh", bytes(24)))))

    def test_download_limits_across_streams(self):
        with patch("downloader.MAX_BYTES", len(self.video)):
            for job in (
                lambda: self.fetch(size=len(self.video) + 1),
                lambda: self.fetch(response(self.video + b"x")),
                lambda: self.fetch(response(self.video + b"x", chunked=True)),
                lambda: self.fetch(response(self.video), response(self.audio, chunked=True), separate=True),
            ):
                self.assertEqual(job().status, "failed")
                self.assertEqual(list(self.folder.iterdir()), [])

    def test_cancel_before_request_and_while_receiving(self):
        self.cancel.set()
        self.assertEqual(self.fetch().status, "cancelled")
        self.cancel.clear()
        result = self.fetch(response(self.video), progress=lambda event: self.cancel.set())
        self.assertEqual(result.status, "cancelled")
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertEqual([row["status"] for row in self.db.download_history()], ["cancelled"] * 2)

    def test_time_limit_stops_unknown_length_transfer(self):
        with patch("downloader.monotonic", return_value=0) as clock:
            def wait_too_long(event):
                clock.return_value = 2000

            result = self.fetch(response(self.video, chunked=True), progress=wait_too_long)
        self.assertEqual(result.status, "failed")
        self.assertIn("thời gian", result.message)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_cancellation_stops_local_ffmpeg(self):
        with patch("downloader.subprocess.Popen") as launch:
            process = launch.return_value.__enter__.return_value
            process.poll.return_value = None
            launch.side_effect = lambda *args, **kwargs: self.cancel.set() or launch.return_value
            result = self.fetch(response(self.video))
            process.kill.assert_called_once()
            command = launch.call_args.args[0]
        self.assertNotIn("https://", str(command))
        self.assertEqual(command[command.index("-protocol_whitelist") + 1], "file")
        self.assertEqual(result.status, "cancelled")
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_http_and_network_errors_hide_private_urls(self):
        for error in (NetworkError("https://example.com/?sig=PRIVATE"), response(b"", status=403),
                      response(self.video, status=206), requests.ConnectionError("PRIVATE")):
            result = self.fetch(error)
            self.assertEqual(result.status, "failed")
            self.assertNotIn("PRIVATE", result.message)
            self.assertNotIn("PRIVATE", repr(self.db.download_history()))
            self.assertEqual(list(self.folder.iterdir()), [])

    def test_keeps_mp4_when_history_cannot_be_written(self):
        with patch.object(self.db, "log_download", side_effect=sqlite3.OperationalError("locked")):
            result = self.fetch(response(self.video))
        self.assertEqual(result.path.read_bytes(), self.video)
        self.assertIn("lịch sử", result.message)
