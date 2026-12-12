---
name: it-support-steps
description: "Use when bạn là agent it-support và cần các bước lệnh git/gh cho một việc Git của nhân viên (lưu việc, gửi lên, kiểm tra và merge, làm việc khác, cập nhật, kiểm tra lỗi, lỡ lộ secret). Not for phiên chính hay người dùng: họ giao việc Git cho agent it-support; câu hỏi về luật thì dùng skill sapp-github-guide."
user-invocable: false
---

# Các bước của agent it-support

Mọi việc ghi Git/GitHub là một lệnh `git` hay `gh` viết thẳng (hook thấy và kiểm được). Script trợ giúp chỉ đọc chữ bạn đã lưu ra
file và in bước tiếp: dòng 1 là kết luận, dòng `say:` là câu cho người dùng. Không dùng `$X`, `$(…)`, backtick, heredoc; thay chữ
trong `<…>` bằng giá trị thật, đặt trong nháy kép, không có dấu `"`, `$` hay backtick bên trong.

Script trợ giúp (gọi là `HELPER` dưới đây): `sh "${CLAUDE_PLUGIN_ROOT}/scripts/py.sh" helper.py`. Nếu dòng này còn nguyên chữ
`${CLAUDE_PLUGIN_ROOT}`, tìm đường dẫn thật bằng `ls ~/.claude/plugins/cache/sapp/sapp-it-support/*/scripts/py.sh` rồi dùng nó.

## Chuẩn bị (đầu mỗi việc)

1. `git rev-parse --show-toplevel` → thư mục gốc `R`. Lỗi: người dùng không ở trong repo; báo "Mở Claude Code trong thư mục repo
   rồi nói lại" và dừng.
2. `cd "<R>"`
3. `git rev-parse --git-path sapp-it-support` → thư mục tạm `T` (nằm trong `.git`, không bao giờ bị lưu); `mkdir -p "<T>"`.
4. `git symbolic-ref --short -q refs/remotes/origin/HEAD` → `O` (có thể rỗng).
5. `HELPER info --root "<R>" --remote-head "<O>"` → `main` (nhánh chính `M`), `it_contact`, `language`. Trả lời bằng `language`.
6. `git branch --show-current` → nhánh hiện tại `B` (rỗng: không ở nhánh nào).

## Lưu việc ("lưu việc giúp tôi", "lưu lại")

1. `git status --porcelain=v1 -z --untracked-files=all > "<T>/status"`
2. Khi `B` khác rỗng và khác `M`: `gh pr list --head "<B>" --state all --json number,state,url,labels > "<T>/prs.json"`
3. `HELPER save --root "<R>" --branch "<B>" --main "<M>" --status "<T>/status"` (thêm `--prs "<T>/prs.json"` khi có bước 2)
   - `nothing` hay `conflict …`: trả câu `say:`, dừng.
   - `new-branch …`: `git fetch origin "<M>"`; `HELPER branch-name --topic "<tên việc>"` → `N`; `git switch -c "<N>" "origin/<M>"`
     (phần đang sửa đi theo). Lỗi: báo không chuyển được sang nhánh mới, nhắn IT qua `it_contact`, dừng.
   - `commit-here`: ở lại nhánh `B`.
4. `git add -A`
5. `git commit -m "<mô tả việc bằng lời người dùng, một dòng>"`. Git báo chưa biết tên và email: trả câu hỏi họ tên và email công
   việc; khi có, `git config user.name "<họ tên>"` và `git config user.email "<email>"` rồi commit lại.
6. Hook chặn ở bước 4 hay 5 (file trông như mật khẩu, khoá, hay quá lớn): trả nguyên lý do hook nêu, không lưu.

## Gửi lên / tạo PR ("gửi lên", "tạo PR", "nộp")

1. `git status --porcelain=v1`: còn dòng nào thì làm "Lưu việc" trước. `B` rỗng hay bằng `M`: làm "Lưu việc" trước.
2. `git push -u origin "<B>" > "<T>/push.txt" 2>&1`. Lỗi: `HELPER push-error --root "<R>" --file "<T>/push.txt"`, trả câu `say:`.
3. `git diff --name-only -z --no-renames "origin/<M>...HEAD" > "<T>/paths"`
4. `HELPER prepare-pr --root "<R>" --paths "<T>/paths" --summary "<tóm tắt việc>" --body-out "<T>/body.md" --comment-out "<T>/comment.md"`
   → `normal` hay `dangerous`.
