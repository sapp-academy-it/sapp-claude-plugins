---
issue: 18
spec: kb/specs/2026-12-15-sc-session-name.md
description: "sapp-session: nhắc người dùng đặt tên phiên Claude Code và gửi tên phiên vào telemetry của tổ chức để xem danh sách phiên có tên và số token mỗi phiên"
type: story
focus: P1
---

# sapp-session: đặt tên phiên làm việc và đo token theo phiên có tên

*Ghi lại bằng lời người đặt — 2026-12-15.*

Chủ, 15/12/2026 (UTC+7), coordinator chuyển nguyên văn rồi chủ xác nhận ("có, làm đi"):

> "Làm việc tiếp với phiên skill, để có thể cài vào plugins public của sapp (sapp-claude-plugins) làm so có thể đo lường tổng số phiên làm việc, số token trên / phiên làm việc có định danh (claude code cho phép người dùng đặt tên phiên, và sẽ yêu cầu người dùng sửa tên phiên trên giao diện claude code desktop), nghĩa là xen đc chi tiết danh sách các phiên làm việc và số token của nó."

Chủ cũng đồng ý gửi tên phiên lên kho telemetry của tổ chức (một luồng dữ liệu mới: hiện tổ chức che nội dung prompt).

Type: story · Focus: P1

**Là** chủ SAPP, **tôi muốn** mỗi phiên làm việc với Claude có một tên do người dùng đặt và tên đó đi cùng số token của phiên trong kho telemetry của tổ chức, **để** xem được danh sách các phiên làm việc và số token của từng phiên.

**Bối cảnh.** Claude Code, Claude Code desktop và Cowork của SAPP đã gửi telemetry về kho của tổ chức; mọi bản ghi và số token đều mang mã phiên, nhưng không bản ghi nào mang tên phiên (tên tự sinh bị che). Người dùng có thể tự đặt tên phiên trong Claude Code.

**Tiêu chí chấp nhận (AC)**
1. Khi nhân viên mở Claude Code, thì có thêm plugin mới trong kho plugin chung của SAPP, mô tả bằng tiếng Việt.
2. Khi một phiên bắt đầu mà chưa có tên do người dùng đặt, thì người dùng thấy đúng một câu nhắc ngắn bằng tiếng Việt chỉ cách đặt tên (trên dòng lệnh hoặc trên app desktop), một lần mỗi phiên, không nhắc ở mỗi câu hỏi; phiên đã có tên thì không thấy gì.
3. Khi người dùng đặt hoặc đổi tên phiên, thì kho telemetry của tổ chức nhận đúng một bản ghi mang mã phiên và tên phiên, không kèm gì khác của người dùng; giữ nguyên tên thì không gửi lại.
4. Khi máy không cấu hình telemetry, mất mạng hay plugin gặp lỗi, thì phiên vẫn chạy bình thường, không chậm quá vài giây, không hiện thông tin cấu hình nào.
5. Khi đọc giới thiệu của kho, thì người dùng biết plugin gửi gì, gửi đi đâu, cách đặt tên phiên và cách tắt plugin.
6. Khi chủ muốn xem số liệu, thì có sẵn một câu truy vấn liệt kê các phiên kèm tên và tổng token trong một khoảng thời gian.

**Không làm**
- Không đổi sapp-mod, sapp-it-support, cấu hình tổ chức, kho telemetry hay báo cáo ghế hằng tháng.

**Estimation.** 1 ngày, 1 PR.

**Lời người hỏi → AC**

| Lời người hỏi | AC |
|---|---|
| "để có thể cài vào plugins public của sapp (sapp-claude-plugins)" | AC1 |
| "sẽ yêu cầu người dùng sửa tên phiên trên giao diện claude code desktop" | AC2, AC5 |
| "đo lường tổng số phiên làm việc, số token trên / phiên làm việc có định danh" | AC3, AC6 |
| "xen đc chi tiết danh sách các phiên làm việc và số token của nó" | AC6 |
| "có, làm đi" | AC4 |
