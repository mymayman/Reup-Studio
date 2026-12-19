"""Các trang của Reup Studio. Trạng thái biên tập được giữ ở app.py."""
from datetime import datetime
from speech_view import open_speech
from pathlib import Path
from tkinter import ttk

from ui import (BG, GREEN, LINE, LINK, MUTED, RED, PAGES, Card,
                button, empty_state, frame, icon, label)


def header(parent, title, subtitle="", actions=()):
    row = frame(parent, BG)
    row.pack(fill="x", pady=(0, 22))
    for caption, command, kind in reversed(actions):
        button(row, caption, command, kind).pack(side="right", padx=(10, 0))
    label(row, title, 28, bold=True).pack(anchor="w")
    if isinstance(subtitle, str):
        label(row, subtitle, 14, MUTED).pack(anchor="w", pady=(5, 0))
    else:
        label(row, color=MUTED, textvariable=subtitle, width=1).pack(fill="x", pady=(5, 0))


def date_text(iso):
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y   %H:%M")


def table(parent, columns, rows, on_open, actions, height=5):
    bar = frame(parent)
    bar.pack(side="bottom", fill="x", pady=(14, 0))
    area = frame(parent)
    area.pack(fill="both", expand=True)
    tree = ttk.Treeview(area, columns=[name for name, _ in columns], show="headings",
                        selectmode="browse", height=height)
    for name, width in columns:
        tree.heading(name, text=name, anchor="w")
        tree.column(name, width=width, minwidth=65, anchor="w")
    tree.tag_configure("failed", foreground=RED)
    tree.tag_configure("success", foreground=GREEN)
    for key, values, tag in rows:
        tree.insert("", "end", iid=str(key), values=values, tags=(tag,))
    if len(rows) > height:
        scroll = ttk.Scrollbar(area, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
    tree.pack(fill="both", expand=True)
    first = tree.get_children()[0]
    tree.selection_set(first)
    tree.focus(first)

    def chosen(action):
        if tree.selection():
            action(int(tree.selection()[0]))

    tree.bind("<Double-1>", lambda e: chosen(on_open) if tree.identify_row(e.y) else None)
    tree.bind("<Return>", lambda e: chosen(on_open))
    for text, action, style in actions:
        button(bar, text, lambda f=action: chosen(f), style).pack(side="left", padx=(0, 10))


def project_table(parent, app, projects, recent=False):
    if not projects:
        empty_state(parent, "Chưa có dự án nào",
                    "Tạo dự án để lưu tệp nguồn, cấu hình biên tập và thông tin quyền.",
                    app.quick_edit)
        return
    rows = [(p.id, (p.name, Path(p.source).name or "Chưa chọn video", date_text(p.updated_at)), "")
            for p in projects]
    actions = [("Mở dự án", app.open_project, "Default" if recent else "Primary")]
    if not recent:
        actions += [("Đổi tên và mô tả", app.rename_project, "Default"),
                    ("Xóa dự án", app.delete_project, "Danger")]
    table(parent, [("Tên dự án", 230), ("Video nguồn", 220), ("Cập nhật", 160)],
          rows, app.open_project, actions)


def dashboard(parent, app):
    stats = app.db.stats()
    recent = app.db.list_projects(limit=5)
    header(parent, PAGES[0], "Theo dõi dự án và kết quả xuất video trên máy này.",
           [("＋  Tạo dự án mới", app.new_project, "Primary")])
    metrics = frame(parent, BG)
    metrics.pack(fill="x", pady=(0, 20))
    items = (
        ("projects", "Tổng số dự án", "\ue838", LINK, "#233E63"),
        ("videos", "Video đã xuất", "\ue714", "#B5A0FF", "#3A3159"),
        ("success", "Xuất thành công", "\ue930", GREEN, "#193F3B"),
        ("failed", "Xuất thất bại", "\ue783", RED, "#482D3B"),
    )
    for i, (key, caption, glyph, color, tint) in enumerate(items):
        metrics.columnconfigure(i, weight=1, uniform="stat")
        card = Card(metrics, 16)
        card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 7, 0 if i == 3 else 7))
        box = card.body
        symbol = icon(box, glyph, color, tint, 19)
        symbol.configure(padx=9, pady=9)
        symbol.place(relx=1, rely=1, anchor="se")
        label(box, caption, 13, MUTED).pack(anchor="w")
        label(box, str(stats[key]), 30, bold=True).pack(anchor="w", pady=(4, 0))

    panel = Card(parent, 22)
    panel.pack(fill="both", expand=True)
    title = frame(panel.body)
    title.pack(fill="x", pady=(0, 12))
    label(title, "Dự án gần đây", 19, bold=True).pack(side="left")
    button(title, "Tất cả dự án   →", lambda: app.show(1), "Link").pack(side="right")
    frame(panel.body, LINE, height=1).pack(fill="x", pady=(0, 8))
    project_table(panel.body, app, recent, recent=True)


