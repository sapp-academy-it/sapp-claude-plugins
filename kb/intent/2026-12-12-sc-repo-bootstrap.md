---
issue: 175
spec: kb/specs/2026-12-12-sc-repo-bootstrap.md
description: "repo-bootstrap: IT cài một lần cho repo Claude của phòng ban (CONTRIBUTING, quyền, hook chặn merge, agent it-support) để nhân viên không biết Git vẫn làm được PR"
type: task
focus: P1
---

# repo-bootstrap: dựng sẵn repo Claude cho phòng ban, kèm agent it-support

*Ghi lại bằng lời người đặt — 2026-12-12.*

Chủ, 12/12/2026 (UTC+7), nguyên văn:

> "tôi muốn làm 1 skill để bootrap cài đặt setup cho các repo khác tương tự sau này giống của lucy, sapp-agent-builder. Đối tượng người làm là ko biết git flow, ko biết github, ko biết các khái niệm PR, nên claude cần giúp đỡ họ hết. Phòng công nghệ sẽ hỗ trợ review các PR nguy hiểm như thay đổi hooks, settings, còn đâu user tự merge qua PR. Sau 1 loạt công việc, hướng dẫn claude tự commit, tự tạo PR, tự merge. Có thể phương án tự đóng thành 1 agent vào repo của họ, gọi là it-support?"

Trước đó cùng ngày, nguyên văn:

> "Người dùng thường, lucy, ko biết gì về công nghệ hay hiểu, bạn chỉ biết prompt với claude để nhờ claude làm"

> "tìm cách để ng dùng làm việc khác trong khi chờ IT hỗ trợ kiểm tra"

Chỗ đặt, nguyên văn: "Ok, theo đề xuất đặt ở vibemaestro-skills" — dùng chung cho mọi tổ chức; thông tin riêng của tổ chức (đội IT,
tổ chức GitHub, đường dẫn nguy hiểm thêm) là đầu vào.

Type: task · Focus: P1

## What

Skill mới `skills/repo-bootstrap/`: IT chạy một lần trên một repo phòng ban (đường dẫn clone hay `owner/name`) với một file cấu hình nhỏ
của tổ chức. Skill tạo bộ cài thành file trên một nhánh mới của repo đó và mở một PR; không đẩy lên main, không merge; chạy lại thì chỉ
cập nhật phần đổi và cho xem diff trước.

Bộ cài gồm: mục Git trong `CLAUDE.md`, `CONTRIBUTING.md` cho người chưa từng dùng Git, mẫu PR, `CODEOWNERS`, cấu hình Claude chặn sửa
`.claude/**` và hook, chặn chế độ bỏ qua quyền, hook chặn merge (fail-closed, chạy được trên Linux, macOS, Windows), agent
`it-support` cùng script đã test, và một workflow GitHub Actions báo khi có commit vào main chạm đường dẫn nguy hiểm mà PR chưa có IT
duyệt.

Agent `it-support` nói với nhân viên bằng lời thường: lưu việc, gửi lên, kiểm tra và merge, làm việc khác trong lúc chờ IT, gỡ lỗi.
Quyết định do script: phân loại đường dẫn của PR; PR thường thì agent merge sau khi kiểm, PR nguy hiểm thì gắn nhãn `can-it-duyet`, ghi
chú gọi IT, bảo người dùng nhắn ai, và không bao giờ merge.

Các điều phải đúng, theo gói giao việc của phiên điều phối ngày 12/12 (AC1–AC8 là mục 1–8 phần "What must be true" của gói):

1. Skill chạy một lần trên repo đích với file cấu hình của tổ chức, ra một nhánh mới và một PR; không đẩy lên main, không merge;
   chạy lại chỉ cập nhật phần đổi, cho xem diff trước.
2. Bộ cài: mục Git trong `CLAUDE.md`, `CONTRIBUTING.md`, mẫu PR, `CODEOWNERS`, cấu hình Claude, agent `it-support` và script, workflow
   báo merge thiếu IT duyệt.
3. Agent `it-support`: lưu việc, gửi lên, kiểm tra và merge, làm việc khác khi chờ IT, gỡ lỗi; quyết định từ script.
4. Hook chặn merge: chặn Claude merge PR nguy hiểm chưa có IT duyệt, chặn đẩy thẳng lên main và đẩy ép; lỗi gì cũng chặn; chạy trên
   Linux, macOS, Windows; nói rõ giới hạn trên gói GitHub Free.
5. Test trên output thật của `gh`, `git` và hook Claude Code.
6. Chất lượng skill: `description` đúng hình, eval bốn loại cho skill và agent, bộ kiểm `agent-review` không báo thiếu.
7. Chữ cho người dùng bằng tiếng Việt dễ hiểu; không tên thật, tổ chức thật hay dữ liệu khách trong ví dụ.
8. Theo quy trình của repo này.
9. Thêm phạm vi, phiên điều phối 12/12, nguyên văn: "the setup should also install the kit's merge config `.vibemaestro/sdlc.json`
   in the target repo with `merge.deny_globs` listing the dangerous paths (the same list the it-support classifier uses, one source of
   truth)".
10. Thêm, phiên điều phối 12/12, nguyên văn: "Treat it as the neighbour of repo-bootstrap: bootstrap sets the repo up and keeps
    day-to-day Git safe; intake-gate judges whether the agent may go live. Name it in your \"Not for\" part and the neighbour eval".

## Why

Nhân viên phòng ban chỉ biết nhờ Claude; họ không biết nhánh, commit hay PR. Mỗi repo mới hiện phải dựng tay theo mẫu của hai repo có
sẵn. Tổ chức đang ở gói GitHub Free nên GitHub không ép được IT duyệt: cần hook phía Claude chặn merge PR nguy hiểm và một workflow báo
khi có người bấm merge trên web.

## Check

`python3 -m unittest discover -s skills/repo-bootstrap/scripts/tests -t skills/repo-bootstrap/scripts` xanh (phân loại đường dẫn, phán
quyết hook trên mọi dạng lệnh, fail-closed, chạy thử trên repo giả, chạy lần hai không đổi gì, giữ nội dung cũ của `CLAUDE.md` và
`CONTRIBUTING.md`) và bộ kiểm `agent-review` không báo thiếu mục nào cho skill và agent.
