"""The it-support script (itsupport.py), run as the agent runs it, on a real git repo with a local origin and a fake gh."""
import datetime
import json
import os
import subprocess
import sys
import unittest

import support
import itsupport

R = "hoasen-demo/sales-agents"
URL = "https://github.com/%s/pull/52" % R
H = support.HEAD
TODAY = datetime.date.today().isoformat()


class ItCase(support.RepoCase):
    def setUp(self):
        super().setUp()
        self.install()
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)

    def it(self, *args, cwd=None):
        env = dict(os.environ, HOME=self.home, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        p = subprocess.run([sys.executable, "-I", os.path.join(self.repo, ".claude", "it-support", "itsupport.py")] + list(args),
                           cwd=cwd or self.repo, capture_output=True, text=True, env=env)
        return p.returncode, p.stdout.strip() + p.stderr.strip()

    def write(self, rel, text):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def branch(self):
        return support.git(self.repo, "symbolic-ref", "--short", "HEAD")

    def facts(self, dangerous=False, approved=False):
        files = support.fixture_json("gh", "files.json")
        if dangerous:
            files[3] = dict(files[3], filename=".github/workflows/ci.yml")
        return {"pr view 52 --json number,url": {"out": json.dumps({"number": 52, "url": URL})},
                "api repos/%s/pulls/52" % R: {"out": support.fixture("gh", "pull.json")},
                "api --paginate repos/%s/pulls/52/files?per_page=100" % R: {"out": json.dumps(files)},
                "api --paginate repos/%s/pulls/52/reviews?per_page=100" % R:
                    {"out": support.fixture("gh", "reviews-approved.json") if approved else "[]"}}

    def pr_list(self, branch, state):
        out = "[]" if state is None else json.dumps([{"headRefOid": H, "labels": [], "number": 52, "state": state, "url": URL}])
        return {"pr list --head %s --state all --json number,state,url,headRefOid --limit 20" % branch: {"out": out}}

    def called(self, *prefix):
        return [c for c in self.gh_calls() if c["args"][:len(prefix)] == list(prefix)]


class Save(ItCase):
    def test_saving_on_main_opens_a_new_branch_and_leaves_main_alone(self):
        main_before = support.git(self.origin, "rev-parse", "main")
        self.write("reports/tuan-50.md", "Doanh số tuần 50\n")
        rc, out = self.it("save", "--message", "Thêm báo cáo tuần 50")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.branch(), "work/%s-them-bao-cao-tuan-50" % TODAY)
        self.assertIn("vì bạn đang ở bản chính", out)
        self.assertEqual(support.git(self.repo, "log", "-1", "--format=%s"), "Thêm báo cáo tuần 50")
        self.assertEqual(support.git(self.origin, "rev-parse", "main"), main_before)
        self.assertEqual(support.git(self.repo, "rev-parse", "main"), main_before)

    def test_saving_on_a_work_branch_without_pr_commits_in_place(self):
        support.git(self.repo, "switch", "-q", "-c", "work/x")
        self.gh(self.pr_list("work/x", None))
        self.write("a.md", "a\n")
        rc, out = self.it("save", "--message", "a")
        self.assertEqual((rc, self.branch()), (0, "work/x"))
        self.assertTrue(out.startswith("Đã lưu vào nhánh work/x"), out)

    def test_saving_on_a_branch_whose_pr_is_merged_opens_a_new_branch(self):
        support.git(self.repo, "switch", "-q", "-c", "work/x")
        self.gh(self.pr_list("work/x", "MERGED"))
        self.write("a.md", "a\n")
        rc, out = self.it("save", "--message", "Việc sau", "--topic", "Đơn hàng mới")
        self.assertEqual((rc, self.branch()), (0, "work/%s-don-hang-moi" % TODAY))
        self.assertIn("PR trước của nhánh này đã xong", out)

    def test_saving_on_a_branch_waiting_for_it_never_adds_to_that_pr(self):
        support.git(self.repo, "switch", "-q", "-c", "work/cfg")
        self.write(".github/workflows/ci.yml", "on: push\n")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "ci")
        waiting = support.git(self.repo, "rev-parse", "HEAD")
        self.gh(dict(self.pr_list("work/cfg", "OPEN"), **self.facts(dangerous=True)))
        self.write("notes.md", "việc khác\n")
        rc, out = self.it("save", "--message", "Ghi chú")
        self.assertEqual(rc, 0, out)
        self.assertNotEqual(self.branch(), "work/cfg")
        self.assertIn("đang chờ IT duyệt", out)
        self.assertEqual(support.git(self.repo, "rev-parse", "work/cfg"), waiting)
        self.assertNotEqual(subprocess.run(["git", "-C", self.repo, "merge-base", "--is-ancestor", waiting, "HEAD"]).returncode, 0)

    def test_a_secret_file_or_token_is_not_saved(self):
        for rel, text in ((".env", "DB_PASSWORD=x\n"), ("config/prod.pem", "x"),
                          ("notes.md", "token ghp_" + "a" * 36 + "\n"), ("k.txt", "-----BEGIN RSA PRIVATE KEY-----\n")):
            self.write(rel, text)
            rc, out = self.it("save", "--message", "x")
            self.assertEqual(rc, 1, rel)
            self.assertIn("trông như có mật khẩu", out)
            self.assertIn(rel, out)
            self.assertEqual(self.branch(), "main")
            os.remove(os.path.join(self.repo, rel))

    def test_an_example_env_file_is_saved(self):
        self.write(".env.example", "DB_PASSWORD=\n")
        self.assertEqual(self.it("save", "--message", "mẫu cấu hình")[0], 0)

    def test_nothing_to_save(self):
        self.assertEqual(self.it("save", "--message", "x"), (0, "Không có gì mới để lưu."))

    def test_claude_local_files_are_never_committed(self):
        self.write(".claude/settings.local.json", "{}\n")
        self.write("a.md", "a\n")
        self.assertEqual(self.it("save", "--message", "a")[0], 0)
        self.assertEqual(support.git(self.repo, "show", "--name-only", "--format=", "HEAD"), "a.md")

    def test_unknown_identity_asks_for_name_and_email(self):
        support.git(self.repo, "config", "--unset", "user.email")
        self.write("a.md", "a\n")
        rc, out = self.it("save", "--message", "a")
        self.assertEqual(rc, 1)
        self.assertIn("họ tên và email", out)
        self.assertEqual(self.it("identity", "--name", "Nguyễn An", "--email", "bad")[0], 1)
        self.assertEqual(self.it("identity", "--name", "Nguyễn An", "--email", "an@example.invalid")[0], 0)
        self.assertEqual(self.it("save", "--message", "a")[0], 0)

    def test_wrong_folder_is_said_plainly(self):
        rc, out = self.it("status", cwd=self.tmp)
        self.assertEqual(rc, 1)
        self.assertIn("thư mục khác", out)


