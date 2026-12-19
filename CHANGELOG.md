# Lịch sử

## Căn thời gian lồng tiếng

- Tận dụng khoảng trống sau câu và tối đa 500 ms trước câu khi cần. Giữ giới hạn 2×. Báo tối đa 7 câu vượt thời gian mỗi lần. Chỉ thay mốc trên bản SRT đi kèm WAV.

## Sửa lỗi Ollama

- Phân biệt lỗi kết nối, mô hình, HTTP và timeout. Tự thử từng câu khi JSON không hợp lệ. Giữ nguyên SRT khi lỗi.

## AI beta • Sprint 5–8

- Tích hợp nhận dạng, dịch, viết lại, sửa SRT và đọc tiếng Việt. Phần AI cài riêng, giữ nguyên SQLite v2.
- Linux đã thử Piper, Whisper và FFmpeg với clip tổng hợp. Ollama dùng phản hồi giả lập khi kiểm thử. Chưa nghiệm thu giao diện Windows.

## 2026-12-19 – v0.4 · Sprint 4

- Thêm trang Nhập video với ảnh thu nhỏ, thông tin nguồn, chất lượng, tiến trình, hủy và lịch sử tải. Chuyển sang biên tập hoặc tạo dự án mà không tự xác nhận quyền.
- SQLite v2 thêm `download_history`. Kiểm tra trùng URL, mã video và SHA-256. Chặn mạng riêng, lọc thông tin xác thực, giới hạn tải và kiểm tra MP4 trước khi lưu. Sửa lỗi nhận nhầm tệp MP4 bị cắt cụt khi phân tích.
- Đạt 84 kiểm thử tự động trên Windows với mạng giả lập. Đã thử riêng qua HTTPS với MP4 CC0 của MDN, từ tải tới xuất MP4 và JSON. YouTube giới hạn lần phân tích thử. Các nền tảng khác chưa được xác minh bằng lượt tải thật.

## 2026-12-19 – Nghiệm thu v0.3

- Người dùng đã kiểm tra giao diện và xuất video thành công. Cả 29 kiểm thử tự động đều đạt trên Windows 10 x64.
- Đã lưu, đóng và mở lại dự án thử có đường dẫn tiếng Việt, lời bình, cấu hình cắt và hồ sơ quyền. Nội dung tự khai trong JSON khớp với hồ sơ đã lưu.
- Đã đối chiếu bốn số trên Tổng quan và năm dự án gần đây với SQLite. Sau khi mở lại, lịch sử vẫn hiển thị đúng cả lần xuất thành công và lần lỗi do mốc cắt vượt quá độ dài video.
- Kiểm tra tính toàn vẹn và khóa ngoại của cơ sở dữ liệu trên máy ở chế độ chỉ đọc. Các lần xuất phục vụ nghiệm thu dùng cơ sở dữ liệu và media tạm.

## 2026-12-18 – v0.3 · Sprint 3

- Giao diện tối bằng Tkinter và ttk, có thanh điều hướng, tổng quan, danh sách dự án, biên tập, lịch sử xuất và hồ sơ quyền. Cài đặt được đánh dấu “Sắp ra mắt”.
- Tự khởi tạo SQLite trong `data/`, quản lý phiên bản lược đồ và lưu dự án cùng quyền tự khai. Xóa dự án giữ lại lịch sử và các tệp trên đĩa.
- Giữ chế độ biên tập nhanh. Hiển thị tiến trình và kết quả khi xuất. Kiểm tra tệp bị di chuyển, nhắc lưu thay đổi và ngăn xóa dự án đang xuất.
- Sửa trường hợp trùng tên đã ghi nhận ở v0.2. FFmpeg dựng trong thư mục tạm, sau đó ứng dụng chuyển MP4 hoàn chỉnh vào thư mục xuất mà không ghi đè.
- Cả 29 kiểm thử đạt trên Windows 10 Pro x64, trong đó có 2 kiểm thử cũ. Đã thử mở lại dự án sau khi khởi động lại, xuất video tổng hợp 720×1280, đối chiếu JSON và kiểm tra số liệu sau một lần lỗi. Các thử nghiệm dùng dữ liệu tạm.

## 2026-12-18 – Kiểm tra v0.2 trên Windows trước Sprint 3

- Khi bắt đầu kiểm tra, `main` và `origin/main` cùng ở commit `78afef6`, thư mục làm việc sạch.
- Trên Dell Latitude 7390, Windows 10 Pro x64 (build 17763), cả 2 kiểm thử đều đạt trong `.venv` với Python 3.13.17, imageio-ffmpeg 0.6.0 và FFmpeg 7.1. Đã mở giao diện Tk 8.6.15.
- Dùng clip tổng hợp có tên tiếng Việt, kiểm tra cả hai lựa chọn khi thiếu 5 mục quyền. Hủy xuất không tạo tệp. Xuất thử tạo MP4 720×1280, 30 fps, H.264/AAC và JSON khớp tên video, thông tin tự khai và danh sách mục còn thiếu. SHA-256 của nguồn không đổi.
- Khi ép trùng tên đầu ra trong thư mục tạm, FFmpeg giữ nguyên MP4 cũ nhưng trả mã 0. `render()` trả lại đường dẫn cũ như thể đã xuất thành công. Đã ghi nhận, chưa sửa mã.

## Đồng bộ tài liệu
Chốt 12 Sprint trong TASKS.md. Thay chỉ dẫn cũ về triển khai phụ đề bằng kiểm tra Windows. Giữ nguyên mã v0.2.

## v0.2
Thêm hồ sơ quyền tự khai và cảnh báo trước khi xuất.

## v0.1
Dựng MP4 dọc, cắt thời gian, tùy chọn tiếng gốc hoặc lời bình.
