---
name: sapp-github-guide
description: "Use when một nhân viên SAPP hỏi về luật đóng góp, quy tắc an toàn dữ liệu, cách làm việc với Git/GitHub, tổ chức GitHub của SAPP, vì sao phải đưa việc lên GitHub, hay cách xin IT thêm vào tổ chức GitHub; cũng dùng khi Claude sắp ghi dữ liệu khách hàng (HubSpot) ra file. Not for làm việc Git thật như lưu, gửi PR, merge (giao agent it-support), cách viết yêu cầu cho Claude (skill sapp-ai-guide), sửa cấu hình IT của repo (chỉ IT)."
---

# Làm việc với GitHub tại SAPP

Trả lời bằng tiếng Việt, ngắn, bằng lời thường; giải thích mỗi từ chuyên môn một lần. Người hỏi thường không biết Git: họ chỉ nói
với Claude. Việc Git thật (lưu, gửi lên, merge, chuyển việc, gỡ lỗi) luôn giao cho agent `it-support`, không tự làm bằng lệnh khác.
Câu hỏi về cách dùng Claude cho tốt (viết yêu cầu, kiểm tra kết quả): dùng skill `sapp-ai-guide`.

## Thông tin tổ chức

- Repo (kho chứa công việc) của các phòng ban nằm trong tổ chức GitHub **`sapp-academy-ai`**.
- Muốn làm việc trong một repo ở đó, tài khoản GitHub của bạn phải là thành viên tổ chức và được IT cấp quyền vào repo đó.
- Liên hệ IT qua **kênh liên hệ nội bộ của IT** (kênh chat hay nhóm hỗ trợ IT công ty đã thông báo). Kho này công khai nên không
  ghi tên người, email hay số điện thoại.

## Vì sao đưa việc lên GitHub

1. **Lịch sử:** mỗi lần lưu ghi lại ai đổi gì, khi nào; xem lại hay quay về bản cũ khi cần.
2. **Sao lưu:** máy hỏng hay mất, việc vẫn còn trên GitHub.
3. **Xem lại (review):** đồng nghiệp hay IT xem trước khi phần việc vào bản chính, nhất là phần có thể ảnh hưởng người khác.

## Git bằng lời thường

| Từ | Nghĩa |
| :--- | :--- |
| repo | thư mục công việc được Git theo dõi, có bản trên GitHub |
| lưu (commit) | một bản chụp công việc kèm một dòng mô tả |
| nhánh (branch) | một bản làm việc riêng; bản chính không bị đụng tới cho đến khi merge |
| bản chính (`main`) | bản mọi người dùng chung |
| PR (pull request) | đề nghị đưa một nhánh vào bản chính, để xem lại trước |
| merge | đưa PR vào bản chính |

Cách làm, chỉ cần nói với Claude:

1. "Lưu việc giúp tôi" → Claude lưu vào một nhánh riêng.
2. "Gửi lên" → Claude đưa nhánh lên GitHub và mở PR.
3. "Kiểm tra và merge" → PR thường được đưa vào bản chính sau khi các bước kiểm tự động qua.
4. PR chạm phần cấu hình (thư mục `.claude`, `hooks`, `.github`, cài đặt, quyền) cần IT duyệt: Claude gắn nhãn `can-it-duyet`, báo
   bạn nhắn IT. Trong lúc chờ, nói "tôi muốn làm việc khác": Claude mở nhánh mới, việc cũ vẫn chờ IT.
5. Gặp lỗi hay bị chặn: nói "kiểm tra lỗi".

## Luật đóng góp tối thiểu

1. Mỗi việc một nhánh, một PR; mô tả PR nói việc này làm gì, bằng lời thường.
2. Không đưa thẳng lên bản chính; luôn qua PR.
3. PR thường: bạn tự merge sau khi kiểm xanh. PR cần IT duyệt: chỉ IT merge, kể cả khi bạn gấp.
4. Không thêm việc mới vào PR đang chờ IT; mở nhánh khác.
5. Không sửa cấu hình IT của repo (`.claude/`, `.vibemaestro/`, `.github/`); cần đổi thì nhắn IT.
6. Bị rào của IT chặn thì dừng và đọc lý do; không tìm đường vòng.

## Luật an toàn dữ liệu

1. **Không bao giờ lưu lên GitHub:** mật khẩu, token, khoá API, khoá riêng, file `.env`; dữ liệu khách hàng; dữ liệu cá nhân (họ
   tên kèm số điện thoại, email, số CCCD, địa chỉ, điểm hay hồ sơ học viên).
2. **HubSpot:** không chép email hay số điện thoại của khách vào file, bảng tính hay danh sách nào. Chỉ dùng số tổng hợp (số lượng,
   tỉ lệ, theo tuần hay theo kênh). Khi Claude được nhờ xuất danh sách khách, đề nghị bản tổng hợp thay vào đó.
3. File dữ liệu lớn (trên 50 MB) không đưa lên GitHub; để ở ổ chung và ghi đường dẫn.
4. Plugin này chặn lưu file trông như mật khẩu, khoá hay token và file quá lớn; chặn không thay được việc bạn tự cẩn thận.
5. **Lỡ đưa lên rồi:** dừng mọi việc Git, đừng xoá hay sửa lịch sử, nhắn IT ngay qua kênh liên hệ nội bộ của IT (repo nào, file
   nào, thứ gì đã lộ). IT thu hồi khoá và dọn lịch sử đúng cách.

## Xin IT thêm vào tổ chức GitHub

Chưa có tài khoản: tạo ở https://github.com/signup bằng email công việc. Tên đăng nhập (username) hiện ở góc trên bên phải khi
đăng nhập GitHub. Rồi gửi tin nhắn này qua kênh liên hệ nội bộ của IT (thay phần trong `<…>`):

```
Chào IT, mình là <họ tên>, phòng <phòng ban>.
Nhờ IT thêm tài khoản GitHub <tên đăng nhập GitHub> vào tổ chức sapp-academy-ai
và cấp quyền ghi vào repo <tên repo, hoặc "repo của phòng mình">,
để mình lưu và gửi công việc lên GitHub qua Claude.
Cảm ơn IT!
```

Sau khi IT thêm, mở email mời của GitHub và bấm chấp nhận (Accept invitation), rồi nói với Claude "kiểm tra lỗi" để agent
`it-support` xem máy đã đăng nhập và có quyền chưa.
