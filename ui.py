"""Thành phần giao diện dùng chung cho các trang Tkinter."""
import tkinter as tk
from tkinter import ttk

BG, SIDE, CARD = "#0F1117", "#161B22", "#1E2530"
BLUE, TEXT = "#3B82F6", "#F1F5F9"
MUTED, LINE, LINK = "#A5B2C5", "#303B4C", "#83B5FF"
GREEN, RED = "#46D9A3", "#FF8591"
FIELD = "#141A24"
# Mã trang ổn định, độc lập với thứ tự bố trí trên thanh bên.
IMPORT_PAGE = 5
PAGES = ("Tổng quan", "Dự án", "Biên tập video", "Lịch sử xuất", "Quyền sử dụng",
         "Nhập video", "Cài đặt")


def font(size=14, bold=False):
    return ("Segoe UI", -size, "bold" if bold else "normal")


def label(parent, text="", size=14, color=TEXT, bold=False, **kw):
    return ttk.Label(parent, text=text, font=font(size, bold), foreground=color,
                     background=parent.cget("background"), **kw)


def frame(parent, color=CARD, **kw):
    return tk.Frame(parent, background=color, **kw)


def button(parent, text, command, kind="Default"):
    style = kind + ".TButton"
    if kind not in ("Nav", "Current"):
        style = ("Panel." if parent.cget("background") == CARD else "Page.") + style
    return ttk.Button(parent, text=text, command=command, style=style, cursor="hand2")


def _tile(root, color, radius):
    """Tạo ảnh nền co giãn cho nút bo góc."""
    # ttk lặp phần giữa ảnh. Vùng quá nhỏ khiến Tk phải vẽ lại từng pixel.
    width, height = 80, 36
    img = tk.PhotoImage(master=root, width=width, height=height)
    img.put(color, to=(0, radius, width, height - radius))
    for y in range(radius):
        inset = radius - round((radius ** 2 - (y - radius) ** 2) ** 0.5)
        img.put(color, to=(inset, y, width - inset, y + 1))
        img.put(color, to=(inset, height - y - 1, width - inset, height - y))
    return img


def theme(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(bg=BG)
    root.option_add("*Font", font())
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", BLUE)
    style.configure(".", background=BG, foreground=TEXT, font=font(), borderwidth=0)
    style.configure("TLabel", padding=0)
    style.configure("TCheckbutton", background=CARD, indicatorbackground=FIELD,
                    indicatorforeground=TEXT, padding=(0, 4), indicatorsize=16)
    style.map("TCheckbutton", background=[("active", CARD)],
              indicatorbackground=[("selected", BLUE), ("active", LINE)])
    for name in ("TEntry", "TCombobox"):
        style.configure(name, fieldbackground=FIELD, insertcolor=TEXT, background=FIELD,
                        lightcolor=FIELD, darkcolor=FIELD, bordercolor=LINE, borderwidth=1,
                        selectbackground="#244879", selectforeground=TEXT, padding=7,
                        arrowcolor=MUTED, arrowsize=14)
        style.map(name, bordercolor=[("focus", BLUE), ("active", LINK)],
                  fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)],
                  background=[("readonly", FIELD)])
    style.configure("TSeparator", background=LINE)
    style.configure("Horizontal.TProgressbar", troughcolor=FIELD, background=BLUE,
                    darkcolor=BLUE, lightcolor=BLUE, bordercolor=FIELD, thickness=5)
    style.configure("Vertical.TScrollbar", troughcolor=BG, background=LINE,
                    darkcolor=LINE, lightcolor=LINE, arrowcolor=MUTED, arrowsize=12)
    style.configure("Treeview", fieldbackground=CARD, background=CARD, rowheight=43,
                    foreground=TEXT, bordercolor=CARD, lightcolor=CARD, darkcolor=CARD)
    style.map("Treeview", background=[("selected", "#254474")], foreground=[("selected", TEXT)])
    style.configure("Treeview.Heading", font=font(13, True), padding=(6, 8), background=SIDE,
                    foreground=MUTED, relief="flat")
    style.map("Treeview.Heading", background=[("active", SIDE)])
    # Lưu tham chiếu ảnh trong suốt vòng đời của cửa sổ.
    root.tiles = []
    for kind, normal, hover, pressed, fg in (
        ("Primary", BLUE, "#5595FB", "#2563EB", "white"),
        ("Default", "#303B4E", "#3C4B61", "#273345", TEXT),
        ("Danger", "#432B36", "#5E303C", "#362635", RED),
        ("Link", CARD, "#27374F", SIDE, LINK),
        ("Nav", SIDE, "#212B39", "#1D304B", MUTED),
        ("Current", "#1B3357", "#20406D", "#20395E", LINK),
    ):
        images = [_tile(root, c, 7) for c in (normal, hover, pressed, LINE)]
        root.tiles.extend(images)
        style.element_create(kind + ".tile", "image", images[0], ("disabled", images[3]),
                             ("pressed", images[2]), ("active", images[1]), ("focus", images[1]),
                             border=7, padding=0, sticky="nsew")
        name = kind + ".TButton"
        style.layout(name, [(kind + ".tile", {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [
                ("Button.label", {"sticky": "nsew"})]})]})])
        nav = kind in ("Nav", "Current")
        style.configure(name, font=font(15 if nav else 14, kind != "Nav"), foreground=fg,
                        background=SIDE if nav else (BG if kind == "Primary" else CARD),
                        anchor="w" if nav else "center", padding=(46, 9, 6, 9) if nav else (16, 9), width=0)
        style.map(name, foreground=[("disabled", MUTED), ("active", TEXT)])
        if not nav:
            style.configure("Panel." + name, background=CARD)
            style.configure("Page." + name, background=BG)