class Send(ItCase):
    def on_work_branch(self, rel="reports/a.md"):
        support.git(self.repo, "switch", "-q", "-c", "work/a")
        self.write(rel, "a\n")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "Thêm báo cáo")

    def test_sending_from_main_is_refused(self):
        rc, out = self.it("send")
        self.assertEqual(rc, 1)
        self.assertIn("lưu việc giúp tôi", out)

    def test_sending_with_unsaved_changes_is_refused(self):
        self.on_work_branch()
        self.write("b.md", "b\n")
        self.assertEqual(self.it("send")[0], 1)

    def test_a_normal_pr_is_pushed_and_opened(self):
        self.on_work_branch()
        key = "pr list --head work/a --state all --json number,state,url,headRefOid --limit 20"
        t = dict(self.facts(), **{key: [{"out": "[]"}, {"out": json.dumps([{"number": 52, "state": "OPEN", "url": URL}])}],
                                  "pr create --base main --head work/a --title Thêm báo cáo --body-file -": {"out": URL + "\n"}})
        self.gh(t)
        rc, out = self.it("send")
        self.assertEqual(rc, 0, out)
        self.assertIn("PR #52", out)
        self.assertIn("kiểm tra và merge", out)
        self.assertEqual(support.git(self.origin, "rev-parse", "work/a"), support.git(self.repo, "rev-parse", "HEAD"))
        body = self.called("pr", "create")[0]["stdin"]
        self.assertIn("- [ ] Có: -\n- [x] Không", body)
        self.assertEqual(self.called("pr", "edit"), [])

    def test_a_dangerous_pr_is_labelled_it_is_called_and_the_user_told_whom_to_message(self):
        self.on_work_branch(".github/workflows/ci.yml")
        key = "pr list --head work/a --state all --json number,state,url,headRefOid --limit 20"
        t = dict(self.facts(dangerous=True), **{
            key: [{"out": "[]"}, {"out": json.dumps([{"number": 52, "state": "OPEN", "url": URL}])}],
            "pr create --base main --head work/a --title Thêm báo cáo --body-file -": {"out": URL + "\n"},
            "pr edit 52 --add-label can-it-duyet": {"out": URL + "\n"},
            "pr view 52 --json comments": {"out": '{"comments":[]}'},
            "pr comment 52 --body-file -": {"out": URL + "#issuecomment-1\n"}})
        self.gh(t)
        rc, out = self.it("send")
        self.assertEqual(rc, 0, out)
        self.assertIn("cần IT duyệt", out)
        self.assertIn('nhóm chat "IT hỗ trợ"', out)
        self.assertIn("- [x] Có: .github/workflows/ci.yml", self.called("pr", "create")[0]["stdin"])
        self.assertEqual(len(self.called("pr", "edit")), 1)
        comment = self.called("pr", "comment")[0]["stdin"]
        self.assertIn("@it-reviewer-1 @hoasen-demo/it", comment)
        self.assertIn("agent-intake-gate", comment)

    def test_it_is_called_only_once(self):
        self.on_work_branch(".github/workflows/ci.yml")
        key = "pr list --head work/a --state all --json number,state,url,headRefOid --limit 20"
        t = dict(self.facts(dangerous=True), **{
            key: {"out": json.dumps([{"number": 52, "state": "OPEN", "url": URL}])},
            "pr edit 52 --add-label can-it-duyet": {"out": ""},
            "pr view 52 --json comments": {"out": support.fixture("gh", "pr-view-comments.json")}})
        self.gh(t)
        self.assertEqual(self.it("send")[0], 0)
        self.assertEqual(self.called("pr", "comment"), [])

    def test_a_push_refused_because_the_branch_moved_says_update(self):
        self.on_work_branch()
        support.git(self.repo, "push", "-q", "origin", "work/a")
        support.git(self.repo, "reset", "-q", "--hard", "HEAD~1")
        self.write("c.md", "c\n")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "c")
        rc, out = self.it("send")
        self.assertEqual(rc, 1)
        self.assertIn("cập nhật với nhánh chính", out)


