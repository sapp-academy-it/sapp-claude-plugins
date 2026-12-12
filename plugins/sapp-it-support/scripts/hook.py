#!/usr/bin/env python3
"""PreToolUse hook (matcher "Bash") of the sapp-it-support plugin, installed on every staff machine.

(a) In every repo: `git add`/`git stage`/`git commit` that would put a file looking like a secret, or one over 50 MB, into a commit
    is blocked.
(b) Only where the repo's git root holds .vibemaestro/it-support.json (the marker IT's repo setup writes), and for every call of
    the it-support agent: no merge of a PR touching IT-review paths without an IT approval on its head, no push to the main
    branch, no force-push, no GitHub writes by `gh api`/curl, no indirect command that mentions git/gh in a form this file cannot
    read exactly. The it-support agent may run only git, gh, the plugin's helper and a few read-only commands, and never merges a
    PR that touches IT-review paths.

A Bash command that does not name git, gh, curl, wget or a web cmdlet passes at once. Exit 0 lets the call through; exit 2 blocks
it, the reason on stderr. Fail open: bad input, a crash or a missing Python lets the call through, because this hook runs for
everyone and must never stop work that has nothing to do with Git; the repo's own guard (layer 2) is the one that fails closed.
Known limit: a program Claude writes and runs can still reach GitHub with the user's token. Python 3.9+, standard library only.
"""
import json
import os
import re
import subprocess
import sys
import unicodedata

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import itlib  # noqa: E402

AGENTS = {"it-support", "sapp-it-support:it-support"}
GH_TIMEOUT = 20

# a command naming none of these words, as whole words after quotes and escapes are dropped, is not this hook's business
MENTION = re.compile(r"(?<![a-z0-9])(?:git|gh|curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)(?![a-z0-9])")
STAGES = re.compile(r"(?<![a-z0-9])(?:add|stage|commit)(?![a-z0-9])")
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "mksh", "fish", "busybox", "pwsh", "powershell", "cmd", "csh", "tcsh"}
INTERPRETERS = {"python", "python3", "py", "node", "nodejs", "deno", "bun", "perl", "ruby", "php", "osascript", "rscript", "lua",
                "tclsh", "wish", "jshell", "groovy", "julia"}
WEB = {"curl", "wget", "http", "https", "xh", "httpie", "aria2c", "invoke-webrequest", "iwr", "invoke-restmethod", "irm",
       "start-bitstransfer", "lwp-request", "fetch"}
NEVER = {"eval", "source", ".", "alias", "unalias", "function", "trap", "enable", "hash", "sudo", "doas", "su", "runas",
         "invoke-expression", "iex", "start-process", "saps", "invoke-command", "icm", "start-job", "watch", "parallel",
         "script", "expect", "at", "batch", "crontab", "schtasks", "git-receive-pack", "git-upload-pack", "hub"}
WRAPPERS = {"env", "command", "builtin", "exec", "nohup", "time", "timeout", "nice", "stdbuf", "ionice", "chronic"}
READ_ONLY = {"cat", "head", "tail", "less", "more", "ls", "dir", "grep", "egrep", "fgrep", "rg", "wc", "file", "stat", "diff",
             "cmp", "sha256sum", "sha1sum", "md5sum", "jq", "tree", "test", "[", "echo", "printf", "realpath", "readlink",
             "basename", "dirname", "pwd", "true", "false"}
AGENT_HEADS = READ_ONLY | {"git", "gh", "mkdir", "cd"}
PY_MODULES = {"pytest", "unittest", "json.tool", "venv", "doctest", "py_compile", "compileall"}
# words that let a program start another program, reach the network or GitHub, or decode hidden text; a data script has none
SCRIPT_WORDS = ("gh", "git", "merge", "push", "subprocess", "system", "popen", "exec", "spawn", "child_process", "shell",
                "eval", "b64", "base64", "codecs", "urllib", "request", "http", "socket", "github", "__import__",
                "importlib", "getattr", "ctypes", "fetch", "token", "claude", "vibemaestro", "pty", "marshal", "pickle")
SAFE_GIT = {"add", "blame", "branch", "checkout", "cherry-pick", "clean", "clone", "commit", "describe", "diff", "fetch", "grep",
            "help", "init", "log", "ls-files", "ls-remote", "merge", "merge-base", "mv", "pull", "rebase", "reflog", "remote",
            "reset", "restore", "revert", "rev-list", "rev-parse", "rm", "shortlog", "show", "stage", "stash", "status",
            "switch", "tag", "version", "worktree", "config", "check-ignore", "cat-file", "diff-tree", "symbolic-ref",
            "show-ref", "lfs", "push"}
GIT_RUNS = ("--upload-pack", "--receive-pack", "--exec", "--config", "--template", "--ext-diff", "--extcmd", "--tool")
GIT_CONFIG_OK = {"user.name", "user.email", "pull.rebase", "push.autosetupremote", "init.defaultbranch", "core.autocrlf",
                 "core.quotepath", "core.longpaths"}
PUSH_FLAGS = {"-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--porcelain", "-n", "--dry-run", "--progress",
              "--no-progress", "--no-verify", "--verify", "--atomic", "--no-atomic", "--follow-tags", "--no-follow-tags",
              "--tags"}
