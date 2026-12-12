---
description: "Plugin sapp-it-support (ép cài cho mọi nhân viên): agent it-support lo Git/GitHub, skill luật đóng góp và an toàn, hook PreToolUse chặn nhẹ (secret ở mọi repo; merge/đẩy nguy hiểm chỉ trong repo có dấu IT), fail-open khi hạ tầng lỗi"
---

# sapp-it-support: lớp 1 của bộ ba lớp IT

Intent: kb/intent/2026-12-12-sc-sapp-it-support.md

Nguồn: bộ công cụ nhập nguyên văn ở commit bb1d642 (`skills/repo-bootstrap/`, spec nhập `kb/specs/2026-12-12-sc-repo-bootstrap.md`
của commit đó, tiêu chí 9–23). Spec này giữ phân loại đường dẫn và bộ đọc lệnh của bản nhập; đổi ba điều cho lớp 1: chỉ xét lệnh Bash
có nhắc Git, lỗi hạ tầng thì cho qua (fail-open), và cấu hình đọc từ một dấu ở gốc repo thay cho file cấu hình riêng của lớp 2.

## Mục tiêu

1. Marketplace `sapp` có thêm plugin `sapp-it-support` 0.1.0 cạnh `sapp-mod`, mô tả tiếng Việt, tác giả "SAPP IT Department";
   `claude plugin validate` qua trên marketplace và trên plugin. → AC1
2. Nhân viên nói lời thường, agent `it-support` làm hết phần Git/GitHub ở mọi repo; PR chạm vùng nguy hiểm được chuyển IT, không bao
   giờ do agent merge. → AC2
3. Một skill tiếng Việt trả lời luật đóng góp tối thiểu, luật an toàn dữ liệu, Git giải thích đơn giản, thông tin tổ chức và mẫu
   tin nhắn xin IT thêm vào tổ chức. → AC3
4. Hook PreToolUse của plugin chặn lưu secret hay file quá lớn ở mọi repo, và trong repo có dấu IT chặn những gì guard nhập chặn về
   merge, đẩy và ghi GitHub. → AC4, AC5
5. Hook không bao giờ chặn việc không liên quan Git và không khoá máy khi thiếu Python, hết giờ hay lỗi. → AC6
6. README tiếng Việt nói plugin làm gì, chặn gì, không chặn gì, cách ép cài cho tổ chức và giới hạn. → AC7

## Ràng buộc

- Không đổi `plugins/sapp-mod/**`. `package.json` không đổi.
- Python ≥ 3.9, chỉ thư viện chuẩn; Linux, macOS, Windows (Git Bash).
- Hook này chạy trên máy mọi nhân viên: lỗi hạ tầng (không Python, không `sh`, hết giờ, crash, stdin hỏng) thì cho qua; `onFailure`
  để mặc định. Lớp 2 (hook riêng của repo) mới là lớp fail-closed.
- Kho công khai: không liên hệ nội bộ, email, số điện thoại, IP hay dữ liệu khách hàng; ví dụ và fixture dùng tổ chức giả.
- Phần IT của bản nhập (`scripts/bootstrap.py`, mẫu CONTRIBUTING/CODEOWNERS/settings, `it-review-flag.yml` và `flag_push.py`, eval,
  intent/spec nhập) bị xoá khỏi cây trước merge; `main` chỉ nhận plugin.
- Hợp đồng với lớp 2 (mục "Hợp đồng" dưới) giữ đúng như gói giao việc; ghi trong `references/contract.md` của plugin.

### Hợp đồng với lớp 2

