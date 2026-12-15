# sapp-claude-plugins

Kho plugin Claude Code của SAPP Academy. Kho này là một marketplace tên `sapp`, có ba plugin: `sapp-mod` (giao diện), `sapp-it-support` (hỗ trợ Git và GitHub) và `sapp-session` (đặt tên phiên, đo token theo phiên).

Tạo bởi SAPP IT Department, © 2026.

## sapp-mod

`sapp-mod` là bộ giao diện (theme) SAPP cho Claude Code, dưới dạng mod (plugin có `hooks/register.js`). Có bốn giao diện, mỗi giao diện có màu sáng và tối theo cửa sổ:

| Mã | Tên |
| :-- | :-- |
| `acca-classroom` | Lớp học ACCA (mặc định) |
| `marketing-room` | Phòng Marketing |
| `it-room` | Phòng IT |
| `sapp-dots` | Chấm vàng SAPP |

![Ảnh xem trước: mỗi giao diện một ô, có ghi tên](plugins/sapp-mod/preview.png)

Ảnh trên là khung hình tĩnh của từng giao diện (chưa có chuyển động).

**Chữ khi Claude đang xử lý** (mặc định "SAPP đang xử lý…") đổi được bằng `/sapp-spinner`, theo phạm vi: phiên này (mặc định), `local` (dự án này, riêng bạn; dự án là thư mục gốc của kho git, nếu không có thì thư mục phiên bắt đầu) hoặc `user` (mọi dự án của bạn); phạm vi hẹp hơn thắng. `off` trả về chữ của Claude Code, `reset` xoá giá trị ở phạm vi đó.

**Giao diện mặc định là tắt:** cài xong, Claude Code giữ giao diện của nó cho tới khi bạn bật bằng `/sapp-theme on`. Dòng credit luôn có, không phụ thuộc giao diện; chữ khi Claude đang xử lý cũng tách riêng, đổi bằng `/sapp-spinner`.

Nơi hiện:

- **Tab Code của Claude Desktop và trên mobile:** giao diện đầy đủ (nền và màu), cộng dòng credit "Tạo bởi SAPP IT Department, © 2026" và chữ "SAPP đang xử lý…" khi Claude làm việc.
- **Terminal:** chỉ có dòng credit và chữ "SAPP đang xử lý…"; nền và màu không hiện.

Cần Claude Code từ **2.1.330** trở lên.

### Lệnh

```text
/sapp-theme                 # liệt kê các giao diện, cho biết đang bật hay tắt
/sapp-theme on              # bật giao diện (giao diện đã chọn gần nhất, mặc định Lớp học ACCA)
/sapp-theme it-room         # bật và đổi theo mã, theo số trong danh sách hoặc theo tên
/sapp-theme off             # tắt giao diện SAPP (dòng credit vẫn giữ; chữ khi xử lý đổi riêng bằng /sapp-spinner)
/sapp-spinner Đang làm      # đổi chữ khi Claude đang xử lý, chỉ cho phiên này
/sapp-spinner --scope user Đang làm   # --scope local (dự án này) hoặc user (mọi dự án); thêm off hoặc reset
/sapp-help                  # trang trợ giúp SAPP và hướng dẫn "Dùng Claude hiệu quả"
```

Lựa chọn giao diện, kể cả việc bật hoặc tắt, được lưu và dùng lại ở các phiên sau. `/sapp-help` không tốn lượt nào của Claude.

## sapp-it-support

`sapp-it-support` giúp mọi nhân viên SAPP làm việc với Git và GitHub mà không cần học Git: chỉ cần nói với Claude.

Cho nhân viên:

- **Agent `it-support`** làm hết phần Git bằng lời thường, mỗi lần gọi một lệnh `git` hay `gh` viết thẳng (không nối lệnh, không `cd`; script trợ giúp tự tạo thư mục tạm trong `.git`): "lưu việc giúp tôi", "gửi lên", "kiểm tra và merge", "tôi muốn làm việc khác trong lúc chờ IT", "cập nhật với nhánh chính", "kiểm tra lỗi". PR thường được merge sau khi các bước kiểm tự động qua. PR chạm phần cấu hình (`.claude`, `hooks`, `.github`, cài đặt, quyền) được gắn nhãn `can-it-duyet`, IT được gọi tên trong PR, và agent không bao giờ tự merge PR đó.
- **Skill `sapp-github-guide`**: luật đóng góp tối thiểu, luật an toàn dữ liệu (không lưu mật khẩu, dữ liệu khách hàng, dữ liệu cá nhân; không chép email hay số điện thoại khách từ HubSpot ra file), Git giải thích đơn giản, tổ chức GitHub `sapp-academy-ai` của các repo phòng ban, và tin nhắn mẫu xin IT thêm vào tổ chức.

