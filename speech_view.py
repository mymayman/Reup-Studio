"""Modal SRT editor. Tk work stays on the main thread."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import speech
from services import parse_seconds
from ui import BG, FIELD, MUTED, TEXT, button, frame, label


def open_speech(app):
    f = app.form
    source = f.source.get().strip()
    if app.busy or app.imports.running:
        return messagebox.showinfo("AI", "Hãy đợi tác vụ hiện tại hoàn tất.")
    if not Path(source).is_file():
        return messagebox.showinfo("AI", "Chọn video nguồn trước.")
    try:
        start, duration = map(parse_seconds, (f.start.get(), f.duration.get()))
    except ValueError as exc:
        return messagebox.showerror("Thời gian", str(exc))

    win = tk.Toplevel(app.root, bg=BG)
    win.title("Phụ đề và lồng tiếng • Reup Studio")
    win.transient(app.root)
    win.geometry("790x495")
    win.minsize(735, 400)
    win.wait_visibility()
    win.grab_set()
    panel = frame(win, BG)
    panel.pack(fill="both", expand=True, padx=16, pady=14)
    label(panel, "Phụ đề và lồng tiếng", 21, TEXT, True).pack(anchor="w")
    status = tk.StringVar(win, "Mốc 00:00 tính từ đầu đoạn cắt. Chọn ngôn ngữ nguồn hoặc mở SRT.")
    label(panel, color=MUTED, textvariable=status, wraplength=690).pack(anchor="w", pady=7)
    tools = frame(panel, BG)
    tools.pack(fill="x")
    languages = {"Tiếng Trung": "zh", "Tự nhận": None, "Tiếng Việt": "vi", "Tiếng Anh": "en"}
    lang = ttk.Combobox(tools, values=list(languages), state="readonly", width=13)
    lang.current(0)
    lang.pack(side="left", padx=(0, 6))
    foot = frame(panel, BG)
    foot.pack(side="bottom", fill="x")
    edit = tk.Text(panel, autoseparators=False, bg=FIELD, fg=TEXT, insertbackground=TEXT, wrap="word",
                   font=("Segoe UI", 11), undo=True, height=8, padx=10, pady=8)
    scroll = ttk.Scrollbar(panel, command=edit.yview)
    edit.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y", pady=10)
    edit.pack(fill="both", expand=True, pady=10)
    controls = []
    running = False

    def replace(rows):
        edit.edit_separator()
        edit.delete("1.0", "end")
        edit.insert("1.0", speech.srt(rows))
        edit.edit_separator()
        status.set(f"{len(rows)} đoạn • Kiểm tra câu chữ và thời gian trước khi tạo giọng.")

    def read():
        return speech.parse(edit.get("1.0", "end-1c"))

    def load():
        path = filedialog.askopenfilename(parent=win, filetypes=[("SubRip", "*.srt")])
        if path:
            replace(speech.parse(Path(path).read_text(encoding="utf-8-sig")))

    def save():
        text = speech.srt(read())
        path = filedialog.asksaveasfilename(parent=win, defaultextension=".srt",
                                           filetypes=[("SubRip", "*.srt")])
        if path:
            Path(path).write_text(text, encoding="utf-8")
            status.set("Đã lưu " + Path(path).name)

    def apply(path):
        f.voice.set(str(path))
        app.status.set("Đã gắn WAV và phụ đề. Rà soát quyền rồi lưu dự án hoặc xuất MP4.")
        win.destroy()

    def run(fn, callback, *args):
        nonlocal running
        job = app.pool.submit(fn, *args)
        running = True
        status.set("Đang xử lý trên CPU… Vui lòng đợi.")
        edit.configure(state="disabled")
        for control in controls:
            control.state(["disabled"])

        def poll():
            nonlocal running
            if not job.done():
                win.after(200, poll)
                return
            running = False
            edit.configure(state="normal")
            for control in controls:
                control.state(["!disabled"])
            try:
                callback(job.result())
            except Exception as exc:
                status.set("Chưa hoàn tất. Nội dung đang sửa vẫn được giữ.")
                messagebox.showerror("AI", str(exc)[:450], parent=win)
        poll()

    def safe(fn):
        try:
            fn()
        except (ValueError, OSError, tk.TclError) as exc:
            messagebox.showerror("Phụ đề", str(exc), parent=win)

    def speak():
        rows = read()
        if f.voice.get() and not messagebox.askyesno("Lời bình", "Thay lựa chọn lời bình hiện tại?", parent=win):
            return
        run(speech.synthesize, apply, rows, source, start, duration)

    for bar, name, fn in [
        (tools, "Nhận dạng", lambda: run(speech.transcribe, replace, source, start, duration, languages[lang.get()])),
        (tools, "Dịch sang Việt", lambda: run(speech.generate, replace, read())),
        (tools, "Viết lại", lambda: run(speech.generate, replace, read(), True)),
        (tools, "Hoàn tác", edit.edit_undo),
        (foot, "Mở SRT", load), (foot, "Lưu SRT", save),
        (foot, "Tạo giọng Việt + gắn phụ đề", speak)
    ]:
        control = button(bar, name, lambda action=fn: safe(action), "Primary" if fn is speak else "Default")
        control.pack(side="right" if fn is speak else "left", padx=3)
        controls.append(control)
    win.protocol("WM_DELETE_WINDOW", lambda: None if running else win.destroy())
    voice = Path(f.voice.get())
    if voice.name == "reup_vi.wav" and voice.with_suffix(".srt").is_file():
        safe(lambda: replace(speech.parse(voice.with_suffix(".srt").read_text(encoding="utf-8"))))
