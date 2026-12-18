"""Kiểm tra dữ liệu biên tập và thực hiện một lần xuất độc lập với Tkinter."""

from dataclasses import dataclass
from pathlib import Path
import sqlite3

from database import Database, Project
import engine
import rights


@dataclass(frozen=True)
class ExportResult:
    video: Path | None
    report: Path | None
    error: str


def parse_seconds(value: str) -> float:
    try:
        seconds = float(value.strip().replace(",", "."))
    except ValueError:
        raise ValueError("Hãy nhập số giây, ví dụ 3,5.") from None
    if not 0 <= seconds < 86400:
        raise ValueError("Thời gian phải từ 0 đến dưới 86.400 giây.")
    return seconds


def missing_files(project: Project) -> list[str]:
    """Dự án chưa chọn tệp vẫn có thể lưu và mở lại."""
    missing = []
    for label, path in (("Video nguồn", project.source), ("Lời bình", project.voice)):
        if not path:
            continue
        try:
            found = Path(path).is_file()
        except OSError:
            found = False
        if not found:
            missing.append(f"{label} — {path}")
    return missing


def export_video(db: Database, project: Project, folder: Path) -> ExportResult:
    """Chạy trên luồng nền sau khi người dùng đã xem cảnh báo quyền."""
    video = report = None
    error = ""
    try:
        if not project.source:
            raise ValueError("Hãy chọn video nguồn.")
        missing = missing_files(project)
        if missing:
            raise FileNotFoundError("Không tìm thấy tệp. Hãy chọn lại.\n" + "\n".join(missing))
        video = engine.render(
            project.source, folder, start=project.start, duration=project.duration,
            width=project.width, crop=project.crop, mute=project.mute, voice=project.voice,
        )
        report = rights.save_record(video, project.rights)
    except (OSError, ValueError, RuntimeError, TypeError) as exc:
        if video is None:
            error = f"Không xuất được video. {exc}"
        else:
            error = f"Đã xuất {video.name} nhưng không lưu được hồ sơ JSON. {exc}"

    try:
        db.log_export(
            project,
            video_path=str(video) if video else "",
            json_path=str(report) if report else "",
            error=error,
        )
    except (sqlite3.Error, OSError) as exc:
        detail = error or f"Đã xuất {video.name} và hồ sơ JSON."
        error = f"{detail}\nKhông ghi được lịch sử xuất. {exc}"
    return ExportResult(video, report, error)