def rounded(canvas, x, y, w, h, radius, color):
    r = radius
    canvas.create_polygon(x+r,y, x+w-r,y, x+w,y, x+w,y+r, x+w,y+h-r, x+w,y+h,
                          x+w-r,y+h, x+r,y+h, x,y+h, x,y+h-r, x,y+r, x,y,
                          smooth=True, splinesteps=16, fill=color)


class Card(tk.Canvas):
    def __init__(self, parent, pad=20):
        super().__init__(parent, bg=parent.cget("background"), width=1, height=1,
                         highlightthickness=0)
        self.body = frame(self)
        self.body.pack(fill="both", expand=True, padx=pad, pady=pad)
        self.bind("<Configure>", self._draw)

    def _draw(self, event):
        self.delete("all")
        rounded(self, 0, 0, event.width, event.height, 13, CARD)


def icon(parent, glyph, color, bg, size=18):
    return tk.Label(parent, text=glyph, fg=color, bg=bg, font=("Segoe MDL2 Assets", -size),
                    borderwidth=0, padx=0, pady=0)


def sidebar(root, navigate):
    side = frame(root, SIDE, width=216)
    side.pack(side="left", fill="y")
    side.pack_propagate(False)
    brand = frame(side, SIDE)
    brand.pack(fill="x", padx=20, pady=(28, 32))
    logo = tk.Canvas(brand, bg=SIDE, width=37, height=37, highlightthickness=0)
    logo.pack(side="left")
    rounded(logo, 0, 0, 37, 37, 10, BLUE)
    logo.create_polygon(14, 9, 28, 18, 14, 28, fill="white")
    logo.create_line(9, 10, 9, 27, width=2, fill="#BBD9FF")
    label(brand, "Reup Studio", 20, bold=True).pack(side="left", padx=(10, 0))
    label(side, "KHÔNG GIAN LÀM VIỆC", 11, MUTED, True).pack(anchor="w", padx=23, pady=(0, 11))
    nav = {}
    for i, glyph in ((0, "\ue80f"), (1, "\ue838"), (IMPORT_PAGE, "\ue896"), (2, "\ue714"),
                     (3, "\ue81c"), (4, "\uea18"), (6, "\ue713")):
        row = frame(side, SIDE, height=44)
        row.pack(fill="x", padx=12, pady=3)
        row.pack_propagate(False)
        if i == 6:
            icon(row, glyph, MUTED, SIDE).pack(side="left", padx=(12, 11))
            label(row, PAGES[i], 14, MUTED).pack(side="left")
            label(row, "Sắp ra mắt", 11, MUTED).pack(side="right", padx=8)
            continue
        # Cả biểu tượng và nhãn cùng điều hướng, kể cả khi dùng bàn phím.
        cmd = lambda index=i: navigate(index)
        item = button(row, PAGES[i], cmd, "Nav")
        item.pack(fill="both", expand=True)
        symbol = icon(row, glyph, MUTED, SIDE)
        symbol.place(x=12, rely=0.5, anchor="w")
        symbol.configure(cursor="hand2")
        symbol.bind("<Button-1>", lambda e, f=cmd: f())
        nav[i] = (item, symbol)
    footer = frame(side, SIDE)
    footer.pack(side="bottom", fill="x", padx=20, pady=22)
    frame(footer, LINE, height=1).pack(fill="x", pady=(0, 18))
    label(footer, "●", 12, GREEN).pack(side="left")
    label(footer, "Chạy trên máy", 13, MUTED).pack(side="left", padx=7)
    label(footer, "AI beta", 12, MUTED).pack(side="right")
    return nav


