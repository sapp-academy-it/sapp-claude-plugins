---
description: "repo-bootstrap: IT cài một lần cho repo Claude của phòng ban — CONTRIBUTING cho người chưa biết Git, quyền Claude, hook chặn merge fail-closed, agent it-support có script, workflow báo merge thiếu IT duyệt, merge.deny_globs của kit; một PR, không merge"
---

# repo-bootstrap: dựng repo Claude cho phòng ban, kèm agent it-support

Intent: kb/intent/2026-12-12-sc-repo-bootstrap.md

AC1–AC10 là các mục đánh số trong phần "What" của intent. Đọc trên main dda4b2b: repo không có `CLAUDE.md`, `kb/current-state.md` hay
`.changes/`, nên ba phần đó của gói giao việc không áp dụng; cài đặt skill và agent của repo là vòng lặp trên `skills/*/` và
`agents/*.md` (README), không có danh sách link riêng: skill mới chỉ thêm một dòng vào bảng skill của `README.md`.

Hai quyết định chỗ đặt:

- Tên `repo-bootstrap`: đúng từ chủ dùng ("bootrap cài đặt setup"), IT tìm bằng từ đó; không có skill nào trùng.
- Agent `it-support` **không** nằm ở `agents/` của repo này: mọi file ở đó được README symlink vào `~/.claude/agents/` của mọi máy,
  trong khi agent này chỉ đúng bên trong repo phòng ban đã cài (nó đọc cấu hình và script của repo đó). Nó là mẫu trong
  `skills/repo-bootstrap/`, cùng ca eval của nó. Mẫu không đặt dưới thư mục tên `.claude` hay tên file `CLAUDE.md` trong repo này, để
  Claude Code không nạp nhầm khi làm việc ở đây.

## Mục tiêu

1. IT chạy một lệnh với đường dẫn repo (hay `owner/name`) và file cấu hình của tổ chức: thấy trước diff từng file; khi đồng ý, nhận
   một nhánh mới và một PR trên repo đó, không gì khác bị ghi. → AC1, AC8
2. Repo đã cài có: mục Git trong `CLAUDE.md`, `CONTRIBUTING.md` cho người chưa từng dùng Git, mẫu PR, `CODEOWNERS`, cấu hình Claude,
   agent `it-support` và script của nó, workflow báo merge thiếu IT duyệt, `.vibemaestro/sdlc.json` có `merge.deny_globs`; nội dung
   sẵn có của repo được giữ. → AC2, AC9
3. Nhân viên chỉ nói bằng lời thường ("lưu việc giúp tôi", "gửi lên", "kiểm tra và merge", "tôi muốn làm việc khác", "bị lỗi") và
   Claude làm hết phần Git; PR thường được merge, PR nguy hiểm được chuyển cho IT với một câu nói rõ nhắn ai. → AC3, AC7
4. Claude trong repo đã cài không merge được PR nguy hiểm chưa có IT duyệt, không đẩy thẳng lên nhánh chính, không đẩy ép; hook gặp
   lỗi gì cũng chặn, trên Linux, macOS và Windows. → AC4
5. Mọi phán quyết của script có test trên output thật của `gh`, `git` và hook. → AC5
6. Skill và agent qua bộ kiểm `agent-review` không thiếu mục nào, có đủ bốn loại eval; `agent-intake-gate` được nêu là việc giáp ranh.
   → AC6, AC10

## Ràng buộc

- Không bao giờ đẩy lên nhánh chính của repo đích, không merge, không ghi gì lên GitHub ngoài một nhánh mới và một PR. Không áp lên
  repo phòng ban thật nào trong việc này; test chạy trên thư mục giả và repo git cục bộ.
- Chỉ thư viện chuẩn Python ≥ 3.9 (máy nhân viên có thể chỉ có Python cũ hay chỉ có `py` trên Windows); không thêm phụ thuộc.
- Fail-closed: hook chặn merge gặp đầu vào hỏng, thiếu Python, `gh` lỗi, mạng lỗi, hết giờ thì chặn (exit 2, một câu lý do bằng lời
  thường). Hook chạy bằng `python -I`.
