from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from database import Database, Project
import engine
import rights
from services import export_video, missing_files, parse_seconds


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.db = Database(root / "Dữ liệu" / "dự án.db")
        self.folder = root / "Kết quả"
        self.source = root / "Thành phố Hồ Chí Minh.mp4"
        self.project = Project(name="Buổi chiều", source=str(self.source))

    def test_seconds(self):
        self.assertEqual(parse_seconds(" 0 "), 0)
        self.assertEqual(parse_seconds("1,25"), parse_seconds("1.25"))
        for invalid in ("", "abc", "nan", "inf", "-1", "86400"):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                parse_seconds(invalid)

    def test_worker_exports_video_json_and_logs_project(self):
        subprocess.run(
            [engine.FF, "-nostdin", "-n", "-v", "error", "-f", "lavfi", "-i",
             "testsrc2=s=320x180:d=0.5", "-c:v", "libx264", "-threads", "2", str(self.source)],
            check=True,
        )
        original = self.source.read_bytes()
        self.project.rights = {"Nguồn / tác giả": "Tác giả mẫu", "Căn cứ / bằng chứng": "Tự quay"}
        saved = self.db.save_project(self.project)
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(export_video, self.db, saved, self.folder).result(timeout=30)
        self.assertFalse(result.error, result.error)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertGreater(result.video.stat().st_size, 0)
        self.assertEqual(result.report, result.video.with_suffix(".json"))
        data = json.loads(result.report.read_text(encoding="utf-8"))
        self.assertEqual(data["Video"], result.video.name)
        self.assertEqual(data["Tự khai"], saved.rights)
        self.assertEqual(data["Cần kiểm tra"], rights.missing(saved.rights))
        event, = self.db.history()
        self.assertEqual(event["project_id"], saved.id)
        self.assertEqual(event["video_path"], str(result.video))
        self.assertEqual(event["json_path"], str(result.report))
        self.assertEqual(event["status"], "success")

    def test_missing_media_and_blank_project(self):
        self.assertEqual(missing_files(Project()), [])
        self.project.voice = str(self.folder / "Lời bình.wav")
        self.assertEqual(len(missing_files(self.project)), 2)
        with patch("engine.render") as render:
            result = export_video(self.db, self.project, self.folder)
            self.assertIn(self.project.source, result.error)
            self.assertIn(self.project.voice, result.error)
            self.assertIsNone(result.video)
            self.source.touch()
            self.assertEqual(len(missing_files(self.project)), 1)
            self.assertTrue(export_video(self.db, Project(), self.folder).error)
            render.assert_not_called()
        self.assertEqual(self.db.stats()["failed"], 2)
        self.assertFalse(self.folder.exists())

    def test_invalid_video_logged_without_partial_output(self):
        self.source.write_bytes(b"invalid mp4")
        result = export_video(self.db, self.project, self.folder)
        self.assertTrue(result.error)
        self.assertIsNone(result.video)
        self.assertEqual(list(self.folder.iterdir()), [])
        event, = self.db.history()
        self.assertEqual(event["status"], "failed")
        self.assertEqual(event["error"], result.error)
        self.assertIsNone(event["project_id"])

    def test_json_failure_retains_video_and_records_failure(self):
        self.source.touch()
        video = self.source.with_name("Đã xuất.mp4")
        video.touch()
        with (
            patch("engine.render", return_value=video),
            patch("rights.save_record", side_effect=OSError("Đầy đĩa")),
        ):
            result = export_video(self.db, self.project, self.folder)
        self.assertEqual(result.video, video)
        self.assertTrue(video.exists())
        self.assertIsNone(result.report)
        self.assertIn("Đầy đĩa", result.error)
        self.assertEqual(self.db.stats(), {"projects": 0, "videos": 1, "success": 0, "failed": 1})

    def test_history_error_does_not_discard_output(self):
        self.source.touch()
        video = self.source.with_name("Đã xuất.mp4")
        video.touch()
        with (
            patch("engine.render", return_value=video),
            patch.object(self.db, "log_export", side_effect=sqlite3.OperationalError("locked")),
        ):
            result = export_video(self.db, self.project, self.folder)
        self.assertTrue(result.video.exists())
        self.assertTrue(result.report.exists())
        self.assertIn("lịch sử", result.error)

    def test_duplicate_name_never_reuses_or_deletes_old_video(self):
        identifier = uuid4()
        self.folder.mkdir()
        old = self.folder / f"reup_{identifier.hex[:12]}.mp4"
        old.write_bytes(b"original")
        with patch("engine.uuid4", return_value=identifier), self.assertRaises(FileExistsError):
            engine.render(self.source, self.folder)
        self.assertEqual(old.read_bytes(), b"original")

    def test_target_created_during_render_is_preserved(self):
        identifier = uuid4()
        target = self.folder / f"reup_{identifier.hex[:12]}.mp4"

        def concurrent_write(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(b"new render")
            target.write_bytes(b"other export")
            return subprocess.CompletedProcess(cmd, 0, stderr=b"")

        with (
            patch("engine.uuid4", return_value=identifier),
            patch("engine.subprocess.run", side_effect=concurrent_write),
            self.assertRaises(FileExistsError),
        ):
            engine.render(self.source, self.folder)
        self.assertEqual(target.read_bytes(), b"other export")
        self.assertEqual(list(self.folder.iterdir()), [target])

    def test_zero_exit_without_file_is_not_a_success(self):
        with patch("engine.subprocess.run", return_value=subprocess.CompletedProcess([], 0, stderr=b"")):
            with self.assertRaises(RuntimeError):
                engine.render(self.source, self.folder)
        self.assertEqual(list(self.folder.iterdir()), [])