class Merge(ItCase):
    def setUp(self):
        super().setUp()
        support.git(self.repo, "switch", "-q", "-c", "work/a")

    def table(self, dangerous=False, approved=False, checks=None, mergeable="MERGEABLE"):
        t = dict(self.facts(dangerous, approved), **self.pr_list("work/a", "OPEN"))
        t["pr checks 52 --json name,state,bucket"] = checks or {"out": support.fixture("gh", "checks.json")}
        real = support.fixture_json("gh", "pr-view-mergeable.json")  # MERGEABLE while the state is BLOCKED (a draft)
        t["pr view 52 --json mergeable,mergeStateStatus"] = {"out": json.dumps(dict(real, mergeable=mergeable))}
        t["pr merge 52 --squash --delete-branch --match-head-commit " + H] = {"out": ""}
        t["pr edit 52 --add-label can-it-duyet"] = {"out": ""}
        t["pr view 52 --json comments"] = {"out": support.fixture("gh", "pr-view-comments.json")}
        self.gh(t)

    def test_a_normal_pr_with_green_checks_is_merged_on_its_checked_head(self):
        self.table()
        rc, out = self.it("merge")
        self.assertEqual(rc, 0, out)
        self.assertIn("Đã đưa PR #52 vào bản chính", out)
        self.assertEqual(len(self.called("pr", "merge")), 1)
        self.assertEqual(self.branch(), "main")

    def test_a_dangerous_pr_is_never_merged(self):
        self.table(dangerous=True)
        rc, out = self.it("merge")
        self.assertEqual(rc, 1)
        self.assertIn("Claude không merge PR này", out)
        self.assertEqual(self.called("pr", "merge"), [])

    def test_a_dangerous_pr_approved_by_it_is_left_to_it(self):
        self.table(dangerous=True, approved=True)
        rc, out = self.it("merge")
        self.assertEqual(rc, 1)
        self.assertIn("IT sẽ merge", out)
        self.assertEqual(self.called("pr", "merge"), [])

    def test_a_failing_check_stops_the_merge(self):
        runs = json.loads(support.fixture("gh", "checks.json"))
        runs[0] = dict(runs[0], bucket="fail", state="FAILURE")
        self.table(checks={"out": json.dumps(runs), "rc": 1})
        rc, out = self.it("merge")
        self.assertEqual(rc, 1)
        self.assertIn("pr-body", out)
        self.assertEqual(self.called("pr", "merge"), [])

    def test_a_pending_check_says_wait(self):
        self.table(checks={"out": support.fixture("gh", "checks-pending.json"), "rc": 8})
        rc, out = self.it("merge")
        self.assertEqual(rc, 1)
        self.assertIn("đang được kiểm tự động (agent-review-check)", out)

    def test_a_repo_without_checks_merges(self):
        self.table(checks={"err": support.fixture("gh", "checks-none.stderr.txt"), "rc": 1})
        self.assertEqual(self.it("merge")[0], 0)

    def test_a_conflicting_pr_says_update_first(self):
        self.table(mergeable="CONFLICTING")
        rc, out = self.it("merge")
        self.assertEqual(rc, 1)
        self.assertIn("cập nhật với nhánh chính", out)

    def test_no_open_pr(self):
        self.gh(self.pr_list("work/a", None))
        self.assertEqual(self.it("merge")[0], 1)


