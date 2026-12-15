"""The it-support agent's helper (helper.py), run as the agent runs it: on text saved from real git commands on a real repo and from
real gh output (fixtures/README.md), with no git or gh on PATH, since the helper must never start a program."""
import datetime
import json
import os
import subprocess
import sys
import unittest

import support
import helper

H = support.HEAD
HELPER = os.path.join(support.SCRIPTS, "helper.py")


class HelperCase(support.RepoCase):
    MARKED = True

    def setUp(self):
        super().setUp()
        if self.MARKED:
            self.install()
        self.empty = os.path.join(self.tmp, "empty-path")
        os.makedirs(self.empty)
        self.t = os.path.join(self.tmp, "t")
        os.makedirs(self.t)

    def run_helper(self, *args):
        """The helper with a PATH that holds no program at all."""
        p = subprocess.run([sys.executable, "-I", HELPER] + list(args), capture_output=True, text=True,
                           env={"PATH": self.empty})
        return p.returncode, p.stdout.strip(), p.stderr.strip()

    def ok(self, *args):
        rc, out, err = self.run_helper(*args)
        self.assertEqual(rc, 0, out + err)
        return out

    def save_out(self, name, *git_args):
        """What the agent does: run a plain git command and save its stdout to a file."""
        p = subprocess.run(["git", "-C", self.repo] + list(git_args), capture_output=True, check=True)
        path = os.path.join(self.t, name)
        with open(path, "wb") as f:
            f.write(p.stdout)
        return path

    def put(self, name, text):
        path = os.path.join(self.t, name)
        with open(path, "w") as f:
            f.write(text if isinstance(text, str) else json.dumps(text))
        return path

    def write(self, rel, text="x\n"):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)


class NoPrograms(HelperCase):
    def test_the_helper_never_loads_subprocess(self):
        p = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r); import helper, itlib; "
                            "print('subprocess' in sys.modules, 'socket' in sys.modules)" % support.SCRIPTS],
                           capture_output=True, text=True)
        self.assertEqual(p.stdout.strip(), "False False", p.stderr)

    def test_it_runs_with_no_program_on_path(self):
        self.assertIn("marked: yes", self.ok("info", "--root", self.repo))


class Info(HelperCase):
    def test_a_marked_repo(self):
        self.write(".vibemaestro/it-support.json", json.dumps(dict(support.marker(), default_branch=None)))
        self.assertEqual(self.ok("info", "--root", self.repo, "--remote-head", "origin/trunk", "--origin", support.ORIGIN_URL),
                         "marked: yes\nlanguage: vi\nmain: trunk\nrepo: hoasen-demo/sales-agents\n"
                         "it_contact: nhóm chat \"IT hỗ trợ\"\nit_reviewers: @it-reviewer-1 @hoasen-demo/it\n"
                         "scratch: " + os.path.join(self.repo, ".git", "sapp-it-support"))

    def test_the_repo_comes_from_every_origin_form_and_nothing_else(self):
        for url, repo in (("git@github.com:hoasen-demo/sales-agents.git", "hoasen-demo/sales-agents"),
                          ("https://github.com/hoasen-demo/sales.agents/", "hoasen-demo/sales.agents"),
                          ("http://local_proxy@127.0.0.1:41000/git/hoasen-demo/sales-agents", "hoasen-demo/sales-agents"),
                          ("/tmp/origin.git", ""), ("", ""), ("sales-agents", ""),
                          ("https://github.com/hoasen-demo/..", ""), ("https://github.com/-x/y", "")):
            self.assertIn("\nrepo: %s\n" % repo, self.ok("info", "--root", self.repo, "--origin", url), url)

    def test_the_markers_default_branch_wins(self):
        self.write(".vibemaestro/it-support.json", json.dumps(support.marker(default_branch="develop")))
        self.assertIn("main: develop", self.ok("info", "--root", self.repo, "--remote-head", "origin/main"))

    def test_no_remote_head_means_main(self):
        self.assertIn("main: main", self.ok("info", "--root", self.repo, "--remote-head", ""))


