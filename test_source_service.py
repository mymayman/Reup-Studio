"""Phân tích nguồn hoàn toàn ngoại tuyến bằng phản hồi giả và media tổng hợp."""

from io import BytesIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
import unittest
from unittest.mock import patch

from PIL import Image
from requests import Response

from engine import FF
from net_safety import Cancelled, NetworkError
from source_models import MAX_BYTES
from source_service import DIRECT, analyze, identify_platform
import yt_adapter
from yt_adapter import SourceError


YOUTUBE = "https://www.youtube.com/watch?v=aBcDeFgH123"
MEDIA = "https://media.example.com/"
MP4 = MEDIA + "clip.mp4"
FORMAT = {"url": MP4, "ext": "mp4", "protocol": "https"}


def response(data=b"", *, url=MP4, status=200, headers=None):
    reply = Response()
    reply.raw = BytesIO(data)
    reply.status_code = status
    reply.headers.update(headers or {})
    reply.url = url
    return reply


def image_bytes(size, fmt="PNG"):
    buf = BytesIO()
    Image.new("1", size).save(buf, format=fmt)
    return buf.getvalue()


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.http = self.enterContext(patch("source_service.request"))
        self.guarded = self.enterContext(patch("yt_adapter.request"))
        for call in ("socket.getaddrinfo", "socket.socket.connect"):
            self.enterContext(patch(call, side_effect=AssertionError("Không truy cập mạng khi kiểm thử.")))

    def assert_thumbnail(self, data):
        self.assertIsNotNone(data)
        with Image.open(BytesIO(data)) as image:
            self.assertEqual(image.format, "PNG")
            self.assertLessEqual(image.width, 196)
            self.assertLessEqual(image.height, 110)
            image.verify()