Hook của plugin xét lệnh trước khi Claude chạy. Đây là rào duy nhất: repo phòng ban chỉ mang file dấu `.vibemaestro/it-support.json`, không mang hook hay guard riêng.

| | Ở đâu | Chặn gì |
| :--- | :--- | :--- |
| Lưu file nguy hiểm | mọi repo | `git add`, `git commit` đưa vào bản lưu một file trông như mật khẩu, khoá hay token (`.env`, khoá riêng, `ghp_…`, `github_pat_…`, `sk-…`, `AKIA…`, `xox?-…`) hay file lớn hơn 50 MB |
| Merge và đẩy nguy hiểm | chỉ repo IT đã cài (có file `.vibemaestro/it-support.json`), và mọi lệnh của agent `it-support` | merge PR chạm vùng cần IT duyệt khi chưa có người duyệt IT Approve trên bản mới nhất; mọi lệnh đẩy trừ `git push -u origin <nhánh làm việc>` (không lên nhánh chính, không đẩy ép, không xoá nhánh, không đẩy hàng loạt; nhánh đang theo dõi nhánh khác tên phải viết `<nhánh>:<nhánh>`); đổi cài đặt Git ngoài vài khoá; sửa thẳng thư mục `.git` của repo (trừ thư mục tạm của agent); ghi lên GitHub bằng `curl`, `wget`, hay `gh api` ngoài bốn lệnh REST của agent (tạo PR, bình luận, gắn nhãn, merge xét như `gh pr merge`) trên đúng repo `origin`; lệnh gián tiếp nhắc git hay gh mà hook không đọc rõ được |
| Cấu hình IT của repo | chỉ repo IT đã cài, với mọi phiên (phiên chính và agent) | sửa, chuyển hay xoá `.claude/` và `.vibemaestro/` ở gốc repo, bằng Edit/Write hay bằng bất kỳ lệnh không chỉ đọc nào nêu tên chúng (kể cả qua `..`, symlink, hoa thường) |

Hook **không bao giờ** chặn:

- việc thường (chạy `npm`, script Python, xem hay sửa file ngoài `.git`, `.claude/`, `.vibemaestro/` của repo): ở repo chưa cài thì lệnh không nhắc `git`, `gh`, `curl`, `wget` hay lệnh web đi qua ngay; ở repo đã cài thì hook đọc mọi lệnh nhưng chỉ chặn đúng các việc trong bảng trên;
- đường dẫn ngoài repo: thư mục nhà, `~/.claude`, thư mục cài plugin, `$CLAUDE_CONFIG_DIR` là máy của nhân viên, hook không xét với phiên của nhân viên (agent `it-support` thì vẫn không được ghi vào file cấu hình Git, thư mục `.git` nào hay thư mục cài plugin: một dòng ở đó chạy được chương trình hay tắt được rào);
- khi chính hook gặp lỗi: máy không có Python 3.9 trở lên, không có `sh`, hook quá thời gian hay hỏng. Lệnh vẫn chạy, máy không bị khoá. Không còn lớp chặn nào chặn cả khi lỗi.

Giới hạn:

