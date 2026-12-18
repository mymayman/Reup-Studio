"""Kho dự án SQLite cục bộ. Mỗi thao tác dùng một kết nối riêng."""

from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import datetime
import json
from pathlib import Path
import sqlite3


DB_PATH = Path(__file__).resolve().parent / "data" / "reup_studio.db"


@dataclass
class Project:
    id: int | None = None
    name: str = ""
    description: str = ""
    source: str = ""
    voice: str = ""
    start: float = 0.0
    duration: float = 0.0
    width: int = 720
    crop: bool = False
    mute: bool = False
    rights: dict[str, str | bool] = field(default_factory=dict)
    updated_at: str = ""


# Mỗi phần tử là một phiên bản kế tiếp. Chỉ thêm phiên bản ở cuối.
MIGRATIONS = (
    (
        """CREATE TABLE projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL CHECK (length(trim(name)) > 0),
            description TEXT NOT NULL,
            source TEXT NOT NULL,
            voice TEXT NOT NULL,
            start REAL NOT NULL CHECK (start >= 0 AND start < 86400),
            duration REAL NOT NULL CHECK (duration >= 0 AND duration < 86400),
            width INTEGER NOT NULL CHECK (width IN (720, 1080)),
            crop INTEGER NOT NULL CHECK (crop IN (0, 1)),
            mute INTEGER NOT NULL CHECK (mute IN (0, 1)),
            updated_at TEXT NOT NULL
        )""",
        "CREATE INDEX projects_recent ON projects(updated_at DESC, id DESC)",
        """CREATE TABLE rights_records (
            project_id INTEGER PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
            record TEXT NOT NULL
        )""",
        """CREATE TABLE export_history (
            id INTEGER PRIMARY KEY,
            project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
            project_name TEXT NOT NULL,
            video_path TEXT NOT NULL,
            json_path TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('success', 'failed')),
            error TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""",
        "CREATE INDEX exports_by_project ON export_history(project_id)",
        """CREATE TABLE settings (
            key TEXT PRIMARY KEY NOT NULL,
            value TEXT NOT NULL
        )""",
    ),
)

_SELECT_PROJECT = """
    SELECT p.*, r.record AS rights
    FROM projects AS p JOIN rights_records AS r ON r.project_id = p.id
"""


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="microseconds")


def _project(row: sqlite3.Row) -> Project:
    data = dict(row)
    data["crop"] = bool(data["crop"])
    data["mute"] = bool(data["mute"])
    data["rights"] = json.loads(data["rights"])
    return Project(**data)


class Database:
    def __init__(self, path: str | Path = DB_PATH):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            # Khóa ghi trước khi đọc phiên bản để hai lần khởi động không đua nhau.
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if not 0 <= version <= len(MIGRATIONS):
                raise sqlite3.DatabaseError(f"Không hỗ trợ cơ sở dữ liệu phiên bản {version}.")
            for index in range(version, len(MIGRATIONS)):
                for statement in MIGRATIONS[index]:
                    db.execute(statement)
                # PRAGMA không hỗ trợ tham số. index chỉ đến từ danh sách nội bộ.
                db.execute(f"PRAGMA user_version = {index + 1}")

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    def save_project(self, project: Project) -> Project:
        """Lưu dự án cùng hồ sơ quyền trong một giao dịch và trả về bản đã lưu."""
        name = project.name.strip()
        if not name:
            raise ValueError("Hãy nhập tên dự án.")
        values = (
            name, project.description, str(project.source), str(project.voice),
            project.start, project.duration, project.width, project.crop, project.mute, _now(),
        )
        record = json.dumps(project.rights, ensure_ascii=False)
        project_id = project.id
        with self.connect() as db:
            if project_id is None:
                project_id = db.execute(
                    """INSERT INTO projects
                       (name, description, source, voice, start, duration, width, crop, mute, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    values,
                ).lastrowid
            else:
                result = db.execute(
                    """UPDATE projects SET name=?, description=?, source=?, voice=?,
                       start=?, duration=?, width=?, crop=?, mute=?, updated_at=? WHERE id=?""",
                    (*values, project_id),
                )
                if not result.rowcount:
                    raise ValueError("Dự án không còn tồn tại.")
            db.execute(
                """INSERT INTO rights_records (project_id, record) VALUES (?, ?)
                   ON CONFLICT(project_id) DO UPDATE SET record = excluded.record""",
                (project_id, record),
            )
            return _project(db.execute(_SELECT_PROJECT + " WHERE p.id=?", (project_id,)).fetchone())

    def get_project(self, project_id: int) -> Project | None:
        with self.connect() as db:
            row = db.execute(_SELECT_PROJECT + " WHERE p.id=?", (project_id,)).fetchone()
            return _project(row) if row else None

    def list_projects(self, limit: int | None = None) -> list[Project]:
        with self.connect() as db:
            rows = db.execute(
                _SELECT_PROJECT + " ORDER BY p.updated_at DESC, p.id DESC LIMIT ?",
                (-1 if limit is None else limit,),
            )
            return [_project(row) for row in rows]

    def delete_project(self, project_id: int) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM projects WHERE id=?", (project_id,))

    def log_export(self, project: Project, *, video_path: str = "", json_path: str = "",
                   error: str = "") -> int:
        with self.connect() as db:
            return db.execute(
                """INSERT INTO export_history
                   (project_id, project_name, video_path, json_path, status, error, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (project.id, project.name, str(video_path), str(json_path),
                 "failed" if error else "success", error, _now()),
            ).lastrowid

    def history(self) -> list[dict]:
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM export_history ORDER BY id DESC")]

    def stats(self) -> dict[str, int]:
        # Một MP4 vẫn có thể tồn tại khi bước ghi JSON thất bại.
        with self.connect() as db:
            return dict(db.execute(
                """SELECT (SELECT COUNT(*) FROM projects) AS projects,
                          COUNT(NULLIF(video_path, '')) AS videos,
                          COUNT(*) FILTER (WHERE status = 'success') AS success,
                          COUNT(*) FILTER (WHERE status = 'failed') AS failed
                   FROM export_history"""
            ).fetchone())

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.connect() as db:
            db.execute(
                """INSERT INTO settings (key, value) VALUES (?, ?)
                   ON CONFLICT(key) DO UPDATE SET value = excluded.value""",
                (key, value),
            )
