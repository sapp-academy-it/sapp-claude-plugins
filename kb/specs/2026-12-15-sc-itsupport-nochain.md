---
description: "sapp-it-support 0.2.0: helper tự tạo thư mục nháp an toàn trong .git, agent chạy mỗi lần một lệnh, hook của plugin là rào duy nhất của repo có dấu"
---

# sapp-it-support: agent không nối lệnh, helper tự tạo thư mục nháp

Intent: kb/intent/2026-12-15-sc-itsupport-nochain.md

AC1–AC6 dưới đây là sáu điểm "What must be true" của brief (helper tạo `T`, lời dặn một lệnh mỗi lần, test phát lại, test luồng, `hook.py`, phiên bản). Coordinator đổi phạm vi trong lúc làm (chủ, 15/12/2026: "ko cài hàng rào trong repo nữa, vì nếu sai thì đi update cho nhiều repo ko hợp lý, hàng rào trong plugin tổ chức là đủ" và "~/.claude là máy của họ, liên quan gì IT phải chặn"): AC7 là phần A (hook của plugin làm rào của repo), AC5 nay là phần B (`hook.py` được đổi), AC6 nay là phần D (phiên bản 0.2.0); phần C nằm trong AC3, AC4, AC7.

## Mục tiêu

1. Không bước nào của skill bảo agent tạo thư mục: helper tự tạo thư mục nháp `T` khi chuẩn bị và trước khi ghi file vào đó. → AC1
2. Agent và skill nói rõ: mỗi lần gọi Bash một lệnh, không nối, không `cd`; bị chặn thì thử lại đúng bước đó một lần bằng một lệnh thẳng rồi báo. → AC2
3. Bảy lệnh thật của lần thử 15/12 được hook xét lại trên bố cục cài thật, kết quả đúng bảng trong PR. → AC3
4. Lưu việc, gửi lên và cập nhật từ main, chạy đúng như skill viết, đi trọn qua hook trong một kho tạm. → AC4
5. Kho phòng ban không còn chép `hook.py`; hook của plugin đổi được tự do. → AC5
6. Máy nhân viên nhận bản 0.2.0 khi tổ chức tự cập nhật; README và CHANGELOG nói plugin nay là rào của repo. → AC6
7. Trong repo có dấu, hook của plugin giữ những gì guard của repo từng giữ: cấu hình IT ở gốc repo, `.git` của repo, nhánh chính, đẩy ép, xoá nhánh, đẩy nhánh đang theo dõi nhánh khác; ngoài repo không xét gì. → AC7

## Ràng buộc

- Helper vẫn không chạy chương trình nào và không ra mạng: `T` được tính từ `--root` bằng cách đọc `<R>/.git` (thư mục, hoặc file `gitdir:` của worktree), cho đúng đường mà `git rev-parse --git-path sapp-it-support` trả về, ở dạng tuyệt đối.
- Helper chỉ tạo đúng một thư mục: `<gitdir>/sapp-it-support`, quyền 0700; không theo symlink ở `T`; `<gitdir>` phải là thư mục thật (không phải symlink), có dạng mà hook coi là nháp (`…/.git` hoặc `…/.git/worktrees/<tên>`, xét cả dạng viết và dạng đã giải link); `..` không thoát ra được. Ngoài các dạng đó (submodule, `GIT_DIR` riêng, `gitdir:` trỏ chỗ lạ): không tạo gì, in kết luận báo IT.
- Hook vẫn cho qua khi chính nó lỗi; ở repo không dấu, việc thường không làm chạy Python hay git; ở repo có dấu, lệnh không đọc rõ mà không nêu git, gh, `.claude`, `.vibemaestro` vẫn được cho qua.
- Đường dẫn ngoài gốc repo (thư mục nhà, `~/.claude`, thư mục cài plugin, `$CLAUDE_CONFIG_DIR`) không bao giờ bị xét.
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
8. Khi đọc mô tả PR, thì có danh sách từng luật của guard repo đã chuyển vào hook và luật nào không chuyển kèm lý do. → AC5
9. Khi xem `plugin.json` và mục sapp-it-support trong `marketplace.json`, thì phiên bản là `0.2.0`; README và CHANGELOG có ghi chú tiếng Việt có dấu. → AC6
10. Khi một phiên bất kỳ trong repo có dấu sửa, chuyển hay xoá `<gốc>/.claude/**` hay `<gốc>/.vibemaestro/**` bằng Edit/Write, chuyển hướng hay lệnh không chỉ đọc (kể cả qua `..`, symlink, hoa thường, tên 8.3, lệnh không nhắc git), thì bị chặn với câu "cấu hình IT của repo"; đọc thì qua; `~/.claude`, thư mục con `docs/.claude` và repo không dấu thì qua. → AC7
11. Khi đẩy một nhánh đang theo dõi nhánh khác tên mà không viết đích, thì bị chặn và được bảo viết `<nhánh>:<nhánh>`; skill luôn đẩy dạng đó, và test luồng chạy với `push.default=upstream` mà nhánh chính trên remote không đổi. → AC7, AC4
12. Khi phiên của nhân viên ghi vào thư mục cài plugin, `~/.gitconfig` hay `.git` của một repo khác, thì hook không xét; agent `it-support` vẫn bị chặn ở các chỗ đó như ở base (review vòng 1: một dòng trong cấu hình Git chạy được chương trình, sửa thư mục cài plugin tắt được rào); `.git` của repo (cả worktree) vẫn bị chặn trừ `T`. → AC7

