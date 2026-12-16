---
issue: 35
spec: kb/specs/2026-12-16-sc-session-habits.md
description: "sapp-session 0.3.0: đo cách phiên dùng subagent và số file đọc mỗi lượt (chỉ con số và tên model)"
type: task
focus: P1
---

# sapp-session 0.3.0: cách phiên dùng subagent và số file đọc mỗi lượt

*Ghi lại bằng lời người đặt — 2026-12-16.*

Chủ, 16/12/2026, coordinator chuyển nguyên văn:

> "ok, làm thêm số đo mới, vẫn kiểm tra trên org 1 trước"

Brief của coordinator: "sapp-session 0.3.0: how a session uses subagents and how many files it reads per turn".

Type: task · Focus: P1

## What

Bản ghi `sapp.session_context` mang thêm hai thuộc tính lồng nhau: `agents` (theo model thật của subagent: số lần gọi, gọi có hay không nêu model, phần không nêu model là agent tự định nghĩa, có hay không gọi Skill) và `reads` (số file khác nhau nhiều nhất đọc trong một lượt, tổng theo lượt, tổng cả phiên, chỉ phiên chính). Chỉ con số và tên model rời máy. Mọi thuộc tính của 0.2.1 giữ nguyên. Phiên bản 0.3.0; README và ghi chú APL tả các trường và giới hạn của chúng.

## Why

Skill trả lời "vì sao tài khoản này hết hạn mức" cần chỉ ra thói quen: subagent để trên model đắt, subagent không theo skill nào, một lượt đọc quá nhiều file. Coordinator thử trên org 1 sau khi gộp.

## Check

Các lệnh CI của repo xanh; test kiểm đúng payload đã gửi trên fixture có hình dạng thật (hai lượt đọc cùng một file, subagent dựng sẵn và tự định nghĩa, gọi có và không nêu model, meta có model bí danh, subagent có và không gọi Skill, meta thiếu, subagent lồng nhau).