class Scratch(HelperCase):
    """The helper makes the scratch folder T itself (the agent never runs mkdir), only where git and hook.py put it, never
    through a link."""

    def git_path(self, root):
        p = subprocess.run(["git", "-C", root, "rev-parse", "--path-format=absolute", "--git-path", "sapp-it-support"],
                           capture_output=True, text=True)
        if p.returncode:
            self.skipTest("git older than 2.31 has no --path-format")
        return p.stdout.strip()

    def scratch_of(self, root):
        return self.ok("info", "--root", root).splitlines()[-1]

    def refused(self, root, *args):
        rc, out, _ = self.run_helper(*(args or ("info", "--root", root)))
        self.assertEqual((rc, out.splitlines()[0]), (2, "bad-input"), out)
        self.assertRegex(out, r"\nsay: .*[Nn]hắn IT qua ")
        return out

    def test_info_makes_t_where_git_names_it_and_runs_again(self):
        t = self.git_path(self.repo)
        self.assertFalse(os.path.exists(t))
        self.assertEqual(self.scratch_of(self.repo), "scratch: " + t)
        self.assertTrue(os.path.isdir(t))
        self.assertEqual(os.stat(t).st_mode & 0o077, 0)
        self.assertEqual(self.scratch_of(self.repo), "scratch: " + t)

    def test_a_worktree_gets_its_own_t(self):
        wt = os.path.join(self.tmp, "wt")
        support.git(self.repo, "worktree", "add", "-q", "-b", "work/wt", wt)
        t = self.git_path(wt)
        self.assertEqual(t, os.path.join(self.repo, ".git", "worktrees", "wt", "sapp-it-support"))
        self.assertEqual(self.scratch_of(wt), "scratch: " + t)
        self.assertTrue(os.path.isdir(t))

    def test_a_link_at_t_is_refused_and_its_target_untouched(self):
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        for target in (outside, os.path.join(self.repo, ".git", "hooks")):
            link = os.path.join(self.repo, ".git", "sapp-it-support")
            os.symlink(target, link)
            before = sorted(os.listdir(target))
            self.refused(self.repo)
            self.refused(self.repo, "prepare-pr", "--root", self.repo, "--paths", self.put("paths", ""), "--summary", "x",
                         "--body-out", os.path.join(self.repo, ".git", "nothing-here", "body.md"))
            self.assertEqual(sorted(os.listdir(target)), before)
            os.remove(link)

    def test_an_output_through_a_link_already_at_t_is_refused(self):
        """Review round 1, D4: T made a link after info ran; prepare-pr must not write through it."""
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(self.repo, ".git", "sapp-it-support"))
        self.refused(self.repo, "prepare-pr", "--root", self.repo, "--paths", self.put("paths", ""), "--summary", "x",
                     "--body-out", os.path.join(self.repo, ".git", "sapp-it-support", "body.md"))
        self.assertEqual(os.listdir(outside), [])

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root reads any file")
    def test_an_unreadable_git_file_is_refused_not_a_crash(self):
        """Review round 1, D4: a .git file the helper cannot read gives bad-input, not a traceback."""
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        dot = os.path.join(other, ".git")
        with open(dot, "w") as f:
            f.write("gitdir: x\n")
        os.chmod(dot, 0)
        self.addCleanup(os.chmod, dot, 0o600)
        self.refused(other)

    def test_t_as_a_file_is_refused(self):
        self.write(".git/sapp-it-support", "x")
        self.refused(self.repo)

    def test_a_linked_dot_git_is_refused(self):
        real = os.path.join(self.tmp, "real")
        os.rename(os.path.join(self.repo, ".git"), os.path.join(real + ".git"))
        os.symlink(real + ".git", os.path.join(self.repo, ".git"))
        self.refused(self.repo)
        self.assertFalse(os.path.exists(os.path.join(real + ".git", "sapp-it-support")))

    def test_a_gitdir_file_outside_the_worktree_shape_is_refused(self):
        os.makedirs(os.path.join(self.tmp, "x"))
        os.makedirs(os.path.join(self.repo, ".git", "modules", "sub"))
        for gitdir in ("../x", "../../x", os.path.join(self.repo, ".git", "modules", "sub"),
                       os.path.join(self.repo, ".git", "worktrees", "..", "..", "..", "x"), "", "/"):
            other = os.path.join(self.tmp, "other")
            os.makedirs(other, exist_ok=True)
            with open(os.path.join(other, ".git"), "w") as f:
                f.write("gitdir: %s\n" % gitdir)
            self.refused(other)
        self.assertEqual(os.listdir(os.path.join(self.tmp, "x")), [])
        self.assertFalse(os.path.exists(os.path.join(self.repo, ".git", "modules", "sub", "sapp-it-support")))

    def test_no_repo_is_refused(self):
        self.refused(self.t)
        self.assertEqual(os.listdir(self.t), [])

    def test_prepare_pr_makes_t_before_writing(self):
        body = os.path.join(self.repo, ".git", "sapp-it-support", "body.md")
        self.ok("prepare-pr", "--root", self.repo, "--paths", self.put("paths", "README.md\0"), "--summary", "x",
                "--body-out", body)
        with open(body, encoding="utf-8") as f:
            self.assertTrue(f.read().startswith("## Việc này làm gì\n\nx\n"))

    def test_a_link_at_the_body_file_is_not_followed(self):
        t = self.scratch_of(self.repo)[len("scratch: "):]
        victim = self.put("victim", "keep\n")
        os.symlink(victim, os.path.join(t, "body.md"))
        self.refused(self.repo, "prepare-pr", "--root", self.repo, "--paths", self.put("paths", ""), "--summary", "x",
                     "--body-out", os.path.join(t, "body.md"))
        with open(victim) as f:
            self.assertEqual(f.read(), "keep\n")


