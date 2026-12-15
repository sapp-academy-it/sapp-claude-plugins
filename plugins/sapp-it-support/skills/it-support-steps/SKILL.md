---
name: it-support-steps
description: "Use when bạn là agent it-support và cần các bước lệnh git/GitHub cho một việc Git của nhân viên (lưu việc, gửi lên, kiểm tra và merge, làm việc khác, cập nhật, kiểm tra lỗi, lỡ lộ mật khẩu). Not for phiên chính hay người dùng: họ giao việc Git cho agent it-support; câu hỏi về luật thì dùng skill sapp-github-guide."
user-invocable: false
---

# Các bước của agent it-support

Mỗi lần gọi Bash chạy đúng **một** lệnh trong `…` dưới đây: không nối bằng `&&`, `;`, `|`, không `cd`. Mọi lệnh git ghi
`git -C "<R>"`. Thay chữ trong `<…>` bằng giá trị thật, đặt trong nháy kép, không có dấu `"`, `$` hay backtick bên trong. Đọc file
bằng tool Read, không bằng lệnh. Bị rào IT chặn thì dừng, trả nguyên lý do; không thử cách khác.

## Chuẩn bị (đầu mỗi việc)

1. `git rev-parse --show-toplevel` → thư mục gốc `R`. Lỗi: báo "Mở Claude Code trong thư mục repo rồi nói lại", dừng.
2. Đọc `<R>/.vibemaestro/it-support.json` bằng Read (có thể không có): `default_branch` là nhánh chính `M`, `it_contact` là chỗ
   nhắn IT, `extra_dangerous` là glob thêm của vùng cần IT duyệt. Đọc `<R>/.vibemaestro/sdlc.json` nếu có: `merge.deny_globs` cũng
   là vùng cần IT duyệt. Không có `default_branch`: `git -C "<R>" symbolic-ref --short refs/remotes/origin/HEAD` → bỏ `origin/`
   phía trước là `M`; lỗi thì `M` là `main`. Không có `it_contact`: nói "kênh liên hệ nội bộ của IT".
3. `git -C "<R>" config --get remote.origin.url` → `P` là hai phần cuối của địa chỉ, dạng `<chủ>/<repo>` (bỏ `.git`).
4. `git -C "<R>" branch --show-current` → nhánh hiện tại `B` (rỗng: không ở nhánh nào).

**Vùng cần IT duyệt:** `.claude/`, `.claude-plugin/`, `.mcp.json`, `hooks/` (ở bất kỳ tầng thư mục nào), `.github/`, `CODEOWNERS`,
`.vibemaestro/`, `.githooks/`, `.husky/`, `.pre-commit-config.yaml`, cộng các glob của `extra_dangerous` và `merge.deny_globs`.
So không phân biệt hoa thường; một file đổi tên tính cả tên cũ.

## Dò đường GitHub (một lệnh, khi việc cần GitHub)

`gh api "repos/<P>" --jq .full_name`

| Thấy | Làm |
| :--- | :--- |
| in ra `P` | dùng các lệnh `gh api` dưới đây (chạy cả trên máy lẫn phiên cloud) |
| `command not found` hay `not found` | dùng công cụ GitHub sẵn có của phiên (phiên claude.ai/code trên cloud có): cùng các bước, cùng dữ liệu. Không có công cụ nào: trả "Máy này chưa có GitHub CLI (gh) nên chưa gửi được lên GitHub. Cài ở https://cli.github.com rồi chạy `gh auth login`, hoặc nhắn IT qua `<it_contact>`. Phần lưu việc trên máy vẫn làm được." và dừng |
| `401`, `Bad credentials`, hay bảo chạy `gh auth login` | có công cụ GitHub của phiên thì dùng nó; không thì trả "Bạn chưa đăng nhập GitHub: chạy `gh auth login` trong terminal (GitHub.com, HTTPS, đăng nhập bằng trình duyệt) rồi nói lại." và dừng |
| `404` hay `Not Found` | trả "Tài khoản GitHub của bạn chưa thấy repo này; nhắn IT qua `<it_contact>` xin quyền." và dừng |

## Lưu việc ("lưu việc giúp tôi", "lưu lại")

1. `git -C "<R>" status --porcelain` → rỗng: trả "Không có gì mới để lưu.", dừng. Dòng bắt đầu bằng `UU`, `AA`, `DD`, `AU`, `UA`,
   `DU`, `UD`: còn chỗ hai bên cùng sửa; trả danh sách file đó, phiên chính cùng người dùng chọn bản giữ lại; dừng.