class PlatformTests(OfflineTests):
    def setUp(self):
        super().setUp()
        self.extract = self.enterContext(patch("source_service.extract"))

    def test_platform_uses_hostname_not_path_or_partial_match(self):
        cases = {
            "m.youtube.com": "YouTube", "youtu.be": "YouTube", "www.tiktok.com": "TikTok",
            "b23.tv": "Bilibili", "www.bilibili.com": "Bilibili", "v.douyin.com": "Douyin",
            "www.kuaishou.com": "Kuaishou", "www.xiaohongshu.com": "Xiaohongshu",
            "xhslink.com": "Xiaohongshu", "youtube.com.example.com": DIRECT,
            "notyoutube.com": DIRECT, "media.example.com": DIRECT,
        }
        for host, expected in cases.items():
            with self.subTest(host=host):
                self.assertEqual(identify_platform(f"https://{host}/youtube.com/watch"), expected)
        self.assertEqual(identify_platform("https://www.tiktok.com/movie.MP4"), DIRECT)
        with self.assertRaises(NetworkError):
            identify_platform("https://youtube.com@media.example.com/watch")

    def test_unsupported_platform_and_playlist_stop_before_extraction(self):
        for url in ("https://www.kuaishou.com/short-video/123", YOUTUBE + "&list=PL123",
                    "https://www.youtube.com/playlist?list=PL123"):
            with self.subTest(url=url), self.assertRaises(SourceError):
                analyze(url)
        self.extract.assert_not_called()
        self.http.assert_not_called()

    def test_short_link_must_stay_on_platform(self):
        self.http.return_value = response(url=YOUTUBE)
        with self.assertRaises(SourceError):
            analyze("https://v.douyin.com/short")
        self.extract.assert_not_called()

    def test_playlist_live_restricted_and_drm_are_rejected(self):
        for metadata in (
            {"_type": "playlist"}, {"entries": [{}]}, {"_type": "url"},
            {"is_live": True}, {"live_status": "is_upcoming"}, {"live_status": "post_live"},
            {"availability": "private"}, {"availability": "needs_auth"},
            {"age_limit": 18}, {"age_limit": "18"}, {"has_drm": True}, {"is_drm": True},
        ):
            self.extract.return_value = {"formats": [FORMAT], **metadata}
            with self.subTest(metadata=metadata), self.assertRaises(SourceError):
                analyze(YOUTUBE)

    def test_only_clear_direct_formats_are_offered(self):
        blocked = [
            dict(FORMAT, has_drm=True), dict(FORMAT, is_drm=True), dict(FORMAT, has_drm="maybe"),
            dict(FORMAT, protocol="m3u8_native"), dict(FORMAT, url=MEDIA + "stream.m3u8?x=1"),
            dict(FORMAT, manifest_url=MEDIA + "video.mpd"), dict(FORMAT, fragments=[{}]),
            dict(FORMAT, url="file:///video.mp4"), dict(FORMAT, filesize=MAX_BYTES + 1),
        ]
        for item in blocked:
            self.extract.return_value = {"formats": [item]}
            with self.subTest(item=item), self.assertRaises(SourceError):
                analyze(YOUTUBE)
        clear = dict(FORMAT, url=MEDIA + "clear.mp4", height=720)
        self.extract.return_value = {"formats": [*blocked, clear]}
        self.assertEqual([q.url for q in analyze(YOUTUBE).qualities], [clear["url"]])

    def test_preferred_resolutions_and_separate_audio(self):
        audio = dict(ext="m4a", url=MEDIA + "voice.m4a", vcodec="none", acodec="aac", abr=128, filesize=50)
        video = dict(FORMAT, height=1080, acodec="none", filesize=800)
        muxed = dict(FORMAT, height=720, acodec="aac", url=MEDIA + "720.mp4", filesize=500)
        self.extract.return_value = {
            "id": "aBcDeFgH123", "title": "  Phố   cổ\nHà Nội ", "uploader": "Tác giả thử", "duration": 12.5,
            "http_headers": {"Authorization": "private", "Cookie": "private", "User-Agent": "Test"},
            "formats": [
                dict(muxed, height=2160), video, audio, dict(video, height=720, tbr=1000), muxed,
                dict(audio, url=MEDIA + "protected.m4a", has_drm=True, abr=256),
                dict(video, height=1440, filesize=MAX_BYTES),
            ],
        }
        info = analyze(YOUTUBE + "&token=temporary")
        self.assertEqual(info.source_url, YOUTUBE)
        self.assertEqual((info.title, info.author, info.duration), ("Phố cổ Hà Nội", "Tác giả thử", 12.5))
        self.assertEqual(info.source_video_id, "aBcDeFgH123")
        self.assertEqual([q.label for q in info.qualities], ["720p", "1080p", "2160p"])
        first, second, _ = info.qualities
        self.assertEqual((first.url, first.audio_url, first.size), (muxed["url"], "", 500))
        self.assertEqual((second.url, second.audio_url, second.size), (MP4, audio["url"], 850))
        self.assertEqual(second.headers, {"User-Agent": "Test"})

    def test_missing_ext_and_sensitive_metadata(self):
        for text in ("Authorization: Bearer example", "Cookie: foo", "sig=temporary",
                     "token = temporary", "Bearer temporary"):
            self.extract.return_value = {"url": MP4, "title": text, "uploader": text}
            info = analyze(YOUTUBE)
            self.assertEqual((info.title, info.author), ("Video YouTube", ""))

    def test_oversized_stream_rejected_even_if_audio_size_unknown(self):
        video = dict(FORMAT, acodec="none", filesize=MAX_BYTES + 1)
        audio = dict(ext="m4a", url=MEDIA + "voice.m4a", vcodec="none", acodec="aac")
        self.extract.return_value = {"formats": [video, audio]}
        with self.assertRaises(SourceError):
            analyze(YOUTUBE)

    def test_missing_or_invalid_metadata(self):
        for metadata in ({}, {"title": MP4, "uploader": "token=private", "id": "?signature=hidden",
                              "duration": float("inf")}, {"duration": 10**1000}):
            self.extract.return_value = {**FORMAT, **metadata}
            with self.subTest(keys=list(metadata)):
                info = analyze(YOUTUBE)
                self.assertEqual((info.title, info.author, info.source_video_id), ("Video YouTube", "", ""))
                self.assertIsNone(info.duration)
                self.assertIsNone(info.thumbnail)
                self.assertIsNone(info.qualities[0].size)

    def test_thumbnail_is_resized_and_unsafe_payloads_are_ignored(self):
        self.extract.return_value = {**FORMAT, "thumbnail": MEDIA + "preview.png"}
        self.http.return_value = response(image_bytes((640, 360)))
        self.assert_thumbnail(analyze(YOUTUBE).thumbnail)
        for data in (b"invalid", image_bytes((20, 20), "GIF"), image_bytes((4000, 2100)),
                     image_bytes((20, 20)) + b"\0" * (2 * 1024**2)):
            self.http.return_value = response(data)
            with self.subTest(length=len(data)):
                self.assertIsNone(analyze(YOUTUBE).thumbnail)


