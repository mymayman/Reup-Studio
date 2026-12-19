"""Dữ liệu dùng chung giữa phân tích URL, tải và giao diện."""
from dataclasses import dataclass, field
from pathlib import Path
import re


MAX_BYTES = 1024 ** 3

_PRIVATE_TEXT = re.compile(
    r"://|//[^\s/@]+@|[?&][^\s=?&]+\s*=|\bbearer\s+|"
    r"(?:authorization|cookie|api[_-]?key|token|password|secret|signature|\bsig|auth)\s*[:=]",
    re.IGNORECASE,
)


def public_text(value: str, hidden: str = "") -> str:
    """Loại bỏ metadata có thể lộ URL hoặc thông tin đăng nhập trước khi lưu."""
    return hidden if _PRIVATE_TEXT.search(value) else value


@dataclass(frozen=True)
class Quality:
    label: str
    url: str = field(repr=False)
    size: int | None = None
    audio_url: str = field(default="", repr=False)
    headers: dict[str, str] = field(default_factory=dict, repr=False)


@dataclass(frozen=True)
class VideoInfo:
    source_url: str
    platform: str
    title: str
    qualities: tuple[Quality, ...]
    source_video_id: str = ""
    author: str = ""
    duration: float | None = None
    thumbnail: bytes | None = field(default=None, repr=False)


@dataclass(frozen=True)
class Progress:
    received: int
    total: int | None
    speed: float
    eta: float | None


@dataclass(frozen=True)
class DownloadResult:
    status: str
    path: Path | None = None
    message: str = ""
    file_hash: str = ""