class SwitchSyncDoctor(ItCase):
    def test_work_on_something_else_keeps_the_unfinished_work_and_starts_from_main(self):
        self.write("draft.md", "dở\n")
        rc, out = self.it("switch", "--topic", "Báo giá tháng 1")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.branch(), "work/%s-bao-gia-thang-1" % TODAY)
        self.assertIn("Lưu tạm trước khi chuyển việc", support.git(self.repo, "log", "--all", "--format=%s"))
        self.assertFalse(os.path.exists(os.path.join(self.repo, "draft.md")))

    def test_a_conflict_with_main_lists_the_files(self):
        support.git(self.repo, "switch", "-q", "-c", "work/a")
        self.write("README.md", "# bản của tôi\n")
        support.git(self.repo, "commit", "-qam", "mine")
        support.git(self.repo, "switch", "-q", "main")
        self.write("README.md", "# bản trên main\n")
        support.git(self.repo, "commit", "-qam", "theirs")
        support.git(self.repo, "push", "-q", "origin", "main")
        support.git(self.repo, "switch", "-q", "work/a")
        rc, out = self.it("sync")
        self.assertEqual(rc, 1)
        self.assertIn("README.md", out)
        rc, out = self.it("save", "--message", "x")
        self.assertEqual(rc, 1)
        self.assertIn("chưa chọn xong", out)

    def test_doctor_reads_the_real_push_refusal_and_claude_version(self):
        fake = os.path.join(self.bin, "claude")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\ncat %s\n" % os.path.join(support.FIX, "claude-version.txt"))
        os.chmod(fake, 0o755)
        self.gh({"--version": {"out": "gh version 2.101.0 (2026-09-15)\n"}, "auth status": {"out": ""},
                 "repo view --json viewerPermission": {"out": support.fixture("gh", "repo-view-app-token.json")}})
        rc, out = self.it("doctor", "--push-output", os.path.join(support.FIX, "git", "push-behind.txt"))
        self.assertEqual(rc, 0, out)
        self.assertIn("✗ Claude Code đủ mới (cần 2.1.295 trở lên): Claude Code đang là 2.1.290", out)
        self.assertIn("? Không xác định được quyền", out)
        self.assertIn("✓ Rào của IT đã cài", out)
        self.assertIn("Lần gửi trước bị từ chối", out)

    def test_doctor_says_when_the_guard_is_off(self):
        with open(os.path.join(self.repo, ".claude", "settings.json"), "w") as f:
            f.write("{}")
        self.gh({})
        self.assertIn("✗ Rào của IT đã cài", self.it("doctor")[1])

    def test_a_leaked_secret_only_gets_the_stop_and_tell_it_message(self):
        head = support.git(self.repo, "rev-parse", "HEAD")
        rc, out = self.it("report-secret")
        self.assertEqual(rc, 0)
        self.assertIn("đừng xoá", out)
        self.assertIn('nhóm chat "IT hỗ trợ"', out)
        self.assertEqual(support.git(self.repo, "rev-parse", "HEAD"), head)


class Parsers(unittest.TestCase):
    def test_the_real_porcelain_z_status(self):
        out = support.fixture("git", "status-porcelain-z.bin", mode="rb").decode("utf-8")
        self.assertEqual(itsupport.parse_status(out), [("UU", "conflict.txt"), (" D", "gone.txt"), (" M", "keep.txt"),
                                                       ("R ", "new.txt"), ("??", ".env"), ("??", "báo cáo tuần.md")])

    def test_the_real_push_refusal_is_read_and_other_errors_are_not(self):
        self.assertTrue(itsupport.push_behind(support.fixture("git", "push-behind.txt")))
        self.assertFalse(itsupport.push_behind("fatal: could not read Username for 'https://github.com'"))

    def test_the_real_claude_version_line(self):
        self.assertEqual(itsupport.claude_version(support.fixture("claude-version.txt")), (2, 1, 290))
        self.assertIsNone(itsupport.claude_version("claude: command not found"))


if __name__ == "__main__":
    unittest.main()
