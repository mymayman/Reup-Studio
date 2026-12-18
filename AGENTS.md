# Reup Studio
- Trả lời bằng tiếng Việt. Hướng đến Windows 10 x64, Dell Latitude 7390 RAM 8 GB, Python 3.11+, Tkinter và imageio-ffmpeg.
- Đọc README.md và TASKS.md. app.py quản lý giao diện. engine.py xử lý media. Giữ render độc lập với Tkinter, chạy tác vụ nặng ngoài luồng UI, một video mỗi lần.
- Không thêm dịch vụ trả phí, không đưa media ra ngoài máy. Dùng subprocess với danh sách đối số. Giữ nguyên tệp nguồn. Không ghi đè đầu ra cũ.
- Chạy python -m unittest -v trong môi trường ảo trước và sau thay đổi. Bổ sung kiểm thử với media tổng hợp và tên tệp tiếng Việt. Ghi rõ phần chưa kiểm tra trên Windows.
- Giữ cảnh báo quyền sử dụng và kiểm thử test_rights.py khi thay đổi luồng xuất.
- Đọc PROJECT_CONTEXT.md và CHANGELOG.md. TASKS.md là nguồn duy nhất về thứ tự và trạng thái Sprint. Không đổi kiến trúc, đổi thứ tự hoặc tự chuyển Sprint.
- Làm trên cùng kho Reup-Studio. Kiểm tra git status trước khi sửa. Giữ thay đổi của người dùng. Cập nhật TASKS.md và CHANGELOG.md theo kết quả thực tế.