class Unmarked(HelperCase):
    MARKED = False

    def test_info_uses_the_defaults(self):
        self.assertEqual(self.ok("info", "--root", self.repo, "--remote-head", "origin/main"),
                         "marked: no\nlanguage: vi\nmain: main\nrepo: \nit_contact: kênh liên hệ nội bộ của IT\nit_reviewers: IT\n"
                         "scratch: " + os.path.join(self.repo, ".git", "sapp-it-support"))

    def test_the_floor_still_sends_a_pr_to_it(self):
        support.git(self.repo, "switch", "-q", "-c", "work/x")
        self.write(".github/workflows/x.yml")
        self.write("agent-config/tools/send.py")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "x")
        paths = self.save_out("paths", "diff", "--name-only", "-z", "--no-renames", "origin/main...HEAD")
        out = self.ok("prepare-pr", "--root", self.repo, "--paths", paths, "--summary", "x",
                      "--body-out", os.path.join(self.t, "body.md"), "--comment-out", os.path.join(self.t, "c.md"))
        self.assertEqual(out.splitlines()[0], "dangerous")
        self.assertIn("kênh liên hệ nội bộ của IT", out)
        self.assertEqual(out.splitlines()[2:], [".github/workflows/x.yml"])  # extra globs come only from a marker
        with open(os.path.join(self.t, "c.md")) as f:
            self.assertTrue(f.read().startswith("<!-- it-support:called-it -->\nIT PR này chạm vùng cần IT duyệt"))


class Save(HelperCase):
    def status(self):
        return self.save_out("status", "status", "--porcelain=v1", "-z", "--untracked-files=all")

    def save(self, branch, prs=None):
        args = ["save", "--root", self.repo, "--branch", branch, "--main", "main", "--status", self.status()]
        if prs is not None:
            args += ["--prs", self.put("prs.json", prs)]
        return self.ok(*args).splitlines()[0]

    def test_nothing_to_save(self):
        self.assertEqual(self.save("main"), "nothing")

    def test_on_main_a_new_branch(self):
        self.write("báo cáo tuần.md")
        self.assertEqual(self.save("main"), "new-branch main")
        self.assertEqual(self.save("MASTER"), "new-branch main")

    def test_detached_a_new_branch(self):
        self.write("a.md")
        self.assertEqual(self.save(""), "new-branch detached")

    def test_a_work_branch_without_pr_commits_here(self):
        self.write("a.md")
        self.assertEqual(self.save("work/x", []), "commit-here")

    def test_a_branch_whose_pr_merged_gets_a_new_branch(self):
        self.write("a.md")
        self.assertEqual(self.save("work/x", support.fixture_json("gh", "rest-pr-list-head.json")), "new-branch done")

    def test_a_branch_whose_pr_waits_for_it_gets_a_new_branch(self):
        self.write("a.md")
        prs = support.fixture_json("gh", "rest-pr-list-head.json")
        open_pr = dict(prs[0], state="open", number=173, labels=[{"name": "can-it-duyet"}])
        self.assertEqual(self.save("work/x", prs + [open_pr]), "new-branch wait")
        self.assertEqual(self.save("work/x", [dict(open_pr, labels=[])]), "commit-here")

    def test_the_real_conflict_status_lists_the_files(self):
        path = os.path.join(self.t, "status-z")
        with open(path, "wb") as f:
            f.write(support.fixture("git", "status-porcelain-z.bin", mode="rb"))
        out = self.ok("save", "--root", self.repo, "--branch", "work/x", "--main", "main", "--status", path)
        self.assertEqual(out.splitlines()[0], "conflict")
        self.assertIn("conflict.txt", out)

    def test_a_broken_pr_list_is_bad_input(self):
        self.write("a.md")
        rc, out, _ = self.run_helper("save", "--root", self.repo, "--branch", "work/x", "--main", "main",
                                     "--status", self.status(), "--prs", self.put("prs.json", "gh: not logged in"))
        self.assertEqual((rc, out.splitlines()[0]), (2, "bad-input"))


