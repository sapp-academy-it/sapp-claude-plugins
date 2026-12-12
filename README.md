# sapp-claude-plugins

Kho plugin Claude Code của SAPP Academy. Kho này là một marketplace tên `sapp`, có hai plugin: `sapp-mod` (giao diện) và `sapp-it-support` (hỗ trợ Git và GitHub).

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

- **Agent `it-support`** làm hết phần Git bằng lời thường: "lưu việc giúp tôi", "gửi lên", "kiểm tra và merge", "tôi muốn làm việc khác trong lúc chờ IT", "cập nhật với nhánh chính", "kiểm tra lỗi". PR thường được merge sau khi các bước kiểm tự động qua. PR chạm phần cấu hình (`.claude`, `hooks`, `.github`, cài đặt, quyền) được gắn nhãn `can-it-duyet`, IT được gọi tên trong PR, và agent không bao giờ tự merge PR đó.
- **Skill `sapp-github-guide`**: luật đóng góp tối thiểu, luật an toàn dữ liệu (không lưu mật khẩu, dữ liệu khách hàng, dữ liệu cá nhân; không chép email hay số điện thoại khách từ HubSpot ra file), Git giải thích đơn giản, tổ chức GitHub `sapp-academy-ai` của các repo phòng ban, và tin nhắn mẫu xin IT thêm vào tổ chức.

Hook của plugin xét lệnh trước khi Claude chạy:

| | Ở đâu | Chặn gì |
| :--- | :--- | :--- |
| Lưu file nguy hiểm | mọi repo | `git add`, `git commit` đưa vào bản lưu một file trông như mật khẩu, khoá hay token (`.env`, khoá riêng, `ghp_…`, `github_pat_…`, `sk-…`, `AKIA…`, `xox?-…`) hay file lớn hơn 50 MB |
| Merge và đẩy nguy hiểm | chỉ repo IT đã cài (có file `.vibemaestro/it-support.json`), và mọi lệnh của agent `it-support` | merge PR chạm vùng cần IT duyệt khi chưa có người duyệt IT Approve trên bản mới nhất; mọi lệnh đẩy trừ `git push -u origin <nhánh làm việc>` (không lên nhánh chính, không đẩy ép, không đẩy hàng loạt); đổi cài đặt Git ngoài vài khoá; sửa thẳng thư mục `.git`; ghi lên GitHub bằng `gh api`, `curl`, `wget`; lệnh gián tiếp nhắc git hay gh mà hook không đọc rõ được |

Hook **không bao giờ** chặn:

- lệnh không nhắc `git`, `gh`, `curl`, `wget` hay lệnh web (chạy `npm`, script Python, xem hay sửa file ngoài thư mục `.git`…): đi qua ngay;
- khi chính hook gặp lỗi: máy không có Python 3.9 trở lên, không có `sh`, hook quá thời gian hay hỏng. Lệnh vẫn chạy, máy không bị khoá. Lớp chặn chặt (chặn cả khi lỗi) là hook riêng IT cài vào từng repo phòng ban.

Giới hạn:

- Nút Merge trên trang GitHub không bị chặn: tổ chức của các repo phòng ban dùng gói Free, không có luật bảo vệ nhánh.
- Chat trên claude.ai không có hook: các chặn trên chỉ có trong Claude Code.
- Hook đọc chữ của lệnh, và chỉ lệnh có nhắc git, gh, curl, wget. Một chương trình Claude tự viết rồi chạy (một file script là đủ) vẫn dùng được token GitHub trên máy; lệnh không nhắc các chữ đó (ví dụ qua biến hay ký tự đại diện) đi qua plugin này, hook riêng của repo mới chặn.
- Phần chặn merge và đẩy theo dấu `.vibemaestro/it-support.json` trong thư mục đang làm: xoá dấu, chuyển sang nhánh không có dấu, hay đẩy từ một bản clone khác không có dấu thì phần này không chạy.
- Trong repo IT đã cài, một lệnh có nhắc git mà nối với script Python có chữ như `token`, `http`, `request` bị coi là không rõ: chạy script riêng, không nối với lệnh git.
- Trên Windows, hook xét tool Bash (chạy qua Git Bash), không xét tool PowerShell riêng.
- Trong repo IT đã cài, lệnh lưu viết kiểu `git commit -m "$(…)"` (hay `gh pr create --body "$(…)"`) bị coi là không rõ: nói "nhờ it-support lưu việc". Một chương trình lạ chạy git hộ (`npx -c 'git …'`, `setsid git …`, `fd -x git …`, `less +'!git …'`) cũng bị coi là không rõ. Một thư mục hook không biết chắc (`cd $D`) giữ trạng thái của thư mục trước đó.
- Lệnh không có chữ git, gh, curl hay wget đi qua bộ lọc đầu (`$G push origin main`, `rg --pre ./x.sh foo`), và `http PUT …` của httpie tới GitHub không bị chặn: hook riêng của repo và review trên GitHub là lưới sau.
- `git merge main` (hay `origin/main`) trên nhánh làm việc được phép: nó chỉ đổi nhánh làm việc trên máy, không đụng nhánh chính.
- `gh … -R <repo>` gọi từ một thư mục khác không được xét như repo đó.
- Phần chặn lưu secret xét file trên máy; nội dung đến từ commit hay bản vá khác (`git am`, `cherry-pick`, `merge`) không được quét.

Hợp đồng giữa plugin và bộ cài của IT (file dấu, vùng cần IT duyệt): [`plugins/sapp-it-support/references/contract.md`](plugins/sapp-it-support/references/contract.md).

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
npm run build:scene         # sinh lại các cảnh pixel từ sprite
npm run build:guide         # chép SKILL.md vào hooks/guide.js (sửa SKILL.md xong phải chạy)
npm run preview             # dựng lại preview.png
```

Quy tắc phiên bản tối thiểu: mod chỉ được đăng ký sự kiện và gọi lệnh `$` nằm trong danh sách của `plugins/sapp-mod/test/engine-floor.test.js` (các thứ có trên Claude Code 2.1.330); thêm cái mới thì phải kiểm trên 2.1.330 trước.

## Ghi công

Nhân vật và đồ nội thất của các cảnh nền là sprite pixel từ dự án pixel-agents, giấy phép MIT, Copyright (c) 2026 Pablo De Lucca. Toàn văn giấy phép: [`plugins/sapp-mod/assets/LICENSE-pixel-agents.txt`](plugins/sapp-mod/assets/LICENSE-pixel-agents.txt).

Cách tổ chức bộ giao diện học từ ví dụ `theme-examples` của Anthropic trong [claude-plugins-official](https://github.com/anthropics/claude-plugins-official/tree/73c8cf3ea7e296057b467990f2f5d61b4c922260/plugins/theme-examples), giấy phép Apache License 2.0; mã của `sapp-mod` được viết lại, không sao chép nguyên văn tệp nào.