- Nút Merge trên trang GitHub không bị chặn: tổ chức của các repo phòng ban dùng gói Free, không có luật bảo vệ nhánh.
- Chat trên claude.ai không có hook: các chặn trên chỉ có trong Claude Code.
- Hook đọc chữ của lệnh. Một chương trình Claude tự viết rồi chạy (một file script là đủ) vẫn dùng được token GitHub trên máy và sửa được file; ở repo chưa cài, lệnh không nhắc git, gh, curl, wget (ví dụ qua biến hay ký tự đại diện) đi qua; ở repo đã cài, lệnh hook không đọc rõ mà không nêu git, gh, `.claude` hay `.vibemaestro` cũng đi qua, để việc thường không bị chặn.
- Ở repo đã cài, một lệnh không chỉ đọc (`cp`, `mv`, `sed`, cả `git log -- .claude`) nêu tên `.claude/` hay `.vibemaestro/` của repo bị chặn kể cả khi chỉ chép ra hay chỉ xem: đọc bằng `cat`.
- Phần giữ `.claude/` và `.vibemaestro/` chặn nhầm lẫn, không chặn người cố ý: chương trình tự tính đường dẫn (`find … -delete`, `xargs rm`, `tar -x`, `unzip`, `rsync`, `git apply`, `git rm -r .`), symlink tạo rồi dùng ngay trong cùng lệnh, hay lệnh hook không đọc rõ vẫn đổi được chúng. Lưới sau: PR chạm các thư mục đó luôn phải chờ IT duyệt.
- Phần chặn merge và đẩy theo dấu `.vibemaestro/it-support.json` trong thư mục đang làm: xoá dấu, chuyển sang nhánh không có dấu, hay đẩy từ một bản clone khác không có dấu thì phần này không chạy.
- Trong repo IT đã cài, một lệnh có nhắc git mà nối với script Python có chữ như `token`, `http`, `request` bị coi là không rõ: chạy script riêng, không nối với lệnh git.
- Trên Windows, hook xét tool Bash (chạy qua Git Bash), không xét tool PowerShell riêng.
- Trong repo IT đã cài, lệnh lưu viết kiểu `git commit -m "$(…)"` (hay `gh pr create --body "$(…)"`) bị coi là không rõ: nói "nhờ it-support lưu việc". Một chương trình lạ chạy git hộ (`npx -c 'git …'`, `setsid git …`, `fd -x git …`, `less +'!git …'`) cũng bị coi là không rõ. Một thư mục hook không biết chắc (`cd $D`) giữ trạng thái của thư mục trước đó.
- Ở repo chưa cài, lệnh không có chữ git, gh, curl hay wget đi qua bộ lọc đầu (`$G push origin main`, `rg --pre ./x.sh foo`); `http PUT …` của httpie tới GitHub không bị chặn: review trên GitHub là lưới sau.
- `git merge main` (hay `origin/main`) trên nhánh làm việc được phép: nó chỉ đổi nhánh làm việc trên máy, không đụng nhánh chính.
- `gh … -R <repo>` gọi từ một thư mục khác không được xét như repo đó.
- Một symlink tạo ra rồi dùng ngay trong cùng một lệnh (ví dụ trong một repo vừa clone) không được hook lần theo: ghi qua nó vào `.git` hay vào `.claude/` của repo không bị thấy. Vì vậy script trợ giúp chỉ được tin khi lệnh gọi nó đứng một mình, không có biến môi trường (`BASH_ENV=…`, `PYTHONPATH=…`) hay lệnh bọc (`env`, `nohup`) phía trước.
- Phần chặn lưu secret xét file trên máy; nội dung đến từ commit hay bản vá khác (`git am`, `cherry-pick`, `merge`) không được quét.

Hợp đồng giữa plugin và bộ cài của IT (file dấu, vùng cần IT duyệt): [`plugins/sapp-it-support/references/contract.md`](plugins/sapp-it-support/references/contract.md).

## sapp-session

`sapp-session` giúp tổ chức xem danh sách các phiên làm việc với Claude Code, mỗi phiên có tên do người dùng đặt và số token của phiên đó.

**Người dùng thấy gì.** Khi một phiên bắt đầu mà chưa có tên, Claude Code hiện một câu nhắc, mỗi phiên một lần (không nhắc ở mỗi câu hỏi; phiên đã có tên thì không thấy gì):

> Phiên này chưa có tên. Đặt tên để SAPP thống kê theo phiên: gõ /rename <tên> (dòng lệnh) hoặc đổi tên phiên trong Claude Code desktop.

Cách đặt tên phiên:

