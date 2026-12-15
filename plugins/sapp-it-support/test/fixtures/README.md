# Fixture: nguồn của từng file

Mọi file là output thật của công cụ, thu ngày 12/12/2026; tên tổ chức, repo, login và đường dẫn được thay bằng tên giả (tổ chức
`hoasen-demo`, repo `sales-agents`, người duyệt `it-reviewer-1`, nhân viên `staff-an`), hình dạng và các trường giữ nguyên.

| File | Lệnh thu | Ghi chú |
| :--- | :--- | :--- |
| `hook/bash.json` | stdin của hook PreToolUse matcher `*`, Claude Code 2.1.345, `claude -p --settings <file>` | thu thật 12/12 trên máy chủ repo, đã thay đường dẫn; có các khoá tài liệu không nêu (`context_window`, `effort`, `model`, `prompt_id`) |
| `gh/files.json` | `gh api repos/<o>/<r>/pulls/52/files?per_page=100` | 57 file, bỏ `patch`; `gh api --paginate` với `per_page=20` in một mảng duy nhất 57 mục (gh 2.101.0 gộp trang), script vẫn đọc được nhiều mảng nối nhau |
| `gh/files-rename.json` | `gh api repos/<repo công khai>/pulls/<n>/files` | một PR công khai có file đổi tên (`previous_filename`); tên file của mục đổi tên được thay thành `.claude/settings.json` → `docs/old-settings.json` |
| `hook/bash-agent.json` | stdin của hook PreToolUse (Bash) khi lời gọi đến từ một subagent, Claude Code 2.1.345, `claude -p --agents …` | thu thật 12/12, đã thay đường dẫn; có `agent_id` và `agent_type` (tên agent); lời gọi của phiên chính không có hai khoá này |