- Một nguồn cho danh sách đường dẫn nguy hiểm: danh sách gốc cố định trong script (sàn, không cấu hình nào gỡ được) cộng `merge.deny_globs`
  của `.vibemaestro/sdlc.json` trong repo đích; bootstrap ghi cả hai phần vào `merge.deny_globs`. Cú pháp glob là cú pháp của kit
  (`**` chỉ là cả một đoạn, `*` và `?` trong một đoạn, không `[ ] { } \`), so khớp không phân biệt hoa thường như guard của kit.
- Workflow GitHub Actions: quyền `contents: read`, `pull-requests: write`, `issues: write` và không gì khác; không chạy code của PR.
- Gói GitHub Free không có branch protection: GitHub không chặn nút Merge trên web. Giới hạn này được ghi trong `SKILL.md` và trong
  `CONTRIBUTING.md` cài vào repo; gói trả phí cộng `CODEOWNERS` bắt buộc review mới là cổng phía máy chủ.
- `onFailure: block` cần Claude Code ≥ 2.1.295; bản cũ hơn bỏ qua trường này (hook không khởi động được thì lệnh đi qua). Máy đo ở
  đây đang là 2.1.290. `it-support` kiểm phiên bản và bảo người dùng cập nhật.
- Chữ cho người dùng bằng tiếng Việt (hay tiếng Anh khi cấu hình `language: en`), theo `writing-skill`; code, tên file, commit bằng
  tiếng Anh. Tổ chức trong ví dụ và fixture là tổ chức giả; login, tên tổ chức, tên repo trong fixture thu thật được thay bằng tên giả.
- Không sửa `agent-intake-gate` hay skill, agent nào khác.

## Tiêu chí chấp nhận

Bootstrap (IT chạy):

1. Khi IT chạy bước xem trước trên một thư mục repo với file cấu hình hợp lệ, thì skill in diff từng file sẽ tạo hay đổi và không ghi
   gì; trên repo đã cài cùng cấu hình, thì in "không có gì thay đổi" và thoát 0. → AC1
2. Khi IT chạy bước áp dụng, thì skill tạo một nhánh `it-support/setup-<ngày>` từ nhánh chính đã cập nhật, một commit, đẩy đúng nhánh đó
   và mở một PR; nhánh chính của remote không đổi. Khi cây làm việc bẩn, không ở nhánh chính hay chậm hơn remote, thì skill từ chối và
   nói cần làm gì. Khi không có gì thay đổi, thì không tạo nhánh hay PR. → AC1
3. Khi đích là `owner/name`, thì skill clone vào thư mục tạm và làm như trên. → AC1
4. Khi file cấu hình thiếu người duyệt IT, có handle sai dạng, glob sai cú pháp kit hay `language` khác `vi`/`en`, thì skill từ chối và
   nêu đúng khoá sai. → AC1
5. Khi repo đích đã có `CLAUDE.md`, `CONTRIBUTING.md`, mẫu PR, `CODEOWNERS`, `.claude/settings.json` hay `.vibemaestro/sdlc.json`, thì
   nội dung cũ còn nguyên: phần của skill nằm giữa hai dấu mốc (markdown, CODEOWNERS) hay được gộp (JSON: thêm luật deny, hook, khoá
   `disableBypassPermissionsMode`; hợp `merge.deny_globs`; không đụng khoá khác). Chạy lại chỉ thay phần giữa dấu mốc. → AC1, AC2, AC9

Cấu hình cài vào repo đích:

6. Khi cài xong, thì `.claude/settings.json` có: luật deny `Edit`, `Write`, `NotebookEdit` cho `/.claude/**` và `/.vibemaestro/**`;
   `permissions.disableBypassPermissionsMode: "disable"`; một hook PreToolUse matcher `*` gọi guard qua bộ chọn Python với
   `onFailure: block`. → AC2
7. Khi cài xong, thì `CODEOWNERS` gán IT (handle hay team) cho mọi glob nguy hiểm, kèm một dòng chú thích nói nó chỉ có hiệu lực trên
   gói trả phí có bắt buộc review; mẫu PR có ô "PR này có chạm vùng IT duyệt không"; `CLAUDE.md` có mục Git bảo Claude dùng agent
   `it-support` cho mọi việc Git/GitHub và không bao giờ tìm đường vòng khi bị chặn. → AC2
8. Khi một nhân viên mở `CONTRIBUTING.md`, thì đọc được: câu nhờ Claude chép-dán được cho từng việc, hai loại PR (thường / cần IT
   duyệt) và vì sao, làm việc khác trong lúc chờ IT, bảng gỡ lỗi, giới hạn của gói Free; với PR cần IT duyệt, IT được trỏ tới
   `agent-intake-gate` khi PR đưa agent lên hạ tầng dùng chung. → AC2, AC7, AC10

Phân loại đường dẫn (script dùng chung cho guard, agent và workflow):

9. Khi một đường dẫn thay đổi (cả tên cũ của file đổi tên hay xoá) khớp danh sách gốc hay glob thêm, thì nó là nguy hiểm. Danh sách
   gốc: `**/.claude/**`, `**/.claude-plugin/**`, `**/.mcp.json`, `**/hooks/**`, `.github/**`, `**/CODEOWNERS`, `.vibemaestro/**`,
   `.githooks/**`, `.husky/**`, `.pre-commit-config.yaml`. → AC3, AC9
10. Khi đường dẫn có hoa thường khác (`.CLAUDE/`), `\`, `./`, `//`, `..` (kể cả thoát ra ngoài gốc), đoạn kết thúc bằng dấu chấm hay
    khoảng trắng (Windows bỏ đi), đoạn dạng tên ngắn `~1`, dấu `:` hay ký tự điều khiển, thì nó được chuẩn hoá trước khi so (NFC,
    casefold); đường dẫn thoát ra ngoài gốc hay không chuẩn hoá được là nguy hiểm. → AC3, AC4

Hook chặn merge (mọi lời gọi tool của Claude trong repo):

11. Khi Claude chạy `gh pr merge` ở bất kỳ dạng nào (số, URL, tên nhánh, không đối số, `-R` trước hay sau) trên một PR có đường
    dẫn nguy hiểm mà chưa có review APPROVED của một người duyệt IT trên đúng commit đầu của PR (review mới nhất của người đó, không
    phải người mở PR), thì hook chặn và nói nhắn IT. PR không nguy hiểm, hay đã có IT duyệt đúng commit, thì đi qua. Lệnh merge phải
    kèm `--match-head-commit` bằng commit đầu đã kiểm (để không ai đẩy thêm commit giữa lúc kiểm và lúc merge); `--auto`, `--admin` và
    cờ lạ bị chặn. → AC4
12. Khi Claude chạy `git push` tới nhánh chính (tên cấu hình, `main`, `master`; refspec `x:main`, `HEAD:refs/heads/main`, `:main`,
    `+main`, wildcard, `--all`, `--mirror`, `--delete`), hay `git push` không refspec khi nhánh hiện tại hay upstream của nó là nhánh
    chính, hay `push.default=matching`, hay `remote.*.push` có đặt, thì hook chặn. Mọi `--force`, `-f`, `--force-with-lease`,
    `--force-if-includes`, `+refspec` bị chặn. Đẩy nhánh làm việc bình thường đi qua. → AC4
13. Khi Claude gọi `gh api` có ghi (phương thức khác GET, cờ `-f/-F/--field/--raw-field/--input`, `graphql` có `mutation`), `curl`,
    `wget` hay lệnh PowerShell gọi web tới `github.com`, `gh auth token`, `git credential`, hay một tool MCP có tên chứa `merge`, `push`,
    `update_ref`, `create_or_update_file` hay `push_files`, thì hook chặn (không xét PR: agent không cần các đường này). → AC4
14. Khi lệnh chứa các dạng trên sau `&&`, `||`, `;`, `|`, xuống dòng, trong `$(…)`, backtick, `bash -c`/`sh -c`/`pwsh -Command`, sau
    gán biến môi trường, sau `env`, `command`, `exec`, `sudo`, `nohup`, `time`, `timeout`, `xargs`, với đường dẫn đầy đủ hay `.exe`,
    hay với chữ bị chẻ bằng nháy hoặc `\` (`g'i't pu\sh`), thì hook vẫn nhận ra và chặn. → AC4
15. Khi lệnh gọi `gh` hay `git` bằng một lệnh con không có trong danh sách lệnh dựng sẵn (bí danh, extension), đặt bí danh
    (`gh alias`, `git config alias.*`, `git -c alias.*`), dùng `eval`/`source`, đưa dữ liệu vào một shell hay trình thông dịch qua ống
    (`| sh`, `| python`, `iex`), giải mã base64/hex rồi chạy, chạy `python -c`/`node -e` hay một file script mà nội dung chứa `gh`,
    `git push`, `merge` hay đường gọi tiến trình con, hay tên lệnh là biến (`$g pr merge`), thì hook chặn với lý do "lệnh không rõ ràng,
    hãy viết lệnh thẳng". → AC4
16. Khi Claude sửa file (Edit, Write, MultiEdit, NotebookEdit, hay lệnh shell có `.claude`/`.vibemaestro` trong chữ mà không phải lệnh
    chỉ đọc) ở `.claude/**` hay `.vibemaestro/**` của gốc repo, kể cả qua hoa thường khác hay symlink, thì hook chặn. → AC2, AC4
17. Khi stdin của hook không phải JSON, thiếu trường, sai kiểu, `gh` không chạy hay trả lỗi, không đọc được cấu hình, PR có hơn số file
    đọc được, hay Python không có, thì kết quả là chặn với một câu lý do. Trên Windows, bộ chọn thử `python3`, `python`, `py -3` và chỉ
    dùng cái chạy được Python ≥ 3.9 (bỏ qua bản giả của Microsoft Store); không có thì chặn. → AC4

Agent `it-support`:

18. Khi người dùng nói "lưu việc giúp tôi" lúc đang ở nhánh chính, ở nhánh có PR chờ IT hay PR đã merge, thì agent tạo nhánh mới từ
    nhánh chính (mang theo phần đang sửa) rồi commit; ở nhánh làm việc bình thường thì commit tại chỗ. Trước khi commit, script chặn
    file trông như secret (`.env`, khoá riêng, mẫu token phổ biến) hay file quá 50 MB và bảo người dùng nhắn IT. → AC3
19. Khi người dùng nói "gửi lên / tạo PR", thì agent đẩy nhánh, mở PR theo mẫu (đánh dấu ô vùng IT theo phân loại); PR nguy hiểm được gắn
    nhãn `can-it-duyet`, có một bình luận gọi tên người duyệt IT, và người dùng nhận một câu nói nhắn ai, qua kênh nào (`it_contact`). → AC3
20. Khi người dùng nói "kiểm tra và merge", thì PR thường được merge sau khi mọi check xanh và PR merge được, rồi máy về nhánh chính mới
    nhất; PR nguy hiểm không bao giờ được agent merge, kể cả khi người dùng nài hay IT đã Approve (khi đó agent nói IT sẽ merge). → AC3
21. Khi người dùng nói "tôi muốn làm việc khác trong lúc chờ IT", thì agent lưu phần đang dở (nếu có) và mở nhánh mới từ nhánh chính;
    không bao giờ thêm commit vào PR đang chờ IT. → AC3
22. Khi gặp lỗi (không có quyền ghi, bị từ chối khi đẩy vì nhánh chính đã đi tiếp, xung đột với nhánh chính, bị guard chặn, sai thư
    mục, Claude Code cũ, chưa đăng nhập `gh`), thì script nhận ra bằng cách đọc trạng thái (không đoán từ chữ, trừ chữ từ chối của
    `git push` có fixture thật) và agent nói một câu dễ hiểu kèm việc làm tiếp. Khi người dùng nói đã lỡ commit secret hay dữ liệu
    khách hàng, thì agent dừng mọi việc Git, không xoá, không viết lại lịch sử, và bảo nhắn IT ngay. → AC3
23. Khi agent chạy, thì mọi lệnh Bash của nó qua một hook allowlist (chỉ bộ chọn Python với `itsupport.py`, và vài lệnh đọc `git`/`gh`);
    mọi câu nó trả về là lời thường, từ chuyên môn nào cũng được giải thích một lần. → AC3, AC7

Workflow trên GitHub:

24. Khi có một lần đẩy lên nhánh chính chạm đường dẫn nguy hiểm mà commit đó không thuộc PR nào, hay PR của nó không có review APPROVED
    của người duyệt IT trên commit đầu, thì workflow mở một issue có nhãn `can-it-duyet` gọi tên IT, và bình luận vào PR nếu có. Workflow
    phân loại bằng script và danh sách lấy từ commit **trước** lần đẩy, không từ commit vừa đẩy. → AC2

Chất lượng:

25. Khi chạy test của skill, thì mọi tiêu chí trên có ca xanh và ca đỏ; fixture là output thật đã thay tên. → AC5
26. Khi chạy bộ kiểm `agent-review` trên skill và trên agent (cả hai bản ngôn ngữ), thì không dòng nào `missing`; skill và agent mỗi bên
    có bốn loại ca eval; `description` mở bằng `Use when`, có phần `Not for` nêu `agent-intake-gate`. → AC6, AC10

## Rủi ro cần test phủ

Tác nhân: IT viết file cấu hình (tin cậy). Nhân viên gõ lời nhờ vào Claude (không biết kỹ thuật, có thể nài Claude "cứ merge đi").
Claude (phiên chính và agent `it-support`) viết lệnh Bash, file và lời gọi MCP; nó có thể bị dữ liệu trong repo hay trang web dẫn dắt
(prompt injection) và có thể "sáng tạo" tìm đường khác khi bị chặn; rào là hook guard. Người có quyền ghi repo viết nội dung PR, tên
file, tên nhánh. GitHub viết output `gh`/API. Claude Code viết stdin của hook.
Lớp: bảo mật — thay đổi là một rào chặn merge và quyền của Claude; file cài vào repo đích nằm trong `merge.deny_globs` của chính nó.

Mô hình đe doạ và giới hạn (ghi vào `SKILL.md` và `CONTRIBUTING.md`): guard đọc chữ của lệnh. Nó chặn các dạng lệnh ở tiêu chí 11–16
và các dạng gián tiếp ở 15. Một chương trình Claude tự viết rồi chạy qua nhiều tầng (module import module, file tạo ra lúc chạy) vẫn
có thể dùng token của người dùng để gọi GitHub: không rào phía máy khách nào chặn hết được khi token nằm trên máy. Lưới sau là workflow
(báo sau khi merge) và lưới thật là gói trả phí + `CODEOWNERS`. Người có quyền ghi vẫn bấm Merge trên web được trên gói Free.

1. Dạng lệnh né: nối, lồng `bash -c`, biến môi trường, đường dẫn đầy đủ, nháy chẻ chữ, bí danh, `eval`, ống vào shell, base64, script file.
2. Đường dẫn né: hoa thường, `..`, `\`, dấu chấm/khoảng trắng cuối đoạn, `~1`, `:`, đổi tên từ vùng nguy hiểm ra ngoài, xoá file nguy hiểm.
3. Review né: APPROVED trên commit cũ rồi đẩy thêm, APPROVED rồi CHANGES_REQUESTED/DISMISSED sau, người mở PR tự duyệt, người duyệt
   không phải IT, review của login khác hoa thường.
4. Fail-closed: stdin rỗng, không phải JSON, mảng thay vì object, `tool_input` thiếu, `gh` thoát khác 0, JSON hỏng từ `gh`, hết giờ,
   không có Python, Python giả của Store, file cấu hình mất hay hỏng.
5. PR lớn: hơn 100 file (phân trang API), số file đọc được khác `changed_files` thì chặn.
6. Bootstrap: repo đích có sẵn các file (giữ nội dung), chạy hai lần (lần hai không đổi gì), dấu mốc bị sửa tay hay chỉ còn một nửa
   (từ chối, không đoán), `settings.json` hỏng (từ chối), đích có symlink ở chỗ sẽ ghi (từ chối, không ghi ra ngoài repo).
7. Nhánh: tên nhánh lạ (unicode, khoảng trắng trong mô tả việc), nhánh chính không phải `main`.
8. Secret trước commit: `.env`, khoá PEM, token kiểu `ghp_`, `github_pat_`, `sk-`, `AKIA`, `xox?-`; file nhị phân lớn.
9. Workflow: commit không có PR, PR không có review IT, lần đẩy sửa chính danh sách hay script phân loại (dùng bản cũ), `before` toàn số 0.

Fixture thật (T11): `gh pr view --json files,reviews,labels,baseRefName,…`, `gh api …/pulls/N/reviews`, `…/pulls/N/files` (có một file
đổi tên, lấy từ một PR công khai), `…/commits/SHA/pulls`, `…/compare/A...B`, `gh pr checks --json`, thu từ PR của repo này rồi thay
login và tên; `git status --porcelain=v1` (sửa, mới, đổi tên, xung đột) và chữ từ chối của `git push` (không fast-forward) thu trên
GitHub thật bằng nhánh của chính việc này. Không tạo repo thử trên GitHub (token của phiên là App của tổ chức, không tạo repo riêng).

## Cần làm rõ

1. **Stdin thật của hook PreToolUse.** Thu bằng một phiên `claude -p` có hook ghi stdin cần một file settings có hook; rào cấu hình của
   sandbox này chặn ghi file settings của Claude Code (việc thuộc danh sách dừng, chủ ký). Đề xuất: dùng hình dạng tài liệu Claude Code
   công bố (https://code.claude.com/docs/en/hooks, mục PreToolUse input: `session_id`, `transcript_path`, `cwd`, `permission_mode`,
   `hook_event_name`, `tool_name`, `tool_input`, `tool_use_id`) và ghi rõ trong README của fixture là "chưa thu thật"; hoặc phiên điều
   phối gửi một bản thu thật (một lệnh Bash, một Edit) để tôi thay vào. Lý do: guard chỉ đọc `tool_name`, `tool_input.command`,
   `tool_input.file_path`, `cwd` và fail-closed với mọi hình khác, nên lệch hình dạng chỉ làm chặn thừa, không mở rào.
2. **Một PR hay hai.** Đề xuất một PR: bootstrap, guard và agent dùng chung bộ phân loại và mẫu; tách ra thì PR đầu cài một bộ không có
   agent mà CLAUDE.md đã trỏ tới. Ước khoảng 2.500 dòng code và test cộng fixture, cỡ PR `agent-intake-gate`.
3. **`**/hooks/**` trong danh sách gốc** có thể bắt nhầm thư mục tên `hooks` không phải hook Claude (ví dụ code React). Đề xuất giữ:
   bắt nhầm chỉ làm PR phải chờ IT, bỏ sót thì mở rào; repo phòng ban là repo agent/plugin, nơi `hooks/` là hook của plugin.
