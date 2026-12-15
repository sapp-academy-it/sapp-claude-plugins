"""Shared by hook.py and helper.py: which changed paths need IT review, the repo's IT marker, files that look like secrets.

Reads files only; it never starts a program or opens the network (helper.py must not, see references/contract.md).
Dangerous paths are FLOOR (fixed here, nothing removes them) plus `extra_dangerous` of the marker plus `merge.deny_globs` of
`.vibemaestro/sdlc.json`. Globs use the kit's syntax (segments split on '/', '**' only as a whole segment, '*' and '?' inside one
segment, no '[ ] { } \\') and match case-insensitively, as a macOS or Windows checkout sees a path.
Python 3.9+, standard library only.
"""
import json
import os
import re
import unicodedata

FLOOR = ("**/.claude/**", "**/.claude-plugin/**", "**/.mcp.json", "**/hooks/**", ".github/**", "**/CODEOWNERS",
         ".vibemaestro/**", ".githooks/**", ".husky/**", ".pre-commit-config.yaml")
LABEL = "can-it-duyet"
MARKER = ".vibemaestro/it-support.json"
SDLC = ".vibemaestro/sdlc.json"
CONTACT = {"vi": "kênh liên hệ nội bộ của IT", "en": "IT's internal contact channel"}
LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
TEAM = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9._-]*$")
BRANCH = re.compile(r"^[A-Za-z0-9._/-]+$")
SHORT_NAME = re.compile(r"~\d+(?:\.|$)")  # a Windows 8.3 name such as CLAUDE~1 may stand for .claude
MAX_FILE = 50 * 1024 * 1024
SECRET_NAME = re.compile(r"(?i)(?:^|/)(?:\.env(?:\.(?!example$|sample$|template$)[^/]*)?|[^/]*\.(?:pem|key|p12|pfx|kdbx|jks)|"
                         r"id_(?:rsa|dsa|ecdsa|ed25519)|credentials(?:\.json)?|service-account[^/]*\.json)$")
SECRET_TEXT = re.compile(r"gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,}|(?<![A-Za-z0-9])sk-(?:ant-|proj-)?"
                         r"(?=[A-Za-z_-]*[0-9])[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|xox[abposr]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
                         r"AIza[0-9A-Za-z_-]{35}")
SCAN_FILE = 2 * 1024 * 1024
SCAN_TOTAL = 64 * 1024 * 1024


class Fail(Exception):
    """Anything that stops a decision."""


def glob_ok(g):
    if not isinstance(g, str) or not g or g.startswith("/") or any(c in g for c in "\\[]{}") or \
            any(ord(c) < 32 for c in g):
        return False
    segs = g.split("/")
    return all(s and s not in (".", "..") and ("**" not in s or s == "**") for s in segs)


def glob_regex(g):
    """The kit's glob: `**/` any number of directories (also none), `**` anything, `*` and `?` inside one segment."""
    out, i = [], 0
    while i < len(g):
        if g.startswith("**/", i):
            out.append(r"(?:[^/]+/)*")
            i += 3
        elif g.startswith("**", i):
            out.append(r".*")
            i += 2
        elif g[i] == "*":
            out.append(r"[^/]*")
            i += 1
        elif g[i] == "?":
            out.append(r"[^/]")
            i += 1
        else:
            out.append(re.escape(g[i]))
            i += 1
    return re.compile("^" + "".join(out) + r"\Z", re.S)


def normalize(p):
    """A repo path as the strictest checkout reads it (NFC, case-folded, `\\` as `/`, `.` and `..` resolved, the trailing dots and
    spaces Windows drops), or None when it cannot be read safely (escapes the root, a `:`, a control character, an 8.3 name)."""
    if not isinstance(p, str) or not p or ":" in p or any(ord(c) < 32 or ord(c) == 127 for c in p):
        return None
    out = []
    for s in unicodedata.normalize("NFC", p).replace("\\", "/").split("/"):
        if s in ("", "."):
            continue
        if s == "..":
            if not out:
                return None
            out.pop()
            continue
        s = s.rstrip(" .")
        if not s or SHORT_NAME.search(s):
            return None
        out.append(s.casefold())
    return "/".join(out) if out else None


def dangerous(path, globs):
    n = normalize(path)
    return n is None or any(glob_regex(g.casefold()).match(n) for g in globs)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise Fail("%s cannot be read (%s)" % (os.path.basename(path), e.__class__.__name__))


def marked(root):
    return bool(root) and os.path.isfile(os.path.join(root, MARKER))


