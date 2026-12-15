---
description: "sapp-session gửi một bản ghi số liệu ngữ cảnh mỗi phiên (chỉ con số và giá trị cố định), đọc từ transcript của phiên, không tốn token, không chặn lượt"
---

# sapp-session: số liệu ngữ cảnh mỗi phiên

Intent: kb/intent/2026-12-15-sc-session-context.md

Intent là một task (không có AC đánh số của story); các AC dưới đây là mục 1-7 trong phần "What must be true" của brief, đánh số AC1-AC7.

## Mục tiêu

1. Mỗi phiên Claude Code của nhân viên có trong kho telemetry của tổ chức một bản ghi `sapp.session_context` mang mã phiên và số liệu ngữ cảnh, để IT trả lời "vì sao tài khoản này dùng hết hạn mức nhanh". → AC1, AC4
2. Bản ghi chỉ chứa con số và giá trị cố định; không chữ nào do người dùng, Claude hay công cụ viết rời máy hay nằm trong tệp plugin ghi. → AC2
3. Người dùng không tốn token, không chờ, không thấy gì. → AC3
4. Bản ghi tên phiên giữ nguyên như hôm nay; lý do không gửi được đọc được trong tệp trạng thái. → AC5
5. Org auto-update đưa bản mới tới máy; README nói rõ gửi gì, không gửi gì, cách tắt. → AC7

## Ràng buộc

- Cùng endpoint, header, ghim host Axiom, thư mục trạng thái, không theo chuyển hướng, hạn 3 giây mỗi lần gửi như bản ghi tên phiên.
- Không thư viện ngoài: Python 3.9+ chuẩn, như `session.py` hiện có.
- Chi phí: 0 token; hook không in gì ra stdout/stderr, không thêm ngữ cảnh; trên transcript giả 20 MB: dưới 5 s và dưới 200 MB bộ nhớ đỉnh, nếu không thì dừng và hỏi.
- Transcript là đầu vào không tin cậy: dòng hỏng, kiểu lạ, dòng rất dài không được làm hook lỗi hay treo.

### Bản ghi (thuộc tính, ngoài `event.name` = `sapp.session_context`, `service.name` = `sapp-session`)

