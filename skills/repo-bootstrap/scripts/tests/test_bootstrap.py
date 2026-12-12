"""bootstrap.py: the files it installs, what it keeps, a second run changing nothing, its refusals, one branch and one PR."""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest

import support
import bootstrap
import itlib

TREE = [".claude/agents/it-support.md", ".claude/it-support/config.json", ".claude/it-support/flag_push.py",
        ".claude/it-support/guard.py", ".claude/it-support/itlib.py", ".claude/it-support/itsupport.py",
        ".claude/it-support/py.sh", ".claude/settings.json", ".github/CODEOWNERS", ".github/pull_request_template.md",
        ".github/workflows/it-review-flag.yml", ".vibemaestro/sdlc.json", "CLAUDE.md", "CONTRIBUTING.md"]
BOOT = os.path.join(support.SCRIPTS, "bootstrap.py")


def cli(*args, cwd=None):
    p = subprocess.run([sys.executable, "-I", BOOT] + list(args), capture_output=True, text=True, cwd=cwd)
    return p.returncode, p.stdout + p.stderr


def write(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


def read(root, rel):
    with open(os.path.join(root, rel)) as f:
        return f.read()


def install(root, o, branch="main"):
    for rel, _, new in bootstrap.changes(root, bootstrap.render(root, o, branch)):
        write(root, rel, new)


class Plan(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root = os.path.join(self.t.name, "target")
        os.makedirs(self.root)
        self.cfg = os.path.join(self.t.name, "org.json")
        self.org(support.org())

    def org(self, o):
        with open(self.cfg, "w") as f:
            json.dump(o, f, ensure_ascii=False)

    def test_plan_on_an_empty_repo_lists_the_whole_tree_and_writes_nothing(self):
        rc, out = cli("plan", self.root, "--config", self.cfg)
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(l.split(" ", 2)[2] for l in out.split("\n") if l.startswith("tạo mới ")), TREE)
        self.assertEqual(os.listdir(self.root), [])

    def test_installed_settings_deny_config_edits_bypass_mode_and_run_the_guard_fail_closed(self):
        install(self.root, support.org())
        s = json.loads(read(self.root, ".claude/settings.json"))
        for rule in ("Edit(/.claude/**)", "Write(/.claude/**)", "Edit(/.vibemaestro/**)", "NotebookEdit(/.claude/**)"):
            self.assertIn(rule, s["permissions"]["deny"])
        self.assertEqual(s["permissions"]["disableBypassPermissionsMode"], "disable")
        self.assertEqual(s["hooks"]["PreToolUse"], [{"matcher": "*", "hooks": [
            {"type": "command", "command": 'sh "$CLAUDE_PROJECT_DIR/.claude/it-support/py.sh" guard.py', "timeout": 60,
             "onFailure": "block"}]}])

    def test_one_path_list_feeds_the_kit_codeowners_and_contributing(self):
        install(self.root, support.org())
        globs = json.loads(read(self.root, ".vibemaestro/sdlc.json"))["merge"]["deny_globs"]
        self.assertEqual(globs, list(itlib.FLOOR) + ["agent-config/tools/**"])
        co = read(self.root, ".github/CODEOWNERS")
        self.assertIn("\n/.github/** @it-reviewer-1 @hoasen-demo/it\n", co)
        self.assertIn("\n**/.claude/** @it-reviewer-1 @hoasen-demo/it\n", co)
        self.assertIn("\n/agent-config/tools/** @it-reviewer-1 @hoasen-demo/it\n", co)
        self.assertIn("gói GitHub trả phí", co)
        self.assertIn("- `agent-config/tools/**`", read(self.root, "CONTRIBUTING.md"))

    def test_no_template_blank_is_left_and_the_workflow_names_the_branch(self):
        install(self.root, support.org(actions_runner="self-hosted"), branch="trunk")
        for rel in TREE:
            self.assertNotIn("@@", read(self.root, rel), rel)
        wf = read(self.root, ".github/workflows/it-review-flag.yml")
        self.assertIn("branches: [trunk]", wf)
        self.assertIn("runs-on: self-hosted", wf)
        self.assertIn('"default_branch": "trunk"', read(self.root, ".claude/it-support/config.json"))

    def test_english_setup_uses_the_english_texts(self):
        install(self.root, support.org(language="en"))
        self.assertIn("## Working on this repo through Claude", read(self.root, "CONTRIBUTING.md"))
        self.assertIn("a person using this repo", read(self.root, ".claude/agents/it-support.md"))

    def test_a_second_run_changes_nothing(self):
        install(self.root, support.org())
        rc, out = cli("plan", self.root, "--config", self.cfg)
        self.assertEqual((rc, out.strip()), (0, "Không có gì thay đổi: repo đã cài đúng cấu hình này."))

    def test_existing_files_keep_their_own_content(self):
        write(self.root, "CLAUDE.md", "# Nhóm bán hàng\n\nLuôn trả lời bằng tiếng Việt.\n")
        write(self.root, "CONTRIBUTING.md", "# Đóng góp\n\nHỏi chị Lan trước.\n")
        write(self.root, "CODEOWNERS", "* @sales-lead\n")
        write(self.root, ".claude/settings.json", json.dumps({"model": "sonnet", "disableAllHooks": True,
                                                              "permissions": {"allow": ["Bash(npm test)"]},
                                                              "hooks": {"PreToolUse": [{"matcher": "Write", "hooks": [
                                                                  {"type": "command", "command": "lint.sh"}]}]}}))
        write(self.root, ".vibemaestro/sdlc.json", json.dumps({"schema": 1, "language": "vi",
                                                               "merge": {"deny_globs": ["secret/**"], "admin_bypass": False}}))
        install(self.root, support.org())
        self.assertTrue(read(self.root, "CLAUDE.md").startswith("# Nhóm bán hàng\n\nLuôn trả lời bằng tiếng Việt.\n\n<!-- "))
        self.assertTrue(read(self.root, "CONTRIBUTING.md").startswith("# Đóng góp\n\nHỏi chị Lan trước.\n"))
        co = read(self.root, "CODEOWNERS")
        self.assertTrue(co.startswith("* @sales-lead\n"))
        self.assertFalse(os.path.exists(os.path.join(self.root, ".github", "CODEOWNERS")))
        s = json.loads(read(self.root, ".claude/settings.json"))
        self.assertEqual(s["model"], "sonnet")
        self.assertEqual(s["permissions"]["allow"], ["Bash(npm test)"])
        self.assertNotIn("disableAllHooks", s)
        self.assertEqual(s["hooks"]["PreToolUse"][0]["matcher"], "Write")
        self.assertEqual(len(s["hooks"]["PreToolUse"]), 2)
        k = json.loads(read(self.root, ".vibemaestro/sdlc.json"))
        self.assertEqual((k["language"], k["merge"]["admin_bypass"]), ("vi", False))
        self.assertEqual(k["merge"]["deny_globs"][0], "secret/**")
        self.assertEqual(cli("plan", self.root, "--config", self.cfg)[0], 0)
        self.assertEqual(bootstrap.changes(self.root, bootstrap.render(self.root, support.org(), "main")), [])

    def test_a_new_config_rewrites_only_the_managed_section(self):
        write(self.root, "CONTRIBUTING.md", "# Đóng góp\n")
        install(self.root, support.org())
        o = support.org(extra_dangerous_paths=["agent-config/tools/**", "data/khach-hang/**"])
        self.org(o)
        changed = [rel for rel, _, _ in bootstrap.changes(self.root, bootstrap.render(self.root, o, "main"))]
        self.assertEqual(changed, [".github/CODEOWNERS", ".vibemaestro/sdlc.json", "CONTRIBUTING.md"])
        install(self.root, o)
        c = read(self.root, "CONTRIBUTING.md")
        self.assertTrue(c.startswith("# Đóng góp\n"))
        self.assertEqual(c.count("repo-bootstrap:begin"), 1)
        self.assertIn("data/khach-hang/**", c)

    def test_broken_markers_bad_json_and_symlinks_are_refused(self):
        write(self.root, "CLAUDE.md", "x\n" + bootstrap.MD_BEGIN + "\nno end\n")
        rc, out = cli("plan", self.root, "--config", self.cfg)
        self.assertEqual(rc, 1)
        self.assertIn("dấu mốc", out)
        os.remove(os.path.join(self.root, "CLAUDE.md"))
        write(self.root, ".claude/settings.json", "{not json")
        self.assertIn("không phải JSON", cli("plan", self.root, "--config", self.cfg)[1])
        os.remove(os.path.join(self.root, ".claude/settings.json"))
        os.symlink(self.t.name, os.path.join(self.root, ".github"))
        rc, out = cli("plan", self.root, "--config", self.cfg)
        self.assertEqual(rc, 1)
        self.assertIn("symlink", out)

    def test_bad_org_configs_are_refused_naming_the_key(self):
        cases = ((dict(support.org(), it_reviewers=[]), "it_reviewers"),
                 (dict(support.org(), it_reviewers=["bad handle"]), "it_reviewers"),
                 (dict(support.org(), language="fr"), "language"),
                 (dict(support.org(), extra_dangerous_paths=["a/{b,c}"]), "extra_dangerous_paths"),
                 (dict(support.org(), extra_dangerous_paths=["/abs/**"]), "extra_dangerous_paths"),
                 (dict(support.org(), it_contact=""), "it_contact"),
                 (dict(support.org(), it_team="no-slash"), "it_team"),
                 (dict(support.org(), actions_runner="a b"), "actions_runner"),
                 (dict(support.org(), surprise=1), "surprise"))
        for o, key in cases:
            self.org(o)
            rc, out = cli("plan", self.root, "--config", self.cfg)
            self.assertEqual(rc, 1, key)
            self.assertIn(key, out)

    def test_bad_usage(self):
        self.assertEqual(cli("plan", self.root)[0], 2)
        self.assertEqual(cli("plan", os.path.join(self.root, "nope"), "--config", self.cfg)[0], 1)


class Apply(support.RepoCase):
    def setUp(self):
        super().setUp()
        self.cfg = os.path.join(self.tmp, "org.json")
        with open(self.cfg, "w") as f:
            json.dump(support.org(), f, ensure_ascii=False)
        self.branch = "it-support/setup-" + datetime.date.today().isoformat()
        title = "Cài it-support cho repo (repo-bootstrap)"
        self.gh({"pr create --base main --head %s --title %s --body-file -" % (self.branch, title):
                 {"out": "https://github.com/hoasen-demo/sales-agents/pull/9\n"}})

    def test_apply_pushes_one_branch_opens_one_pr_and_never_touches_main(self):
        main = support.git(self.origin, "rev-parse", "main")
        rc, out = cli("apply", self.repo, "--config", self.cfg)
        self.assertEqual(rc, 0, out)
        self.assertIn("pull/9", out)
        self.assertEqual(support.git(self.origin, "rev-parse", "main"), main)
        self.assertEqual(support.git(self.origin, "branch", "--format=%(refname:short)").split("\n"),
                         [self.branch, "main"])
        files = support.git(self.origin, "show", "--name-only", "--format=", self.branch).split("\n")
        self.assertEqual(sorted(files), TREE)
        self.assertEqual(support.git(self.repo, "symbolic-ref", "--short", "HEAD"), "main")
        calls = [c for c in self.gh_calls() if c["args"][:2] == ["pr", "create"]]
        self.assertEqual(len(calls), 1)
        self.assertIn("IT review rồi merge", calls[0]["stdin"])
        self.assertEqual(support.git(self.origin, "ls-tree", "--format=%(objectmode)", self.branch,
                                     ".claude/it-support/py.sh"), "100755")

    def test_a_second_apply_after_the_merge_opens_nothing(self):
        self.assertEqual(cli("apply", self.repo, "--config", self.cfg)[0], 0)
        support.git(self.repo, "merge", "-q", "--ff-only", "origin/" + self.branch)
        support.git(self.repo, "push", "-q", "origin", "main")
        rc, out = cli("apply", self.repo, "--config", self.cfg)
        self.assertEqual((rc, out.strip()), (0, "Không có gì thay đổi: repo đã cài đúng cấu hình này."))
        self.assertEqual(len([c for c in self.gh_calls() if c["args"][:2] == ["pr", "create"]]), 1)

    def test_apply_refuses_a_dirty_tree_another_branch_or_a_stale_main(self):
        write(self.repo, "draft.md", "x")
        rc, out = cli("apply", self.repo, "--config", self.cfg)
        self.assertEqual(rc, 1)
        self.assertIn("chưa commit", out)
        os.remove(os.path.join(self.repo, "draft.md"))
        support.git(self.repo, "switch", "-q", "-c", "other")
        self.assertIn("phải đang ở nhánh main", cli("apply", self.repo, "--config", self.cfg)[1])
        support.git(self.repo, "switch", "-q", "main")
        support.git(self.repo, "commit", "-q", "--allow-empty", "-m", "local only")
        self.assertIn("git pull", cli("apply", self.repo, "--config", self.cfg)[1])
        self.assertEqual(support.git(self.origin, "branch", "--format=%(refname:short)"), "main")

    def test_an_owner_slash_name_target_is_cloned_first(self):
        with open(os.path.join(self.bin, "gh"), "w") as f:  # this fake gh clones the local origin, and answers pr create
            f.write("#!/bin/sh\ncase \"$1 $2\" in\n  'repo clone') exec git clone -q %s \"$4\" ;;\n"
                    "  'pr create') cat >/dev/null; echo https://github.com/hoasen-demo/sales-agents/pull/9 ;;\n"
                    "  *) exit 1 ;;\nesac\n" % self.origin)
        rc, out = cli("apply", "hoasen-demo/sales-agents", "--config", self.cfg, cwd=self.tmp)
        self.assertEqual(rc, 0, out)
        self.assertIn(self.branch, support.git(self.origin, "branch", "--format=%(refname:short)"))


if __name__ == "__main__":
    unittest.main()
