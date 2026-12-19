"""HTTP cho nguồn công khai. URL thật chỉ dùng khi tải, không ghi vào nhật ký."""

from ipaddress import ip_address, ip_network
import re
import socket
from threading import Event, Thread
from time import monotonic
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

import idna
import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import HTTPError as TransportError
from urllib3.response import HTTPResponse


class NetworkError(ValueError):
    """Lỗi mạng có thể hiển thị mà không tiết lộ URL."""


class Cancelled(Exception):
    """Người dùng đã hủy thao tác."""


_REDIRECTS = {301, 302, 303, 307, 308}
_MAX_REDIRECTS = 5
_UNSAFE_CHAR = re.compile(r"[\s\x00-\x1f\x7f-\x9f\\]")
_SPECIAL_SUFFIX = (".local", ".localhost", ".localdomain", ".lan", ".home", ".arpa",
                   ".internal", ".intranet", ".corp", ".private", ".onion", ".invalid",
                   ".test", ".example", ".alt")
# Một số dải đặc biệt được ipaddress phân loại khác nhau giữa Python 3.11 và 3.13.
_IPV6_GLOBAL = ip_network("2000::/3")
_SPECIAL_NETS = tuple(map(ip_network, (
    "192.0.0.0/24", "192.88.99.0/24", "168.63.129.16/32",
    "2001::/23", "2002::/16", "3fff::/20",
)))
_SENSITIVE_PATH = re.compile(
    r"[%=?&#;@\\\x00-\x1f]|[a-z0-9_-]{24,}|"
    r"(?:^|[^a-z0-9])(?:token|auth|authorization|bearer|sig|signature|secret|key|apikey|"
    r"credential|password|passwd|jwt|session|sessionid|access[_-]?token)(?:$|[^a-z0-9])",
    re.IGNORECASE,
)
_BASIC_HEADERS = {"accept", "accept-language", "user-agent", "range"}
_METADATA_HEADERS = {"content-type", "referer", "origin", "x-requested-with",
                     "x-youtube-client-name", "x-youtube-client-version", "x-ig-app-id"}


def _check_address(raw):
    address = ip_address(raw)
    if (not address.is_global or address.is_multicast or address.is_reserved
            or (address.version == 6 and address not in _IPV6_GLOBAL)
            or any(address in net for net in _SPECIAL_NETS)):
        raise NetworkError("Không cho phép kết nối đến địa chỉ nội bộ hoặc dành riêng.")
    return address


def validate_url(url: str) -> str:
    """Kiểm tra cú pháp không dùng DNS, chuẩn hóa tên miền trước khi đưa vào requests."""
    invalid = "Hãy nhập URL HTTP hoặc HTTPS công khai, không kèm thông tin đăng nhập."
    if not isinstance(url, str) or len(url) > 16384 or _UNSAFE_CHAR.search(url):
        raise NetworkError(invalid)
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
        if (parts.scheme not in ("http", "https") or not host or port == 0
                or "@" in parts.netloc or "%" in parts.netloc or parts.netloc.endswith(":")):
            raise NetworkError(invalid)
        if "[" in parts.netloc:
            if not re.fullmatch(r"\[[0-9a-fA-F:.]+\](?::[0-9]+)?", parts.netloc):
                raise NetworkError(invalid)
            host = f"[{_check_address(host)}]"
        else:
            host = idna.encode(host, uts46=True, std3_rules=True).decode("ascii").lower()
            if re.fullmatch(r"[0-9.]+", host):
                host = str(_check_address(host))
            elif ("." not in host or host.endswith(_SPECIAL_SUFFIX)
                  or not re.fullmatch(r"[a-z][a-z0-9-]+", host.rsplit(".", 1)[1])):
                raise NetworkError(invalid)
        authority = host if port is None else f"{host}:{port}"
        return parts._replace(netloc=authority, fragment="").geturl()
    except NetworkError:
        raise
    except ValueError:
        raise NetworkError(invalid) from None


