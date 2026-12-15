#!/usr/bin/env python3
"""PreToolUse hook (matcher "Bash") of the sapp-it-support plugin, installed on every staff machine.

(a) In every repo: `git add`/`git stage`/`git commit` that would put a file looking like a secret, or one over 50 MB, into a commit
    is blocked.
(b) Only where the repo's git root holds .vibemaestro/it-support.json (the marker IT's repo setup writes), and for every call of
    the it-support agent: no merge of a PR touching IT-review paths without an IT approval on its head; a push only as an explicit
    refspec to a branch that is not the main branch (git config is never trusted to allow one); no force-push; no GitHub writes by
    curl, nor by `gh api` beyond the REST spelling of the gh pr actions allowed here (REST_WRITES, on the origin repo only);
    `git config` writes only for a few keys; no write into the repo's `.git` folder (shell or Edit/Write), except the agent's
    scratch folder in .git for its helper and gh; no push of a branch that tracks another branch without an explicit target; no indirect
    command that mentions git/gh in a form this file cannot read exactly. The it-support agent may run only git, gh, the plugin's helper and a few read-only commands, and never merges a
    PR that touches IT-review paths.

(c) In a repo whose git root holds the marker, for every session: the repo's own <root>/.claude and <root>/.vibemaestro (IT's
    setup) are not edited, moved or removed, by Edit/Write or by any command naming them (a `..` or a link that resolves there
    too). The same names anywhere else (~/.claude, a sub-folder, the plugin cache) are not IT's and pass; so does anything outside
    the repo.

Outside a marked repo, a Bash command that does not name git, gh, curl, wget or a web cmdlet passes at once. Exit 0 lets the call through; exit 2 blocks
it, the reason on stderr (hook.py exits BLOCK_EXIT, which py.sh turns into 2). Fail open: bad input, a crash or a missing Python lets the call through, because this hook runs for
everyone and must never stop work that has nothing to do with Git. It is a marked repo's only guard: repos carry no guard of their own.
Known limit: a program Claude writes and runs can still reach GitHub with the user's token. Python 3.9+, standard library only.
"""
import glob
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.parse

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import itlib  # noqa: E402

AGENTS = {"it-support", "sapp-it-support:it-support"}
# Layer 1 (this plugin, every staff machine): a folder change the hook cannot resolve (cd $D) keeps the marking of the last folder
# it knew. A copy vendored into a repo (layer 2, no longer installed) set it to True: an unknown folder then counted as marked.
STRICT_UNKNOWN_DIR = False
FILE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
PROTECTED = {".claude", ".vibemaestro"}  # at the root of a marked repo: IT's setup of it
PROTECTED_WORD = re.compile(r"claude|vibema", re.I)  # a command naming them is judged even where it names no git
SCRATCH = "sapp-it-support"  # the agent's scratch folder inside .git (git rev-parse --git-path sapp-it-support); git never reads it
GH_TIMEOUT = 20

# a command naming none of these words, as whole words (or glued to a short flag: fd -xgit) after quotes and escapes are dropped,
# is not this hook's business
MENTION = re.compile(r"(?<![a-z0-9])(?:-[a-z]*)?(?:git|gh|curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)(?![a-z0-9])")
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
# shell words that open or close a compound command: the command proper comes after them (`if git push ...; then ...`)
KEYWORDS = {"if", "then", "else", "elif", "fi", "do", "done", "while", "until", "for", "select", "case", "esac", "in", "!",
            "coproc", "{", "}", "[[", "]]"}
# an add that also takes ignored files, or reads its list where the hook cannot see it
FORCED = re.compile(r"(?<![a-z0-9])(?:add|stage)(?![a-z0-9])[^;&|\n]*(?:\s-[a-z]*f[a-z]*(?![a-z0-9])|--force|--pathspec-from-file)|"
                    r"update-index")
BLOCK_EXIT = 3  # py.sh turns it into 2; Python itself exits 2 when it cannot start a script, which must not block
EXCLUDES = {"-not", "!", "-path", "-name", "-iname", "-wholename", "-ipath", "-prune", "--exclude", "--exclude-dir", "-x", "-E",
            "--ignore", "-I"}  # the next word is a pattern to skip, not a file to write
READ_ONLY = {"du", "fd", "cat", "head", "tail", "less", "more", "ls", "dir", "grep", "egrep", "fgrep", "rg", "wc", "file", "stat", "diff",
             "cmp", "sha256sum", "sha1sum", "md5sum", "jq", "tree", "test", "[", "echo", "printf", "realpath", "readlink",
             "basename", "dirname", "pwd", "true", "false"}
AGENT_HEADS = READ_ONLY | {"git", "gh", "mkdir", "cd"}
PY_MODULES = {"pytest", "unittest", "json.tool", "venv", "doctest", "py_compile", "compileall", "pip"}
# programs that take a program's name as a word without running it (which git, brew install gh)
LOOKUP = {"which", "where", "whereis", "type", "man", "pgrep", "brew", "winget", "choco", "scoop", "apt", "apt-get", "dnf",
          "yum", "pacman", "port"}
# git commands that are no alias: an unknown name in a repo without marker is screened for secrets first (an alias of add)
GIT_OTHER = {"submodule", "bisect", "notes", "gc", "archive", "bundle", "format-patch", "am", "request-pull", "send-email",
             "filter-branch", "replace", "sparse-checkout", "maintenance", "rerere", "gui", "citool", "instaweb", "mergetool",
             "difftool", "p4", "svn", "repack", "prune-packed", "update-index", "hash-object", "commit-tree", "mktree",
             "update-ref", "read-tree", "write-tree", "fast-import", "credential"}
GIT_PROGRAMS = {"receive-pack", "upload-pack", "upload-archive", "send-pack", "fetch-pack", "http-push", "http-fetch",
                "http-backend", "daemon", "shell", "imap-send", "quiltimport", "cvsserver", "cvsimport", "archimport"}
PAGERS = {"less", "more", "most", "pg", "man"}  # +cmd, -P and --pager make them run a command
WEB_WRITE = {"-X", "--request", "--method", "-d", "--data", "--data-raw", "--data-binary", "--data-urlencode", "--json", "-F",
             "--form", "-T", "--upload-file", "-K", "--config", "--post-data", "--post-file", "--body-data", "--body-file",
             "-Method", "-Body", "-InFile"}
# words that let a program start another program, reach the network or GitHub, or decode hidden text; a data script has none
SCRIPT_WORDS = ("gh", "git", "merge", "push", "subprocess", "system", "popen", "exec", "spawn", "child_process", "shell",
                "eval", "b64", "base64", "codecs", "urllib", "request", "http", "socket", "github", "__import__",
                "importlib", "getattr", "ctypes", "fetch", "token", "claude", "vibemaestro", "pty", "marshal", "pickle")
