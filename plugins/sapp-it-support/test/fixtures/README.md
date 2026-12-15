# Fixture: nguồn của từng file

Mọi file là output thật của công cụ, thu ngày 12/12/2026; tên tổ chức, repo, login và đường dẫn được thay bằng tên giả (tổ chức
`hoasen-demo`, repo `sales-agents`, người duyệt `it-reviewer-1`, nhân viên `staff-an`), hình dạng và các trường giữ nguyên.

| File | Lệnh thu | Ghi chú |
| :--- | :--- | :--- |
| `hook/bash.json`, `hook/edit.json`, `hook/write.json` | stdin của hook PreToolUse matcher `*`, Claude Code 2.1.345, `claude -p --settings <file>` | thu thật 12/12 trên máy chủ repo, đã thay đường dẫn; có các khoá tài liệu không nêu (`context_window`, `effort`, `model`, `prompt_id`) |
| `gh/pull.json` | `gh api repos/<o>/<r>/pulls/52` | giữ các trường script đọc |
| `gh/files.json` | `gh api repos/<o>/<r>/pulls/52/files?per_page=100` | 57 file, bỏ `patch`; `gh api --paginate` với `per_page=20` in một mảng duy nhất 57 mục (gh 2.101.0 gộp trang), script vẫn đọc được nhiều mảng nối nhau |
| `gh/files-rename.json` | `gh api repos/<repo công khai>/pulls/<n>/files` | một PR công khai có file đổi tên (`previous_filename`); tên file của mục đổi tên được thay thành `.claude/settings.json` → `docs/old-settings.json` |
| `gh/reviews-approved.json` | `gh api repos/<o>/<r>/pulls/52/reviews` | một review APPROVED thật trên commit đầu |
| `gh/rest-pr-list-head.json` | `gh api "repos/<o>/<r>/pulls?head=<o>:<nhánh>&state=all"` (thu 15/12/2026) | nhánh có PR đã merge: `state` `closed`, `merged_at` có giá trị; giữ các trường script đọc; nhánh không có PR in `[]` |
| `gh/rest-pull-open.json` | `gh api repos/<o>/<r>/pulls/<n>` trên một PR đang mở (thu 15/12/2026) | `mergeable` `true`, `mergeable_state` `clean`; `head.sha` thay bằng sha của các fixture khác |
| `gh/rest-check-runs.json` | `gh api "repos/<o>/<r>/commits/<sha>/check-runs?per_page=100"` (thu 15/12/2026) | ba check `completed` `success`; chỉ giữ `name`, `status`, `conclusion` |
| `gh/rest-status-none.json` | `gh api repos/<o>/<r>/commits/<sha>/status` trên commit không có commit status nào (thu 15/12/2026) | `state` là `pending` dù không có status nào: script đọc từng mục `statuses`, không đọc `state` |
| `git/status-porcelain-z.bin` | `git status --porcelain=v1 -z` trên một repo có xung đột, xoá, sửa, đổi tên, file mới, tên tiếng Việt | git 2.39; với `-z`, mục đổi tên in tên mới rồi tên cũ |
| `hook/bash-agent.json` | stdin của hook PreToolUse (Bash) khi lời gọi đến từ một subagent, Claude Code 2.1.345, `claude -p --agents …` | thu thật 12/12, đã thay đường dẫn; có `agent_id` và `agent_type` (tên agent); lời gọi của phiên chính không có hai khoá này |
| `git/add-dry-run.txt` | `git add --dry-run -A` chạy từ một thư mục con, có file xoá, tên tiếng Việt có khoảng trắng, tên có `"` | git 2.39.5; đường dẫn tính từ gốc repo, không trích dẫn |
| `git/push-behind.txt` | `git push` từ một bản clone cũ lên một nhánh GitHub đã đi tiếp | lời từ chối thật của GitHub (`[rejected] … (fetch first)`), `LC_ALL=C` |

Chưa thu được: lời từ chối khi không có quyền ghi (token của phiên có quyền ghi; thử đẩy lên repo của tổ chức khác là ghi ra ngoài):
agent `it-support` kiểm quyền bằng `permissions.push` của `gh api repos/<o>/<r>`, không đọc chữ lỗi đó. Giá trị `false` và `null` của
`mergeable` (xung đột, GitHub chưa tính xong) và các `conclusion` lỗi của check-run lấy từ tài liệu REST của GitHub, gắn vào hình
dạng thật ở `gh/rest-pull-open.json` và `gh/rest-check-runs.json`.
