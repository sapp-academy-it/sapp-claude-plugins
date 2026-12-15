---
description: "sapp-it-support 0.1.2: helper tự tạo thư mục nháp an toàn trong .git, agent chạy mỗi lần một lệnh, test phát lại lệnh thật và test luồng qua hook"
---

# sapp-it-support: agent không nối lệnh, helper tự tạo thư mục nháp

Intent: kb/intent/2026-12-15-sc-itsupport-nochain.md

AC1–AC6 dưới đây là sáu điểm "What must be true" của brief (helper tạo `T`, lời dặn một lệnh mỗi lần, test phát lại, test luồng, không đổi `hook.py`, phiên bản 0.1.2).

## Mục tiêu

1. Không bước nào của skill bảo agent tạo thư mục: helper tự tạo thư mục nháp `T` khi chuẩn bị và trước khi ghi file vào đó. → AC1
2. Agent và skill nói rõ: mỗi lần gọi Bash một lệnh, không nối, không `cd`; bị chặn thì thử lại đúng bước đó một lần bằng một lệnh thẳng rồi báo. → AC2
3. Bảy lệnh thật của lần thử 15/12 được hook xét lại trên bố cục cài thật, kết quả đúng bảng trong PR. → AC3
4. Lưu việc, gửi lên và cập nhật từ main, chạy đúng như skill viết, đi trọn qua hook trong một kho tạm. → AC4
5. Kho phòng ban không phải chép lại `hook.py`. → AC5
6. Máy nhân viên nhận bản 0.1.2 khi tổ chức tự cập nhật. → AC6

## Ràng buộc

- Helper vẫn không chạy chương trình nào và không ra mạng: `T` được tính từ `--root` bằng cách đọc `<R>/.git` (thư mục, hoặc file `gitdir:` của worktree), cho đúng đường mà `git rev-parse --git-path sapp-it-support` trả về, ở dạng tuyệt đối.
- Helper chỉ tạo đúng một thư mục: `<gitdir>/sapp-it-support`, quyền 0700; không theo symlink ở `T`; `<gitdir>` phải là thư mục thật (không phải symlink), có dạng mà hook coi là nháp (`…/.git` hoặc `…/.git/worktrees/<tên>`, xét cả dạng viết và dạng đã giải link); `..` không thoát ra được. Ngoài các dạng đó (submodule, `GIT_DIR` riêng, `gitdir:` trỏ chỗ lạ): không tạo gì, in kết luận báo IT.
- `hook.py` không đổi (kho phòng ban chép nó). Nếu buộc phải đổi, PR ghi một dòng.
- Python 3.9+, chỉ thư viện chuẩn; không token, email, đường dẫn cá nhân hay id tổ chức thật trong code, test, PR.
- Lời dặn mới không mở thêm quyền nào: không lệnh nào hook từng chặn trở thành được phép.

## Tiêu chí chấp nhận

1. Khi agent chạy `HELPER info --root "<R>" …` trong một kho thường hay một worktree, thì `T` được tạo (nếu chưa có) và dòng `scratch:` in đường tuyệt đối của `T`, bằng đúng `git rev-parse --path-format=absolute --git-path sapp-it-support`. → AC1
2. Khi `prepare-pr` hay `merge-plan` ghi `--body-out`/`--comment-out` vào `T` mà `T` chưa có, thì helper tạo `T` trước khi ghi. → AC1
3. Khi `T` là symlink (trỏ ra ngoài hay vào `.git/hooks`), `<R>/.git` là symlink, `gitdir:` của file `.git` chứa `..` thoát ra hay trỏ ngoài dạng `.git/worktrees/<tên>`, hoặc `T` là file thường, thì helper không tạo và không ghi gì, in kết luận `bad-input` kèm câu `say:` nhắn IT, mã thoát 2. → AC1
4. Khi đọc skill, thì không còn bước `mkdir` hay `cd`; `T` lấy từ dòng `scratch:` của `info`; mọi lệnh git có `-C "<R>"`. → AC1, AC2
5. Khi đọc file agent và skill, thì có lời dặn ngắn: một lệnh mỗi lần gọi Bash, không `&&`, `;`, `|`, `cd … &&`; dùng `git -C`/`--root` thay cho `cd`; bị chặn thì đọc lý do, thử lại đúng bước đó một lần bằng một lệnh thẳng, rồi báo. Luật "không đi vòng" vẫn giữ. → AC2
6. Khi hook xét 7 lệnh của lần thử thật với plugin đặt ở `<tmp>/.claude/plugins/cache/sapp/sapp-it-support/<phiên bản>/scripts/py.sh` (và ở một thư mục cấu hình không tên `.claude`, và với thư mục cache là symlink), thì: dòng 1, 2, 4, 5, 6 qua; dòng 3 và 7 (nối `mkdir`/`cat` với helper) bị chặn như hôm nay. → AC3
7. Khi chạy test luồng offline (`gh` giả, kho tạm có remote bare), từng lệnh skill ghi cho lưu việc, gửi lên (đẩy và tạo PR) và cập nhật từ main, viết đúng như skill viết, mỗi lần một lệnh, thì hook cho qua từng lệnh và lệnh làm xong việc: có commit, nhánh có trên remote bare, `gh` giả nhận lệnh tạo PR với body từ `T`, main được merge vào nhánh. Test lấy lệnh từ chính SKILL.md, nên skill đổi mà test không theo thì test đỏ. → AC4
8. Khi xem diff, thì `scripts/hook.py` không đổi. → AC5
9. Khi xem `plugin.json` và mục sapp-it-support trong `marketplace.json`, thì phiên bản là `0.1.2`; README và CHANGELOG có ghi chú tiếng Việt có dấu. → AC6

## Rủi ro cần test phủ

1. `T` đã có sẵn là symlink trỏ ra ngoài kho, hay vào `.git/hooks`: không tạo, không ghi.
2. `T` có sẵn là thư mục thật: dùng lại, không lỗi (chạy `info` hai lần liền).
3. `<R>/.git` là symlink tới một thư mục khác.
4. File `.git` của worktree có `gitdir: ../../x` hay `gitdir:` trỏ tới thư mục không có dạng `.git/worktrees/<tên>` (kể cả submodule `.git/modules/<tên>`).
5. `--root` không phải kho git (không có `.git`): không tạo gì.
6. Đường kho có dấu cách và chữ Việt có dấu.
7. Cache plugin qua symlink và thư mục cấu hình không tên `.claude` (`CLAUDE_CONFIG_DIR`): lệnh helper vẫn được tin.
8. Lệnh nối (`mkdir … && HELPER …`, `cd "<R>" && git …; …`) vẫn bị chặn: lời dặn mới không làm hook lỏng đi.
9. Thiếu `git` mới (`--path-format=absolute` từ git 2.31): test so sánh bỏ qua khi git cũ, không làm đỏ CI.

## Cần làm rõ

1. `T` lấy ở đâu. Đề xuất: từ dòng `scratch:` mà `info` in ra (đường tuyệt đối), bỏ bước `git rev-parse --git-path`. Lý do: bỏ `cd` thì `git rev-parse --git-path` in đường tương đối theo thư mục của lệnh, còn chuyển hướng `> "<T>/status"` lại tính theo thư mục của shell; đường tuyệt đối do helper tính tránh lệch, và chỉ git 2.31+ mới có `--path-format=absolute`.
2. Bước "Lỡ đưa mật khẩu" và "Kiểm tra lỗi" không dùng `T`; chỉ đổi sang `git -C "<R>"`, không đổi gì khác. Đề xuất: giữ như vậy để PR nhỏ.
