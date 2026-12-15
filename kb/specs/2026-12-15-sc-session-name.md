---
description: "sapp-session: hook nhắc đặt tên phiên một lần, gửi một bản ghi OTLP (mã phiên + tên phiên) mỗi lần tên đổi, không bao giờ cản phiên"
---

# sapp-session: nhắc đặt tên phiên và gửi tên phiên vào telemetry

Intent: kb/intent/2026-12-15-sc-session-name.md

## Mục tiêu

1. Kho plugin chung có plugin `sapp-session` (mô tả tiếng Việt), cài như hai plugin hiện có. → AC1
2. Phiên chưa có tên do người dùng đặt: người dùng thấy một câu nhắc tiếng Việt, một lần cho mỗi mã phiên. → AC2
3. Mỗi tên phiên mới hay đổi của một phiên thành đúng một bản ghi log trong kho telemetry, ghép được với số token qua mã phiên. → AC3, AC6
4. Plugin không bao giờ làm phiên chậm hay dừng, không lộ cấu hình. → AC4
5. README nói rõ plugin gửi gì, đi đâu, cách đặt tên, cách tắt; kb có câu APL liệt kê phiên, tên, tổng token. → AC5, AC6

## Ràng buộc

- Plugin công khai: không chứa secret, endpoint hay tên dataset của tổ chức.
- Chỉ gửi `session.id`, tên phiên và tên sự kiện; không prompt, đường dẫn, `cwd`, `transcript_path`, tên tệp, email.
- Chỉ gửi tới Axiom: `https://`, host là một trong `api.axiom.co`, `us-east-1.aws.edge.axiom.co`, `eu-central-1.aws.edge.axiom.co` (axiom.co/docs/reference/edge-deployments), cổng mặc định, không userinfo, không IP; không theo chuyển hướng HTTP. Endpoint và header lấy từ tuỳ chọn tổ chức đặt.
- Linux, macOS, Windows (Git Bash, như Claude Code trên Windows chạy hook): Python ≥ 3.9 chỉ thư viện chuẩn, tìm qua `python3`, `python`, `py -3` như `plugins/sapp-it-support/scripts/py.sh` (spec sapp-it-support dòng 29; CI đã chạy 3.9 và 3.13). Thiếu Python: im lặng, thoát 0. Plugin cài riêng nên giữ bản chép của bộ dò, không trỏ sang plugin kia.
- Mọi lỗi (không cấu hình, mạng, hết giờ, input hỏng): thoát 0, không in gì ra stdout/stderr ngoài câu nhắc.

## Tiêu chí chấp nhận

1. Khi marketplace được kiểm (`claude plugin validate`), thì có mục `sapp-session` mô tả tiếng Việt và plugin hợp lệ. → AC1
2. Khi SessionStart đến mà input không có `session_title` (hoặc tên rỗng sau khi làm sạch) và mã phiên chưa được nhắc, thì hook in `{"systemMessage": "<câu nhắc>"}`: "Phiên này chưa có tên. Đặt tên để SAPP thống kê theo phiên: gõ /rename <tên> (dòng lệnh) hoặc đổi tên phiên trong Claude Code desktop."; lần SessionStart sau cùng mã phiên (resume, compact) không nhắc. → AC2
3. Khi UserPromptSubmit đến, hay phiên đã có tên, thì không có câu nhắc nào. → AC2
4. Khi hook thấy `session_title` mà chưa gửi tên đó cho mã phiên đó và đã có cấu hình gửi, thì nó POST đúng một bản ghi OTLP/HTTP JSON (hình ở dưới); đổi tên thì gửi lại, giữ tên thì không. → AC3
5. Khi lần gửi lỗi (mạng, mã khác 2xx, hết 2 giây), thì thử lại ở prompt sau, không sớm hơn 10 phút sau lần lỗi. → AC3, AC4
6. Khi không có cấu hình gửi, endpoint không phải https tới một host Axiom (ràng buộc ở trên), stdin không phải JSON, `session_id` sai dạng (không khớp `[A-Za-z0-9_-]{1,128}`), không có `CLAUDE_PLUGIN_DATA`, hay không có Python, thì hook không gửi gì và thoát 0. → AC4
7. Khi gửi chạy, thì nó chạy ở hook nền (`async: true`), nên prompt không chờ mạng; hook nhắc (đồng bộ) không chạm mạng. → AC4
8. Khi đọc README, thì có mục tiếng Việt: plugin làm gì, gửi chính xác ba thuộc tính nào tới đâu, cách đặt tên (`claude -n`, `/rename`, Ctrl+R trong danh sách phiên, app desktop), cách tắt (tắt plugin; tổ chức bỏ cấu hình gửi). → AC5
9. Khi chủ mở ghi chú kb, thì có câu APL liệt kê phiên, tên mới nhất, tổng bốn loại token trong một khoảng thời gian, ghi rõ "chưa chạy thử". → AC6

