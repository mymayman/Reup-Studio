"""Kiểm tra luồng nhập trên Tk thật và SQLite tạm. Không dùng mạng."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident
import time
import tkinter as tk
from tkinter import messagebox
import unittest
from unittest.mock import patch

from app import Studio
from database import Database, Project
from rights import CHECKS
from source_models import DownloadResult, Progress, Quality, VideoInfo
from ui import IMPORT_PAGE


class ImportTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            if "no display" in str(exc).lower() or "couldn't connect to display" in str(exc).lower():
                self.skipTest(str(exc))
            raise
        self.root.withdraw()
        self.enterContext(patch.object(messagebox, "_show", return_value="no"))
        self.ask = self.enterContext(patch.object(messagebox, "askyesno", return_value=False))
        self.extract = self.enterContext(patch("download_view.analyze"))
        self.transfer = self.enterContext(patch("download_view.downloader.download"))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("Không dùng mạng")))
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.db = Database(folder / "Dữ liệu.db")
        self.app = Studio(self.root, db=self.db, out=folder / "Xuất")
        self.panel = self.app.imports
        self.addCleanup(self.cleanup)
        self.path = folder / "Video đường phố.mp4"
        self.path.write_bytes(b"sample")
        self.info = VideoInfo("https://www.youtube.com/watch?v=aBcDeFgH123", "YouTube", "Đường phố",
                              (Quality("720p", "https://cdn.example.com/test.mp4", 1024),),
                              "aBcDeFgH123", "Tác giả mẫu")
        self.app.show(IMPORT_PAGE)
        self.panel.url.set(self.info.source_url)
        self.panel.folder.set(str(folder))
        self.extract.return_value = self.info
        self.transfer.return_value = DownloadResult("success", self.path)

    def cleanup(self):
        if self.panel.running:
            self.panel.cancel()
            self.finish()
        self.app.load(Project())
        self.root.update_idletasks()
        self.app.close()

    def finish(self):
        deadline = time.monotonic() + 5
        while self.panel.running and time.monotonic() < deadline:
            self.root.update()
            time.sleep(.01)
        self.assertFalse(self.panel.running)
        self.root.update_idletasks()

    def analyze(self):
        self.panel.analyze()
        self.finish()
        self.assertEqual(self.panel.quality.get(), "720p")

    def test_worker_survives_navigation_and_resets_on_url_change(self):
        threads = []

        def analyze(url, stop):
            threads.append(get_ident())
            return self.info

        self.extract.side_effect = analyze
        self.analyze()
        self.panel.download()
        self.panel.download()
        self.app.show(0)
        self.finish()
        self.app.show(IMPORT_PAGE)
        self.assertEqual(self.panel.result.path, self.path)
        self.assertNotEqual(threads[0], get_ident())
        self.transfer.assert_called_once()
        self.panel.url.set("https://media.example.com/new.mp4")
        self.root.update()
        self.assertIsNone(self.panel.info)
        self.assertIsNone(self.panel.result)

    def test_duplicate_by_video_id_can_be_declined(self):
        self.db.log_download(source_url="https://youtu.be/aBcDeFgH123", platform=self.info.platform,
                             source_video_id=self.info.source_video_id, file_path=str(self.path))
        self.analyze()
        self.panel.download()
        self.ask.assert_called_once()
        self.transfer.assert_not_called()
        self.assertFalse(self.panel.running)

    def test_cancel_and_single_worker(self):
        def wait(db, info, quality, folder, cancel, progress):
            progress(Progress(512, 1024, 1024, .5))
            cancel.wait(3)
            return DownloadResult("cancelled", message="Đã hủy tải video.")

        self.transfer.side_effect = wait
        self.analyze()
        self.panel.download()
        self.panel.analyze()
        self.panel.cancel()
        self.finish()
        self.assertIn("hủy", self.panel.notice.get())
        self.assertIsNone(self.panel.result)
        self.assertEqual(self.extract.call_count, 1)

    def test_handoff_cannot_discard_unsaved_editor(self):
        self.app.form.source.set("Nguồn cũ.mp4")
        self.app.form.author.set("Bản nháp")
        self.assertTrue(self.app.form.dirty)
        self.app.use_download(self.path, self.info.title, self.info.author, self.info.source_url)
        self.ask.assert_called_once()
        self.assertEqual(self.app.form.source.get(), "Nguồn cũ.mp4")
        self.assertEqual(self.app.form.author.get(), "Bản nháp")
        self.assertEqual(self.app.page, IMPORT_PAGE)
        self.ask.return_value = True
        with patch("ui.details_dialog", return_value=None):
            self.app.use_download(self.path, self.info.title, self.info.author, self.info.source_url)
        self.assertEqual(self.app.form.author.get(), "Bản nháp")
        self.assertEqual(self.db.stats()["projects"], 0)

    def test_editor_and_new_project_never_grant_rights(self):
        self.analyze()
        self.panel.download()
        self.finish()
        self.panel._use()
        self.assertEqual(self.app.page, 2)
        self.assertTrue(self.app.form.dirty)
        self.assertEqual(self.app.form.source.get(), str(self.path))
        self.assertIn(self.info.author, self.app.form.author.get())
        self.assertIn(self.info.source_url, self.app.form.author.get())
        self.assertTrue(all(not v.get() for v in self.app.form.flags.values()))
        self.assertEqual(self.app.form.proof.get(), "")
        self.app.load(Project())
        with patch("ui.details_dialog", return_value=("Dự án từ URL", "Mô tả")):
            self.panel._use(create=True)
        saved = Database(self.db.path).get_project(self.app.current.id)
        self.assertEqual(saved.source, str(self.path))
        self.assertTrue(all(not saved.rights[key] for key in CHECKS))
        self.assertIn(self.info.source_url, saved.rights["Nguồn / tác giả"])
        self.assertEqual(saved.name, "Dự án từ URL")
