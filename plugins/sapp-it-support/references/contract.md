# Hợp đồng giữa sapp-it-support (lớp 1) và hook riêng của repo (lớp 2)

Plugin `sapp-it-support` cài trên máy mọi nhân viên. Bộ cài của IT (lớp 2) đặt một dấu vào repo phòng ban; plugin đọc dấu đó để bật
phần chặn merge và đẩy. Hai bên giữ đúng hợp đồng này; đổi gì thì đổi cả hai bên.

## Dấu

File `.vibemaestro/it-support.json` ở gốc git của repo (thư mục `git rev-parse --show-toplevel` in ra):

```json
{
  "schema": 1,
  "it_reviewers": ["it-reviewer-1", "hoasen-demo/it"],
  "it_contact": "nhóm chat \"IT hỗ trợ\"",
  "language": "vi",
  "extra_dangerous": ["agent-config/tools/**"],
  "default_branch": "main"
}
```

| Khoá | Bắt buộc | Nghĩa |
| :--- | :--- | :--- |
| `schema` | có | `1`. Khác 1: các khoá còn lại không được đọc (dùng mặc định) |
| `it_reviewers` | có | login GitHub hay `org/team` của người duyệt IT. Chỉ review APPROVED của một **login** mở khoá merge; `org/team` chỉ được gọi tên trong bình luận (token của nhân viên không đọc chắc được thành viên team) |
| `it_contact` | có | chữ tự do: nhân viên nhắn IT ở đâu. Xuất hiện nguyên văn trong mọi câu "nhắn IT" |
| `language` | có | `vi` hay `en`: ngôn ngữ của câu chặn và câu agent nói |
| `extra_dangerous` | không | glob thêm vào vùng cần IT duyệt |
| `default_branch` | có | nhánh chính. Vắng hay sai dạng: mọi lệnh đẩy trong repo bị chặn (rào không đoán nhánh chính từ cấu hình Git trên máy). `main` và `master` luôn được bảo vệ thêm |

Khoá lạ bị bỏ qua (lớp 2 được thêm khoá). Một khoá sai kiểu hay sai dạng lấy giá trị mặc định an toàn: không người duyệt nào được
tính, `language` `vi`, liên hệ "kênh liên hệ nội bộ của IT", glob sai bị bỏ. Có file dấu, dù hỏng, là repo có dấu: một dấu hỏng không
tắt được phần chặn.

## Vùng cần IT duyệt

Danh sách gốc ∪ `extra_dangerous` ∪ `merge.deny_globs` của `.vibemaestro/sdlc.json`.

Danh sách gốc (không cấu hình nào gỡ được): `**/.claude/**`, `**/.claude-plugin/**`, `**/.mcp.json`, `**/hooks/**`, `.github/**`,
`**/CODEOWNERS`, `.vibemaestro/**`, `.githooks/**`, `.husky/**`, `.pre-commit-config.yaml`.

Cú pháp glob của kit: tách đoạn bằng `/`; `**` chỉ đứng thành cả một đoạn (khớp không hay nhiều thư mục); `*` và `?` trong một đoạn;
không `/` đầu; không `[ ] { } \`. So khớp không phân biệt hoa thường. Trước khi so, đường dẫn được chuẩn hoá: NFC, casefold, `\`
thành `/`, bỏ `.` và đoạn rỗng, giải `..`, bỏ dấu chấm và khoảng trắng cuối đoạn (Windows bỏ chúng). Đường dẫn thoát ra ngoài gốc,
có `:`, ký tự điều khiển hay tên ngắn kiểu `CLAUDE~1` thì luôn là nguy hiểm. Một file đổi tên tính cả tên cũ và tên mới; file xoá
cũng tính. `merge.deny_globs` không đọc được thì không quyết được: merge bị chặn.

## Ai làm gì

| | Lớp 1: plugin `sapp-it-support` | Lớp 2: hook riêng của repo |
| :--- | :--- | :--- |
| Ở đâu | máy mọi nhân viên, mọi repo | chỉ repo IT đã cài |
| Xét | lệnh Bash nhắc git, gh, curl, wget, lệnh web; Edit/Write vào đường dẫn có chữ git; mọi lệnh của agent `it-support` | mọi lời gọi tool |
| Chặn secret khi `git add`/`git commit` | mọi repo | theo bộ cài của IT |
| Chặn merge/đẩy nguy hiểm | chỉ repo có dấu (và mọi repo với agent `it-support`) | có |
| Đẩy | chỉ dạng `git push [-u] <remote> <nhánh>` hay `<nguồn>:<nhánh>`, nhánh đích không phải nhánh chính, remote không có cấu hình `mirror` hay `push`; cấu hình Git trên máy không bao giờ làm một lệnh đẩy được qua | có |
| `git config` ghi | chỉ `user.name`, `user.email`, `core.autocrlf`, `core.longpaths`, `core.quotepath`, `init.defaultBranch`, `pull.rebase`, `push.autoSetupRemote` | theo bộ cài của IT |
| Ghi vào thư mục `.git` (lệnh shell, Edit/Write) | chặn, trừ thư mục tạm `.git/sapp-it-support/` của agent (chuyển hướng `>`, `mkdir`, tham số của script trợ giúp và của `gh`) | có |
| Ghi vào thư mục cài plugin của Claude Code (`<thư mục cấu hình>/plugins/cache/sapp/…`) | chặn khi xét chặt | có |
| Ghi GitHub bằng `gh api` | chỉ bốn lệnh REST trên đúng repo `origin`: tạo PR, bình luận, gắn nhãn, merge (xét như `gh pr merge`); tệp gửi kèm chỉ từ thư mục tạm | có |
| Chặn sửa `.claude/`, `.vibemaestro/`, tool MCP | không | có |
| Thư mục hook không theo được (`cd $D`) | giữ trạng thái thư mục trước đó | tính là có dấu (bản lớp 2 đặt `STRICT_UNKNOWN_DIR = True` trong `scripts/hook.py`) |
| Khi chính nó lỗi (không Python, hết giờ, crash) | cho qua | chặn |

Agent `it-support` làm mọi việc ghi Git/GitHub bằng lệnh `git`/`gh api` REST viết thẳng (phiên claude.ai/code trên cloud không có
GraphQL); script trợ giúp của nó (`scripts/helper.py`) chỉ đọc file agent đã ghi và không bao giờ chạy git, gh hay mở mạng. Lớp 1
tin script nằm cạnh chính nó; lớp 2 chỉ tin bản Claude Code cài từ marketplace `sapp`
(`<thư mục cấu hình Claude>/plugins/cache/sapp/sapp-it-support/<phiên bản>/scripts/`, thư mục cấu hình là `$CLAUDE_CONFIG_DIR` hay
`~/.claude`), xét cả đường viết ra lẫn đường đã giải symlink; bản trong repo hay ở chỗ khác bị chặn. Hai bên không dựa vào script để ghi.

Giới hạn của lớp 1 (lưới sau là lớp 2 và review trên GitHub): lệnh không có chữ git, gh, curl, wget hay lệnh web đi qua bộ lọc đầu
(`$G push origin main`, `rg --pre ./x.sh foo`); `http PUT …` của httpie không bị xét là ghi lên GitHub. `git merge main` trên nhánh
làm việc được phép: nó không đụng nhánh chính.
