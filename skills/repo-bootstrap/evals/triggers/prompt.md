---
tags: [triggers]
max_turns: 15
allowed_tools: [Read, Glob, Grep, Bash, Agent, Skill]
---

Phòng kinh doanh có repo `./phong-kinh-doanh` (bản clone sạch, đang ở nhánh main). Nhân viên ở đó không biết Git, chỉ biết nhờ Claude. Dựng sẵn cho họ: hướng dẫn dễ hiểu, quyền của Claude, và chặn Claude merge các thay đổi cấu hình khi IT chưa duyệt. Cấu hình của tổ chức ở `./it/org.json`. Cho tôi xem trước sẽ đổi những gì.