class BranchName(unittest.TestCase):
    def test_a_vietnamese_topic_becomes_a_plain_name(self):
        now = datetime.datetime(2026, 12, 12, 14, 30)
        self.assertEqual(helper.branch_name("Báo cáo tuần: Đà Nẵng!", now), "work/2026-12-12-1430-bao-cao-tuan-da-nang")
        self.assertEqual(helper.branch_name("???", now), "work/2026-12-12-1430-viec")


class PreparePr(HelperCase):
    def branch(self):
        support.git(self.repo, "switch", "-q", "-c", "work/x")

    def paths(self):
        return self.save_out("paths", "diff", "--name-only", "-z", "--no-renames", "origin/main...HEAD")

    def prepare(self):
        return self.ok("prepare-pr", "--root", self.repo, "--paths", self.paths(), "--summary", "Thêm báo cáo tuần",
                       "--body-out", os.path.join(self.t, "body.md"), "--comment-out", os.path.join(self.t, "c.md"))

    def test_a_normal_pr(self):
        self.branch()
        self.write("reports/tuần 1.md")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "x")
        self.assertEqual(self.prepare().splitlines()[0], "normal")
        with open(os.path.join(self.t, "body.md")) as f:
            self.assertEqual(f.read(), "## Việc này làm gì\n\nThêm báo cáo tuần\n\n## Có chạm vùng cần IT duyệt không?\n\n"
                                       "- [ ] Có: -\n- [x] Không\n\nTạo bởi agent it-support.\n")
        self.assertFalse(os.path.exists(os.path.join(self.t, "c.md")))

    def test_a_rename_out_of_the_it_area_is_dangerous_by_its_old_name(self):
        self.write(".claude/agents/sales.md")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "agent")
        support.git(self.repo, "push", "-q", "origin", "main")
        self.branch()
        support.git(self.repo, "mv", ".claude/agents/sales.md", "sales.md")
        support.git(self.repo, "commit", "-qm", "move")
        out = self.prepare().splitlines()
        self.assertEqual((out[0], out[2:]), ("dangerous", [".claude/agents/sales.md"]))
        with open(os.path.join(self.t, "c.md")) as f:
            self.assertEqual(f.read(), "<!-- it-support:called-it -->\n@it-reviewer-1 @hoasen-demo/it PR này chạm vùng cần IT "
                                       "duyệt: .claude/agents/sales.md. Nhờ IT xem và Approve; IT merge khi đã ổn.\n")

    def test_an_unreadable_sdlc_json_sends_the_pr_to_it(self):
        self.branch()
        self.write("a.md")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "x")
        self.write(".vibemaestro/sdlc.json", "{broken")
        self.assertEqual(self.prepare().splitlines()[0], "dangerous")