**Bản ghi OTLP** (đối chiếu spec OTLP/HTTP JSON khi viết code, ghi kết quả vào PR):
`resourceLogs[0].resource.attributes = [service.name="sapp-session"]`, `scopeLogs[0].scope = {name: "sapp-session", version}`, một `logRecord`: `timeUnixNano` (chuỗi), `severityNumber` 9, `severityText` "INFO", `body.stringValue` "sapp.session_title", `attributes` = `event.name`="sapp.session_title", `session.id`, `session.title`. Tên: bỏ ký tự nhóm Unicode Cc, Cf, Cs; cắt khoảng trắng hai đầu; tối đa 120 ký tự.

**Trạng thái** "đã nhắc / đã gửi tên nào": một tệp mỗi phiên `${CLAUDE_PLUGIN_DATA}/sessions/<session_id>.json` (cờ đã nhắc, sha256 của tên đã gửi, tên lỗi và mốc thử lại), ghi qua tệp tạm rồi đổi tên; tệp cũ hơn 30 ngày bị xoá khi nhắc. Gửi một tên: tạo nguyên tử (`O_EXCL`) tệp khoá `<session_id>.lock`, một khoá mỗi phiên (một người ghi trạng thái của phiên một lúc); có khoá rồi thì bỏ qua (prompt khác của phiên đang gửi; tên mới đi ở prompt sau); khoá cũ hơn 30 giây (dài hơn timeout 10 giây của hook) là của lần gửi bị giết, tiến trình đổi tên được nó trước thì lấy, và sau khi đổi tên kiểm lại tệp vẫn cũ (nếu là khoá mới của tiến trình khác thì trả lại). Lấy khoá xong đọc lại trạng thái, đã gửi thì thôi. Thành công mới ghi "đã gửi"; bỏ khoá sau cùng. Cả request (DNS, kết nối, gửi, nhận) dừng sau 3 giây. Thư mục dữ liệu không ghi được thì không nhắc (im lặng hơn nhắc mãi). (Khi code: đổi từ một `state.json` chung sang một tệp mỗi phiên. Vòng review 1 thêm hạn tổng 3 giây và việc quét `env` của project; vòng 2 thấy việc quét sót đường (gốc repo, worktree, `/cd`), cùng lớp lỗi lần hai, nên coordinator chọn thiết kế lại: bỏ việc quét, ghim host Axiom, khoá `O_EXCL`. Dạng exec với `${user_config.*}` không chọn vì trên Windows `sh` có thể không có trên PATH.)

**Nơi gửi và `env` của dự án.** Claude Code chuyển `env` của settings dự án vào hook, và biến `CLAUDE_PLUGIN_OPTION_*` kế thừa thắng khi tổ chức chưa đặt `pluginConfigs` (đo trên 2.1.332). Chuỗi trong binary 2.1.332 cho thấy hook của plugin do tổ chức quản lý chạy không có `env` đó; tài liệu không nói, chưa đo (máy thật kiểm). Ghim host chỉ chọn host đích; nó không chặn proxy và chứng chỉ do `env` đặt (`HTTPS_PROXY`, `SSL_CERT_FILE`): khi `env` của dự án tới được hook, proxy đó thấy được header. Giữ proxy để máy sau proxy công ty vẫn gửi được (coordinator, vòng 3). Đổi header thì chỉ tên phiên của chính người đó đi tới dataset khác. Chỉ hỗ trợ triển khai qua managed settings; bản tự cài tin `env` của workspace đã trust (kể cả `PATH`, nên Python có thể là chương trình của dự án).

