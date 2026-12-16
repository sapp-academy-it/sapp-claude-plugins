# sapp-session

Phần chung của plugin (nhắc đặt tên phiên, bản ghi tên phiên, cách quản trị đặt endpoint và header, mã lý do, giới hạn) ở mục `sapp-session` trong README ở gốc kho. Tệp này mô tả bản ghi số liệu ngữ cảnh.

## Số liệu ngữ cảnh mỗi phiên

Telemetry của Claude Code cho biết mỗi yêu cầu tốn bao nhiêu token, nhưng không cho biết ngữ cảnh đã đi vào đâu. `sapp-session` đọc transcript của phiên ngay trên máy (tệp `<mã phiên>.jsonl` mà Claude Code ghi, cùng transcript subagent cạnh nó), đếm, và gửi **một** bản ghi log `sapp.session_context` chỉ có con số, tới cùng endpoint, cùng header, cùng ràng buộc chỉ gửi tới Axiom như bản ghi tên phiên (mục `sapp-session` trong README ở gốc kho). Kho ghép bản ghi này với người dùng và token qua `session.id`. Phiên không có tên vẫn gửi bản ghi này.

**Khi nào gửi.** Lần đầu ở cuối lượt trả lời đầu tiên của phiên, sau đó tối đa 30 phút một lần (chạy nền khi Claude dừng trả lời), và một lần khi phiên kết thúc (hook trả về ngay, việc đo và gửi chạy trong một tiến trình riêng, nên đóng phiên không phải chờ). Mỗi bản ghi mang `seq` tăng dần; bản sau thay bản trước, nên trong kho lấy bản có `seq` lớn nhất của mỗi `session.id` (hai bản cùng `seq` có thể có khi một lần gửi quá hạn chờ nhưng thật ra đã tới: lấy bản mới nhất). Gửi lỗi thì thử lại sau ít nhất 10 phút; khi phiên kết thúc thì luôn thử một lần. Hook không in gì, không thêm gì vào ngữ cảnh, nên không tốn token của người dùng. Transcript 20 MB đo xong dưới một giây.

**Không bao giờ gửi:** đường dẫn, tên tệp, URL, lệnh, câu hỏi, tên phiên, đầu vào hay kết quả của công cụ, tên máy chủ MCP, tên skill, tên hay loại subagent, hay bất cứ chữ nào người dùng, Claude hoặc công cụ viết ra. Chỉ có con số và các giá trị cố định trong bảng dưới. Tệp trạng thái của phiên cũng chỉ thêm con số và mã lý do.

