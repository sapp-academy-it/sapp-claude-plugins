---
description: "Câu APL liệt kê phiên Claude Code kèm tên phiên (sapp-session) và tổng token mỗi phiên trong một khoảng thời gian, trong dataset claude-logs; chưa chạy thử"
---

# Truy vấn Axiom: phiên, tên phiên, token mỗi phiên

Spec: kb/specs/2026-12-15-sc-session-name.md

**Chưa chạy thử**: người viết không có quyền vào Axiom. Lần chạy đầu cần kiểm tên trường thật (cách Axiom phẳng hoá thuộc tính
OTLP có dấu chấm).

Dữ liệu, cùng một dataset `claude-logs` (chủ repo 15/12: plugin dùng lại khoá và header OTel của tổ chức):

- Token: bản ghi `api_request` của Claude Code (`attributes.event.name` = `api_request`), trường `attributes.session.id`,
  `attributes.input_tokens`, `attributes.output_tokens`, `attributes.cache_read_tokens`, `attributes.cache_creation_tokens`.
- Tên phiên: bản ghi của sapp-session (`attributes.event.name` = `sapp.session_title`, `service.name` = `sapp-session`), trường
  `attributes.session.id`, `attributes.session.title`. Một phiên đổi tên (hay gửi lại sau lỗi) có nhiều bản ghi: lấy tên mới nhất.

Đổi hai mốc thời gian (UTC) cho khoảng cần xem. Tên có thể được đặt trước khoảng đó, nên phần tên đọc lùi thêm 30 ngày.

```kusto
let t0 = datetime(2026-12-01T00:00:00Z);
let t1 = datetime(2027-01-01T00:00:00Z);
let titles = ['claude-logs']
| where _time between ((t0 - 30d) .. t1)
| where ['attributes.event.name'] == "sapp.session_title"
| extend session_id = tostring(['attributes.session.id']), title = tostring(['attributes.session.title'])
| summarize arg_max(_time, title) by session_id
| project session_id, title;
['claude-logs']
| where _time between (t0 .. t1)
| where ['attributes.event.name'] == "api_request"
| extend session_id = tostring(['attributes.session.id'])
| summarize first_seen = min(_time), last_seen = max(_time), requests = count(),
    input_tokens = sum(tolong(['attributes.input_tokens'])),
    output_tokens = sum(tolong(['attributes.output_tokens'])),
    cache_read_tokens = sum(tolong(['attributes.cache_read_tokens'])),
    cache_creation_tokens = sum(tolong(['attributes.cache_creation_tokens'])) by session_id
| extend total_tokens = input_tokens + output_tokens + cache_read_tokens + cache_creation_tokens
| join kind=leftouter (titles) on session_id
| project session_id, title, first_seen, last_seen, requests, input_tokens, output_tokens, cache_read_tokens,
    cache_creation_tokens, total_tokens
| order by total_tokens desc
```

Phiên không có tên thì cột `title` trống. Tổng số phiên và số phiên có tên: thêm vào cuối
`| summarize sessions = count(), titled = countif(isnotempty(title)), tokens = sum(total_tokens)`.

Người dùng của phiên: thêm `user_email = take_any(tostring(['attributes.user.email']))` vào `summarize` của phần `api_request`
(Claude Code gắn `user.email` lên mọi bản ghi khi người dùng đăng nhập bằng tài khoản tổ chức; sapp-session không gửi email).

## Số liệu ngữ cảnh (`sapp.session_context`) từ sapp-session 0.2.1

Spec: kb/specs/2026-12-16-sc-session-nested.md

**Chưa chạy thử.** Từ 0.2.1 bản ghi `sapp.session_context` mang hai thuộc tính lồng nhau (OTLP `kvlistValue`): `ctx`
(`<loại>` → `chars`, `tokens`, đủ 11 loại) và `models` (`<mã mô hình>` → `requests`, `output_tokens`; vắng khi phiên chưa có yêu
cầu nào). Việc Axiom xếp `kvlistValue` vào map field `attributes.ctx` / `attributes.models` chưa được chứng minh: coordinator thử
trên dataset thật với org 1 sau khi gộp.

