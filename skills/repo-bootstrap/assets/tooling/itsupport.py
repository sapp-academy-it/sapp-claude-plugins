#!/usr/bin/env python3
"""The it-support agent's only tool: every Git and GitHub step a staff member asks for, decided here, not in the agent's prose.

  sh .claude/it-support/py.sh itsupport.py <command> [options]

  status                       where the work stands, in plain words
  save --message M [--topic T] commit the work (on a new branch when on main or on a branch whose PR waits for IT or is done)
  send [--title T]             push the branch and open the PR; a PR touching IT-review paths gets the label and IT is called
  merge                        merge a normal PR whose checks passed; never a PR that needs IT
  switch --topic T [--message M]  keep the unfinished work, then start a new branch from main (work on something else)
  sync                         bring the latest main into this branch; a conflict lists the files
  doctor [--push-output FILE]  check the machine and the repo, say what to fix
  identity --name N --email E  set the name and email Git writes into commits (this repo only)
  report-secret                what to do when a secret or customer data was committed: stop and message IT

Every message is in the config's language, in plain words. Exit 0: done; 1: the person (or IT) must act, the message says how;
2: an error. Python 3.9+, standard library only.
"""
import argparse
import datetime
import os
import re
import sys
import time
import unicodedata

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import itlib  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
MIN_CLAUDE = (2, 1, 295)
MAX_FILE = 50 * 1024 * 1024
SECRET_NAME = re.compile(r"(?i)(?:^|/)(?:\.env(?:\.(?!example$|sample$|template$)[^/]*)?|[^/]*\.(?:pem|key|p12|pfx|kdbx|jks)|"
                         r"id_(?:rsa|dsa|ecdsa|ed25519)|credentials(?:\.json)?|service-account[^/]*\.json)$")
SECRET_TEXT = re.compile(r"gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,}|sk-(?:ant-)?[A-Za-z0-9_-]{20,}|"
                         r"AKIA[0-9A-Z]{16}|xox[abposr]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
                         r"AIza[0-9A-Za-z_-]{35}")
EXCLUDE = [":(exclude).claude", ":(exclude).vibemaestro"]

