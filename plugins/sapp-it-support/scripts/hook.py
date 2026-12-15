#!/usr/bin/env python3
"""PreToolUse hook of the sapp-it-support plugin: the hard rules, only in a repo whose root carries .vibemaestro/it-support.json
(the marker IT's repo setup writes), for every Claude session, main or agent. Paths outside a marked repo are never judged.

H1 no push to the main branch (the marker's default_branch, plus main and master): git itself says where a push lands
   (`git push --dry-run --porcelain` with the same arguments), so aliases, HEAD:main, push.default=upstream, remote.<r>.push and a
   remote under another name or a URL all come out as the real target.
H2 no force push, no deletion of a branch on GitHub (also by `gh pr merge -d` and `gh api` writes to git/refs, contents, merges).
H3 a push stands alone in its call, with no -c, --config-env or variable before it: an earlier command could change the branch
   or config after this check. Every other command may chain freely.
H4 no write into the repo's own .claude/ (except .claude/worktrees/), .vibemaestro/ or .git/ by Edit/Write or by shell.
H5 before `git commit` and `git push`: a scan of what is staged and of the commits a push sends, for text that looks like a secret.
H6 Claude does not merge a PR that touches IT-review paths (`gh pr merge`, `gh api -X PUT …/pulls/N/merge`, an MCP
   merge_pull_request tool); a merge pins the PR head it was checked at.
H7 an unreadable marker (or one without default_branch) blocks every push; IT files stay protected.

A command this file cannot read exactly is blocked only when it names a push, a merge or GitHub refs. Exit 0 lets the call
through silently; a block prints one Vietnamese line on stderr and exits BLOCK_EXIT (py.sh turns it into 2). The hook's own
failure lets the call through, except for a call in a marked repo that names a push, a merge or an IT folder.
Python 3.9+, standard library only.
"""
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import unicodedata

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import itlib  # noqa: E402

BLOCK_EXIT = 3  # py.sh turns it into 2; Python itself exits 2 when it cannot start a script, which must not block
FILE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
MCP_MERGE = re.compile(r"^mcp__.+__merge_pull_request$")
TIMEOUT = 60
CAP = 256 * 1024  # largest script file read

# a command that runs its arguments as a command; its options are skipped
WRAPPERS = {"env", "command", "builtin", "exec", "nohup", "time", "timeout", "nice", "stdbuf", "ionice", "chronic", "sudo",
            "doas", "setsid", "caffeinate", "unbuffer"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "mksh", "fish", "busybox", "pwsh", "powershell", "cmd", "csh", "tcsh"}
INTERPRETERS = {"python", "python3", "py", "pypy", "pypy3", "node", "nodejs", "deno", "bun", "perl", "ruby", "php", "lua",
                "osascript", "rscript", "tclsh", "julia", "groovy"}
WEB = {"curl", "wget", "http", "https", "xh", "httpie", "invoke-webrequest", "iwr", "invoke-restmethod", "irm"}
WEB_WRITE = re.compile(r"^(?:-X|--request|--method|-d|--data.*|--json|-F|--form.*|-T|--upload-file|--post-data|--post-file|"
                       r"--body-data|--body-file|-Method|-Body|-InFile)(?:=.*)?$|^-[a-zA-Z]*[XdFT]")
# programs whose path arguments are read, never written (H4 judges every other program's arguments)
READ_ONLY = {"cat", "head", "tail", "less", "more", "ls", "dir", "grep", "egrep", "fgrep", "rg", "wc", "file", "stat", "diff",
             "cmp", "sha256sum", "sha1sum", "md5sum", "jq", "tree", "test", "[", "echo", "printf", "realpath", "readlink",
             "basename", "dirname", "pwd", "true", "false", "du", "which", "type", "whereis", "printenv", "date", "id",
             "whoami", "uname", "cd", "pushd", "popd", "chdir", "set-location", "sl", "export", "set", "unset", "git", "gh"}
FIND_ACTS = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}
KEYWORDS = {"if", "then", "else", "elif", "fi", "do", "done", "while", "until", "for", "select", "case", "esac", "in", "!",
            "coproc", "{", "}", "[[", "]]", "function"}
GIT_KNOWN = {"add", "am", "apply", "archive", "bisect", "blame", "branch", "bundle", "cat-file", "check-ignore", "checkout",
             "cherry", "cherry-pick", "clean", "clone", "commit", "config", "count-objects", "describe", "diff", "diff-tree",
             "fetch", "for-each-ref", "format-patch", "fsck", "gc", "grep", "help", "init", "log", "ls-files", "ls-remote",
             "ls-tree", "merge", "merge-base", "mv", "name-rev", "notes", "pull", "push", "range-diff", "rebase", "reflog",
             "remote", "repack", "replace", "reset", "restore", "rev-list", "rev-parse", "revert", "rm", "send-pack",
             "http-push", "shortlog", "show", "show-ref", "sparse-checkout", "stage", "stash", "status", "submodule",
             "subtree", "switch", "symbolic-ref", "tag", "update-index", "update-ref", "var", "verify-commit", "verify-tag",
             "version", "whatchanged", "worktree", "lfs", "maintenance", "rerere", "credential", "mergetool", "difftool"}
# git commands whose path arguments land in the work tree (a checkout, a move, a new repo or config file there)
GIT_WRITES = {"rm", "mv", "checkout", "restore", "init", "clone", "worktree", "config", "clean"}
GIT_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env", "--super-prefix"}
PUSH_FLAGS = {"-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--progress", "--no-progress", "--no-verify",
              "--verify", "--atomic", "--no-atomic", "--porcelain", "-n", "--dry-run", "--tags", "--follow-tags",
              "--no-follow-tags", "--signed", "--no-signed", "--recurse-submodules=check", "--recurse-submodules=no"}
