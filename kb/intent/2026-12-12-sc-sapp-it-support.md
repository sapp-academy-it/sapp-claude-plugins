---
issue: 16
spec: kb/specs/2026-12-12-sc-sapp-it-support.md
description: "sapp-it-support: plugin chung mọi nhân viên SAPP được cài sẵn: Claude lo hết Git/GitHub bằng lời thường, luật an toàn và đóng góp tối thiểu, chặn nhẹ secret và (trong repo đã cài) merge nguy hiểm"
type: story
focus: P1
---

# sapp-it-support: plugin chung giúp mọi nhân viên SAPP làm việc với Git an toàn

*Ghi lại bằng lời người đặt — 2026-12-12.*

Chủ, 12/12/2026 (UTC+7), nguyên văn:

> "Bạn nghĩ sao nếu tôi đưa các luật về contribute tối thiểu, hay quy tắc an toàn, hay gitflow vào plugin chung: sapp-claude-plugins ? Như vậy mn đều đc áp dụng, các thông tin như org ai chung của tổ chức, đề xuất gửi lên github để lưu trữ lịch sử làm việc, hay request IT để đc thêm member, rồi claude tự giúp user mọi thứ về gitfow... Còn plugin riêng của IT là tăng cường."

> "Các plugins ở sapp-claude-plugins tôi có để ép cài ở cấp tổ chức"

> "Tôi ok, làm luôn đi. ... trong sapp-claude-plugins, đặt tên plugin là sapp-it-support."

Trước đó, nguyên văn: "chỉ biết prompt với claude để nhờ claude làm"; "Phòng công nghệ sẽ hỗ trợ review các PR nguy hiểm như thay đổi hooks, settings, còn đâu user tự merge qua PR. Sau 1 loạt công việc, hướng dẫn claude tự commit, tự tạo PR, tự merge."

Type: story · Focus: P1

**Là** một nhân viên SAPP không biết kỹ thuật, **tôi muốn** Claude tự lo mọi việc lưu và gửi bài làm lên kho chung của tổ chức bằng lời thường, kèm các luật an toàn tối thiểu, **để** công việc có lịch sử, có bản sao lưu, được IT xem khi cần, mà tôi không phải học Git.

**Bối cảnh.** Kho plugin chung của SAPP được tổ chức ép cài cho mọi nhân viên, hiện chỉ có bộ giao diện. Ba lớp đã thống nhất: plugin chung này (giúp đỡ và chặn nhẹ, đúng phạm vi), luật chặt riêng của từng repo phòng ban (IT cài, việc khác), plugin riêng của IT (tăng cường). Một bộ công cụ đã viết và có test ở kho khác được nhập nguyên văn vào nhánh riêng để tách ra đúng ba lớp.

**Tiêu chí chấp nhận (AC)**
1. Khi nhân viên mở Claude Code, thì plugin mới có sẵn cạnh bộ giao diện, mang tên sapp-it-support, mô tả bằng tiếng Việt.
2. Khi nhân viên nói "lưu việc giúp tôi", "gửi lên", "kiểm tra và merge", "tôi muốn làm việc khác trong lúc chờ IT" hay "bị lỗi", thì Claude làm hết phần Git và trả lời bằng tiếng Việt dễ hiểu; việc chạm vùng nguy hiểm được chuyển cho IT, không bao giờ tự merge.
3. Khi nhân viên hỏi về luật đóng góp, an toàn dữ liệu, cách làm việc với Git, kho của tổ chức hay cách xin IT thêm vào tổ chức, thì Claude trả lời đúng luật của SAPP và đưa sẵn một tin nhắn mẫu gửi IT.
4. Khi Claude sắp lưu một file trông như mật khẩu, khoá bí mật hay file rất lớn, thì việc lưu bị chặn với một câu lý do dễ hiểu, ở mọi repo.
5. Khi làm việc trong một repo phòng ban IT đã cài, thì Claude không merge được việc nguy hiểm chưa có IT duyệt, không đẩy thẳng lên nhánh chính, không đẩy ép.
6. Khi máy nhân viên thiếu Python, chạy Windows hay gặp lỗi ở plugin, thì mọi việc không liên quan Git vẫn chạy bình thường, máy không bị khoá.
7. Khi đọc giới thiệu của kho, thì nhân viên và quản trị tổ chức biết plugin làm gì, chặn gì, không bao giờ chặn gì, cách bật cho cả tổ chức và giới hạn của nó.

**Không làm**
- Không đổi bộ giao diện sapp-mod.
- Không giữ phần công cụ riêng của IT (dựng repo phòng ban, mẫu tài liệu, workflow báo) trong kho công khai này.
- Không ghi liên hệ nội bộ, email, số điện thoại hay dữ liệu khách hàng vào kho công khai.

**Estimation.** Một PR, khoảng 1–2 ngày, rủi ro cao (chạy trên máy mọi nhân viên): có vòng review độc lập.

**Lời người hỏi → AC**

| Lời người hỏi | AC |
|---|---|
| "đưa các luật về contribute tối thiểu, hay quy tắc an toàn, hay gitflow vào plugin chung: sapp-claude-plugins" | AC3, AC4 |
| "các thông tin như org ai chung của tổ chức, đề xuất gửi lên github để lưu trữ lịch sử làm việc, hay request IT để đc thêm member" | AC3 |
| "rồi claude tự giúp user mọi thứ về gitfow" | AC2 |
| "Các plugins ở sapp-claude-plugins tôi có để ép cài ở cấp tổ chức" | AC1, AC6, AC7 |
| "đặt tên plugin là sapp-it-support" | AC1 |
| "Phòng công nghệ sẽ hỗ trợ review các PR nguy hiểm như thay đổi hooks, settings, còn đâu user tự merge qua PR" | AC2, AC5 |
| "chỉ biết prompt với claude để nhờ claude làm" | AC2, AC7 |