- mở phiên mới có sẵn tên: `claude -n "Báo cáo tháng 12"`;
- trong phiên: `/rename Báo cáo tháng 12`;
- trong danh sách phiên (`claude --resume`): chọn phiên rồi bấm Ctrl+R;
- trong Claude Code desktop: đổi tên phiên ở danh sách phiên.

Tên tự sinh của Claude Code không được tính; chỉ tên bạn đặt.

**Plugin gửi gì, đi đâu.** Khi phiên có tên mới (đặt lần đầu hay đổi tên), plugin gửi **một** bản ghi log OTLP/HTTP JSON tới endpoint quản trị tổ chức đặt, với đúng ba thuộc tính:

| Thuộc tính | Giá trị |
| :--- | :--- |
| `event.name` | `sapp.session_title` |
| `session.id` | mã phiên của Claude Code (cùng mã có trên mọi bản ghi telemetry của phiên) |
| `session.title` | tên phiên: bỏ ký tự điều khiển, tối đa 120 ký tự |

Không gửi gì khác: không nội dung câu hỏi, không đường dẫn, tên tệp, thư mục hay email. Kho telemetry ghép tên với người dùng và số token qua `session.id`. Giữ nguyên tên thì không gửi lại. Gửi chạy nền nên câu hỏi không phải chờ mạng; mỗi lần gửi dừng sau tối đa 3 giây; lỗi mạng hay endpoint lỗi thì im lặng, thử lại sau ít nhất 10 phút ở câu hỏi kế tiếp. Plugin không chứa secret nào: endpoint và header do tổ chức đặt.

**Chỉ gửi tới Axiom.** Plugin chỉ gửi tới `https://` với một trong các host API của Axiom theo tài liệu Axiom (axiom.co/docs/reference/edge-deployments): `api.axiom.co`, `us-east-1.aws.edge.axiom.co`, `eu-central-1.aws.edge.axiom.co`; cổng mặc định, không có tên người dùng trong URL, không theo chuyển hướng. Endpoint nào khác thì không gửi gì, im lặng. Plugin vẫn đi qua proxy và tin chứng chỉ mà môi trường đặt (`HTTPS_PROXY`, `SSL_CERT_FILE`…), để máy sau proxy công ty vẫn gửi được: ghim host không chặn được một proxy do môi trường đặt, proxy đó thấy được header (có khoá ingest).

**Quản trị làm một lần.** Claude Code không chuyển các biến `OTEL_*` cho hook, nên plugin không đọc được cấu hình OpenTelemetry. Quản trị đặt hai tuỳ chọn của plugin trong managed settings (cùng chỗ với đoạn ở mục "Cài cho cả tổ chức"), chép **cùng endpoint và cùng header** của cấu hình OTel đang dùng; bản ghi tên phiên vào cùng dataset `claude-logs` với bản ghi token:

```json
{
  "enabledPlugins": { "sapp-session@sapp": true },
  "pluginConfigs": {
    "sapp-session@sapp": {
      "options": {
        "logs_endpoint": "https://<host>/v1/logs",
        "logs_headers": "<giá trị OTEL_EXPORTER_OTLP_HEADERS đang dùng, có X-Axiom-Dataset=claude-logs>"
      }
    }
  }
}
```

- `logs_endpoint`: URL đầy đủ tới đường logs `/v1/logs` của Axiom, dạng `https://<host>/v1/logs` với `<host>` là `api.axiom.co` hoặc host edge của vùng, ví dụ `us-east-1.aws.edge.axiom.co`. Plugin gửi OTLP/HTTP JSON, không gửi gRPC.
- `logs_headers`: cùng dạng `OTEL_EXPORTER_OTLP_HEADERS`: `khoá=giá trị`, cách nhau bằng dấu phẩy, giá trị mã hoá phần trăm (khoảng trắng là `%20`).
- Tuỳ chọn: thay bằng một khoá Axiom riêng chỉ có quyền ingest vào `claude-logs`.
- Chỉ hỗ trợ triển khai qua managed settings như trên. Một bản người dùng tự cài tin `env` của workspace đã trust như mọi hook khác.
- Chưa đặt `logs_endpoint` thì plugin chỉ nhắc đặt tên, không gửi gì và không báo lỗi.
- Sau khi tổ chức đổi cài đặt, phiên đầu tiên có thể mở trước khi plugin được cài lại hoặc nhận cấu hình mới; phiên mở sau đó mới gửi.