class ScrollArea(tk.Frame):
    """Giữ trang cao ít nhất bằng vùng xem và cho cuộn khi cửa sổ thấp."""
    def __init__(self, root):
        super().__init__(root, bg=BG)
        self.canvas = tk.Canvas(self, highlightthickness=0, bg=BG)
        self.scroll = ttk.Scrollbar(self, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.page = frame(self.canvas, BG)
        self.window = self.canvas.create_window((0, 0), window=self.page, anchor="nw")
        self.canvas.bind("<Configure>", self.resize)
        self.page.bind("<Configure>", self.resize)
        self.winfo_toplevel().bind("<MouseWheel>", self._wheel, add="+")

    def resize(self, event=None):
        height, width = self.canvas.winfo_height(), self.canvas.winfo_width()
        needed = self.page.winfo_reqheight()
        size = (width, max(height, needed))
        if size != (self.page.winfo_width(), self.page.winfo_height()):
            self.canvas.itemconfigure(self.window, width=size[0], height=size[1])
        self.canvas.configure(scrollregion=(0, 0, *size))
        if needed > height and not self.scroll.winfo_manager():
            self.scroll.pack(side="right", fill="y")
        elif needed <= height and self.scroll.winfo_manager():
            self.scroll.pack_forget()

    def _wheel(self, event):
        if not isinstance(event.widget, (ttk.Treeview, ttk.Combobox)) and self.scroll.winfo_ismapped():
            self.canvas.yview_scroll(-int(event.delta / 120), "units")

    def clear(self):
        for child in self.page.winfo_children():
            child.destroy()
        self.canvas.yview_moveto(0)
        content = frame(self.page, BG)
        content.pack(fill="both", expand=True, padx=28, pady=24)
        return content


def empty_state(parent, title, detail, command=None):
    wrap = frame(parent)
    wrap.pack(expand=True, fill="both", pady=8)
    group = frame(wrap)
    group.pack(expand=True)
    art = tk.Canvas(group, width=164, height=103, bg=CARD, highlightthickness=0)
    art.pack(pady=(0, 9))
    art.create_oval(22, 4, 142, 101, fill="#23324A", outline="")
    for x, y, s in [(21, 38, 4), (139, 23, 3), (148, 70, 3), (34, 83, 2)]:
        art.create_line(x-s, y, x+s, y, fill=LINK, width=2)
        art.create_line(x, y-s, x, y+s, fill=LINK, width=2)
    rounded(art, 40, 26, 40, 29, 6, "#447CE1")
    rounded(art, 40, 34, 84, 50, 6, "#447CE1")
    rounded(art, 52, 19, 62, 49, 5, "#A1C7FF")
    rounded(art, 57, 24, 52, 30, 3, "#314C7E")
    art.create_polygon(78, 29, 91, 37, 78, 44, fill="#E2EFFF")
    rounded(art, 37, 47, 90, 40, 7, BLUE)
    art.create_line(71, 57, 93, 57, width=3, fill="#C1DDFF", capstyle="round")
    label(group, title, 18, bold=True).pack()
    label(group, detail, 14, MUTED, wraplength=520, justify="center").pack(pady=(6, 0))
    if command:
        button(group, "Biên tập nhanh", command).pack(pady=(18, 0))


def details_dialog(parent, title, name="", description=""):
    win = tk.Toplevel(parent, bg=CARD)
    win.withdraw()
    win.title(title)
    win.transient(parent)
    win.resizable(False, False)
    box = frame(win)
    box.pack(padx=24, pady=22)
    label(box, title, 21, bold=True).pack(anchor="w", pady=(0, 18))
    label(box, "Tên dự án").pack(anchor="w")
    entry = ttk.Entry(box, width=45)
    entry.pack(fill="x", pady=(5, 13))
    entry.insert(0, name)
    entry.select_range(0, "end")
    label(box, "Mô tả (tùy chọn)").pack(anchor="w")
    desc = tk.Text(box, height=4, width=45, wrap="word", bg=FIELD, fg=TEXT, insertbackground=TEXT,
                   font=font(), padx=8, pady=6, relief="flat", undo=True)
    desc.pack(fill="x", pady=(5, 12))
    desc.insert("1.0", description)
    error = label(box, "", 13, RED)
    error.pack(anchor="w")
    result = None

    def submit(event=None):
        nonlocal result
        if not entry.get().strip():
            error.configure(text="Hãy nhập tên dự án.")
            entry.focus_set()
            return
        result = entry.get().strip(), desc.get("1.0", "end-1c").strip()
        win.destroy()

    actions = frame(box)
    actions.pack(fill="x", pady=(8, 0))
    button(actions, "Lưu" if name else "Tạo dự án", submit, "Primary").pack(side="right")
    button(actions, "Hủy", win.destroy).pack(side="right", padx=10)
    entry.bind("<Return>", submit)
    win.bind("<Escape>", lambda e: win.destroy())
    win.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - win.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - win.winfo_reqheight()) // 2
    win.geometry(f"+{max(0, x)}+{max(0, y)}")
    win.deiconify()
    win.grab_set()
    entry.focus_set()
    parent.wait_window(win)
    return result