| Thuộc tính | Nghĩa |
| :--- | :--- |
| `session.id` | mã phiên |
| `seq` | lần gửi thứ mấy của phiên |
| `trigger` | `stop` (giữa phiên) hoặc `end` (phiên kết thúc) |
| `requests` | số lời gọi API của Claude, cả subagent |
| `turns` | số câu người dùng gõ |
| `compactions` | số lần nén ngữ cảnh |
| `subagents` | số subagent đã chạy |
| `duration_s` | thời gian từ dòng đầu tới dòng cuối của transcript, giây; vắng khi hai mốc trùng nhau |
| `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_creation_tokens` | tổng token theo `usage` của từng yêu cầu, cả subagent |
| `max_context_tokens` | ngữ cảnh lớn nhất của một yêu cầu (input + đọc cache + ghi cache), phiên chính |
| `first_context_tokens` | ngữ cảnh của yêu cầu đầu tiên: gần bằng system prompt, công cụ, bộ nhớ trước khi làm gì |
| `models` | một map: `<mã mô hình>` → `requests`, `output_tokens`; mã mô hình là một khoá nguyên vẹn, không bị tách ở dấu chấm hay gạch ngang; vắng khi phiên chưa có yêu cầu nào; chỉ mã dạng `claude-` + họ mô hình (`opus`, `sonnet`, `haiku`, `fable`) + số phiên bản 1–2 chữ số và ngày 8 chữ số tuỳ chọn (ví dụ `claude-opus-5-5`, `claude-3-5-sonnet-20241022`) được giữ, tối đa 8 mã mỗi bản ghi (cộng `other`); mã khác (bí danh của gateway, mã Bedrock hay Vertex) gộp vào `other` |
| `agents` | một map: `<mã mô hình>` → `calls`, `named`, `unnamed`, `unnamed_custom`, `skill`, `no_skill`, mỗi subagent là một lần gọi, xếp theo mô hình thật nó đã chạy (dòng trả lời đầu tiên của nó), cùng quy tắc mã mô hình và `other` như `models`; `named`: lời gọi có nêu mô hình; `unnamed`: lời gọi tìm thấy và không nêu mô hình; `unnamed_custom`: phần của `unnamed` là subagent tự định nghĩa (không dựng sẵn); `skill` / `no_skill`: subagent có / không gọi công cụ Skill lần nào; vắng khi phiên không có subagent nào đã gọi API |
| `reads` | một map: `turn_max` (số tệp khác nhau nhiều nhất đọc bằng Read trong một lượt), `total` (số tệp khác nhau của từng lượt, cộng qua các lượt), `session` (số tệp khác nhau cả phiên); chỉ phiên chính, không tính subagent; luôn có, phiên không đọc tệp nào thì cả ba là `0` |
| `ctx` | một map: `<loại>` → `chars`, `tokens`, ước tính cái đã vào ngữ cảnh, theo loại (dưới đây); luôn đủ 11 loại |
| `ratio_source`, `chars_per_token` | cách đổi ký tự ra token: `session_fit` khi tỉ lệ khớp được từ chính phiên (độ tăng ngữ cảnh giữa hai yêu cầu, trừ phần Claude viết, so với số ký tự đi vào; cần ít nhất 10.000 token và tỉ lệ trong 1,5–6), không thì `fixed_4` (4 ký tự một token) |
| `mcp_servers`, `mcp_tools` | số máy chủ và công cụ MCP được liệt kê (danh sách công cụ hoãn nạp) hoặc đã dùng trong phiên; vắng khi phiên không nêu tên MCP nào |
| `skills_listed`, `skills_loaded` | số skill được liệt kê; số lần nạp skill |
| `big_reads` | kết quả Read trên 20.000 ký tự |
| `big_bash` | kết quả Bash trên 10.000 ký tự |
| `big_mcp` | kết quả công cụ MCP trên 10.000 ký tự |
| `rereads` | lần đọc lại một tệp đã đọc trong phiên |
| `cache_breaks` | yêu cầu có trên 100.000 token không đọc từ cache |
| `unknown_lines` | dòng transcript không đọc được, kiểu dòng chưa biết (các dòng sổ sách của Claude Code như `api-request`, `queue-operation`, `pr-link`… được đọc qua, không tính), hoặc quá dài (trên 32 MB, hay trên 2 MB sau khi bỏ dữ liệu base64 của ảnh và tài liệu) |
| `truncated` | `1` khi có phần không được đếm: một tệp transcript (phiên chính hay một subagent) vượt 256 MB thì phần sau của tệp đó bị bỏ; đo quá 20 giây, hoặc giữ hơn 500.000 yêu cầu, lời gọi công cụ, tệp đọc và tên MCP, thì phần còn lại và mọi tệp sau bị bỏ |
| `truncated_main` | `1` khi transcript phiên chính bị cắt |
| `truncated_subagents` | số transcript subagent bị cắt hoặc không được đọc |

