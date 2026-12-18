# Reup Studio 0.2

Ứng dụng Windows 10/11 x64. Dùng video và âm thanh bạn có quyền biên tập và đăng lại.

## Chạy lần đầu
1. Mở dự án trong thư mục có quyền ghi, ví dụ C:\ReupStudio. Cài Python 3.11 hoặc 3.12 bản 64 bit với Tcl/Tk và Python Launcher.
2. Nhấp đúp start.bat. Lần đầu cần mạng để pip tải imageio-ffmpeg kèm FFmpeg. Nếu gặp lỗi, mở Terminal của VS Code trong thư mục dự án và chạy các dòng dưới đây.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe app.py
```

3. Chọn video MP4 hoặc MOV. Thử bắt đầu 5 giây, độ dài 15 giây để lấy đoạn từ giây 5 đến giây 20. Để 0 ở độ dài nếu muốn lấy đến cuối.
4. Có thể chọn lời bình WAV, MP3 hay M4A bắt đầu từ đầu đoạn xuất. Lời bình ngắn sẽ được nối khoảng lặng, phần dài hơn video sẽ bị cắt. Xóa đường dẫn lời bình để giữ âm gốc.
5. Chọn 720 cho Dell 7390. Mặc định có viền tối nếu khác tỷ lệ. Cắt giữa có thể làm mất chi tiết hai bên. Nhấn Xuất MP4 rồi Mở thư mục xuất. Xem lại trước khi đăng thủ công.

## Làm việc với Codex
Mở thư mục chứa AGENTS.md trong VS Code. Dán yêu cầu trong CODEX_PROMPT.md. Chỉ đưa mã lên Git. Lưu video nguồn ngoài dự án. Không xóa .venv nếu muốn chạy lại ngoại tuyến.

## Giới hạn
Mỗi lần xử lý một tệp, chưa có xem trước trong ứng dụng, nhập URL, tự dịch, phụ đề hay đăng tự động. FFmpeg sử dụng CPU. Hãy giữ đủ chỗ trống cho tệp xuất. Ứng dụng không gọi API và không tải video lên mạng. Codex là công cụ phát triển riêng, có hạn mức theo tài khoản.

## Hồ sơ quyền sử dụng
Chọn video, lời bình và tùy chọn âm thanh trước. Mở Quyền sử dụng, ghi nguồn của cả hình lẫn tiếng, tác giả, phạm vi cho phép và nơi lưu bằng chứng. Với video tự làm có thể ghi “Tự quay, tự thu âm”. Nếu xuất không có tiếng, đánh dấu mục âm thanh sau khi kiểm tra. Thay tệp video sẽ xóa thông tin trên form. Thay lời bình, tùy chọn tắt tiếng hoặc nội dung hai ô sẽ bỏ các dấu xác nhận để rà soát lại.

Xong chỉ cập nhật biểu mẫu. Khi xuất thành công, ứng dụng lưu hồ sơ JSON cạnh MP4 trong exports. Hồ sơ có thể chứa thông tin riêng tư, chỉ chia sẻ MP4. Bằng chứng gốc cần lưu riêng. Không có kết nối tới hệ thống bản quyền nền tảng.