def config(root):
    """The marker of the repo at root, every key checked. A key that is missing or wrong takes its safe default, so a broken
    marker neither opens the gate (no reviewer counts) nor blocks ordinary Git work. Unknown keys are ignored."""
    try:
        m = read_json(os.path.join(root, MARKER)) if root else None
    except Fail:
        m = None
    m = m if isinstance(m, dict) and m.get("schema") == 1 else {}
    lang = m.get("language") if m.get("language") in ("vi", "en") else "vi"
    rev = m.get("it_reviewers")
    rev = [r for r in rev if isinstance(r, str) and (LOGIN.match(r) or TEAM.match(r))] if isinstance(rev, list) else []
    extra = m.get("extra_dangerous")
    extra = [g for g in extra if glob_ok(g)] if isinstance(extra, list) else []
    contact = m.get("it_contact")
    branch = m.get("default_branch")
    return {"marked": marked(root), "language": lang, "it_reviewers": rev, "extra_dangerous": extra,
            "it_contact": contact.strip() if isinstance(contact, str) and contact.strip() else CONTACT[lang],
            "default_branch": branch if isinstance(branch, str) and BRANCH.match(branch) else None}


def logins(cfg):
    """The reviewers whose approval counts: logins only; an org/team entry is only named, never trusted."""
    return [r for r in cfg["it_reviewers"] if "/" not in r]


def deny_globs(root, cfg=None):
    """FLOOR + the marker's extra_dangerous + merge.deny_globs of the repo's .vibemaestro/sdlc.json; Fail when sdlc.json or its
    list cannot be read (the caller cannot tell what is dangerous then)."""
    cfg = cfg or config(root)
    d = read_json(os.path.join(root, SDLC)) if root else None
    extra = d.get("merge", {}).get("deny_globs") if isinstance(d, dict) and isinstance(d.get("merge", {}), dict) else None
    if d is not None and not isinstance(d, dict):
        raise Fail("%s is not a JSON object" % SDLC)
    if extra is not None and (not isinstance(extra, list) or not all(glob_ok(g) for g in extra)):
        raise Fail("merge.deny_globs in %s is not a list of globs" % SDLC)
    out = list(FLOOR)
    for g in cfg["extra_dangerous"] + (extra or []):
        if g not in out:
            out.append(g)
    return out


def json_values(text):
    """Every JSON value in text, one after another (`gh api --paginate` may print one array per page)."""
    dec, i, out = json.JSONDecoder(), 0, []
    text = text.strip()
    while i < len(text):
        v, i = dec.raw_decode(text, i)
        out.append(v)
        while i < len(text) and text[i].isspace():
            i += 1
    return out


def repo_of(url):
    """`owner/name` from a remote URL (https, ssh, scp-like, or a proxy URL ending in /owner/name), or "" when it has no two
    path parts."""
    parts = [p for p in re.split(r"[/:]", re.sub(r"(\.git)?/*$", "", (url or "").strip())) if p]
    repo = "/".join(parts[-2:])
    return repo if len(parts) >= 3 and TEAM.match(repo) else ""


def changed_paths(files):
    """Every path a PR's REST file list touches: the new name and, for a rename or copy, the old one."""
    out = []
    for f in files:
        if not isinstance(f, dict) or not isinstance(f.get("filename"), str):
            raise Fail("a changed file has no filename")
        out.append(f["filename"])
        if f.get("previous_filename") is not None:
            if not isinstance(f["previous_filename"], str):
                raise Fail("a renamed file has a bad old name")
            out.append(f["previous_filename"])
    return out


def danger_of(files, globs):
    return [p for p in changed_paths(files) if dangerous(p, globs)]


def it_approved(reviews, reviewers, head, author):
    """The IT reviewer whose latest deciding review is APPROVED on the PR's head commit, or None. A COMMENTED review decides
    nothing; a later CHANGES_REQUESTED or DISMISSED one takes an approval back; the PR's author never counts."""
    want = {r.casefold() for r in reviewers} - {str(author).casefold()}
    latest = {}
    if not all(isinstance(r, dict) and isinstance(r.get("user"), dict) for r in reviews):
        raise Fail("a review has no user")
    for r in sorted(reviews, key=lambda r: (str(r.get("submitted_at") or ""), r.get("id") or 0)):
        login = str(r["user"].get("login", "")).casefold()
        if login in want and r.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[login] = r
    for login, r in latest.items():
        if r.get("state") == "APPROVED" and r.get("commit_id") == head:
            return r["user"]["login"]
    return None


def secret_problem(root, paths, sizes=True):
    """(kind, path) of the first file with a secret's name ("secret"), with a token inside ("token") or, when sizes, over 50 MB
    ("big"), else None. paths are relative to root; a path that is gone (a deletion) is skipped. Contents are scanned up to
    SCAN_TOTAL bytes in all."""
    budget = SCAN_TOTAL
    for p in paths:
        if SECRET_NAME.search(p.replace("\\", "/")):
            return "secret", p
        full = os.path.join(root, p)
        try:
            size = os.path.getsize(full)
        except OSError:
            continue
        if size > MAX_FILE and sizes:
            return "big", p
        # shortcut: past SCAN_TOTAL bytes only names and sizes are checked, so a huge commit stays within the hook's time limit
        if os.path.isfile(full) and size <= SCAN_FILE and size <= budget:
            budget -= size
            try:
                with open(full, "rb") as f:
                    if SECRET_TEXT.search(f.read().decode("utf-8", "replace")):
                        return "token", p
            except OSError:
                continue
    return None
