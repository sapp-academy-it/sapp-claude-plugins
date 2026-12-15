---
issue: 22
spec: kb/specs/2026-12-15-sc-itsupport-unblock.md
description: "sapp-it-support: lưu việc / gửi lên chạy được trong kho phòng ban và trong phiên claude.ai/code trên cloud"
type: bug
focus: P1
---

# sapp-it-support: lưu việc và gửi lên chạy được trong kho phòng ban và phiên cloud

*Ghi lại bằng lời người đặt — 2026-12-15.*

Chủ, 15/12/2026, sau hai báo cáo của nhân viên, coordinator chuyển nguyên văn:

> "ok" (đồng ý cho guard trong kho phòng ban tin helper IT Support do tổ chức cài)

> "và sửa thêm lỗi sau phát hiện này" (báo cáo phiên cloud: `gh pr list`, `gh repo view` bị từ chối vì GraphQL không có trong phiên Claude Code; REST `gh api` vẫn chạy)

Brief của coordinator: "IT Support can save and send in department repos and in claude.ai/code cloud sessions". Hôm nay "lưu việc / gửi lên" của IT Support không bao giờ chạy được trong kho phòng ban.

Type: bug · Focus: P1

## Reproduce

1. Lỗi A (guard của plugin): trong một kho bất kỳ, skill chạy `HELPER save --status "<T>/status"` hay `gh … --body-file "<T>/body.md"` với `<T>` là thư mục nháp `git rev-parse --git-path sapp-it-support`: guard chặn với thông báo về `.git`, dù hợp đồng hứa miễn trừ thư mục này.
2. Lỗi B (bản guard repo-bootstrap đặt trong kho phòng ban, chế độ STRICT): mọi lệnh gọi helper bị từ chối, cả `HELPER info`, vì guard chỉ tin `py.sh` nằm cạnh chính nó.
3. Lỗi C (phiên claude.ai/code trên cloud): `gh pr list`, `gh repo view` trả `HTTP 403: GitHub GraphQL is not available from Claude Code sessions`; IT Support coi REST là đường vòng nên dừng.

## Expected

Lưu việc và gửi lên chạy trọn vẹn trong kho phòng ban (cả guard lớp 1 và lớp 2) và trong phiên cloud; mọi đường dẫn `.git` khác vẫn bị chặn như hôm nay; lớp 2 chỉ tin helper của plugin `sapp-it-support` do Claude Code cài từ marketplace `sapp`.

## Test

Bộ test của plugin: một test cho mỗi bước được phép của SKILL.md với đường dẫn dưới `<T>` (đỏ trên main), một test cho mỗi trường hợp vẫn bị chặn, test helper ở chỗ cài của Claude Code được tin trong lớp 2 và helper ở chỗ khác bị từ chối; `grep` không còn lệnh GraphQL trong plugin.
