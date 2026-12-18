import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from database import Database, MIGRATIONS, Project
from rights import CHECKS


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "Dữ liệu thử" / "reup_studio.db"
        self.db = Database(self.path)

    def test_initial_schema_and_foreign_keys(self):
        self.assertTrue(self.path.is_file())
        self.assertEqual(self.db.stats(), {"projects": 0, "videos": 0, "success": 0, "failed": 0})
        with self.db.connect() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS))
            self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"projects", "rights_records", "export_history", "settings"} <= tables)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.log_export(Project(id=100), error="Dự án không tồn tại")

    def test_migrate_once_preserving_data_and_reject_newer_version(self):
        saved = self.db.save_project(Project(name="Lưu trước khi nâng cấp"))
        upgrade = ("CREATE INDEX setting_values ON settings(value)",)
        with patch("database.MIGRATIONS", (*MIGRATIONS, upgrade)):
            Database(self.path)
            self.assertEqual(Database(self.path).get_project(saved.id), saved)
        with self.assertRaises(sqlite3.DatabaseError):
            Database(self.path)
        with self.db.connect() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS) + 1)

    def test_failed_migration_rolls_back(self):
        invalid = ("CREATE TABLE incomplete (id INTEGER)", "CREATE TABLE projects (id INTEGER)")
        with patch("database.MIGRATIONS", (*MIGRATIONS, invalid)):
            with self.assertRaises(sqlite3.OperationalError):
                Database(self.path)
        with self.db.connect() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS))
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='incomplete'").fetchone())

    def test_restore_project_rights_and_vietnamese_paths(self):
        rights = {"Nguồn / tác giả": "Tác giả mẫu", "Căn cứ / bằng chứng": "Tự quay",
                  **dict.fromkeys(CHECKS, True)}
        project = Project(
            name="Góc phố 'Hà Nội'", description="Dựng phim\nTập 1",
            source=str(self.path.parent / "Phố cổ.mp4"), voice=str(self.path.parent / "Lời bình.wav"),
            start=2.5, duration=10.75, width=1080, crop=True, mute=True, rights=rights,
        )
        saved = self.db.save_project(project)
        self.assertIsNotNone(saved.id)
        self.assertTrue(saved.updated_at)
        restored = Database(self.path).get_project(saved.id)
        self.assertEqual(restored, replace(project, id=saved.id, updated_at=saved.updated_at))
        self.assertIs(restored.crop, True)
        self.assertIs(restored.mute, True)
        self.assertIs(restored.rights[CHECKS[0]], True)

    def test_recent_projects_and_rename(self):
        with self.assertRaises(ValueError):
            self.db.save_project(Project(name="  \t"))
        with patch("database._now", side_effect=["2026-12-16", "2026-12-17", "2026-12-18"]):
            first = self.db.save_project(Project(name="Cũ", rights={"Nguồn / tác giả": "Tác giả mẫu"}))
            second = self.db.save_project(Project(name="Khác"))
            edited = self.db.save_project(replace(first, name="Mới", rights={}))
        self.assertEqual(self.db.list_projects(limit=1), [edited])
        self.assertEqual(self.db.list_projects(), [edited, second])
        self.assertEqual(edited.id, first.id)
        self.assertEqual(edited.name, "Mới")
        self.assertEqual(edited.rights, {})

    def test_rollback_project_when_rights_fail(self):
        saved = self.db.save_project(Project(name="Gốc"))
        with self.db.connect() as db:
            db.execute("""CREATE TRIGGER prevent_update BEFORE UPDATE ON rights_records
                          BEGIN SELECT RAISE(ABORT, 'error'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.save_project(replace(saved, name="Sửa", rights={CHECKS[1]: False}))
        self.assertEqual(self.db.get_project(saved.id), saved)

    def test_delete_keeps_files_and_export_snapshot(self):
        source, video, report = [self.path.parent / name for name in ("Gốc.mp4", "Dựng.mp4", "Dựng.json")]
        for path in (source, video, report):
            path.write_bytes(b"test")
        project = self.db.save_project(Project(name="Mới", source=str(source)))
        self.db.log_export(project, video_path=str(video), json_path=str(report))
        self.db.save_project(replace(project, name="Đã đổi"))
        self.db.delete_project(project.id)
        self.assertIsNone(self.db.get_project(project.id))
        with self.db.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM rights_records").fetchone()[0], 0)
        entry, = self.db.history()
        self.assertIsNone(entry["project_id"])
        self.assertEqual(entry["project_name"], "Mới")
        self.assertEqual(entry["video_path"], str(video))
        self.assertEqual(entry["json_path"], str(report))
        for path in (source, video, report):
            self.assertEqual(path.read_bytes(), b"test")
        with self.assertRaises(ValueError):
            self.db.save_project(project)

    def test_history_and_dashboard_after_worker_exports(self):
        project = self.db.save_project(Project(name="Thử"))
        with ThreadPoolExecutor(max_workers=1) as pool:
            success_id = pool.submit(self.db.log_export, project, video_path="a.mp4", json_path="a.json").result()
            pool.submit(self.db.log_export, project, error="Lỗi dựng").result()
            pool.submit(self.db.log_export, Project(), video_path="b.mp4", error="Lỗi ghi JSON").result()
        reopened = Database(self.path)
        partial, failed, success = reopened.history()
        self.assertEqual(success["id"], success_id)
        self.assertEqual(success["status"], "success")
        self.assertEqual(failed["error"], "Lỗi dựng")
        self.assertEqual(partial["status"], "failed")
        self.assertIsNone(partial["project_id"])
        self.assertEqual(reopened.stats(), {"projects": 1, "videos": 2, "success": 1, "failed": 2})

    def test_settings_are_persistent_and_parameterized(self):
        key = "width'; DROP TABLE settings; --"
        self.assertEqual(self.db.get_setting(key, "720"), "720")
        self.db.set_setting(key, "720")
        self.db.set_setting(key, "1080")
        self.assertEqual(Database(self.path).get_setting(key), "1080")