COMMIT_VALUE = {"-m", "--message", "-F", "--file", "-C", "--reuse-message", "-c", "--reedit-message", "-t", "--template",
                "--author", "--date", "--fixup", "--squash", "--cleanup", "--trailer"}
COMMIT_MORE = {"--all", "--include", "--only", "--interactive", "--patch", "--pathspec-from-file"}
GH = {"pr": {"view", "list", "status", "checks", "diff", "create", "comment", "edit", "ready", "close", "reopen", "checkout",
             "merge", "review"},
      "issue": {"view", "list", "status", "create", "comment"}, "repo": {"view", "clone", "list"},
      "auth": {"status", "login", "setup-git"}, "label": {"list", "create"}, "run": {"list", "view", "watch"},
      "workflow": {"list", "view"}, "release": {"list", "view"}, "search": None, "browse": None, "status": None, "api": None}
MERGE_VALUE = {"-R", "--repo", "--match-head-commit", "-b", "--body", "-t", "--subject", "-F", "--body-file", "-A",
               "--author-email"}
MERGE_BOOL = {"-s", "--squash", "-m", "--merge", "-r", "--rebase", "-d", "--delete-branch"}
API_VALUE = {"-X", "--method", "-H", "--header", "-q", "--jq", "-t", "--template", "--cache", "--hostname", "-p", "--preview"}
API_BOOL = {"--paginate", "--slurp", "-i", "--include", "--silent", "--verbose"}
API_FIELD = {"-f", "-F", "--field", "--raw-field"}

MSG = {
    "vi": {
        "head": "Bị rào của IT chặn: ",
        "unclear": "lệnh không rõ ràng, hãy viết lệnh thẳng (không biến, không lồng lệnh, không bí danh, không script tự viết). "
                   "Muốn lưu việc hay gửi lên GitHub thì nói \"nhờ it-support lưu việc\" để agent it-support làm",
        "unclear_why": " — chỗ không đọc được: %s",
        "secret": "chưa lưu được vì file %s trông như có mật khẩu, khoá hay token. Đừng đưa file này lên GitHub: thêm tên nó vào "
                  "file .gitignore (hoặc chuyển nó ra khỏi thư mục repo) rồi lưu lại. Nếu file này đã lỡ lên GitHub, nhắn IT "
                  "ngay qua %s",
        "big": "chưa lưu được vì file %s lớn hơn 50 MB, quá lớn để đưa lên GitHub. Để file ở chỗ khác (ổ chung, Google Drive), "
               "thêm tên nó vào file .gitignore rồi lưu lại; cần thì hỏi IT qua %s",
        "merge": "PR #%s chạm vùng cần IT duyệt (%s) mà chưa có người duyệt IT (%s) bấm Approve trên bản mới nhất. Không merge, "
                 "không tìm đường khác: nhờ agent it-support gửi PR cho IT rồi làm việc khác trong lúc chờ",
        "agent_merge": "PR #%s chạm vùng cần IT duyệt (%s): agent it-support không bao giờ merge PR này, kể cả khi IT đã "
                       "Approve; IT sẽ merge",
        "head_missing": "merge phải kèm --match-head-commit <sha của commit đầu PR>; agent it-support tự thêm",
        "head_moved": "PR #%s vừa có commit mới (%s) khác commit đã kiểm; kiểm lại rồi mới merge",
        "files": "PR #%s có %s file nhưng chỉ đọc được %s; nhờ IT merge PR này",
        "push_main": "không đẩy thẳng lên nhánh chính (%s); nhờ agent it-support tạo PR",
        "force": "không đẩy ép (force), không xoá hay đẩy hàng loạt nhánh (%s)",
        "github_write": "không ghi lên GitHub bằng đường này (%s); việc GitHub đi qua agent it-support",
        "error": "rào của IT không kiểm được lệnh này (%s) nên chặn cho an toàn. Thử lại sau; nếu lặp lại, nhờ agent it-support "
                 "kiểm tra lỗi hoặc nhắn IT",
        "agent": "agent it-support chỉ chạy git, gh, script trợ giúp của plugin và vài lệnh chỉ đọc, viết thẳng (không biến, "
                 "không lồng lệnh); lệnh này không được: %s",
        "it": "IT",
    },
    "en": {
        "head": "Blocked by the IT guard: ",
        "unclear": "the command is not clear; write it plainly (no variables, no nested commands, no aliases, no ad-hoc scripts). "
                   "To save or send work, say \"ask it-support to save my work\" and the it-support agent does it",
        "unclear_why": " — could not read: %s",
        "secret": "not saved: %s looks like it holds a password, key or token. Do not put it on GitHub: add its name to the "
                  ".gitignore file (or move it out of the repo folder), then save again. If it already reached GitHub, message IT "
                  "now via %s",
        "big": "not saved: %s is over 50 MB, too big for GitHub. Keep it elsewhere (shared drive, Google Drive), add its name to "
               ".gitignore, then save again; ask IT via %s if needed",
        "merge": "PR #%s touches paths that need IT review (%s) and no IT reviewer (%s) approved its latest commit. Do not merge "
                 "and do not look for another way: ask the it-support agent to send it to IT, then work on something else",
        "agent_merge": "PR #%s touches paths that need IT review (%s): the it-support agent never merges it, even after an IT "
                       "approval; IT merges it",
        "head_missing": "a merge needs --match-head-commit <the PR head sha>; the it-support agent adds it",
        "head_moved": "PR #%s got a new commit (%s) after the check; check again before merging",
        "files": "PR #%s has %s files but only %s could be read; ask IT to merge it",
        "push_main": "no direct push to the main branch (%s); ask the it-support agent to open a PR",
        "force": "no force-push, no branch deletion or mass push (%s)",
        "github_write": "no writes to GitHub this way (%s); GitHub work goes through the it-support agent",
        "error": "the IT guard could not check this command (%s), so it blocks to stay safe. Try again later; if it repeats, ask "
                 "the it-support agent to troubleshoot or message IT",
        "agent": "the it-support agent runs only git, gh, the plugin's helper and a few read-only commands, written plainly (no "
                 "variables, no nested commands); not allowed: %s",
        "it": "IT",
    },
}


