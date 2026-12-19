"""Điểm khởi chạy và điều phối giao diện Reup Studio."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
import sqlite3
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from database import Database, Project
from download_view import ImportPage
from rights import CHECKS, missing
from services import export_video, missing_files, parse_seconds
import ui
from views import PRESENTERS

EXPORTS = Path(__file__).resolve().parent / "exports"
AUTHOR, PROOF = "Nguồn / tác giả", "Căn cứ / bằng chứng"


class EditorForm:
    """Biến Tk dùng chung giữa trang biên tập và trang quyền sử dụng."""
    def __init__(self, root):
        self.source, self.voice = tk.StringVar(root), tk.StringVar(root)
        self.start, self.duration = tk.StringVar(root), tk.StringVar(root)
        self.width = tk.StringVar(root)
        self.crop, self.mute = tk.BooleanVar(root), tk.BooleanVar(root)
        self.author, self.proof = tk.StringVar(root), tk.StringVar(root)
        self.flags = {k: tk.BooleanVar(root) for k in CHECKS}
        self.summary, self.caption = tk.StringVar(root), tk.StringVar(root)
        self.loading = False
        for var in (self.source, self.voice, self.start, self.duration, self.width,
                    self.crop, self.mute, self.author, self.proof, *self.flags.values()):
            var.trace_add("write", lambda *_, v=var: self.changed(v))

    def restore(self, project):
        self.loading = True
        try:
            self.name = project.name
            for key in ("source", "voice", "width", "crop", "mute"):
                getattr(self, key).set(getattr(project, key))
            for key in ("start", "duration"):
                value = getattr(project, key)
                getattr(self, key).set(str(value).removesuffix(".0").replace(".", ","))
            self.author.set(project.rights.get(AUTHOR, ""))
            self.proof.set(project.rights.get(PROOF, ""))
            for key, var in self.flags.items():
                var.set(project.rights.get(key, False))
            self.dirty = False
        finally:
            self.loading = False
        self.refresh()

    def changed(self, var):
        if self.loading:
            return
        self.dirty = True
        self.loading = True
        try:
            if var is self.source:
                self.author.set("")
                self.proof.set("")
            if var in (self.source, self.voice, self.mute, self.author, self.proof):
                for flag in self.flags.values():
                    flag.set(False)
        finally:
            self.loading = False
        self.refresh()

    def refresh(self):
        pending = len(missing(self.record()))
        self.summary.set(f"Còn {pending} mục cần kiểm tra" if pending else "Đã điền đủ (tự khai)")
        title = self.name or "Biên tập nhanh"
        self.caption.set(("Chưa lưu   •   " if self.dirty else "") + title)

    def record(self):
        return {AUTHOR: self.author.get().strip(), PROOF: self.proof.get().strip(),
                **{key: var.get() for key, var in self.flags.items()}}

    def snapshot(self, project):
        return replace(project, source=self.source.get().strip(), voice=self.voice.get().strip(),
                       start=parse_seconds(self.start.get()), duration=parse_seconds(self.duration.get()),
                       width=int(self.width.get()), crop=self.crop.get(), mute=self.mute.get(),
                       rights=self.record())


class Studio:
    def __init__(self, root, db, out=EXPORTS):
        self.root, self.db, self.out = root, db, Path(out)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.export_button = None
        root.title("Reup Studio  •  0.4 + AI beta")
        root.minsize(960, 540)
        w = min(1200, root.winfo_screenwidth() - 60)
        h = min(724, root.winfo_screenheight() - 100)
        root.geometry(f"{w}x{h}")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.report_callback_exception = self.report_error
        ui.theme(root)
        self.nav = ui.sidebar(root, self.show)
        self.work = ui.frame(root, ui.BG)
        self.work.pack(fill="both", expand=True)
        self.progress = ui.frame(self.work, ui.SIDE)
        ui.label(self.progress, "Đang dựng video…", 13, ui.LINK).pack(side="left", padx=18, pady=9)
        self.bar = ttk.Progressbar(self.progress, mode="indeterminate")
        self.bar.pack(side="left", fill="x", expand=True, padx=(0, 18))
        self.area = ui.ScrollArea(self.work)
        self.area.pack(fill="both", expand=True)
        self.status = tk.StringVar(root)
        self.form = EditorForm(root)
        self.form.source.trace_add("write", self.source_changed)
        self.imports = ImportPage(self)
        self.load(Project())
        self.show(0)
        root.bind("<Control-s>", self.save_shortcut)

    def report_error(self, exc_type, error, tb):
        messagebox.showerror("Không thể thực hiện thao tác", str(error), parent=self.root)

    def source_changed(self, *_):
        if not self.busy and not self.form.loading:
            self.status.set("Đã thay đổi video nguồn. Hãy rà soát quyền." if self.form.source.get()
                            else "Chọn video bạn có quyền sử dụng.")

    def show(self, index):
        for i, (item, symbol) in self.nav.items():
            active = i == index
            item.configure(style="Current.TButton" if active else "Nav.TButton")
            symbol.configure(bg="#1B3357" if active else ui.SIDE, fg=ui.LINK if active else ui.MUTED)
        self.page = index
        self.export_button = None
        body = self.area.clear()
        PRESENTERS[index](body, self)
        self.root.update_idletasks()
        self.area.resize()

    def load(self, project):
        self.current = project
        self.form.restore(project)
        self.status.set("Chọn video bạn có quyền sử dụng." if not project.source else "Sẵn sàng biên tập.")

    def can_replace(self):
        if self.busy:
            messagebox.showinfo("Đang xuất", "Hãy chờ xuất xong trước khi đóng hoặc chuyển dự án.",
                                parent=self.root)
            return False
        if not self.form.dirty:
            return True
        choice = messagebox.askyesnocancel(
            "Thay đổi chưa lưu", "Bạn có muốn lưu các thay đổi vào dự án trước khi tiếp tục?",
            parent=self.root)
        return choice is False or (choice is True and self.save())

    def quick_edit(self):
        if self.current.id is None or self.can_replace():
            if self.current.id is not None:
                self.load(Project())
            self.show(2)

    def use_download(self, path, title, author, source_url, *, create=False):
        if self.busy:
            messagebox.showinfo("Đang xuất", "Hãy chờ xuất xong trước khi mở video.", parent=self.root)
            return
        if not Path(path).is_file():
            messagebox.showwarning("Không tìm thấy tệp", "Video đã bị di chuyển hoặc xóa.", parent=self.root)
            return
        if self.form.dirty:
            if not messagebox.askyesno("Thay đổi chưa lưu",
                    "Lưu dự án đang chỉnh sửa trước khi mở video mới? Chọn Không để giữ nguyên bản nháp.",
                    default="no", parent=self.root) or not self.save():
                return
        record = {AUTHOR: " • ".join(filter(None, (author, source_url))), PROOF: "",
                  **dict.fromkeys(CHECKS, False)}
        project = Project(source=str(path), rights=record)
        if create:
            details = ui.details_dialog(self.root, "Tạo dự án từ video", title)
            if not details:
                return
            project = self.db.save_project(replace(project, name=details[0], description=details[1]))
        self.load(project)
        self.form.dirty = not create
        self.form.refresh()
        self.status.set("Đã nhập video. Hãy rà soát quyền sử dụng.")
        self.show(2)

    def new_project(self):
        if self.can_replace():
            details = ui.details_dialog(self.root, "Tạo dự án mới")
            if details:
                name, description = details
                self.load(self.db.save_project(Project(name=name, description=description)))
                self.show(2)

    def open_project(self, key):
        if key == self.current.id:
            self.show(2)
            self.warn_missing(Project(source=self.form.source.get(), voice=self.form.voice.get()))
            return
        if not self.can_replace():
            return
        project = self.db.get_project(key)
        if project is None:
            self.show(1)
            messagebox.showwarning("Dự án", "Dự án không còn tồn tại.", parent=self.root)
            return
        self.load(project)
        self.show(2)
        self.warn_missing(project)

    def warn_missing(self, project):
        absent = missing_files(project)
        if absent:
            self.status.set("Thiếu tệp. Hãy chọn lại đường dẫn.")
            messagebox.showwarning("Không tìm thấy tệp",
                                   "Hãy chọn lại tệp đã di chuyển hoặc bị xóa.\n\n" + "\n".join(absent),
                                   parent=self.root)

    def rename_project(self, key):
        project = self.db.get_project(key)
        if project is None:
            self.show(1)
            return
        details = ui.details_dialog(self.root, "Đổi tên và mô tả", project.name, project.description)
        if details:
            saved = self.db.save_project(replace(project, name=details[0], description=details[1]))
            if key == self.current.id:
                self.current = saved
                self.form.name = saved.name
                self.form.refresh()
            self.show(1)

    def delete_project(self, key):
        if self.busy and key == self.current.id:
            messagebox.showwarning("Đang xuất", "Không thể xóa dự án đang xuất.", parent=self.root)
            return
        project = self.db.get_project(key)
        if project is None:
            self.show(1)
            return
        if messagebox.askyesno("Xóa dự án", f"Xóa “{project.name}”, cấu hình và hồ sơ quyền của dự án?"
                               "\n\nVideo gốc, lời bình, tệp đã xuất và lịch sử vẫn được giữ.",
                               icon="warning", default="no", parent=self.root):
            self.db.delete_project(key)
            if key == self.current.id:
                self.load(Project())
            self.show(1)

    def save_shortcut(self, event):
        if self.page in (2, 4):
            self.save()
        return "break"

    def save(self):
        creating = self.current.id is None
        try:
            project = self.form.snapshot(self.current)
            if project.id is None:
                details = ui.details_dialog(self.root, "Lưu thành dự án mới")
                if not details:
                    return False
                project = replace(project, name=details[0], description=details[1])
            self.current = self.db.save_project(project)
        except (ValueError, sqlite3.Error, OSError) as exc:
            messagebox.showerror("Không thể lưu dự án", str(exc), parent=self.root)
            return False
        self.form.name = self.current.name
        self.form.dirty = False
        self.form.refresh()
        self.status.set("Đã lưu dự án.")
        if creating and self.page == 2:
            self.show(2)
        return True

    def choose(self, var):
        path = filedialog.askopenfilename(parent=self.root,
                                           title="Chọn video nguồn" if var is self.form.source else "Chọn lời bình")
        if path and path != var.get():
            var.set(path)

    def open_folder(self):
        self.out.mkdir(exist_ok=True, parents=True)
        os.startfile(str(self.out))

    def show_record(self, row):
        result = "Thành công" if row["status"] == "success" else "Thất bại"
        lines = [row["project_name"] or "Biên tập nhanh", result]
        lines.extend(row[key] for key in ("video_path", "json_path", "error") if row[key])
        messagebox.showinfo("Chi tiết lần xuất", "\n\n".join(lines), parent=self.root)

    def export(self):
        if self.busy:
            return
        if self.imports.running:
            messagebox.showinfo("Đang nhập video", "Hãy chờ nhập xong hoặc hủy tải trước khi xuất.",
                                parent=self.root)
            return
        try:
            project = self.form.snapshot(self.current)
        except ValueError as exc:
            messagebox.showerror("Thông số biên tập", str(exc), parent=self.root)
            return
        if not project.source:
            messagebox.showerror("Thiếu video", "Hãy chọn video nguồn.", parent=self.root)
            return
        pending = missing(project.rights)
        if pending and not messagebox.askyesno(
                "Chưa đủ thông tin", "Cần kiểm tra\n• " + "\n• ".join(pending)
                + "\n\nVẫn xuất để xem thử?", default="no", parent=self.root):
            return
        # Lần xuất dùng một bản chụp. Chỉ nút Lưu mới thay đổi dự án trên đĩa.
        self.busy = True
        if self.export_button:
            self.export_button.state(["disabled"])
        self.status.set("Đang xuất MP4…")
        self.progress.pack(side="bottom", fill="x", before=self.area)
        self.bar.start(14)
        job = self.pool.submit(export_video, self.db, project, self.out)
        self.root.after(120, self.check, job)

    def check(self, job):
        if not job.done():
            self.root.after(120, self.check, job)
            return
        self.busy = False
        self.bar.stop()
        self.progress.pack_forget()
        if self.export_button:
            self.export_button.state(["!disabled"])
        try:
            result = job.result()
        except Exception as exc:
            self.status.set("Xuất thất bại.")
            messagebox.showerror("Lỗi xuất video", str(exc), parent=self.root)
            return
        if self.page in (0, 3):
            self.show(self.page)
        if result.error:
            self.status.set("Xuất chưa hoàn tất." if result.video else "Xuất thất bại.")
            messagebox.showerror("Lỗi xuất video", result.error, parent=self.root)
        else:
            self.status.set(f"Đã xuất {result.video.name} và JSON.")
            messagebox.showinfo("Xuất thành công",
                                f"Đã lưu MP4 và hồ sơ quyền.\n\n{result.video}\n{result.report}",
                                parent=self.root)

    def close(self):
        if self.imports.running:
            if messagebox.askyesno("Đang nhập video", "Hủy tác vụ và đóng sau khi dọn tệp tạm?",
                                    default="no", parent=self.root):
                self.imports.close_when_done = True
                self.imports.cancel()
            return
        if self.can_replace():
            self.imports.shutdown()
            self.pool.shutdown(wait=False)
            self.root.destroy()


def main():
    root = tk.Tk()
    root.withdraw()
    try:
        Studio(root, Database())
    except (OSError, sqlite3.Error, ValueError) as exc:
        messagebox.showerror("Không mở được Reup Studio", str(exc), parent=root)
        root.destroy()
        return
    root.deiconify()
    root.mainloop()


if __name__ == "__main__":
    main()
