---
description: "sapp-it-support 0.1.1: thư mục nháp được dùng làm tham số, lớp 2 tin helper do Claude Code cài từ marketplace sapp, mọi việc GitHub đi qua REST"
---

# sapp-it-support: lưu việc và gửi lên chạy được ở kho phòng ban và phiên cloud

Intent: kb/intent/2026-12-15-sc-itsupport-unblock.md

AC1–AC5 dưới đây là năm điểm "What must be true" của brief (lỗi A, lỗi B, lỗi C, phiên bản, ghi chú cho IT trong PR).

## Mục tiêu

1. Agent it-support chạy trọn "lưu việc", "gửi lên", "kiểm tra và merge" khi file nháp nằm trong `<T>` (`git rev-parse --git-path sapp-it-support`), ở cả lớp 1 và lớp 2. → AC1
2. Trong kho phòng ban (lớp 2), agent gọi được helper của plugin `sapp-it-support` do Claude Code cài từ marketplace `sapp`, và chỉ helper đó. → AC2
3. Trong phiên claude.ai/code (chỉ có REST), mọi lệnh GitHub của skill và của hook chạy được; skill coi REST là đường bình thường. → AC3
4. Máy nhân viên nhận bản mới khi cập nhật plugin. → AC4
5. IT biết guard đổi gì, cái gì vẫn bị chặn, và phải chạy lại repo-bootstrap. → AC5

## Ràng buộc

- Mọi đường dẫn `.git` ngoài `<T>` vẫn bị chặn đúng như hôm nay: `.git/config`, `.git/hooks/**`, thoát ra bằng `..`, symlink, viết hoa/thường, tên 8.3, file cấu hình git ngoài repo.
- Lớp 1 vẫn fail open, lớp 2 vẫn fail closed; chỉ thư viện chuẩn Python 3.9+.
- Không lệnh GraphQL nào còn trong plugin (kể cả hook): đọc và ghi GitHub đều qua `gh api` REST, `{owner}/{repo}` do `gh` điền từ remote.
- Mở cho REST chỉ đúng các lệnh ghi skill cần (danh sách ở tiêu chí 6); mọi lệnh ghi `gh api` khác vẫn bị chặn như hôm nay.
- Không mã, token, email hay id tổ chức thật trong code, test, fixture, PR.

## Tiêu chí chấp nhận

1. Khi agent chạy `HELPER save … --status "<T>/status" --prs "<T>/prs.json"`, `push-error --file "<T>/push.txt"`, `prepare-pr --paths/--body-out/--comment-out "<T>/…"`, `merge-plan --view/--checks/--statuses/--paths/--comment-out "<T>/…"` (cả `<T>` là `.git/worktrees/<tên>/sapp-it-support`, cả dạng `--opt=<T>/…`), thì cả hai lớp cho qua. → AC1
2. Khi agent chạy `gh api … -F body=@<T>/body.md` (hay `comment.md`) hoặc ghi kết quả `gh api … > "<T>/x.json"`, thì cả hai lớp cho qua. → AC1
3. Khi tham số của helper hay `gh` là `.git/config`, `.git/hooks/x`, `<T>/../config`, một symlink trong `<T>` trỏ ra `.git/config`, `.GIT/config`, `GIT~1/config` hay `~/.gitconfig`, thì vẫn bị chặn với thông báo `.git` như hôm nay; lệnh khác (`cp`, `tee`…) ghi vào `<T>` vẫn bị chặn như hôm nay. → AC1
4. Khi hook lớp 2 (`STRICT_UNKNOWN_DIR = True`) thấy `sh <đường>/py.sh helper.py …` hay `python3 <đường>/helper.py …` mà realpath của file nằm đúng ở `<thư mục cấu hình Claude>/plugins/cache/sapp/sapp-it-support/<một thư mục phiên bản>/scripts/`, thì cho qua; thư mục cấu hình là `$CLAUDE_CONFIG_DIR` nếu có, không thì `~/.claude` (Linux, macOS, Windows cùng bố cục; đo trên Linux: `~/.claude/plugins/cache/<marketplace>/<plugin>/<phiên bản>`). → AC2
5. Khi helper nằm ở chỗ khác (bản trong repo cạnh hook lớp 2, thư mục tạm, marketplace khác `sapp`, plugin khác tên, thư mục phiên bản là symlink trỏ ra ngoài, sâu hơn một cấp phiên bản, đường chứa `..` thoát ra), thì lớp 2 chặn như hôm nay; lớp 1 giữ nguyên quy tắc hôm nay (chỉ tin bản cạnh chính nó). → AC2
6. Khi lệnh `gh api` ghi (có `-X` khác GET, hoặc có `-f/-F` ngoài `graphql`) nhắm đúng một trong: `POST repos/<o>/<r>/pulls` (tạo PR), `POST repos/<o>/<r>/issues/<n>/comments` (bình luận), `POST repos/<o>/<r>/issues/<n>/labels` (gắn nhãn), `PUT repos/<o>/<r>/pulls/<n>/merge` (merge), thì được qua; `<o>/<r>` là `{owner}/{repo}` hay tên thật. Mọi endpoint, phương thức khác, `--input`, `-H`, hay `@file` nằm ngoài `<T>` thì bị chặn như hôm nay. → AC3
7. Khi lệnh là `PUT …/pulls/<n>/merge`, thì hook xét đúng như `gh pr merge` hôm nay: bắt buộc `sha=<40 hex>` khớp đầu PR, PR chạm vùng cần IT duyệt thì agent không bao giờ merge và người khác cần IT Approve trên bản mới nhất; chỉ nhận `merge_method` và `sha`. → AC3
8. Khi hook xét `gh pr merge` (người gõ tay), thì nó đọc PR bằng REST (số, link, hay tên nhánh; không có thì nhánh hiện tại) thay cho `gh pr view`. → AC3
9. Khi helper đọc kết quả REST (danh sách PR theo nhánh, một PR, check-runs, commit status), thì kết luận giống hôm nay với cùng tình huống: `nothing/conflict/commit-here/new-branch`, `merge/wait-it/checks-fail/checks-wait/conflict/unknown/send-first/not-open`. → AC3
10. Khi đọc skill, thì mọi bước GitHub là `gh api` REST, bước "Kiểm tra lỗi" dùng `gh api repos/{owner}/{repo}` thay cho `gh auth status` và `gh repo view`, và có một câu nói REST là đường bình thường. `grep -rn "gh pr \|gh repo view\|graphql" plugins/sapp-it-support` chỉ còn dạng REST hay chỗ hook xét lệnh người gõ tay. → AC3
11. Khi xem `plugin.json`, thì phiên bản là `0.1.1`. → AC4
12. Khi đọc mô tả PR, thì có một đoạn tiếng Việt cho IT: guard đổi gì, cái gì vẫn bị chặn, kho phòng ban phải chạy lại repo-bootstrap để nhận bản lớp 2 mới. → AC5