| Thuộc tính | Kiểu | Nghĩa |
|---|---|---|
| `session.id` | chuỗi | mã phiên (đã kiểm `[A-Za-z0-9_-]{1,128}`) |
| `seq` | số | lần gửi thứ mấy của phiên; bản sau thay bản trước |
| `trigger` | `stop` \| `end` | gửi giữa phiên hay lúc phiên kết thúc |
| `requests` | số | lời gọi API của Claude (số `message.id` khác nhau của dòng assistant), phiên chính và subagent |
| `turns` | số | lời người dùng gõ (dòng user không phải meta, không phải kết quả công cụ, không phải tóm tắt nén), phiên chính |
| `compactions` | số | lần nén ngữ cảnh, phiên chính |
| `subagents` | số | số transcript subagent cạnh phiên |
| `duration_s` | số | dấu thời gian cuối trừ đầu, phiên chính |
| `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_creation_tokens` | số | tổng `usage` mỗi request (mỗi `message.id` một lần), cả subagent |
| `max_context_tokens` | số | lớn nhất của input + cache_read + cache_creation một request, phiên chính |
| `first_context_tokens` | số | của request đầu tiên phiên chính |
| `model.<id>.requests`, `model.<id>.output_tokens` | số | theo mô hình; `<id>` chỉ nhận `claude-` + họ mô hình (opus/sonnet/haiku/fable) + số phiên bản 1-2 chữ số + ngày 8 chữ số tuỳ chọn, tối đa 8 mã, khác thì gộp vào `other` (một bí danh gateway là chữ tự do) |
| `ctx.<kind>.chars`, `ctx.<kind>.tokens` | số | ước tính cái đã vào ngữ cảnh, `<kind>`: `tool_read`, `tool_bash`, `tool_search`, `tool_web`, `tool_mcp`, `tool_other`, `user_prompt`, `claude_text` (chữ và đầu vào lời gọi công cụ, không tính thinking), `attachment` (phụ lục và nhắc hệ thống), `skill`, `compact_summary` |
| `ratio_source` | `session_fit` \| `fixed_4` | `tokens = chars / ratio`; `session_fit` khi khớp được tỉ lệ từ chính phiên (độ tăng ngữ cảnh giữa các request so với số ký tự thêm vào, đủ ≥ 10.000 token và tỉ lệ trong 1,5-6), không thì 4 |
| `chars_per_token` | số | tỉ lệ đã dùng (một chữ số thập phân) |
| `mcp_servers`, `mcp_tools` | số | máy chủ và công cụ MCP được liệt kê (danh sách công cụ hoãn nạp) hoặc được gọi, tên `mcp__<server>__<tool>`; không thấy tên MCP nào thì vắng |
| `skills_listed`, `skills_loaded` | số | skill được liệt kê (lần liệt kê cuối); skill được nạp (thân skill gắn với một lời gọi `Skill`) |
| `big_reads`, `big_bash`, `big_mcp` | số | kết quả Read > 20.000 ký tự, Bash > 10.000, MCP > 10.000 |
| `rereads` | số | lần Read một tệp đã đọc trong phiên (so trong bộ nhớ, không lưu tên) |
| `cache_breaks` | số | request có input + cache_creation > 100.000 token |
| `unknown_lines` | số | dòng không đọc được hoặc kiểu dòng chưa biết; các kiểu sổ sách thấy trong transcript thật (`api-request`, `queue-operation`, `bridge-session`, `pr-link`…) được đọc qua |
| `truncated`, `truncated_main`, `truncated_subagents` | 1, 1, số | chỉ có khi một tệp transcript vượt 256 MB (giới hạn theo từng tệp, sau hậu kiểm: phiên dài nhiều subagent không bị cắt luôn), đo quá 20 s, hoặc quá 500.000 mục giữ trong bộ nhớ (hai cái sau dừng mọi tệp sau); `truncated_main` khi phiên chính bị cắt, `truncated_subagents` số tệp subagent bị cắt hay không đọc; dòng > 32 MB, hay > 2 MB sau khi bỏ base64, đếm vào `unknown_lines` |

Khoá nào không đo được thì vắng, không đoán.

### Khi nào gửi (thiết kế)

- `SessionEnd`: hook trả về ngay, tách một tiến trình nền độc lập (phiên tiến trình mới) tự đo và gửi (`trigger` = `end`): tài liệu hooks cho `SessionEnd` thời hạn mặc định 1,5 giây và khuyên "start a fully detached process from the hook" cho việc phải sống lâu hơn phiên.
- `Stop` (chạy nền, `async`): giữ lượt dưới khoá trước khi đo (đặt `context_retry_at`), nên Stop chạy song song hay Stop kế sau một Stop bị giết chờ 10 phút; gửi ở Stop đầu tiên của phiên, sau đó khi đã ≥ 30 phút kể từ lần gửi thành công trước; kiểm bằng tệp trạng thái, không đọc transcript khi chưa tới hạn. Gửi ngay ở Stop đầu để một phiên đóng đột ngột (không có `SessionEnd`) vẫn có bản ghi; transcript lúc đó còn nhỏ nên rẻ.
- Lỗi gửi: thử lại ở lần kích hoạt sau, sớm nhất 10 phút; `SessionEnd` luôn thử một lần.
- Lý do riêng của bản ghi số liệu: `context_reason`, thêm mã `no_transcript` (hook không chỉ tới `<session_id>.jsonl` đọc được).
- Xem trước tại máy (coordinator yêu cầu khi duyệt): `session.py dry-run <transcript.jsonl>` in các thuộc tính một bản ghi lúc kết thúc phiên sẽ mang, không mạng, không ghi gì.
- README: mục này nằm ở `plugins/sapp-session/README.md` (README gốc ngoài phạm vi brief).
- Hook nền không in gì: tài liệu nói đầu ra của hook `async` tới Claude ở lượt sau, nên in bất cứ gì là tốn token.
- Tắt: tuỳ chọn plugin `context_metrics` (mặc định bật); `false` thì không đọc transcript, không gửi.

## Tiêu chí chấp nhận

