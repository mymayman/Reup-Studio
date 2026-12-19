"""Trang nhập URL. Chỉ luồng Tk đọc và thay đổi widget."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from threading import Event
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from urllib.parse import urlsplit

import downloader
from net_safety import Cancelled, NetworkError
from source_service import SourceError, analyze
from ui import (FIELD, GREEN, IMPORT_PAGE, LINK, MUTED, RED, Card, button,
                empty_state, frame, icon, label)
from views import header, table, date_text


DEFAULT_FOLDER = Path(__file__).resolve().parent / "downloads"
STATES = {"success": "Đã tải", "failed": "Lỗi", "cancelled": "Đã hủy", "duplicate": "Trùng tệp"}


def size_text(value):
    if value is None:
        return "Chưa rõ"
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{value:.0f} B"
        value /= 1024


def time_text(value):
    if value is None:
        return "—"
    minutes, seconds = divmod(round(value), 60)
    hours, minutes = divmod(minutes, 60)
    return (f"{hours}:" if hours else "") + f"{minutes:02d}:{seconds:02d}"


class ImportPage:
    def __init__(self, app):
        self.app, self.root = app, app.root
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="nhap-video")
        self.readings = deque(maxlen=1)
        self.url = tk.StringVar(self.root)
        self.folder = tk.StringVar(self.root, value=str(DEFAULT_FOLDER))
        self.quality = tk.StringVar(self.root)
        self.notice = tk.StringVar(self.root)
        self.url.trace_add("write", self._invalidate)
        self.info = self.result = self.job = None
        self.history = self.close_when_done = False
        self.error = False
        self.stop = Event()

    @property
    def running(self):
        return self.job is not None

    def _redraw(self):
        if self.app.page == IMPORT_PAGE:
            self.app.show(IMPORT_PAGE)

    def _invalidate(self, *_):
        if not self.running:
            needs_update = self.info is not None
            self.info = self.result = None
            self.quality.set("")
            self.notice.set("")
            if needs_update and self.app.page == IMPORT_PAGE:
                self.root.after_idle(self._redraw)

    def _paste(self):
        try:
            self.url.set(self.root.clipboard_get().strip())
        except tk.TclError:
            self._notice("Bộ nhớ tạm chưa có văn bản.", True)

    def _notice(self, text, error=False):
        self.error = error
        self.notice.set(text)
        if self.app.page == IMPORT_PAGE and not self.history:
            self.note.configure(foreground=RED if error else (GREEN if self.result else LINK))

    def _choose_folder(self):
        folder = filedialog.askdirectory(parent=self.root, title="Chọn thư mục lưu video",
                                         initialdir=self.folder.get())
        if folder:
            self.folder.set(str(Path(folder)))

    def _toggle_history(self):
        self.history = not self.history
        self._redraw()

    def render(self, parent):
        if self.history:
            self._render_history(parent)
            return
        header(parent, "Nhập video", "Chỉ tải video bạn được phép sử dụng. Mỗi lần một video, tối đa 1 GiB.",
               [("Lịch sử tải", self._toggle_history, "Default")])
        link = Card(parent, 16)
        link.pack(fill="x", pady=(0, 14))
        label(link.body, "Liên kết video", 15, bold=True).pack(anchor="w", pady=(0, 8))
        line = frame(link.body)
        line.pack(fill="x")
        for caption, command, kind in (("Phân tích", self.analyze, "Primary"),
                                       ("Xóa", lambda: self.url.set(""), "Link"),
                                       ("Dán", self._paste, "Default")):
            control = button(line, caption, command, kind)
            control.pack(side="right", padx=(6, 0))
            if self.running:
                control.state(["disabled"])
        entry = ttk.Entry(line, textvariable=self.url, width=16)
        entry.pack(side="left", expand=True, fill="x")
        if self.running:
            entry.state(["readonly"])
        else:
            entry.bind("<Return>", lambda e: self.analyze())
            entry.focus_set()
            entry.icursor("end")
            entry.xview_moveto(1)

        preview = Card(parent, 16)
        preview.pack(fill="x", pady=(0, 14))
        pic = frame(preview.body, FIELD, width=196, height=110)
        pic.pack(side="left", padx=(0, 18))
        pic.pack_propagate(False)
        info = self.info
        if info and info.thumbnail:
            image = tk.PhotoImage(master=self.root, data=info.thumbnail)
            thumb = label(pic, image=image)
            thumb.image = image
            thumb.pack(expand=True)
        else:
            icon(pic, "\ue714", MUTED, FIELD, 30).pack(expand=True)
        description = frame(preview.body)
        description.pack(side="left", fill="both", expand=True)
        if info:
            label(description, info.title, 17, bold=True, width=1).pack(fill="x")
            label(description, f"{info.platform}    •    {info.author or 'Chưa rõ tác giả'}",
                  14, LINK, width=1).pack(fill="x", pady=4)
            self.spec = label(description, color=MUTED, width=1)
            self.spec.pack(fill="x")
            self._describe()
            label(description, info.source_url, 13, MUTED, width=1).pack(fill="x", pady=(6, 0))
        else:
            label(description, "Thông tin video", 17, bold=True).pack(anchor="w", pady=(12, 6))
            label(description, "Dán URL HTTP hoặc HTTPS rồi chọn Phân tích.\n"
                  "Chất lượng khả dụng sẽ xuất hiện sau khi kiểm tra nguồn.",
                  14, MUTED, justify="left", wraplength=405).pack(anchor="w")

        panel = Card(parent, 16)
        panel.pack(fill="both", expand=True)
        options = frame(panel.body)
        options.pack(fill="x")
        options.columnconfigure(1, weight=1)
        label(options, "Chất lượng", 14, MUTED).grid(row=0, column=0, sticky="w", pady=(0, 5))
        label(options, "Thư mục lưu", 14, MUTED).grid(row=0, column=1, sticky="w", pady=(0, 5))
        choices = [q.label for q in info.qualities] if info else []
        combo = ttk.Combobox(options, textvariable=self.quality, values=choices, state="readonly", width=19)
        combo.grid(row=1, column=0, padx=(0, 12))
        combo.bind("<<ComboboxSelected>>", self._describe)
        combo.bind("<MouseWheel>", lambda e: "break")
        if not info or self.running or self.result:
            combo.state(["disabled"])
        path = ttk.Entry(options, textvariable=self.folder, state="readonly", width=14)
        path.grid(row=1, column=1, sticky="ew")
        choose = button(options, "Chọn thư mục", self._choose_folder)
        choose.grid(row=1, column=2, padx=(10, 0))
        if self.running or self.result:
            choose.state(["disabled"])
        self.bar = ttk.Progressbar(panel.body, maximum=100)
        self.bar.pack(fill="x", pady=(16, 6))
        self.stats = label(panel.body, size=13, color=MUTED)
        self.stats.pack(anchor="w")
        self._progress()
        self.note = label(panel.body, textvariable=self.notice, color=RED if self.error else LINK,
                          wraplength=625, justify="left")
        self.note.pack(fill="x", pady=(6, 8))
        actions = frame(panel.body)
        actions.pack(side="bottom", fill="x")
        if self.result:
            self.note.configure(foreground=GREEN)
            button(actions, "Tạo dự án từ video", lambda: self._use(True), "Primary").pack(side="right")
            button(actions, "Chuyển sang biên tập", self._use).pack(side="right", padx=8)
            button(actions, "Mở thư mục", self._open_folder).pack(side="right")
        else:
            start = button(actions, "Tải video", self.download, "Primary")
            start.pack(side="right")
            if not info or self.running:
                start.state(["disabled"])
            abort = button(actions, "Hủy", self.cancel, "Danger")
            abort.pack(side="right", padx=8)
            if not self.running or self.stop.is_set():
                abort.state(["disabled"])

    def _describe(self, event=None):
        if self.info:
            selected = self._selected()
            details = (f"Thời lượng  {time_text(self.info.duration)}     •     "
                       f"{selected.label}     •     Dự kiến  {size_text(selected.size)}")
            self.spec.configure(text=details)

    def _selected(self):
        return next(q for q in self.info.qualities if q.label == self.quality.get())

    def _progress(self):
        reading = self.readings[-1] if self.readings and (self.running or self.result) else None
        total = reading.total if reading else None
        percent = min(99, int(reading.received * 100 / total)) if total else 0
        if self.result:
            percent = 100
        if self.running and not total:
            if self.bar.cget("mode") != "indeterminate":
                self.bar.configure(mode="indeterminate")
                self.bar.start(25)
        else:
            self.bar.stop()
            self.bar.configure(mode="determinate", value=percent)
        amount = f"{percent}%" if not self.running or total else "— %"
        if reading:
            amount += f"   •   {size_text(reading.received)}"
        speed = size_text(reading.speed) + "/s" if reading and self.running else "—"
        eta = time_text(reading.eta) if reading and self.running else "—"
        self.stats.configure(text=f"{amount}      Tốc độ  {speed}      Còn lại  {eta}")

    def _start(self, operation, function, *args):
        self.stop = Event()
        self.readings.clear()
        self.result = None
        self.error = False
        self.operation = operation
        self.notice.set("Đang phân tích nguồn…" if operation == "analyze" else "Đang tải và kiểm tra video…")
        if operation == "analyze":
            self.job = self.worker.submit(function, *args, self.stop)
        else:
            self.job = self.worker.submit(function, *args, self.stop, self.readings.append)
        self._redraw()
        self.root.after(120, self._poll)

    def analyze(self):
        if self.running:
            return
        if not self.url.get().strip():
            self._notice("Hãy nhập đường dẫn tới một video.", True)
            return
        self.info = None
        self.quality.set("")
        self._start("analyze", analyze, self.url.get().strip())

    def download(self):
        if self.running or not self.info:
            return
        if self.app.busy:
            self._notice("Hãy chờ xuất video xong trước khi tải.", True)
            return
        # Không lấy riêng tên miền hoặc endpoint chung làm định danh video.
        source = self.info.source_url
        path = urlsplit(source).path.rstrip("/")
        if not path or (path in ("/file", "/download", "/watch") and not urlsplit(source).query):
            source = ""
        previous = self.app.db.find_download(source_url=source,
                                             source_video_id=self.info.source_video_id,
                                             platform=self.info.platform)
        if previous and not messagebox.askyesno(
                "Video đã từng được tải", "Đã có URL hoặc mã video này trong lịch sử tải.\n\n"
                "Vẫn tải để kiểm tra nội dung? Tệp cũ sẽ được giữ nguyên.",
                default="no", parent=self.root):
            return
        self._start("download", downloader.download, self.app.db, self.info,
                    self._selected(), Path(self.folder.get()))

    def cancel(self):
        if self.running:
            self.stop.set()
            self._notice("Đang hủy… Hãy chờ kết nối dừng và tệp tạm được dọn.")

    def _poll(self):
        if not self.job.done():
            if self.app.page == IMPORT_PAGE and not self.history:
                self._progress()
            self.root.after(120, self._poll)
            return
        job, self.job = self.job, None
        try:
            value = job.result()
            if self.operation == "analyze":
                self.info = value
                self.quality.set(value.qualities[0].label)
                self.notice.set("Đã phân tích. Chọn chất lượng và thư mục lưu trước khi tải.")
            else:
                self.result = value if value.path else None
                self.error = value.status == "failed"
                self.notice.set(value.message or f"Đã lưu {value.path.name}")
        except Cancelled:
            self.notice.set("Đã hủy phân tích.")
        except (NetworkError, SourceError) as exc:
            self.error = True
            self.notice.set(str(exc))
        except Exception:
            self.error = True
            self.notice.set("Không xử lý được video. Kiểm tra liên kết, kết nối và quyền ghi thư mục.")
        self._redraw()
        if self.close_when_done:
            self.close_when_done = False
            self.app.close()

    def _use(self, create=False):
        self.app.use_download(self.result.path, self.info.title, self.info.author,
                              self.info.source_url, create=create)

    def _open_folder(self):
        folder = self.result.path.parent
        if folder.is_dir():
            os.startfile(str(folder))
        else:
            self._notice("Thư mục tải không còn tồn tại.", True)

    def _render_history(self, parent):
        header(parent, "Lịch sử tải", "50 lần tải gần nhất trên máy này.",
               [("Về nhập video", self._toggle_history, "Default")])
        box = Card(parent)
        box.pack(fill="both", expand=True)
        records = {r["id"]: r for r in self.app.db.download_history()}
        if not records:
            empty_state(box.body, "Chưa có lần tải nào", "Kết quả tải video sẽ được lưu ở đây.")
            return

        def details(key):
            record = records[key]
            fields = [record["title"], record["author"], record["source_url"],
                      record["resolution"], record["file_path"], record["error_message"]]
            messagebox.showinfo("Chi tiết lần tải", "\n\n".join(filter(None, fields)), parent=self.root)

        def edit(key):
            row = records[key]
            if not row["file_path"]:
                messagebox.showinfo("Chưa có video", "Lần tải này chưa tạo tệp.", parent=self.root)
                return
            self.app.use_download(row["file_path"], row["title"], row["author"], row["source_url"])

        rows = [(r["id"], (date_text(r["completed_at"]), r["title"], r["platform"], STATES[r["status"]]),
                 r["status"]) for r in records.values()]
        table(box.body, [("Thời điểm", 160), ("Video", 220), ("Nguồn", 120), ("Kết quả", 100)],
              rows, details, [("Xem chi tiết", details, "Default"), ("Biên tập video", edit, "Default")])

    def shutdown(self):
        self.worker.shutdown(wait=False)