## Rủi ro cần test phủ

1. Đường thoát khỏi `<T>`: `..`, symlink trong `<T>` trỏ ra `.git/config`, `<T>` viết hoa, `GIT~1`.
2. Thư mục cache giả: `/tmp/x/plugins/cache/sapp/sapp-it-support/9/scripts/py.sh`, marketplace `sapp2` hay `SAPP`, plugin `sapp-it-support-x`, thư mục phiên bản là symlink ra `/tmp`, `scripts/../../evil/scripts/py.sh`.
3. `$CLAUDE_CONFIG_DIR` trỏ chỗ khác: tin bản ở đó, không tin bản ở `~/.claude`.
4. Bản helper chép vào repo cạnh hook lớp 2 (`.claude/it-support/helper.py`): lớp 2 chặn.
5. `gh api` ghi lẻn: `repos/o/r/contents/x` (ghi thẳng lên main), `repos/o/r/git/refs/heads/main`, `-X DELETE`, `-X PATCH`, `-X PUT` trên `pulls/<n>`, `--input`, `-H "X-HTTP-Method-Override: …"`, hai `-X`, `-F body=@~/.ssh/id_rsa`, `-F body=@<T>/../config`, endpoint có `..` hay `%2F`.
6. Merge REST: thiếu `sha`, `sha` không khớp, PR nguy hiểm chưa duyệt, agent trên PR nguy hiểm đã duyệt, trường lạ (`commit_message`), số PR khác giữa đường dẫn và kiểm tra.
7. Phản hồi REST thật (fixture rút gọn, tên giả): `mergeable` là `null`, `mergeable_state` `dirty`, check-runs `in_progress`/`failure`/`skipped`, commit status `pending` khi không có status nào, danh sách PR rỗng.
8. Lệnh nhận diện helper có `$` hay biến: không tin (như hôm nay).

## Cần làm rõ

1. **Mở `gh api` ghi trong guard (cả hai lớp).** Lỗi C buộc tạo PR, bình luận, gắn nhãn và merge đi qua `gh api` REST, mà hôm nay guard chặn mọi lệnh ghi `gh api`. Brief điểm 2 nói "No other widening of layer 2". Đề xuất: mở đúng bốn endpoint ở tiêu chí 6, merge qua cùng kiểm tra IT như `gh pr merge` (tiêu chí 7), `@file` chỉ trong `<T>`. Lý do: không có cách nào khác làm điểm 3 mà không mở; danh sách cho phép giữ nguyên chặn mọi đường ghi khác (contents, refs, settings). Cần coordinator đồng ý vì nó là một sự mở rộng của lớp 2.
2. **Bỏ `gh label create` (màu, mô tả nhãn) và bỏ xoá nhánh sau merge.** REST gắn nhãn chưa có thì GitHub tự tạo (màu mặc định); xoá nhánh là `DELETE git/refs`, guard luôn chặn xoá nhánh. Đề xuất: bỏ cả hai, không mở thêm endpoint. Lý do: ít mở hơn; nhãn vẫn đúng tên `can-it-duyet` mà helper đọc, nhánh cũ trên GitHub vô hại.
3. **Chặn ghi vào thư mục cache plugin `sapp` ở lớp 2.** Đề xuất: lệnh shell và Edit/Write ghi vào đường có `plugins/cache/sapp/sapp-it-support` (theo tên, và theo realpath) bị chặn ở chế độ STRICT như `.git`. Lý do: không có nó, agent tạo cache giả bằng `mkdir` + `echo >` là xong; đây là thu hẹp, không mở rộng. Một chương trình tự viết vẫn làm được (giới hạn đã ghi trong README).
4. **Bố cục cache trên claude.ai/code cloud** chưa đo được từ phiên này (đây là sandbox, không phải phiên cloud). Đề xuất: dùng bố cục `~/.claude/plugins/cache/...` và nói rõ trong PR là chưa đo.