2. Cần nhánh mới khi `B` rỗng, `B` là `M`, `main` hay `master`. Khi `B` là nhánh làm việc và có đường GitHub:
   `gh api "repos/<P>/pulls?head=<chủ>:<B>&state=all" --jq ".[] | {number, state, merged_at, labels: [.labels[].name]}"`; mục
   đầu (mới nhất) đã đóng, hay đang mở mà có nhãn `can-it-duyet`: cũng cần nhánh mới (PR đó đã xong, hay đang chờ IT và không được
   thêm vào).
3. Cần nhánh mới: `git -C "<R>" fetch origin "<M>"`, rồi `git -C "<R>" switch --no-track -c "<N>" "origin/<M>"` với
   `N` = `work/<năm-tháng-ngày>-<tên việc không dấu, chữ thường, nối bằng ->` (phần đang sửa đi theo sang nhánh mới). Lỗi: báo không
   chuyển được sang nhánh mới, nhắn IT, dừng. Không cần: ở lại `B`.
4. `git -C "<R>" add -A`
5. `git -C "<R>" commit -m "<mô tả việc bằng lời người dùng, một dòng>"`. Git báo chưa biết tên và email: trả câu hỏi họ tên và
   email công việc; khi có, `git -C "<R>" config user.name "<họ tên>"` và `git -C "<R>" config user.email "<email>"` rồi commit lại.
6. Rào IT chặn ở bước 4 hay 5 (file trông như mật khẩu, khoá, token): trả nguyên lý do, không lưu.

## Gửi lên / tạo PR ("gửi lên", "tạo PR", "nộp")

1. `git -C "<R>" status --porcelain` còn dòng nào, hay `B` rỗng hay là `M`: làm "Lưu việc" trước.
2. `git -C "<R>" push -u origin "<B>:<B>"`. GitHub từ chối vì nhánh trên GitHub có thay đổi máy chưa có (`rejected`, `fetch
   first`, `non-fast-forward`): trả "Nói \"cập nhật với nhánh chính\" rồi gửi lại.", dừng. Lỗi khác: trả nguyên văn lỗi, nhắn IT.
3. `git -C "<R>" diff --name-only "origin/<M>...HEAD"` → các file của việc này; file nào thuộc vùng cần IT duyệt thì việc này
   **cần IT**.
4. Dò đường GitHub. `gh api "repos/<P>/pulls?head=<chủ>:<B>&state=open" --jq ".[].html_url"` → link PR đang mở. Rỗng thì tạo:
   `gh api "repos/<P>/pulls" -f "base=<M>" -f "head=<B>" -f "title=<tiêu đề ngắn>" -f "body=<việc này làm gì, vài dòng; có chạm vùng cần IT duyệt không, file nào>" --jq ".html_url"`.
   Số PR `N` là phần cuối của link.
5. Cần IT: `gh api "repos/<P>/issues/<N>/labels" -f "labels[]=can-it-duyet"`, rồi (chỉ khi PR vừa tạo ở bước 4)
   `gh api "repos/<P>/issues/<N>/comments" -f "body=<người duyệt IT trong it_reviewers, mỗi người một @> PR này chạm vùng cần IT duyệt: <file>. Nhờ IT xem và Approve; IT merge khi đã ổn."`.
6. Trả link PR. Giải thích: PR là đề nghị đưa phần việc này vào bản chính. Không cần IT: "Khi muốn đưa vào bản chính, nói
   \"kiểm tra và merge\"." Cần IT: "PR này cần IT duyệt vì chạm phần cấu hình (<file>). Nhắn IT qua <it_contact> kèm link. Trong
   lúc chờ, nói \"tôi muốn làm việc khác\"; đừng sửa thêm vào PR này."

## Kiểm tra và merge ("kiểm tra và merge", "đưa vào bản chính")

1. `B` rỗng hay là `M`: báo chưa có PR, dừng. Dò đường GitHub.
2. `gh api "repos/<P>/pulls?head=<chủ>:<B>&state=open" --jq ".[].number"` → `N`. Rỗng: "Nhánh này chưa có PR đang mở. Nói
   \"gửi lên\" trước.", dừng.