PUSH_FORCE = re.compile(r"^(?:--force.*|--mirror|--all|--branches|--prune|--delete|-[a-zA-Z]*[fd][a-zA-Z]*)$")
GH_TOPS = {"alias", "api", "attestation", "auth", "browse", "cache", "co", "codespace", "completion", "config", "extension",
           "gist", "gpg-key", "issue", "label", "org", "pr", "project", "release", "repo", "ruleset", "run", "search",
           "secret", "ssh-key", "status", "variable", "workflow", "agent-task", "copilot", "preview", "help", "version",
           "accessibility"}
MERGE_VALUE = {"-R", "--repo", "--match-head-commit", "-b", "--body", "-F", "--body-file", "-t", "--subject", "-A",
               "--author-email"}
API_VALUE = {"-X", "--method", "-H", "--header", "-q", "--jq", "-t", "--template", "--cache", "--hostname", "-p", "--preview",
             "--input", "-f", "-F", "--field", "--raw-field"}
API_REFS = re.compile(r"^repos/[^/]+/[^/]+/(?:git/refs|contents|merges|merge-upstream)(?:/|$)", re.I)
API_MERGE = re.compile(r"^repos/([^/]+/[^/]+)/pulls/(\d+)/merge/?$", re.I)
# a push, a merge or a GitHub ref write named in text the hook cannot read as a command
SENSITIVE = re.compile(r"(?<![\w-])(?:git\b.*\b(?:push|send-pack|http-push)|gh\b.*\bmerge|graphql)(?![\w-])|"
                       r"(?<![\w-])(?:send-pack|http-push)(?![\w-])|pulls/[^\s]*/merge|git/refs|/merges\b", re.S)
PUSH_WORD = re.compile(r"(?<![\w-])(?:push|send-pack|http-push|merge)(?![\w-])")
IT_TEXT = re.compile(r"(?i)(?:^|[\s/\\'\"=(])\.(?:claude|vibemaestro|git)(?:[/\\\s'\")]|$)")
SHORT = re.compile(r"^(?:claude|vibema|git)\w{0,2}~\d+$")  # a Windows 8.3 name of .claude, .vibemaestro or .git
TOKENS = re.compile(r"[^\s'\"(),;=`]+")

MSG = {
    "push_main": "không đẩy thẳng lên nhánh chính (%s); gửi việc qua PR (nói \"gửi lên\"), cần gì khác thì nhờ IT",
    "force": "không đẩy ép và không xoá nhánh trên GitHub (%s); cần thì nhờ IT",
    "push_flag": "lệnh đẩy có tuỳ chọn không được phép (%s); cần thì nhờ IT",
    "push_alone": "lệnh git push phải đứng riêng trong một lần chạy, không kèm lệnh khác, -c hay biến môi trường (%s)",
    "push_check": "không kiểm được lệnh đẩy này (%s) nên chưa đẩy; nếu lặp lại thì nhờ IT",
    "no_default": "dấu IT của repo không đọc được hoặc thiếu default_branch nên mọi lệnh đẩy bị chặn; nhờ IT",
    "it_files": "không sửa %s: đó là cấu hình IT của repo (.claude, .vibemaestro, .git); cần đổi thì nhờ IT",
    "secret": "%s trông như file mật khẩu hay khoá nên chưa lưu hay gửi; bỏ nó ra (thêm vào .gitignore) rồi làm lại, lỡ đưa lên rồi thì nhắn IT qua %s",
    "token": "%s có thứ trông như mật khẩu, khoá hay token nên chưa lưu hay gửi; xoá đoạn đó (đã lưu vào lịch sử thì nhờ IT gỡ) qua %s",
    "merge_it": "PR #%s chạm vùng cần IT duyệt (%s): Claude không merge PR này, IT sẽ merge",
    "merge_pin": "merge phải ghim commit đầu PR (--match-head-commit, hay trường sha) bằng đúng %s để chắc PR không đổi sau lúc kiểm",
    "merge_check": "không kiểm được PR này (%s) nên chưa merge; nhờ IT",
    "api_write": "không ghi nhánh trên GitHub qua API (%s); gửi việc qua PR, cần thì nhờ IT",
    "unclear": "không đọc rõ lệnh có đẩy hay merge này (%s); cần thì nhờ IT",
    "error": "rào IT gặp lỗi khi kiểm lệnh này nên chặn; nếu lặp lại thì nhờ IT",
}


class Block(Exception):
    def __init__(self, key, *args):
        super().__init__(MSG[key] % args if args else MSG[key])


class Unclear(Exception):
    pass


def run(args, cwd=None, env=None, limit=None):
    """(rc, stdout, stderr) with stdin closed; rc 127 when the program cannot start, 124 on timeout. limit: read at most that
    many bytes of stdout (a big diff), then stop the program."""
    try:
        if limit is None:
            p = subprocess.run(args, cwd=cwd, env=env, capture_output=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)
            return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
        p = subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL)
        out = p.stdout.read(limit)
        p.kill() if p.poll() is None else None
        return p.wait(TIMEOUT), out.decode("utf-8", "replace"), ""
    except FileNotFoundError:
        return 127, "", "%s not found" % args[0]
    except subprocess.TimeoutExpired:
        return 124, "", "%s timed out" % args[0]
    except OSError as e:
        return 126, "", str(e)


def flat(text):
    return re.sub(r"[\"'\\^`]", "", text).lower()


def name_of(word):
    return re.sub(r"\.(exe|cmd|bat|com|ps1)$", "", os.path.basename(word.text.replace("\\", "/")).casefold())


def marked_roots(path):
    """Every folder at or above path holding both a .git entry and the IT marker."""
    out, cur = [], path
    while True:
        if os.path.lexists(os.path.join(cur, ".git")) and itlib.marked(cur):
            out.append(cur)
        up = os.path.dirname(cur)
        if up == cur:
            return out
        cur = up


def repo_root(cwd):
    """The nearest folder at or above cwd holding .git (what git takes as the work tree), or None."""
    cur = cwd
    while cur:
        if os.path.lexists(os.path.join(cur, ".git")):
            return cur
        up = os.path.dirname(cur)
        cur = None if up == cur else up
    return None


