#!/usr/bin/env python3
"""The it-support agent's helper: it reads text the agent saved from plain git/gh commands and says the next step. It never starts
a program and never opens the network: every Git and GitHub write is a plain command the agent runs, where hooks see it.

  sh <plugin>/scripts/py.sh helper.py <command> [options]

  info        --root R [--remote-head origin/main] [--origin URL]
                                                         language, main branch, GitHub repo, IT contact and reviewers,
                                                         and the scratch folder T (made here: the agent never runs mkdir)
  save        --root R --branch B --main M --status F [--prs F]
                                                         nothing | conflict | commit-here | new-branch <why>
  branch-name --topic T                                  a new branch name: work/<date>-<time>-<topic>
  prepare-pr  --root R --paths F --summary S --body-out F [--comment-out F]
                                                         normal | dangerous; writes the PR body (and the IT comment)
  merge-plan  --root R --view F --checks F --statuses F --paths F --local-head SHA [--comment-out F]
                                                         merge <sha> | wait-it [call-it] | checks-fail | checks-wait |
                                                         conflict | unknown | send-first | not-open
  push-error  --file F                                   behind | unknown
  report-secret --root R                                 what to do when a secret or customer data was committed

GitHub answers come from `gh api` REST (a PR list, a PR, check-runs, the commit status): a claude.ai/code cloud session has no
GraphQL. Line 1 is the verdict, the next line `say: ...` a sentence for the person in the repo's language. Exit 0, or 2 on an input it
cannot read. Python 3.9+, standard library only.
"""
import argparse
import datetime
import os
import re
import stat
import sys
import unicodedata

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import itlib  # noqa: E402

MARK = "<!-- it-support:called-it -->"
SCRATCH = "sapp-it-support"  # T = `git rev-parse --git-path sapp-it-support`, the only place hook.py lets the agent write in .git

