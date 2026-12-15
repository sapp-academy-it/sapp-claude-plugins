# sapp-it-support

`sapp-it-support` giúp mọi nhân viên SAPP làm việc với Git và GitHub mà không cần học Git: chỉ cần nói với Claude. Plugin chạy ở mọi
môi trường nhân viên dùng Claude Code: CLI trên máy, ứng dụng desktop, và phiên claude.ai/code trên cloud.

## Cho nhân viên

- **Agent `it-support`** làm hết phần Git bằng lời thường: "lưu việc giúp tôi", "gửi lên", "kiểm tra và merge", "tôi muốn làm
  việc khác trong lúc chờ IT", "cập nhật với nhánh chính", "kiểm tra lỗi". Nó chạy từng lệnh `git` một, theo các bước của skill
  `it-support-steps`. PR thường được merge sau khi các bước kiểm tự động qua. PR chạm phần cấu hình (`.claude`, `hooks`, `.github`,
  cài đặt, quyền) được gắn nhãn `can-it-duyet`, IT được gọi tên trong PR, và Claude không bao giờ merge PR đó: IT merge.
- **Skill `sapp-github-guide`**: luật đóng góp tối thiểu, luật an toàn dữ liệu (không lưu mật khẩu, dữ liệu khách hàng, dữ liệu
  cá nhân; không chép email hay số điện thoại khách từ HubSpot ra file), Git giải thích đơn giản, tổ chức GitHub
  `sapp-academy-ai` của các repo phòng ban, và tin nhắn mẫu xin IT thêm vào tổ chức.

## Chạy được cả khi không có `gh`

Phần GitHub (gửi PR, kiểm tra, merge) đi theo thứ tự:

1. GitHub CLI (`gh`) khi máy có và đã đăng nhập: agent dùng `gh api` (REST), chạy cả trên máy lẫn phiên cloud;
2. không có `gh`: công cụ GitHub sẵn có của phiên (phiên claude.ai/code trên cloud có);
3. không có cả hai: agent nói rõ thiếu gì (cài `gh` ở https://cli.github.com rồi `gh auth login`, hoặc nhắn IT) rồi dừng. Phần lưu
   việc trên máy vẫn làm được.

Agent dò đường bằng một lệnh: `gh api "repos/<chủ>/<repo>" --jq .full_name`.

## Luật cứng

Hook của plugin chỉ chạy trong repo IT đã cài (có file `.vibemaestro/it-support.json` ở gốc), cho mọi phiên Claude, cả phiên chính
lẫn agent. Nó chỉ xét đường dẫn trong gốc repo; thư mục nhà, `~/.claude`, thư mục cài plugin của Claude Code không bao giờ bị chặn.
Repo không có dấu: hook không làm gì. Khi cho qua, hook không in gì; khi chặn, nó in một dòng tiếng Việt nói cái gì bị chặn và làm gì
tiếp (thường là "nhờ IT").

| | Chặn |
| :--- | :--- |
| 1 | Đẩy lên nhánh chính (`default_branch` trong dấu, luôn thêm `main` và `master`). Hook hỏi chính Git lệnh đẩy sẽ rơi vào nhánh nào, nên bí danh, `HEAD:main`, remote tên khác hay địa chỉ trực tiếp, cấu hình đẩy riêng đều bị nhận ra |
| 2 | Đẩy ép, xoá nhánh trên GitHub, kể cả qua `gh pr merge -d`, `gh api` hay `curl` ghi vào nhánh |
| 3 | Lệnh `git push` nối với lệnh khác trong cùng một lần chạy, hay kèm `-c` hoặc biến môi trường. Các lệnh khác nối thoải mái |
| 4 | Sửa, ghi, chuyển, xoá trong `.claude/` (trừ `.claude/worktrees/`), `.vibemaestro/` và `.git/` ở gốc repo, bằng công cụ sửa file hay lệnh shell, kể cả qua symlink, `..` hay chữ hoa |
| 5 | `git commit` và `git push` mang thứ trông như mật khẩu, khoá hay token (`.env`, khoá riêng, `ghp_…`, `github_pat_…`, `sk-…`, `AKIA…`, `xox?-…`) |
| 6 | Claude merge PR chạm vùng cần IT duyệt (`gh pr merge`, `gh api … /merge`, công cụ `merge_pull_request` của GitHub MCP). Merge PR thường phải ghim đúng commit đầu PR |
| 7 | Dấu IT hỏng hay thiếu `default_branch`: mọi lệnh đẩy bị chặn |

Repo phòng ban không có hàng rào riêng trong repo: hook của plugin này là rào duy nhất phía máy. Lưới sau cùng là kiểm tra trung tâm
của IT trên GitHub: nó gắn cờ và gọi IT cho mọi PR chạm vùng cần IT duyệt.

## Giới hạn

- Nút Merge trên trang GitHub không bị chặn: tổ chức của các repo phòng ban dùng gói Free, không có luật bảo vệ nhánh.
- Chat trên claude.ai không có hook: các luật trên chỉ có trong Claude Code. Trong phiên cloud, hook chạy khi plugin được thêm vào
  tài khoản claude.ai; công cụ GitHub có sẵn của phiên cloud không có tên công bố nên hook không bắt được công cụ merge của nó (nếu
  có): kiểm tra trung tâm của IT là lưới sau.
- Hook đọc chữ của lệnh. Một chương trình Claude tự viết rồi chạy, hay một lệnh `git-<tên>` cài thêm trên máy, vẫn dùng được token
  GitHub trên máy. Lệnh hook không đọc rõ (biến làm tên lệnh, `eval`, script) chỉ bị chặn khi có chữ đẩy hay merge.
- Hook không lần theo đường dẫn nằm trong biến (`cd $D`, `rm $F`) hay symlink tạo ra rồi dùng ngay trong cùng một lệnh. Script
  chạy trực tiếp (`./x.sh`, `bash x.sh`, `python x.py`) được đọc tìm lệnh đẩy hay merge; script chạy qua `make`, `npm run` thì không.
- Nội dung lấy từ commit, bản vá hay file nén (`git reset --hard`, `git switch`, `git merge`, `git stash pop`, `git apply`, `tar x`,
  `unzip`) có thể đổi `.claude/` mà hook không thấy; kiểm tra trung tâm của IT vẫn gắn cờ PR nếu thay đổi đó được gửi lên. Ngược
  lại, `git checkout .`, `git restore .`, `git clean` cả cây bị chặn vì chạm cả thư mục IT: bỏ thay đổi theo từng file.
- Phần quét mật khẩu đọc phần đã stage và các commit sắp đẩy; file nhị phân và nội dung từ `git merge`, `cherry-pick`, `am` không
  được quét lúc commit (lúc đẩy thì có).
- Một lệnh đẩy cần mạng: hook chạy thử nó (`--dry-run`) trước; không nối được GitHub thì lệnh đẩy bị chặn kèm lý do.
- Khi chính hook lỗi (không có Python 3.9 trở lên, hết giờ), lệnh vẫn chạy, trừ lệnh nhắc tới đẩy, merge hay thư mục IT.
- Trên Windows, hook xét tool Bash (chạy qua Git Bash), không xét tool PowerShell riêng.

Hợp đồng giữa plugin và bộ cài repo của IT (file dấu, vùng cần IT duyệt, luật cứng): [`references/contract.md`](references/contract.md).

## Kiểm thử

```bash
python3 -m unittest discover -s plugins/sapp-it-support/test -t plugins/sapp-it-support/test
```
