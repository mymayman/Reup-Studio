# Reup Studio 0.4 + AI beta

Reup Studio dựng video dọc 9:16 trên Windows 10/11 x64. Dùng video và âm thanh bạn có quyền biên tập và đăng lại. Ứng dụng xử lý trên máy, không tải media lên mạng và không cần API trả phí.

## Chạy lần đầu

1. Mở thư mục có quyền ghi, ví dụ `C:\ReupStudio`. Cài Python 3.11 trở lên bản 64 bit có Tcl/Tk và Python Launcher.
2. Nhấp đúp `start.bat`. Lần đầu hoặc khi nâng cấp cần mạng để cài các phiên bản trong `requirements.txt`, gồm imageio-ffmpeg, yt-dlp, requests, urllib3 và Pillow. SQLite có sẵn trong Python. Giữ `.venv` để biên tập video cục bộ khi ngoại tuyến.

Để thiết lập và kiểm tra thủ công, mở PowerShell trong thư mục dự án rồi chạy các lệnh sau.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe app.py
```

## Nhập video từ URL

1. Vào **Nhập video**, dán URL HTTP hoặc HTTPS của một video bạn được phép tải và chọn **Phân tích**. Với MP4 trực tiếp, ứng dụng đọc tối đa 1 MiB đầu tệp để xem trước. Ảnh, thời lượng, kích thước hoặc độ phân giải có thể chưa rõ nếu nguồn thiếu thông tin.
2. Chọn chất lượng được cung cấp, ưu tiên 720p rồi 1080p nếu có. Chọn thư mục lưu (mặc định `downloads/`) và nhấn **Tải video**. Tốc độ, phần trăm và thời gian còn lại phụ thuộc dữ liệu máy chủ cung cấp. **Hủy** dừng tác vụ và dọn tệp tạm sau khi thao tác mạng đang chờ kết thúc.
3. Chọn **Mở thư mục**, **Chuyển sang biên tập** hoặc **Tạo dự án từ video**. Ứng dụng yêu cầu lưu bản nháp trước khi chuyển. Tác giả và URL nguồn đã lọc được điền vào hồ sơ. Hãy tự kiểm tra quyền và bổ sung bằng chứng.
4. **Lịch sử tải** hiển thị 50 lần gần nhất. URL được loại thông tin đăng nhập, tham số tạm và phần sau dấu #, chỉ giữ mã video YouTube hợp lệ khi cần. Hai liên kết có thể giống nhau sau khi lọc. Nếu SHA-256 trùng và tệp cũ còn nguyên, ứng dụng dùng lại tệp đó.

### Phạm vi đã kiểm tra trên Windows

| Nguồn | Kết quả |
|---|---|
| MP4 trực tiếp | Tải thật [mẫu CC0 của MDN](https://interactive-examples.mdn.mozilla.net/pages/tabbed/video.html), kiểm tra SHA-256, mở trong trình biên tập và xuất MP4 kèm JSON. |
| YouTube | Lần phân tích thử bị giới hạn truy cập. Chưa xác minh tải thành công. |
| Bilibili, Douyin, TikTok, Xiaohongshu | Có trình trích xuất trong bản yt-dlp đã cài. Mới kiểm thử nhận diện và xử lý dữ liệu giả lập, chưa xác minh tải thật. |
| Kuaishou | Bản yt-dlp đang dùng không có trình riêng. Chỉ dùng liên kết MP4 trực tiếp được phép tải. |

[Danh sách trình trích xuất yt-dlp](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md) có thể thay đổi. Một số liên kết [YouTube cần môi trường JavaScript](https://github.com/yt-dlp/yt-dlp/wiki/EJS) mà v0.4 không bật. Ứng dụng không lấy cookie trình duyệt, không vượt DRM hoặc hạn chế truy cập. Chỉ nhận luồng MP4 trực tiếp, có thể ghép thêm âm thanh M4A. Không nhập danh sách phát, livestream, HLS hay DASH dạng phân đoạn.

Giới hạn mỗi lần tải là 1 GiB cho cả hình và tiếng, tối đa 30 phút. Thời gian chờ mạng mặc định là 12 giây mỗi thao tác. Các yêu cầu lấy thông tin, ảnh và video cần kết nối tới máy chủ nguồn. Ứng dụng chặn địa chỉ nội bộ và kiểm tra lại từng chuyển hướng. Giữ `data/`, `downloads/` và `exports/` ngoài Git.

## Làm việc với dự án

- Trong **Tổng quan**, chọn **Tạo dự án mới**, nhập tên và mô tả tùy chọn. Để xuất thử mà chưa cần đặt tên, chọn **Biên tập nhanh**.
- Trong **Biên tập video** và **Quyền sử dụng**, nhấn **Lưu dự án** hoặc `Ctrl+S` để lưu đường dẫn, thông số và hồ sơ quyền. Ở chế độ nhanh, lần lưu đầu tiên sẽ hỏi tên dự án. **Xuất MP4** dùng nội dung đang hiển thị và không tự lưu các thay đổi vào dự án.
- Sau khi mở lại ứng dụng, chọn một hàng trong **Dự án** rồi nhấn **Mở dự án** hoặc nhấp đúp. Cũng có thể mở từ danh sách 5 dự án được cập nhật gần đây. Nếu video hoặc lời bình đã di chuyển, chọn lại tệp, rà soát quyền rồi lưu.
- Chọn **Đổi tên và mô tả** để sửa thông tin. **Xóa dự án** yêu cầu xác nhận và xóa cả hồ sơ quyền của dự án trong SQLite. Video nguồn, lời bình, MP4, JSON và lịch sử xuất vẫn được giữ.

## Biên tập và xuất video

1. Chọn video MP4 hoặc MOV. Thử đặt thời điểm bắt đầu là 5 giây và độ dài là 15 giây để lấy đoạn từ giây 5 đến giây 20. Độ dài 0 lấy đến cuối video. Có thể nhập giây lẻ bằng dấu phẩy hoặc dấu chấm.
2. Nếu cần, chọn lời bình WAV, MP3 hoặc M4A. Lời bình thay thế tiếng gốc từ đầu đoạn xuất, được nối khoảng lặng nếu ngắn và cắt nếu dài. Xóa đường dẫn lời bình để dùng âm gốc hoặc chọn **Tắt tiếng gốc**.
3. Chọn chiều rộng 720 cho Dell 7390 hoặc 1080 nếu cần độ phân giải cao hơn. Mặc định video có viền tối khi khác tỷ lệ. Cắt giữa có thể mất chi tiết ở hai bên.
4. Chọn **Kiểm tra quyền**, ghi nguồn hình và tiếng, tác giả, phạm vi cho phép và nơi lưu bằng chứng. Chỉ đánh dấu những mục đã xác minh. Khi xuất video không tiếng, hãy rà soát và xác nhận mục âm thanh. Đổi video sẽ xóa hồ sơ trên biểu mẫu. Đổi lời bình, tùy chọn tắt tiếng, nguồn hoặc căn cứ sẽ bỏ các dấu xác nhận.
5. Quay về biên tập, nhấn **Xuất MP4**. Nếu còn mục cần kiểm tra, ứng dụng sẽ hỏi có tiếp tục xuất thử hay không. Thanh tiến trình cho biết tác vụ đang chạy. Chờ thông báo hoàn thành rồi chọn **Mở thư mục xuất** và xem lại trước khi đăng thủ công.

Hồ sơ JSON nằm cạnh MP4 trong `exports/`. Đây là thông tin tự khai và có thể chứa dữ liệu riêng tư. Chỉ chia sẻ MP4, lưu bằng chứng gốc riêng. Ứng dụng không xác minh bản quyền.

## Số liệu và lưu trữ

- **Tổng quan** và **Lịch sử xuất** lấy dữ liệu từ SQLite kể từ bản 0.3. Các tệp xuất cũ chưa có trong lịch sử sẽ không được tự động nhập. Hủy trước khi xuất không tính là một lần xuất.
- **Video đã xuất** đếm số MP4 đã tạo. Một lần xuất thành công cần có cả MP4 và JSON. Nếu ghi JSON lỗi, MP4 vẫn được giữ và lần xuất được ghi là thất bại. Chọn **Xem chi tiết** trong lịch sử để xem đường dẫn và lỗi.
- Dự án chỉ lưu đường dẫn đến media. Khi sao lưu, hãy đóng ứng dụng và sao lưu cả `data/reup_studio.db`, tệp nguồn cùng các kết quả cần giữ. Không đưa dữ liệu cá nhân lên GitHub.

## Kiểm tra sau khi lưu

1. Nhấn **Lưu dự án**, đóng ứng dụng rồi mở lại bằng `start.bat`. Chọn dự án trong **Tổng quan** hoặc **Dự án**.
2. Kiểm tra đường dẫn, mốc cắt và các tùy chọn âm thanh. Mở **Quyền sử dụng** để đối chiếu nguồn, bằng chứng và các mục đã xác nhận.
3. Sau khi xuất, kiểm tra hàng đầu tiên trong **Lịch sử xuất**. Chọn **Xem chi tiết** để tìm MP4 và JSON hoặc xem nguyên nhân lỗi. **Tổng quan** hiển thị tối đa 5 dự án gần đây, còn **Tổng số dự án** tính tất cả dự án đang lưu.

## Giới hạn và kiểm thử

Ứng dụng xử lý một video mỗi lần bằng CPU. Giữ đủ dung lượng cho tệp tạm, tệp tải và tệp xuất. Mục **Cài đặt** được đánh dấu **Sắp ra mắt**. Chưa có phát thử trong trình biên tập, hay đăng tự động.

Bộ kiểm thử dùng cơ sở dữ liệu tạm và media tổng hợp. Các kiểm thử Tkinter cần phiên làm việc có màn hình. Mở thư mục chứa `AGENTS.md` khi làm việc với Codex. Xem lộ trình trong `TASKS.md`.

## Đợt AI beta • Sprint 5–8

1. Chạy start.bat một lần rồi đóng ứng dụng. Cài [Ollama cho Windows](https://ollama.com/download/windows) và mở Ollama nếu muốn dịch hoặc viết lại. Không cần API key.
2. Nhấp đúp setup-ai.bat trong thư mục dự án. Lần đầu cần mạng để tải thư viện, Whisper tiny, Piper và Qwen2.5 1.5B. Dành vài GB trống. Nếu thiếu Ollama, phần nhận dạng và đọc vẫn dùng được sau khi tải xong hai mô hình đầu. Sau khi cài Ollama, chạy `ollama pull qwen2.5:1.5b`.
3. Mở lại start.bat, vào **Biên tập video**, chọn tệp, đặt thời gian rồi bấm **AI + SRT**. Thử đoạn 15 giây trước. Thời gian phụ đề bắt đầu tại đầu đoạn cắt. Chọn tiếng Trung và Nhận dạng, hoặc mở SRT UTF-8 có sẵn. Mỗi đoạn cần thời gian riêng, không chồng nhau.
4. Bấm **Dịch sang Việt**, tùy chọn **Viết lại**. Đọc và sửa trực tiếp trong ô SRT. Dùng Hoàn tác nếu cần. Bấm **Lưu SRT** để giữ bản nháp trước khi đóng. Kiểm tra tên, số, thời gian và ý nghĩa vì mô hình nhỏ có thể dịch sai.
5. Bấm **Tạo giọng Việt + gắn phụ đề**. Câu quá dài cần rút gọn. Lời bình thay âm gốc. Rà soát quyền, lưu dự án rồi xuất MP4. Chữ được ghi vào hình khi dùng giọng AI. Chỉ muốn phụ đề rời thì dùng Lưu SRT. Không di chuyển bộ WAV/SRT/JSON tại data/speech. Nếu đổi nguồn hoặc thời gian, tạo lại giọng.
6. Dữ liệu mô hình ở data/models. Nếu tải dở gây lỗi, đổi tên thư mục mô hình lỗi rồi chạy lại setup-ai.bat. Có thể thử `.venv\\Scripts\\python.exe -m unittest -v` trước khi sử dụng.

[Thông tin giọng Piper vais1000](https://huggingface.co/rhasspy/piper-voices/blob/main/vi/vi_VN/vais1000/medium/MODEL_CARD). Kiểm tra điều kiện ghi công và quyền khai thác trước khi đăng. Ứng dụng không tự xác nhận quyền.
