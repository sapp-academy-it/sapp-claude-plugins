---
description: "sapp-session 0.2.1: bản ghi sapp.session_context gửi ctx và models dạng kvlistValue lồng nhau thay cho khoá phẳng; scope.version theo plugin.json"
---

# sapp-session 0.2.1: số liệu ngữ cảnh dạng lồng nhau

Intent: kb/intent/2026-12-16-sc-session-nested.md

AC1 đến AC9 là 9 mục "What must be true" trong brief của coordinator (16/12/2026), giữ đúng số thứ tự.

## Mục tiêu

1. Số liệu ngữ cảnh và số theo model của một phiên đi trong hai thuộc tính lồng nhau `ctx` và `models`, không còn khoá phẳng nào làm phình số field của dataset. → AC1, AC2, AC3
2. Mọi thuộc tính khác giữ nguyên như 0.2.0, nên truy vấn đang có không vỡ. → AC4
3. Bản ghi cho biết đúng phiên bản plugin đã gửi nó. → AC6

## Ràng buộc

- Payload là OTLP/HTTP JSON hợp lệ theo opentelemetry-proto: `AnyValue` có `kvlistValue: {"values": [{"key", "value"}]}`; int64 là chuỗi thập phân, kẹp ở INT64_MAX như hiện nay.
- Không đổi cái gì được thu thập, khi nào gửi, model nào được làm khoá (quy tắc `MODEL_ID`, tối đa 8 model, còn lại là `other`), không đụng `hooks/hooks.json`.
- Không khẳng định `kvlistValue` vào được map field của Axiom: chưa chứng minh, coordinator thử trên dataset thật với org 1 sau khi gộp.

## Tiêu chí chấp nhận

1. Khi phiên kết thúc và bản ghi `sapp.session_context` được gửi, thì nó có thuộc tính `ctx` là `kvlistValue` gồm đúng 11 nguồn (`tool_read` … `compact_summary`), mỗi nguồn là `kvlistValue` có `chars` và `tokens` kiểu `intValue`, cùng con số như 0.2.0 trên cùng fixture. → AC1
2. Khi phiên có request của nhiều model, thì thuộc tính `models` là `kvlistValue` có một khoá cho mỗi model id nguyên vẹn (không tách theo dấu chấm hay gạch ngang), bên trong `requests` và `output_tokens` kiểu `intValue`; khi phiên không có request nào, thì không có thuộc tính `models`. → AC2
3. Khi bản ghi được gửi, thì không thuộc tính nào có khoá bắt đầu bằng `ctx.` hay `model.`, và không có thuộc tính tên `model`. → AC3
4. Khi so với 0.2.0 trên cùng fixture, thì `session.id`, các số đếm, tổng token, `seq`, `trigger` và các thuộc tính khác giữ tên, kiểu, giá trị; bản ghi `sapp.session_title` không đổi. → AC4
5. Khi một con số vượt int64, thì nó được gửi là chuỗi thập phân INT64_MAX ở cả trong `ctx`/`models`. → AC5
6. Khi `scope.version` khác `version` trong `plugin.json`, thì có test đỏ; ở bản này cả hai là `0.2.1`. → AC6
7. Khi chạy `dry-run` trên một transcript, thì `ctx` và `models` in ra là object JSON lồng nhau. → AC7
8. Khi test chạy, thì chúng dùng fixture transcript có thật của repo, một phiên có ít nhất hai model, và kiểm đúng payload đã POST tới endpoint giả, không chỉ dict thuộc tính. → AC8
9. Khi đọc README của plugin và ghi chú APL, thì chúng tả hình dạng mới, có một ví dụ APL cho mỗi map (đánh dấu "chưa chạy thử") và một dòng nói bản ghi 0.2.0 giữ field phẳng cũ. → AC9

## Rủi ro cần test phủ

1. Một con số đổi giá trị hoặc kiểu so với 0.2.0 trên cùng fixture.
2. Model id có dấu chấm hoặc gạch ngang làm vỡ cách lồng (xem Cần làm rõ 1).
3. Phiên rỗng: không request nào, không ngữ cảnh chính: không có thuộc tính `models`, `ctx` vẫn đủ 11 nguồn bằng 0.
4. Payload không phải OTLP JSON hợp lệ (thiếu `values`, int không phải chuỗi).
5. Một khoá phẳng `ctx.`/`model.` còn sót.
6. Số quá int64 bên trong map.
7. `scope.version` lệch `plugin.json`.

## Cần làm rõ

1. **Model id có dấu chấm.** Coordinator duyệt đề xuất dưới đây (16/12/2026). Quy tắc `MODEL_ID` hiện nay chỉ nhận họ model với chữ số và gạch ngang; id có dấu chấm (vd. `us.anthropic.claude-opus-5-5-v1:0`) được gửi là `other`, nên không model id có dấu chấm nào thành khoá được, và nới quy tắc là đổi cái được thu thập (ngoài phạm vi). Đề xuất: giữ `MODEL_ID`; test payload trên fixture thật có hai model (`claude-opus-5-5`, `claude-haiku-4-5-20251001`) cộng một request với id có dấu chấm, kiểm nó nằm nguyên dưới khoá `other`; và một test của hàm mã hoá với khoá có dấu chấm (`claude-opus-5.5`) để chứng minh khoá không bị tách. Lý do: chứng minh được việc lồng không vỡ mà không nới bộ lọc chống rò alias.
2. **Phiên không có request nào:** coordinator chốt 16/12/2026: KHÔNG gửi thuộc tính `models` (vắng mặt, không phải kvlist rỗng), như 0.2.0 khi đó không gửi khoá model nào; map rỗng có thể được Axiom lưu lạ và không nói gì với người đọc. `ctx` luôn đủ 11 nguồn.