Các loại trong `ctx`: `tool_read` (Read), `tool_bash` (Bash, PowerShell), `tool_search` (Grep, Glob, LS), `tool_web` (WebFetch, WebSearch), `tool_mcp` (công cụ MCP), `tool_other` (công cụ khác, cả kết quả subagent và skill), `user_prompt` (câu người dùng gõ), `claude_text` (chữ Claude viết và đầu vào các lời gọi công cụ; không tính thinking, transcript không giữ chữ của nó), `attachment` (phụ lục và nhắc hệ thống Claude Code chèn vào), `skill` (thân skill đã nạp), `compact_summary` (tóm tắt khi nén). Ảnh và tài liệu (dữ liệu base64) không được tính. Một khoá không đo được thì vắng mặt, không phải số 0.

Giới hạn của số liệu: các con số ký tự là ước tính từ transcript, không phải số token thật. Dòng nén ngữ cảnh (`compactions`, `ctx` → `compact_summary`) và tên MCP (`mcp_servers`, `mcp_tools`, đọc từ danh sách công cụ hoãn nạp và từ lời gọi công cụ, tên dạng `mcp__<máy chủ>__<công cụ>`) đọc theo hình Claude Code ghi nhưng chưa đo trên transcript thật. Công cụ MCP nạp sẵn mà không được gọi thì không xuất hiện trong transcript, nên không được đếm. `turns` đếm mọi dòng chữ không phải meta của người dùng, nên có thể tính cả dòng đánh dấu ngắt lượt.

Giới hạn của `agents` và `reads`: `unnamed` chỉ nói lời gọi không nêu mô hình; một subagent tự định nghĩa có thể đã chốt mô hình trong tệp định nghĩa của nó, và việc đó không thấy được. `no_skill` nghĩa là subagent không gọi công cụ Skill; skill mà tệp định nghĩa của agent nạp sẵn thì không thấy. Lời gọi được tìm qua tệp `agent-<mã>.meta.json` cạnh transcript subagent: tệp thiếu, hỏng, là liên kết tượng trưng, không phải tệp thường hay trên 64 KiB thì subagent chỉ được tính vào `calls`, nên `named + unnamed` có thể nhỏ hơn `calls`; luôn có `skill + no_skill = calls`. `reads` là mức tối thiểu: tệp đọc qua Bash (`cat`, `head`…) hay công cụ khác không được đếm. Một lượt bắt đầu ở chỗ `turns` tăng; tệp đọc trước câu gõ đầu tiên (ví dụ transcript bắt đầu giữa chừng) tính như một lượt riêng trong `turn_max` và `total`.

`ctx`, `models`, `agents` và `reads` được gửi dưới dạng `kvlistValue` lồng nhau của OTLP, để Axiom xếp mỗi cái vào một map field (`attributes.ctx`, `attributes.models`, …) thay vì thêm một field cho mỗi khoá.

**Xem trước bản ghi.** Lệnh sau, chạy từ gốc kho, in đúng các thuộc tính mà một phiên kết thúc sẽ gửi cho transcript đó (`ctx`, `models`, `agents`, `reads` là object JSON lồng nhau), không gửi gì và không ghi gì:

```sh
python3 plugins/sapp-session/scripts/session.py dry-run ~/.claude/projects/<thư mục dự án>/<mã phiên>.jsonl
```

**Lý do không gửi được** nằm trong tệp trạng thái của phiên, `sapp-session-sapp/sessions/<mã phiên>.json` trong thư mục dữ liệu plugin của Claude Code (thường là `~/.claude/plugins/data/`), khoá `context_reason`, cùng các mã như bản ghi tên phiên (`sent`, `no_endpoint`, `endpoint_refused`, `http_<mã>`, `network`, `tls`, `timeout`, `bad_headers`), thêm `no_transcript`: hook không chỉ tới transcript `<mã phiên>.jsonl` đọc được. Tệp cũng có `context_seq` (bản gửi thành công gần nhất) và thời điểm gửi.

**Tắt riêng số liệu ngữ cảnh**, giữ nhắc và tên phiên: thêm `"context_metrics": false` vào `options` của `sapp-session@sapp` trong `pluginConfigs` (mặc định bật). Khi tắt, plugin không đọc transcript và không gửi bản ghi này.