M = {
    "vi": {
        "wrong_folder": "Claude đang đứng ở thư mục khác, không phải repo này (%s). Mở Claude Code trong thư mục repo rồi nói lại.",
        "nothing": "Không có gì mới để lưu.",
        "conflict_left": "Vẫn còn chỗ hai bên cùng sửa chưa chọn xong trong: %s. Chọn bản giữ lại cùng Claude rồi nói \"lưu việc\".",
        "who": "Git chưa biết tên và email của bạn để ghi vào bản lưu. Cho Claude biết họ tên và email công việc của bạn.",
        "secret": "Chưa lưu: file %s trông như có mật khẩu, khoá hay token. Đừng gửi file này lên. Nhắn IT (%s) để hỏi cách xử lý.",
        "too_big": "Chưa lưu: file %s lớn hơn 50 MB, quá lớn để đưa vào repo. Hỏi IT (%s) nên để file này ở đâu.",
        "switch_fail": "Không chuyển sang nhánh mới được vì phần đang sửa đụng tới file đã đổi trên nhánh chính. Nhắn IT (%s) kèm "
                       "câu này.",
        "fetch_fail": "Không tải được bản mới nhất từ GitHub (mạng hay đăng nhập). Nói \"kiểm tra lỗi\" để Claude xem.",
        "saved": "Đã lưu vào nhánh %s (mã bản lưu %s).",
        "saved_new": "Đã lưu vào một nhánh mới tên %s (mã bản lưu %s), vì %s. Nhánh là một bản làm việc riêng, không đụng tới bản "
                     "chính.",
        "why_main": "bạn đang ở bản chính",
        "why_wait": "PR trước của bạn đang chờ IT duyệt, không được thêm vào",
        "why_done": "PR trước của nhánh này đã xong",
        "why_detached": "Git đang không đứng trên nhánh nào",
        "not_branch": "Bạn chưa có việc nào được lưu riêng để gửi. Nói \"lưu việc giúp tôi\" trước.",
        "dirty": "Còn phần chưa lưu. Nói \"lưu việc giúp tôi\" trước, rồi gửi.",
        "push_behind": "GitHub từ chối vì nhánh này trên GitHub đã có thay đổi mà máy bạn chưa có. Nói \"cập nhật với nhánh chính\" "
                       "rồi gửi lại.",
        "push_fail": "Không gửi lên được. Nói \"kiểm tra lỗi\" để Claude xem nguyên nhân. Chi tiết: %s",
        "pr_normal": "Đã gửi lên GitHub. PR #%s: %s (PR là đề nghị đưa phần việc này vào bản chính). Khi muốn đưa vào, nói "
                     "\"kiểm tra và merge\".",
        "pr_it": "Đã gửi lên GitHub. PR #%s: %s cần IT duyệt vì chạm phần cấu hình (%s). Hãy nhắn %s kèm link PR này. Trong lúc "
                 "chờ, bạn cứ làm việc khác: nói \"tôi muốn làm việc khác\". Đừng sửa thêm vào PR này.",
        "it_comment": "%s PR này chạm vùng cần IT duyệt: %s. Nhờ IT xem và Approve; IT merge khi đã ổn. Nếu PR đưa một agent lên "
                      "hạ tầng dùng chung, IT dùng skill agent-intake-gate để duyệt.",
        "no_pr": "Nhánh này chưa có PR mở. Nói \"gửi lên\" trước.",
        "wait_it": "PR #%s cần IT duyệt (chạm %s) và chưa có IT Approve trên bản mới nhất. Claude không merge PR này. Hãy nhắn %s "
                   "kèm link: %s. Trong lúc chờ, nói \"tôi muốn làm việc khác\".",
        "it_ok": "PR #%s đã được IT (%s) duyệt. IT sẽ merge; Claude không tự merge PR cần IT duyệt. Nhắn %s nếu cần gấp: %s",
        "files_cap": "PR #%s có %s file nhưng chỉ đọc được %s, nên không merge. Nhờ IT (%s) xem: %s",
        "checks_fail": "PR #%s có bước kiểm tự động bị lỗi (%s). Chưa merge. Nói \"kiểm tra lỗi\" hoặc nhắn IT (%s).",
        "checks_wait": "PR #%s đang được kiểm tự động (%s). Đợi vài phút rồi nói lại \"kiểm tra và merge\".",
        "conflicting": "PR #%s đụng với thay đổi mới trên nhánh chính. Nói \"cập nhật với nhánh chính\" trước.",
        "unknown_state": "GitHub chưa tính xong PR #%s có merge được không. Đợi một phút rồi nói lại.",
        "merge_fail": "Merge PR #%s không thành. Chi tiết: %s. Nói \"kiểm tra lỗi\" hoặc nhắn IT (%s).",
        "merged": "Đã đưa PR #%s vào bản chính và đưa máy về bản chính mới nhất. Muốn làm việc mới thì cứ nói.",
        "switched": "Đã mở nhánh mới %s từ bản chính mới nhất. Việc mới sẽ lưu ở đây, không lẫn với việc đang chờ.",
        "synced": "Đã cập nhật nhánh %s với bản chính mới nhất.",
        "sync_conflict": "Nhánh này và bản chính cùng sửa một chỗ trong: %s. Claude sẽ cùng bạn chọn giữ bản nào cho từng chỗ; "
                         "xong thì nói \"lưu việc giúp tôi\".",
        "identity_set": "Đã ghi tên %s và email %s cho repo này.",
        "identity_bad": "Tên hay email không hợp lệ.",
        "secret_report": "Dừng lại: đừng xoá, đừng sửa lịch sử, đừng gửi thêm gì lên. Nhắn IT ngay (%s): nói repo nào, file nào, "
                         "và thứ đã lộ (mật khẩu, khoá, hay dữ liệu khách hàng). IT sẽ thu hồi khoá và dọn lịch sử đúng cách.",
        "ok": "ổn",
        "doctor_head": "Kiểm tra máy và repo:",
        "d_git": "Git đã cài",
        "d_gh": "GitHub CLI (gh) đã cài",
        "d_auth": "Đã đăng nhập GitHub trong gh",
        "d_auth_fix": "Chưa đăng nhập. Chạy trong terminal: gh auth login (chọn GitHub.com, HTTPS, đăng nhập bằng trình duyệt).",
        "d_perm": "Quyền ghi vào repo",
        "d_perm_no": "Tài khoản của bạn chỉ được xem repo này (%s). Nhắn IT (%s) xin quyền ghi.",
        "d_perm_unknown": "Không xác định được quyền (GitHub không trả lời rõ); nếu gửi lên bị từ chối, nhắn IT.",
        "d_claude": "Claude Code đủ mới (cần %s trở lên)",
        "d_claude_old": "Claude Code đang là %s, cũ hơn %s: rào của IT có thể không chặn được khi lỗi. Cập nhật: chạy claude update.",
        "d_claude_unknown": "Không đọc được phiên bản Claude Code.",
        "d_state": "Không có việc dở dang của Git (merge, rebase)",
        "d_state_fix": "Git đang dở một lần ghép (%s). Nói \"cập nhật với nhánh chính\" hoặc \"lưu việc giúp tôi\" để làm tiếp.",
        "d_hook": "Rào của IT đã cài trong cấu hình Claude",
        "d_hook_fix": "Rào của IT thiếu hay bị tắt trong .claude/settings.json. Dừng lại và nhắn IT (%s).",
        "d_push_behind": "Lần gửi trước bị từ chối vì GitHub có thay đổi máy bạn chưa có: nói \"cập nhật với nhánh chính\" rồi "
                         "gửi lại.",
        "d_push_unknown": "Không nhận ra lỗi gửi lên này; gửi nguyên văn cho IT (%s).",
        "status_branch": "Bạn đang ở nhánh %s.",
        "status_main": "Bạn đang ở bản chính (%s).",
        "status_dirty": "Có %s file đã sửa chưa lưu.",
        "status_clean": "Mọi thay đổi đã được lưu.",
        "status_pr": "PR #%s (%s): %s",
        "st_open": "đang mở",
        "st_wait": "đang chờ IT duyệt",
        "st_merged": "đã vào bản chính",
        "st_closed": "đã đóng",
        "pr_title": "Việc của %s",
        "pr_body": "## Việc này làm gì\n\n%s\n\n## Có chạm vùng cần IT duyệt không?\n\n- [%s] Có: %s\n- [%s] Không\n\n"
                   "Tạo bởi agent it-support.",
        "error": "Có lỗi khi làm việc này: %s. Nói \"kiểm tra lỗi\" hoặc nhắn IT (%s).",
    },
    "en": {
        "wrong_folder": "Claude is in another folder, not this repo (%s). Open Claude Code in the repo folder and ask again.",
        "nothing": "Nothing new to save.",
        "conflict_left": "Some places changed on both sides are not settled yet in: %s. Choose what to keep with Claude, then say "
                         "\"save my work\".",
        "who": "Git does not know your name and email to write into the save. Tell Claude your full name and work email.",
        "secret": "Not saved: %s looks like it holds a password, key or token. Do not send it. Message IT (%s) about it.",
        "too_big": "Not saved: %s is over 50 MB, too big for the repo. Ask IT (%s) where to keep it.",
        "switch_fail": "Could not move to a new branch: your unsaved changes touch files that changed on main. Message IT (%s) "
                       "with this sentence.",
        "fetch_fail": "Could not get the latest version from GitHub (network or login). Say \"check what is wrong\".",
        "saved": "Saved on branch %s (save id %s).",
        "saved_new": "Saved on a new branch %s (save id %s), because %s. A branch is a separate working copy; main is untouched.",
        "why_main": "you were on main",
        "why_wait": "your previous PR waits for IT and must not get more changes",
        "why_done": "this branch's PR is finished",
        "why_detached": "Git was not on any branch",
        "not_branch": "There is no saved work of yours to send yet. Say \"save my work\" first.",
        "dirty": "Some changes are not saved yet. Say \"save my work\" first, then send.",
        "push_behind": "GitHub refused because this branch on GitHub has changes your machine lacks. Say \"update with main\" and "
                       "send again.",
        "push_fail": "Could not send. Say \"check what is wrong\". Details: %s",
        "pr_normal": "Sent to GitHub. PR #%s: %s (a PR proposes adding this work to main). When ready, say \"check and merge\".",
        "pr_it": "Sent to GitHub. PR #%s: %s needs IT review because it touches configuration (%s). Message %s with the PR link. "
                 "Meanwhile, work on something else: say \"I want to work on something else\". Do not add to this PR.",
        "it_comment": "%s This PR touches paths that need IT review: %s. Please review and Approve; IT merges when it is fine. If "
                      "the PR puts an agent onto the shared runtime, use the agent-intake-gate skill to review it.",
        "no_pr": "This branch has no open PR. Say \"send it\" first.",
        "wait_it": "PR #%s needs IT review (touches %s) and no IT approval is on its latest version. Claude will not merge it. "
                   "Message %s with the link: %s. Meanwhile say \"I want to work on something else\".",
        "it_ok": "PR #%s was approved by IT (%s). IT merges it; Claude never merges a PR that needs IT. Message %s if urgent: %s",
        "files_cap": "PR #%s has %s files but only %s could be read, so it is not merged. Ask IT (%s): %s",
        "checks_fail": "PR #%s has a failing automatic check (%s). Not merged. Say \"check what is wrong\" or message IT (%s).",
        "checks_wait": "PR #%s is still being checked (%s). Wait a few minutes and say \"check and merge\" again.",
        "conflicting": "PR #%s clashes with new changes on main. Say \"update with main\" first.",
        "unknown_state": "GitHub has not worked out yet whether PR #%s can merge. Wait a minute and ask again.",
        "merge_fail": "Merging PR #%s failed. Details: %s. Say \"check what is wrong\" or message IT (%s).",
        "merged": "PR #%s is now in main and your machine is on the latest main. Ask for the next piece of work any time.",
        "switched": "Opened a new branch %s from the latest main. New work is saved here, apart from the work that waits.",
        "synced": "Branch %s now has the latest main.",
        "sync_conflict": "This branch and main changed the same places in: %s. Claude will go through each with you to choose "
                         "what to keep; then say \"save my work\".",
        "identity_set": "Name %s and email %s set for this repo.",
        "identity_bad": "The name or email is not valid.",
        "secret_report": "Stop: do not delete, do not rewrite history, do not send anything more. Message IT now (%s): which repo, "
                         "which file, and what leaked (password, key or customer data). IT revokes keys and cleans history "
                         "properly.",
        "ok": "fine",
        "doctor_head": "Machine and repo check:",
        "d_git": "Git is installed",
        "d_gh": "GitHub CLI (gh) is installed",
        "d_auth": "gh is logged in to GitHub",
        "d_auth_fix": "Not logged in. In a terminal run: gh auth login (GitHub.com, HTTPS, log in with the browser).",
        "d_perm": "Write access to the repo",
        "d_perm_no": "Your account may only read this repo (%s). Message IT (%s) for write access.",
        "d_perm_unknown": "Access could not be read (GitHub gave no clear answer); if sending is refused, message IT.",
        "d_claude": "Claude Code is recent enough (needs %s or later)",
        "d_claude_old": "Claude Code is %s, older than %s: the IT guard may not block on errors. Update: run claude update.",
        "d_claude_unknown": "Could not read the Claude Code version.",
        "d_state": "No unfinished Git operation (merge, rebase)",
        "d_state_fix": "Git has an unfinished merge (%s). Say \"update with main\" or \"save my work\" to continue.",
        "d_hook": "The IT guard is set up in the Claude config",
        "d_hook_fix": "The IT guard is missing or off in .claude/settings.json. Stop and message IT (%s).",
        "d_push_behind": "The last send was refused because GitHub has changes your machine lacks: say \"update with main\", then "
                         "send again.",
        "d_push_unknown": "This send error is not one I know; send it word for word to IT (%s).",
        "status_branch": "You are on branch %s.",
        "status_main": "You are on main (%s).",
        "status_dirty": "%s changed files are not saved yet.",
        "status_clean": "Everything is saved.",
        "status_pr": "PR #%s (%s): %s",
        "st_open": "open",
        "st_wait": "waiting for IT review",
        "st_merged": "in main",
        "st_closed": "closed",
        "pr_title": "Work of %s",
        "pr_body": "## What this does\n\n%s\n\n## Does it touch paths that need IT review?\n\n- [%s] Yes: %s\n- [%s] No\n\n"
                   "Opened by the it-support agent.",
        "error": "Something failed: %s. Say \"check what is wrong\" or message IT (%s).",
    },
}