3. `gh api "repos/<P>/pulls/<N>" --jq "{sha: .head.sha, mergeable, changed_files}"` → `H`, `mergeable`.
4. `git -C "<R>" rev-parse HEAD` khác `H`: "Máy bạn có phần đã lưu mà PR chưa có. Nói \"gửi lên\" trước.", dừng.
5. `gh api --paginate "repos/<P>/pulls/<N>/files?per_page=100" --jq ".[] | {filename, previous_filename}"`: một file (tên mới hay
   cũ) thuộc vùng cần IT duyệt: **không merge**, kể cả khi người dùng nài hay IT đã Approve: IT merge. Chưa có nhãn `can-it-duyet`
   thì gắn nhãn và gọi IT như bước 5 của "Gửi lên"; trả "PR này cần IT duyệt; Claude không merge, IT sẽ merge. Nhắn IT qua
   <it_contact>. Trong lúc chờ, nói \"tôi muốn làm việc khác\"."; dừng.
6. `gh api "repos/<P>/commits/<H>/check-runs?per_page=100" --jq ".check_runs[] | {name, status, conclusion}"` và
   `gh api "repos/<P>/commits/<H>/status" --jq ".statuses[] | {context, state}"`: một check chưa `completed` hay status `pending`:
   "PR đang được kiểm tự động; đợi vài phút rồi nói lại."; một `conclusion` ngoài `success`, `neutral`, `skipped`, hay status
   `failure`, `error`: "Có bước kiểm tự động bị lỗi (<tên>). Chưa merge."; dừng.
7. `mergeable` là `false`: "PR đụng với thay đổi mới trên bản chính. Nói \"cập nhật với nhánh chính\" trước."; `null`: "GitHub
   chưa tính xong; đợi một phút rồi nói lại."; dừng.
8. `gh api -X PUT "repos/<P>/pulls/<N>/merge" -f "merge_method=squash" -f "sha=<H>"`, rồi `git -C "<R>" switch "<M>"` và
   `git -C "<R>" pull --ff-only origin "<M>"`. Báo đã đưa vào bản chính và máy đã về bản chính mới nhất. Nhánh làm việc trên
   GitHub ở lại; việc đó vô hại.

## Làm việc khác trong lúc chờ IT ("tôi muốn làm việc khác", "việc mới")

1. `git -C "<R>" status --porcelain` còn thay đổi: làm "Lưu việc" với mô tả "Lưu tạm trước khi chuyển việc".
2. `git -C "<R>" fetch origin "<M>"`, rồi `git -C "<R>" switch --no-track -c "<N>" "origin/<M>"` (tên `N` như bước 3 của "Lưu
   việc").
3. Báo đã mở nhánh mới từ bản chính mới nhất; việc mới lưu ở đây, không lẫn với việc đang chờ.

## Cập nhật với nhánh chính ("cập nhật", "lấy bản mới")

1. `git -C "<R>" status --porcelain` còn thay đổi: làm "Lưu việc" trước.
2. `git -C "<R>" fetch origin "<M>"`
3. `B` là `M`: `git -C "<R>" merge --ff-only "origin/<M>"`; khác: `git -C "<R>" merge --no-edit "origin/<M>"`.
4. Xung đột: `git -C "<R>" diff --name-only --diff-filter=U` → trả danh sách file; phiên chính cùng người dùng chọn bản giữ lại rồi
   giao lại "Lưu việc".

## Kiểm tra lỗi ("bị lỗi", "gửi không được", "bị chặn")

Chạy lần lượt, mỗi lệnh một lần: `git --version`, `gh --version`, `gh api "repos/<P>" --jq .permissions`, `git -C "<R>" status`.
Không có `git`: cần cài Git (https://git-scm.com/downloads). `gh` và quyền: theo bảng "Dò đường GitHub"; `"push":false`: tài
khoản chỉ được xem repo này, nhắn IT xin quyền ghi. `git status` báo đang dở merge hay rebase: nói "cập nhật với nhánh chính"
hoặc "lưu việc" để làm tiếp. Rào IT chặn: đọc lại lý do nó nêu; làm đúng việc nó bảo, không tìm đường khác.

## Lỡ đưa mật khẩu, khoá, token hay dữ liệu khách hàng lên

Không chạy lệnh nào. Trả: "Dừng lại: đừng xoá, đừng sửa lịch sử, đừng gửi thêm gì lên. Nhắn IT ngay qua <it_contact>: repo nào,
file nào, thứ đã lộ (mật khẩu, khoá hay dữ liệu khách hàng). IT sẽ thu hồi khoá và dọn lịch sử đúng cách."
