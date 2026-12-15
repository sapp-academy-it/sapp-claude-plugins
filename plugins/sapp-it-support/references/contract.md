# Hợp đồng giữa sapp-it-support và bộ cài của IT

Plugin `sapp-it-support` cài trên máy mọi nhân viên và là rào duy nhất: repo phòng ban không mang hook hay guard riêng. Bộ cài của
IT chỉ đặt một dấu vào repo phòng ban; plugin đọc dấu đó để bật phần chặn merge, đẩy và phần giữ cấu hình IT của repo. Hai bên giữ
đúng hợp đồng này; đổi gì thì đổi cả hai bên.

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

Khoá lạ bị bỏ qua. Một khoá sai kiểu hay sai dạng lấy giá trị mặc định an toàn: không người duyệt nào được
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

| | Plugin `sapp-it-support` |
| :--- | :--- |
| Ở đâu | máy mọi nhân viên, mọi repo |
| Xét | trong repo có dấu: mọi lệnh Bash và mọi Edit/Write; ở chỗ khác: lệnh Bash nhắc git, gh, curl, wget, lệnh web, `.claude` hay `.vibemaestro`, Edit/Write vào đường dẫn có chữ git; mọi lệnh của agent `it-support` |
| Chặn secret khi `git add`/`git commit` | mọi repo |
| Chặn merge/đẩy nguy hiểm | chỉ repo có dấu (và mọi repo với agent `it-support`) |
| Đẩy | chỉ dạng `git push [-u] <remote> <nhánh>` hay `<nguồn>:<nhánh>`, nhánh đích không phải nhánh chính, remote không có cấu hình `mirror` hay `push`; nhánh đang theo dõi một nhánh khác tên phải viết rõ đích (`<nhánh>:<nhánh>`); cấu hình Git trên máy không bao giờ làm một lệnh đẩy được qua |
| `git config` ghi | chỉ `user.name`, `user.email`, `core.autocrlf`, `core.longpaths`, `core.quotepath`, `init.defaultBranch`, `pull.rebase`, `push.autoSetupRemote` |
| Ghi vào thư mục `.git` của repo (lệnh shell, Edit/Write) | chặn, trừ thư mục tạm `sapp-it-support` của agent trong `.git` (chuyển hướng `>`, tham số của script trợ giúp và của `gh`); script trợ giúp tự tạo thư mục này |
| Sửa, chuyển, xoá `.claude/` và `.vibemaestro/` ở gốc repo có dấu | chặn với mọi phiên, mọi lệnh không chỉ đọc nêu tên chúng (kể cả qua `..`, symlink, hoa thường, tên ngắn `CLAUDE~1`) và Edit/Write; cùng tên ở chỗ khác (`~/.claude`, thư mục con) không bị xét |
| Ghi GitHub bằng `gh api` | chỉ bốn lệnh REST trên đúng repo `origin`: tạo PR, bình luận, gắn nhãn, merge (xét như `gh pr merge`); tệp gửi kèm chỉ từ thư mục tạm |
| Đường dẫn ngoài repo (thư mục nhà, `~/.claude`, thư mục cài plugin, `$CLAUDE_CONFIG_DIR`) | không xét với phiên của nhân viên; agent `it-support` vẫn không ghi vào file cấu hình Git, thư mục `.git` nào hay thư mục cài plugin |
| Thư mục hook không theo được (`cd $D`) | giữ trạng thái thư mục trước đó |
| Khi chính nó lỗi (không Python, hết giờ, crash) | cho qua |

Agent `it-support` làm mọi việc ghi Git/GitHub bằng lệnh `git`/`gh api` REST viết thẳng, mỗi lần gọi Bash một lệnh (phiên
claude.ai/code trên cloud không có GraphQL); script trợ giúp của nó (`scripts/helper.py`) chỉ đọc file agent đã ghi, tự tạo thư mục
tạm và không bao giờ chạy git, gh hay mở mạng. Hook chỉ tin script nằm cạnh chính nó, gọi một mình (không nối với lệnh khác), xét cả
đường viết ra lẫn đường đã giải symlink. Plugin không dựa vào script để ghi.

Giới hạn (lưới sau là review trên GitHub): ở repo không có dấu, lệnh không có chữ git, gh, curl, wget hay lệnh web đi qua bộ lọc đầu
(`$G push origin main`, `rg --pre ./x.sh foo`); ở repo có dấu, lệnh hook không đọc rõ mà không nêu git, gh, `.claude` hay
`.vibemaestro` vẫn được cho qua để không chặn việc thường; chương trình tự tính đường dẫn (`find … -delete`, `xargs`, `tar`, `rsync`,
`git apply`, `git rm -r .`) và symlink tạo rồi dùng ngay trong cùng lệnh vẫn đổi được `.claude/`, `.vibemaestro/`; `http PUT …` của httpie không bị xét là ghi lên GitHub. `git merge main`
trên nhánh làm việc được phép: nó không đụng nhánh chính. Rào chỉ chạy khi plugin bật và hook chạy được: nó cho qua khi chính nó lỗi.
