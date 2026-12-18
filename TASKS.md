# Reup Studio • Lộ trình chính thức

| Sprint | Phạm vi | Trạng thái |
|---|---|---|
| 1 | Nền tảng ứng dụng và xử lý video | Có mã, đã kiểm thử lõi |
| 2 | Quản lý nguồn và quyền sử dụng | Có mã, đã kiểm thử hồ sơ |
| 3 | Giao diện và quản lý dự án SQLite | Đã nghiệm thu ngày 19/12/2026 |
| 4 | Nhập video và URL từ nguồn được phép | Chờ |
| 5 | Nhận dạng giọng nói bằng Whisper | Chờ |
| 6 | Dịch thuật và tạo phụ đề | Chờ |
| 7 | AI biên soạn kịch bản | Chờ |
| 8 | Lồng tiếng AI | Chờ |
| 9 | Biên tập nâng cao và xem trước | Chờ |
| 10 | Xử lý video hàng loạt | Chờ |
| 11 | Thống kê và quản lý xuất bản | Chờ |
| 12 | Tối ưu, kiểm thử và đóng gói EXE | Chờ |

## Trước Sprint 3

- [x] Xác nhận GitHub và nhánh main đồng bộ với máy Windows.
- [x] Chạy bộ kiểm thử trên Windows và mở ứng dụng.
- [x] Xuất thử clip 720p, kiểm tra cảnh báo khi thiếu quyền, đối chiếu MP4 với JSON.

## Nghiệm thu Sprint 3 · v0.3

- [x] Tạo, lưu, đổi tên, sửa mô tả và mở lại dự án sau khi khởi động lại. Xóa có xác nhận, giữ nguyên tệp.
- [x] Lưu đường dẫn nguồn, lời bình, thông số dựng và hồ sơ quyền trong SQLite. Cảnh báo khi thiếu tệp.
- [x] Hiển thị dự án gần đây, số liệu và lịch sử xuất thực tế. Kiểm tra cả lần thành công và thất bại.
- [x] Giữ biên tập nhanh, cảnh báo quyền, xuất MP4 và JSON trên luồng nền.
- [x] Kiểm thử trên Windows với cơ sở dữ liệu tạm, video tổng hợp và tên tệp tiếng Việt.
- [x] Người dùng đã kiểm tra giao diện và xuất video thành công.
- [x] Chạy đạt 29/29 kiểm thử. Sau khi mở lại ứng dụng, đối chiếu dữ liệu SQLite với các số trên Tổng quan, các dòng lịch sử và hồ sơ JSON.
- [x] Kiểm tra phạm vi tệp đưa vào Git. Giữ môi trường ảo, cơ sở dữ liệu, media và hồ sơ xuất trên máy.
