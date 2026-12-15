---
issue: 29
description: "sapp-it-support 0.2.0: bỏ script helper, skill tự làm Git ở mọi môi trường, hook chỉ giữ các luật cứng"
type: task
focus: P1
---

# sapp-it-support 0.2.0: bỏ script helper, skill dẫn Git, hook mỏng chỉ giữ luật cứng

*Ghi lại bằng lời người đặt — 2026-12-15.*

Chủ, 15/12/2026, coordinator chuyển nguyên văn:

> "ok, làm đi, ko làm theo phương án script nữa, vì nhân viên họ chạy nhiều môi trường"

> "ko cài hàng rào trong repo nữa, ... hàng rào trong plugin tổ chức là đủ"

> "~/.claude là máy của họ, liên quan gì IT phải chặn"

Brief của coordinator: "IT Support 0.2.0 without the helper script: skill-led Git, a thin hook of hard rules, any environment". Nhân viên chạy Claude Code trên CLI máy cá nhân, ứng dụng desktop và phiên claude.ai/code trên cloud; trên cloud helper hỏng vì thiếu `gh`, trên máy cá nhân đường gọi helper bị guard chặn.

Type: task · Focus: P1

## What

Bỏ `scripts/helper.py`. Agent `it-support` và skill `it-support-steps` làm mọi việc Git (lưu, gửi + mở PR, kiểm và gộp PR thường, đổi việc, cập nhật từ nhánh chính, gỡ bí mật lỡ đưa lên) bằng `git` thường, mỗi lần một lệnh; với GitHub dùng `gh` khi có và đã đăng nhập, nếu không thì công cụ GitHub sẵn có của môi trường, nếu không nữa thì nói rõ thiếu gì và dừng. Hook chỉ giữ các luật cứng trong kho có `.vibemaestro/it-support.json`: không đẩy lên nhánh chính, không force push, không xoá nhánh trên GitHub, không sửa `.claude/` và `.vibemaestro/` của kho, không ghi vào `.git`, quét bí mật trước commit và push, không để Claude gộp PR chạm vùng IT. Ngoài kho thì không chặn gì.

## Why

Script helper không chạy được ở mọi môi trường (cloud không có `gh`, máy cá nhân bị chặn khi gọi helper). Kho phòng ban đã bỏ hàng rào trong kho, nên hook của plugin là hàng rào duy nhất phía máy; kiểm tra trung tâm của IT trên GitHub là lớp chặn sau cùng.

## Check

Các lệnh CI của repo xanh (job python và node), gồm test hook cho từng luật cứng và test luồng lưu / gửi / mở PR / cập nhật từ nhánh chính trong kho tạm có remote bare và `gh` giả, cùng luồng khi thiếu `gh`.
