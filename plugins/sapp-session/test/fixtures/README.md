# Fixture: nguồn của từng file

| File | Nguồn | Ghi chú |
| :--- | :--- | :--- |
| `hook/start-titled.json`, `hook/prompt-titled.json` | stdin thật của hook SessionStart và UserPromptSubmit, Claude Code 2.1.332, `claude -p --settings <file> -n "Báo cáo doanh thu tháng 12" "<prompt>"` | đường dẫn (`transcript_path`, `cwd`) thay bằng người dùng giả `staff-an`; prompt là câu giả có đường dẫn tệp, để test thấy nó không bị gửi đi |
| `hook/start-untitled.json`, `hook/prompt-untitled.json` | như trên, không có `-n` | không có khoá `session_title`, đúng như hooks.md: "present only when one is set" |
| `otlp-logs-example.json` | `examples/logs.json` của open-telemetry/opentelemetry-proto, nhánh `main` | ví dụ chính thức của bản mã hoá OTLP/HTTP JSON cho log; test so tên khoá của bản ghi với nó |

Hình của stdin khớp ví dụ trong code.claude.com/docs/en/hooks.md (SessionStart: `session_id`, `transcript_path`, `cwd`,
`hook_event_name`, `source`; UserPromptSubmit thêm `prompt_id`, `permission_mode`, `prompt`); `session_title` chỉ có ở phiên có tên
tự đặt. Claude Code 2.1.290 cho cùng hình.