M = {
    "vi": {
        "nothing": "Không có gì mới để lưu.",
        "conflict": "Vẫn còn chỗ hai bên cùng sửa chưa chọn xong trong: %s. Chọn bản giữ lại cùng Claude rồi nói \"lưu việc\".",
        "commit-here": "Lưu tiếp vào nhánh %s.",
        "new-branch": "Lưu vào một nhánh mới, vì %s. Nhánh là một bản làm việc riêng, không đụng tới bản chính.",
        "why_main": "bạn đang ở bản chính",
        "why_wait": "PR trước của bạn đang chờ IT duyệt, không được thêm vào",
        "why_done": "PR trước của nhánh này đã xong",
        "why_detached": "Git đang không đứng trên nhánh nào",
        "normal": "PR này không chạm vùng cần IT duyệt. Khi muốn đưa vào bản chính, nói \"kiểm tra và merge\".",
        "dangerous": "PR này cần IT duyệt vì chạm phần cấu hình (%s). Hãy nhắn IT qua %s kèm link PR. Trong lúc chờ, bạn cứ làm "
                     "việc khác: nói \"tôi muốn làm việc khác\". Đừng sửa thêm vào PR này.",
        "it_comment": "%s PR này chạm vùng cần IT duyệt: %s. Nhờ IT xem và Approve; IT merge khi đã ổn.",
        "pr_body": "## Việc này làm gì\n\n%s\n\n## Có chạm vùng cần IT duyệt không?\n\n- [%s] Có: %s\n- [%s] Không\n\n"
                   "Tạo bởi agent it-support.\n",
        "merge": "PR đã sẵn sàng: mọi bước kiểm tự động đã qua và GitHub báo merge được.",
        "wait-it": "PR này cần IT duyệt (chạm %s). Claude không merge PR này, kể cả khi IT đã Approve: IT sẽ merge. Hãy nhắn IT "
                   "qua %s kèm link PR. Trong lúc chờ, nói \"tôi muốn làm việc khác\".",
        "checks-fail": "Có bước kiểm tự động bị lỗi (%s). Chưa merge. Nói \"kiểm tra lỗi\" hoặc nhắn IT qua %s.",
        "checks-wait": "PR đang được kiểm tự động (%s). Đợi vài phút rồi nói lại \"kiểm tra và merge\".",
        "conflict-pr": "PR đụng với thay đổi mới trên bản chính. Nói \"cập nhật với nhánh chính\" trước.",
        "unknown": "GitHub chưa tính xong PR có merge được không. Đợi một phút rồi nói lại.",
        "send-first": "Máy bạn có phần đã lưu mà chưa gửi lên PR. Nói \"gửi lên\" trước, rồi \"kiểm tra và merge\".",
        "not-open": "Nhánh này chưa có PR đang mở. Nói \"gửi lên\" trước.",
        "behind": "GitHub từ chối vì nhánh này trên GitHub đã có thay đổi mà máy bạn chưa có. Nói \"cập nhật với nhánh chính\" "
                  "rồi gửi lại.",
        "push-unknown": "Không nhận ra lỗi gửi lên này. Gửi nguyên văn lỗi cho IT qua %s.",
        "secret_report": "Dừng lại: đừng xoá, đừng sửa lịch sử, đừng gửi thêm gì lên. Nhắn IT ngay qua %s: nói repo nào, file "
                         "nào, và thứ đã lộ (mật khẩu, khoá, hay dữ liệu khách hàng). IT sẽ thu hồi khoá và dọn lịch sử đúng cách.",
        "bad_input": "Không đọc được kết quả của lệnh trước (%s). Nói \"kiểm tra lỗi\" hoặc nhắn IT qua %s.",
        "no_scratch": "Repo này có kiểu thư mục Git mà trợ lý chưa làm được (%s). Nhắn IT qua %s.",
        "it": "IT",
    },
    "en": {
        "nothing": "Nothing new to save.",
        "conflict": "Some places changed on both sides are not settled yet in: %s. Choose what to keep with Claude, then say "
                    "\"save my work\".",
        "commit-here": "Saving on branch %s.",
        "new-branch": "Saving on a new branch, because %s. A branch is a separate working copy; main is untouched.",
        "why_main": "you were on main",
        "why_wait": "your previous PR waits for IT and must not get more changes",
        "why_done": "this branch's PR is finished",
        "why_detached": "Git was not on any branch",
        "normal": "This PR touches nothing that needs IT review. When ready, say \"check and merge\".",
        "dangerous": "This PR needs IT review because it touches configuration (%s). Message IT via %s with the PR link. "
                     "Meanwhile, work on something else: say \"I want to work on something else\". Do not add to this PR.",
        "it_comment": "%s This PR touches paths that need IT review: %s. Please review and Approve; IT merges when it is fine.",
        "pr_body": "## What this does\n\n%s\n\n## Does it touch paths that need IT review?\n\n- [%s] Yes: %s\n- [%s] No\n\n"
                   "Opened by the it-support agent.\n",
        "merge": "The PR is ready: every automatic check passed and GitHub says it can merge.",
        "wait-it": "This PR needs IT review (touches %s). Claude never merges it, even after an IT approval: IT merges it. "
                   "Message IT via %s with the PR link. Meanwhile say \"I want to work on something else\".",
        "checks-fail": "An automatic check failed (%s). Not merged. Say \"check what is wrong\" or message IT via %s.",
        "checks-wait": "The PR is still being checked (%s). Wait a few minutes and say \"check and merge\" again.",
        "conflict-pr": "The PR clashes with new changes on main. Say \"update with main\" first.",
        "unknown": "GitHub has not worked out yet whether the PR can merge. Wait a minute and ask again.",
        "send-first": "Your machine has saved work the PR does not have yet. Say \"send it\" first, then \"check and merge\".",
        "not-open": "This branch has no open PR. Say \"send it\" first.",
        "behind": "GitHub refused because this branch on GitHub has changes your machine lacks. Say \"update with main\" and "
                  "send again.",
        "push-unknown": "This send error is not one I know; send it word for word to IT via %s.",
        "secret_report": "Stop: do not delete, do not rewrite history, do not send anything more. Message IT now via %s: which "
                         "repo, which file, and what leaked (password, key or customer data). IT revokes keys and cleans "
                         "history properly.",
        "bad_input": "Could not read the previous command's output (%s). Say \"check what is wrong\" or message IT via %s.",
        "no_scratch": "This repo has a Git folder layout the assistant cannot work in (%s). Message IT via %s.",
        "it": "IT",
    },
}


