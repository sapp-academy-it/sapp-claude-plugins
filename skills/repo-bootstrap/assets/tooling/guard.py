#!/usr/bin/env python3
"""PreToolUse hook (matcher "*") of a repo set up by repo-bootstrap: Claude may not merge a PR that touches IT-review paths without
an IT approval on its head, push to the main branch, force-push, write to GitHub another way, or edit the IT config.

Reads the hook input on stdin. Exit 0 lets the call through; exit 2 blocks it, the reason on stderr (Claude reads it). Any error,
any input it cannot read, and any command it cannot fully classify blocks: fail closed. Wired with "onFailure": "block" through
py.sh, so a hook that cannot start blocks too (Claude Code 2.1.295+).

Shell commands (Bash, PowerShell, Monitor, any tool with a `command` string): a command that names none of the sensitive words
(git, gh, curl, a web cmdlet, a shell, an interpreter, `$`, ...) passes untouched. Otherwise it must split into plain words, segment
by segment, and every segment that runs git, gh, a web client, a shell or an interpreter must be a form this file recognises;
anything else ("lệnh không rõ ràng") blocks. Text scanning is not shell parsing: the parser accepts only what it reads exactly.
Known limit: a program Claude writes and runs (an npm script, a module a script imports) can still reach GitHub with the user's
token; the Actions workflow flags such a merge afterwards, and a paid plan plus CODEOWNERS is the server-side gate.
Python 3.9+, standard library only.
"""
import glob
import json
import os
import re
import sys
import unicodedata

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import itlib  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))  # <repo>/.claude/it-support/guard.py
FILE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SHELL_TOOLS = {"Bash", "PowerShell", "Monitor"}
PROTECTED_DIRS = (".claude", ".vibemaestro")
AGENT = "it-support"
AGENT_ALLOW = [["sh", ".claude/it-support/py.sh", "itsupport.py"], ["git", "status"], ["git", "diff", "--stat"],
               ["git", "log", "--oneline"], ["gh", "pr", "view"], ["gh", "pr", "checks"], ["gh", "auth", "status"],
               ["claude", "--version"]]
AGENT_UNSAFE = set(";&|<>`$\\(){}\n\r")

# substrings (after dropping quotes and escapes, case-folded) that send a command to the strict parser
SENSITIVE = ("git", "gh", "curl", "wget", "invoke-", "iwr", "irm", "http", "python", "py", "node", "deno", "bun", "perl", "ruby",
             "php", "sh", "cmd", "eval", "source", "exec", "alias", "base64", "claude", "vibemaestro", "merge", "push", "api",
             "token", "credential", "$", "`", "%", "<(", ">(", "*", "?", "[", "{")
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
             "basename", "dirname", "get-content", "gc", "type", "get-childitem", "gci"}
PY_MODULES = {"pytest", "unittest", "json.tool", "venv", "doctest", "py_compile", "compileall"}
# words that let a program start another program, reach the network or GitHub, or decode hidden text; a data script has none
SCRIPT_WORDS = ("gh", "git", "merge", "push", "subprocess", "system", "popen", "exec", "spawn", "child_process", "shell",
                "eval", "b64", "base64", "codecs", "urllib", "request", "http", "socket", "github", "__import__",
                "importlib", "getattr", "ctypes", "fetch", "token", "claude", "vibemaestro", "pty", "marshal", "pickle")
SAFE_GIT = {"add", "blame", "branch", "checkout", "cherry-pick", "clean", "clone", "commit", "describe", "diff", "fetch", "grep",
            "help", "init", "log", "ls-files", "ls-remote", "merge", "merge-base", "mv", "pull", "rebase", "reflog", "remote",
            "reset", "restore", "revert", "rev-list", "rev-parse", "rm", "shortlog", "show", "stash", "status", "switch", "tag",
            "version", "worktree", "config", "check-ignore", "cat-file", "diff-tree", "symbolic-ref", "show-ref", "lfs",
            "push"}
