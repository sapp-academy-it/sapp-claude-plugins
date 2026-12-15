# Thay đổi của sapp-it-support

## 0.2.0

- Plugin là rào duy nhất của repo phòng ban: repo chỉ mang file dấu `.vibemaestro/it-support.json`, không còn hook hay guard riêng.
  Trong repo có dấu, hook đọc mọi lệnh của mọi phiên và chặn việc sửa, chuyển, xoá `.claude/` và `.vibemaestro/` ở gốc repo (kể cả
  qua `..`, symlink, hoa thường). Cùng tên ở chỗ khác (`~/.claude`, thư mục con) không bị xét.
- Đường dẫn ngoài repo (thư mục nhà, `~/.claude`, thư mục cài plugin, `$CLAUDE_CONFIG_DIR`, file cấu hình Git của máy) không còn bị
  chặn: đó là máy của nhân viên. Thư mục `.git` của repo vẫn được giữ.
- Đẩy một nhánh đang theo dõi nhánh khác tên (ví dụ nhánh mới tạo từ `origin/main`) phải viết rõ đích `<nhánh>:<nhánh>`: với
  `push.default=upstream`, `git push origin <nhánh>` sẽ đẩy lên nhánh chính.
- Agent `it-support` chạy mỗi lần một lệnh (không nối bằng `&&`, `;`, `|`, không `cd`), dùng `git -C "<thư mục repo>"`; bị chặn thì
  thử lại đúng bước đó một lần bằng một lệnh thẳng rồi báo. Script trợ giúp tự tạo thư mục tạm trong `.git` và in đường dẫn của nó;
  agent không còn chạy `mkdir`. Sửa lỗi "lưu việc" dừng lại vì rào chặn bước chuẩn bị.