Dấu: file `.vibemaestro/it-support.json` ở gốc git của repo, JSON
`{"schema": 1, "it_reviewers": ["<login hay org/team>", …], "it_contact": "<chữ tự do>", "language": "vi"|"en",
"extra_dangerous": ["<glob của kit>", …], "default_branch": "<nhánh chính>"}`. `default_branch` bắt buộc với repo có dấu
(quyết định của điều phối sau N1): vắng thì mọi lệnh đẩy bị chặn; repo không dấu (agent) đọc `origin/HEAD` chỉ để chặn thêm. Vùng nguy hiểm = danh sách gốc ∪ `extra_dangerous` ∪ `merge.deny_globs` của
`.vibemaestro/sdlc.json`. Danh sách gốc, cú pháp glob, chuẩn hoá đường dẫn và so khớp không phân biệt hoa thường: đúng tiêu chí 9–10
của spec nhập. Chỉ review APPROVED của một **login** trong `it_reviewers` mở khoá merge; mục `org/team` chỉ dùng để gọi tên (token của
nhân viên không đọc chắc được thành viên team). Khoá lạ bị bỏ qua (lớp 2 có thể thêm khoá). Dấu hỏng (không phải JSON, sai kiểu,
`schema` khác 1): repo vẫn coi là có dấu, phần hỏng thay bằng mặc định an toàn (không người duyệt nào được tính, `language` `vi`,
liên hệ "kênh liên hệ nội bộ của IT"), để một dấu hỏng không mở rào mà cũng không chặn việc Git thường.

## Tiêu chí chấp nhận

Plugin và skill:

1. Khi chạy `claude plugin validate .` và `claude plugin validate plugins/sapp-it-support`, thì cả hai qua; marketplace có hai mục
   `sapp-mod` và `sapp-it-support`. → AC1
2. Khi nhân viên hỏi về luật đóng góp, an toàn, Git, tổ chức GitHub hay xin vào tổ chức, thì skill (mô tả mở bằng "Use when", có
   "Not for") nói: tổ chức của repo phòng ban là `sapp-academy-ai`; vì sao đẩy lên GitHub (lịch sử, sao lưu, review); không bao giờ
   commit secret, dữ liệu khách hàng hay dữ liệu cá nhân, không chép email hay số điện thoại khách từ HubSpot vào file, bảng hay danh
   sách (chỉ số tổng hợp); Git flow bằng lời thường; một tin nhắn mẫu chép-dán để xin IT thêm vào tổ chức, gửi qua "kênh liên hệ nội
   bộ của IT"; trỏ tới `sapp-ai-guide` khi người dùng hỏi cách dùng Claude. → AC3

Agent `it-support` (từ `agent/it-support.md`, `itsupport.py`, `itlib.py` của bản nhập; tiêu chí 18–22 của spec nhập vẫn đúng về
hành vi). Quyết định của điều phối: mọi việc ghi Git/GitHub (add, commit, push, tạo nhánh, `gh pr create/merge/edit/comment`, nhãn)
là lệnh `git`/`gh` thẳng mà hook thấy được; script trợ giúp chỉ phân tích chữ được đưa qua đối số hay qua file agent đã ghi (phân
loại đường dẫn, đọc `git status --porcelain=v1`, đọc JSON của `gh … --json`, chọn bước tiếp), không bao giờ gọi git, gh hay mạng.

3. Khi nhân viên nói "lưu việc", "gửi lên/tạo PR", "kiểm tra và merge", "làm việc khác trong lúc chờ IT", "cập nhật với nhánh chính"
   hay "bị lỗi", thì agent chạy các lệnh git/gh thẳng theo bước script trợ giúp chọn, và trả lời hai dòng tiếng Việt dễ hiểu (Kết
   quả, Việc tiếp theo). → AC2
4. Khi PR chạm vùng nguy hiểm, thì agent gắn nhãn `can-it-duyet`, bình luận một lần gọi tên người duyệt IT (khi dấu có
   `it_reviewers`), bảo nhân viên nhắn IT qua `it_contact` (không có dấu: "kênh liên hệ nội bộ của IT"), và không merge kể cả khi
   IT đã Approve. PR thường được merge sau khi check xanh và GitHub báo merge được. → AC2, AC5
5. Khi repo không có dấu, thì agent vẫn làm đủ việc; vùng nguy hiểm chỉ là danh sách gốc; nhánh chính là `default_branch` của dấu,
   không có thì nhánh HEAD của remote (`origin/HEAD`), không đọc được thì `main`. → AC2