class Block(Exception):
    pass


class Unclear(Exception):
    pass


def flat(cmd):
    return re.sub(r"[\"'\\^`]", "", cmd).lower()


def mentions(cmd):
    return bool(MENTION.search(flat(cmd)))


def run(args, cwd=None, timeout=GH_TIMEOUT):
    """(rc, stdout, stderr); rc 127 when the program cannot start, 124 on timeout."""
    try:
        p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, stdin=subprocess.DEVNULL)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", "%s not found" % args[0]
    except subprocess.TimeoutExpired:
        return 124, "", "%s timed out" % args[0]
    except OSError as e:
        return 126, "", str(e)


def gh_json(args, cwd=None):
    rc, out, err = run(["gh"] + args, cwd=cwd)
    if rc != 0:
        raise itlib.Fail("gh %s failed: %s" % (args[0], (err or out).strip()[:200]))
    try:
        vals = itlib.json_values(out)
    except ValueError:
        raise itlib.Fail("gh %s printed no JSON" % args[0])
    if not vals:
        raise itlib.Fail("gh %s printed nothing" % args[0])
    return vals


def gh_list(endpoint, cwd=None):
    """Every item of a paginated REST list."""
    items = []
    for page in gh_json(["api", "--paginate", endpoint], cwd=cwd):
        if not isinstance(page, list):
            raise itlib.Fail("gh api %s did not print a list" % endpoint.split("?")[0])
        items += page
    return items


def pr_facts(selector, repo, cwd=None):
    """{number, repo, head, author, files, changed, reviews} of a PR, from the REST API (renames carry their old path)."""
    args = ["pr", "view"] + ([selector] if selector else []) + (["-R", repo] if repo else []) + ["--json", "number,url"]
    v = gh_json(args, cwd=cwd)[0]
    m = re.match(r"^https://[^/]+/([^/]+/[^/]+)/pull/(\d+)$", v.get("url", "") if isinstance(v, dict) else "")
    if not m or str(v.get("number")) != m.group(2):
        raise itlib.Fail("gh pr view printed no PR url")
    full, n = m.group(1), m.group(2)
    pull = gh_json(["api", "repos/%s/pulls/%s" % (full, n)], cwd=cwd)[0]
    files = gh_list("repos/%s/pulls/%s/files?per_page=100" % (full, n), cwd=cwd)
    reviews = gh_list("repos/%s/pulls/%s/reviews?per_page=100" % (full, n), cwd=cwd)
    try:
        return {"number": int(n), "repo": full, "head": pull["head"]["sha"], "author": pull["user"]["login"],
                "changed": pull["changed_files"], "files": files, "reviews": reviews}
    except (KeyError, TypeError):
        raise itlib.Fail("the PR's API answer lacks a field")


def dry_run_paths(out):
    """The files `git add --dry-run` lists as added (`add '<root-relative path>'`, unquoted), or None on a line it cannot read."""
    paths = []
    for line in out.splitlines():
        m = re.match(r"^(add|remove) '(.*)'$", line)
        if not m:
            return None
        if m.group(1) == "add":
            paths.append(m.group(2))
    return paths


def nul_list(out):
    return [p for p in out.split("\0") if p]