class Stop(Exception):
    """A message for the person; code 1 (they or IT must act) or 2 (an error)."""

    def __init__(self, msg, code=1):
        super().__init__(msg)
        self.code = code


class Tool:
    def __init__(self, root, cfg):
        self.root, self.cfg, self.lang = root, cfg, cfg["language"]
        self.default = cfg["default_branch"]

    def t(self, key, *a):
        m = M[self.lang][key]
        return m % a if a else m

    def stop(self, key, *a, code=1):
        raise Stop(self.t(key, *a), code)

    def contact(self):
        return self.cfg["it_contact"]

    # ------------------------------------------------------------ git helpers

    def git(self, *args, ok=(0,)):
        rc, out, err = itlib.run(["git", "-C", self.root] + list(args), timeout=120)
        if rc not in ok:
            raise Stop(self.t("error", "git %s: %s" % (args[0], (err or out).strip()[:200]), self.contact()), 2)
        return rc, out, err

    def branch(self):
        rc, out, _ = self.git("symbolic-ref", "--short", "-q", "HEAD", ok=(0, 1))
        return out.strip() if rc == 0 else ""

    def protected(self, b):
        return b.casefold() in itlib.protected_branches(self.cfg)

    def changes(self):
        """[(status, path)] from `git status --porcelain=v1 -z` (a rename gives its new path, then its old one is skipped)."""
        _, out, _ = self.git("status", "--porcelain=v1", "-z", "--untracked-files=all")
        return parse_status(out)

    def merging(self):
        return os.path.exists(os.path.join(self.git_dir(), "MERGE_HEAD"))

    def git_dir(self):
        _, out, _ = self.git("rev-parse", "--absolute-git-dir")
        return out.strip()

    def fetch(self):
        rc, _, _ = itlib.run(["git", "-C", self.root, "fetch", "--quiet", "origin", self.default], timeout=120)
        if rc != 0:
            self.stop("fetch_fail")

    def pr_of(self, branch):
        """The newest PR of this branch, open first: {number, state, url, headRefOid} or None."""
        prs = itlib.gh_json(["pr", "list", "--head", branch, "--state", "all", "--json", "number,state,url,headRefOid",
                             "--limit", "20"], cwd=self.root)[0]
        if not isinstance(prs, list):
            raise itlib.Fail("gh pr list printed no list")
        prs = sorted(prs, key=lambda p: (p.get("state") != "OPEN", -int(p.get("number", 0))))
        return prs[0] if prs else None

    def verdict(self, number):
        """(facts, dangerous paths, IT approver or None) of a PR."""
        f = itlib.pr_facts(str(number), None, cwd=self.root)
        hits = itlib.danger_of(f["files"], itlib.deny_globs(self.root))
        return f, hits, (itlib.it_approved(f["reviews"], self.cfg["it_reviewers"], f["head"], f["author"]) if hits else None)

    def waits_for_it(self, pr):
        if pr is None or pr.get("state") != "OPEN":
            return False
        _, hits, ok = self.verdict(pr["number"])
        return bool(hits) and not ok

    # ------------------------------------------------------------ commands

    def where(self):
        rc, out, _ = itlib.run(["git", "rev-parse", "--show-toplevel"], cwd=os.getcwd())
        top = out.strip()
        if rc != 0 or os.path.realpath(top) != os.path.realpath(self.root):
            self.stop("wrong_folder", os.getcwd())

    def status(self, _a):
        b, lines = self.branch(), []
        lines.append(self.t("status_main", b) if self.protected(b) else self.t("status_branch", b or "HEAD"))
        n = len(self.changes())
        lines.append(self.t("status_dirty", n) if n else self.t("status_clean"))
        if b and not self.protected(b):
            pr = self.pr_of(b)
            if pr:
                st = {"OPEN": "st_open", "MERGED": "st_merged", "CLOSED": "st_closed"}.get(pr["state"], "st_open")
                if self.waits_for_it(pr):
                    st = "st_wait"
                lines.append(self.t("status_pr", pr["number"], self.t(st), pr["url"]))
        return "\n".join(lines)

    def save(self, a):
        merging = self.merging()
        if merging:
            _, out, _ = self.git("diff", "--name-only", "--diff-filter=U")
            if out.strip():
                self.stop("conflict_left", ", ".join(out.split()[:10]))
        ch = [c for c in self.changes() if not c[1].startswith((".claude/", ".vibemaestro/"))]
        if not ch and not merging:
            return self.t("nothing")
        self.screen(ch)
        if not self.identity_known():
            self.stop("who")
        b, why = self.branch(), None
        if not merging:
            if not b:
                why = "why_detached"
            elif self.protected(b):
                why = "why_main"
            else:
                pr = self.pr_of(b)
                if pr and pr["state"] != "OPEN":
                    why = "why_done"
                elif self.waits_for_it(pr):
                    why = "why_wait"
        if why:
            self.fetch()
            b = self.new_branch(a.topic or a.message)
            rc, _, _ = itlib.run(["git", "-C", self.root, "switch", "-c", b, "origin/" + self.default], timeout=60)
            if rc != 0:
                self.stop("switch_fail", self.contact())
        self.git("add", "-A", "--", ".", *EXCLUDE)
        rc, out, err = self.git("commit", "--quiet", "-m", a.message, ok=(0, 1))
        if rc != 0:
            return self.t("nothing")
        _, sha, _ = self.git("rev-parse", "--short", "HEAD")
        return self.t("saved_new", b, sha.strip(), self.t(why)) if why else self.t("saved", b, sha.strip())

    def identity_known(self):
        rc1, n, _ = itlib.run(["git", "-C", self.root, "config", "user.name"])
        rc2, e, _ = itlib.run(["git", "-C", self.root, "config", "user.email"])
        return rc1 == 0 and rc2 == 0 and n.strip() and e.strip()

    def screen(self, changes):
        for st, p in changes:
            if "D" in st:
                continue
            full = os.path.join(self.root, p)
            if SECRET_NAME.search(p):
                self.stop("secret", p, self.contact())
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            if size > MAX_FILE:
                self.stop("too_big", p, self.contact())
            if os.path.isfile(full) and size <= 2 * 1024 * 1024:
                with open(full, "rb") as f:
                    if SECRET_TEXT.search(f.read().decode("utf-8", "replace")):
                        self.stop("secret", p, self.contact())

    def new_branch(self, words):
        s = unicodedata.normalize("NFKD", words.replace("đ", "d").replace("Đ", "D"))
        s = re.sub(r"[^a-z0-9]+", "-", "".join(c for c in s if not unicodedata.combining(c)).lower()).strip("-")[:40].strip("-")
        base = "work/%s-%s" % (datetime.date.today().isoformat(), s or "viec")
        name, k = base, 2
        while self.git("rev-parse", "--verify", "--quiet", "refs/heads/" + name, ok=(0, 1))[0] == 0:
            name, k = "%s-%d" % (base, k), k + 1
        return name

    def send(self, a):
        b = self.branch()
        if not b or self.protected(b):
            self.stop("not_branch")
        if self.changes():
            self.stop("dirty")
        rc, out, err = itlib.run(["git", "-C", self.root, "push", "--quiet", "-u", "origin", "HEAD:refs/heads/" + b],
                                 timeout=180)
        if rc != 0:
            if push_behind(err):
                self.stop("push_behind")
            self.stop("push_fail", err.strip()[-300:])
        pr = self.pr_of(b)
        if not pr or pr["state"] != "OPEN":
            _, log, _ = self.git("log", "--format=- %s", "origin/%s..HEAD" % self.default)
            _, names, _ = self.git("diff", "--name-only", "-M", "origin/%s...HEAD" % self.default)
            hits = [p for p in names.split("\n") if p and itlib.dangerous(p, itlib.deny_globs(self.root))]
            body = self.t("pr_body", log.strip() or "-", "x" if hits else " ", ", ".join(hits[:10]) or "-", " " if hits else "x")
            title = a.title or (log.strip().split("\n")[0][2:] if log.strip() else self.t("pr_title", b))
            rc, out, err = itlib.run(["gh", "pr", "create", "--base", self.default, "--head", b, "--title", title,
                                      "--body-file", "-"], cwd=self.root, stdin=body, timeout=60)
            if rc != 0:
                raise Stop(self.t("error", "gh pr create: " + (err or out).strip()[:200], self.contact()), 2)
            pr = self.pr_of(b)
            if not pr:
                raise Stop(self.t("error", "gh pr list", self.contact()), 2)
        f, hits, ok = self.verdict(pr["number"])
        if hits and not ok:
            self.call_it(pr["number"], hits)
            return self.t("pr_it", pr["number"], pr["url"], ", ".join(hits[:5]), self.contact())
        return self.t("pr_normal", pr["number"], pr["url"])

    def call_it(self, number, hits):
        """Label the PR can-it-duyet (creating the label once) and, the first time, a comment naming the IT reviewers."""
        n = str(number)
        rc, _, _ = itlib.run(["gh", "pr", "edit", n, "--add-label", itlib.LABEL], cwd=self.root)
        if rc != 0:
            itlib.run(["gh", "label", "create", itlib.LABEL, "--color", "D93F0B", "--description", "Cần IT duyệt / IT review"],
                      cwd=self.root)
            rc, out, err = itlib.run(["gh", "pr", "edit", n, "--add-label", itlib.LABEL], cwd=self.root)
            if rc != 0:
                raise Stop(self.t("error", "gh pr edit --add-label", self.contact()), 2)
        who = " ".join("@" + r for r in self.cfg["it_reviewers"]) + (" @" + self.cfg["it_team"] if self.cfg.get("it_team")
                                                                         else "")
        mark = "<!-- it-support:called-it -->"
        c = itlib.gh_json(["pr", "view", n, "--json", "comments"], cwd=self.root)[0]
        if not any(mark in str(x.get("body", "")) for x in (c.get("comments") or [] if isinstance(c, dict) else [])):
            itlib.run(["gh", "pr", "comment", n, "--body-file", "-"], cwd=self.root,
                      stdin=mark + "\n" + self.t("it_comment", who, ", ".join(hits[:10])))

    def merge(self, _a):
        b = self.branch()
        pr = self.pr_of(b) if b and not self.protected(b) else None
        if not pr or pr["state"] != "OPEN":
            self.stop("no_pr")
        f, hits, ok = self.verdict(pr["number"])
        if len(f["files"]) != f["changed"]:
            self.stop("files_cap", pr["number"], f["changed"], len(f["files"]), self.contact(), pr["url"])
        if hits:
            if ok:
                self.stop("it_ok", pr["number"], ok, self.contact(), pr["url"])
            self.call_it(pr["number"], hits)
            self.stop("wait_it", pr["number"], ", ".join(hits[:5]), self.contact(), pr["url"])
        self.checks(pr["number"])
        for attempt in range(3):
            st = itlib.gh_json(["pr", "view", str(pr["number"]), "--json", "mergeable,mergeStateStatus"], cwd=self.root)[0]
            if st.get("mergeable") == "CONFLICTING":
                self.stop("conflicting", pr["number"])
            if st.get("mergeable") == "MERGEABLE":
                break
            time.sleep(3 if attempt < 2 else 0)
        else:
            self.stop("unknown_state", pr["number"])
        rc, out, err = itlib.run(["gh", "pr", "merge", str(pr["number"]), "--squash", "--delete-branch",
                                  "--match-head-commit", f["head"]], cwd=self.root, timeout=120)
        if rc != 0:
            self.stop("merge_fail", pr["number"], (err or out).strip()[:200], self.contact())
        itlib.run(["git", "-C", self.root, "switch", "--quiet", self.default], timeout=60)
        itlib.run(["git", "-C", self.root, "pull", "--quiet", "--ff-only", "origin", self.default], timeout=120)
        return self.t("merged", pr["number"])

    def checks(self, number):
        rc, out, err = itlib.run(["gh", "pr", "checks", str(number), "--json", "name,state,bucket"], cwd=self.root)
        if rc != 0 and not out.strip():
            if "no checks reported" in err:
                return
            raise Stop(self.t("error", "gh pr checks: " + err.strip()[:200], self.contact()), 2)
        try:
            runs = itlib.json_values(out)[0]
        except (ValueError, IndexError):
            raise Stop(self.t("error", "gh pr checks", self.contact()), 2)
        bad = [r["name"] for r in runs if r.get("bucket") in ("fail", "cancel")]
        if bad:
            self.stop("checks_fail", number, ", ".join(bad[:5]), self.contact())
        wait = [r["name"] for r in runs if r.get("bucket") == "pending"]
        if wait:
            self.stop("checks_wait", number, ", ".join(wait[:5]))

    def switch(self, a):
        out, topic = [], a.topic
        if [c for c in self.changes() if not c[1].startswith((".claude/", ".vibemaestro/"))]:
            a.message = a.message or ("Lưu tạm trước khi chuyển việc" if self.lang == "vi" else "Save before switching work")
            a.topic = None  # the unfinished work keeps a name of its own; the new task gets `topic`
            out.append(self.save(a))
        self.fetch()
        b = self.new_branch(topic)
        rc, _, _ = itlib.run(["git", "-C", self.root, "switch", "--quiet", "-c", b, "origin/" + self.default], timeout=60)
        if rc != 0:
            self.stop("switch_fail", self.contact())
        out.append(self.t("switched", b))
        return "\n".join(out)

    def sync(self, _a):
        if self.changes():
            self.stop("dirty")
        self.fetch()
        b = self.branch()
        if self.protected(b):
            self.git("merge", "--quiet", "--ff-only", "origin/" + self.default)
            return self.t("synced", b)
        rc, _, _ = self.git("merge", "--quiet", "--no-edit", "origin/" + self.default, ok=(0, 1))
        if rc != 0:
            _, out, _ = self.git("diff", "--name-only", "--diff-filter=U")
            self.stop("sync_conflict", ", ".join(out.split()[:10]))
        return self.t("synced", b)

    def identity(self, a):
        if not a.name.strip() or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", a.email):
            self.stop("identity_bad")
        self.git("config", "user.name", a.name.strip())
        self.git("config", "user.email", a.email.strip())
        return self.t("identity_set", a.name.strip(), a.email.strip())

    def report_secret(self, _a):
        return self.t("secret_report", self.contact())

    def doctor(self, a):
        rows = [self.t("doctor_head")]

        def row(ok, label, fix=""):
            rows.append(("✓ " if ok else "✗ ") + label + ("" if ok else ": " + fix))
        row(itlib.run(["git", "--version"])[0] == 0, self.t("d_git"), "https://git-scm.com/downloads")
        gh_ok = itlib.run(["gh", "--version"])[0] == 0
        row(gh_ok, self.t("d_gh"), "https://cli.github.com")
        if gh_ok:
            auth = itlib.run(["gh", "auth", "status"])[0] == 0
            row(auth, self.t("d_auth"), self.t("d_auth_fix"))
            if auth:
                try:
                    perm = itlib.gh_json(["repo", "view", "--json", "viewerPermission"], cwd=self.root)[0].get("viewerPermission")
                except itlib.Fail:
                    perm = ""
                if perm in ("ADMIN", "MAINTAIN", "WRITE"):
                    row(True, self.t("d_perm"))
                elif perm in ("READ", "TRIAGE"):
                    row(False, self.t("d_perm"), self.t("d_perm_no", perm, self.contact()))
                else:
                    rows.append("? " + self.t("d_perm_unknown"))
        ver = claude_version(itlib.run(["claude", "--version"])[1])
        need = ".".join(map(str, MIN_CLAUDE))
        if ver is None:
            rows.append("? " + self.t("d_claude_unknown"))
        else:
            row(ver >= MIN_CLAUDE, self.t("d_claude", need), self.t("d_claude_old", ".".join(map(str, ver)), need))
        gd = self.git_dir()
        busy = [n for n in ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD") if os.path.exists(os.path.join(gd, n))]
        row(not busy, self.t("d_state"), self.t("d_state_fix", ", ".join(busy)))
        row(hook_installed(self.root), self.t("d_hook"), self.t("d_hook_fix", self.contact()))
        if a.push_output:
            with open(a.push_output, encoding="utf-8", errors="replace") as f:
                text = f.read()
            rows.append(self.t("d_push_behind") if push_behind(text) else self.t("d_push_unknown", self.contact()))
        return "\n".join(rows)


def parse_status(out):
    """[(XY, path)] from `git status --porcelain=v1 -z`: NUL-separated; a rename or copy entry is followed by its old path."""
    items, parts, i = [], out.split("\0"), 0
    while i < len(parts):
        e = parts[i]
        i += 1
        if len(e) < 4:
            continue
        xy, path = e[:2], e[3:]
        items.append((xy, path))
        if xy[0] in "RC":
            i += 1
    return items


def push_behind(text):
    """`git push` refused because the remote branch has commits this clone lacks (the real refusal text, fixture push-behind)."""
    return "[rejected]" in text and ("(fetch first)" in text or "(non-fast-forward)" in text)


def claude_version(text):
    m = re.match(r"^\s*(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def hook_installed(root):
    try:
        s = itlib.read_json(os.path.join(root, ".claude", "settings.json"))
    except itlib.Fail:
        return False
    try:
        for g in s["hooks"]["PreToolUse"]:
            for h in g["hooks"]:
                if "it-support/py.sh" in h.get("command", "") and h.get("onFailure") == "block" and g.get("matcher") == "*":
                    return True
    except (KeyError, TypeError, AttributeError):
        return False
    return False


def main(argv):
    p = argparse.ArgumentParser(prog="itsupport.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    s = sub.add_parser("save")
    s.add_argument("--message", required=True)
    s.add_argument("--topic")
    s = sub.add_parser("send")
    s.add_argument("--title")
    sub.add_parser("merge")
    s = sub.add_parser("switch")
    s.add_argument("--topic", required=True)
    s.add_argument("--message")
    sub.add_parser("sync")
    s = sub.add_parser("doctor")
    s.add_argument("--push-output")
    s = sub.add_parser("identity")
    s.add_argument("--name", required=True)
    s.add_argument("--email", required=True)
    sub.add_parser("report-secret")
    a = p.parse_args(argv)
    try:
        cfg = itlib.load_config(ROOT)
    except itlib.Fail as e:
        print("it-support: %s" % e, file=sys.stderr)
        return 2
    t = Tool(ROOT, cfg)
    try:
        if a.cmd not in ("doctor", "report-secret"):
            t.where()
        out = getattr(t, a.cmd.replace("-", "_"))(a)
        print(out)
        return 0
    except Stop as e:
        print(str(e))
        return e.code
    except itlib.Fail as e:
        print(t.t("error", str(e), t.contact()))
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