Token ước tính của kết quả Read, theo phiên (chưa chạy thử):

```kusto
['claude-logs']
| where ['attributes.event.name'] == "sapp.session_context"
| extend session_id = tostring(['attributes.session.id']), read_tokens = tolong(['attributes.ctx']['tool_read']['tokens'])
| summarize arg_max(tolong(['attributes.seq']), read_tokens) by session_id
```

Token đầu ra của một mô hình, theo phiên (chưa chạy thử):

```kusto
['claude-logs']
| where ['attributes.event.name'] == "sapp.session_context"
| extend session_id = tostring(['attributes.session.id']),
    opus_output = tolong(['attributes.models']['claude-opus-5-5']['output_tokens'])
| summarize arg_max(tolong(['attributes.seq']), opus_output) by session_id
```

Bản ghi từ 0.2.0 giữ các field phẳng cũ (`attributes.ctx.<loại>.chars|tokens`, `attributes.model.<mã mô hình>.requests|output_tokens`),
nên một truy vấn trải qua cả hai giai đoạn phải đọc cả hai dạng; `scope.version` (0.2.1 trở đi đúng bằng phiên bản plugin) tách
hai giai đoạn.

## Subagent và số tệp đọc mỗi lượt (`agents`, `reads`) từ sapp-session 0.3.0

Spec: kb/specs/2026-12-16-sc-session-habits.md

**Chưa chạy thử.** Từ 0.3.0 bản ghi `sapp.session_context` có thêm hai thuộc tính lồng nhau:

- `agents` (`<mã mô hình thật>` → `calls`, `named`, `unnamed`, `unnamed_custom`, `skill`, `no_skill`): mỗi subagent là một lần gọi.
  `unnamed` nghĩa là lời gọi không nêu mô hình; một agent tự định nghĩa có thể đã chốt mô hình trong tệp định nghĩa, việc đó không
  thấy được. `no_skill` nghĩa là subagent không gọi công cụ Skill lần nào; skill nạp sẵn bởi tệp định nghĩa của agent thì không
  thấy. Lời gọi hay tệp meta không tìm thấy hoặc không đọc được thì chỉ tính vào `calls`, nên `named + unnamed <= calls`;
  `skill + no_skill = calls`. Vắng khi phiên không có subagent nào đã gọi API.
- `reads` (`turn_max`, `total`, `session`): số tệp khác nhau đọc bằng Read, chỉ phiên chính. Đây là mức tối thiểu: tệp đọc qua
  Bash không được đếm. Luôn có; phiên không đọc gì thì cả ba là 0.

Việc hai map vào Axiom chưa được chứng minh: coordinator thử trên org 1 sau khi gộp.

Số subagent chạy Opus mà lời gọi không nêu mô hình, theo phiên (chưa chạy thử):

```kusto
['claude-logs']
| where ['attributes.event.name'] == "sapp.session_context"
| extend session_id = tostring(['attributes.session.id']),
    opus_unnamed = tolong(['attributes.agents']['claude-opus-5-5']['unnamed'])
| summarize arg_max(tolong(['attributes.seq']), opus_unnamed) by session_id
| where opus_unnamed > 0
```

Phiên có một lượt đọc nhiều tệp nhất (chưa chạy thử):

```kusto
['claude-logs']
| where ['attributes.event.name'] == "sapp.session_context"
| extend session_id = tostring(['attributes.session.id']),
    turn_max = tolong(['attributes.reads']['turn_max']), read_session = tolong(['attributes.reads']['session'])
| summarize arg_max(tolong(['attributes.seq']), turn_max, read_session) by session_id
| order by turn_max desc
```

Bản ghi trước 0.3.0 không có `agents` và `reads`: lọc theo `scope.version`.
