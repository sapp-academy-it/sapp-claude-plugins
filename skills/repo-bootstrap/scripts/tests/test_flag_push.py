"""The workflow checker (flag_push.py) on the real compare, commit-pulls and PR outputs."""
import json
import os
import subprocess
import sys

import support

R = "hoasen-demo/sales-agents"
B, A = "1" * 40, "2" * 40


class FlagPush(support.RepoCase):
    def setUp(self):
        super().setUp()
        self.install()
        self.cmp = support.fixture_json("gh", "compare.json")
        self.pulls = support.fixture_json("gh", "commit-pulls.json")

    def run_flag(self):
        p = subprocess.run([sys.executable, "-I", os.path.join(self.repo, ".claude", "it-support", "flag_push.py"), R, B, A],
                           capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def table(self, dangerous=True, approved=False, pulls=None):
        cmp = json.loads(json.dumps(self.cmp))
        files = support.fixture_json("gh", "files.json")
        if dangerous:
            cmp["files"][0]["filename"] = ".claude/settings.json"
            files[3] = dict(files[3], filename=".claude/settings.json")
        t = {"api repos/%s/compare/%s...%s" % (R, B, A): {"out": json.dumps(cmp)},
             "pr view 52 -R %s --json number,url" % R: {"out": json.dumps({"number": 52, "url": "https://github.com/%s/pull/52"
                                                                                                % R})},
             "api repos/%s/pulls/52" % R: {"out": support.fixture("gh", "pull.json")},
             "api --paginate repos/%s/pulls/52/files?per_page=100" % R: {"out": json.dumps(files)},
             "api --paginate repos/%s/pulls/52/reviews?per_page=100" % R:
                 {"out": support.fixture("gh", "reviews-approved.json") if approved else "[]"},
             "label create can-it-duyet --repo %s --color D93F0B --description Cần IT duyệt / IT review" % R: {"out": ""},
             "issue create --repo %s --title [can-it-duyet] Thay đổi vùng cần IT duyệt đã vào main mà chưa có IT duyệt "
             "--label can-it-duyet --body-file -" % R: {"out": "https://github.com/%s/issues/7\n" % R},
             "pr comment 52 --repo %s --body-file -" % R: {"out": ""}}
        for c in cmp["commits"]:
            t["api repos/%s/commits/%s/pulls" % (R, c["sha"])] = {"out": json.dumps(self.pulls if pulls is None else pulls)}
        self.gh(t)

    def calls(self, *prefix):
        return [c for c in self.gh_calls() if c["args"][:len(prefix)] == list(prefix)]

    def test_a_push_without_dangerous_paths_is_quiet(self):
        self.table(dangerous=False)
        self.assertEqual(self.run_flag(), (0, "no unapproved change to IT-review paths\n"))
        self.assertEqual(self.calls("issue"), [])

    def test_a_merged_pr_without_it_approval_opens_a_labelled_issue_and_comments(self):
        self.table()
        rc, out = self.run_flag()
        self.assertEqual(rc, 1, out)
        body = self.calls("issue", "create")[0]["stdin"]
        self.assertIn("@it-reviewer-1 @hoasen-demo/it", body)
        self.assertIn("PR #52", body)
        self.assertIn("`.claude/settings.json`", body)
        self.assertIn("issues/7", self.calls("pr", "comment")[0]["stdin"])

    def test_a_pr_approved_by_it_on_its_head_is_not_flagged(self):
        self.table(approved=True)
        self.assertEqual(self.run_flag()[0], 0)
        self.assertEqual(self.calls("issue"), [])

    def test_a_direct_push_is_flagged(self):
        self.table(pulls=[])
        rc, _ = self.run_flag()
        self.assertEqual(rc, 1)
        self.assertIn("được đẩy thẳng, không qua PR", self.calls("issue", "create")[0]["stdin"])

    def test_a_push_with_300_files_is_flagged_for_a_manual_check(self):
        self.table(dangerous=False)
        with open(self.table_path) as f:
            t = json.load(f)
        cmp = json.loads(t["api repos/%s/compare/%s...%s" % (R, B, A)]["out"])
        cmp["files"] = (cmp["files"] * 6)[:300]
        t["api repos/%s/compare/%s...%s" % (R, B, A)]["out"] = json.dumps(cmp)
        self.gh(t)
        self.assertEqual(self.run_flag()[0], 1)
        self.assertIn("300 file trở lên", self.calls("issue", "create")[0]["stdin"])

    def test_a_gh_failure_exits_2_without_an_issue(self):
        self.gh({})
        self.assertEqual(self.run_flag()[0], 2)
        self.assertEqual(self.calls("issue"), [])

    def test_the_path_list_comes_from_the_checker_folder_not_the_push(self):
        # the workflow lays out the BEFORE copy; a list widened there is what counts
        with open(os.path.join(self.repo, ".vibemaestro", "sdlc.json")) as f:
            s = json.load(f)
        s["merge"]["deny_globs"].append("reports/**")
        with open(os.path.join(self.repo, ".vibemaestro", "sdlc.json"), "w") as f:
            json.dump(s, f)
        self.table(dangerous=False)
        self.assertEqual(self.run_flag()[0], 1)
