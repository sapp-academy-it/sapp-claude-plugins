#!/usr/bin/env python3
"""Set up a department repo for staff who do not know Git: one branch, one PR, never a push to main, never a merge.

  python3 -I bootstrap.py plan  <repo folder | owner/name> --config <org config.json>   # diff of every file, writes nothing
  python3 -I bootstrap.py apply <repo folder | owner/name> --config <org config.json>   # branch + commit + push + PR

The files come from this skill's assets/ (templates by language, the it-support tooling, the agent). Files the skill owns are
written whole; files the repo owns (CLAUDE.md, CONTRIBUTING.md, the PR template, CODEOWNERS) get one section between two markers;
JSON files (.claude/settings.json, .vibemaestro/sdlc.json) are merged key by key. A second run with the same config changes
nothing. Exit 0: done or nothing to change; 1: refused (the message says why); 64: bad usage. Python 3.9+, standard library only.
"""
import argparse
import copy
import datetime
import difflib
import json
import os
import re
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(SKILL, "assets")
TOOLING = os.path.join(ASSETS, "tooling")
sys.path.insert(0, TOOLING)
import itlib  # noqa: E402

TOOL_FILES = ("itlib.py", "guard.py", "itsupport.py", "flag_push.py", "py.sh")
HOOK_CMD = 'sh "$CLAUDE_PROJECT_DIR/.claude/it-support/py.sh" guard.py'
DENY = ["Edit(/.claude/**)", "Write(/.claude/**)", "NotebookEdit(/.claude/**)", "Edit(/.vibemaestro/**)",
        "Write(/.vibemaestro/**)", "NotebookEdit(/.vibemaestro/**)", "Bash(git push --force*)", "Bash(git push -f*)",
        "Bash(gh auth token*)"]
MD_BEGIN, MD_END = "<!-- repo-bootstrap:begin (IT quản lý, đừng sửa tay / managed by IT) -->", "<!-- repo-bootstrap:end -->"
CO_BEGIN, CO_END = "# repo-bootstrap:begin (IT quản lý, đừng sửa tay / managed by IT)", "# repo-bootstrap:end"
REPO_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$")
CODEOWNERS_PLACES = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")
CO_NOTE = {"vi": "# IT duyệt các đường dẫn dưới đây. Chỉ có hiệu lực khi tổ chức dùng gói GitHub trả phí và bật bắt buộc review "
                 "của Code Owners;\n# trên gói Free, file này chỉ gợi ý người review.",
           "en": "# IT reviews the paths below. Effective only on a paid GitHub plan with required Code Owner review;\n"
                 "# on Free this file only suggests reviewers."}
PR_TEXT = {
    "vi": ("Cài it-support cho repo (repo-bootstrap)",
           "PR này do IT tạo bằng skill `repo-bootstrap`. Nó cài:\n\n- mục Git trong `CLAUDE.md` và hướng dẫn trong "
           "`CONTRIBUTING.md` cho người chưa dùng Git;\n- agent `it-support` và script của nó trong `.claude/`;\n- rào chặn "
           "merge (hook trong `.claude/settings.json`, chặn khi lỗi);\n- mẫu PR, `CODEOWNERS`, workflow `it-review-flag`, "
           "`merge.deny_globs` trong `.vibemaestro/sdlc.json`.\n\nGiới hạn: trên gói GitHub Free, nút Merge trên web không bị "
           "chặn; workflow báo sau khi merge. `CODEOWNERS` chỉ có hiệu lực trên gói trả phí có bắt buộc review. Rào cần "
           "Claude Code 2.1.295 trở lên để chặn khi hook không chạy được.\n\nPR này chạm vùng cần IT duyệt: IT review rồi "
           "merge."),
    "en": ("Set up it-support for this repo (repo-bootstrap)",
           "IT opened this PR with the `repo-bootstrap` skill. It installs:\n\n- a Git section in `CLAUDE.md` and a guide in "
           "`CONTRIBUTING.md` for people new to Git;\n- the `it-support` agent and its scripts in `.claude/`;\n- the merge guard "
           "(a hook in `.claude/settings.json` that blocks on failure);\n- the PR template, `CODEOWNERS`, the `it-review-flag` "
           "workflow, `merge.deny_globs` in `.vibemaestro/sdlc.json`.\n\nLimits: on GitHub Free the web Merge button is not "
           "blocked; the workflow reports after the merge. `CODEOWNERS` is effective only on a paid plan with required review. "
           "The guard needs Claude Code 2.1.295 or later to block when the hook cannot run.\n\nThis PR touches paths that need "
           "IT review: IT reviews and merges it."),
}