SAFE_GIT = {"add", "blame", "branch", "checkout", "cherry-pick", "clean", "clone", "commit", "describe", "diff", "fetch", "grep",
            "help", "init", "log", "ls-files", "ls-remote", "merge", "merge-base", "mv", "pull", "rebase", "reflog", "remote",
            "reset", "restore", "revert", "rev-list", "rev-parse", "rm", "shortlog", "show", "stage", "stash", "status",
            "ls-tree", "for-each-ref", "cherry", "count-objects", "var", "name-rev", "whatchanged", "range-diff", "apply",
            "verify-commit", "verify-tag", "fsck",
            "switch", "tag", "version", "worktree", "config", "check-ignore", "cat-file", "diff-tree", "symbolic-ref",
            "show-ref", "lfs", "push"}
GIT_RUNS = ("--upload-pack", "--receive-pack", "--exec", "--config", "--template", "--ext-diff", "--extcmd", "--tool")
GIT_CONFIG_OK = {"user.name", "user.email", "pull.rebase", "push.autosetupremote", "init.defaultbranch", "core.autocrlf",
                 "core.quotepath", "core.longpaths"}
PUSH_FLAGS = {"-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--porcelain", "-n", "--dry-run", "--progress",
              "--no-progress", "--no-verify", "--verify", "--atomic", "--no-atomic"}
CONFIG_MODIFIERS = {"--global", "--local", "--show-origin", "--show-scope", "--name-only", "-z", "--null", "--includes",
                    "--no-includes", "--bool", "--int", "--path"}
CONFIG_READS = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "-l", "--list"}
BRANCH = re.compile(r"^[A-Za-z0-9._/-]+$")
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
# (method, path after repos/<owner>/<name>/, fields): the REST spelling of gh pr create, gh pr comment, gh pr edit --add-label and
# gh pr merge, which a cloud session needs (it has no GraphQL); every other gh api write stays blocked
REST_WRITES = (("POST", r"pulls", {"title", "head", "base", "body"}),
               ("POST", r"issues/\d+/comments", {"body"}),
               ("POST", r"issues/\d+/labels", {"labels[]"}),
               ("PUT", r"pulls/\d+/merge", {"merge_method", "sha"}))