class BadInput(Exception):
    pass


class NoScratch(BadInput):
    pass


def scratch(root):
    """The agent's scratch folder T, absolute, made (0700) when missing: <R>/.git/sapp-it-support, or in a worktree
    <main>/.git/worktrees/<name>/sapp-it-support, the same folder `git rev-parse --git-path sapp-it-support` names and the only
    layouts hook.py takes as scratch. Never through a link: not <R>/.git, not T; no other layout (submodule, a gitdir elsewhere)."""
    dot = os.path.join(root, ".git")
    if os.path.islink(dot):
        raise NoScratch(".git is a link")
    if os.path.isdir(dot):
        gitdir, shape = dot, [".git"]
    elif os.path.isfile(dot):
        try:
            with open(dot, encoding="utf-8", errors="replace") as f:
                line = f.readline().strip()
        except OSError as e:
            raise NoScratch(".git file (%s)" % e.__class__.__name__)
        if not line.startswith("gitdir:"):
            raise NoScratch(".git file")
        gitdir, shape = os.path.join(root, line[len("gitdir:"):].strip()), [".git", "worktrees", None]
    else:
        raise NoScratch("no .git")
    for form in (os.path.normpath(gitdir), os.path.realpath(gitdir)):
        tail = form.replace("\\", "/").split("/")[-len(shape):]
        if len(tail) != len(shape) or any(want is not None and got != want for got, want in zip(tail, shape)) or "" in tail:
            raise NoScratch("gitdir " + os.path.basename(form))
    gitdir = os.path.normpath(gitdir)
    if os.path.islink(gitdir) or not os.path.isdir(gitdir):
        raise NoScratch("gitdir is no folder")
    t = os.path.join(gitdir, SCRATCH)
    try:
        os.mkdir(t, 0o700)  # does not follow a link at t: an existing link fails here and is refused below
    except FileExistsError:
        pass
    except OSError as e:
        raise NoScratch(e.__class__.__name__)
    if not stat.S_ISDIR(os.lstat(t).st_mode):
        raise NoScratch(SCRATCH + " is no folder")
    return t


def write(root, path, text):
    """Write a file the agent named (in T), making T first when it is missing; never through a link at the file or its folder."""
    folder = os.path.dirname(os.path.abspath(path))
    if os.path.islink(folder):
        raise NoScratch(os.path.basename(folder) + " is a link")
    if not os.path.isdir(folder):
        scratch(root)
    try:
        # shortcut: Windows has no O_NOFOLLOW, so a link planted in T is followed there; hook.py still checks each path named
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except OSError as e:
        raise BadInput("%s (%s)" % (os.path.basename(path), e.__class__.__name__))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError as e:
        raise BadInput("%s (%s)" % (os.path.basename(path), e.__class__.__name__))


def read_json(path):
    try:
        vals = itlib.json_values(read(path))
    except ValueError:
        raise BadInput("%s is not JSON" % os.path.basename(path))
    if not vals:
        raise BadInput("%s is empty" % os.path.basename(path))
    return vals[0]