GIT_RUNS = ("--upload-pack", "--receive-pack", "--exec", "--config", "--template", "--ext-diff", "--extcmd", "--tool")
GIT_CONFIG_OK = {"user.name", "user.email", "pull.rebase", "push.autosetupremote", "init.defaultbranch", "core.autocrlf",
                 "core.quotepath", "core.longpaths"}
PUSH_FLAGS = {"-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--porcelain", "-n", "--dry-run", "--progress",
              "--no-progress", "--no-verify", "--verify", "--atomic", "--no-atomic", "--follow-tags", "--no-follow-tags",
              "--tags"}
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
MCP_WRITE = ("merge", "push", "update_ref", "create_ref", "create_or_update_file", "delete_file", "update_branch", "commit",
             "create_branch", "delete_branch", "fork")

MSG = {
    "vi": {
        "head": "Bị rào của IT chặn: ",
        "unclear": "lệnh không rõ ràng, hãy viết lệnh thẳng (không biến, không lồng lệnh, không bí danh, không script tự viết)",
        "unclear_why": " — chỗ không đọc được: %s",
        "merge": "PR #%s chạm vùng cần IT duyệt (%s) mà chưa có người duyệt IT (%s) bấm Approve trên bản mới nhất. Không merge, "
                 "không tìm đường khác: nhờ agent it-support gửi PR cho IT rồi làm việc khác trong lúc chờ",
        "head_missing": "merge phải kèm --match-head-commit <sha của commit đầu PR>; agent it-support tự thêm",
        "head_moved": "PR #%s vừa có commit mới (%s) khác commit đã kiểm; kiểm lại rồi mới merge",
        "files": "PR #%s có %s file nhưng chỉ đọc được %s; nhờ IT merge PR này",
        "push_main": "không đẩy thẳng lên nhánh chính (%s); nhờ agent it-support tạo PR",
        "force": "không đẩy ép (force), không xoá hay đẩy hàng loạt nhánh (%s)",
        "github_write": "không ghi lên GitHub bằng đường này (%s); việc GitHub đi qua agent it-support",
        "protected": "không sửa cấu hình IT (%s); cần đổi thì nhắn IT",
        "tampered": "cấu hình IT trên máy này đã bị sửa (%s). Dừng mọi việc và nhắn IT; đừng tự sửa lại",
        "error": "rào của IT không kiểm được (%s) nên chặn cho an toàn. Thử lại; nếu lặp lại, nhờ agent it-support gỡ lỗi "
                 "hoặc nhắn IT",
        "agent": "agent it-support chỉ chạy các lệnh: %s",
    },
    "en": {
        "head": "Blocked by the IT guard: ",
        "unclear": "the command is not clear; write it plainly (no variables, no nested commands, no aliases, no ad-hoc scripts)",
        "unclear_why": " — could not read: %s",
        "merge": "PR #%s touches paths that need IT review (%s) and no IT reviewer (%s) approved its latest commit. Do not merge "
                 "and do not look for another way: ask the it-support agent to send it to IT, then work on something else",
        "head_missing": "a merge needs --match-head-commit <the PR head sha>; the it-support agent adds it",
        "head_moved": "PR #%s got a new commit (%s) after the check; check again before merging",
        "files": "PR #%s has %s files but only %s could be read; ask IT to merge it",
        "push_main": "no direct push to the main branch (%s); ask the it-support agent to open a PR",
        "force": "no force-push, no branch deletion or mass push (%s)",
        "github_write": "no writes to GitHub this way (%s); GitHub work goes through the it-support agent",
        "protected": "the IT config is not to be edited (%s); message IT if it must change",
        "tampered": "the IT config on this machine was changed (%s). Stop and message IT; do not fix it yourself",
        "error": "the IT guard could not check this (%s), so it blocks to stay safe. Try again; if it repeats, ask the "
                 "it-support agent to troubleshoot or message IT",
        "agent": "the it-support agent may run only: %s",
    },
}