MSG = {
    "vi": {
        "token": "chưa lưu được vì file %s có chứa thứ trông như mật khẩu, khoá hay token. Xoá đoạn đó khỏi file (mật khẩu để ở "
                 "chỗ khác, không để trong repo) rồi lưu lại. Nếu đã lỡ lên GitHub, nhắn IT ngay qua %s",
        "token_cmd": "lệnh này có chứa thứ trông như mật khẩu, khoá hay token và sẽ lưu nó vào Git. Đừng ghi mật khẩu vào file "
                     "trong repo; cần thì hỏi IT qua %s",
        "push_flag": "lệnh đẩy có tuỳ chọn không được phép (%s); chỉ dùng git push -u origin <nhánh làm việc>",
        "head": "Bị rào của IT chặn: ",
        "unclear": "lệnh không rõ ràng, hãy viết lệnh thẳng (không biến, không lồng lệnh, không bí danh, không script tự viết). "
                   "Muốn lưu việc hay gửi lên GitHub thì nói \"nhờ it-support lưu việc\" để agent it-support làm",
        "unclear_why": " — chỗ không đọc được: %s",
        "secret": "chưa lưu được vì file %s trông như có mật khẩu, khoá hay token. Đừng đưa file này lên GitHub: thêm tên nó vào "
                  "file .gitignore (hoặc chuyển nó ra khỏi thư mục repo) rồi lưu lại. Nếu file này đã lỡ lên GitHub, nhắn IT "
                  "ngay qua %s",
        "big": "chưa lưu được vì file %s lớn hơn 50 MB, quá lớn để đưa lên GitHub. Để file ở chỗ khác (ổ chung, Google Drive), "
               "thêm tên nó vào file .gitignore rồi lưu lại; cần thì hỏi IT qua %s",
        "merge": "PR #%s chạm vùng cần IT duyệt (%s) mà chưa có người duyệt IT%s bấm Approve trên bản mới nhất. Không merge, "
                 "không tìm đường khác: nhờ agent it-support gửi PR cho IT rồi làm việc khác trong lúc chờ",
        "agent_merge": "PR #%s chạm vùng cần IT duyệt (%s): agent it-support không bao giờ merge PR này, kể cả khi IT đã "
                       "Approve; IT sẽ merge",
        "head_missing": "merge phải kèm --match-head-commit <sha của commit đầu PR>; agent it-support tự thêm",
        "head_moved": "PR #%s vừa có commit mới (%s) khác commit đã kiểm; kiểm lại rồi mới merge",
        "files": "PR #%s có %s file nhưng chỉ đọc được %s; nhờ IT merge PR này",
        "push_main": "không đẩy thẳng lên nhánh chính (%s); nhờ agent it-support tạo PR",
        "force": "không đẩy ép (force), không xoá hay đẩy hàng loạt nhánh (%s)",
        "github_write": "không ghi lên GitHub bằng đường này (%s); việc GitHub đi qua agent it-support",
        "push_plain": "viết rõ nhánh đích khi đẩy, dạng git push -u origin <tên nhánh làm việc> (%s); nhờ agent it-support gửi "
                      "lên",
        "push_remote": "remote %s có cấu hình đẩy riêng (mirror hay push), có thể đẩy nhầm lên nhánh chính; nhắn IT",
        "no_default": "dấu IT của repo này thiếu default_branch nên chưa đẩy được; nhắn IT",
        "config": "chỉ được đổi các cài đặt Git sau: %s (lệnh: %s); cần đổi cài đặt khác thì nhắn IT",
        "git_dir": "không sửa trực tiếp thư mục .git (%s): đó là cấu hình riêng của Git; cần đổi gì thì nhắn IT",
        "cache": "không sửa thư mục cài plugin của Claude Code (%s): Claude Code tự cài và cập nhật plugin; cần đổi gì thì nhắn IT",
        "protected": "không sửa, chuyển hay xoá cấu hình IT của repo (%s): .claude và .vibemaestro ở gốc repo do IT cài; cần đổi gì "
                     "thì nhắn IT",
        "push_mapped": "nhánh %s đang theo dõi một nhánh khác trên GitHub, lệnh đẩy này có thể đẩy nhầm sang đó; viết rõ đích: "
                       "git push -u origin %s:%s",
        "error": "rào của IT không kiểm được lệnh này (%s) nên chặn cho an toàn. Thử lại sau; nếu lặp lại, nhờ agent it-support "
                 "kiểm tra lỗi hoặc nhắn IT",
        "agent": "agent it-support chỉ chạy git, gh, script trợ giúp của plugin và vài lệnh chỉ đọc, viết thẳng (không biến, "
                 "không lồng lệnh); lệnh này không được: %s",
        "it": "IT",
    },
    "en": {
        "token": "not saved: %s contains something that looks like a password, key or token. Remove it from the file (keep "
                 "passwords outside the repo), then save again. If it already reached GitHub, message IT now via %s",
        "token_cmd": "this command holds something that looks like a password, key or token and would save it into Git. Do not "
                     "write passwords into repo files; ask IT via %s if needed",
        "push_flag": "the push has an option that is not allowed (%s); use only git push -u origin <work branch>",
        "head": "Blocked by the IT guard: ",
        "unclear": "the command is not clear; write it plainly (no variables, no nested commands, no aliases, no ad-hoc scripts). "
                   "To save or send work, say \"ask it-support to save my work\" and the it-support agent does it",
        "unclear_why": " — could not read: %s",
        "secret": "not saved: %s looks like it holds a password, key or token. Do not put it on GitHub: add its name to the "
                  ".gitignore file (or move it out of the repo folder), then save again. If it already reached GitHub, message IT "
                  "now via %s",
        "big": "not saved: %s is over 50 MB, too big for GitHub. Keep it elsewhere (shared drive, Google Drive), add its name to "
               ".gitignore, then save again; ask IT via %s if needed",
        "merge": "PR #%s touches paths that need IT review (%s) and no IT reviewer%s approved its latest commit. Do not merge "
                 "and do not look for another way: ask the it-support agent to send it to IT, then work on something else",
        "agent_merge": "PR #%s touches paths that need IT review (%s): the it-support agent never merges it, even after an IT "
                       "approval; IT merges it",
        "head_missing": "a merge needs --match-head-commit <the PR head sha>; the it-support agent adds it",
        "head_moved": "PR #%s got a new commit (%s) after the check; check again before merging",
        "files": "PR #%s has %s files but only %s could be read; ask IT to merge it",
        "push_main": "no direct push to the main branch (%s); ask the it-support agent to open a PR",
        "force": "no force-push, no branch deletion or mass push (%s)",
        "github_write": "no writes to GitHub this way (%s); GitHub work goes through the it-support agent",
        "push_plain": "name the target branch when pushing, as git push -u origin <work branch> (%s); ask the it-support agent to "
                      "send the work",
        "push_remote": "remote %s has its own push setup (mirror or push), which may push to the main branch; message IT",
        "no_default": "this repo's IT marker has no default_branch, so pushing is off; message IT",
        "config": "only these Git settings may change: %s (command: %s); message IT for any other",
        "git_dir": "the .git folder is not to be edited directly (%s): it is Git's own setup; message IT if something must change",
        "cache": "Claude Code's plugin folder is not to be edited (%s): Claude Code installs and updates plugins itself; message IT "
                 "if something must change",
        "protected": "IT's setup of this repo is not to be edited, moved or removed (%s): .claude and .vibemaestro at the repo root "
                     "belong to IT; message IT if something must change",
        "push_mapped": "branch %s tracks another branch on GitHub, so this push may land there; name the target: "
                       "git push -u origin %s:%s",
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


def pr_facts(selector, full, cwd=None):
    """{number, repo, head, author, files, changed, reviews} of PR `selector` (a number, or the branch of its one open PR) of repo
    `full` (owner/name), from the REST API only (renames carry their old path)."""
    n = selector.lstrip("#")
    if not re.match(r"^\d+$", n):
        head = urllib.parse.quote("%s:%s" % (full.split("/")[0], selector), safe=":/")  # a & or = in the name stays in it
        prs = gh_json(["api", "repos/%s/pulls?head=%s&state=open" % (full, head)], cwd=cwd)[0]
        if not isinstance(prs, list) or len(prs) != 1 or not isinstance(prs[0], dict):
            raise itlib.Fail("no single open PR for branch %s" % selector)
        n = str(prs[0].get("number"))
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


def git_dirs(p, cwd):
    """[(the folder holding the .git folder, the path parts after .git)], one per form of p (as written, and with links
    resolved) that lies in a .git folder by name, by any case, with the trailing dots or spaces or `:stream` Windows drops, or by
    an 8.3 name (GIT~1). Empty: p is outside every .git folder."""
    full = os.path.expanduser(p)
    full = full if os.path.isabs(full) else os.path.join(cwd or os.sep, full)
    hits = []
    for cand in (os.path.normpath(full), os.path.realpath(full)):
        parts = cand.replace("\\", "/").split("/")
        for k, seg in enumerate(parts):
            n = unicodedata.normalize("NFC", seg).split(":")[0].rstrip(" .").casefold()
            if n == ".git" or re.match(r"^git~\d", n):
                hits.append(("/".join(parts[:k]) or "/", parts[k + 1:]))
                break
    return hits


def git_config_file(p, cwd):
    """A Git config file outside the repo (~/.gitconfig, /etc/gitconfig, ~/.config/git/config or attributes): one line there
    can make every later git command run a program."""
    full = os.path.expanduser(p)
    full = full if os.path.isabs(full) else os.path.join(cwd or os.sep, full)
    for cand in (os.path.normpath(full), os.path.realpath(full)):
        parts = [unicodedata.normalize("NFC", x).rstrip(" .").casefold() for x in cand.replace("\\", "/").split("/")]
        if parts[-1] == ".gitconfig" or parts[-2:] == ["etc", "gitconfig"] or \
                len(parts) > 2 and parts[-3] == ".config" and parts[-2] == "git" and parts[-1] in ("config", "attributes"):
            return True
    return False


def scratch(hits):
    """Every form lies in the agent's scratch folder in .git (or in .git/worktrees/<name>/), which git never reads."""
    def one(hit):
        after = [x.casefold() for x in hit[1] if x]
        return after[:1] == [SCRATCH] or (len(after) >= 3 and after[0] == "worktrees" and after[2] == SCRATCH)
    return bool(hits) and all(one(h) for h in hits)


def scratch_file(p, cwd):
    """p lies in the agent's scratch folder both as written and with links resolved (a file a REST write may send)."""
    hits = git_dirs(p, cwd)
    return len(hits) == 2 and scratch(hits) and not git_config_file(p, cwd)


def claude_dir():
    return os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join("~", ".claude"))


def installed(full, f):
    """full is the file f of a version of plugin sapp-it-support that Claude Code installed from marketplace sapp, both as written
    and with links resolved: <config dir>/plugins/cache/sapp/sapp-it-support/<version>/scripts/f."""
    base = os.path.join(claude_dir(), "plugins", "cache", "sapp", "sapp-it-support")
    for p, b in ((os.path.normpath(full), os.path.normpath(base)), (os.path.realpath(full), os.path.realpath(base))):
        try:
            rel = os.path.relpath(p, b).replace("\\", "/").split("/")
        except ValueError:  # another drive
            return False
        if len(rel) != 3 or rel[0] in (".", "..") or rel[1:] != ["scripts", f]:
            return False
    return os.path.isfile(full)


def plugin_cache(p, cwd):
    """p is, or leads to, where Claude Code installs marketplace sapp's plugins (this hook lives there): by name (…/plugins/cache,
    …/plugins/cache/sapp/…) or, links resolved, the Claude config folder, its plugins and cache folders or anything in cache/sapp.
    Judged for the it-support agent only. shortcut: a write into a folder above the config folder (cp -r x ~) is not seen."""
    full = os.path.expanduser(p)
    full = full if os.path.isabs(full) else os.path.join(cwd or os.sep, full)
    for cand in (os.path.normpath(full), os.path.realpath(full)):
        parts = [unicodedata.normalize("NFC", x).rstrip(" .").casefold() for x in cand.replace("\\", "/").split("/")]
        if any(parts[k:k + 2] == ["plugins", "cache"] and parts[k + 2:k + 3] in ([], ["sapp"]) for k in range(len(parts))):
            return True
    conf = os.path.normcase(os.path.realpath(claude_dir()))
    real = os.path.normcase(os.path.realpath(full))
    zone = os.path.join(conf, "plugins", "cache")
    return real in (conf, os.path.dirname(zone), zone) or real == os.path.join(zone, "sapp") or \
        real.startswith(os.path.join(zone, "sapp") + os.sep)


def protected(p, cwd):
    """p is, or lies in, the .claude or .vibemaestro folder at the root of a repo carrying the IT marker (by name, any case, with the
    trailing dots or spaces or `:stream` Windows drops, by an 8.3 name, through `..` or a link): IT's setup of that repo. The same
    names anywhere else (~/.claude, a sub-folder of the repo) are not IT's. A NUL (no real path holds one) counts, rather than
    crash and let the call through."""
    if "\0" in p:
        return True
    full = os.path.expanduser(p)
    full = full if os.path.isabs(full) else os.path.join(cwd or os.sep, full)
    for cand in (os.path.normpath(full), os.path.realpath(full)):
        parts = cand.replace("\\", "/").split("/")
        for k, seg in enumerate(parts):
            n = unicodedata.normalize("NFC", seg).split(":")[0].rstrip(" .").casefold()
            if (n in PROTECTED or re.match(r"^(claude|vibema)~\d", n)) and itlib.marked("/".join(parts[:k]) or "/"):
                return True
    return False


def marked_up(cwd):
    """cwd, or a folder above it up to the first one holding .git, carries the IT marker: py.sh's walk, without running git."""
    d = os.path.normpath(cwd)
    while True:
        if itlib.marked(d):
            return True
        up = os.path.dirname(d)
        if os.path.exists(os.path.join(d, ".git")) or up == d:
            return False
        d = up


def nul_list(out):
    return [p for p in out.split("\0") if p]


class Guard:
    def __init__(self, home=None, agent=False):
        self.home, self.agent, self.lang, self.roots, self.seen_strict = home, agent, "vi", {}, False
        self.alone, self.helper = True, None  # alone: the call is one simple command at every nesting level
        self.chdir, self.last = None, None

    def say(self, key, *args):
        m = MSG[self.lang][key]
        return m % args if args else m

    def block(self, key, *args):
        raise Block(self.say(key, *args))

    # ---------------------------------------------------------------- entry

    def decide(self, d):
        """Raise Block to block; return to let the call through (also on any input this hook cannot read: fail open)."""
        if not isinstance(d, dict) or d.get("tool_name") not in FILE_TOOLS | {"Bash"}:
            return
        ti, cwd = d.get("tool_input"), d.get("cwd")
        if not isinstance(ti, dict) or not isinstance(cwd, str) or not os.path.isabs(cwd):
            return
        self.agent = d.get("agent_type") in AGENTS
        if d["tool_name"] in FILE_TOOLS:
            return self.file_tool(ti.get("file_path", ti.get("notebook_path")), cwd)
        cmd = ti.get("command")
        if not isinstance(cmd, str):
            return
        if not self.agent and not mentions(cmd) and not PROTECTED_WORD.search(cmd) and not marked_up(cwd):
            return
        self.home = cwd
        self.lang = itlib.config(self.root(cwd))["language"]
        if STAGES.search(flat(cmd)) and itlib.SECRET_TEXT.search(cmd) and self.root(cwd):
            self.block("token_cmd", itlib.config(self.root(cwd))["it_contact"])
        try:
            self.shell(cmd, cwd, 0)
        except itlib.Fail as e:
            self.block("error", str(e)[:200])
        except Unclear as e:
            # a command naming no git and no IT folder stays fail-open even in a marked repo: only (c) is judged on it
            if (self.strict(cwd) or self.seen_strict) and (self.agent or mentions(cmd) or PROTECTED_WORD.search(cmd)):
                raise Block(self.say("unclear") + (self.say("unclear_why", e) if str(e) else ""))
            if STAGES.search(flat(cmd)):  # (a) on a command it cannot read: every file a commit could take
                root = self.root(cwd)
                if root:
                    self.screen_wide(root, bool(FORCED.search(flat(cmd))))

    def file_tool(self, p, cwd):
        """Edit/Write into a .git folder: blocked where (b) applies, for the repo of cwd or of that .git folder."""
        if not isinstance(p, str) or not p:
            return
        hits = git_dirs(p, cwd)
        if not self.agent:  # the person's sessions: only the repo's own .git; the agent: any .git, as everything it writes
            hits = [h for h in hits if itlib.marked(h[0]) or os.path.normcase(h[0]) in self.homes(cwd)]
        config = self.agent and git_config_file(p, cwd)
        if hits and (self.strict(cwd) or any(itlib.marked(h[0]) for h in hits)) or config or protected(p, cwd) or \
                self.agent and plugin_cache(p, cwd):
            self.lang = itlib.config(self.root(cwd) or (hits[0][0] if hits else None))["language"]
            self.block("git_dir" if hits or config else "protected" if protected(p, cwd) else "cache", p)

    def root(self, cwd):
        """The git root of cwd (cached), or None outside a repo."""
        cwd = cwd or self.home
        inside = git_dirs(cwd, cwd) if cwd else []
        if inside:  # git cannot name the work tree from inside .git; the folder holding .git is the repo
            return os.path.normpath(inside[0][0])
        if cwd not in self.roots:
            rc, out, _ = run(["git", "-C", cwd, "rev-parse", "--show-toplevel"]) if cwd and os.path.isdir(cwd) else (1, "", "")
            self.roots[cwd] = os.path.normpath(out.strip()) if rc == 0 and out.strip() else None
        return self.roots[cwd]

    def strict(self, cwd):
        """(b) applies: the it-support agent anywhere, everyone else where the session's repo or the repo a command moved to
        carries the IT marker. A `cd` the hook follows may fail or run in a subshell, so it can only add checks, never drop one."""
        if cwd is None:  # a folder the hook could not follow
            return self.agent or STRICT_UNKNOWN_DIR or itlib.marked(self.root(self.home)) or \
                itlib.marked(self.root(self.last or self.home))
        return self.agent or itlib.marked(self.root(self.home)) or itlib.marked(self.root(cwd))

    def places(self, cwd):
        """Where a git command may really run: the folder the hook followed it to, and the session's folder."""
        return [c for c in dict.fromkeys([cwd if cwd else self.last, self.home]) if c]

    def homes(self, cwd):
        """The work trees whose .git a command here may not write: the repo of each place it may run in, and for a linked
        worktree the main one (its gitdir lies in <main>/.git/worktrees/<name>). A .git anywhere else is not judged."""
        out = set()
        for place in self.places(cwd):
            r = self.root(place)
            if not r:
                continue
            out |= {os.path.normcase(os.path.normpath(r)), os.path.normcase(os.path.realpath(r))}
            try:
                with open(os.path.join(r, ".git"), encoding="utf-8") as f:
                    line = f.readline()
            except (OSError, UnicodeDecodeError):  # .git is a folder
                continue
            if line.startswith("gitdir:"):
                out |= {os.path.normcase(h[0]) for h in git_dirs(line[len("gitdir:"):].strip(), r)}
        return out

    def cfg(self, cwd):
        return itlib.config(self.root(cwd))

    # ---------------------------------------------------------------- (a) secrets

    def stage(self, cwd, sub, args):
        for place in self.places(cwd):
            self.stage_at(place, sub, args)

    def stage_at(self, cwd, sub, args):
        root = self.root(cwd)
        if not root:
            return
        texts = [w.text for w in args]
        paths = None
        if not any(w.dynamic for w in args) and not any(t.startswith("--pathspec-from-file") for t in texts):
            paths = self.commit_paths(root, texts) if sub == "commit" else self.add_paths(cwd, texts)
        if paths is None:
            forced = sub != "commit" and any(t == "--force" or t.startswith("--pathspec-from-file") or
                                             re.match(r"^-[a-zA-Z]*f", t) for t in texts)
            return self.screen_wide(root, forced)
        self.screen(root, paths)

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

    def screen_wide(self, root, forced):
        """(a) when the hook cannot tell what a command stages: every file it could take. Staged and changed tracked files are
        checked in full; new files (and, when the command forces or feeds its own list, ignored ones) only for secrets, since a
        big dataset lying in the folder is common and this check runs on a guess."""
        known, new = [], []
        for args, into in ((["diff", "--cached", "--name-only", "-z", "--diff-filter=d"], known),
                           (["diff", "--name-only", "-z", "--diff-filter=d"], known),
                           (["ls-files", "-z", "-o", "--exclude-standard"], new),
                           (["ls-files", "-z", "-o", "-i", "--exclude-standard"] if forced else None, new)):
            if args:
                rc, out, _ = run(["git", "-C", root] + args, timeout=60)
                if rc == 0:
                    into += nul_list(out)
        self.screen(root, known)
        self.screen(root, new, sizes=False)

    def screen(self, root, paths, sizes=True):
        hit = itlib.secret_problem(root, paths, sizes)
        if hit:
            self.block(hit[0], hit[1], itlib.config(root)["it_contact"])

    # ---------------------------------------------------------------- shell

    def shell(self, cmd, cwd, depth):
        if depth > 3:
            raise Unclear("lồng quá sâu")
        if depth and not self.agent and not mentions(cmd) and not PROTECTED_WORD.search(cmd) and not self.seen_strict:
            return
        segs = split(cmd)
        self.alone = self.alone and len(segs) == 1
        for words, redirects in segs:
            cwd = self.segment(words, redirects, cwd, depth)

    def segment(self, words, redirects, cwd, depth):
        if cwd:
            self.last = cwd
        strict = self.strict(cwd)
        self.seen_strict = self.seen_strict or strict
        if strict and any(r.dynamic for r in redirects):
            raise Unclear("chuyển hướng tới " + next(r.text for r in redirects if r.dynamic))
        for r in redirects:  # IT's setup of a marked repo is judged from any folder, as the Write tool is
            key = self.writes_git_dir(r.text, cwd, scratch_ok=True, strict=strict)
            if key:
                self.block(key, r.text)
        for w in words:
            if re.match(r"(?i)^(?:GIT|GH|GITHUB)_[A-Z0-9_]*=", w.text) or re.match(r"(?i)^(?:GIT|GH|GITHUB)_", w.text) and \
                    words[0].text.casefold() in ("export", "set", "declare", "typeset", "readonly", "local", "setx"):
                raise Unclear("biến môi trường " + w.text.split("=")[0])
        while words and words[0].text in KEYWORDS and not words[0].quoted_head:
            words = words[1:]
        if words and words[0].text in ("for", "select", "case"):
            return cwd
        i = 0
        while i < len(words) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[i].text) and not words[i].quoted_head:
            i += 1
        for w in words[:i] if strict else []:
            key = self.writes_git_dir(w.text.split("=", 1)[1], cwd, scratch_ok=False)
            if key:
                self.block(key, w.text)
        self.chdir, shell_cwd = None, cwd
        argv = self.unwrap(words[i:])
        if not argv:
            return cwd
        for d in self.chdir or []:
            cwd = None if d is None or not cwd and not os.path.isabs(os.path.expanduser(d)) else \
                os.path.normpath(os.path.join(cwd or "", os.path.expanduser(d)))
            strict = strict or self.strict(cwd)
        head = argv[0]
        if head.dynamic or any(c in head.text for c in "*?["):
            raise Unclear(head.text)
        name = os.path.basename(head.text.replace("\\", "/")).casefold()
        name = re.sub(r"\.(exe|cmd|bat|com|ps1)$", "", name)
        # no VAR=… and no wrapper (env, nohup…) before it: BASH_ENV, PYTHONPATH and the like change what the helper runs
        helper = self.helper = self.launcher(name, argv, cwd) if argv[0] is words[0] else None
        if self.agent and name not in AGENT_HEADS and not helper and \
                not (name == "claude" and [w.text for w in argv[1:]] == ["--version"]):
            self.block("agent", " ".join(w.text for w in argv)[:120])
        lister = name == "find" and not any(w.text in ("-delete", "-fprint", "-fprint0", "-fprintf", "-fls") for w in argv)
        if not lister and name not in READ_ONLY | {"cd", "set-location", "sl", "chdir", "pushd", "popd"}:
            here = git_dirs(cwd, cwd) if strict and cwd and name != "git" else []
            if here and not scratch(here):
                self.block("git_dir", cwd)
            if strict and self.agent and cwd and plugin_cache(cwd, cwd):
                self.block("cache", cwd)
            wcwd = self.git_dir_c(argv[1:], cwd) if name == "git" else cwd  # git -C <d> reads its paths in <d>
            prev = ""
            for w in words[:i] + argv[1:]:
                skip = prev in EXCLUDES or w.text.startswith(("--exclude=", "--exclude-dir=", "--ignore="))
                prev = w.text
                if skip or w is helper or name == "git" and w.text.startswith("-") and "=" not in w.text:
                    continue
                for t in {w.text, w.text.split("=", 1)[-1]}:
                    # the helper and gh read and write the agent's scratch files (<T>/status, --body-file, -F body=@<T>/…)
                    key = self.writes_git_dir(t, wcwd, scratch_ok=name in ("mkdir", "gh") or bool(helper), strict=strict)
                    if key:
                        self.block(key, w.text)
        if name in ("cd", "set-location", "sl", "chdir", "pushd"):
            while len(argv) > 2 and argv[1].text in ("-P", "-L", "-e", "-@", "-n"):
                argv = argv[:1] + argv[2:]
            if len(argv) == 1:
                return os.path.expanduser("~")
            if argv[1].dynamic or len(argv) > 2 or argv[1].text == "-":
                return None
            t = os.path.expanduser(argv[1].text)
            return os.path.normpath(t if os.path.isabs(t) else os.path.join(cwd, t)) if cwd else None
        if name == "popd":
            return None
        if name in ("source", ".") and len(argv) == 2 and not argv[1].dynamic and \
                re.search(r"(^|[/\\])(bin|Scripts)[/\\]activate(\.[a-z]+)?$", argv[1].text):
            return shell_cwd  # a Python virtual environment
        if name in NEVER:
            raise Unclear(name)
        if name == "fd":  # -x/-X run a command, also inside a bundle or glued to its value (-Hx, -xgit)
            for w in argv[1:]:
                if w.text.startswith("--exec") or re.match(r"^-[^-]*[xX]", w.text):
                    raise Unclear("fd " + w.text)
        if name == "rg" and any(w.text.startswith("--pre") for w in argv):
            raise Unclear("rg --pre")
        if name in PAGERS and any(w.text.startswith(("+", "-P", "--pager")) for w in argv[1:]):
            raise Unclear(name + " " + next(w.text for w in argv[1:] if w.text.startswith(("+", "-P", "--pager"))))
        for w in words[:i] if strict else []:  # PAGER='git push' less f: a command kept in a variable
            if re.search(r"\s", w.text) and mentions(w.text.split("=", 1)[1]):
                raise Unclear(w.text.split("=", 1)[0])
        known = {"git", "gh", "find", "xargs", "mkdir"} | WEB | SHELLS | INTERPRETERS | READ_ONLY | LOOKUP
        if name not in known and not re.match(r"^(python|pypy)[0-9.]*$", name):
            # only git, gh and the programs this file reads may run git: a program it cannot read whose name or any word names
            # git/gh/curl/wget (setsid git push, npx -c 'git push', git-push, tmux new 'gh pr merge') is unclear
            for w in [head] + argv[1:]:
                n = re.sub(r"\.(exe|cmd|bat|com|ps1)$", "", os.path.basename(w.text.replace("\\", "/")).casefold())
                # any git-<name> program as the command; as a word, a path to one or a git program's own name
                runs = n in ({"git", "gh"} | WEB | SHELLS | INTERPRETERS | NEVER | WRAPPERS) - {"."} or \
                    n.startswith("git-") and (w is head or "/" in w.text.replace("\\", "/") or
                                              n[4:] in SAFE_GIT | GIT_OTHER | GIT_PROGRAMS or
                                              n[4:].startswith(("remote-", "credential-")))
                if runs or re.search(r"\s", w.text) and mentions(w.text) or w.dynamic and n.startswith("$"):
                    raise Unclear("%s %s" % (name, w.text))
        if name == "git":
            after = self.git(argv[1:], cwd)
            return shell_cwd if self.chdir else after
        if name == "gh":
            if strict:
                self.gh(argv[1:], cwd)
            return cwd
        if name in WEB:
            words_ = [w.text for w in argv[1:]]
            hidden = any(w.dynamic or w.text.startswith("@") or w.text in ("-K", "--config") or w.text.startswith("--config=")
                         for w in argv[1:])  # the target or the request is in a file or a variable
            sends = any(w.text.split("=", 1)[0] in WEB_WRITE or re.match(r"^-[a-zA-Z]*[XdFTK]", w.text) for w in argv[1:])
            if strict and (hidden or sends and any("github" in t.casefold() for t in words_)):  # a GitHub download passes
                self.block("github_write", name)
            return cwd
        if name in SHELLS:
            self.run_shell(name, argv, cwd, depth)
            return cwd
        if strict and (name in INTERPRETERS or re.match(r"^(python|pypy)[0-9.]*$", name)):
            self.interpreter(argv, cwd)
            return cwd
        if name == "find":
            for j, w in enumerate(argv):
                if w.text in ("-exec", "-execdir", "-ok", "-okdir"):
                    self.inner(argv[j + 1:])
            return cwd
        if name == "xargs":  # its options take values (-n 1, -I {}), so any sensitive word anywhere counts
            for k in range(1, len(argv)):
                if not argv[k].text.startswith("-"):
                    self.inner(argv[k:k + 1])
            return cwd
        return cwd

    def git_dir_c(self, args, cwd):
        """The folder git works in after its leading -C options (None when one cannot be read: paths then resolve as absolute
        or not at all)."""
        i = 0
        while i + 1 < len(args) and args[i].text == "-C":
            d = args[i + 1]
            if d.dynamic or not cwd and not os.path.isabs(os.path.expanduser(d.text)):
                return None
            cwd = os.path.normpath(os.path.join(cwd or "", os.path.expanduser(d.text)))
            i += 2
        return cwd

    def writes_git_dir(self, word, cwd, scratch_ok, strict=True):
        """The message key ("git_dir" or "protected") when a path word lands in the repo's .git folder (by name, case, 8.3 name, a
        link, or a glob), in IT's setup of a marked repo, and for the it-support agent in any .git, Git config file or the plugin
        folder ("cache"); scratch_ok spares the agent's own scratch folder in .git. Not strict: only IT's setup. Words that are no
        path (flags, plain text) resolve to none."""
        if not word or word.startswith("-"):
            return None
        cands = [word]
        if any(c in word for c in "*?["):
            try:
                cands = glob.glob(word if os.path.isabs(word) else os.path.join(cwd or "", word)) or [word]
            except (OSError, ValueError, re.error):
                return "git_dir"
        homes = self.homes(cwd) if strict and not self.agent else set()
        for c in cands:
            if protected(c, cwd):
                return "protected"
            if not strict:
                continue
            hits = git_dirs(c, cwd)
            if not self.agent:  # the person's sessions: only the repo's own .git (owner, 15/12/2026)
                hits = [h for h in hits if itlib.marked(h[0]) or os.path.normcase(h[0]) in homes]
            if hits and not (scratch_ok and scratch(hits)) or self.agent and git_config_file(c, cwd):
                return "git_dir"
            if self.agent and plugin_cache(c, cwd):
                return "cache"
        return None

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
                    t = rest[0].text
                    if t in ("-C", "--chdir") or t.startswith("--chdir="):  # the command runs elsewhere
                        d = t.split("=", 1)[1] if "=" in t else (rest[1].text if len(rest) > 1 and not rest[1].dynamic else None)
                        self.chdir = (self.chdir or []) + [d]
                        rest = rest[1:] if "=" in t else rest[2:]
                        continue
                    if t in ("-u", "--unset", "-S", "--split-string") or t.startswith(("-S", "--split-string", "-C")):
                        raise Unclear("env " + t)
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
        """`sh <plugin>/scripts/py.sh helper.py ...` or `python <plugin>/scripts/helper.py ...`: the agent's helper. Returns the
        word naming the script, or None. Layer 1 trusts the copy next to itself; layer 2 only the copy Claude Code installed from
        marketplace sapp, never one next to itself in the repo."""
        texts = [w.text for w in argv]
        # alone: no earlier command of the call can set or swap anything; the program is a bare name found on PATH
        if any(w.dynamic for w in argv) or not self.alone or re.search(r"[/\\]", argv[0].text):
            return None

        def at(p, f):
            # no `..`: realpath folds `<code>/..` away even when <code> is no folder, so code could hide in the path text
            if not (cwd or os.path.isabs(p)) or ".." in re.split(r"[/\\]", p):
                return False
            full = p if os.path.isabs(p) else os.path.join(cwd, p)
            if STRICT_UNKNOWN_DIR:
                return installed(full, f)
            # as written too: py.sh runs the helper.py of the folder it was called from, not of the file a link points to
            here = os.path.join(HERE, f)
            return os.path.normpath(full) == os.path.normpath(here) and os.path.realpath(full) == os.path.realpath(here)
        if name in ("sh", "bash") and len(texts) >= 3 and at(texts[1], "py.sh") and texts[2] == "helper.py":
            return argv[1]
        if name == "py" or re.match(r"^python[0-9.]*$", name):  # other interpreters read -E, -B… as code
            files = [t for t in texts[1:] if not t.startswith("-")]
            if files and at(files[0], "helper.py") and all(t in ("-I", "-B", "-3", "-E", "-s")
                                                           for t in texts[1:texts.index(files[0])]):
                return argv[texts.index(files[0])]
        return None

    def run_shell(self, name, argv, cwd, depth):
        if self.helper:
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
        if self.helper:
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
            if not self.strict(cwd) and s not in GIT_OTHER:
                for place in self.places(cwd):
                    if self.root(place):
                        self.screen_wide(self.root(place), False)
            raise Unclear("git " + sub.text)
        for w in rest:
            tl = w.text.casefold()
            if tl.startswith(GIT_RUNS) or (s == "clone" and tl in ("-u", "-c")) or (s == "rebase" and tl in ("-x",)):
                raise Unclear("git %s %s" % (s, w.text))
        if s == "lfs" and any(w.text.casefold() in ("push", "foreach", "run") for w in rest):
            raise Unclear("git " + s)
        if s == "config" and self.strict(cwd):
            self.config(rest)
        if s == "remote" and self.strict(cwd) and any(w.text.casefold().startswith("--mirror") for w in rest):
            self.block("push_remote", " ".join(w.text for w in rest)[:80])
        if s in ("add", "stage", "commit"):
            self.stage(cwd, s, rest)
        if s == "push" and self.strict(cwd):
            self.push(rest, cwd)
        return shell_cwd

    def config(self, args):
        """`git config` reads pass; a write passes only for a key in GIT_CONFIG_OK, in the plain `git config [--global|--local]
        <key> <value>` or `git config set <key> <value>` form. Anything else (another file, --add, --unset, a third word) blocks."""
        texts = [w.text for w in args]
        if any(w.dynamic for w in args):
            raise Unclear("git config")
        rest = [t for t in texts if t not in CONFIG_MODIFIERS and not t.startswith(("--type=", "--default="))]
        if any(t in CONFIG_READS for t in rest) or rest[:1] in (["get"], ["list"]):
            if not any(t in ("--add", "--replace-all", "--unset", "--unset-all", "-e", "--edit") or
                       t.startswith(("--file", "-f", "--blob", "--system", "--worktree", "--rename", "--remove")) for t in rest):
                return
        if rest[:1] == ["set"]:
            rest = rest[1:]
        if len(rest) == 1 and not rest[0].startswith("-"):
            return  # `git config <key>` reads it
        if len(rest) != 2 or rest[0].startswith("-") or rest[1].startswith("-") or rest[0].casefold() not in GIT_CONFIG_OK:
            self.block("config", ", ".join(sorted(GIT_CONFIG_OK)), ("git config " + " ".join(texts))[:80])

    def protected_branches(self, cwd):
        """The main branch of a marked repo is the marker's default_branch (required: no default, no push); main and master always.
        Elsewhere (the agent in a repo without marker) origin/HEAD only adds to the list, never removes from it."""
        cfg = self.cfg(cwd)
        if cfg["marked"] and not cfg["default_branch"]:
            self.block("no_default")
        b = cfg["default_branch"]
        if not cfg["marked"]:
            rc, out, _ = run(["git", "-C", cwd, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD"])
            b = out.strip().split("/", 1)[-1] if rc == 0 else ""
        return {x.casefold() for x in (b, "main", "master") if x}

    def push(self, args, cwd):
        """An allowlist: `git push [flags] <remote> <refspec>...`, each refspec a branch name or `src:dst` naming a branch that is
        not the main branch, to a remote with no mirror or push mapping. The local git config never makes a push pass."""
        pos = []
        for w in args:
            if w.dynamic:
                raise Unclear("git push " + w.text)
            if w.text.startswith("-"):
                if w.text not in PUSH_FLAGS:
                    t = w.text.split("=", 1)[0]
                    forceful = t in ("--force", "--force-with-lease", "--force-if-includes", "--delete", "--all",
                                     "--mirror", "--prune", "--tags", "--follow-tags") or re.match(r"^-[a-z]*[fd]", t)
                    self.block("force" if forceful else "push_flag", w.text)
                continue
            pos.append(w.text)
        if not cwd:
            raise Unclear("git push (thư mục không rõ)")
        if len(pos) < 2:
            self.block("push_plain", ("git push " + " ".join(pos)).strip())
        remote, refspecs = pos[0], pos[1:]
        prot = set()
        for place in self.places(cwd):
            prot |= self.protected_branches(place)
            if BRANCH.match(remote) and (self.git_out(place, ["config", "--get", "remote.%s.mirror" % remote]) or
                                         self.git_out(place, ["config", "--get-all", "remote.%s.push" % remote])):
                self.block("push_remote", remote)
        for r in refspecs:
            if r.startswith("+") or "*" in r:
                self.block("force", r)
            src, sep, dst = r.partition(":")
            if sep and not src:
                self.block("force", r)
            if not sep:
                dst = src
                # with push.default=upstream, `git push origin <b>` updates the branch <b> tracks, not <b> (measured: git 2.39)
                b = re.sub(r"^(refs/)?heads/", "", src, flags=re.I)
                for place in self.places(cwd):
                    up = self.git_out(place, ["config", "--get", "branch.%s.merge" % b])
                    if up and up != "refs/heads/" + b:
                        self.block("push_mapped", b, b, b)
            d = re.sub(r"^(refs/)?heads/", "", dst, flags=re.I)  # git reads heads/main as refs/heads/main
            if d.casefold() in ("head", "@") or not BRANCH.match(d) or d.casefold().startswith(("refs/", "tags/", "remotes/")) \
                    or d.startswith("-") or "//" in d or d.endswith("/"):
                self.block("push_plain", r)
            if d.casefold() in prot:
                self.block("push_main", dst)

    def git_out(self, cwd, args, ok_fail=False):
        if not self.root(cwd):
            return ""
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
            return self.api(args[1:], cwd)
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
        self.merge_check(sel, repo, head, cwd)

    def merge_check(self, sel, repo, head, cwd):
        """The checks of a merge of PR sel (a number, a PR URL, a branch, or None for the current branch) of repo (None: the
        session's origin), pinned to head; the same for `gh pr merge` and its REST spelling."""
        if not head or not re.match(r"^[0-9a-f]{40}$", head.casefold()):
            self.block("head_missing")
        where = cwd if self.root(cwd) else self.home
        url = re.match(r"^https://[^/]+/([^/]+/[^/]+)/pull/(\d+)/?$", sel or "")
        if url:
            repo, sel = url.group(1), url.group(2)
        if not repo:
            if run(["git", "-C", where, "remote"])[1].split() != ["origin"]:  # gh would pick among several remotes itself
                raise itlib.Fail("gh pr merge without -R needs a repo whose only remote is origin")
            repo = self.origin_repo(where)
        if not sel:
            sel = run(["git", "-C", where, "branch", "--show-current"])[1].strip()
            if not sel:
                raise itlib.Fail("no current branch")
        facts = pr_facts(sel, repo, cwd=where)
        if facts["head"].casefold() != head.casefold():
            self.block("head_moved", facts["number"], facts["head"][:7])
        if len(facts["files"]) != facts["changed"]:
            self.block("files", facts["number"], facts["changed"], len(facts["files"]))
        root = self.root(cwd) or self.root(self.home)
        cfg = itlib.config(root)
        hits = itlib.danger_of(facts["files"], itlib.deny_globs(root, cfg))
        if hits and self.agent:
            self.block("agent_merge", facts["number"], ", ".join(hits[:5]))
        reviewers = itlib.logins(cfg)
        if hits and not itlib.it_approved(facts["reviews"], reviewers, facts["head"], facts["author"]):
            self.block("merge", facts["number"], ", ".join(hits[:5]),
                       " (%s)" % ", ".join("@" + r for r in reviewers) if reviewers else "")

    def api(self, args, cwd):
        endpoint, fields, method, writes, j = None, [], None, [], 0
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
                if t in ("-X", "--method"):
                    if method is not None:
                        raise Unclear("gh api " + t)
                    method = val.upper()
                if t in ("--input", "-H", "--header", "--hostname"):
                    writes.append(t)  # a read may carry these; a write may not
                if t in API_FIELD:
                    fields.append((t, val))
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
        if method in (None, "GET") and "--input" not in writes:
            if not fields:
                return
            if endpoint.strip("/").casefold() == "graphql":
                for _, f in fields:
                    v = f.split("=", 1)[-1]
                    if v.startswith("@") or "mutation" in unicodedata.normalize("NFKC", f).casefold():
                        self.block("github_write", "gh api graphql mutation")
                return
        self.rest_write(endpoint, method or "POST", fields, writes, cwd)

    def rest_write(self, endpoint, method, fields, writes, cwd):
        """A REST write passes only as the spelling of a gh pr action this hook allows (REST_WRITES), on the session's origin
        repo, with the fields that action takes; a file it sends must lie in the agent's scratch folder."""
        m = re.match(r"^/?repos/([^/]+/[^/]+)/(.+)$", endpoint)
        rule = m and next((r for r in REST_WRITES if r[0] == method and re.match("^%s$" % r[1], m.group(2))), None)
        if not rule or writes:
            self.block("github_write", "gh api -X %s %s" % (method, endpoint))
        if not cwd:
            raise Unclear("gh api (thư mục không rõ)")
        if m.group(1).casefold() != self.origin_repo(cwd).casefold():
            self.block("github_write", "gh api %s (repo khác origin)" % endpoint)
        vals = {}
        for t, f in fields:
            k, sep, v = f.partition("=")
            if not sep or k not in rule[2] or k in vals and not k.endswith("[]") or \
                    t in ("-F", "--field") and v.startswith("@") and not scratch_file(v[1:], cwd):
                self.block("github_write", "gh api %s %s" % (endpoint, f[:60]))
            vals[k] = v
        if rule[1].endswith("/merge"):
            if vals.get("merge_method", "merge") not in ("merge", "squash", "rebase"):
                self.block("github_write", "gh api %s merge_method" % endpoint)
            self.merge_check(m.group(2).split("/")[1], m.group(1), vals.get("sha"), cwd)

    def origin_repo(self, cwd):
        """owner/name of the remote origin of cwd's repo, the one repo a REST write may target."""
        root = self.root(cwd)
        rc, out, _ = run(["git", "-C", root, "config", "--get", "remote.origin.url"]) if root else (1, "", "")
        repo = itlib.repo_of(out) if rc == 0 else ""
        if not repo:
            raise itlib.Fail("no GitHub remote origin")
        return repo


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
        nonlocal w, pending_redirect, words, redirects
        if w is not None:
            if pending_redirect:
                redirects.append(w)
                pending_redirect = False
            elif w.text in ("{", "}") and not w.quoted_head:  # a group: the command before it ends here (coproc NAME { ...)
                if words or redirects:
                    segs.append((words, redirects))
                words, redirects = [], []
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
        elif c == "{" and (w is not None or i + 1 < n and cmd[i + 1] not in " \t\n;&|()"):
            j = i + 1
            while j < n and cmd[j] not in "{} \t\n;&|()<>'\"`\\$":
                j += 1
            if j >= n or cmd[j] != "}" or "," in cmd[i:j] or ".." in cmd[i:j]:
                raise Unclear("ngoặc nhọn trong chữ")
            cur().text += cmd[i:j + 1]  # {} @{u} HEAD@{1}: bash keeps these as they are
            i = j + 1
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
        return BLOCK_EXIT
    except Exception:  # fail open on its own failure: it runs for everyone and must not stop unrelated work
        return 0


if __name__ == "__main__":
    sys.exit(main())