def pages(path, key):
    """The items under key of every JSON object in the file (`gh api --paginate` prints one object per page)."""
    try:
        vals = itlib.json_values(read(path))
    except ValueError:
        raise BadInput("%s is not JSON" % os.path.basename(path))
    if not vals or not all(isinstance(v, dict) and isinstance(v.get(key), list) for v in vals):
        raise BadInput("%s has no %s" % (os.path.basename(path), key))
    return [x for v in vals for x in v[key] if isinstance(x, dict)]


def paths_of(text):
    """Paths from `git diff --name-only -z` (NUL-separated) or one per line."""
    return [p for p in re.split(r"[\0\n]", text) if p.strip()]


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


def branch_name(topic, now=None):
    now = now or datetime.datetime.now()
    s = unicodedata.normalize("NFKD", topic.replace("đ", "d").replace("Đ", "D"))
    s = re.sub(r"[^a-z0-9]+", "-", "".join(c for c in s if not unicodedata.combining(c)).lower()).strip("-")[:40].strip("-")
    # shortcut: the minute keeps names apart; two branches on one topic within one minute collide and git switch -c says so
    return "work/%s-%s" % (now.strftime("%Y-%m-%d-%H%M"), s or "viec")


class Helper:
    def __init__(self, root):
        self.root = root
        self.cfg = itlib.config(root)
        self.lang = self.cfg["language"]

    def t(self, key, *a):
        m = M[self.lang][key]
        return m % a if a else m

    def out(self, verdict, key, *a):
        return "%s\nsay: %s" % (verdict, self.t(key, *a))

    def hits(self, paths):
        """Paths that need IT review; a list that cannot be read counts as all of them (send it to IT rather than guess)."""
        try:
            globs = itlib.deny_globs(self.root, self.cfg)
        except itlib.Fail:
            return paths or ["?"]
        return [p for p in paths if itlib.dangerous(p, globs)]

    def who(self):
        return " ".join("@" + r for r in self.cfg["it_reviewers"]) or self.t("it")

    def info(self, a):
        main = self.cfg["default_branch"] or (a.remote_head or "").strip().split("/", 1)[-1] or "main"
        return "\n".join(["marked: %s" % ("yes" if self.cfg["marked"] else "no"), "language: %s" % self.lang,
                          "main: %s" % main, "repo: %s" % itlib.repo_of(a.origin), "it_contact: %s" % self.cfg["it_contact"], "it_reviewers: %s" % self.who(),
                          "scratch: %s" % scratch(self.root)])

    def save(self, a):
        ch = parse_status(read(a.status))
        if not ch:
            return self.out("nothing", "nothing")
        bad = [p for xy, p in ch if "U" in xy or xy in ("AA", "DD")]
        if bad:
            return self.out("conflict", "conflict", ", ".join(bad[:10]))
        b, why = a.branch.strip(), None
        if not b or b == "HEAD":
            why = "detached"
        elif b.casefold() in {a.main.casefold(), "main", "master"}:
            why = "main"
        elif a.prs:
            prs = read_json(a.prs)
            if not isinstance(prs, list):
                raise BadInput("the PR list is not a list")
            prs = sorted(prs, key=lambda p: (str(p.get("state")).casefold() != "open", -int(p.get("number", 0))))
            if prs and str(prs[0].get("state")).casefold() != "open":
                why = "done"
            elif prs and any(isinstance(lb, dict) and lb.get("name") == itlib.LABEL for lb in prs[0].get("labels") or []):
                why = "wait"
        if why:
            return self.out("new-branch " + why, "new-branch", self.t("why_" + why))
        return self.out("commit-here", "commit-here", b)

    def prepare_pr(self, a):
        hits = self.hits(paths_of(read(a.paths)))
        body = self.t("pr_body", a.summary.strip() or "-", "x" if hits else " ", ", ".join(hits[:10]) or "-",
                      " " if hits else "x")
        write(self.root, a.body_out, body)
        if not hits:
            return self.out("normal", "normal")
        if a.comment_out:
            self.write_comment(a.comment_out, hits)
        return "%s\n%s" % (self.out("dangerous", "dangerous", ", ".join(hits[:5]), self.cfg["it_contact"]),
                           "\n".join(hits[:20]))

    def write_comment(self, path, hits):
        write(self.root, path, MARK + "\n" + self.t("it_comment", self.who(), ", ".join(hits[:10])) + "\n")

    def merge_plan(self, a):
        v = read_json(a.view)
        if not isinstance(v, dict):
            raise BadInput("the PR view is not an object")
        if v.get("state") != "open":
            return self.out("not-open", "not-open")
        head = str((v.get("head") or {}).get("sha") or "")
        if not re.match(r"^[0-9a-f]{40}$", head) or head != a.local_head.strip():
            return self.out("send-first", "send-first")
        hits = self.hits(paths_of(read(a.paths)))
        if hits:
            labelled = any(isinstance(lb, dict) and lb.get("name") == itlib.LABEL for lb in v.get("labels") or [])
            if a.comment_out and not labelled:
                self.write_comment(a.comment_out, hits)
            return self.out("wait-it" + ("" if labelled else " call-it"), "wait-it", ", ".join(hits[:5]),
                            self.cfg["it_contact"])
        bad, wait = [], []
        for r in pages(a.checks, "check_runs"):  # a check-run: status queued/in_progress/completed, then its conclusion
            if r.get("status") != "completed":
                wait.append(str(r.get("name")))
            elif r.get("conclusion") not in ("success", "neutral", "skipped"):
                bad.append(str(r.get("name")))
        for r in pages(a.statuses, "statuses"):  # a commit status: pending/success/failure/error
            if r.get("state") != "success":
                (wait if r.get("state") == "pending" else bad).append(str(r.get("context")))
        if bad:
            return self.out("checks-fail", "checks-fail", ", ".join(bad[:5]), self.cfg["it_contact"])
        if wait:
            return self.out("checks-wait", "checks-wait", ", ".join(wait[:5]))
        if v.get("mergeable") is False:
            return self.out("conflict", "conflict-pr")
        if v.get("mergeable") is not True:  # null while GitHub still works it out
            return self.out("unknown", "unknown")
        return self.out("merge " + head, "merge")

    def push_error(self, a):
        if push_behind(read(a.file)):
            return self.out("behind", "behind")
        return self.out("unknown", "push-unknown", self.cfg["it_contact"])

    def report_secret(self, _a):
        return self.out("stop", "secret_report", self.cfg["it_contact"])