**Đọc lý do khi không gửi được.** Plugin im lặng khi không gửi được, nên nó ghi lý do vào tệp trạng thái của từng phiên: `sapp-session-sapp/sessions/<mã phiên>.json` trong thư mục dữ liệu plugin của Claude Code (thường là `~/.claude/plugins/data/`; hook thấy thư mục này qua `CLAUDE_PLUGIN_DATA`). Mã phiên là `session_id` của phiên. Tệp có `reason` (mã lý do), `headers_present` (`true` khi `logs_headers` có ít nhất một header đọc được) và `header_names` (chỉ tên header, viết thường: `authorization`, `x-axiom-dataset`, `x-axiom-org-id`, `x-api-key`; tên khác chỉ hiện là `other`, vì một token dán nhầm vào chỗ tên cũng là một tên). Tệp không bao giờ chứa giá trị header, token hay đường dẫn của endpoint.

| `reason` | Nghĩa là | Cần sửa gì |
| :--- | :--- | :--- |
| `sent` | Đã gửi xong tên hiện tại | Không cần sửa |
| `no_endpoint` | `logs_endpoint` trống | Quản trị đặt `pluginConfigs.<id>.options.logs_endpoint` |
| `endpoint_refused` | Endpoint không phải `https://` tới `api.axiom.co` hay host edge của Axiom (cổng mặc định, không có tên người dùng) | Sửa endpoint về dạng `https://<host>/v1/logs` với host trong danh sách |
| `no_title` | Phiên có khoá tên nhưng tên rỗng sau khi bỏ ký tự điều khiển | Đặt lại tên phiên bằng `/rename <tên>` |
| `http_401`, `http_403` | Axiom từ chối khoá | Nếu `headers_present` là `false`: quản trị kiểm `logs_headers` dưới `pluginConfigs.<id>.options` (còn thiếu hoặc không tới được hook, vì tuỳ chọn này là `sensitive`); nếu `true`: kiểm `header_names` có `authorization` và khoá còn quyền ingest |
| `http_400` | Axiom nhận nhưng từ chối nội dung | Kiểm header `x-axiom-dataset` có trong `header_names` và dataset tồn tại |
| `http_<mã khác>` | Endpoint trả mã đó, kể cả chuyển hướng 3xx (plugin không theo chuyển hướng) | Kiểm endpoint đúng là đường logs của Axiom; mã 5xx là phía Axiom, thử lại sau |
| `network` | Không nối được tới host (DNS, cổng, proxy) | Kiểm mạng và `HTTPS_PROXY` của máy |
| `tls` | Chứng chỉ của host không được tin | Kiểm proxy công ty và chứng chỉ gốc (`SSL_CERT_FILE`) |
| `timeout` | Không có trả lời trong 3 giây | Thử lại sau; nếu lặp lại, kiểm mạng tới host |
| `bad_headers` | `logs_headers` có nội dung nhưng không đọc được header nào | Sửa về dạng `khoá=giá trị`, cách nhau bằng dấu phẩy, giá trị mã hoá phần trăm |

Lỗi gửi được thử lại sau ít nhất 10 phút, ở câu hỏi kế tiếp; các mã không gửi (`no_endpoint`, `endpoint_refused`, `no_title`) chỉ ghi một lần mỗi phiên cho tới khi lý do đổi.

**Tắt.** Người dùng: `/plugin`, chọn `sapp-session`, Disable (khi tổ chức không bắt buộc). Tổ chức: bỏ `pluginConfigs` để dừng gửi mà vẫn nhắc, hoặc đặt `"sapp-session@sapp": false` để tắt hẳn.

Giới hạn:

- Cần Python 3.9 trở lên (`python3`, `python` hay `py -3`). Máy không có Python thì không nhắc và không gửi, phiên vẫn chạy bình thường.
- Đã đo trên Claude Code 2.1.290 và 2.1.332 (dòng lệnh, Linux): hook nhận tên phiên, tuỳ chọn trong `pluginConfigs` tới hook, bản ghi gửi đúng một lần. Chưa đo: Claude Code desktop và Cowork; managed settings đặt qua Admin Console của claude.ai có chuyển `pluginConfigs` tới máy hay không; khi tổ chức chưa đặt tuỳ chọn, Claude Code có hỏi người dùng giá trị khi bật plugin hay không; endpoint Axiom của tổ chức nhận OTLP/HTTP JSON (theo tài liệu Axiom là có).
- Python bản python.org trên macOS có thể thiếu chứng chỉ gốc (`Install Certificates.command`): khi đó gửi lỗi im lặng.
- Thư mục dữ liệu của plugin không ghi được thì plugin không nhắc (thà im lặng còn hơn nhắc mãi).
- Mỗi lần chạy `claude -p` không có tên là một phiên mới, nên cũng có một câu nhắc (nằm trong output của lần chạy đó).
- Một lần gửi dừng giữa chừng (phiên đóng khi đang gửi) được thử lại sau 30 giây; nếu bản ghi thật ra đã tới nơi, kho có thể có hai bản ghi cùng tên cho phiên đó. Endpoint lưu bản ghi nhưng trả lời sau 3 giây cũng bị tính là lỗi: tên được gửi lại mỗi 10 phút, kho có thể có nhiều bản ghi cùng tên (câu truy vấn lấy tên mới nhất nên kết quả không đổi).
- Hook của plugin do tổ chức quản lý chạy không có `env` của settings dự án: điều này đọc từ chuỗi trong Claude Code 2.1.332, tài liệu không nói và chưa đo trên máy thật. Nếu không đúng, `env` của một dự án vẫn đổi được endpoint (chỉ tới host API Axiom khác), header (khi đó tên phiên của chính người dùng đó đi tới một dataset khác), hay proxy và chứng chỉ (khi đó proxy của dự án thấy được header).
- Bản tự cài: `env` của dự án có thể đổi `PATH`, nên Python mà plugin chạy có thể là chương trình của dự án, và chương trình đó nhận header.

## Cài cho một người

Trong Claude Code:

```text
/plugin marketplace add sapp-academy-it/sapp-claude-plugins
/plugin install sapp-mod@sapp
/plugin install sapp-it-support@sapp
```

Cập nhật: `claude plugin update sapp-mod@sapp` (và `sapp-it-support@sapp`), rồi khởi động lại Claude Code.

## Cài cho cả tổ chức

Quản trị viên (gói Team hoặc Enterprise, vai trò Owner) dán đoạn sau vào claude.ai: Organization settings > Claude Code > Managed settings, làm một lần cho tổ chức. Cũng có thể đặt vào tệp managed settings hoặc chính sách MDM (nếu managed settings từ máy chủ đã gửi bất kỳ khóa nào, các khóa plugin trong tệp hoặc MDM bị bỏ qua).

```json
{
  "extraKnownMarketplaces": {
    "sapp": {
      "source": {
        "source": "github",
        "repo": "sapp-academy-it/sapp-claude-plugins",
        "ref": "<SHA đầy đủ 40 ký tự của commit đã duyệt>"
      }
    }
  },
  "enabledPlugins": { "sapp-mod@sapp": true, "sapp-it-support@sapp": true },
  "appendPlugins": ["sapp-mod@sapp"],
  "requiredMinimumVersion": "2.1.330"
}
```

- `ref` ghim marketplace vào một commit đã duyệt. Muốn phát hành bản mới, đổi `ref` sang SHA merge mới. Mỗi bản phát hành đều tăng `version` trong `plugin.json`, vì bản cài được lưu theo số phiên bản.
- `appendPlugins` làm `sapp-mod` thành mod của tổ chức, và phải đi cùng hai khóa `extraKnownMarketplaces` và `enabledPlugins` ở trên.
- `requiredMinimumVersion` là tùy chọn và ảnh hưởng cả tổ chức: mọi máy nhận cài đặt này mà chạy Claude Code cũ hơn 2.1.330 sẽ không mở được Claude Code (không riêng `sapp-mod`). Cập nhật các máy trước rồi mới bật.
- Kiểm trên máy thành viên: `/plugin` hiện `sapp-mod` kèm số phiên bản, và `/sapp-theme` chạy được.
- `"sapp-it-support@sapp": true` trong `enabledPlugins` cài `sapp-it-support` cho mọi thành viên (agent, skill và hook); nó không cần `appendPlugins`. Kiểm trên máy thành viên: `/plugin` hiện `sapp-it-support` kèm số phiên bản.
- Tắt: đổi thành `"sapp-mod@sapp": false` (hay `"sapp-it-support@sapp": false`).