def protected(rel):
    """rel (relative to a marked root) lies in .claude/ (except .claude/worktrees/), .vibemaestro/ or .git/, read the way a
    case-insensitive or Windows file system reads it."""
    segs = [unicodedata.normalize("NFC", s).split(":")[0].rstrip(" .").casefold()
            for s in re.split(r"[\\/]", rel) if s not in ("", ".")]
    if not segs:
        return False
    if segs[0] in (".git", ".vibemaestro") or SHORT.match(segs[0]):
        return True
    return segs[0] == ".claude" and segs[1:2] != ["worktrees"]


class Hook:
    def __init__(self, d):
        self.d, self.cwd = d, d.get("cwd")
        self.cmds, self.pushes, self.commits, self.env, self.gitenv = 0, [], [], {}, []

    # ------------------------------------------------------------------ entry

    def decide(self):
        tool, ti = self.d.get("tool_name"), self.d.get("tool_input")
        if not isinstance(ti, dict) or not isinstance(self.cwd, str) or not os.path.isabs(self.cwd):
            return
        if tool in FILE_TOOLS:
            p = ti.get("file_path", ti.get("notebook_path"))
            if isinstance(p, str) and p:
                self.path(p, self.cwd)
        elif tool == "Bash" and isinstance(ti.get("command"), str):
            self.bash(ti["command"])
        elif isinstance(tool, str) and MCP_MERGE.match(tool):
            n = ti.get("pullNumber", ti.get("pull_number"))
            if self.marked(self.cwd) and ti.get("owner") and ti.get("repo") and n is not None:
                self.merge_check("%s/%s" % (ti["owner"], ti["repo"]), str(n), None, self.cwd, pin=False)

    def marked(self, cwd):
        root = repo_root(cwd or self.cwd)
        return root if root and itlib.marked(root) else None

    # ------------------------------------------------------------------ H4: paths

    def path(self, p, cwd, destructive=False):
        """Block when p, as written or with links resolved, lands in a marked repo's IT folders (destructive: or is the root)."""
        full = os.path.expanduser(p)
        if not os.path.isabs(full):
            if cwd is None:  # a folder the hook could not follow
                if IT_TEXT.search(" " + p) and self.marked(self.cwd):
                    raise Block("it_files", p)
                return
            full = os.path.join(cwd, full)
        for form in {os.path.normpath(full), os.path.realpath(full)}:
            for root in marked_roots(form):
                rel = os.path.relpath(form, root)
                if protected(rel) or destructive and rel == ".":
                    raise Block("it_files", p)

    def words_written(self, words, cwd, destructive=False):
        for w in words:
            text = w.text
            if w.dynamic:
                for var in ("HOME", "PWD"):
                    val = os.path.expanduser("~") if var == "HOME" else (cwd or "")
                    text = text.replace("${%s}" % var, val).replace("$" + var, val)
                if "$" in text:
                    if IT_TEXT.search(" " + text) and self.marked(cwd):
                        raise Block("it_files", w.text)
                    continue
            for tok in TOKENS.findall(text):
                if tok.startswith("-"):
                    continue
                cands = [tok]
                if any(c in tok for c in "*?["):
                    try:
                        cands += glob.glob(tok if os.path.isabs(tok) or cwd is None else os.path.join(cwd, tok))
                    except (OSError, ValueError, re.error):
                        pass
                for c in cands:
                    self.path(c, cwd, destructive)

    # ------------------------------------------------------------------ Bash

    def bash(self, cmd):
        try:
            segs = parse(cmd)
        except Unclear as e:
            if self.marked(self.cwd) and SENSITIVE.search(flat(cmd)):
                raise Block("unclear", str(e))
            if self.marked(self.cwd) and re.search(r"(?<![\w-])commit(?![\w-])", flat(cmd)):
                self.commit_scan(self.cwd, [], wide=True)
            return
        self.text = cmd
        self.walk(segs, self.cwd, 0)
        for args, cwd, alone in self.pushes:
            self.push(args, cwd, alone and self.cmds == 1)
        for args, cwd, first in self.commits:
            self.commit_scan(cwd, args, wide=not first)

    def walk(self, segs, cwd, depth):
        if depth > 4:
            raise Block("unclear", "lồng quá sâu")
        for seg in segs:
            cwd = self.segment(seg, cwd, depth)
        return cwd

    def segment(self, seg, cwd, depth):
        words = list(seg.words)
        while words and words[0].text in KEYWORDS and not words[0].quoted:
            words = words[1:]
        for op, w in seg.redirects:
            if ">" in op:
                self.words_written([w], cwd)
        if not words or words[0].text in ("for", "select", "case"):
            return cwd
        assigns = []
        while words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0].text) and not words[0].quoted:
            assigns.append(words.pop(0))
        argv, cwd2, assigns2 = self.unwrap(words, cwd)
        assigns += assigns2
        if not argv:
            return cwd
        head = argv[0]
        name = name_of(head)
        if name in ("cd", "chdir", "set-location", "sl", "pushd", "popd"):
            return self.cd(argv, cwd)
        self.cmds += 1
        if name == "export":
            for w in argv[1:]:
                k, _, v = w.text.partition("=")
                if k.startswith("GH_") and not w.dynamic:
                    self.env[k] = v
                elif k in ("GIT_DIR", "GIT_WORK_TREE") and "=" in w.text:
                    self.gitenv.append(w)
            return cwd
        if head.dynamic or any(c in head.text for c in "*?["):
            if self.marked(cwd2) and (any(PUSH_WORD.search(w.text) for w in argv) or SENSITIVE.search(flat(head.text))):
                raise Block("unclear", head.text)
            self.words_written(argv[1:], cwd2)
            return cwd
        if name == "git":
            self.git(argv[1:], cwd2, assigns, depth)
        elif name == "gh":
            self.gh(argv[1:], cwd2, assigns, depth)
        elif name in WEB:
            if self.marked(cwd2) and any("github" in w.text.casefold() for w in argv) and \
                    any(WEB_WRITE.match(w.text) for w in argv[1:]):
                raise Block("api_write", name)
        elif name in SHELLS or name in ("source", ".", "eval"):
            self.shell(name, argv, cwd2, depth)
        elif name in INTERPRETERS or re.match(r"^(python|pypy)[0-9.]*$", name):
            self.code(argv, cwd2)
        elif name in ("xargs", "find"):
            self.inner(name, argv, cwd2, depth)
        elif "/" in head.text.replace("\\", "/") and self.marked(cwd2):
            self.code([head], cwd2, script=head.text)
        elif name not in READ_ONLY and self.marked(cwd2) and SENSITIVE.search(flat(" ".join(w.text for w in argv))):
            raise Block("unclear", name)  # setsid git push…, npx -c 'git push…', tmux new 'gh pr merge…'
        if name == "sed":
            ro = not any(re.match(r"^(-[a-zA-Z]*i|--in-place)", w.text) for w in argv[1:])
        elif name == "find":
            ro = not any(w.text in FIND_ACTS for w in argv[1:])
        else:  # a shell's or eval's commands were judged one by one above
            ro = name in READ_ONLY | SHELLS | {"source", ".", "eval"}
        if not ro:
            self.words_written(argv[1:], cwd2, destructive=name in ("rm", "rmdir", "mv"))
        return cwd

    def cd(self, argv, cwd):
        args = [w for w in argv[1:] if w.text not in ("-P", "-L", "-e", "-@", "--")]
        if argv[0].text == "popd" or len(args) > 1 or args and (args[0].dynamic or args[0].text == "-"):
            return None
        if not args:
            return os.path.expanduser("~")
        t = os.path.expanduser(args[0].text)
        return os.path.normpath(t if os.path.isabs(t) else os.path.join(cwd, t)) if (cwd or os.path.isabs(t)) else None

    def unwrap(self, argv, cwd):
        """Drop runners that only start the next word as a command; returns (argv, cwd of the command, assignments)."""
        assigns = []
        while argv and not argv[0].dynamic and name_of(argv[0]) in WRAPPERS:
            n, rest = name_of(argv[0]), argv[1:]
            if n == "env":
                while rest and (rest[0].text.startswith("-") or "=" in rest[0].text):
                    t = rest.pop(0).text
                    if t in ("-C", "--chdir") or t.startswith("--chdir="):
                        d = t.split("=", 1)[1] if "=" in t else (rest.pop(0).text if rest else "")
                        cwd = os.path.normpath(os.path.join(cwd, os.path.expanduser(d))) if cwd else None
                    elif t.startswith(("-S", "--split-string")):
                        rest = [Word.of(t + " " + " ".join(w.text for w in rest), True)]
                        break
                    elif "=" in t and not t.startswith("-"):
                        assigns.append(Word.of(t))
                    elif t in ("-u", "--unset") and rest:
                        rest.pop(0)
            elif n == "timeout":
                while rest and rest[0].text.startswith("-"):
                    if rest.pop(0).text in ("-s", "--signal", "-k", "--kill-after") and rest:
                        rest.pop(0)
                rest = rest[1:]
            elif n in ("sudo", "doas", "nice", "stdbuf", "ionice"):
                while rest and rest[0].text.startswith("-"):
                    t = rest.pop(0).text
                    if t in ("-u", "-g", "-U", "-C", "-D", "-h", "-p", "-r", "-t", "-n", "-o", "-e", "-c", "--user") and rest:
                        rest.pop(0)
            else:
                while rest and rest[0].text.startswith("-"):
                    rest.pop(0)
            argv = rest
        return argv, cwd, assigns

    def shell(self, name, argv, cwd, depth):
        texts = [w.text for w in argv[1:]]
        if name == "eval":
            return self.nested(" ".join(texts), any(w.dynamic for w in argv[1:]), cwd, depth)
        for j, t in enumerate(texts):
            tl = t.casefold()
            if tl in ("-c", "/c", "/k", "-command") or re.match(r"^-[a-z]*c$", tl):
                if j + 1 >= len(texts):
                    break
                return self.nested(texts[j + 1], argv[j + 2].dynamic, cwd, depth)
            if tl.startswith("-") or name == "cmd" and tl.startswith("/"):
                continue
            path = os.path.join(cwd or "", os.path.expanduser(t))
            try:
                with open(path, encoding="utf-8") as f:
                    return self.nested(f.read(CAP), argv[j + 1].dynamic, cwd, depth)
            except (OSError, UnicodeDecodeError):
                return self.nested(t, True, cwd, depth)
        # a shell reading its commands from stdin (echo … | sh): judge the whole call's text
        if self.marked(cwd) and SENSITIVE.search(flat(self.text)):
            raise Block("unclear", name)

    def nested(self, text, dynamic, cwd, depth):
        if dynamic:
            if self.marked(cwd) and (SENSITIVE.search(flat(text)) or PUSH_WORD.search(flat(text))):
                raise Block("unclear", text[:60])
            return
        try:
            segs = parse(text)
        except Unclear as e:
            if self.marked(cwd) and SENSITIVE.search(flat(text)):
                raise Block("unclear", str(e))
            return
        self.walk(segs, cwd, depth + 1)

    def code(self, argv, cwd, script=None):
        """python -c, node -e, a script file: a push, a merge or a ref write named in the code is unclear (the code's path words
        are judged with the other arguments)."""
        texts = [script] if script else [w.text for w in argv[1:]]
        for j, t in enumerate(texts):
            if t in ("-c", "-e", "--eval", "-p", "--print", "-r", "-E") and j + 1 < len(texts) and not script:
                code = texts[j + 1]
                if self.marked(cwd) and SENSITIVE.search(flat(code)):
                    raise Block("unclear", "%s %s" % (argv[0].text, t))
                return
            if t in ("-m", "-X", "-W"):
                return
            if t.startswith("-"):
                continue
            try:
                with open(os.path.join(cwd or "", os.path.expanduser(t)), encoding="utf-8") as f:
                    code = f.read(CAP)
            except (OSError, UnicodeDecodeError):
                return
            if self.marked(cwd) and SENSITIVE.search(flat(code)):
                raise Block("unclear", t)
            return

    def inner(self, name, argv, cwd, depth):
        """The command xargs or find -exec runs, its filled-in arguments unknown."""
        texts = [w.text for w in argv]
        if name == "find":
            starts = [j for j, t in enumerate(texts) if t in ("-exec", "-execdir", "-ok", "-okdir")]
            cmds = [argv[j + 1:] for j in starts]
            cmds = [c[:next((k for k, w in enumerate(c) if w.text in (";", "+")), len(c))] for c in cmds]
        else:
            j = 1
            while j < len(argv) and texts[j].startswith("-"):
                j += 2 if texts[j] in ("-I", "-n", "-L", "-P", "-d", "-E", "-s", "-a") else 1
            cmds = [argv[j:]]
        for c in cmds:
            if c:
                self.segment(Seg(c + [Word.of("{}", True)], []), cwd, depth + 1)
                self.cmds -= 1  # the runner itself was counted

    # ------------------------------------------------------------------ git

    def git(self, args, cwd, assigns, depth):
        i, configured = 0, bool(assigns)
        # GIT_DIR / GIT_WORK_TREE and --git-dir / --work-tree: git works on that repo, whatever the shell's folder
        repo = [(a.text.partition("=")[2], a.dynamic) for a in assigns + self.gitenv
                if a.text.partition("=")[0] in ("GIT_DIR", "GIT_WORK_TREE")]
        while i < len(args) and args[i].text.startswith("-"):
            t = args[i].text
            key = t.split("=", 1)[0]
            if t in ("--version", "--help", "-h"):
                return
            if key in GIT_VALUE:
                val = t.split("=", 1)[1] if "=" in t else (args[i + 1].text if i + 1 < len(args) else "")
                dyn = args[i].dynamic if "=" in t else i + 1 < len(args) and args[i + 1].dynamic
                if key == "-C":
                    if dyn:
                        cwd = None
                    elif cwd or os.path.isabs(os.path.expanduser(val)):
                        cwd = os.path.normpath(os.path.join(cwd or "", os.path.expanduser(val)))
                else:
                    configured = True
                    if key in ("--git-dir", "--work-tree"):
                        repo.append((val, dyn))
                i += 1 if "=" in t else 2
                continue
            i += 1
        if i >= len(args):
            return
        # every folder git may act on: the shell's, and the one each --git-dir / --work-tree names; one marked is enough
        places, unknown = [cwd], False
        for val, dyn in repo:
            if dyn or not (cwd or os.path.isabs(os.path.expanduser(val))):
                unknown = True
            else:
                p = os.path.normpath(os.path.join(cwd or "", os.path.expanduser(val)))
                places.append(os.path.dirname(p) if os.path.basename(p).casefold() == ".git" else p)
        where = next((p for p in places if self.marked(p)), cwd)
        sub, rest = args[i], args[i + 1:]
        if sub.dynamic:
            if self.marked(where):
                raise Block("unclear", "git " + sub.text)
            return
        s = sub.text.casefold()
        if s not in GIT_KNOWN and self.marked(where):
            alias = run(["git", "-C", where or self.cwd, "config", "--get", "alias." + s])[1].strip()
            if alias.startswith("!"):
                return self.nested(alias[1:] + " " + " ".join(shlex.quote(w.text) for w in rest),
                                   any(w.dynamic for w in rest), cwd, depth)
            if alias and depth < 4:
                try:
                    words = [Word.of(x) for x in shlex.split(alias)]
                except ValueError:
                    raise Block("unclear", "git " + sub.text)
                return self.git(words + rest, cwd, assigns, depth + 1)
        if s == "push":
            if unknown:
                raise Block("unclear", "git push --git-dir")
            self.pushes.append((rest, where, not configured))
        elif s in ("send-pack", "http-push") or s == "subtree" and any(w.text == "push" for w in rest):
            if self.marked(where):
                raise Block("push_check", "git " + s)
        elif s == "commit":
            self.commits.append((rest, where, self.cmds == 1))
        elif s in GIT_WRITES:
            paths = [w for w in rest if not w.text.startswith("-") or w.text.startswith(("--file=", "--template="))]
            if s == "config":  # only a file it is told to write lands in the work tree
                files = [rest[k + 1] for k, w in enumerate(rest[:-1]) if w.text in ("-f", "--file")]
                paths = files + [w for w in rest if w.text.startswith("--file=")]
            elif s in ("init", "clean") and not paths:
                paths = [Word.of(".")]
            # git reads a quoted glob or a magic pathspec (:/, :(top)) itself: it may reach the IT folders
            paths = [Word.of(".") if w.text.startswith(":") or any(c in w.text for c in "*?[") else w for w in paths]
            for p in places:  # with --work-tree, git reads the paths in the work tree, not the shell's folder
                self.words_written(paths, p, destructive=s in ("checkout", "restore", "rm", "mv", "clean"))

    def push(self, args, cwd, alone):
        root = self.marked(cwd)
        if not root:
            return
        if not alone or cwd is None:
            raise Block("push_alone", "git push " + " ".join(w.text for w in args))
        cfg = itlib.config(root)
        if not cfg["default_branch"]:
            raise Block("no_default")
        main = {b.casefold() for b in (cfg["default_branch"], "main", "master")}
        for w in args:
            t = w.text
            if w.dynamic:
                raise Block("unclear", "git push " + t)
            if t.startswith("-"):
                if PUSH_FORCE.match(t):
                    raise Block("force", t)
                if t not in PUSH_FLAGS and not re.match(r"^-[uqvn]+$", t):
                    raise Block("push_flag", t)
            elif t.startswith(("+", ":")) or "*" in t:
                raise Block("force", t)
        rc, out, err = run(["git", "-C", cwd, "push", "--dry-run", "--porcelain", "--no-verify"] + [w.text for w in args],
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never"))
        lines = re.findall(r"^([ +\-*!=])\t([^\t:]*):([^\t]*)\t", out, re.M)
        if not lines:
            raise Block("push_check", (err.strip().splitlines() or ["git push --dry-run: rc %s" % rc])[-1][:120])
        for flag, src, dst in lines:
            b = re.sub(r"^refs/heads/", "", dst)
            if dst.startswith("refs/heads/") and b.casefold() in main:
                raise Block("push_main", b)
            if flag in "+-":
                raise Block("force", "%s:%s" % (src, dst))
        for flag, src, dst in lines:
            if flag in " *" and src:
                _, text, _ = run(["git", "-C", cwd, "log", "-p", "--no-color", "--no-ext-diff", "--no-textconv", "-U0",
                                  "--format=", src, "--not", "--remotes", "--"], limit=itlib.SCAN_TOTAL)
                self.secret(itlib.patch_secret(text), cfg)

    # ------------------------------------------------------------------ H5

    def commit_scan(self, cwd, args, wide):
        root = self.marked(cwd)
        if not root:
            return
        texts = [w.text for w in args]
        more = wide or any(t in ("-a", "--all", "-i", "--include", "-o", "--only") or re.match(r"^-[a-zA-Z]*a", t) and
                           not t.startswith("--") for t in texts) or self.pathspec(texts)
        diff = ["git", "-C", root, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "-U0", "--diff-filter=d"]
        cfg = itlib.config(root)
        for extra in (["--cached"], []) if more else (["--cached"],):
            rc, text, _ = run(diff + extra, limit=itlib.SCAN_TOTAL)
            self.secret(itlib.patch_secret(text), cfg)
        if wide:
            rc, out, _ = run(["git", "-C", root, "ls-files", "-z", "-o", "--exclude-standard"])
            hit = itlib.secret_problem(root, [p for p in out.split("\0") if p], sizes=False) if rc == 0 else None
            self.secret(hit, cfg)

    @staticmethod
    def pathspec(texts):
        """`git commit` names files (it then takes their unstaged changes too)."""
        i = 0
        while i < len(texts):
            t = texts[i]
            if t == "--":
                return i + 1 < len(texts)
            if t in ("-m", "--message", "-F", "--file", "-C", "--reuse-message", "-c", "--reedit-message", "-t",
                     "--template", "--author", "--date", "--fixup", "--squash", "--cleanup", "--trailer"):
                i += 2
                continue
            if re.match(r"^-[a-zA-Z]*[mFCct]$", t):
                i += 2
                continue
            if not t.startswith("-"):
                return True
            i += 1
        return False

    def secret(self, hit, cfg):
        if hit:
            raise Block("secret" if hit[0] == "secret" else "token", hit[1], cfg["it_contact"])

    # ------------------------------------------------------------------ gh

    def gh(self, args, cwd, assigns, depth):
        if not args or not self.marked(cwd):
            return
        env = dict(os.environ, **self.env)
        for a in assigns:
            k, _, v = a.text.partition("=")
            if k.startswith("GH_"):
                if a.dynamic:
                    raise Block("unclear", k)
                env[k] = v
        top = args[0]
        if top.dynamic:
            raise Block("unclear", "gh " + top.text)
        t = top.text.casefold()
        if t not in GH_TOPS and not t.startswith("-"):
            for line in run(["gh", "alias", "list"], cwd=cwd, env=env)[1].splitlines():
                k, _, v = line.partition(":")
                if k.strip() == top.text and v.strip():
                    v = v.strip().strip("'\"")
                    if v.startswith("!"):
                        return self.nested(v[1:] + " " + " ".join(shlex.quote(w.text) for w in args[1:]),
                                           any(w.dynamic for w in args[1:]), cwd, depth)
                    return self.gh([Word.of(x) for x in shlex.split(v)] + args[1:], cwd, assigns, depth + 1) \
                        if depth < 4 else None
            return
        rest = args[1:]
        if t == "pr" and rest and rest[0].text == "merge":
            self.pr_merge(rest[1:], cwd, env)
        elif t == "api":
            self.api(rest, cwd, env)

    def pr_merge(self, args, cwd, env):
        sel, repo, head, j = None, None, None, 0
        while j < len(args):
            w = args[j]
            if w.dynamic:
                raise Block("unclear", "gh pr merge " + w.text)
            t, val = w.text, None
            if t.startswith("--") and "=" in t:
                t, val = t.split("=", 1)
            if t in MERGE_VALUE:
                if val is None:
                    j += 1
                    val = args[j].text if j < len(args) else ""
                if t in ("-R", "--repo"):
                    repo = val
                elif t == "--match-head-commit":
                    head = val
            elif t in ("-d", "--delete-branch"):
                raise Block("force", "gh pr merge " + t)
            elif t == "--disable-auto":
                return
            elif not t.startswith("-"):
                sel = t
            j += 1
        args = ["gh", "pr", "view"] + ([sel] if sel else []) + (["-R", repo] if repo else []) + ["--json", "number,url"]
        rc, out, err = run(args, cwd=cwd, env=env)
        try:
            v = json.loads(out)
            m = re.match(r"^https://[^/]+/([^/]+/[^/]+)/pull/(\d+)", v["url"])
            full, number = m.group(1), m.group(2)
        except (ValueError, KeyError, TypeError, AttributeError):
            raise Block("merge_check", (err.strip() or "gh pr view")[:120])
        self.merge_check(full, number, head, cwd, env=env)

    def api(self, args, cwd, env):
        endpoint, method, fields, hidden, j = None, None, [], False, 0
        while j < len(args):
            w = args[j]
            t, val = w.text, None
            if t.startswith("--") and "=" in t:
                t, val = t.split("=", 1)
            if t in API_VALUE:
                if val is None:
                    j += 1
                    nxt = args[j] if j < len(args) else Word.of("")
                    val, dyn = nxt.text, nxt.dynamic
                else:
                    dyn = w.dynamic
                hidden = hidden or dyn or t == "--input"
                if t in ("-X", "--method"):
                    method = val.upper()
                elif t in ("-f", "-F", "--field", "--raw-field"):
                    fields.append(val)
                    hidden = hidden or t in ("-F", "--field") and "=@" in val
            elif not t.startswith("-") and endpoint is None:
                endpoint, hidden = t, hidden or w.dynamic
            j += 1
        if endpoint is None:
            return
        ep = re.sub(r"^(?:https://api\.github\.com)?/+", "", endpoint)
        if ep.casefold().startswith("graphql"):
            if hidden or any("mutation" in f.casefold() for f in fields):
                raise Block("api_write", "gh api graphql mutation")
            return
        method = method or ("POST" if fields or hidden else "GET")
        if method == "GET":
            return
        if "{owner}" in ep or "{repo}" in ep:
            full = itlib.repo_of(run(["git", "-C", cwd or self.cwd, "config", "--get", "remote.origin.url"])[1])
            ep = ep.replace("{owner}/{repo}", full).replace("{owner}", full.split("/")[0]).replace("{repo}", full.split("/")[-1])
        if hidden and ("$" in endpoint or re.search(r"merge|refs|contents", ep, re.I)):
            raise Block("unclear", "gh api " + endpoint)
        if API_REFS.match(ep):
            raise Block("api_write", "gh api -X %s %s" % (method, ep))
        m = API_MERGE.match(ep)
        if m:
            sha = next((f.split("=", 1)[1] for f in fields if f.startswith("sha=")), None)
            self.merge_check(m.group(1), m.group(2), sha, cwd, env=env)

    def merge_check(self, full, number, head, cwd, env=None, pin=True):
        """H6: the PR's files from the REST API against the IT-review globs; a merge pins the head it was checked at."""
        root = self.marked(cwd)
        if not root:
            return
        err = err2 = ""
        try:
            globs = itlib.deny_globs(root)
            rc, out, err = run(["gh", "api", "repos/%s/pulls/%s" % (full, number)], cwd=cwd, env=env)
            pull = json.loads(out) if rc == 0 else None
            sha, count = pull["head"]["sha"], pull["changed_files"]
            rc, out, err2 = run(["gh", "api", "--paginate", "repos/%s/pulls/%s/files?per_page=100" % (full, number)],
                                cwd=cwd, env=env)
            files = [f for page in itlib.json_values(out) for f in page] if rc == 0 else None
            hits = itlib.danger_of(files, globs)
        except (itlib.Fail, ValueError, KeyError, TypeError):
            raise Block("merge_check", (err + err2).strip()[:120] or "PR #%s" % number)
        if len(files) != count:
            raise Block("merge_check", "chỉ đọc được %s trên %s file" % (len(files), count))
        if hits:
            raise Block("merge_it", number, ", ".join(hits[:5]))
        if pin and (not head or head.casefold() != sha.casefold()):
            raise Block("merge_pin", sha)


# -------------------------------------------------------------------- tokenizer

class Word:
    __slots__ = ("text", "dynamic", "quoted")

    def __init__(self):
        self.text, self.dynamic, self.quoted = "", False, False

    @classmethod
    def of(cls, text, dynamic=False):
        w = cls()
        w.text, w.dynamic = text, dynamic
        return w


class Seg:
    __slots__ = ("words", "redirects")

    def __init__(self, words, redirects):
        self.words, self.redirects = words, redirects  # redirects: [(operator, Word)]


def parse(cmd):
    """[Seg] for every simple command in cmd, in the order the shell starts them: a command or process substitution's commands
    come before the command holding it. A word holding an expansion ($X, $(…), `…`, $'…', a brace list) is dynamic.
    Here-document bodies are data. Raises Unclear on what it cannot read (an unclosed quote, a here-document with
    substitutions inside)."""
    p = Parser(cmd)
    end = p.run(0, None)
    if end < len(cmd):
        raise Unclear("thừa dấu )")
    return p.out


class Parser:
    def __init__(self, cmd):
        self.s, self.out, self.docs = cmd, [], []

    def heredocs(self, i):
        """Skip the bodies of the here-documents opened on the line that just ended; returns the index after them."""
        s = self.s
        for delim, tabs, quoted in self.docs:
            while i <= len(s):
                j = s.find("\n", i)
                j = len(s) if j < 0 else j
                line = s[i:j]
                i = j + 1
                if (line.lstrip("\t") if tabs else line) == delim:
                    break
                if not quoted and ("$(" in line or "`" in line):
                    raise Unclear("here-document có lệnh lồng")
        self.docs = []
        return i

    def word_at(self, i):
        """A plain word (quotes removed) starting at i, for a here-document delimiter; (text, quoted, index after)."""
        s, n, out, quoted = self.s, len(self.s), "", False
        while i < n and s[i] in " \t":
            i += 1
        while i < n and s[i] not in " \t\n;&|()<>":
            if s[i] in "'\"":
                j = s.find(s[i], i + 1)
                if j < 0:
                    raise Unclear("thiếu dấu nháy")
                out, quoted, i = out + s[i + 1:j], True, j + 1
            elif s[i] == "\\" and i + 1 < n:
                out, quoted, i = out + s[i + 1], True, i + 2
            else:
                out, i = out + s[i], i + 1
        return out, quoted, i

    def run(self, i, closing):
        s, n = self.s, len(self.s)
        st = {"words": [], "redirects": [], "w": None, "op": None}

        def end_word():
            w, st["w"] = st["w"], None
            if w is not None:
                if st["op"]:
                    st["redirects"].append((st["op"], w))
                    st["op"] = None
                elif w.text in ("{", "}") and not w.quoted and not st["words"]:
                    end_seg()  # a group's braces count only where a command starts; elsewhere `{` is a plain word
                else:
                    st["words"].append(w)

        def end_seg():
            end_word()
            if st["words"] or st["redirects"]:
                self.out.append(Seg(st["words"], st["redirects"]))
            st["words"], st["redirects"] = [], []

        def cur():
            if st["w"] is None:
                st["w"] = Word()
            return st["w"]

        def sub(j):
            """A substitution starting at j ($( or `), parsed into self.out; returns the index after it."""
            if s[j] == "`":
                k = j + 1
                while k < n and s[k] != "`":
                    k += 2 if s[k] == "\\" else 1
                if k >= n:
                    raise Unclear("thiếu dấu `")
                inner = Parser(s[j + 1:k].replace("\\`", "`"))
                inner.run(0, None)
                self.out.extend(inner.out)
                return k + 1
            saved = self.docs
            self.docs = []
            k = self.run(j + 2, ")")
            self.docs = saved
            return k

        depth = 0
        while i < n:
            c = s[i]
            if c == "\n":
                end_seg()
                i = self.heredocs(i + 1)
            elif c in " \t":
                end_word()
                i += 1
            elif c in ";&|":
                end_seg()
                i += 1
            elif c == "(" and st["w"] is None:
                end_seg()
                depth += 1
                i += 1
            elif c == ")":
                end_seg()
                if depth:
                    depth -= 1
                elif closing == ")":
                    return i + 1
                i += 1
            elif c == "#" and st["w"] is None:
                while i < n and s[i] != "\n":
                    i += 1
            elif c == "'":
                j = s.find("'", i + 1)
                if j < 0:
                    raise Unclear("thiếu dấu nháy")
                x = cur()
                x.quoted = x.quoted or not x.text
                x.text += s[i + 1:j]
                i = j + 1
            elif c == '"':
                x = cur()
                x.quoted = x.quoted or not x.text
                i += 1
                while True:
                    if i >= n:
                        raise Unclear("thiếu dấu nháy")
                    c = s[i]
                    if c == '"':
                        i += 1
                        break
                    if c == "`" or c == "$" and s[i + 1:i + 2] == "(":
                        k = sub(i)
                        x.dynamic, x.text, i = True, x.text + "$" + s[i:k], k
                        continue
                    if c == "$":
                        x.dynamic = True
                    if c == "\\" and s[i + 1:i + 2] in ('$', '`', '"', '\\', '\n'):
                        x.text += s[i + 1] if s[i + 1] != "\n" else ""
                        i += 2
                        continue
                    x.text += c
                    i += 1
            elif c == "\\":
                if i + 1 >= n:
                    i += 1
                elif s[i + 1] == "\n":
                    i += 2
                else:
                    cur().text += s[i + 1]
                    i += 2
            elif c == "`" or c == "$" and s[i + 1:i + 2] == "(" or c in "<>" and s[i + 1:i + 2] == "(":
                x = cur()
                k = sub(i)
                x.dynamic, x.text, i = True, x.text + "$" + s[i:k], k
            elif c == "$" and s[i + 1:i + 2] == "'":
                j = i + 2
                while j < n and s[j] != "'":
                    j += 2 if s[j] == "\\" else 1
                if j >= n:
                    raise Unclear("thiếu dấu nháy")
                x = cur()
                x.dynamic, x.text = True, x.text + s[i:j + 1]
                i = j + 1
            elif c == "$":
                x = cur()
                x.dynamic, x.text = True, x.text + c
                i += 1
            elif c in "<>":
                if st["w"] is not None and re.fullmatch(r"\d+", st["w"].text) and not st["w"].quoted:
                    st["w"] = None  # a file descriptor number
                else:
                    end_word()
                j = i
                while j < n and s[j] in "<>&|":
                    j += 1
                op, i = s[i:j], j
                if op.startswith("<<") and not op.startswith("<<<"):
                    delim, quoted, i = self.word_at(i + (1 if s[i:i + 1] == "-" else 0))
                    self.docs.append((delim, op == "<<-" or s[j:j + 1] == "-", quoted))
                    continue
                if op.endswith("&"):
                    k = i
                    while k < n and (s[k].isdigit() or s[k] == "-"):
                        k += 1
                    if k > i:
                        i = k
                        continue
                st["op"] = op
            elif c == "{" and (st["w"] is not None or i + 1 < n and s[i + 1] not in " \t\n;&|()"):
                j = i + 1
                while j < n and s[j] not in "{} \t\n;&|()<>'\"`\\$":
                    j += 1
                x = cur()
                if j < n and s[j] == "}":
                    x.text += s[i:j + 1]  # {} @{u} HEAD@{1}, or a brace list bash expands
                    x.dynamic = x.dynamic or "," in s[i:j] or ".." in s[i:j]
                    i = j + 1
                else:
                    x.text += c
                    i += 1
            else:
                cur().text += c
                i += 1
        if closing:
            raise Unclear("thiếu dấu )")
        end_seg()
        if st["op"]:
            raise Unclear("chuyển hướng thiếu đích")
        return i


def fallback(d):
    """On the hook's own failure: block a call in a marked repo that names a push, a merge or an IT folder."""
    try:
        ti, cwd = d.get("tool_input") or {}, d.get("cwd") or ""
        root = repo_root(cwd)
        if not root or not itlib.marked(root):
            return False
        text = " ".join(str(v) for v in ti.values())
        return bool(SENSITIVE.search(flat(text)) or IT_TEXT.search(" " + text) or PUSH_WORD.search(flat(text)))
    except Exception:
        return False


def main():
    try:
        d = json.loads(sys.stdin.buffer.read(4 * 1024 * 1024).decode("utf-8"))
        if not isinstance(d, dict):
            return 0
    except Exception:
        return 0  # not this hook's input
    try:
        Hook(d).decide()
        return 0
    except Block as e:
        sys.stderr.write("Rào IT chặn: %s\n" % e)
        return BLOCK_EXIT
    except Exception:
        if fallback(d):
            sys.stderr.write("Rào IT chặn: %s\n" % MSG["error"])
            return BLOCK_EXIT
        return 0


if __name__ == "__main__":
    sys.exit(main())
