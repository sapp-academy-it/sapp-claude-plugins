# Hợp đồng giữa sapp-it-support và bộ cài repo của IT

Plugin `sapp-it-support` cài trên máy mọi nhân viên. Bộ cài repo của IT đặt một dấu vào repo phòng ban; hook của plugin chỉ chạy
trong repo có dấu đó, và là rào duy nhất phía máy (repo phòng ban không còn hook riêng). Lưới sau là kiểm tra trung tâm của IT trên
GitHub: nó gắn cờ và gọi IT cho mọi PR chạm vùng cần IT duyệt, không phụ thuộc máy nhân viên. Hai bên giữ đúng hợp đồng này; đổi gì
thì đổi cả hai bên.

## Dấu

File `.vibemaestro/it-support.json` ở gốc git của repo (thư mục có `.git`):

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
| `it_reviewers` | có | login GitHub hay `org/team` của người duyệt IT: agent gọi tên họ trong PR cần IT duyệt |
| `it_contact` | có | chữ tự do: nhân viên nhắn IT ở đâu. Xuất hiện nguyên văn trong câu "nhắn IT" |
| `language` | có | `vi` hay `en`: ngôn ngữ agent trả lời. Câu chặn của hook luôn bằng tiếng Việt |
| `extra_dangerous` | không | glob thêm vào vùng cần IT duyệt |
| `default_branch` | có | nhánh chính. Vắng hay sai dạng: mọi lệnh đẩy trong repo bị chặn. `main` và `master` luôn được bảo vệ thêm |

Khoá lạ bị bỏ qua. Một khoá sai kiểu hay sai dạng lấy giá trị mặc định an toàn. Có file dấu, dù hỏng hay là symlink hỏng, là repo
có dấu: một dấu hỏng không tắt được rào. Dấu không đọc được: mọi lệnh đẩy bị chặn, thư mục IT vẫn được giữ, lệnh khác vẫn chạy.

## Vùng cần IT duyệt

Danh sách gốc ∪ `extra_dangerous` ∪ `merge.deny_globs` của `.vibemaestro/sdlc.json`.

Danh sách gốc (không cấu hình nào gỡ được): `**/.claude/**`, `**/.claude-plugin/**`, `**/.mcp.json`, `**/hooks/**`, `.github/**`,
`**/CODEOWNERS`, `.vibemaestro/**`, `.githooks/**`, `.husky/**`, `.pre-commit-config.yaml`.

Cú pháp glob của kit: tách đoạn bằng `/`; `**` chỉ đứng thành cả một đoạn (khớp không hay nhiều thư mục); `*` và `?` trong một đoạn;
không `/` đầu; không `[ ] { } \`. So khớp không phân biệt hoa thường. Trước khi so, đường dẫn được chuẩn hoá: NFC, casefold, `\`
thành `/`, bỏ `.` và đoạn rỗng, giải `..`, bỏ dấu chấm và khoảng trắng cuối đoạn (Windows bỏ chúng). Đường dẫn thoát ra ngoài gốc,
có `:`, ký tự điều khiển hay tên ngắn kiểu `CLAUDE~1` thì luôn là nguy hiểm. Một file đổi tên tính cả tên cũ và tên mới; file xoá
cũng tính. `merge.deny_globs` không đọc được thì không quyết được: merge bị chặn.

## Luật cứng của hook (chỉ repo có dấu)

| | Chặn |
| :--- | :--- |
| H1 | đẩy lên nhánh chính (`default_branch`, `main`, `master`), theo đích thật git tính ra (`git push --dry-run --porcelain`) |
| H2 | đẩy ép, xoá nhánh trên GitHub (`git push`, `gh pr merge -d`, `gh api` ghi vào `git/refs`, `contents`, `merges`, lệnh web có cờ ghi tới GitHub) |
| H3 | lệnh đẩy nối với lệnh khác trong một lần gọi, hay kèm `-c`, `--config-env`, biến đặt trước; lệnh khác nối tự do |
| H4 | ghi vào `<gốc>/.claude/**` (trừ `.claude/worktrees/**`), `<gốc>/.vibemaestro/**`, `<gốc>/.git/**` bằng Edit, Write, MultiEdit, NotebookEdit hay lệnh shell |
| H5 | `git commit` và `git push` mang thứ trông như mật khẩu, khoá, token |
| H6 | Claude merge PR chạm vùng cần IT duyệt (`gh pr merge`, `gh api -X PUT …/pulls/N/merge`, tool `mcp__…__merge_pull_request`); merge phải ghim commit đầu PR |
| H7 | dấu không đọc được hay thiếu `default_branch`: chặn mọi lệnh đẩy |

Hook không xét gì ngoài gốc repo (thư mục nhà, `~/.claude`, thư mục cache plugin, `CLAUDE_CONFIG_DIR`). Khi chính hook lỗi (không
có Python 3.9, hết giờ, hỏng), lệnh vẫn chạy, trừ lệnh trong repo có dấu nhắc tới đẩy, merge hay thư mục IT.
