from datetime import datetime
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from database import Database, MIGRATIONS, Project


URL = "https://www.youtube.com/watch?v=aBcDeFgH123"
VIDEO_ID = "aBcDeFgH123"
SHA256 = "0123456789abcdef" * 4


class DownloadDatabaseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "Dữ liệu tạm" / "reup_studio.db"

    def test_upgrade_populated_v1_preserves_existing_data(self):
        with patch("database.MIGRATIONS", MIGRATIONS[:1]):
            old = Database(self.path)
            project = old.save_project(Project(
                name="Bản dựng cũ", source="Tệp gốc.mp4", start=2.5, width=1080,
                rights={"Nguồn / tác giả": "Tự quay", "Âm thanh sử dụng": True},
            ))
            old.log_export(project, video_path="Bản dựng.mp4", json_path="Bản dựng.json")
            old.set_setting("width", "1080")
            exports = old.history()
            with old.connect() as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
                self.assertFalse(db.execute("PRAGMA table_info(download_history)").fetchall())

        upgraded = Database(self.path)
        with upgraded.connect() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(upgraded.get_project(project.id), project)
        self.assertEqual(upgraded.history(), exports)
        self.assertEqual(upgraded.get_setting("width"), "1080")
        self.assertEqual(upgraded.download_history(), [])
        upgraded.log_download(source_url=URL, platform="YouTube")
        self.assertEqual(len(Database(self.path).download_history()), 1)

    def test_metadata_and_history_order_survive_restart(self):
        db = Database(self.path)
        values = dict(
            source_url=URL, platform="YouTube", source_video_id=VIDEO_ID,
            title="Dòng sông 'Mùa hạ'", author="Tác giả mẫu", duration=42.5,
            resolution="1280x720", file_path=str(self.path.parent / "Đường phố.mp4"),
            file_size=1024, file_hash=SHA256, created_at="2026-12-18T18:00:00+07:00",
        )
        first = db.log_download(**values)
        second = db.log_download(source_url=URL, platform="YouTube", status="failed",
                                 error_message="Không đủ dung lượng.")
        reopened = Database(self.path)
        latest, original = reopened.download_history()
        self.assertEqual(reopened.download_history(limit=1), [latest])
        self.assertEqual(reopened.download_history(limit=0), [])
        self.assertEqual(latest["id"], second)
        self.assertEqual(latest["error_message"], "Không đủ dung lượng.")
        self.assertIsNone(latest["duration"])
        self.assertIsNone(latest["file_size"])
        self.assertIsNotNone(datetime.fromisoformat(latest["created_at"]).tzinfo)
        self.assertIsNotNone(datetime.fromisoformat(original["completed_at"]).tzinfo)
        self.assertEqual(original, dict(
            values, id=first, status="success", error_message="", completed_at=original["completed_at"],
        ))

    def test_find_by_public_url_platform_and_id_or_hash(self):
        db = Database(self.path)
        db.log_download(source_url=URL, platform="YouTube", source_video_id=VIDEO_ID, file_hash=SHA256)
        row, = db.download_history()
        self.assertEqual(db.find_download(source_url=URL + "&token=other"), row)
        self.assertEqual(db.find_download(platform="youtube", source_video_id=VIDEO_ID), row)
        self.assertEqual(db.find_download(file_hash=SHA256.upper()), row)
        self.assertIsNone(db.find_download(platform="Vimeo", source_video_id=VIDEO_ID))
        self.assertIsNone(db.find_download(platform="YouTube", source_video_id=VIDEO_ID.lower()))
        newest = db.log_download(source_url="", platform="Khác", file_hash="f" * 64)
        self.assertEqual(db.find_download(source_url=URL, file_hash="f" * 64)["id"], newest)
        self.assertIsNone(db.find_download())
        self.assertIsNone(db.find_download(platform="Khác"))
        self.assertIsNone(db.find_download(source_video_id=VIDEO_ID))

    def test_find_ignores_incomplete_downloads(self):
        db = Database(self.path)
        keys = dict(source_url=URL, platform="YouTube", source_video_id=VIDEO_ID, file_hash=SHA256)
        for status in ("failed", "cancelled", "duplicate"):
            db.log_download(**keys, status=status)
        self.assertIsNone(db.find_download(**keys))
        good = db.log_download(**keys)
        db.log_download(**keys, status="duplicate")
        self.assertEqual(db.find_download(**keys)["id"], good)

    def test_invalid_metadata_does_not_create_history(self):
        db = Database(self.path)
        for values in ({"status": "invalid"}, {"duration": -1}, {"file_size": -1},
                       {"duration": "unknown"}, {"file_size": "unknown"}):
            with self.subTest(values=values), self.assertRaises(sqlite3.IntegrityError):
                db.log_download(source_url=URL, platform="YouTube", **values)
        self.assertEqual(db.download_history(), [])

    def test_secrets_are_removed_before_writing_sqlite(self):
        db = Database(self.path)
        private = URL + "&token=querySecret#hiddenSecret"
        credentials = "https://user:loginSecret@www.youtube.com/watch?v=aBcDeFgH123"
        db.log_download(source_url=private, platform="YouTube", title=credentials, author=private)
        db.log_download(source_url=credentials, platform="YouTube", status="failed",
                        error_message=f"Lỗi tải {private} từ {credentials}")
        failed, ok = db.download_history()
        self.assertEqual(ok["source_url"], URL)
        self.assertTrue(failed["error_message"])
        raw = self.path.read_bytes()
        for secret in (b"loginSecret", b"querySecret", b"hiddenSecret"):
            self.assertNotIn(secret, raw)