class Refuse(Exception):
    pass


# ------------------------------------------------------------------ config

def load_org_config(path):
    try:
        with open(path, encoding="utf-8") as f:
            c = json.load(f)
    except (OSError, ValueError) as e:
        raise Refuse("không đọc được file cấu hình %s (%s)" % (path, e.__class__.__name__))
    if not isinstance(c, dict):
        raise Refuse("file cấu hình phải là một object JSON")
    known = {"language", "it_reviewers", "it_team", "it_contact", "extra_dangerous_paths", "actions_runner", "default_branch"}
    bad = sorted(set(c) - known)
    if bad:
        raise Refuse("khoá lạ trong file cấu hình: %s" % ", ".join(bad))
    probe = dict(c, default_branch=c.get("default_branch") or "main")
    problems = itlib.check_config(probe)
    extra = c.get("extra_dangerous_paths", [])
    if not isinstance(extra, list) or not all(itlib.glob_ok(g) for g in extra):
        problems.append("extra_dangerous_paths must be a list of globs in the kit's syntax ('**' only as a whole segment; "
                        "no leading '/', no '[ ] { } \\')")
    runner = c.get("actions_runner", "ubuntu-latest")
    if not isinstance(runner, str) or not re.match(r"^[A-Za-z0-9._-]+$", runner):
        problems.append("actions_runner must be one runner label")
    if problems:
        raise Refuse("file cấu hình sai: " + "; ".join(problems))
    return c


# ------------------------------------------------------------------ rendering

def asset(*parts):
    with open(os.path.join(ASSETS, *parts), encoding="utf-8") as f:
        return f.read()


def read_target(target, rel):
    p = os.path.join(target, rel)
    check_inside(target, rel)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return f.read()


def check_inside(target, rel):
    """Refuse a path whose folder or file is a symlink: writing through it could land outside the repo."""
    cur = target
    for part in rel.split("/"):
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            raise Refuse("%s là symlink trong repo đích; không ghi qua symlink" % rel)


def with_section(current, body, begin, end):
    """The file with our section between markers: appended when absent, replaced when present once, refused otherwise."""
    section = "%s\n%s%s\n" % (begin, body if body.endswith("\n") else body + "\n", end)
    if current is None:
        return section
    lines = current.split("\n")
    b = [i for i, x in enumerate(lines) if x.strip() == begin]
    e = [i for i, x in enumerate(lines) if x.strip() == end]
    if not b and not e:
        return current.rstrip("\n") + "\n\n" + section
    if len(b) != 1 or len(e) != 1 or b[0] > e[0]:
        raise Refuse("dấu mốc repo-bootstrap trong file bị hỏng (phải có đúng một cặp begin/end); sửa tay rồi chạy lại")
    head = "\n".join(lines[:b[0]])
    tail = "\n".join(lines[e[0] + 1:])
    return (head + "\n" if head else "") + section + (tail.lstrip("\n") if tail.strip() else "")


def merged_settings(current):
    try:
        s = json.loads(current) if current is not None else {}
    except ValueError:
        raise Refuse(".claude/settings.json của repo đích không phải JSON hợp lệ; sửa tay rồi chạy lại")
    if not isinstance(s, dict):
        raise Refuse(".claude/settings.json của repo đích không phải object JSON")
    new = copy.deepcopy(s)
    perms = new.setdefault("permissions", {})
    if not isinstance(perms, dict):
        raise Refuse(".claude/settings.json: permissions không phải object")
    deny = perms.setdefault("deny", [])
    if not isinstance(deny, list):
        raise Refuse(".claude/settings.json: permissions.deny không phải danh sách")
    deny += [r for r in DENY if r not in deny]
    perms["disableBypassPermissionsMode"] = "disable"
    new.pop("disableAllHooks", None)
    hooks = new.setdefault("hooks", {})
    if not isinstance(hooks, dict) or not isinstance(hooks.setdefault("PreToolUse", []), list):
        raise Refuse(".claude/settings.json: hooks.PreToolUse không phải danh sách")
    ours = {"matcher": "*", "hooks": [{"type": "command", "command": HOOK_CMD, "timeout": 60, "onFailure": "block"}]}
    pre = [g for g in hooks["PreToolUse"] if not (isinstance(g, dict) and any(
        isinstance(h, dict) and ".claude/it-support/py.sh" in str(h.get("command", "")) for h in g.get("hooks", [])))]
    hooks["PreToolUse"] = pre + [ours]
    if new == s and current is not None:
        return current
    return json.dumps(new, indent=2, ensure_ascii=False) + "\n"


