# Fixture: nguồn của từng file

Mọi file là output thật của công cụ, thu ngày 12/12/2026; tên tổ chức, repo, login và đường dẫn được thay bằng tên giả (tổ chức
`hoasen-demo`, repo `sales-agents`, người duyệt `it-reviewer-1`, nhân viên `staff-an`), hình dạng và các trường giữ nguyên.

| File | Lệnh thu | Ghi chú |
| :--- | :--- | :--- |
| `hook/bash.json`, `hook/edit.json`, `hook/write.json` | stdin của hook PreToolUse matcher `*`, Claude Code 2.1.345, `claude -p --settings <file>` | thu thật 12/12 trên máy chủ repo, đã thay đường dẫn; có các khoá tài liệu không nêu (`context_window`, `effort`, `model`, `prompt_id`) |
| `gh/pr-view.json` | `gh pr view 52 --json files,reviews,labels,baseRefName,headRefOid,number,changedFiles,author,url,state,mergeable,mergeStateStatus` | gh 2.101.0; `files` cắt còn 5 mục. Tác giả là bot thì gh in `app/<tên>`, REST in `<tên>[bot]`: guard đọc tác giả từ REST |
| `gh/pull.json` | `gh api repos/<o>/<r>/pulls/52` | giữ các trường script đọc |
| `gh/files.json` | `gh api repos/<o>/<r>/pulls/52/files?per_page=100` | 57 file, bỏ `patch`; `gh api --paginate` với `per_page=20` in một mảng duy nhất 57 mục (gh 2.101.0 gộp trang), script vẫn đọc được nhiều mảng nối nhau |
| `gh/files-rename.json` | `gh api repos/<repo công khai>/pulls/<n>/files` | một PR công khai có file đổi tên (`previous_filename`); tên file của mục đổi tên được thay thành `.claude/settings.json` → `docs/old-settings.json` |
| `gh/reviews-approved.json` | `gh api repos/<o>/<r>/pulls/52/reviews` | một review APPROVED thật trên commit đầu |
| `gh/commit-pulls.json` | `gh api repos/<o>/<r>/commits/<sha>/pulls` | giữ các trường script đọc |
| `gh/compare.json` | `gh api repos/<o>/<r>/compare/<a>...<b>` | bỏ `patch` |
| `gh/checks.json` | `gh pr checks 172 --json name,state,bucket` | có `bucket` `pass` và `skipping` |
| `gh/checks-pending.json` | `gh pr checks <n> --json name,state,bucket` trên một PR vừa mở | một check `pending`, còn lại `skipping` |
| `gh/pr-view-mergeable.json` | `gh pr view <n> --json mergeable,mergeStateStatus` trên một PR nháp đang mở | `MERGEABLE` cùng `BLOCKED`: script chỉ đọc `mergeable` |
| `gh/checks-none.stderr.txt` | `gh pr checks 1 -R <repo công khai không có CI> --json name,state,bucket` | stderr, mã thoát 1 |
| `gh/pr-list-head.json`, `gh/pr-list-none.json` | `gh pr list --head <nhánh> --state all --json number,state,url,headRefOid,labels` | nhánh có PR đã merge; nhánh không có PR in `[]` |
| `gh/pr-view-comments.json` | `gh pr view 172 --json comments` | nội dung bình luận được thay bằng dấu mốc của it-support |
| `gh/repo-view-app-token.json` | `gh repo view --json viewerPermission,defaultBranchRef` | token của một GitHub App nhận `viewerPermission` rỗng: `doctor` báo "không xác định", không báo "không có quyền" |
| `git/status-porcelain.txt`, `git/status-porcelain-z.bin` | `git status --porcelain=v1` và `-z` trên một repo có xung đột, xoá, sửa, đổi tên, file mới, tên tiếng Việt | git 2.39; với `-z`, mục đổi tên in tên mới rồi tên cũ |
| `git/push-behind.txt` | `git push` từ một bản clone cũ lên một nhánh GitHub đã đi tiếp | lời từ chối thật của GitHub (`[rejected] … (fetch first)`), `LC_ALL=C` |
| `claude-version.txt` | `claude --version` | `2.1.290 (Claude Code)` |

Chưa thu được: lời từ chối khi không có quyền ghi (token của phiên có quyền ghi; thử đẩy lên repo của tổ chức khác là ghi ra ngoài):
script kiểm quyền bằng `viewerPermission`, không đọc chữ lỗi đó. Giá trị `CONFLICTING` và `UNKNOWN` của `mergeable` lấy từ enum
`MergeableState` của tài liệu GitHub GraphQL, gắn vào hình dạng thật ở `gh/pr-view-mergeable.json`.