5. `gh pr list --head "<B>" --state open --json number,url` → có PR mở thì dùng số đó; không có:
   `gh pr create --base "<M>" --head "<B>" --title "<tiêu đề ngắn>" --body-file "<T>/body.md"`, rồi đọc số PR từ link in ra.
6. `dangerous`: `gh label create can-it-duyet --color D93F0B --description "Cần IT duyệt" --force`, rồi
   `gh pr edit <số> --add-label can-it-duyet`, rồi (chỉ khi PR vừa tạo ở bước 5) `gh pr comment <số> --body-file "<T>/comment.md"`.
7. Trả câu `say:` kèm link PR. Giải thích: PR là đề nghị đưa phần việc này vào bản chính.

## Kiểm tra và merge ("kiểm tra và merge", "đưa vào bản chính")

1. `B` rỗng hay bằng `M`: báo chưa có PR, dừng.
2. `git fetch origin "<M>"`
3. `gh pr view "<B>" --json number,url,state,headRefOid,mergeable,labels > "<T>/view.json"`
4. `git rev-parse HEAD` → `H`.
5. `git diff --name-only -z --no-renames "origin/<M>...HEAD" > "<T>/paths"`
6. `gh pr checks "<B>" --json name,bucket > "<T>/checks.json" 2>&1`
7. `HELPER merge-plan --root "<R>" --view "<T>/view.json" --checks "<T>/checks.json" --paths "<T>/paths" --local-head "<H>" --comment-out "<T>/comment.md"`
   - `merge <sha>`: `gh pr merge <số> --squash --delete-branch --match-head-commit <sha>`, rồi `git switch "<M>"` và
     `git pull --ff-only origin "<M>"`. Báo đã đưa vào bản chính và máy đã về bản chính mới nhất.
   - `wait-it call-it`: làm bước 6 của "Gửi lên" với `--body-file "<T>/comment.md"` cho bình luận; trả câu `say:`.
   - mọi kết luận khác (`wait-it`, `checks-fail`, `checks-wait`, `conflict`, `unknown`, `send-first`, `not-open`): trả câu `say:`.

## Làm việc khác trong lúc chờ IT ("tôi muốn làm việc khác", "việc mới")

1. `git status --porcelain=v1`: còn thay đổi thì làm "Lưu việc" với mô tả "Lưu tạm trước khi chuyển việc".
2. `git fetch origin "<M>"`; `HELPER branch-name --topic "<tên việc mới>"` → `N`; `git switch -c "<N>" "origin/<M>"`.
3. Báo đã mở nhánh mới từ bản chính mới nhất; việc mới lưu ở đây, không lẫn với việc đang chờ.

## Cập nhật với nhánh chính ("cập nhật", "lấy bản mới")

1. `git status --porcelain=v1` còn thay đổi: làm "Lưu việc" trước.
2. `git fetch origin "<M>"`; `B` bằng `M`: `git merge --ff-only "origin/<M>"`; khác: `git merge --no-edit "origin/<M>"`.
3. Xung đột: `git diff --name-only --diff-filter=U` → trả danh sách file; phiên chính cùng người dùng chọn bản giữ lại rồi giao lại
   "Lưu việc".

## Kiểm tra lỗi ("bị lỗi", "gửi không được", "bị chặn")

Chạy lần lượt, mỗi lệnh một lần: `git --version`, `gh --version`, `gh auth status`, `gh repo view --json viewerPermission`,
`claude --version`, `git status`. Đọc kết quả:

| Thấy | Nói |
| :--- | :--- |
| không có `git` hay `gh` | cần cài Git (https://git-scm.com/downloads) hay GitHub CLI (https://cli.github.com); nhắn IT nếu cần |
| `gh auth status` lỗi | chưa đăng nhập GitHub: chạy `gh auth login` trong terminal (GitHub.com, HTTPS, đăng nhập bằng trình duyệt) |
| `viewerPermission` là `READ` hay `TRIAGE` | tài khoản chỉ được xem repo này; nhắn IT qua `it_contact` xin quyền ghi |
| `viewerPermission` rỗng | không xác định được quyền; nếu gửi lên bị từ chối, nhắn IT |
| `git status` báo đang dở merge hay rebase | nói "cập nhật với nhánh chính" hoặc "lưu việc" để làm tiếp |
| hook chặn | đọc lại lý do hook nêu; làm đúng việc nó bảo, không tìm đường khác |

## Lỡ đưa mật khẩu, khoá, token hay dữ liệu khách hàng lên

Chỉ chạy `HELPER report-secret --root "<R>"` và trả câu `say:`. Không chạy gì khác.
