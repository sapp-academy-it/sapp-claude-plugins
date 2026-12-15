---
name: it-support-steps
description: "Use when bạn là agent it-support và cần các bước lệnh git/gh cho một việc Git của nhân viên (lưu việc, gửi lên, kiểm tra và merge, làm việc khác, cập nhật, kiểm tra lỗi, lỡ lộ secret). Not for phiên chính hay người dùng: họ giao việc Git cho agent it-support; câu hỏi về luật thì dùng skill sapp-github-guide."
user-invocable: false
---

# Các bước của agent it-support

Mọi việc ghi Git/GitHub là một lệnh `git` hay `gh` viết thẳng (hook thấy và kiểm được). Script trợ giúp chỉ đọc chữ bạn đã lưu ra
file và in bước tiếp: dòng 1 là kết luận, dòng `say:` là câu cho người dùng. Không dùng `$X`, `$(…)`, backtick, heredoc; thay chữ
trong `<…>` bằng giá trị thật, đặt trong nháy kép, không có dấu `"`, `$` hay backtick bên trong.

Mọi lệnh GitHub là `gh api` REST trên `repos/<P>/…` (`P` ở bước chuẩn bị): đó là đường bình thường, không phải đường vòng. Phiên
claude.ai/code trên cloud không có GraphQL, nên `gh pr …` và `gh repo view` không chạy ở đó; hook chỉ cho các lệnh ghi đúng như dưới
đây, trên đúng repo `P`. `<chủ>` là phần trước dấu `/` của `P`.

Script trợ giúp (gọi là `HELPER` dưới đây): `sh "${CLAUDE_PLUGIN_ROOT}/scripts/py.sh" helper.py`. Nếu dòng này còn nguyên chữ
`${CLAUDE_PLUGIN_ROOT}`, tìm đường dẫn thật bằng `ls ~/.claude/plugins/cache/sapp/sapp-it-support/*/scripts/py.sh` rồi dùng nó.

## Chuẩn bị (đầu mỗi việc)

1. `git rev-parse --show-toplevel` → thư mục gốc `R`. Lỗi: người dùng không ở trong repo; báo "Mở Claude Code trong thư mục repo
   rồi nói lại" và dừng.
2. `cd "<R>"`
3. `git rev-parse --git-path sapp-it-support` → thư mục tạm `T` (nằm trong `.git`, không bao giờ bị lưu); `mkdir -p "<T>"`.
4. `git symbolic-ref --short -q refs/remotes/origin/HEAD` → `O` (có thể rỗng).
5. `git config --get remote.origin.url` → `U`.
6. `HELPER info --root "<R>" --remote-head "<O>" --origin "<U>"` → `main` (nhánh chính `M`), `repo` (`P`), `it_contact`, `language`.
   Trả lời bằng `language`. `P` rỗng: repo này không có origin trên GitHub; báo nhắn IT qua `it_contact`, dừng.
7. `git branch --show-current` → nhánh hiện tại `B` (rỗng: không ở nhánh nào).

## Lưu việc ("lưu việc giúp tôi", "lưu lại")

1. `git status --porcelain=v1 -z --untracked-files=all > "<T>/status"`
2. Khi `B` khác rỗng và khác `M`: `gh api "repos/<P>/pulls?head=<chủ>:<B>&state=all&per_page=100" > "<T>/prs.json"`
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
5. `gh api "repos/<P>/pulls?head=<chủ>:<B>&state=open" --jq ".[].html_url"` → link PR đang mở; rỗng thì tạo:
   `gh api "repos/<P>/pulls" -f "base=<M>" -f "head=<B>" -f "title=<tiêu đề ngắn>" -F "body=@<T>/body.md" --jq ".html_url"`.
   Số PR là phần cuối của link.
6. `dangerous`: `gh api "repos/<P>/issues/<số>/labels" -f "labels[]=can-it-duyet"`, rồi (chỉ khi PR vừa tạo ở bước 5)
   `gh api "repos/<P>/issues/<số>/comments" -F "body=@<T>/comment.md"`.
7. Trả câu `say:` kèm link PR. Giải thích: PR là đề nghị đưa phần việc này vào bản chính.

## Kiểm tra và merge ("kiểm tra và merge", "đưa vào bản chính")

1. `B` rỗng hay bằng `M`: báo chưa có PR, dừng.
2. `git fetch origin "<M>"`
3. `gh api "repos/<P>/pulls?head=<chủ>:<B>&state=open" --jq ".[].number"` → số PR `N`. Rỗng: báo nhánh này chưa có PR đang mở,
   nói "gửi lên" trước; dừng.
4. `gh api "repos/<P>/pulls/<N>" > "<T>/view.json"`
5. `git rev-parse HEAD` → `H`.
6. `git diff --name-only -z --no-renames "origin/<M>...HEAD" > "<T>/paths"`
7. `gh api "repos/<P>/commits/<H>/check-runs?per_page=100" > "<T>/checks.json"`, rồi
   `gh api "repos/<P>/commits/<H>/status" > "<T>/statuses.json"`
8. `HELPER merge-plan --root "<R>" --view "<T>/view.json" --checks "<T>/checks.json" --statuses "<T>/statuses.json" --paths "<T>/paths" --local-head "<H>" --comment-out "<T>/comment.md"`
   - `merge <sha>`: `gh api -X PUT "repos/<P>/pulls/<N>/merge" -f "merge_method=squash" -f "sha=<sha>"`, rồi `git switch "<M>"`
     và `git pull --ff-only origin "<M>"`. Báo đã đưa vào bản chính và máy đã về bản chính mới nhất. Nhánh làm việc trên GitHub
     ở lại (hook không cho xoá nhánh); việc đó vô hại.
   - `wait-it call-it`: `gh api "repos/<P>/issues/<N>/labels" -f "labels[]=can-it-duyet"`, rồi
     `gh api "repos/<P>/issues/<N>/comments" -F "body=@<T>/comment.md"`; trả câu `say:`.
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

Chạy lần lượt, mỗi lệnh một lần: `git --version`, `gh --version`, `gh api "repos/<P>" --jq ".permissions"`, `claude --version`,
`git status`. Đọc kết quả:

| Thấy | Nói |
| :--- | :--- |
| không có `git` hay `gh` | cần cài Git (https://git-scm.com/downloads) hay GitHub CLI (https://cli.github.com); nhắn IT nếu cần |
| `gh api` báo `401`, `Bad credentials` hay bảo chạy `gh auth login` | chưa đăng nhập GitHub: chạy `gh auth login` trong terminal (GitHub.com, HTTPS, đăng nhập bằng trình duyệt) |
| `gh api` báo `404` hay `Not Found` | tài khoản không thấy repo này; nhắn IT qua `it_contact` xin quyền |
| `"push":false` | tài khoản chỉ được xem repo này; nhắn IT qua `it_contact` xin quyền ghi |
| `P` rỗng | repo không có origin trên GitHub; nhắn IT |
| `git status` báo đang dở merge hay rebase | nói "cập nhật với nhánh chính" hoặc "lưu việc" để làm tiếp |
| hook chặn | đọc lại lý do hook nêu; làm đúng việc nó bảo, không tìm đường khác |

## Lỡ đưa mật khẩu, khoá, token hay dữ liệu khách hàng lên

Chỉ chạy `HELPER report-secret --root "<R>"` và trả câu `say:`. Không chạy gì khác.