class Block(Exception):
    pass


class Unclear(Exception):
    pass


class Guard:
    def __init__(self, root, lang="vi", cfg=None):
        self.root, self.lang, self.cfg, self.globs = root, lang, cfg, None

    def say(self, key, *args):
        m = MSG[self.lang][key]
        return m % args if args else m

    def block(self, key, *args):
        raise Block(self.say(key, *args))

    # ---------------------------------------------------------------- entry

    def decide(self, d):
        if not isinstance(d, dict) or not isinstance(d.get("tool_name"), str):
            self.block("error", "hook input")
        tool, ti = d["tool_name"], d.get("tool_input")
        if not isinstance(ti, dict):
            self.block("error", "tool_input")
        kind = d.get("agent_type")
        if kind is not None and not isinstance(kind, str):
            self.block("error", "agent_type")
        cmd = ti.get("command")
        shell = tool in SHELL_TOOLS or (cmd is not None and not tool.startswith("mcp__"))
        if tool.startswith("mcp__"):
            return self.mcp(tool)
        if tool not in FILE_TOOLS and not shell:
            return
        self.cfg = itlib.load_config(self.root)
        self.lang = self.cfg["language"]
        self.untampered()
        if tool in FILE_TOOLS:
            p = ti.get("file_path", ti.get("notebook_path"))
            if not isinstance(p, str):
                self.block("error", "file_path")
            if self.protected_path(p, os.path.dirname(p)):
                self.block("protected", p)
            return
        if not isinstance(cmd, str):
            self.block("error", "command")
        cwd = d.get("cwd")
        if not isinstance(cwd, str) or not os.path.isabs(cwd):
            self.block("error", "cwd")
        if kind == AGENT or (kind or "").endswith(":" + AGENT):
            self.agent_allow(cmd)
        try:
            self.shell(cmd, cwd, 0)
        except itlib.Fail as e:
            self.block("error", str(e)[:200])
        except Unclear as e:
            raise Block(self.say("unclear") + (self.say("unclear_why", e) if str(e) else ""))

    def untampered(self):
        """Tracked files of the IT config changed in the work tree (by any means) block every later call."""
        rc, out, err = itlib.run(["git", "-C", self.root, "diff", "--name-only", "HEAD", "--"] + list(PROTECTED_DIRS))
        if rc != 0:
            self.block("error", "git diff: " + (err.strip()[:120] or str(rc)))
        if out.strip():
            self.block("tampered", ", ".join(out.split()[:5]))
        local = itlib.read_json(os.path.join(self.root, ".claude", "settings.local.json"))
        if isinstance(local, dict) and ("disableAllHooks" in local or "hooks" in local):
            self.block("tampered", ".claude/settings.local.json")

    def agent_allow(self, cmd):
        allowed = "; ".join(" ".join(a) for a in AGENT_ALLOW)
        if AGENT_UNSAFE & set(cmd) or not any(cmd == " ".join(a) or cmd.startswith(" ".join(a) + " ") for a in AGENT_ALLOW):
            self.block("agent", allowed)

    def mcp(self, tool):
        parts = tool.casefold().split("__")
        server, name = (parts[1] if len(parts) > 1 else ""), parts[-1]
        if name.startswith(("get", "list", "search", "read")):
            return
        if any(w in name for w in MCP_WRITE):
            self.block("github_write", tool)
        if "github" in server or "git" in server:
            self.block("github_write", tool)

    # ---------------------------------------------------------------- paths

    def protected_path(self, p, cwd):
        """True when p (absolute or relative to cwd) is inside <root>/.claude or <root>/.vibemaestro, by name or through a link,
        in any case, with the trailing dots, spaces, `:stream` or 8.3 short name a Windows disk accepts for the same folder."""
        full = p if os.path.isabs(p) else os.path.join(cwd or self.root, p)
        for cand in {os.path.normpath(full), os.path.realpath(full)}:
            for root in {os.path.normpath(self.root), os.path.realpath(self.root)}:
                try:
                    rel = os.path.relpath(cand, root)
                except ValueError:  # another drive
                    continue
                seg = rel.replace("\\", "/").split("/")[0]
                if seg == "..":
                    continue
                s = unicodedata.normalize("NFC", seg).split(":")[0].rstrip(" .").casefold()
                if s in PROTECTED_DIRS or re.match(r"^(claude|vibema)~\d", s):
                    return True
        return False

    def mentions_protected(self, word, cwd):
        w = unicodedata.normalize("NFC", word).casefold()
        if any(d in w for d in PROTECTED_DIRS):
            return True
        if any(c in word for c in "*?["):
            try:
                hits = glob.glob(word if os.path.isabs(word) else os.path.join(cwd or self.root, word))
            except (OSError, ValueError, re.error):
                return True
            return any(self.protected_path(h, cwd) for h in hits)
        return self.protected_path(word, cwd) if ("/" in word or "\\" in word or word.startswith(".")) else False

    # ---------------------------------------------------------------- shell

    def shell(self, cmd, cwd, depth):
        if depth > 3:
            raise Unclear("lồng quá sâu")
        flat = re.sub(r"[\"'\\^`]", "", unicodedata.normalize("NFKC", cmd)).casefold()
        if not any(w in flat for w in SENSITIVE) and "`" not in cmd:
            return
        for words, redirects in split(cmd):
            cwd = self.segment(words, redirects, cwd, depth)

    def segment(self, words, redirects, cwd, depth):
        for r in redirects:
            if r.dynamic or self.mentions_protected(r.text, cwd):
                if r.dynamic:
                    raise Unclear("chuyển hướng tới " + r.text)
                self.block("protected", r.text)
        for w in words:
            if re.match(r"(?i)^(?:GIT|GH|GITHUB)_[A-Z0-9_]*=", w.text) or re.match(r"(?i)^(?:GIT|GH|GITHUB)_", w.text) and \
                    words[0].text.casefold() in ("export", "set", "declare", "typeset", "readonly", "local", "setx"):
                raise Unclear("biến môi trường " + w.text.split("=")[0])
        i = 0
        while i < len(words) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[i].text) and not words[i].quoted_head:
            i += 1
        argv = words[i:]
        if not argv:
            if any(self.mentions_protected(w.text, cwd) for w in words):
                self.block("protected", words[0].text)
            return cwd
        argv = self.unwrap(argv)
        if not argv:
            return cwd
        head = argv[0]
        if head.dynamic or any(c in head.text for c in "*?["):
            raise Unclear(head.text)
        name = os.path.basename(head.text.replace("\\", "/")).casefold()
        name = re.sub(r"\.(exe|cmd|bat|com|ps1)$", "", name)
        if any(self.mentions_protected(w.text, cwd) for w in argv[1:]):
            ok = name in READ_ONLY or (name == "git" and len(argv) > 1 and argv[1].text in ("status", "diff", "log", "show",
                                                                                              "ls-files", "blame"))
            if not ok and not self.launcher(name, argv, cwd):
                self.block("protected", next(w.text for w in argv[1:] if self.mentions_protected(w.text, cwd)))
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
            self.gh(argv[1:], cwd)
            return cwd
        if name in WEB:
            if any(w.dynamic or "github" in w.text.casefold() or w.text.startswith("@") or
                   w.text in ("-K", "--config") for w in argv[1:]):
                self.block("github_write", name)
            return cwd
        if name in SHELLS:
            self.run_shell(name, argv, cwd, depth)
            return cwd
        if name in INTERPRETERS or re.match(r"^(python|pypy)[0-9.]*$", name):
            self.interpreter(argv, cwd)
            return cwd
        if name == "find":
            for j, w in enumerate(argv):
                if w.text in ("-exec", "-execdir", "-ok", "-okdir"):
                    self.inner(argv[j + 1:], cwd, depth)
            return cwd
        if name == "xargs":
            rest = [w for w in argv[1:] if not w.text.startswith("-")]
            if rest:
                self.inner(rest, cwd, depth)
            return cwd
        return cwd

    def inner(self, argv, cwd, depth):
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
        """`sh .claude/it-support/py.sh itsupport.py ...` or `python .claude/it-support/itsupport.py ...`: the it-support tool."""
        texts = [w.text for w in argv]
        tool = os.path.join(self.root, ".claude", "it-support")

        def at(p, f):
            full = p if os.path.isabs(p) else os.path.join(cwd or "", p)
            return bool(cwd or os.path.isabs(p)) and os.path.realpath(full) == os.path.realpath(os.path.join(tool, f))
        if name in ("sh", "bash") and len(texts) >= 3 and at(texts[1], "py.sh") and texts[2] == "itsupport.py":
            return not any(w.dynamic for w in argv)
        if (name in INTERPRETERS or re.match(r"^python[0-9.]*$", name)) and not any(w.dynamic for w in argv):
            files = [t for t in texts[1:] if not t.startswith("-")]
            return bool(files) and at(files[0], "itsupport.py") and all(t in ("-I", "-B", "-3", "-E", "-s")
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
        flat = unicodedata.normalize("NFKC", code).casefold()
        hit = [w for w in SCRIPT_WORDS if w in flat]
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
        if s in ("submodule", "bisect", "lfs") and any(w.text.casefold() in ("push", "foreach", "run") for w in rest):
            raise Unclear("git " + s)
        if s == "config":
            keys = [w for w in rest if not w.text.startswith("-")]
            reads = {"--get", "--get-all", "--list", "-l", "--get-regexp", "--show-origin", "--show-scope"}
            if not any(w.text in reads for w in rest) and (not keys or keys[0].dynamic or
                                                             keys[0].text.casefold() not in GIT_CONFIG_OK):
                raise Unclear("git config")
        if s == "push":
            self.push(rest, cwd)
        return shell_cwd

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
        prot = itlib.protected_branches(self.cfg)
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
        if not cwd:
            raise Unclear("git push (thư mục không rõ)")
        rc, out, err = itlib.run(["git", "-C", cwd] + args)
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
        facts = itlib.pr_facts(sel, repo, cwd=cwd or self.root)
        if facts["head"].casefold() != head.casefold():
            self.block("head_moved", facts["number"], facts["head"][:7])
        if len(facts["files"]) != facts["changed"]:
            self.block("files", facts["number"], facts["changed"], len(facts["files"]))
        hits = itlib.danger_of(facts["files"], self.deny_globs())
        if hits and not itlib.it_approved(facts["reviews"], self.cfg["it_reviewers"], facts["head"], facts["author"]):
            self.block("merge", facts["number"], ", ".join(hits[:5]), ", ".join("@" + r for r in self.cfg["it_reviewers"]))

    def deny_globs(self):
        if self.globs is None:
            self.globs = itlib.deny_globs(self.root)
        return self.globs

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
    lang = "vi"
    try:
        cfg = itlib.read_json(os.path.join(ROOT, itlib.CONFIG))
        if isinstance(cfg, dict) and cfg.get("language") in MSG:
            lang = cfg["language"]
    except Exception:
        pass
    g = Guard(ROOT, lang)
    try:
        raw = sys.stdin.buffer.read(4 * 1024 * 1024).decode("utf-8")
        d = json.loads(raw)
        g.decide(d)
        return 0
    except Block as e:
        msg = str(e)
    except (Unclear, itlib.Fail) as e:
        msg = g.say("error", str(e)[:200])
    except Exception as e:  # fail closed on anything else
        msg = g.say("error", e.__class__.__name__)
    sys.stderr.write(g.say("head") + msg + "\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
