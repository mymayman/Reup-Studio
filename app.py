import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
from engine import render
from rights import CHECKS, missing, save_record

out = Path(__file__).resolve().parent / "exports"
pool = ThreadPoolExecutor(1)
root = tk.Tk()
root.title("Reup Studio   /   Local")
root.option_add("*Font", "{Segoe UI} 10")
box = ttk.Frame(root, padding=24)
box.pack(fill="both", expand=True)
box.columnconfigure(1, weight=1)
ttk.Label(box, text="Reup Studio", font=("Segoe UI", 22, "bold")).grid(row=0,columnspan=3,sticky="w")
ttk.Label(box,text="VIDEO DỌC   /   9 × 16      •      Xử lý trên máy").grid(row=1,columnspan=3,sticky="w",pady=10)
fields = []
def choose(var):
    path = filedialog.askopenfilename()
    if path:
        var.set(path)

for i, label in enumerate(["Video gốc", "Lời bình (tùy chọn)", "Bắt đầu (giây)", "Độ dài (0 = hết)"], 2):
    var = tk.StringVar(value="" if i < 4 else "0")
    fields.append(var)
    ttk.Label(box,text=label).grid(row=i,column=0,sticky="w",pady=7)
    ttk.Entry(box,textvariable=var,width=41).grid(row=i,column=1,sticky="ew",padx=10)
    if i < 4:
        ttk.Button(box,text="Chọn tệp",command=lambda v=var:choose(v)).grid(row=i,column=2)
width = tk.StringVar(value="720")
crop, mute = tk.BooleanVar(), tk.BooleanVar()
ttk.Label(box,text="Chiều rộng (px)").grid(row=6,column=0,sticky="w")
ttk.Combobox(box,textvariable=width,values=["720","1080"],state="readonly",width=9).grid(row=6,column=1,sticky="w",padx=10)
for i,(label,var) in enumerate([("Cắt giữa cho đầy màn hình (mặc định giữ toàn cảnh)",crop),
                                ("Tắt tiếng gốc (lời bình luôn thay âm thanh gốc)",mute)],7):
    ttk.Checkbutton(box,text=label,variable=var).grid(row=i,columnspan=3,sticky="w",pady=5)
status = tk.StringVar(value="Chọn video bạn có quyền sử dụng.")
ttk.Label(box,textvariable=status,wraplength=490).grid(row=9,columnspan=3,sticky="w",pady=12)

source = tk.StringVar()
proof = tk.StringVar()
flags = {label: tk.BooleanVar() for label in CHECKS}
summary = tk.StringVar(value="Chưa nhập thông tin quyền")

def snapshot():
    return {"Nguồn / tác giả": source.get().strip(), "Căn cứ / bằng chứng": proof.get().strip(),
            **{k: v.get() for k,v in flags.items()}}

def reset(*_):
    for flag in flags.values():
        flag.set(False)
    summary.set("Cần rà soát quyền")

def change_video(*_):
    source.set("")
    proof.set("")
    reset()

fields[0].trace_add("write", change_video)
for var in [fields[1], mute, source, proof]:
    var.trace_add("write", reset)

def review():
    win = tk.Toplevel(root)
    win.title("Quyền sử dụng • Tự khai")
    win.transient(root)
    win.grab_set()
    frame = ttk.Frame(win, padding=18)
    frame.pack()
    for label, var in [("Nguồn / tác giả",source),("Căn cứ / bằng chứng (link, đường dẫn hoặc ghi chú)",proof)]:
        ttk.Label(frame,text=label).pack(anchor="w")
        ttk.Entry(frame,textvariable=var,width=55).pack(pady=5)
    ttk.Label(frame,text="Chỉ đánh dấu những mục bạn đã xác minh.").pack(anchor="w",pady=6)
    for label, flag in flags.items():
        ttk.Checkbutton(frame,text=label,variable=flag).pack(anchor="w")
    def done():
        n = len(missing(snapshot()))
        summary.set(f"Còn {n} mục cần kiểm tra" if n else "Đã điền đủ (tự khai)")
        win.destroy()
    win.protocol("WM_DELETE_WINDOW",done)
    ttk.Button(frame,text="Xong",command=done).pack(pady=8)

ttk.Button(box,text="Quyền sử dụng",command=review).grid(row=11,column=0,pady=10)
ttk.Label(box,textvariable=summary).grid(row=11,column=1,sticky="w",padx=10)

def check(job, record):
    if not job.done():
        root.after(250,check,job,record)
        return
    button.configure(state="normal")
    try:
        video = job.result()
        status.set("Đã xuất " + video.name)
        try:
            save_record(video,record)
            status.set(f"{video.name} + JSON • Còn {len(missing(record))} mục cần kiểm tra")
        except OSError as error:
            messagebox.showwarning("Đã xuất MP4 nhưng chưa lưu hồ sơ",str(error))
    except Exception as exc:
        status.set("Xuất thất bại. Kiểm tra tệp và mốc thời gian.")
        messagebox.showerror("Lỗi",str(exc))

def export():
    src, voice, start, length = [v.get().strip() for v in fields]
    if not Path(src).is_file() or (voice and not Path(voice).is_file()):
        return messagebox.showerror("Lỗi","Hãy chọn tệp hợp lệ.")
    try:
        times = [float(t.replace(",", ".")) for t in (start,length)]
    except ValueError:
        return messagebox.showerror("Lỗi","Nhập số giây, ví dụ 3,5.")
    record = snapshot()
    pending = missing(record)
    if pending and not messagebox.askyesno("Chưa đủ thông tin", "Cần kiểm tra\n• " + "\n• ".join(pending) + "\n\nVẫn xuất để xem thử?"):
        return
    button.configure(state="disabled")
    status.set("Đang dựng video… Hãy giữ cửa sổ mở.")
    check(pool.submit(render,src,out,*times,int(width.get()),crop.get(),mute.get(),voice),record)

button = ttk.Button(box,text="Xuất MP4",command=export)
button.grid(row=10,column=0,sticky="ew")
def open_folder():
    out.mkdir(exist_ok=True)
    os.startfile(str(out))
ttk.Button(box,text="Mở thư mục xuất",command=open_folder).grid(row=10,column=1,sticky="w",padx=10)
root.mainloop()
