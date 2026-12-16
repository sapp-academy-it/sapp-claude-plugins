# Fixture: nguồn của từng file

| File | Nguồn | Ghi chú |
| :--- | :--- | :--- |
| `hook/start-titled.json`, `hook/prompt-titled.json` | stdin thật của hook SessionStart và UserPromptSubmit, Claude Code 2.1.332, `claude -p --settings <file> -n "Báo cáo doanh thu tháng 12" "<prompt>"` | đường dẫn (`transcript_path`, `cwd`) thay bằng người dùng giả `staff-an`; prompt là câu giả có đường dẫn tệp, để test thấy nó không bị gửi đi |
| `hook/start-untitled.json`, `hook/prompt-untitled.json` | như trên, không có `-n` | không có khoá `session_title`, đúng như hooks.md: "present only when one is set" |
| `transcript/5e5510a0-….jsonl`, `transcript/5e5510a0-…/subagents/agent-….jsonl` | transcript thật của một phiên Claude Code 2.1.290 (dòng lệnh, Linux) và của một subagent của phiên đó, lấy từ `~/.claude/projects/` | mọi chuỗi thay bằng chữ giả cùng độ dài (cùng chuỗi gốc thì cùng chữ giả, nên tệp đọc lại vẫn là đọc lại); giữ nguyên kiểu dòng, mã, số, dấu thời gian, tên công cụ; mã phiên đổi sang mã giả. Không có dòng nén ngữ cảnh và không có MCP: hai hình đó test dựng từ các dòng thật này |
| `transcript/5e5510a0-…/subagents/agent-….meta.json` | dựng theo các khoá coordinator đếm trên tệp meta thật của Claude Code (16/12/2026): `toolUseId`, `isBuiltIn`, `agentType`, `spawnDepth`, `model`, `launchedOnNamedModel` | giá trị giả: `toolUseId` là mã của lời gọi Agent có `model: haiku` trong transcript chính (kết quả của lời gọi đó mang `agentId` của subagent này), `model` là bí danh `haiku`, `agentType` là chữ giả của `subagent_type` trong lời gọi |
| `transcript/bookkeeping-lines.jsonl` | các kiểu dòng sổ sách (`type`) mà một transcript thật của Claude Code 2.1.34x có, coordinator đếm trên máy mình (chỉ tên kiểu, không nội dung) | một dòng mỗi kiểu, mọi giá trị khác là giả; test kiểm các kiểu này được đọc qua, không tính vào `unknown_lines` |
| `otlp-logs-example.json` | `examples/logs.json` của open-telemetry/opentelemetry-proto, nhánh `main` | ví dụ chính thức của bản mã hoá OTLP/HTTP JSON cho log; test so tên khoá của bản ghi với nó |

Hình của stdin khớp ví dụ trong code.claude.com/docs/en/hooks.md (SessionStart: `session_id`, `transcript_path`, `cwd`,
`hook_event_name`, `source`; UserPromptSubmit thêm `prompt_id`, `permission_mode`, `prompt`); `session_title` chỉ có ở phiên có tên
tự đặt. Claude Code 2.1.290 cho cùng hình.