def projects(parent, app):
    data = app.db.list_projects()
    header(parent, PAGES[1], "Mở lại, đổi tên hoặc quản lý các dự án đã lưu.",
           [("＋  Tạo dự án mới", app.new_project, "Primary")])
    panel = Card(parent)
    panel.pack(fill="both", expand=True)
    project_table(panel.body, app, data)


def history(parent, app):
    exports = app.db.history()
    header(parent, PAGES[3], "Kết quả các lần xuất được ghi nhận từ phiên bản 0.3.",
           [("Mở thư mục xuất", app.open_folder, "Default")])
    panel = Card(parent)
    panel.pack(fill="both", expand=True)
    if not exports:
        empty_state(panel.body, "Chưa có lần xuất nào",
                    "Sau khi xuất, bạn có thể xem tên tệp, thời gian và kết quả tại đây.")
        return
    records = {e["id"]: e for e in exports}
    rows = [(e["id"], (date_text(e["created_at"]), e["project_name"] or "Biên tập nhanh",
                       Path(e["video_path"]).name or "—",
                       "Thành công" if e["status"] == "success" else "Thất bại"), e["status"])
            for e in exports]

    def details(key):
        app.show_record(records[key])

    table(panel.body, [("Thời điểm", 156), ("Dự án", 150), ("Tệp MP4", 190), ("Kết quả", 105)],
          rows, details, [("Xem chi tiết", details, "Default")])


def path_field(parent, caption, var, command):
    label(parent, caption, 14, MUTED).pack(anchor="w", pady=(12, 5))
    line = frame(parent)
    line.pack(fill="x")
    button(line, "Chọn tệp", command).pack(side="right", padx=(8, 0))
    ttk.Entry(line, textvariable=var, width=15).pack(fill="x", expand=True, side="left")


