## Làm việc với repo này qua Claude

Bạn không cần biết Git hay GitHub. Bạn nói với Claude bằng lời thường; Claude giao phần Git cho agent `it-support` (một trợ lý
riêng cho việc lưu và gửi bài) và trả lời bạn bằng lời thường. Trang này giải thích vài từ bạn sẽ gặp và các câu bạn có thể chép
dán vào Claude.

### Năm từ cần biết

- **Repo**: thư mục chung của nhóm trên GitHub, nơi lưu mọi phiên bản của công việc.
- **Nhánh (branch)**: một bản làm việc riêng của bạn. Sửa trên nhánh không đụng tới bản chính (`@@DEFAULT_BRANCH@@`).
- **Lưu (commit)**: chụp lại trạng thái công việc lúc này, kèm một câu mô tả.
- **PR (pull request)**: đề nghị đưa phần việc trên nhánh của bạn vào bản chính. Người khác xem được trước khi đưa vào.
- **Merge**: đưa PR vào bản chính. Sau đó mọi người đều thấy phần việc đó.

### Câu chép dán vào Claude

| Bạn muốn | Nói với Claude |
| :--- | :--- |
| Lưu lại việc đang làm | `Lưu việc giúp tôi: <mô tả ngắn việc vừa làm>` |
| Gửi việc lên để đưa vào bản chính | `Gửi lên và tạo PR giúp tôi` |
| Đưa việc đã gửi vào bản chính | `Kiểm tra và merge PR của tôi` |
| Làm việc khác trong lúc chờ IT | `Tôi muốn làm việc khác trong lúc chờ IT: <việc mới>` |
| Lấy phần mới nhất của mọi người | `Cập nhật với nhánh chính giúp tôi` |
| Xem đang ở đâu | `Việc của tôi đang ở trạng thái nào?` |
| Gặp lỗi | `Kiểm tra lỗi giúp tôi` |

### Hai loại PR

**PR thường** chỉ sửa nội dung công việc (tài liệu, prompt, dữ liệu mẫu). Claude kiểm tự động rồi merge khi bạn bảo.

**PR cần IT duyệt** chạm phần cấu hình, nơi một thay đổi sai có thể làm Claude chạy lệnh nguy hiểm hay làm lộ dữ liệu. Danh sách:

@@DANGEROUS@@

Với loại này, Claude gắn nhãn `can-it-duyet`, gọi IT trong PR và nói bạn nhắn @@IT_CONTACT@@ kèm link PR. Chỉ IT merge loại này.
Nếu PR đưa một agent lên hạ tầng agent dùng chung, IT duyệt thêm bằng skill `agent-intake-gate`.

### Trong lúc chờ IT

Bạn không phải ngồi chờ. Nói `Tôi muốn làm việc khác trong lúc chờ IT: <việc mới>`: Claude mở một nhánh mới từ bản chính cho việc
mới. Đừng sửa thêm vào PR đang chờ IT; mỗi thay đổi mới làm IT phải duyệt lại từ đầu. Khi IT merge xong, việc mới của bạn vẫn ở nhánh
của nó, như thường.

### Gặp lỗi

| Bạn thấy | Nghĩa là | Làm gì |
| :--- | :--- | :--- |
| "chưa có quyền ghi" | Tài khoản GitHub của bạn chỉ được xem repo | Nhắn @@IT_CONTACT@@ xin quyền ghi |
| "chưa đăng nhập GitHub" | Máy chưa đăng nhập `gh` | Làm theo hướng dẫn Claude đưa (chạy `gh auth login` một lần) |
| "GitHub từ chối vì nhánh trên GitHub đã có thay đổi" | Có người (hoặc bạn ở máy khác) đã gửi lên trước | Nói `Cập nhật với nhánh chính giúp tôi`, rồi gửi lại |
| "hai bên cùng sửa một chỗ" | Bạn và người khác sửa cùng một đoạn | Claude cùng bạn chọn giữ bản nào, rồi nói `Lưu việc giúp tôi` |
| "Bị rào của IT chặn" | Lệnh đó cần IT, hoặc không an toàn | Đừng bảo Claude tìm cách khác; nhắn @@IT_CONTACT@@ nếu cần |
| "Claude đang đứng ở thư mục khác" | Claude Code mở sai thư mục | Mở Claude Code trong thư mục repo này |
| "Claude Code cũ" | Bản Claude Code chưa đủ mới để rào của IT chặn khi lỗi | Chạy `claude update` |
| Lỡ đưa mật khẩu, khoá hay dữ liệu khách hàng vào | Thông tin có thể đã lộ | Dừng lại, đừng xoá gì, nhắn @@IT_CONTACT@@ ngay |

### Giới hạn bạn nên biết

Rào của IT chạy trên máy bạn, bên trong Claude: nó chặn Claude merge PR cần IT duyệt, đẩy thẳng lên bản chính hay đẩy ép (force).
Rào không chặn được người bấm nút Merge trên trang GitHub: tổ chức đang dùng gói GitHub Free, gói này không có quy tắc bảo vệ nhánh.
Một workflow tự động báo cho IT khi có thay đổi cần IT duyệt vào bản chính mà chưa có IT duyệt. Chặn thật ở phía GitHub cần gói trả
phí cộng file `CODEOWNERS` bắt buộc IT review. Vì vậy: đừng bấm Merge trên web cho PR có nhãn `can-it-duyet`.
