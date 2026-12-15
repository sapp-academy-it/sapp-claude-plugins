# Nhật ký thay đổi của sapp-it-support

## 0.2.0

- Bỏ script trợ giúp `scripts/helper.py`. Agent `it-support` và skill `it-support-steps` tự làm mọi việc Git (lưu việc, gửi lên và
  mở PR, kiểm tra và merge PR thường, chuyển việc, cập nhật từ nhánh chính, xử lý mật khẩu lỡ lộ) bằng lệnh `git -C "<gốc>"`, mỗi
  lần chạy một lệnh, không nối lệnh.
- Chạy được ở mọi môi trường: GitHub đi qua `gh api` khi máy có `gh` và đã đăng nhập, không thì qua công cụ GitHub sẵn có của
  phiên (phiên claude.ai/code trên cloud), không có nữa thì agent nói rõ thiếu gì rồi dừng. Skill dò đường bằng một lệnh.
- Agent không còn bị giới hạn công cụ, để dùng được công cụ GitHub của phiên cloud.
- Hook chỉ còn các luật cứng, chỉ trong repo có `.vibemaestro/it-support.json`, cho mọi phiên: không đẩy lên nhánh chính (đích
  thật do Git tính), không đẩy ép hay xoá nhánh trên GitHub, `git push` đứng riêng một lệnh, không sửa `.claude/`, `.vibemaestro/`,
  `.git/` của repo, quét mật khẩu trước `git commit` và `git push`, Claude không merge PR chạm vùng cần IT duyệt.
- Hook không còn xét gì ngoài gốc repo (thư mục nhà, `~/.claude`, thư mục cài plugin) và không làm gì trong repo không có dấu.
- Bỏ các luật chỉ để bảo vệ script trợ giúp: danh sách lệnh được phép của agent, yêu cầu "viết lệnh thẳng", tin script theo đường
  dẫn thật, thư mục tạm trong `.git`, giới hạn khoá `git config`. Bỏ kiểm tra file trên 50 MB.
- Merge PR chạm vùng cần IT duyệt: Claude không merge, kể cả khi IT đã Approve; IT merge.
- Hàng rào đặt trong từng repo phòng ban đã bỏ; hook này là rào duy nhất phía máy, kiểm tra trung tâm của IT trên GitHub là lưới sau.
- Câu chặn của hook là một dòng tiếng Việt; khi cho qua, hook không in gì.

## 0.1.1

- Lưu việc và gửi lên chạy được trong repo phòng ban và phiên claude.ai/code trên cloud.
