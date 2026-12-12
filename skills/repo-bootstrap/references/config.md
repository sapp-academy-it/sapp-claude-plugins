# File cấu hình của tổ chức

Một file JSON nằm ngoài repo này, do IT giữ. Khoá lạ bị từ chối; mỗi lỗi nêu đúng khoá sai. Mẫu: `assets/config.example.json`
(tổ chức giả).

| Khoá | Bắt buộc | Nghĩa |
| :--- | :--- | :--- |
| `language` | có | `vi` hay `en`: ngôn ngữ của `CONTRIBUTING.md`, mục `CLAUDE.md`, mẫu PR, agent, mọi câu script nói với nhân viên |
| `it_reviewers` | có | danh sách handle GitHub của người duyệt IT. Chỉ review APPROVED của những người này, trên đúng commit đầu của PR, mới mở khoá merge PR cần IT duyệt |
| `it_team` | không | `org/team`: thêm vào `CODEOWNERS` và vào lời gọi IT trong PR. Không dùng để quyết định ai duyệt: token của nhân viên thường không đọc được thành viên team, và guard không dựa vào thứ nó không đọc chắc được |
| `it_contact` | có | câu nói nhân viên nhắn IT ở đâu ("nhóm chat IT hỗ trợ"). Xuất hiện nguyên văn trong mọi lời nhắn "nhắn IT" |
| `extra_dangerous_paths` | không | glob thêm vào danh sách gốc, cú pháp glob của kit: tách đoạn bằng `/`, `**` chỉ đứng thành cả một đoạn, `*` và `?` trong một đoạn, không `/` đầu, không `[ ] { } \`. So khớp không phân biệt hoa thường |
| `actions_runner` | không | nhãn runner cho workflow `it-review-flag`; mặc định `ubuntu-latest` (gói Free có 2.000 phút mỗi tháng cho repo riêng tư) |
| `default_branch` | không | nhánh chính; mặc định đọc từ `origin/HEAD` của bản clone |

Đổi cấu hình (thêm người duyệt, thêm đường dẫn): sửa file rồi chạy lại `plan` và `apply`. Lần chạy lại chỉ đổi các file có danh sách
(`config.json`, `CODEOWNERS`, `CONTRIBUTING.md`, `.vibemaestro/sdlc.json`) và chỉ đổi phần giữa dấu mốc.