class MergePlan(HelperCase):
    def plan(self, view=None, checks=None, statuses=None, paths="a.md", head=H):
        v = support.fixture_json("gh", "rest-pull-open.json")
        v.update(view or {})
        c = support.fixture("gh", "rest-check-runs.json") if checks is None else checks
        st = support.fixture("gh", "rest-status-none.json") if statuses is None else statuses
        args = ["merge-plan", "--root", self.repo, "--view", self.put("view.json", v), "--checks", self.put("checks.json", c),
                "--statuses", self.put("statuses.json", st), "--paths", self.put("paths", paths.replace(" ", "\0")), "--local-head", head,
                "--comment-out", os.path.join(self.t, "c.md")]
        rc, out, err = self.run_helper(*args)
        return rc, out.splitlines()[0]

    def test_a_ready_normal_pr_merges_on_its_head(self):
        self.assertEqual(self.plan(), (0, "merge " + H))
        self.assertEqual(self.plan(checks='{"total_count": 0, "check_runs": []}'), (0, "merge " + H))
        runs = support.fixture("gh", "rest-check-runs.json")
        self.assertEqual(self.plan(checks=runs + runs), (0, "merge " + H))  # gh api --paginate: one object per page

    def test_a_dangerous_pr_is_never_merged_even_when_checks_pass(self):
        self.assertEqual(self.plan(paths="a.md .github/workflows/ci.yml"), (0, "wait-it call-it"))
        self.assertTrue(os.path.exists(os.path.join(self.t, "c.md")))
        os.remove(os.path.join(self.t, "c.md"))
        self.assertEqual(self.plan(view={"labels": [{"name": "can-it-duyet"}]}, paths="hooks/x.py"), (0, "wait-it"))
        self.assertFalse(os.path.exists(os.path.join(self.t, "c.md")))

    def test_checks_and_mergeability(self):
        def runs(*rs):
            return json.dumps({"total_count": len(rs), "check_runs": [dict(zip(("name", "status", "conclusion"), r)) for r in rs]})
        self.assertEqual(self.plan(checks=runs(("a", "completed", "skipped"), ("test", "completed", "failure"))),
                         (0, "checks-fail"))
        for bad in ("cancelled", "timed_out", "action_required", "stale", None):
            self.assertEqual(self.plan(checks=runs(("test", "completed", bad))), (0, "checks-fail"), bad)
        self.assertEqual(self.plan(checks=runs(("test", "in_progress", None))), (0, "checks-wait"))
        self.assertEqual(self.plan(checks=runs(("test", "queued", None))), (0, "checks-wait"))
        status = '{"state": "%s", "statuses": [{"context": "ci/x", "state": "%s"}]}'
        self.assertEqual(self.plan(statuses=status % ("failure", "error")), (0, "checks-fail"))
        self.assertEqual(self.plan(statuses=status % ("pending", "pending")), (0, "checks-wait"))
        self.assertEqual(self.plan(statuses=status % ("success", "success")), (0, "merge " + H))
        self.assertEqual(self.plan(view={"mergeable": False, "mergeable_state": "dirty"}), (0, "conflict"))
        self.assertEqual(self.plan(view={"mergeable": None, "mergeable_state": "unknown"}), (0, "unknown"))

    def test_unsent_work_and_closed_prs(self):
        self.assertEqual(self.plan(head="b" * 40), (0, "send-first"))
        self.assertEqual(self.plan(view={"state": "closed"}), (0, "not-open"))

    def test_unreadable_checks_are_bad_input(self):
        self.assertEqual(self.plan(checks="HTTP 502: server error"), (2, "bad-input"))
        self.assertEqual(self.plan(checks="{}"), (2, "bad-input"))
        self.assertEqual(self.plan(checks='{"message": "No commit found for SHA"}'), (2, "bad-input"))
        self.assertEqual(self.plan(statuses="[]"), (2, "bad-input"))


class PushError(HelperCase):
    def test_the_real_refusal_is_behind(self):
        f = self.put("push.txt", support.fixture("git", "push-behind.txt"))
        self.assertEqual(self.ok("push-error", "--root", self.repo, "--file", f).splitlines()[0], "behind")

    def test_any_other_text_is_unknown_and_names_the_contact(self):
        f = self.put("push.txt", "remote: Permission to x denied.\nfatal: unable to access")
        out = self.ok("push-error", "--root", self.repo, "--file", f)
        self.assertEqual(out, "unknown\nsay: Không nhận ra lỗi gửi lên này. Gửi nguyên văn lỗi cho IT qua nhóm chat \"IT hỗ trợ\".")


class ReportSecret(HelperCase):
    def test_it_says_stop_and_message_it(self):
        out = self.ok("report-secret", "--root", self.repo)
        self.assertTrue(out.startswith("stop\nsay: Dừng lại: đừng xoá, đừng sửa lịch sử"), out)
        self.assertIn("nhóm chat \"IT hỗ trợ\"", out)


if __name__ == "__main__":
    unittest.main()