def editor(parent, app):
    f = app.form
    actions = [("AI + SRT", lambda: open_speech(app), "Default"), ("Lưu dự án", app.save, "Default")]
    if app.current.id is not None:
        actions.insert(0, ("Biên tập nhanh", app.quick_edit, "Default"))
    header(parent, PAGES[2], f.caption, actions)
    output = Card(parent, 15)
    output.pack(side="bottom", fill="x", pady=(16, 0))
    app.export_button = button(output.body, "Xuất MP4", app.export, "Primary")
    app.export_button.pack(side="right")
    if app.busy:
        app.export_button.state(["disabled"])
    button(output.body, "Mở thư mục xuất", app.open_folder).pack(side="right", padx=10)
    label(output.body, color=MUTED, textvariable=app.status, width=1).pack(fill="x", expand=True)

    columns = frame(parent, BG)
    columns.pack(fill="both", expand=True)
    columns.columnconfigure(0, weight=3, uniform="edit")
    columns.columnconfigure(1, weight=2, uniform="edit")
    columns.rowconfigure(0, weight=1)
    left, right = Card(columns), Card(columns)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
    inputs, options = left.body, right.body
    label(inputs, "Tệp đầu vào", 18, bold=True).pack(anchor="w")
    path_field(inputs, "Video nguồn", f.source, lambda: app.choose(f.source))
    path_field(inputs, "Lời bình (tùy chọn)", f.voice, lambda: app.choose(f.voice))
    label(inputs, "Lời bình sẽ thay thế âm thanh gốc.", 13, MUTED).pack(anchor="w", pady=(6, 0))
    frame(inputs, LINE, height=1).pack(fill="x", pady=16)
    label(inputs, "Cắt thời gian", 18, bold=True).pack(anchor="w")
    timing = frame(inputs)
    timing.pack(fill="x", pady=(10, 6))
    for i, (text, var) in enumerate([("Bắt đầu (giây)", f.start), ("Độ dài (giây)", f.duration)]):
        timing.columnconfigure(i, weight=1, uniform="time")
        label(timing, text, 14, MUTED).grid(row=0, column=i, sticky="w", pady=(0, 5))
        ttk.Entry(timing, textvariable=var, width=8).grid(row=1, column=i, sticky="ew", padx=(0, 12))
    label(inputs, "Độ dài bằng 0 sẽ lấy đến cuối video.", 13, MUTED).pack(anchor="w")

    label(options, "Video dọc  9:16", 18, bold=True).pack(anchor="w")
    label(options, "Chiều rộng (px)", 14, MUTED).pack(anchor="w", pady=(12, 5))
    width = ttk.Combobox(options, textvariable=f.width, values=("720", "1080"),
                         state="readonly", width=8)
    width.pack(fill="x", pady=(0, 10))
    width.bind("<MouseWheel>", lambda e: "break")
    for text, var in [("Cắt giữa để lấp đầy khung hình", f.crop), ("Tắt tiếng gốc", f.mute)]:
        ttk.Checkbutton(options, text=text, variable=var).pack(anchor="w", pady=2)
    frame(options, LINE, height=1).pack(fill="x", pady=16)
    label(options, "Quyền sử dụng", 18, bold=True).pack(anchor="w")
    label(options, color=MUTED, textvariable=f.summary).pack(anchor="w", pady=(8, 12))
    button(options, "Kiểm tra quyền", lambda: app.show(4)).pack(anchor="w")


def rights_page(parent, app):
    f = app.form
    header(parent, PAGES[4], f.caption,
           [("Về biên tập", lambda: app.show(2), "Default"),
            ("Lưu dự án", app.save, "Primary")])
    panel = Card(parent, 22)
    panel.pack(fill="both", expand=True)
    body = panel.body
    label(body, "Hồ sơ tự khai", 19, bold=True).pack(anchor="w")
    label(body, "Chỉ đánh dấu các quyền bạn đã xác minh. Ứng dụng không xác minh bản quyền.",
          14, MUTED, wraplength=620).pack(anchor="w", pady=(5, 6))
    for title, var in [("Nguồn / tác giả của hình và tiếng", f.author),
                       ("Căn cứ / bằng chứng (đường dẫn hoặc ghi chú)", f.proof)]:
        label(body, title, color=MUTED).pack(anchor="w", pady=(10, 5))
        ttk.Entry(body, textvariable=var).pack(fill="x")
    for key, var in f.flags.items():
        ttk.Checkbutton(body, text=key, variable=var).pack(anchor="w", pady=(8, 0))
    frame(body, LINE, height=1).pack(fill="x", pady=15)
    label(body, textvariable=f.summary, color=LINK, bold=True).pack(anchor="w")
    label(body, "Hồ sơ JSON được lưu cạnh MP4. Khi chia sẻ, chỉ gửi video.",
          13, MUTED).pack(anchor="w", pady=(6, 0))


def import_page(parent, app):
    app.imports.render(parent)


PRESENTERS = (dashboard, projects, editor, history, rights_page, import_page)
