"""Shared by guard.py, itsupport.py and flag_push.py: which changed paths need IT review, the it-support config, gh calls.

Dangerous paths are FLOOR (fixed here, no config removes them) plus `merge.deny_globs` of `.vibemaestro/sdlc.json`, the list the
kit's guarded merge reads too: one source of truth. Globs use the kit's syntax (segments split on '/', '**' only as a whole segment,
'*' and '?' inside one segment, no '[ ] { } \\') and match case-insensitively, as a macOS or Windows checkout sees a path.
Python 3.9+, standard library only.
"""
import json
import os
import re
import subprocess
import unicodedata

FLOOR = ("**/.claude/**", "**/.claude-plugin/**", "**/.mcp.json", "**/hooks/**", ".github/**", "**/CODEOWNERS",
         ".vibemaestro/**", ".githooks/**", ".husky/**", ".pre-commit-config.yaml")
LABEL = "can-it-duyet"
CONFIG = ".claude/it-support/config.json"
SDLC = ".vibemaestro/sdlc.json"
HANDLE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
TEAM = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9._-]*$")
SHORT_NAME = re.compile(r"~\d+(?:\.|$)")  # a Windows 8.3 name such as CLAUDE~1 may stand for .claude
GH_TIMEOUT = 20


class Fail(Exception):
    """Anything that stops a decision; callers fail closed on it."""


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


def deny_globs(root):
    """FLOOR plus merge.deny_globs of the repo's .vibemaestro/sdlc.json (absent file: FLOOR only)."""
    return globs_of(read_json(os.path.join(root, SDLC)))


def globs_of(d):
    if d is None:
        return list(FLOOR)
    extra = d.get("merge", {}).get("deny_globs") if isinstance(d, dict) and isinstance(d.get("merge", {}), dict) else None
    if extra is None:
        return list(FLOOR)
    if not isinstance(extra, list) or not all(glob_ok(g) for g in extra):
        raise Fail("merge.deny_globs in %s is not a list of globs" % SDLC)
    return list(FLOOR) + [g for g in extra if g not in FLOOR]


def check_config(c):
    """The problems of an it-support config, one string each (empty: valid)."""
    if not isinstance(c, dict):
        return ["the config is not a JSON object"]
    bad = []
    if c.get("language") not in ("vi", "en"):
        bad.append("language must be vi or en")
    r = c.get("it_reviewers")
    if not isinstance(r, list) or not r or not all(isinstance(x, str) and HANDLE.match(x) for x in r):
        bad.append("it_reviewers must be a non-empty list of GitHub handles")
    if c.get("it_team") is not None and not (isinstance(c["it_team"], str) and TEAM.match(c["it_team"])):
        bad.append("it_team must be org/team")
    if not isinstance(c.get("it_contact"), str) or not c["it_contact"].strip():
        bad.append("it_contact must say how staff reach IT")
    if not isinstance(c.get("default_branch"), str) or not re.match(r"^[A-Za-z0-9._/-]+$", c.get("default_branch") or ""):
        bad.append("default_branch must be a branch name")
    return bad


def load_config(root):
    c = read_json(os.path.join(root, CONFIG))
    if c is None:
        raise Fail("%s is missing" % CONFIG)
    bad = check_config(c)
    if bad:
        raise Fail("%s: %s" % (CONFIG, "; ".join(bad)))
    return c


def protected_branches(cfg):
    return {cfg["default_branch"].casefold(), "main", "master"}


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


def run(args, cwd=None, timeout=GH_TIMEOUT, stdin=None):
    """(rc, stdout, stderr); rc 127 when the program cannot start, 124 on timeout."""
    try:
        p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL)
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
        raise Fail("gh %s failed: %s" % (args[0], (err or out).strip()[:200]))
    try:
        vals = json_values(out)
    except ValueError:
        raise Fail("gh %s printed no JSON" % args[0])
    if not vals:
        raise Fail("gh %s printed nothing" % args[0])
    return vals


def gh_list(endpoint, cwd=None):
    """Every item of a paginated REST list."""
    items = []
    for page in gh_json(["api", "--paginate", endpoint], cwd=cwd):
        if not isinstance(page, list):
            raise Fail("gh api %s did not print a list" % endpoint.split("?")[0])
        items += page
    return items


def pr_facts(selector, repo, cwd=None):
    """{number, repo, head, author, files, changed, reviews} of a PR, from the REST API (renames carry their old path)."""
    args = ["pr", "view"] + ([selector] if selector else []) + (["-R", repo] if repo else []) + ["--json", "number,url"]
    v = gh_json(args, cwd=cwd)[0]
    m = re.match(r"^https://[^/]+/([^/]+/[^/]+)/pull/(\d+)$", v.get("url", "") if isinstance(v, dict) else "")
    if not m or str(v.get("number")) != m.group(2):
        raise Fail("gh pr view printed no PR url")
    full, n = m.group(1), m.group(2)
    pull = gh_json(["api", "repos/%s/pulls/%s" % (full, n)], cwd=cwd)[0]
    files = gh_list("repos/%s/pulls/%s/files?per_page=100" % (full, n), cwd=cwd)
    reviews = gh_list("repos/%s/pulls/%s/reviews?per_page=100" % (full, n), cwd=cwd)
    try:
        facts = {"number": int(n), "repo": full, "head": pull["head"]["sha"], "author": pull["user"]["login"],
                 "changed": pull["changed_files"], "state": pull["state"], "base": pull["base"]["ref"],
                 "files": files, "reviews": reviews}
    except (KeyError, TypeError):
        raise Fail("the PR's API answer lacks a field")
    return facts


def changed_paths(files):
    """Every path a PR's file list touches: the new name and, for a rename or copy, the old one."""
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
