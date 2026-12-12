#!/usr/bin/env python3
"""Run by the it-review-flag workflow on every push to the main branch: a change to an IT-review path that came in without an
IT approval (a direct push, or a PR merged with no IT reviewer's APPROVED review on its head) gets an issue labelled
can-it-duyet that names IT, and a comment on the PR. Exit 0: nothing to flag; 1: flagged (the run shows red); 2: could not check.

  python3 -I flag_push.py <owner/repo> <before sha> <after sha>

The workflow fetches this file, itlib.py, the config and .vibemaestro/sdlc.json from the commit BEFORE the push (the push itself may
have weakened them) into a folder laid out like the repo, so ROOT is that folder. GH_TOKEN is the workflow's token.
Python 3.9+, standard library only.
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import itlib  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
COMPARE_CAP = 300  # the compare API lists at most 300 files

TEXT = {
    "vi": {"title": "[%s] Thay đổi vùng cần IT duyệt đã vào %s mà chưa có IT duyệt",
           "body": "%s\n\nLần đẩy %s…%s lên `%s` chạm vùng cần IT duyệt mà không có IT Approve:\n\n%s\n\nĐường dẫn: %s\n\n"
                   "Việc cần làm: IT xem lại thay đổi; nếu không ổn thì mở PR hoàn tác. Trên gói GitHub Free, GitHub không "
                   "chặn được nút Merge, nên workflow này báo sau khi merge.",
           "direct": "- commit %s được đẩy thẳng, không qua PR",
           "pr": "- PR #%s (%s) chưa có IT Approve trên commit cuối",
           "cap": "- lần đẩy có từ %s file trở lên, không đọc hết được: IT kiểm tay",
           "comment": "%s PR này đã vào `%s` khi chưa có IT duyệt, dù chạm vùng cần IT duyệt (%s). Xem issue %s."},
    "en": {"title": "[%s] A change to IT-review paths reached %s without IT approval",
           "body": "%s\n\nThe push %s…%s to `%s` touches paths that need IT review without an IT approval:\n\n%s\n\nPaths: %s\n\n"
                   "To do: IT reviews the change and, if it is not fine, opens a revert PR. On GitHub Free the Merge button "
                   "cannot be blocked, so this workflow reports after the merge.",
           "direct": "- commit %s was pushed directly, not through a PR",
           "pr": "- PR #%s (%s) has no IT approval on its last commit",
           "cap": "- the push has %s files or more and could not be read in full: IT checks by hand",
           "comment": "%s This PR reached `%s` without IT approval although it touches IT-review paths (%s). See issue %s."},
}


def findings(repo, before, after, cfg, globs):
    """(problem lines, dangerous paths, [(pr number, url)]) of one push."""
    cmp = itlib.gh_json(["api", "repos/%s/compare/%s...%s" % (repo, before, after)])[0]
    files, commits = cmp.get("files") or [], cmp.get("commits") or []
    t = TEXT[cfg["language"]]
    hits = itlib.danger_of(files, globs)
    lines, prs = [], []
    if len(files) >= COMPARE_CAP:
        lines.append(t["cap"] % COMPARE_CAP)
    if not hits and not lines:
        return [], [], []
    seen = set()
    for c in commits:
        pulls = [p for p in itlib.gh_json(["api", "repos/%s/commits/%s/pulls" % (repo, c["sha"])])[0]
                 if isinstance(p, dict) and p.get("merged_at")]
        if not pulls:
            lines.append(t["direct"] % c["sha"][:7])
            continue
        for p in pulls:
            if p["number"] in seen:
                continue
            seen.add(p["number"])
            f = itlib.pr_facts(str(p["number"]), repo)
            if itlib.danger_of(f["files"], globs) and not itlib.it_approved(f["reviews"], cfg["it_reviewers"], f["head"],
                                                                             f["author"]):
                lines.append(t["pr"] % (p["number"], p["html_url"]))
                prs.append((p["number"], p["html_url"]))
    return lines, hits, prs


def main(argv):
    if len(argv) != 3:
        print("usage: flag_push.py <owner/repo> <before> <after>", file=sys.stderr)
        return 2
    repo, before, after = argv
    try:
        cfg = itlib.load_config(ROOT)
        globs = itlib.deny_globs(ROOT)
        lines, hits, prs = findings(repo, before, after, cfg, globs)
        if not lines:
            print("no unapproved change to IT-review paths")
            return 0
        t = TEXT[cfg["language"]]
        who = " ".join("@" + r for r in cfg["it_reviewers"]) + (" @" + cfg["it_team"] if cfg.get("it_team") else "")
        body = t["body"] % (who, before[:7], after[:7], cfg["default_branch"], "\n".join(lines),
                            ", ".join("`%s`" % h for h in hits[:20]) or "-")
        itlib.run(["gh", "label", "create", itlib.LABEL, "--repo", repo, "--color", "D93F0B", "--description",
                   "Cần IT duyệt / IT review"])
        rc, out, err = itlib.run(["gh", "issue", "create", "--repo", repo, "--title", t["title"] % (itlib.LABEL,
                                  cfg["default_branch"]), "--label", itlib.LABEL, "--body-file", "-"], stdin=body)
        if rc != 0:
            print("could not open the issue: %s" % err.strip()[:300], file=sys.stderr)
            return 2
        issue = out.strip().split("\n")[-1]
        for n, _ in prs:
            itlib.run(["gh", "pr", "comment", str(n), "--repo", repo, "--body-file", "-"],
                      stdin=t["comment"] % (who, cfg["default_branch"], ", ".join(hits[:5]), issue))
        print("flagged: %s" % issue)
        return 1
    except (itlib.Fail, KeyError, TypeError, ValueError) as e:
        print("could not check this push: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
