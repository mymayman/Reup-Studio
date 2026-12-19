# Reup Studio

Kho Reup-Studio, thư mục Windows dự kiến `C:\ReupStudio`. Nhánh chính là `main`. Bản v0.4 được phát triển trên `feature/sprint-4-url-import`. Ứng dụng chạy cục bộ bằng Python 3.11+ trên Dell Latitude 7390, RAM 8 GB. Không cần API trả phí.

## Luồng ứng dụng

- `start.bat` khởi chạy `app.py`. Lớp `Studio` điều phối cửa sổ Tkinter. `EditorForm` giữ nội dung chưa lưu của hai trang biên tập và quyền sử dụng. `ui.py` định nghĩa kiểu ttk và thành phần dùng chung. `views.py` dựng từng trang.
- `database.py` tự tạo `data/reup_studio.db`. Bảng `projects` lưu đường dẫn và thông số, `rights_records` lưu hồ sơ hiện tại của dự án, `export_history` ghi kết quả xuất và `settings` lưu cặp khóa, giá trị. Mỗi thao tác có kết nối riêng, bật khóa ngoại. Thêm bước nâng cấp vào cuối `MIGRATIONS` theo `PRAGMA user_version`.
- Lưu dự án và hồ sơ quyền trong cùng giao dịch. Xóa dự án cũng xóa hồ sơ của dự án trong SQLite. Lịch sử giữ tên tại thời điểm xuất và bỏ liên kết tới dự án đã xóa. Không xóa tệp nguồn hoặc tệp đã xuất.
- Khi người dùng bấm xuất, giao diện chụp lại cấu hình và hỏi nếu hồ sơ thiếu thông tin. Một luồng nền chạy `services.export_video`, gọi `engine.render` để dựng MP4 bằng FFmpeg, `rights.save_record` để tạo JSON bên cạnh và ghi kết quả vào SQLite. Tkinter nhận kết quả qua `after`. Biên tập nhanh cho phép xuất không có mã dự án.
- Hồ sơ chỉ là thông tin tự khai. Giữ dữ liệu cá nhân, media và tệp trong `data/`, `downloads/`, `exports/` ngoài Git. Kiểm thử dùng SQLite tạm, tệp tổng hợp và tên tiếng Việt.

## Nhập video v0.4

- `download_view.py` điều phối một worker riêng và cập nhật Tk qua `after`. `source_models.py` định nghĩa dữ liệu dùng chung. `source_service.py` phân tích MP4, ảnh và các luồng khả dụng. `yt_adapter.py` chỉ trích xuất thông tin một video.
- `net_safety.py` kiểm tra HTTP(S), DNS, IP đích và từng chuyển hướng, kể cả ảnh và yêu cầu của yt-dlp. Giữ URL ký tạm trong bộ nhớ. `downloader.py` tải vào thư mục tạm, dùng FFmpeg cục bộ kiểm tra, ghép tiếng khi cần và so sánh SHA-256 trước khi lưu.
- Migration v2 thêm `download_history` và chỉ mục tìm trùng. Lịch sử tải tách biệt với thống kê xuất. Khi chuyển video vào trình biên tập, giữ nguồn đã lọc và tác giả, để trống bằng chứng và bỏ chọn mọi xác nhận quyền.

## Mốc nghiệm thu v0.3

Ngày 19/12/2026, bộ 29 kiểm thử đã chạy đạt trên Windows 10 x64 với Python 3.13.17 và SQLite 3.50.4. Lược đồ SQLite ở phiên bản 1. Khi kiểm thử lại, truyền đường dẫn cơ sở dữ liệu tạm vào `Database` và thư mục xuất tạm vào `Studio` để tách dữ liệu thử khỏi dữ liệu đang dùng.

Xem `TASKS.md` để biết thứ tự và trạng thái 12 Sprint. Chỉ sửa kiến trúc khi chủ dự án yêu cầu hoặc đồng ý.

## Đợt AI beta

views.editor mở speech_view.open_speech. Hộp thoại sửa SRT chạy việc nặng trên Studio.pool, nhận kết quả qua Tk.after. speech.py dùng PCM 16 kHz cho Whisper CPU int8, Ollama cục bộ tại 127.0.0.1 cho từng nhóm tối đa 5 câu, Piper mono 22050 Hz cho giọng Việt. Các gói AI được nhập khi dùng. setup_models.py chỉ tải tệp mô hình công khai.

Dự án tiếp tục lưu đường dẫn voice hiện có trong SQLite. WAV do ứng dụng tạo có SRT và JSON cùng tên ở data/speech/<id>. engine.render kiểm tra thông tin đoạn cắt, sao chép SRT vào thư mục tạm rồi dùng bộ lọc subtitles. WAV thường không kích hoạt phụ đề. Bản nháp SRT cần được người dùng lưu riêng.