## Khi sapp-mod không hiện

1. Ngay sau lần cài đầu bằng managed settings, mod có thể chưa nạp ở phiên đầu: thoát hẳn Claude Code (với Desktop, thoát cả biểu tượng ở khay hệ thống) rồi mở lại.
2. Chạy `claude plugin ...` bằng Claude Code CLI độc lập mà cũ hơn bản trong Desktop có thể làm `sapp-mod` được quản lý bị rơi ra: cập nhật CLI trước (`claude update`) hoặc quản lý plugin ngay trong Desktop. Nếu đã rơi ra, thoát hẳn rồi mở lại Desktop; mod trở lại ở lần khởi động sau.
3. Nếu vẫn không hiện, xem `/plugin`: `sapp-mod` phải hiện ở phạm vi managed, kèm số phiên bản hiện tại.

## Đưa hướng dẫn lên claude.ai

Mod chỉ chạy trong Claude Code, không chạy trong chat claude.ai. Chat chỉ nạp được skill, nên chỉ hướng dẫn `sapp-ai-guide` (một tệp `SKILL.md`) đi được. Kho này là public, mà đồng bộ marketplace từ GitHub trong Organization settings chỉ nhận kho private hoặc internal, nên tải zip lên bằng tay (Owner của gói Team hoặc Enterprise):

1. Nén thư mục skill, tên thư mục trùng tên skill: `cd plugins/sapp-mod/skills && zip -r sapp-ai-guide.zip sapp-ai-guide`.
2. Vào Organization settings > Plugins & skills > Policy, bảo đảm Skills đang bật.
3. Ở tab Inventory chọn Add > Upload a skill, chọn tệp zip, rồi đặt Default access cho thành viên (skill vừa tải lên có thể hiện trước ở tab Organization skills) (Available to install, Installed by default hoặc Required).
4. Mỗi lần sửa `SKILL.md`, tạo zip mới và chọn Upload new version ở trang của skill.

Không phải Owner thì tự dùng: Customize > Skills > Create skill > Upload a skill, với cùng tệp zip. Đừng tải cả plugin `sapp-mod` lên bằng Upload a plugin.

## Báo vấn đề

Mở một issue tại https://github.com/sapp-academy-it/sapp-claude-plugins/issues

## Phát triển

```text
npm test                    # node --test, không cần mạng
python3 -m unittest discover -s plugins/sapp-it-support/test -t plugins/sapp-it-support/test   # test của sapp-it-support
python3 -m unittest discover -s plugins/sapp-session/test -t plugins/sapp-session/test         # test của sapp-session
npm run build:scene         # sinh lại các cảnh pixel từ sprite
npm run build:guide         # chép SKILL.md vào hooks/guide.js (sửa SKILL.md xong phải chạy)
npm run preview             # dựng lại preview.png
```

Quy tắc phiên bản tối thiểu: mod chỉ được đăng ký sự kiện và gọi lệnh `$` nằm trong danh sách của `plugins/sapp-mod/test/engine-floor.test.js` (các thứ có trên Claude Code 2.1.330); thêm cái mới thì phải kiểm trên 2.1.330 trước.

## Ghi công

Nhân vật và đồ nội thất của các cảnh nền là sprite pixel từ dự án pixel-agents, giấy phép MIT, Copyright (c) 2026 Pablo De Lucca. Toàn văn giấy phép: [`plugins/sapp-mod/assets/LICENSE-pixel-agents.txt`](plugins/sapp-mod/assets/LICENSE-pixel-agents.txt).

Cách tổ chức bộ giao diện học từ ví dụ `theme-examples` của Anthropic trong [claude-plugins-official](https://github.com/anthropics/claude-plugins-official/tree/73c8cf3ea7e296057b467990f2f5d61b4c922260/plugins/theme-examples), giấy phép Apache License 2.0; mã của `sapp-mod` được viết lại, không sao chép nguyên văn tệp nào.