def _video_path(parts):
    """ID dài nhưng công khai, chỉ chấp nhận đúng mẫu đường dẫn trên đúng tên miền."""
    if parts.hostname in {"xiaohongshu.com", "www.xiaohongshu.com", "m.xiaohongshu.com"}:
        return re.fullmatch(r"/(?:explore|discovery/item)/[a-fA-F0-9]{24}/?", parts.path)
    if parts.hostname in {"tiktok.com", "www.tiktok.com", "m.tiktok.com"}:
        return re.fullmatch(r"/@[a-zA-Z0-9_.]{1,24}(?<!\.)/video/[0-9]{1,24}/?", parts.path)
    return False


def public_url(url: str) -> str:
    """Lấy bản dùng cho giao diện và SQLite. Không truy cập mạng hay giữ chữ ký tải."""
    if not isinstance(url, str) or len(url) > 16384:
        return ""
    try:
        parts = urlsplit(url)
        clean = parts._replace(netloc=parts.netloc.rsplit("@", 1)[-1], query="", fragment="")
        result = urlsplit(validate_url(clean.geturl()))
        if not _video_path(result) and _SENSITIVE_PATH.search(unquote(result.path)):
            result = result._replace(path="")
        if (result.hostname in {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
                and result.path == "/watch"):
            ids = parse_qs(parts.query, max_num_fields=128).get("v", [])
            if len(ids) == 1 and re.fullmatch(r"[a-zA-Z0-9_-]{11}", ids[0]):
                result = result._replace(query="v=" + ids[0])
        return result.geturl()
    except ValueError:
        return ""


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled("Đã hủy yêu cầu.")


def _resolve(parts, timeout, cancel):
    host = parts.hostname
    if ":" in host or re.fullmatch(r"[0-9.]+", host):
        return str(_check_address(host))
    port = parts.port or (443 if parts.scheme == "https" else 80)
    records = []
    ready = Event()

    # getaddrinfo trên Windows không dùng timeout của socket. Không giữ luồng tải
    # chờ DNS khi người dùng hủy, và không khởi tạo kết nối từ luồng phân giải.
    def lookup():
        try:
            records.extend(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        except OSError:
            pass
        finally:
            ready.set()

    Thread(target=lookup, daemon=True).start()
    deadline = monotonic() + timeout
    while not ready.wait(min(timeout, 0.1)):
        _check_cancel(cancel)
        if monotonic() >= deadline:
            raise NetworkError("Quá thời gian tra cứu tên miền.")
    _check_cancel(cancel)
    if not records:
        raise NetworkError("Không thể tra cứu tên miền. Hãy kiểm tra kết nối mạng.")
    addresses = [_check_address(record[4][0]) for record in records]
    # Kiểm tra *tất cả* kết quả trước khi chọn, kể cả khi đã thấy IP công khai.
    return str(min(addresses, key=lambda address: address.version))


class _PinnedAdapter(HTTPAdapter):
    """Chỉ thay đích TCP. Host, SNI và tên dùng để kiểm tra chứng thư vẫn là tên gốc."""

    def __init__(self, address):
        self.address = address
        super().__init__()

    def build_connection_pool_key_attributes(self, request, verify, cert=None):
        target, options = super().build_connection_pool_key_attributes(request, verify, cert)
        if target["scheme"] == "https":
            options.update(server_hostname=target["host"], assert_hostname=target["host"])
        target["host"] = self.address
        return target, options


class _Stream(requests.Response):
    def __init__(self, response, cancel):
        super().__init__()
        self.__dict__.update(vars(response))
        self._cancel = cancel

    def _chunks(self, chunk_size, decode_unicode):
        # read1 trả về ngay sau một lần đọc. Không đợi đủ 64 KiB mới kiểm tra
        # yêu cầu hủy và hạn chót của bên gọi khi máy chủ chỉ gửi vài byte/lần.
        if not self._content_consumed and not decode_unicode and isinstance(self.raw, HTTPResponse):
            while piece := self.raw.read1(chunk_size, decode_content=True):
                yield piece
            self._content_consumed = True
        else:
            yield from super().iter_content(chunk_size, decode_unicode)

    def iter_content(self, chunk_size=1, decode_unicode=False):
        _check_cancel(self._cancel)
        try:
            for piece in self._chunks(chunk_size, decode_unicode):
                _check_cancel(self._cancel)
                yield piece
                _check_cancel(self._cancel)
        except (OSError, TransportError):
            _check_cancel(self._cancel)
            raise NetworkError("Kết nối bị gián đoạn khi đọc dữ liệu.") from None

    def raise_for_status(self):
        if 400 <= self.status_code < 600:
            raise requests.HTTPError(f"Máy chủ trả về lỗi HTTP {self.status_code}.", response=self)


def _headers(headers):
    selected = {"Accept-Encoding": "identity"}
    for key, value in (headers or {}).items():
        key = key.lower()
        if key not in _BASIC_HEADERS and key not in _METADATA_HEADERS:
            continue
        if not isinstance(value, str) or re.search(r"[\x00-\x1f\x7f]", value):
            raise NetworkError("Tiêu đề HTTP không hợp lệ.")
        if key in {"origin", "referer"}:
            value = public_url(value)
            if not value:
                continue
            if key == "origin":
                value = urlsplit(value)._replace(path="", query="").geturl()
            else:
                value = requests.utils.requote_uri(value)
        selected[key] = value
    return selected


def _send(url, method, headers, data, timeout, cancel):
    parts = urlsplit(url)
    address = _resolve(parts, timeout, cancel)
    with requests.Session() as session:
        session.trust_env = False
        adapter = _PinnedAdapter(address)
        session.mount(f"{parts.scheme}://", adapter)
        prepared = session.prepare_request(requests.Request(method, url, headers=headers, data=data))
        prepared.headers["Host"] = parts.netloc
        _check_cancel(cancel)
        # Session.send(..., allow_redirects=False) vẫn có thể đọc toàn bộ body
        # khi tính Response.next. Adapter không theo redirect hay đọc trước body.
        return adapter.send(prepared, stream=True, timeout=timeout, verify=True, proxies={})


def request(url: str, *, method="GET", headers=None, data=None, cancel=None,
            timeout=12) -> requests.Response:
    """Trả về luồng cần đóng bằng with. Bên gọi kiểm tra mã HTTP và giới hạn số byte."""
    _check_cancel(cancel)
    if not isinstance(timeout, (int, float)) or not 0 < timeout <= 120:
        raise NetworkError("Thời gian chờ không hợp lệ.")
    method = method.upper()
    if method not in {"GET", "HEAD", "POST"} or (method != "POST" and data is not None):
        raise NetworkError("Phương thức HTTP không được hỗ trợ.")
    url = validate_url(url)
    headers = _headers(headers)
    for hop in range(_MAX_REDIRECTS + 1):
        _check_cancel(cancel)
        try:
            response = _send(url, method, headers, data, timeout, cancel)
        except (NetworkError, Cancelled):
            raise
        except (OSError, TransportError, ValueError):
            _check_cancel(cancel)
            raise NetworkError("Không thể kết nối đến máy chủ hoặc xác minh chứng thư HTTPS.") from None
        if response.status_code not in _REDIRECTS and not (cancel and cancel.is_set()):
            return _Stream(response, cancel)
        with response:
            _check_cancel(cancel)
            location = response.headers.get("Location")
            if hop == _MAX_REDIRECTS or not location or _UNSAFE_CHAR.search(location):
                raise NetworkError("Chuyển hướng quá nhiều lần hoặc thiếu địa chỉ hợp lệ.")
            try:
                next_url = validate_url(urljoin(url, location))
            except ValueError:
                raise NetworkError("Máy chủ chuyển hướng đến địa chỉ không hợp lệ.") from None
            before, after = urlsplit(url), urlsplit(next_url)
            if before.scheme == "https" and after.scheme != "https":
                raise NetworkError("Không cho phép chuyển từ HTTPS sang HTTP.")
            if method == "POST" and response.status_code in {301, 302, 303}:
                method, data = "GET", None
                headers.pop("content-type", None)
            if (before.scheme, before.netloc) != (after.scheme, after.netloc):
                if method == "POST":
                    raise NetworkError("Không chuyển tiếp dữ liệu POST sang máy chủ khác.")
                headers = {key: value for key, value in headers.items() if key not in _METADATA_HEADERS}
            url = next_url