## Rủi ro cần test phủ

1. `T` đã có sẵn là symlink trỏ ra ngoài kho, hay vào `.git/hooks`: không tạo, không ghi.
2. `T` có sẵn là thư mục thật: dùng lại, không lỗi (chạy `info` hai lần liền).
3. `<R>/.git` là symlink tới một thư mục khác.
4. File `.git` của worktree có `gitdir: ../../x` hay `gitdir:` trỏ tới thư mục không có dạng `.git/worktrees/<tên>` (kể cả submodule `.git/modules/<tên>`); `..` chỉ bị từ chối khi đưa ra khỏi dạng đó (gitdir của worktree thật vốn nằm ngoài thư mục của nó).
5. `--root` không phải kho git (không có `.git`): không tạo gì.
6. Đường kho có dấu cách và chữ Việt có dấu.
7. Cache plugin qua symlink và thư mục cấu hình không tên `.claude` (`CLAUDE_CONFIG_DIR`): lệnh helper vẫn được tin.
8. Lệnh nối (`mkdir … && HELPER …`, `cd "<R>" && git …; …`) vẫn bị chặn: lời dặn mới không làm hook lỏng đi.
9. Thiếu `git` mới (`--path-format=absolute` từ git 2.31): test so sánh bỏ qua khi git cũ, không làm đỏ CI.
10. Lệnh thường trong repo có dấu (`npm test`, `bash deploy.sh`, `eval …`) không bị chặn dù hook nay đọc mọi lệnh ở đó.
11. Nhánh tạo bằng `switch -c N origin/main` theo dõi `main`: với `push.default=upstream` lệnh đẩy chỉ ghi tên nhánh sẽ lên `main`.

## Cần làm rõ

1. `T` lấy ở đâu. Đề xuất: từ dòng `scratch:` mà `info` in ra (đường tuyệt đối), bỏ bước `git rev-parse --git-path`. Lý do: bỏ `cd` thì `git rev-parse --git-path` in đường tương đối theo thư mục của lệnh, còn chuyển hướng `> "<T>/status"` lại tính theo thư mục của shell; đường tuyệt đối do helper tính tránh lệch, và chỉ git 2.31+ mới có `--path-format=absolute`.
2. Bước "Lỡ đưa mật khẩu" và "Kiểm tra lỗi" không dùng `T`; chỉ đổi sang `git -C "<R>"`, không đổi gì khác. Đề xuất: giữ như vậy để PR nhỏ.
3. Hai luật của guard repo không chuyển: "tampered" (file IT bị đổi trên máy) và kiểm dấu chặt. Lý do ghi trong PR: hook không còn nằm trong repo nên sửa `.claude/` tại chỗ không tắt được nó, và PR chạm vùng đó luôn phải qua IT; dấu hỏng đã lấy giá trị mặc định an toàn (không ai duyệt được, thiếu `default_branch` thì không đẩy được).