def merged_sdlc(current, globs):
    try:
        s = json.loads(current) if current is not None else {"schema": 1}
    except ValueError:
        raise Refuse(".vibemaestro/sdlc.json của repo đích không phải JSON hợp lệ")
    if not isinstance(s, dict) or not isinstance(s.get("merge", {}), dict):
        raise Refuse(".vibemaestro/sdlc.json của repo đích có hình dạng lạ (merge phải là object)")
    new = copy.deepcopy(s)
    have = new.setdefault("merge", {}).get("deny_globs") or []
    if not isinstance(have, list):
        raise Refuse(".vibemaestro/sdlc.json: merge.deny_globs không phải danh sách")
    new["merge"]["deny_globs"] = have + [g for g in globs if g not in have]
    if new == s and current is not None:
        return current
    return json.dumps(new, indent=2, ensure_ascii=False) + "\n"


def codeowners(globs, owners, lang):
    lines = [CO_NOTE[lang]]
    for g in globs:
        lines.append("%s %s" % (g if g.startswith("**/") else "/" + g, " ".join(owners)))
    return "\n".join(lines) + "\n"


def render(target, org, default_branch):
    """{relative path: new text} for every file the setup owns or touches."""
    lang = org["language"]
    globs = list(itlib.FLOOR) + [g for g in org.get("extra_dangerous_paths", []) if g not in itlib.FLOOR]
    cfg = {"language": lang, "default_branch": default_branch, "it_reviewers": org["it_reviewers"],
           "it_team": org.get("it_team"), "it_contact": org["it_contact"]}
    owners = ["@" + r for r in org["it_reviewers"]] + (["@" + org["it_team"]] if org.get("it_team") else [])
    subst = {"@@IT_CONTACT@@": org["it_contact"], "@@DEFAULT_BRANCH@@": default_branch,
             "@@DANGEROUS@@": "\n".join("- `%s`" % g for g in globs), "@@RUNNER@@": org.get("actions_runner", "ubuntu-latest")}

    def fill(text):
        for k, v in subst.items():
            text = text.replace(k, v)
        return text
    out = {}
    for f in TOOL_FILES:
        with open(os.path.join(TOOLING, f), encoding="utf-8") as fh:
            out[".claude/it-support/" + f] = fh.read()
    out[".claude/it-support/config.json"] = json.dumps(cfg, indent=2, ensure_ascii=False) + "\n"
    out[".claude/agents/it-support.md"] = asset("..", "agent", *([] if lang == "vi" else ["en"]), "it-support.md")
    out[".github/workflows/it-review-flag.yml"] = fill(asset("tooling", "it-review-flag.yml"))
    out[".claude/settings.json"] = merged_settings(read_target(target, ".claude/settings.json"))
    out[".vibemaestro/sdlc.json"] = merged_sdlc(read_target(target, ".vibemaestro/sdlc.json"), globs)
    for rel, tpl in (("CLAUDE.md", "claude-section.md"), ("CONTRIBUTING.md", "contributing.md"),
                     (".github/pull_request_template.md", "pull_request_template.md")):
        out[rel] = with_section(read_target(target, rel), fill(asset("templates", lang, tpl)), MD_BEGIN, MD_END)
    co = next((p for p in CODEOWNERS_PLACES if os.path.exists(os.path.join(target, p))), ".github/CODEOWNERS")
    out[co] = with_section(read_target(target, co), codeowners(globs, owners, lang), CO_BEGIN, CO_END)
    return out


def changes(target, rendered):
    """[(path, old text or None, new text)] of the files that differ."""
    res = []
    for rel in sorted(rendered):
        old = read_target(target, rel)
        if old != rendered[rel]:
            res.append((rel, old, rendered[rel]))
    return res


def show(diff):
    for rel, old, new in diff:
        print("%s %s" % ("tạo mới" if old is None else "cập nhật", rel))
        sys.stdout.writelines(difflib.unified_diff((old or "").splitlines(True), new.splitlines(True),
                                                   "a/" + rel, "b/" + rel))
        print()


# ------------------------------------------------------------------ git

def git(target, *args, ok=(0,)):
    rc, out, err = itlib.run(["git", "-C", target] + list(args), timeout=300)
    if rc not in ok:
        raise Refuse("git %s: %s" % (args[0], (err or out).strip()[:300]))
    return rc, out.strip()


