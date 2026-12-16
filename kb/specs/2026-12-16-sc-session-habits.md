---
description: "sapp-session 0.3.0: bản ghi sapp.session_context thêm map agents (subagent theo model thật: gọi, nêu model, gọi Skill) và map reads (file khác nhau đọc mỗi lượt, phiên chính)"
---

# sapp-session 0.3.0: cách phiên dùng subagent và số file đọc mỗi lượt

Intent: kb/intent/2026-12-16-sc-session-habits.md

AC1 đến AC7 là 7 mục "What must be true" trong brief của coordinator (16/12/2026), giữ đúng số thứ tự.

## Mục tiêu

1. Skill "vì sao tài khoản này hết hạn mức" thấy được subagent chạy trên model nào, có nêu model khi gọi không, có theo skill nào không. → AC1
2. Nó thấy được một lượt đọc bao nhiêu file khác nhau, và cả phiên đọc bao nhiêu. → AC2
3. Không có chữ nào ngoài con số và model id rời máy; mọi số của 0.2.1 giữ nguyên. → AC3, AC4

## Ràng buộc

- Chỉ con số và model id (qua bộ lọc `MODEL_ID`, tối đa 8 khoá, còn lại `other`) được gửi; đường dẫn, mã gọi, mã agent chỉ là hash trong bộ nhớ.
- Giới hạn đang có (byte mỗi file, thời gian đo, trần số mục, cờ truncated) cũng chặn phần đọc mới; file meta được đọc tối đa 64 KiB, chỉ file thường, không theo symlink, không bao giờ chặn chờ (FIFO).
- Không hook mới, không đổi lúc gửi, không đụng `hooks/hooks.json`. Việc hai map vào Axiom là coordinator thử trên org 1 sau khi gộp.

## Tiêu chí chấp nhận

1. Khi phiên có subagent, thì bản ghi có `agents` là `kvlistValue`: khoá là model thật của dòng assistant thật đầu tiên trong transcript của subagent (không `<synthetic>`), bên trong `calls`, `named`, `unnamed`, `unnamed_custom`, `skill`, `no_skill` kiểu `intValue`; lời gọi tìm theo `toolUseId` của meta trong mọi transcript (chính và subagent), nên subagent lồng nhau cũng ghép đúng; `named + unnamed <= calls`, `skill + no_skill = calls`; không subagent nào có dòng assistant thật thì không có `agents`. → AC1
2. Khi phiên chính đọc file bằng Read, thì `reads` có `turn_max`, `total`, `session`, lượt bắt đầu đúng chỗ `turns` tăng; dòng sidechain và subagent không tính; không có Read thì cả ba là 0. → AC2
3. Khi transcript và meta chứa đường dẫn, prompt, tên agent, loại agent, tên skill, thì không chữ nào trong đó có trong payload hay file của plugin; meta to, thiếu, hỏng, là symlink hay FIFO không làm hỏng hay chậm bản ghi. → AC3
4. Khi so với 0.2.1 trên cùng fixture, thì mọi thuộc tính cũ (cả `rereads`) giữ tên, kiểu, giá trị; `sapp.session_title` không đổi. → AC4
5. Khi đọc `scope.version` và `plugin.json`, thì cả hai là `0.3.0`; `dry-run` in hai map. → AC5
6. Khi test chạy, thì chúng dựng phiên có hình thật, chữ giả, đủ các trường hợp của brief, và kiểm đúng payload đã POST. → AC6
7. Khi đọc README và ghi chú APL, thì chúng tả các trường, giới hạn (`unnamed`, `no_skill`, `reads` là mức tối thiểu) và một câu APL cho mỗi map, đánh dấu "chưa chạy thử". → AC7

## Rủi ro cần test phủ

1. Một số của 0.2.1 đổi trên fixture thật (thêm meta vào fixture không được đổi số cũ).
2. Lời gọi ghép nhầm subagent: subagent lồng nhau đọc trước transcript chứa lời gọi của nó.
3. Meta thù địch: symlink, FIFO, quá 64 KiB, JSON hỏng, không phải object, `toolUseId` không phải chuỗi, `isBuiltIn` là chuỗi.
4. Hàng trăm subagent: vẫn dưới giới hạn thời gian; đo hết giờ thì bản ghi vẫn đi.
5. Chữ rò vào payload qua khoá map (tên agent, model bí danh).

## Cần làm rõ

Quyết định nhỏ trong phạm vi brief, không chờ duyệt (brief: spec chỉ nhắc lại mục 3 thì làm tiếp):

1. "Có `model` trong input" nghĩa là khoá `model` có giá trị chuỗi khác rỗng; `null` hay `""` tính là không nêu. Lý do: Claude Code chỉ nhận chuỗi.
2. `unnamed_custom` chỉ tính khi meta ghi `isBuiltIn` đúng là `false`; thiếu hay sai kiểu thì không tính. Lý do: không đoán thay dữ liệu.
3. Fixture thật được thêm một `agent-<id>.meta.json` hình thật, chữ giả, `toolUseId` của lời gọi Agent có `model: haiku` trong transcript chính, `model` bí danh `haiku`.
