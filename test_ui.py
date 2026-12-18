"""Luồng Tkinter với SQLite tạm, không mở hộp thoại tương tác hay dùng dữ liệu thật."""

from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import tkinter as tk
from tkinter import messagebox
import unittest
from unittest.mock import patch

from app import Studio
from database import Database, Project
from rights import CHECKS, missing
from services import parse_seconds


class StudioTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            if "no display" in str(exc).lower() or "couldn't connect to display" in str(exc).lower():
                self.skipTest(str(exc))
            raise
        self.root.withdraw()
        self.enterContext(patch.object(messagebox, "_show", return_value="no"))
        self.confirm = self.enterContext(patch.object(messagebox, "askyesno", return_value=False))
        self.warn = self.enterContext(patch.object(messagebox, "showwarning"))
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.db = Database(folder / "Dữ liệu thử.db")
        self.source = folder / "Đường phố.mp4"
        self.source.write_bytes(b"source")
        self.project = self.db.save_project(Project(name="Hà Nội", source=str(self.source)))
        self.studio = Studio(self.root, db=self.db, out=folder / "Kết quả")
        self.addCleanup(self.close_studio)
        self.studio.open_project(self.project.id)
        self.form = self.studio.form

    def close_studio(self):
        self.studio.load(Project())
        self.root.update_idletasks()
        self.studio.close()

    def fill_rights(self):
        self.form.author.set("Tác giả mẫu")
        self.form.proof.set("Tự quay, tự thu âm")
        for key in CHECKS:
            self.form.flags[key].set(True)

    def test_save_and_reopen_editor_and_rights(self):
        voice = self.source.with_name("Lời bình.wav")
        voice.touch()
        f = self.form
        f.voice.set(str(voice))
        f.start.set("1,25")
        f.duration.set("4")
        f.width.set("1080")
        f.crop.set(True)
        f.mute.set(True)
        self.studio.show(4)
        self.fill_rights()
        self.assertTrue(f.dirty)
        self.assertTrue(self.studio.save())
        self.studio.load(Project())
        self.studio.open_project(self.project.id)
        self.assertFalse(f.dirty)
        self.assertEqual((f.source.get(), f.voice.get()), (str(self.source), str(voice)))
        self.assertEqual((parse_seconds(f.start.get()), parse_seconds(f.duration.get())), (1.25, 4))
        self.assertEqual((f.width.get(), f.crop.get(), f.mute.get()), ("1080", True, True))
        self.assertEqual((f.author.get(), f.proof.get()), ("Tác giả mẫu", "Tự quay, tự thu âm"))
        self.assertTrue(all(f.flags[key].get() for key in CHECKS))

    def test_media_change_invalidates_rights(self):
        f = self.form
        for variable, new_value in ((f.voice, "Khác.wav"), (f.mute, True),
                                    (f.author, "Tác giả khác"), (f.proof, "Giấy phép")):
            self.fill_rights()
            variable.set(new_value)
            self.assertFalse(any(flag.get() for flag in f.flags.values()))
        self.fill_rights()
        f.source.set("Nguồn khác.mp4")
        self.assertEqual((f.author.get(), f.proof.get()), ("", ""))
        self.assertFalse(any(flag.get() for flag in f.flags.values()))

    def test_cancel_incomplete_rights_before_export(self):
        self.studio.export()
        self.confirm.assert_called_once()
        for key in missing({}):
            self.assertIn(key, str(self.confirm.call_args))
        self.assertFalse(self.studio.busy)
        self.assertEqual(self.db.history(), [])

    def test_missing_source_warns_and_preserves_saved_path(self):
        self.source.rename(self.source.with_name("Đã di chuyển.mp4"))
        self.studio.load(Project())
        self.studio.open_project(self.project.id)
        self.warn.assert_called_once()
        self.assertIn(self.source.name, str(self.warn.call_args))
        self.assertEqual(self.form.source.get(), str(self.source))

    def test_cancel_switch_and_reopen_current_keeps_draft(self):
        other = self.db.save_project(Project(name="Dự án thứ hai"))
        self.form.duration.set("3,5")
        with patch.object(messagebox, "askyesnocancel", return_value=None) as prompt:
            self.studio.open_project(other.id)
            prompt.assert_called_once()
        self.source.rename(self.source.with_name("Tệp đã chuyển.mp4"))
        self.studio.open_project(self.project.id)
        self.warn.assert_called_once()
        self.assertEqual(self.studio.current.id, self.project.id)
        self.assertEqual(self.form.duration.get(), "3,5")
        self.assertTrue(self.form.dirty)

    def test_create_and_rename_preserve_unsaved_configuration(self):
        with patch("ui.details_dialog", return_value=("Mùa hạ", "Bản nháp")):
            self.studio.new_project()
        key = self.studio.current.id
        self.assertEqual(self.db.get_project(key).description, "Bản nháp")
        self.form.width.set("1080")
        self.studio.show(1)
        with patch("ui.details_dialog", return_value=("Mùa thu", "Đổi tên")):
            self.studio.rename_project(key)
        self.studio.open_project(key)
        self.assertEqual(self.studio.current.name, "Mùa thu")
        self.assertEqual(self.form.width.get(), "1080")
        self.assertTrue(self.form.dirty)
        self.assertTrue(self.studio.save())
        self.assertEqual(self.db.get_project(key).width, 1080)

    def test_delete_needs_confirmation_and_keeps_video(self):
        self.studio.show(1)
        self.studio.delete_project(self.project.id)
        self.confirm.assert_called_once()
        self.assertIsNotNone(self.db.get_project(self.project.id))
        self.confirm.return_value = True
        self.studio.delete_project(self.project.id)
        self.assertIsNone(self.db.get_project(self.project.id))
        self.assertEqual(self.source.read_bytes(), b"source")

    def wait_for_export(self):
        deadline = time.monotonic() + 5
        while self.studio.busy and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertFalse(self.studio.busy)

    def test_failed_export_preserves_saved_rights_and_logs_once(self):
        self.fill_rights()
        self.assertTrue(self.studio.save())
        saved = self.db.get_project(self.project.id)
        self.form.source.set(str(self.source.with_name("Không có.mp4")))
        self.confirm.return_value = True
        with patch.object(messagebox, "showerror") as error:
            self.studio.export()
            self.studio.export()
            self.studio.delete_project(self.project.id)
            self.warn.assert_called_once()
            self.wait_for_export()
            error.assert_called_once()
        self.assertEqual(self.db.get_project(self.project.id), saved)
        self.assertEqual(self.db.stats(), {"projects": 1, "videos": 0, "success": 0, "failed": 1})
        self.assertTrue(self.form.dirty)
        self.assertTrue(self.studio.export_button.instate(["!disabled"]))

    def test_export_runs_in_worker_and_returns_to_tk(self):
        self.fill_rights()
        threads = []

        def render(source, folder, **options):
            threads.append(threading.get_ident())
            folder.mkdir(exist_ok=True)
            video = folder / "Bản xuất.mp4"
            video.write_bytes(b"video")
            return video

        with patch("engine.render", side_effect=render), patch.object(messagebox, "showinfo") as done:
            self.studio.export()
            self.assertTrue(self.studio.busy)
            self.wait_for_export()
            done.assert_called_once()
        self.confirm.assert_not_called()
        self.assertEqual(len(threads), 1)
        self.assertNotEqual(threads[0], threading.get_ident())
        self.assertEqual(self.db.stats()["success"], 1)