class Guard:
    def __init__(self, home=None, agent=False):
        self.home, self.agent, self.lang, self.roots, self.seen_strict = home, agent, "vi", {}, False

    def say(self, key, *args):
        m = MSG[self.lang][key]
        return m % args if args else m

    def block(self, key, *args):
        raise Block(self.say(key, *args))

    # ---------------------------------------------------------------- entry

    def decide(self, d):
        """Raise Block to block; return to let the call through (also on any input this hook cannot read: fail open)."""
        if not isinstance(d, dict) or d.get("tool_name") != "Bash":
            return
        ti, cwd = d.get("tool_input"), d.get("cwd")
        cmd = ti.get("command") if isinstance(ti, dict) else None
        if not isinstance(cmd, str) or not isinstance(cwd, str) or not os.path.isabs(cwd):
            return
        self.agent = d.get("agent_type") in AGENTS
        if not self.agent and not mentions(cmd):
            return
        self.home = cwd
        self.lang = itlib.config(self.root(cwd))["language"]
        try:
            self.shell(cmd, cwd, 0)
        except itlib.Fail as e:
            self.block("error", str(e)[:200])
        except Unclear as e:
            if self.strict(cwd) or self.seen_strict:
                raise Block(self.say("unclear") + (self.say("unclear_why", e) if str(e) else ""))
            if STAGES.search(flat(cmd)):  # (a) on a command it cannot read: every file a commit could take
                root = self.root(cwd)
                if root:
                    self.screen(root, self.wide(root))

    def root(self, cwd):
        """The git root of cwd (cached), or None outside a repo."""
        cwd = cwd or self.home
        if cwd not in self.roots:
            rc, out, _ = run(["git", "-C", cwd, "rev-parse", "--show-toplevel"]) if cwd and os.path.isdir(cwd) else (1, "", "")
            self.roots[cwd] = os.path.normpath(out.strip()) if rc == 0 and out.strip() else None
        return self.roots[cwd]

    def strict(self, cwd):
        """(b) applies: the it-support agent anywhere, everyone else where the repo carries the IT marker."""
        return self.agent or itlib.marked(self.root(cwd))

    def cfg(self, cwd):
        return itlib.config(self.root(cwd))

    # ---------------------------------------------------------------- (a) secrets

    def stage(self, cwd, sub, args):
        root = self.root(cwd)
        if not root:
            return
        texts = [w.text for w in args]
        paths = None
        if not any(w.dynamic for w in args):
            paths = self.commit_paths(root, texts) if sub == "commit" else self.add_paths(cwd, texts)
        self.screen(root, self.wide(root) if paths is None else paths)

    def add_paths(self, cwd, texts):
        """What `git add <texts>` would add, from git's own dry run (root-relative), or None when it cannot say."""
        rc, out, _ = run(["git", "-C", cwd, "add", "--dry-run"] + texts, timeout=60)
        return dry_run_paths(out) if rc == 0 else None

    def commit_paths(self, root, texts):
        """Staged files, plus the tracked files with changes when the commit takes them too (-a, -i, -o, a pathspec)."""
        more, i = False, 0
        while i < len(texts):
            t = texts[i]
            if t == "--":
                more = more or i + 1 < len(texts)
                break
            if t.startswith("--"):
                k = t.split("=", 1)[0]
                more = more or k in COMMIT_MORE
                if "=" not in t and k in COMMIT_VALUE:
                    i += 1
            elif t.startswith("-") and len(t) > 1:
                for n, c in enumerate(t[1:]):
                    more = more or c in "aiop"
                    if c in "mFCct":
                        i += 1 if n == len(t) - 2 else 0  # the value is the next word, or the rest of this one
                        break
            else:
                more = True  # a pathspec
            i += 1
        rc, staged, _ = run(["git", "-C", root, "diff", "--cached", "--name-only", "-z", "--diff-filter=d"])
        if rc != 0:
            return None
        paths = nul_list(staged)
        if more:
            rc, changed, _ = run(["git", "-C", root, "diff", "--name-only", "-z", "--diff-filter=d"])
            if rc != 0:
                return None
            paths += nul_list(changed)
        return paths

    def wide(self, root):
        """Every file a commit could take: staged, tracked with changes, new and not ignored."""
        paths = []
        for args in (["diff", "--cached", "--name-only", "-z", "--diff-filter=d"], ["diff", "--name-only", "-z", "--diff-filter=d"],
                     ["ls-files", "-z", "-o", "--exclude-standard"]):
            rc, out, _ = run(["git", "-C", root] + args, timeout=60)
            if rc == 0:
                paths += nul_list(out)
        return paths

    def screen(self, root, paths):
        hit = itlib.secret_problem(root, paths)
        if hit:
            self.block(hit[0], hit[1], itlib.config(root)["it_contact"])

    # ---------------------------------------------------------------- shell

    def shell(self, cmd, cwd, depth):
        if depth > 3:
            raise Unclear("lồng quá sâu")
        if depth and not self.agent and not mentions(cmd):
            return
        for words, redirects in split(cmd):
            cwd = self.segment(words, redirects, cwd, depth)

    def segment(self, words, redirects, cwd, depth):
        strict = self.strict(cwd)
        self.seen_strict = self.seen_strict or strict
        if strict and any(r.dynamic for r in redirects):
            raise Unclear("chuyển hướng tới " + next(r.text for r in redirects if r.dynamic))
        for w in words:
            if re.match(r"(?i)^(?:GIT|GH|GITHUB)_[A-Z0-9_]*=", w.text) or re.match(r"(?i)^(?:GIT|GH|GITHUB)_", w.text) and \
                    words[0].text.casefold() in ("export", "set", "declare", "typeset", "readonly", "local", "setx"):
                raise Unclear("biến môi trường " + w.text.split("=")[0])
        i = 0
        while i < len(words) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[i].text) and not words[i].quoted_head:
            i += 1
        argv = self.unwrap(words[i:])
        if not argv:
            return cwd
        head = argv[0]
        if head.dynamic or any(c in head.text for c in "*?["):
            raise Unclear(head.text)
        name = os.path.basename(head.text.replace("\\", "/")).casefold()
        name = re.sub(r"\.(exe|cmd|bat|com|ps1)$", "", name)
        if self.agent and name not in AGENT_HEADS and not self.launcher(name, argv, cwd) and \
                not (name == "claude" and [w.text for w in argv[1:]] == ["--version"]):
            self.block("agent", " ".join(w.text for w in argv)[:120])
        if name in ("cd", "set-location", "sl", "chdir"):
            if len(argv) == 1:
                return os.path.expanduser("~")
            if argv[1].dynamic or len(argv) > 2 or argv[1].text == "-":
                return None
            t = os.path.expanduser(argv[1].text)
            return os.path.normpath(t if os.path.isabs(t) else os.path.join(cwd, t)) if cwd else None
        if name in ("pushd", "popd"):
            return None
        if name in NEVER:
            raise Unclear(name)
        if name == "git":
            return self.git(argv[1:], cwd)
        if name == "gh":
            if strict:
                self.gh(argv[1:], cwd)
            return cwd
        if name in WEB:
            if strict and any(w.dynamic or "github" in w.text.casefold() or w.text.startswith("@") or
                              w.text in ("-K", "--config") for w in argv[1:]):
                self.block("github_write", name)
            return cwd
        if name in SHELLS:
            self.run_shell(name, argv, cwd, depth)
            return cwd
        if strict and (name in INTERPRETERS or re.match(r"^(python|pypy)[0-9.]*$", name)):
            self.interpreter(argv, cwd)
            return cwd
        if strict and name == "find":
            for j, w in enumerate(argv):
                if w.text in ("-exec", "-execdir", "-ok", "-okdir"):
                    self.inner(argv[j + 1:])
            return cwd
        if strict and name == "xargs":
            rest = [w for w in argv[1:] if not w.text.startswith("-")]
            if rest:
                self.inner(rest)
            return cwd
        return cwd

    def inner(self, argv):
        """A command another program runs with arguments it fills in (find -exec, xargs): sensitive ones are unclear."""
        n = os.path.basename(argv[0].text.replace("\\", "/")).casefold() if argv else ""
        n = re.sub(r"\.(exe|cmd|bat|com|ps1)$", "", n)
        if not argv or argv[0].dynamic or n in SHELLS | INTERPRETERS | WEB | NEVER | {"git", "gh"} | WRAPPERS:
            raise Unclear(n or "find/xargs")

    def unwrap(self, argv):
        """Drop runners that only start the next word as a command (env, command, nohup, timeout...)."""
        while argv:
            n = re.sub(r"\.exe$", "", os.path.basename(argv[0].text.replace("\\", "/")).casefold())
            if n not in WRAPPERS or argv[0].dynamic:
                return argv
            rest = argv[1:]
            if n == "env":
                while rest and (rest[0].text.startswith("-") or "=" in rest[0].text):
                    if rest[0].text in ("-u", "--unset", "-C", "--chdir", "-S", "--split-string") or \
                            rest[0].text.startswith(("-S", "--split-string")):
                        raise Unclear("env " + rest[0].text)
                    rest = rest[1:]
            elif n == "timeout":
                while rest and rest[0].text.startswith("-"):
                    if rest[0].text in ("-s", "--signal", "-k", "--kill-after"):
                        rest = rest[1:]
                    rest = rest[1:]
                rest = rest[1:]  # the duration
            elif n == "nice":
                if rest and rest[0].text == "-n":
                    rest = rest[2:]
                elif rest and rest[0].text.startswith("-"):
                    rest = rest[1:]
            elif n in ("command", "builtin"):
                if rest and rest[0].text in ("-v", "-V"):
                    return []
                while rest and rest[0].text.startswith("-"):
                    rest = rest[1:]
            elif rest and rest[0].text.startswith("-"):
                raise Unclear(n + " " + rest[0].text)
            argv = rest
        return argv

    def launcher(self, name, argv, cwd):
        """`sh <plugin>/scripts/py.sh helper.py ...` or `python <plugin>/scripts/helper.py ...`: the agent's helper."""
        texts = [w.text for w in argv]
        if any(w.dynamic for w in argv):
            return False

        def at(p, f):
            full = p if os.path.isabs(p) else os.path.join(cwd or "", p)
            return bool(cwd or os.path.isabs(p)) and os.path.realpath(full) == os.path.realpath(os.path.join(HERE, f))
        if name in ("sh", "bash") and len(texts) >= 3 and at(texts[1], "py.sh") and texts[2] == "helper.py":
            return True
        if name in INTERPRETERS or re.match(r"^python[0-9.]*$", name):
            files = [t for t in texts[1:] if not t.startswith("-")]
            return bool(files) and at(files[0], "helper.py") and all(t in ("-I", "-B", "-3", "-E", "-s")
                                                                    for t in texts[1:texts.index(files[0])])
        return False

    def run_shell(self, name, argv, cwd, depth):
        if self.launcher(name, argv, cwd):
            return
        texts = [w.text for w in argv[1:]]
        if name in ("pwsh", "powershell", "cmd") and not any(t.casefold() in ("-c", "-command") for t in texts):
            raise Unclear(name)
        for j, t in enumerate(texts):
            tl = t.casefold()
            if tl in ("-c", "/c", "-command", "/k", "-commandwithargs") or re.match(r"^-[a-z]*c$", tl):
                if j + 1 >= len(texts) or argv[j + 2].dynamic or name == "cmd":
                    raise Unclear(name + " " + t)
                return self.shell(texts[j + 1], cwd, depth + 1)
            if tl.startswith(("-e", "-enc", "/e")) and name in ("pwsh", "powershell"):
                raise Unclear(name + " " + t)
            if tl.startswith("-") or tl.startswith("/") and name == "cmd":
                continue
            path = t if os.path.isabs(t) else os.path.join(cwd or "", t)
            if not cwd and not os.path.isabs(t):
                raise Unclear(t)
            try:
                with open(path, encoding="utf-8") as f:
                    text = f.read(262144 + 1)
            except (OSError, UnicodeDecodeError):
                raise Unclear(t)
            if len(text) > 262144:
                raise Unclear(t)
            return self.shell(text, cwd, depth + 1)
        raise Unclear(name)  # a shell with no command or file reads stdin

    def interpreter(self, argv, cwd):
        if self.launcher(os.path.basename(argv[0].text).casefold(), argv, cwd):
            return
        texts = [w.text for w in argv[1:]]
        code, j, label = None, 0, argv[0].text
        while j < len(texts):
            t = texts[j]
            if t in ("-c", "-e", "--eval", "-p", "--print", "-r", "-E"):
                if j + 1 >= len(texts) or argv[j + 2].dynamic:
                    raise Unclear(argv[0].text + " " + t)
                code, label = texts[j + 1], "%s %s" % (argv[0].text, t)
                break
            if t == "-m":
                if j + 1 < len(texts) and texts[j + 1] in PY_MODULES:
                    return
                raise Unclear(argv[0].text + " -m")
            if t in ("-X", "-W"):
                j += 2
                continue
            if t.startswith("-") and t != "-":
                j += 1
                continue
            if t == "-" or argv[j + 1].dynamic or (not cwd and not os.path.isabs(t)):
                raise Unclear(argv[0].text)
            try:
                with open(t if os.path.isabs(t) else os.path.join(cwd, t), encoding="utf-8") as f:
                    code = f.read(262144 + 1)
            except (OSError, UnicodeDecodeError):
                raise Unclear(t)
            label = t
            break
        if code is None or len(code) > 262144:
            raise Unclear(argv[0].text)
        low = unicodedata.normalize("NFKC", code).casefold()
        hit = [w for w in SCRIPT_WORDS if w in low]
        if hit:
            raise Unclear("%s (%s)" % (label, hit[0]))

    # ---------------------------------------------------------------- git

    def git(self, args, cwd):
        """The shell's cwd after this segment: `git -C` changes the directory of that one git only."""
        shell_cwd, i = cwd, 0
        while i < len(args) and args[i].text.startswith("-"):
            t = args[i].text
            if t == "-C" and i + 1 < len(args):
                if args[i + 1].dynamic or not cwd and not os.path.isabs(args[i + 1].text):
                    raise Unclear("git -C")
                cwd = os.path.normpath(os.path.join(cwd or "", os.path.expanduser(args[i + 1].text)))
                i += 2
                continue
            if t in ("--no-pager", "-P", "--paginate", "-p", "--no-replace-objects", "--literal-pathspecs",
                     "--no-optional-locks"):
                i += 1
                continue
            if t in ("--version", "--help", "-h"):
                return shell_cwd
            raise Unclear("git " + t)
        if i >= len(args):
            return shell_cwd
        sub, rest = args[i], args[i + 1:]
        if sub.dynamic:
            raise Unclear("git " + sub.text)
        s = sub.text.casefold()
        if s not in SAFE_GIT:
            raise Unclear("git " + sub.text)
        for w in rest:
            tl = w.text.casefold()
            if tl.startswith(GIT_RUNS) or (s == "clone" and tl in ("-u", "-c")) or (s == "rebase" and tl in ("-x",)):
                raise Unclear("git %s %s" % (s, w.text))
        if s == "lfs" and any(w.text.casefold() in ("push", "foreach", "run") for w in rest):
            raise Unclear("git " + s)
        if s == "config":
            keys = [w for w in rest if not w.text.startswith("-")]
            reads = {"--get", "--get-all", "--list", "-l", "--get-regexp", "--show-origin", "--show-scope"}
            if not any(w.text in reads for w in rest) and (not keys or keys[0].dynamic or
                                                             keys[0].text.casefold() not in GIT_CONFIG_OK):
                raise Unclear("git config")
        if s in ("add", "stage", "commit"):
            self.stage(cwd, s, rest)
        if s == "push" and self.strict(cwd):
            self.push(rest, cwd)
        return shell_cwd

    def protected_branches(self, cwd):
        b = self.cfg(cwd)["default_branch"]
        if not b:
            rc, out, _ = run(["git", "-C", cwd, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD"])
            b = out.strip().split("/", 1)[-1] if rc == 0 else ""
        return {x.casefold() for x in (b, "main", "master") if x}

    def push(self, args, cwd):
        pos = []
        for w in args:
            if w.dynamic:
                raise Unclear("git push " + w.text)
            if w.text.startswith("-"):
                if w.text not in PUSH_FLAGS:
                    self.block("force", w.text)
                continue
            pos.append(w.text)
        if not cwd:
            raise Unclear("git push (thư mục không rõ)")
        prot = self.protected_branches(cwd)
        refspecs = pos[1:]
        if not refspecs:
            branch = self.git_out(cwd, ["symbolic-ref", "--short", "-q", "HEAD"])
            if not branch or branch.casefold() in prot:
                self.block("push_main", branch or "HEAD")
            if self.git_out(cwd, ["config", "--get", "push.default"]).casefold() == "matching":
                self.block("push_main", "push.default=matching")
            if self.git_out(cwd, ["config", "--get-regexp", r"^remote\..*\.push$"]):
                self.block("push_main", "remote.*.push")
            up = self.git_out(cwd, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], ok_fail=True)
            if up and up.split("/", 1)[-1].casefold() in prot:
                self.block("push_main", up)
            return
        for r in refspecs:
            if r.startswith("+") or "*" in r:
                self.block("force", r)
            src, sep, dst = r.partition(":")
            if sep and not src:
                self.block("force", r)
            if not sep:
                dst = src
            if dst in ("HEAD", "@") or not dst:
                dst = self.git_out(cwd, ["symbolic-ref", "--short", "-q", "HEAD"])
            d = re.sub(r"^refs/heads/", "", dst, flags=re.I).casefold()
            if not d or d.split("/")[-1] in prot or d.startswith("refs/") and not d.startswith("refs/tags/"):
                self.block("push_main", dst or "HEAD")

    def git_out(self, cwd, args, ok_fail=False):
        rc, out, err = run(["git", "-C", cwd] + args)
        if rc != 0 and not ok_fail and not (rc == 1 and args[0] == "config"):
            if args[0] == "symbolic-ref":
                return ""
            self.block("error", "git " + args[0])
        return out.strip() if rc == 0 else ""

    # ---------------------------------------------------------------- gh

    def gh(self, args, cwd):
        if not args:
            return
        if args[0].dynamic:
            raise Unclear("gh " + args[0].text)
        top = args[0].text.casefold()
        if top in ("--version", "--help", "help", "version"):
            return
        if top not in GH:
            raise Unclear("gh " + args[0].text)
        if top == "api":
            return self.api(args[1:])
        rest, repo = args[1:], None
        while rest and rest[0].text in ("-R", "--repo") and len(rest) > 1:
            if rest[1].dynamic:
                raise Unclear("gh -R")
            repo, rest = rest[1].text, rest[2:]
        if GH[top] is None:
            return
        if not rest or rest[0].dynamic or rest[0].text.casefold() not in GH[top]:
            raise Unclear("gh %s %s" % (top, rest[0].text if rest else ""))
        if top == "pr" and rest[0].text.casefold() == "merge":
            self.merge(rest[1:], repo, cwd)

    def merge(self, args, repo, cwd):
        sel, head, j = None, None, 0
        while j < len(args):
            w = args[j]
            if w.dynamic:
                raise Unclear("gh pr merge " + w.text)
            t, val = w.text, None
            if t.startswith("--") and "=" in t:
                t, val = t.split("=", 1)
            if t in MERGE_VALUE:
                if val is None:
                    if j + 1 >= len(args) or args[j + 1].dynamic:
                        raise Unclear("gh pr merge " + t)
                    val, j = args[j + 1].text, j + 1
                if t in ("-R", "--repo"):
                    repo = val
                if t == "--match-head-commit":
                    head = val
            elif t in MERGE_BOOL:
                pass
            elif t.startswith("-"):
                self.block("github_write", "gh pr merge " + t)
            elif sel is None:
                sel = t
            else:
                raise Unclear("gh pr merge " + t)
            j += 1
        if not cwd and not repo:
            raise Unclear("gh pr merge (thư mục không rõ)")
        if not head or not re.match(r"^[0-9a-f]{40}$", head.casefold()):
            self.block("head_missing")
        facts = pr_facts(sel, repo, cwd=cwd or self.home)
        if facts["head"].casefold() != head.casefold():
            self.block("head_moved", facts["number"], facts["head"][:7])
        if len(facts["files"]) != facts["changed"]:
            self.block("files", facts["number"], facts["changed"], len(facts["files"]))
        root = self.root(cwd)
        cfg = itlib.config(root)
        hits = itlib.danger_of(facts["files"], itlib.deny_globs(root, cfg))
        if hits and self.agent:
            self.block("agent_merge", facts["number"], ", ".join(hits[:5]))
        reviewers = itlib.logins(cfg)
        if hits and not itlib.it_approved(facts["reviews"], reviewers, facts["head"], facts["author"]):
            self.block("merge", facts["number"], ", ".join(hits[:5]),
                       ", ".join("@" + r for r in reviewers) or self.say("it"))

    def api(self, args):
        endpoint, fields, j = None, [], 0
        while j < len(args):
            w = args[j]
            if w.dynamic:
                raise Unclear("gh api " + w.text)
            t, val = w.text, None
            if t.startswith("--") and "=" in t:
                t, val = t.split("=", 1)
            if t in API_VALUE or t in API_FIELD or t == "--input":
                if val is None:
                    if j + 1 >= len(args) or args[j + 1].dynamic:
                        raise Unclear("gh api " + t)
                    val, j = args[j + 1].text, j + 1
                if t in ("-X", "--method") and val.casefold() != "get":
                    self.block("github_write", "gh api -X " + val)
                if t == "--input":
                    self.block("github_write", "gh api --input")
                if t in API_FIELD:
                    fields.append(val)
            elif t in API_BOOL:
                pass
            elif t.startswith("-"):
                raise Unclear("gh api " + t)
            elif endpoint is None:
                endpoint = t
            else:
                raise Unclear("gh api " + t)
            j += 1
        if endpoint is None:
            raise Unclear("gh api")
        if fields:
            if endpoint.strip("/").casefold() != "graphql":
                self.block("github_write", "gh api " + endpoint)
            for f in fields:
                v = f.split("=", 1)[-1]
                if v.startswith("@") or "mutation" in unicodedata.normalize("NFKC", f).casefold():
                    self.block("github_write", "gh api graphql mutation")


# -------------------------------------------------------------------- tokenizer

class Word:
    __slots__ = ("text", "dynamic", "quoted_head")

    def __init__(self):
        self.text, self.dynamic, self.quoted_head = "", False, False


def split(cmd):
    """[(words, redirects)] per simple command, splitting on ; & | && || newline ( ) and standalone { }. Each Word carries its text
    after quote removal and whether it holds an expansion ($VAR). Raises Unclear on anything it does not read exactly: command or
    process substitution, a here-document, an unclosed quote, brace expansion, a backslash-newline inside a word."""
    segs, words, redirects = [], [], []
    w, pending_redirect = None, False
    i, n = 0, len(cmd)

    def end_word():
        nonlocal w, pending_redirect
        if w is not None:
            if pending_redirect:
                redirects.append(w)
                pending_redirect = False
            elif w.text in ("{", "}") and not w.quoted_head:
                pass
            elif w.text == "!" and not words:
                pass
            else:
                words.append(w)
            w = None

    def end_seg():
        nonlocal words, redirects
        end_word()
        if pending_redirect:
            raise Unclear("chuyển hướng thiếu đích")
        if words or redirects:
            segs.append((words, redirects))
        words, redirects = [], []

    def cur():
        nonlocal w
        if w is None:
            w = Word()
        return w

    while i < n:
        c = cmd[i]
        if c in " \t":
            end_word()
            i += 1
        elif c in "\n;&|()":
            end_seg()
            i += 1
        elif c == "#" and w is None:
            while i < n and cmd[i] != "\n":
                i += 1
        elif c == "'":
            j = cmd.find("'", i + 1)
            if j < 0:
                raise Unclear("thiếu dấu nháy")
            x = cur()
            if not x.text:
                x.quoted_head = True
            x.text += cmd[i + 1:j]
            i = j + 1
        elif c == '"':
            x = cur()
            if not x.text:
                x.quoted_head = True
            i += 1
            while True:
                if i >= n:
                    raise Unclear("thiếu dấu nháy")
                c = cmd[i]
                if c == '"':
                    i += 1
                    break
                if c == "`" or (c == "$" and i + 1 < n and cmd[i + 1] == "("):
                    raise Unclear("lệnh lồng")
                if c == "$":
                    x.dynamic = True
                if c == "\\" and i + 1 < n and cmd[i + 1] in '$`"\\':
                    x.text += cmd[i + 1]
                    i += 2
                    continue
                if c == "\\" and i + 1 < n and cmd[i + 1] == "\n":
                    raise Unclear("xuống dòng trong chữ")
                x.text += c
                i += 1
        elif c == "\\":
            if i + 1 >= n:
                raise Unclear("dấu \\ cuối lệnh")
            if cmd[i + 1] == "\n":
                if w is not None:
                    raise Unclear("xuống dòng trong chữ")
                i += 2
                continue
            cur().text += cmd[i + 1]
            i += 2
        elif c == "`" or (c == "$" and i + 1 < n and cmd[i + 1] in "(") or (c in "<>" and i + 1 < n and cmd[i + 1] == "("):
            raise Unclear("lệnh lồng")
        elif c == "$":
            if i + 1 < n and cmd[i + 1] == "'":
                raise Unclear("$'...'")
            cur().dynamic = True
            cur().text += c
            i += 1
        elif c in "<>":
            if w is not None and re.fullmatch(r"\d+", w.text) and not w.quoted_head:
                w = None  # a file descriptor number before a redirection
            else:
                end_word()
            j = i
            while j < n and cmd[j] in "<>&|":
                j += 1
            op = cmd[i:j]
            if op.startswith("<<"):
                raise Unclear("here-document")
            i = j
            if op.endswith("&"):
                k = i
                while k < n and (cmd[k].isdigit() or cmd[k] == "-"):
                    k += 1
                if k > i:
                    i = k
                    continue
            pending_redirect = True
        elif c in "{}" and w is not None:
            raise Unclear("ngoặc nhọn trong chữ")
        else:
            cur().text += c
            i += 1
    end_seg()
    return segs



def main():
    try:
        d = json.loads(sys.stdin.buffer.read(4 * 1024 * 1024).decode("utf-8"))
    except Exception:
        return 0  # fail open: not this hook's input
    g = Guard()
    try:
        g.decide(d)
        return 0
    except Block as e:
        sys.stderr.write(g.say("head") + str(e) + "\n")
        return 2
    except Exception:  # fail open on its own failure: it runs for everyone and must not stop unrelated work
        return 0


if __name__ == "__main__":
    sys.exit(main())
