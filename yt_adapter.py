"""Chỉ dùng trình trích xuất yt-dlp để đọc thông tin một video công khai."""
from io import BytesIO
from time import monotonic

from net_safety import Cancelled, NetworkError, request


class SourceError(ValueError):
    """Lỗi có thể hiển thị mà không tiết lộ URL nội bộ của nhà cung cấp."""


def read_limited(response, limit, cancel, deadline, *, prefix=False):
    buf = bytearray()
    for chunk in response.iter_content(64 * 1024):
        if cancel.is_set():
            raise Cancelled()
        if monotonic() > deadline:
            raise SourceError("Phân tích quá lâu. Hãy thử lại.")
        if prefix and len(buf) + len(chunk) >= limit:
            buf.extend(chunk[:limit - len(buf)])
            break
        buf.extend(chunk)
        if len(buf) > limit:
            raise SourceError("Dữ liệu mô tả video vượt quá giới hạn.")
    return bytes(buf)


def extract(url, key, cancel, deadline):
    # Chỉ nhập thư viện lớn khi người dùng phân tích một trang nền tảng.
    import yt_dlp
    from yt_dlp.extractor import get_info_extractor
    from yt_dlp.globals import plugin_dirs
    from yt_dlp.networking import Request, Response
    from yt_dlp.networking.exceptions import HTTPError

    class GuardedDL(yt_dlp.YoutubeDL):
        """Mọi yêu cầu từ trình trích xuất đều đi qua cùng bộ lọc mạng."""
        remaining = 24 * 1024 * 1024

        def urlopen(self, req):
            if cancel.is_set():
                raise Cancelled()
            if monotonic() >= deadline or self.remaining <= 0:
                raise SourceError("Đã vượt giới hạn phân tích video.")
            if isinstance(req, str):
                req = Request(req)
            if not isinstance(req, Request) or req.method not in ("GET", "HEAD", "POST"):
                raise SourceError("Nền tảng yêu cầu phương thức không được hỗ trợ.")
            headers = {**self.params["http_headers"], **req.headers}
            with request(req.url, method=req.method, headers=headers, data=req.data,
                         cancel=cancel, timeout=min(12, max(1, deadline - monotonic()))) as raw:
                body = read_limited(raw, min(self.remaining, 6 * 1024 * 1024), cancel, deadline)
                self.remaining -= len(body)
                result = Response(BytesIO(body), raw.url, headers=raw.headers, status=raw.status_code)
                if raw.status_code >= 400:
                    raise HTTPError(result)
                return result

    plugin_dirs.value = []
    params = dict(quiet=True, no_warnings=True, noprogress=True, skip_download=True,
                  noplaylist=True, playlistend=1, cachedir=False, geo_bypass=False,
                  js_runtimes={}, remote_components=[], socket_timeout=12,
                  extractor_retries=0, retries=0, allow_unplayable_formats=False,
                  logger=_SilentLog())
    try:
        extractor = get_info_extractor(key)
        if not extractor.suitable(url):
            raise SourceError("Chưa nhận diện được liên kết này. Hãy dùng URL của một video cụ thể.")
        with GuardedDL(params, auto_init=False) as ydl:
            ydl.add_info_extractor(extractor)
            # Không theo URL nhúng, playlist, hoặc để yt-dlp tải và xử lý media.
            return ydl.extract_info(url, download=False, ie_key=key, process=False)
    except (Cancelled, NetworkError, SourceError):
        raise
    except Exception as exc:
        if cancel.is_set():
            raise Cancelled() from None
        reason = str(exc).lower()
        if "drm" in reason:
            raise SourceError("Video có DRM. Ứng dụng không tải nội dung được bảo vệ.") from None
        if any(s in reason for s in ("cookie", "login", "sign in", "private", "403", "restricted")):
            raise SourceError("Nguồn giới hạn truy cập hoặc yêu cầu đăng nhập. Hãy dùng liên kết công khai khác.") from None
        raise SourceError("Không lấy được thông tin video công khai từ nền tảng này. "
                          "Hãy kiểm tra URL hoặc sử dụng MP4 trực tiếp được phép tải.") from None


class _SilentLog:
    # Thông báo thô của yt-dlp có thể chứa số nhận dạng và URL ký tạm thời.
    def debug(self, *args, **kwargs):
        pass

    warning = error = info = debug