6. Khi lời gọi Bash đến từ agent `it-support` (`agent_type` là `sapp-it-support:it-support` hay `it-support`), thì hook xét nó ở mọi
   repo (kể cả không nhắc git): chỉ cho chạy `git`, `gh`, bộ chạy script trợ giúp của plugin và vài lệnh chỉ đọc; phần (b) áp dụng như
   repo có dấu (không dấu: danh sách gốc), và `gh pr merge` một PR nguy hiểm luôn bị chặn với agent, dù IT đã Approve. Agent khác và
   phiên chính không bị allowlist này. → AC2, AC5
7. Khi script trợ giúp chạy, thì nó không khởi tiến trình con và không mở mạng (test đọc mã nguồn không đủ: test chạy nó với `PATH`
   không có git/gh và không mạng). → AC2

Hook PreToolUse (một hook, matcher `Bash`):

8. Khi lệnh Bash không nhắc như một từ riêng `git`, `gh`, `curl`, `wget`, `iwr`, `irm`, `Invoke-WebRequest`, `Invoke-RestMethod`
   (sau khi bỏ nháy, `\`, `^`, backtick; không phân biệt hoa thường), và lời gọi không đến từ agent `it-support`, thì hook thoát 0
   ngay, không chạy `git`/`gh` nào; mọi tool khác không chạy hook. Mẫu rộng phải qua: `npm install`, `npm run build`,
   `python3 report.py`, `ls -la`, `cat .env`, `node scripts/x.js`, sửa file bằng Edit/Write. → AC6
9. Khi lệnh là `git add`/`git stage`/`git commit` (cả sau `&&`, `;`, `bash -c`, `env`, đường dẫn đầy đủ), ở bất kỳ repo nào, và một
   file nó sẽ đưa vào bản lưu trông như secret (tên `.env`, `.env.*` trừ `.example`/`.sample`/`.template`, khoá `.pem`/`.key`/`id_rsa`…,
   hay nội dung có `ghp_…`, `github_pat_…`, `sk-…`, `AKIA…`, `xox?-…`, `-----BEGIN … PRIVATE KEY-----`) hay lớn hơn 50 MB, thì hook chặn
   (thoát 2) với một câu tiếng Việt nêu tên file và việc nên làm. "Sẽ đưa vào": với `add`, danh sách `git add --dry-run` cùng đối
   số in ra; với `commit`, file đã stage, cộng file đã theo dõi đang sửa khi có `-a`/`--all`/`-i`/`-o` hay đường dẫn. File bị xoá
   không tính. → AC4
10. Khi lệnh nhắc `git` và `add`/`stage`/`commit` mà bộ đọc lệnh không đọc chính xác được (`$(…)`, heredoc, `eval`…), thì (a) xét tập
   rộng: file đã stage và file đã theo dõi đang sửa (xét cả cỡ), file mới không bị `.gitignore` bỏ qua, và cả file bị bỏ qua khi
   lệnh có `add -f`/`--force`/`--pathspec-from-file`/`update-index` (chỉ xét secret, không xét cỡ); có thì chặn, không thì cho qua.
   Từ khoá shell (`if`, `then`, `do`, `while`…) không che lệnh git; `xargs`/`find -exec` được đọc ở mọi repo; lệnh vừa lưu vừa chứa
   chữ trông như token thì bị chặn (vòng review 1). Vòng 2 (lớp lỗi lặp lại: bộ đọc hiểu sai lệnh nào chạy ở đâu) đổi sang danh sách
   cho phép: chỉ `git`/`gh` và các lệnh bọc hook đọc được mới chạy git; chương trình lạ đứng trước một từ git/gh/shell là lệnh không
   rõ; `cd` không bao giờ bớt kiểm (xét cả thư mục phiên và thư mục sau `cd`); `{ }` tách lệnh; đối số của chính `git` vào `.git` bị
   chặn. Vòng 3: chương trình lạ có tên `git-<lệnh>` hay một chữ lệnh chứa git/gh (`npx -c 'git …'`) là không rõ; thư mục không biết
   chắc (`cd $D`) tính là có dấu; `pushd`, `cd -P`, `env -C` được theo; `fd -x`, `rg --pre` là không rõ; `{}`/`@{u}` đọc được. → AC4
11. Khi gốc git của thư mục làm việc không có dấu, thì phần (b) không chạy: `git push origin main`, `git push --force`,
    `gh pr merge 1`, `gh api -X POST …` đều đi qua hook (chỉ (a) được xét). → AC5, AC6
12. Khi gốc git có dấu, thì hook chặn đúng như guard nhập (tiêu chí 11–15 của spec nhập): merge PR chạm vùng nguy hiểm chưa có login IT
    Approve trên commit đầu, merge thiếu `--match-head-commit` hay có `--auto`/`--admin`, đẩy lên nhánh chính (mọi cách viết, kể cả
    `git push` trơn khi đang ở hay theo dõi nhánh chính), đẩy ép, `gh api` có ghi, `curl`/`wget`/lệnh web tới GitHub, `gh auth token`,
    `git credential`, và lệnh gián tiếp không đọc chính xác được có nhắc git/gh; câu lý do theo `language` của dấu. Đẩy là danh sách
    cho phép (N1): chỉ `git push [-u] <remote> <nhánh|nguồn:nhánh>` với nhánh đích không phải nhánh chính, tới remote không có
    `mirror`/`push` cấu hình; `git push` trơn, `--all/--mirror/--tags` bị chặn; cấu hình Git không bao giờ cho qua. `git config` chỉ
    ghi được vài khoá; `git remote … --mirror` bị chặn; ghi vào `.git/` (lệnh shell có nhắc git, Edit/Write/MultiEdit/NotebookEdit)
    bị chặn, trừ thư mục tạm của agent. Đẩy nhánh làm việc, merge PR thường, `git status`, `gh pr view` đi qua. Không có ở lớp 1: chặn sửa file `.claude/`/`.vibemaestro/`, kiểm cấu hình bị
    sửa, chặn tool MCP (lớp 2 giữ các việc đó). → AC5
13. Khi `gh` lỗi, hết giờ hay trả JSON hỏng lúc kiểm một `gh pr merge` trong repo có dấu, hay `.vibemaestro/sdlc.json` không đọc
    được, thì lệnh merge đó bị chặn (không quyết được là nguy hiểm hay không); các lệnh khác không bị ảnh hưởng. → AC5
14. Khi không có Python ≥ 3.9 (`python3`, `python`, `py -3`, bỏ qua bản giả của Microsoft Store), stdin không phải JSON hay sai hình,
    script crash hay quá thời hạn của hook, thì lời gọi đi qua (thoát 0); với stdin hợp lệ và Python có, (a) vẫn chặn secret. → AC6

README và repo:

15. Khi đọc README, thì có mục tiếng Việt cho `sapp-it-support`: làm gì cho nhân viên, chặn gì, không bao giờ chặn gì, dòng cho quản
    trị tổ chức thêm `sapp-it-support@sapp` vào plugin ép cài, và giới hạn: nút Merge trên web không bị chặn ở gói Free của tổ chức
    phòng ban, claude.ai không có hook, chương trình tự viết nhiều tầng vẫn dùng được token của người dùng. → AC7
16. Khi mở PR hay đẩy lên `main`, thì CI chạy test Node của `sapp-mod` như cũ và một job Python chạy test của plugin; job đỏ khi không
    test nào chạy. Repo có `.vibemaestro/sdlc.json` (`language: vi`, `merge.deny_globs` như gói giao việc, `merge.required_checks` tên
    các job CI). → AC1, AC7

## Rủi ro cần test phủ

1. Lệnh không liên quan Git có chữ gần giống (`highlight`, `.github/`, `digit`, `gh-pages` trong tên file) và mẫu lệnh thường: thoát 0,
   không gọi git.
2. Né (a): `g'i't add .`, `/usr/bin/git add`, `env X=1 git add`, `bash -c "git add ."`, `git stage`, `git commit -am`, `git add -f` file
   bị ignore, tên file unicode hay có khoảng trắng, `.ENV` hoa, `.env.example` (phải qua).
3. Secret trong nội dung: mỗi mẫu token một ca đỏ, chữ gần giống (`sk-` ngắn, `task-…`) một ca xanh; file nhị phân lớn > 50 MB (file
   thưa, không tốn đĩa).
4. Stdin thật của hook (fixture `hook/bash.json` thu từ Claude Code 2.1.345) cho mọi phán quyết; stdin rỗng, không phải JSON, mảng,
   thiếu `tool_input`, `cwd` tương đối: thoát 0.
5. Bộ chạy: không Python nào, chỉ bản giả Store, Python < 3.9, script crash: thoát 0; script chặn: thoát 2.
6. Có/không dấu: cùng lệnh `git push origin main` xanh khi không dấu, đỏ khi có dấu; dấu hỏng vẫn bật (b); `cd` sang repo khác trong lệnh.
7. Merge trong repo có dấu: review IT trên commit cũ, IT rồi CHANGES_REQUESTED, tác giả tự duyệt, `org/team` trong `it_reviewers` không
   mở khoá, `extra_dangerous` và `deny_globs` của `sdlc.json` được tính, `gh` lỗi → chặn; fixture `gh` thật của bản nhập.
8. Đường dẫn: các ca chuẩn hoá của `test_paths.py` nhập (hoa thường, `..`, `\`, `~1`, đổi tên ra khỏi vùng nguy hiểm).
9. Agent: allowlist với tên agent có tiền tố plugin và không tiền tố; agent khác không bị giới hạn; agent merge PR nguy hiểm đã có IT
   Approve vẫn bị chặn; script trợ giúp chạy được khi `PATH` không có git/gh; không dấu: vùng gốc, liên hệ mặc định.
10. CI: job Python đỏ khi 0 test chạy.

## Cần làm rõ

1. **Tool PowerShell trên Windows.** Gói giao việc nói hook chỉ xét lời gọi Bash. Trên Windows, Claude Code có thể có tool PowerShell
   riêng; lệnh `git push origin main` chạy qua đó thì hook không thấy. Đề xuất: giữ matcher `Bash` đúng gói giao việc; ghi giới hạn
   trong README. Lý do: bộ đọc lệnh là cú pháp sh (backtick là ký tự thoát của PowerShell), đưa PowerShell vào sẽ chặn thừa lệnh
   Windows; lớp 2 (matcher `*`) phủ phần đó.
2. **Repo có dấu dùng kiểu commit mặc định của Claude** (`git commit -m "$(cat <<'EOF' …)"`): bộ đọc của guard nhập coi là lệnh không
   rõ và chặn, đúng như lớp 2 làm trong cùng repo. Đề xuất: giữ (trong repo có dấu, việc commit đi qua agent `it-support`, script của
   nó commit không dùng heredoc). Ở repo không dấu lệnh đó chỉ qua (a).
3. **(b) theo thư mục của phiên.** Dấu được đọc ở gốc git của `cwd` và của thư mục mỗi đoạn lệnh (`cd`, `git -C`); `gh … -R
   org/repo` từ một thư mục không dấu không được xét. Đề xuất: ghi thành giới hạn; đọc dấu từ GitHub cần thêm lời gọi mạng ở mỗi lệnh.
4. **Agent tìm script trợ giúp thế nào.** Tài liệu Claude Code: agent của plugin bỏ qua `hooks` trong frontmatter, `CLAUDE_PLUGIN_ROOT`
   không có trong môi trường của Bash, nhưng `${CLAUDE_PLUGIN_ROOT}` được thay trong nội dung skill, kể cả skill nạp sẵn qua trường
   `skills:` của agent. Đề xuất: agent nạp sẵn một skill nội bộ của plugin (`user-invocable: false`) chứa các bước và đường dẫn tới
   script trợ giúp; allowlist của agent nằm trong hook chung của plugin (đọc `agent_type`). Lý do: không cần thêm hook, không cần
   Python để biết đường dẫn. Nếu chạy thử cho thấy việc thay chữ không xảy ra, tôi chuyển sang hook SubagentStart đưa đường dẫn qua
   `additionalContext` và ghi lại trong spec.
