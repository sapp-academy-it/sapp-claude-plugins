---
issue: 32
spec: kb/specs/2026-12-16-sc-session-nested.md
description: "sapp-session 0.2.1: gửi số liệu ngữ cảnh dạng lồng nhau (ctx, models) để rơi vào map field của Axiom"
type: task
focus: P1
---

# sapp-session 0.2.1: gửi số liệu ngữ cảnh dạng lồng nhau, để vào map field của Axiom

*Ghi lại bằng lời người đặt — 2026-12-16.*

Chủ, 16/12/2026, coordinator chuyển nguyên văn:

> "Ok, thử đi" (dùng map field của Axiom cho các con số này)

> "Làm sao test đc trên org 1 trc, khi nào pass mới làm org 2?"

Brief của coordinator: "sapp-session 0.2.1: send the context numbers nested, so they land in Axiom map fields".

Type: task · Focus: P1

## What

Bản ghi `sapp.session_context` mang một thuộc tính `ctx` (OTLP `kvlistValue`: `<source>` → `chars`, `tokens`) và một thuộc tính `models` (`<model id>` → `requests`, `output_tokens`) thay cho các khoá phẳng `ctx.<source>.*` và `model.<model id>.*`. Các thuộc tính khác giữ nguyên tên, kiểu, giá trị. `scope.version` bằng phiên bản trong `plugin.json` (0.2.1), có test bắt khi hai số lệch nhau. README và ghi chú APL tả hình dạng mới.

## Why

Dataset `claude-logs` đã chạm trần 256 field: Axiom giữ event nhưng lặng lẽ bỏ field mới. Khoá phẳng theo model tăng không giới hạn nên số của các model khác, cùng `seq`, `cache_breaks`, `unknown_lines`, `truncated`, bị mất. Chủ đã tạo map field `attributes.ctx`; khoá phẳng có dấu chấm không vào map. `attributes.model` đã là field chuỗi của Claude Code nên số theo model không được nằm dưới `model`. `scope.version` vẫn ghi `0.1.0`. Việc `kvlistValue` của OTLP có vào map field thật hay không chưa được chứng minh: coordinator thử trên dataset thật với org 1 sau khi gộp.

## Check

Các lệnh CI của repo xanh; test kiểm đúng payload đã gửi trên fixture transcript thật, có ít nhất hai model trong một phiên, một model có dấu chấm trong id.