def main(argv):
    p = argparse.ArgumentParser(prog="helper.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("info")
    s.add_argument("--root", required=True)
    s.add_argument("--remote-head")
    s.add_argument("--origin")
    s = sub.add_parser("save")
    for k in ("--root", "--branch", "--main", "--status"):
        s.add_argument(k, required=True)
    s.add_argument("--prs")
    s = sub.add_parser("branch-name")
    s.add_argument("--topic", required=True)
    s = sub.add_parser("prepare-pr")
    for k in ("--root", "--paths", "--summary", "--body-out"):
        s.add_argument(k, required=True)
    s.add_argument("--comment-out")
    s = sub.add_parser("merge-plan")
    for k in ("--root", "--view", "--checks", "--statuses", "--paths", "--local-head"):
        s.add_argument(k, required=True)
    s.add_argument("--comment-out")
    s = sub.add_parser("push-error")
    s.add_argument("--file", required=True)
    s.add_argument("--root", default=".")
    s = sub.add_parser("report-secret")
    s.add_argument("--root", required=True)
    a = p.parse_args(argv)
    if a.cmd == "branch-name":
        print(branch_name(a.topic))
        return 0
    h = Helper(os.path.abspath(a.root))
    try:
        print(getattr(h, a.cmd.replace("-", "_"))(a))
        return 0
    except BadInput as e:
        print("bad-input\nsay: " + h.t("no_scratch" if isinstance(e, NoScratch) else "bad_input", e, h.cfg["it_contact"]))
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
