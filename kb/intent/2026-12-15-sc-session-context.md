---
issue: 25
spec: kb/specs/2026-12-15-sc-session-context.md
description: "sapp-session: gửi số liệu ngữ cảnh mỗi phiên (chỉ con số) lên telemetry của tổ chức, để biết vì sao một tài khoản dùng hết hạn mức Claude nhanh"
type: task
focus: P1
---

# sapp-session: số liệu ngữ cảnh mỗi phiên (chỉ con số)

*Ghi lại bằng lời người đặt — 2026-12-15.*

Chủ, 15/12/2026, về việc nhân viên hết hạn mức Claude mà không biết vì sao, coordinator chuyển nguyên văn:

> "có cách nào gửi telemetry đầy đủ như context-audit thu thập ko?"
>
> "như vậy sẽ chia ra, 1 là bóc phần script đo gửi lên telemetry trong plugin, 2 là skill phân tích ... gắn vào agent tra cứu claude seat đúng ko?"
>
> "ok, làm 1 và 2 trước"

Intent này là phần 1: phần đo trong plugin `sapp-session`.

Type: task · Focus: P1

## What

Plugin `sapp-session` thêm một bước đo: đọc bản ghi phiên (transcript) của Claude Code và gửi một bản ghi OTLP `sapp.session_context` mỗi phiên lên cùng kho telemetry với bản ghi tên phiên. Bản ghi chỉ chứa con số và giá trị cố định: số yêu cầu, lượt, token theo `usage`, ngữ cảnh lớn nhất và đầu tiên, theo mô hình, ước tính ngữ cảnh chia theo loại (kết quả công cụ theo nhóm, lời người dùng, lời Claude, phụ lục, skill, tóm tắt nén), và các con số đằng sau những nguyên nhân thường gặp (đọc tệp lớn, đọc lại, vỡ cache, số MCP, số skill). Không bao giờ gửi đường dẫn, tên tệp, URL, lệnh, prompt, tên phiên, nội dung công cụ, tên máy chủ MCP hay tên skill. Không tốn token của người dùng, không chặn lượt. Có tùy chọn tắt (`context_metrics: false`), mặc định bật. Nâng phiên bản và README tiếng Việt mục "Số liệu ngữ cảnh mỗi phiên".

## Why

Telemetry sẵn có của Claude Code cho số token mỗi yêu cầu nhưng không cho biết ngữ cảnh đi đâu. IT cần trả lời "vì sao tài khoản này dùng hết hạn mức nhanh" cho mọi phiên của nhân viên; phần 2 (skill phân tích gắn vào agent tra cứu ghế Claude) dựa trên số liệu này.

## Check

`python3 -I -B -m unittest discover -s plugins/sapp-session/test` xanh, CI xanh; một bài kiểm tra đưa transcript có chuỗi đánh dấu trong mọi trường văn bản và khẳng định không chuỗi nào xuất hiện trong bản ghi gửi đi hay tệp plugin ghi; đo thời gian và bộ nhớ trên transcript giả 20 MB (dưới 5 s, 200 MB).