class DirectMP4Tests(OfflineTests):
    def test_faststart_metadata_and_thumbnail_from_mocked_range(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "Đoạn thử.mp4"
            subprocess.run(
                [FF, "-nostdin", "-v", "error", "-n", "-f", "lavfi", "-i",
                 "testsrc2=s=320x180:r=25:d=1", "-c:v", "libx264", "-threads", "2",
                 "-metadata", "title=Duration: 00:10:03.00 Video: 120x60",
                 "-movflags", "+faststart", str(src)],
                check=True, timeout=20,
            )
            data = src.read_bytes()
        self.assertLess(data.index(b"moov"), data.index(b"mdat"))
        self.http.return_value = response(
            data, status=206, headers={"Content-Range": f"bytes 0-{len(data) - 1}/{len(data)}"},
        )
        info = analyze(MP4 + "?token=temporary")
        self.assertEqual(self.http.call_args.kwargs["headers"]["Range"], "bytes=0-1048575")
        self.assertEqual((info.platform, info.source_url, info.title), (DIRECT, MP4, "clip"))
        self.assertEqual(info.qualities[0].size, len(data))
        self.assertEqual(info.qualities[0].label, "320 × 180")
        self.assertAlmostEqual(info.duration, 1.0, delta=0.05)
        self.assert_thumbnail(info.thumbnail)
        self.assertNotIn("temporary", repr(info))

    def test_direct_rejects_drm_boxes_before_preview(self):
        def box(kind, payload):
            return (len(payload) + 8).to_bytes(4, "big") + kind + payload

        ftyp = box(b"ftyp", b"isom" + bytes(4))
        for kind in (b"pssh", b"encv", b"enca"):
            inner = box(kind, bytes(24))
            if kind != b"pssh":
                inner = box(b"stsd", bytes(7) + b"\1" + inner)
                for container in (b"stbl", b"minf", b"mdia", b"trak"):
                    inner = box(container, inner)
            self.http.return_value = response(ftyp + box(b"moov", inner))
            with self.subTest(kind=kind), patch("source_service._preview") as preview:
                with self.assertRaisesRegex(SourceError, "DRM"):
                    analyze(MP4)
                preview.assert_not_called()

    def test_direct_rejects_incomplete_box_in_complete_http_response(self):
        data = b"\0\0\0\x18ftypisom\0\0\0\0pssh"
        self.http.return_value = response(data, headers={"Content-Length": str(len(data))})
        with self.assertRaises(SourceError):
            analyze(MP4)

    def test_partial_preview_can_stop_inside_a_box(self):
        prefix = b"\0\0\0\x18ftypisom\0\0\0\0isom"
        self.http.return_value = response(prefix, status=206, headers={"Content-Range": "bytes 0-19/1234567"})
        with patch("source_service._preview", return_value=(None, None, None)):
            self.assertEqual(analyze(MP4).qualities[0].size, 1234567)

    def test_direct_rejects_non_mp4_http_errors_and_oversize(self):
        box = b"\0\0\0\x10ftypisom\0\0\0\0"
        for reply in (
            response(b"<html>Non-video</html>"), response(b"#EXTM3U\n"), response(b""),
            response(box, status=403), response(box, headers={"Content-Length": str(MAX_BYTES + 1)}),
            response(box, status=206, headers={"Content-Range": f"bytes 0-15/{MAX_BYTES + 1}"}),
        ):
            self.http.return_value = reply
            with self.subTest(status=reply.status_code, headers=reply.headers), self.assertRaises(SourceError):
                analyze(MP4)

    def test_cancel_before_network(self):
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            analyze(MP4, stop)
        self.http.assert_not_called()


class AdapterTests(OfflineTests):
    def test_extractor_request_goes_through_protected_client(self):
        from yt_dlp.extractor.youtube import YoutubeIE
        from yt_dlp.globals import plugin_dirs
        from yt_dlp.networking import Request

        def fake_extract(extractor, url):
            req = Request(MEDIA + "api", data=b"{}", headers={"Content-Type": "application/json"})
            with extractor._downloader.urlopen(req) as result:
                return {"id": "aBcDeFgH123", "title": result.read().decode()}

        self.guarded.return_value = response("Ví dụ".encode(), url=MEDIA + "api")
        stop = Event()
        with patch.object(YoutubeIE, "extract", fake_extract), patch.object(plugin_dirs, "value", []):
            info = yt_adapter.extract(YOUTUBE, "Youtube", stop, monotonic() + 30)
        self.assertEqual(info["title"], "Ví dụ")
        self.guarded.assert_called_once()
        args, kwargs = self.guarded.call_args
        self.assertEqual(args, (MEDIA + "api",))
        self.assertEqual((kwargs["method"], kwargs["data"]), ("POST", b"{}"))
        self.assertIs(kwargs["cancel"], stop)
        self.http.assert_not_called()

    def test_provider_errors_hide_temporary_urls(self):
        from yt_dlp.extractor.youtube import YoutubeIE
        from yt_dlp.globals import plugin_dirs

        for reason in ("login required", "DRM", "unavailable"):
            error = RuntimeError(f"{reason} {MP4}?token=temporary")
            with (
                self.subTest(reason=reason),
                patch.object(YoutubeIE, "extract", side_effect=error),
                patch.object(plugin_dirs, "value", []),
                self.assertRaises(SourceError) as caught,
            ):
                yt_adapter.extract(YOUTUBE, "Youtube", Event(), monotonic() + 30)
            self.assertNotIn("temporary", str(caught.exception))
            self.assertNotIn(MP4, str(caught.exception))

    def test_response_limit_cancellation_and_deadline(self):
        stop = Event()
        deadline = monotonic() + 30
        read = yt_adapter.read_limited
        with self.assertRaises(SourceError):
            read(response(b"123"), 2, stop, deadline)
        self.assertEqual(read(response(b"123"), 2, stop, deadline, prefix=True), b"12")
        with self.assertRaises(SourceError):
            read(response(b"x"), 3, stop, monotonic() - 1)
        stop.set()
        with self.assertRaises(Cancelled):
            read(response(b"x"), 3, stop, deadline)
