# Hook chặn merge (guard.py): chặn gì, cho qua gì, giới hạn

Hook PreToolUse, matcher `*`, gọi qua `py.sh` với `onFailure: block`. Thoát 0 là cho qua, 2 là chặn kèm một câu lý do bằng ngôn ngữ
của cấu hình. Lỗi nào cũng chặn: stdin không phải JSON, thiếu trường, sai kiểu, `gh` lỗi, cấu hình mất, không có Python.

## Theo tool

| Tool | Guard làm gì |
| :--- | :--- |
| `Edit`, `Write`, `MultiEdit`, `NotebookEdit` | chặn file trong `.claude/` hay `.vibemaestro/` ở gốc repo, kể cả hoa thường khác, dấu chấm hay khoảng trắng cuối, `:stream`, tên ngắn `CLAUDE~1`, symlink trỏ vào đó. `agent-config/.claude/` (thư mục sản phẩm) sửa được; PR của nó cần IT duyệt |
| `Bash`, `PowerShell`, `Monitor`, tool lạ có trường `command` | xem dưới |
| `mcp__*` | tên tool đọc (`get`, `list`, `search`, `read`) cho qua; tên có `merge`, `push`, `commit`, `update_ref`, `create_or_update_file`… chặn; server tên có `git`/`github` chỉ cho tool đọc |
| tool khác | cho qua |

Trước mọi lệnh shell và mọi lần sửa file, guard kiểm file đã commit trong `.claude/` và `.vibemaestro/` có bị đổi trong cây làm việc
không, và `.claude/settings.local.json` có tắt hook không. Có thì chặn mọi lệnh sau, bảo nhắn IT.

## Lệnh shell

Lệnh không có chữ nào trong danh sách nhạy cảm (git, gh, curl, wget, lệnh web PowerShell, shell, trình thông dịch, `$`, backtick, ký
tự glob, `.claude`, …, sau khi bỏ nháy và `\`) đi qua ngay. Còn lại, guard tách lệnh thành từng đoạn (`;`, `&&`, `||`, `|`, `&`, xuống
dòng, ngoặc) và đọc từng đoạn như shell đọc. Đoạn chạy git, gh, công cụ web, shell hay trình thông dịch chỉ qua khi nó là một dạng
guard đọc chính xác; mọi dạng khác bị chặn với câu "lệnh không rõ ràng, hãy viết lệnh thẳng":

- thay thế lệnh `$(…)`, backtick, `<(…)`, here-document, `$'…'`, ngoặc nhọn trong chữ, biến ở vị trí tên lệnh hay ở đối số git/gh;
- `eval`, `source`, `.`, `alias`, `sudo`, `iex`, `cmd /c`, `pwsh -EncodedCommand`, `pwsh -File`, shell hay trình thông dịch đọc từ
  ống hay không có lệnh, `xargs` hay `find -exec` chạy git/gh/shell;
- lệnh con của git hay gh không có trong danh sách (bí danh, extension), `git -c`, `git config alias.*`, đặt biến `GIT_*`, `GH_*`;
- `python -c`, `node -e`, file script Python hay Node mà chữ có `subprocess`, `system`, `exec`, `http`, `gh`, `git`, `token`…;
  file script shell được đọc và kiểm như lệnh.

Dạng đọc được thì xét:

- `gh pr merge` (mọi dạng chọn PR, `-R` trước hay sau): phải có `--match-head-commit <sha>` bằng commit đầu PR; `--auto`, `--admin`,
  cờ lạ bị chặn; số file đọc được phải bằng `changed_files`; PR chạm vùng cần IT duyệt cần review APPROVED của người trong
  `it_reviewers` (không phải tác giả) trên đúng commit đầu, và review quyết định mới nhất của người đó không phải CHANGES_REQUESTED
  hay DISMISSED.
- `git push`: chặn khi đích là nhánh chính (tên cấu hình, `main`, `master`, mọi cách viết), khi không ghi refspec mà nhánh hiện tại
  hay upstream là nhánh chính, khi `push.default=matching` hay có `remote.*.push`, mọi cờ ép, xoá, `--all`, `--mirror`, cờ lạ.
- `gh api`: chỉ đọc. Phương thức khác GET, cờ trường (trừ truy vấn `graphql` không có `mutation`), `--input` bị chặn.
- `curl`, `wget`, lệnh web PowerShell: chặn khi đối số nhắc `github` hay có biến.
- `gh auth token`, `git credential`: chặn.

## Giới hạn

Guard đọc chữ của lệnh, không chạy lệnh. Một chương trình Claude tự viết rồi chạy qua nhiều tầng (một npm script, một module mà
script khác import, đường dẫn ghép lúc chạy) vẫn có thể dùng token GitHub trên máy; không rào phía máy nào chặn hết khi token nằm trên
máy. Lưới sau là workflow `it-review-flag` (báo sau khi merge), lưới thật là gói trả phí cộng `CODEOWNERS` bắt buộc review. Một lệnh
cố tình giấu đường dẫn để sửa chính `guard.py` thì lần kiểm "cấu hình bị đổi" không cứu được: lần kiểm đó nằm trong file vừa bị sửa.