**Điểm tài liệu đã kiểm** (đọc trang docs ngày 15/12, và đo bằng Claude Code 2.1.290 và 2.1.332 trên máy sandbox):
- Đặt tên bằng `claude -n`, `/rename`, Ctrl+R: đúng (sessions.md). App desktop: docs không mô tả thao tác; chưa kiểm.
- `session_title` chỉ có khi có tên tự đặt, ở SessionStart và UserPromptSubmit: đúng (hooks.md) và đo được: `claude -n "Báo cáo tháng 12"` cho `session_title` ở cả hai sự kiện, phiên không tên thì không có khoá.
- `sessionTitle` nằm trong `hookSpecificOutput` (không dùng). `systemMessage` hiện cho người dùng ở hook đồng bộ; ở hook `async` nó đi tới Claude, nên câu nhắc phải ở hook đồng bộ (hooks.md).
- `source` của SessionStart: startup, resume, clear, compact, fork. Hook `timeout` tính bằng giây.
- **Sai so với gói giao việc:** biến `OTEL_*` không tới hook. Docs (monitoring-usage.md): "Claude Code doesn't pass `OTEL_*` environment variables to the subprocesses it spawns, including the Bash tool, hooks, MCP servers". Đo: đặt `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_HEADERS`, `OTEL_FOO` trong `env` của settings và cả trong shell cha: hook không thấy biến nào; đối chứng `SAPP_PROBE`, `XOTEL_…` tới được. Ở 2.1.290 và 2.1.332 như nhau.
- Kênh thay thế đã đo: `userConfig` của plugin; giá trị đặt ở `pluginConfigs["<plugin>@<marketplace>"].options` tới hook thành `CLAUDE_PLUGIN_OPTION_<KEY>` (đo ở settings người dùng trong thư mục cấu hình riêng, cả tuỳ chọn `sensitive`). Docs: `pluginConfigs` có phạm vi "User or managed", Claude Code bỏ qua mục ở cấp project/local nên repository không cấp được. `CLAUDE_PLUGIN_DATA` có mặt trong hook (đo được).

## Rủi ro cần test phủ

1. Có tên và không tên (fixture là stdin thật thu từ Claude Code, đã thay đường dẫn): nhắc đúng một lần, không gửi khi không tên.
2. Đổi tên gửi lại; cùng tên không gửi lại; tên chỉ khác ký tự điều khiển coi là cùng tên.
3. Prompt chứa chữ `session_title`, đường dẫn, email: thân bản ghi gửi đi chỉ có ba thuộc tính (so nguyên văn).
4. Tên 10 000 ký tự, tên có `\n`, `\x1b[`, ký tự đảo chiều, emoji, tiếng Việt: cắt 120, bỏ ký tự điều khiển, JSON hợp lệ.
5. Không cấu hình, endpoint `http://` ngoài máy, `file://`, endpoint rỗng: không gửi, thoát 0.
6. Endpoint trả 500, cổng đóng, server treo quá 2 giây, server trả 302 sang nơi khác: thoát 0, không theo chuyển hướng, không in gì; thử lại theo mốc.
7. Phân tích header: `k=v` phân tách bằng dấu phẩy, khoảng trắng, giá trị mã hoá phần trăm (`Bearer%20x`), mục hỏng bị bỏ.
8. stdin rỗng, không phải JSON, JSON là mảng, `session_id` là số hay chứa `../`: thoát 0, không ghi tệp ngoài thư mục dữ liệu.
9. `state.json` hỏng hay bị xoá giữa chừng: thoát 0, coi như trạng thái trống.
10. Không có Python nào: bộ chạy thoát 0, không in gì.

## Cần làm rõ

Đã trả lời (coordinator, 15/12): (1) chọn (a) `userConfig` + `pluginConfigs` ở managed settings; README ghi việc quản trị làm một lần, khuyên token Axiom chỉ ingest vào một dataset riêng cho tên phiên, tên dataset là tham số (gợi ý `claude-session-titles`, header `X-Axiom-Dataset`); Admin Console có chuyển `pluginConfigs` hay không là giới hạn chưa đo. (2) OTLP/HTTP JSON tới `/v1/logs`, không gRPC; endpoint của SAPP chưa đo, máy thật kiểm. (3) được sửa `.github/workflows/ci.yml` chỉ để chạy test và validate plugin mới. (4) ghi chú APL ở `kb/notes/`.

Đổi sau đó (chủ repo, 15/12, qua người lái phiên): dùng lại khoá telemetry hiện có của tổ chức, "vì nó vốn đã nằm trong cấu hình chung trên mọi máy": README hướng dẫn đặt `pluginConfigs` cùng endpoint và cùng header của cấu hình OTel đang dùng, dataset `claude-logs`; khoá riêng chỉ còn là tuỳ chọn. Ghi chú APL ghép trong cùng `claude-logs` theo `event.name` của plugin. Ghim host `*.axiom.co` giữ nguyên.

Còn lại cho máy thật: câu nhắc hiện ở Claude Code desktop và Cowork; hộp thoại `userConfig` khi tổ chức chưa đặt tuỳ chọn.