1. Khi một phiên kết thúc và tổ chức đã đặt endpoint, thì kho nhận một bản ghi `sapp.session_context` với các thuộc tính trong bảng, giá trị khớp số đếm tay trên fixture. → AC1, AC4
2. Khi phiên có transcript subagent, thì `subagents`, `requests` và tổng token tính cả chúng. → AC1
3. Khi transcript chứa chuỗi đánh dấu trong prompt, đầu vào và kết quả công cụ, đường dẫn tệp, tên máy chủ MCP, tên skill, thì không chuỗi nào có trong bản ghi gửi đi hay tệp plugin ghi. → AC2
4. Khi hook chạy, thì stdout và stderr của nó rỗng, lượt của người dùng không chờ hook. → AC3
5. Khi đo transcript giả 20 MB, thì xong dưới 5 s và bộ nhớ đỉnh dưới 200 MB (số đo ghi trong PR). → AC3
6. Khi phiên dài, thì giữa phiên có tối đa một bản ghi mỗi 30 phút, `seq` tăng dần, cùng `session.id`. → AC4
7. Khi phiên không có tên, thì vẫn gửi bản ghi số liệu; bản ghi tên phiên vẫn như cũ. → AC4, AC5
8. Khi không gửi được (`no_endpoint`, `endpoint_refused`, `http_<mã>`, `network`, `tls`, `timeout`, `bad_headers`), thì tệp trạng thái của phiên ghi mã lý do của bản ghi số liệu riêng với của bản ghi tên. → AC5
9. Khi gặp dòng hỏng hay kiểu dòng chưa biết, thì đếm vào `unknown_lines`, phần còn lại vẫn đo và gửi. → AC6
10. Khi `context_metrics` là `false`, thì không đọc transcript và không gửi gì. → AC7

## Rủi ro cần test phủ

1. Chuỗi đánh dấu ở mọi trường văn bản (prompt, đầu vào/kết quả công cụ, đường dẫn, tên MCP, tên skill, tên phiên, model id giả) không lọt.
2. Dòng JSON hỏng, dòng không phải object, `content` sai kiểu, `usage` thiếu hay là chuỗi.
3. Transcript rỗng, không tồn tại, là thư mục, `transcript_path` không phải `<session_id>.jsonl`.
4. Một dòng rất dài và transcript 20 MB: không treo, trong giới hạn thời gian và bộ nhớ.
5. Dòng assistant tách nhiều dòng cùng `message.id`: request và token không bị đếm nhiều lần.
6. Hai lần kích hoạt cùng lúc (Stop và SessionEnd): một bản ghi mỗi lần, tệp trạng thái không mất khoá của bản ghi tên.
7. Endpoint không phải Axiom, chuyển hướng, lỗi HTTP: không gửi tới host khác, ghi đúng mã lý do.
8. Model id lạ hoặc có chữ người dùng: gộp vào `other`.
9. Không có MCP, không có danh sách công cụ: `mcp_servers`/`mcp_tools` vắng chứ không phải 0 đoán.

## Cần làm rõ

1. **(Đã trả lời: không có transcript thật rời máy; đo theo hình đã biết, README ghi chưa đo; coordinator chạy dry-run trên máy mình khi hậu kiểm.)** **Hình dòng nén ngữ cảnh và MCP chưa có mẫu thật.** Trong pod này `claude -p` chưa đăng nhập và phiên chưa nén, không có máy chủ MCP; fixture thật có: phiên chính (Skill, Bash, Read, Write, phụ lục, danh sách skill/công cụ) và một subagent. Đề xuất: coordinator gửi một transcript thật có nén và có MCP (tôi thay mọi chữ bằng chữ giả trước khi đưa vào repo); nếu không có, `compactions`, `ctx.compact_summary.*` và `mcp_*` đo theo hình tài liệu nêu và README ghi "chưa đo trên transcript thật". Lý do: brief không nhận parser chỉ test trên hình tự giả định.
2. **(Đã trả lời: 0.2.0.)** **Phiên bản.** Đề xuất minor 0.2.0 (thêm luồng dữ liệu và tuỳ chọn mới), không phải patch.
