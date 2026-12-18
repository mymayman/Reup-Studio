# Reup Studio

Kho Reup-Studio, thư mục Windows dự kiến `C:\ReupStudio`. Nhánh chính là `main`. Bản v0.3 được phát triển trên `feature/sprint-3-ui-sqlite`. Ứng dụng chạy cục bộ bằng Python 3.11+ trên Dell Latitude 7390, RAM 8 GB. Không cần API trả phí.

## Luồng ứng dụng

- `start.bat` khởi chạy `app.py`. Lớp `Studio` điều phối cửa sổ Tkinter. `EditorForm` giữ nội dung chưa lưu của hai trang biên tập và quyền sử dụng. `ui.py` định nghĩa kiểu ttk và thành phần dùng chung. `views.py` dựng từng trang.
- `database.py` tự tạo `data/reup_studio.db`. Bảng `projects` lưu đường dẫn và thông số, `rights_records` lưu hồ sơ hiện tại của dự án, `export_history` ghi kết quả xuất và `settings` lưu cặp khóa, giá trị. Mỗi thao tác có kết nối riêng, bật khóa ngoại. Thêm bước nâng cấp vào cuối `MIGRATIONS` theo `PRAGMA user_version`.
- Lưu dự án và hồ sơ quyền trong cùng giao dịch. Xóa dự án cũng xóa hồ sơ của dự án trong SQLite. Lịch sử giữ tên tại thời điểm xuất và bỏ liên kết tới dự án đã xóa. Không xóa tệp nguồn hoặc tệp đã xuất.
- Khi người dùng bấm xuất, giao diện chụp lại cấu hình và hỏi nếu hồ sơ thiếu thông tin. Một luồng nền chạy `services.export_video`, gọi `engine.render` để dựng MP4 bằng FFmpeg, `rights.save_record` để tạo JSON bên cạnh và ghi kết quả vào SQLite. Tkinter nhận kết quả qua `after`. Biên tập nhanh cho phép xuất không có mã dự án.
- Hồ sơ chỉ là thông tin tự khai. Giữ dữ liệu cá nhân, media và tệp trong `data/`, `exports/` ngoài Git. Kiểm thử dùng SQLite tạm, tệp tổng hợp và tên tiếng Việt.

## Mốc nghiệm thu v0.3

Ngày 19/12/2026, bộ 29 kiểm thử đã chạy đạt trên Windows 10 x64 với Python 3.13.17 và SQLite 3.50.4. Lược đồ SQLite ở phiên bản 1. Khi kiểm thử lại, truyền đường dẫn cơ sở dữ liệu tạm vào `Database` và thư mục xuất tạm vào `Studio` để tách dữ liệu thử khỏi dữ liệu đang dùng.

Xem `TASKS.md` để biết thứ tự và trạng thái 12 Sprint. Chỉ sửa kiến trúc khi chủ dự án yêu cầu hoặc đồng ý.