def default_branch_of(target, org):
    if org.get("default_branch"):
        return org["default_branch"]
    rc, out, _ = itlib.run(["git", "-C", target, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD"])
    if rc == 0 and out.strip().startswith("origin/"):
        return out.strip()[len("origin/"):]
    rc, out, _ = itlib.run(["git", "-C", target, "symbolic-ref", "--short", "-q", "HEAD"])
    return out.strip() if rc == 0 and out.strip() else "main"


def ready_to_branch(target, default):
    if not os.path.isdir(os.path.join(target, ".git")):
        raise Refuse("%s không phải một repo git" % target)
    if git(target, "status", "--porcelain=v1", "--untracked-files=all")[1]:
        raise Refuse("repo đích còn thay đổi chưa commit; dọn sạch rồi chạy lại")
    git(target, "fetch", "--quiet", "origin", default)
    if git(target, "symbolic-ref", "--short", "-q", "HEAD", ok=(0, 1))[1] != default:
        raise Refuse("repo đích phải đang ở nhánh %s" % default)
    if git(target, "rev-parse", "HEAD")[1] != git(target, "rev-parse", "origin/" + default)[1]:
        raise Refuse("nhánh %s ở máy khác origin/%s; chạy git pull rồi chạy lại" % (default, default))


def branch_name(target):
    base = "it-support/setup-" + datetime.date.today().isoformat()
    name, k = base, 2
    while git(target, "rev-parse", "--verify", "--quiet", "refs/heads/" + name, ok=(0, 1))[0] == 0 or \
            git(target, "ls-remote", "--heads", "origin", name)[1]:
        name, k = "%s-%d" % (base, k), k + 1
    return name


def apply(target, org, default, diff):
    branch = branch_name(target)
    if branch.casefold() in itlib.protected_branches({"default_branch": default}):
        raise Refuse("tên nhánh trùng nhánh chính")
    git(target, "switch", "--quiet", "-c", branch)
    for rel, _, new in diff:
        check_inside(target, rel)
        p = os.path.join(target, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
        if rel.endswith(".sh"):
            os.chmod(p, 0o755)
    git(target, "add", "--", *[rel for rel, _, _ in diff])
    git(target, "commit", "--quiet", "-m", "chore: set up it-support (repo-bootstrap)")
    git(target, "push", "--quiet", "origin", "HEAD:refs/heads/" + branch)
    title, body = PR_TEXT[org["language"]]
    rc, out, err = itlib.run(["gh", "pr", "create", "--base", default, "--head", branch, "--title", title, "--body-file", "-"],
                             cwd=target, stdin=body, timeout=120)
    git(target, "switch", "--quiet", default)
    if rc != 0:
        raise Refuse("đã đẩy nhánh %s nhưng không mở được PR: %s" % (branch, (err or out).strip()[:300]))
    return branch, out.strip().split("\n")[-1]


def resolve(target, workdir):
    if os.path.isdir(target):
        return os.path.abspath(target)
    if REPO_NAME.match(target):
        dest = os.path.join(workdir, target.split("/")[1])
        rc, out, err = itlib.run(["gh", "repo", "clone", target, dest, "--", "--quiet"], timeout=600)
        if rc != 0:
            raise Refuse("không clone được %s: %s" % (target, (err or out).strip()[:300]))
        return dest
    raise Refuse("%s không phải thư mục cũng không phải owner/name" % target)


def main(argv):
    p = argparse.ArgumentParser(prog="bootstrap.py")
    p.add_argument("mode", choices=("plan", "apply"))
    p.add_argument("target")
    p.add_argument("--config", required=True)
    a = p.parse_args(argv)
    workdir = tempfile.mkdtemp(prefix="repo-bootstrap-")
    try:
        org = load_org_config(a.config)
        target = resolve(a.target, workdir)
        default = default_branch_of(target, org)
        diff = changes(target, render(target, org, default))
        if not diff:
            print("Không có gì thay đổi: repo đã cài đúng cấu hình này.")
            return 0
        show(diff)
        if a.mode == "plan":
            print("%d file sẽ đổi. Chạy lại với apply để tạo nhánh và PR." % len(diff))
            return 0
        ready_to_branch(target, default)
        diff = changes(target, render(target, org, default))  # after the fetch, on the main branch
        if not diff:
            print("Không có gì thay đổi: repo đã cài đúng cấu hình này.")
            return 0
        branch, url = apply(target, org, default, diff)
        print("Đã đẩy nhánh %s và mở PR: %s" % (branch, url))
        print("IT review rồi merge PR này; skill không merge.")
        return 0
    except Refuse as e:
        print("repo-bootstrap từ chối: %s" % e, file=sys.stderr)
        return 1
    except itlib.Fail as e:
        print("repo-bootstrap từ chối: %s" % e, file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
