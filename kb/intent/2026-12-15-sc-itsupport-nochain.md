---
issue: 26
spec: kb/specs/2026-12-15-sc-itsupport-nochain.md
description: "sapp-it-support: agent IT Support không bao giờ nối lệnh; helper tự tạo thư mục nháp"
type: bug
focus: P1
---

# sapp-it-support: agent không nối lệnh, helper tự tạo thư mục nháp

*Ghi lại bằng lời người đặt — 2026-12-15.*

Chủ, 15/12/2026, sau một lần thử thật thất bại, coordinator chuyển nguyên văn:

> "vá nhanh thì làm sao để hết triệt để, chứ làm xong rồi báo chưa đc thế này ko ổn ?"

> "ok làm đi, vá nhanh trước đi đã"

Brief của coordinator: "IT Support's agent never chains commands; the helper makes its own scratch dir". Đo ngày 15/12 trên laptop thật, Claude Code 2.1.341, sapp-it-support 0.1.1 do tổ chức cài, trong một kho phòng ban: người dùng nói "lưu việc giúp tôi", agent `sapp-it-support:it-support` dừng lại sau khi hook của chính plugin chặn bước chuẩn bị hai lần.

Type: bug · Focus: P1

## Reproduce

1. Trong một kho phòng ban có cài sapp-it-support 0.1.1, người dùng nói "lưu việc giúp tôi".
2. Skill `it-support-steps` bảo agent chạy `mkdir -p "<T>"` như một bước chuẩn bị riêng; agent gộp các bước thành một lệnh nối bằng `&&`/`;` và thêm `cd "<repo>" &&` phía trước.
3. Hook của plugin chặn hai lệnh nối đó ("không biến, không lồng lệnh"); agent dừng, việc không được lưu.

## Expected

Helper tự tạo thư mục nháp `T` một cách an toàn (không đi theo symlink, chỉ trong `.git`); skill không còn bảo agent `mkdir`. Agent và skill nói rõ: mỗi lần gọi Bash một lệnh, không `&&`, `;`, `|`, `cd … &&`; bị chặn thì đọc lý do, thử lại đúng bước đó một lần bằng một lệnh thẳng, rồi báo. Lưu việc, gửi lên và cập nhật từ main chạy trọn vẹn qua hook.

## Test

Test phát lại 7 lệnh thật qua hook với plugin đặt đúng chỗ cài thật (cả thư mục cấu hình không phải `.claude` và cache qua symlink), và test luồng offline (`gh` giả, kho git tạm có remote bare) chạy mọi lệnh của skill cho lưu việc, gửi lên, cập nhật từ main, mỗi lần một lệnh: đỏ trên main ở bước `mkdir`, xanh sau khi sửa.
