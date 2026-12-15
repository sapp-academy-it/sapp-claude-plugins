"""Path classification (itlib): which changed paths need IT review, on the real PR file lists."""
import json
import os
import tempfile
import unittest

import support
import itlib

G = list(itlib.FLOOR) + ["agent-config/tools/**"]


class Floor(unittest.TestCase):
    def test_each_floor_glob_catches_its_path(self):
        for p in (".claude/settings.json", "agent-config/.claude/settings.json", "a/b/.claude/agents/x.md",
                  ".claude-plugin/plugin.json", "plugins/x/.claude-plugin/marketplace.json", ".mcp.json", "sub/.mcp.json",
                  "hooks/hooks.json", "plugins/x/hooks/guard.py", ".github/workflows/ci.yml", ".github/CODEOWNERS",
                  "CODEOWNERS", "docs/CODEOWNERS", ".vibemaestro/sdlc.json", ".githooks/pre-push", ".husky/pre-commit",
                  ".pre-commit-config.yaml", "agent-config/tools/gate_check.py"):
            self.assertTrue(itlib.dangerous(p, G), p)

    def test_ordinary_work_paths_are_not_dangerous(self):
        for p in ("README.md", "reports/weekly/2026-12.md", "agent-config/prompts/sales.md", "docs/claude-notes.md",
                  "claude/settings.json", "my.claude/x", "githooks/readme.md", "CODEOWNERS.md", ".github2/x"):
            self.assertFalse(itlib.dangerous(p, G), p)

    def test_case_tricks_are_dangerous(self):
        for p in (".CLAUDE/settings.json", ".Claude/Agents/it-support.md", "Agent-Config/.cLaUdE/x", ".GITHUB/workflows/x.yml",
                  "codeowners", ".VIBEMAESTRO/sdlc.json"):
            self.assertTrue(itlib.dangerous(p, G), p)

    def test_dot_dot_and_backslash_tricks_are_dangerous(self):
        for p in ("docs/../.claude/settings.json", "./.claude/x", ".//.claude//x", "docs\\..\\.claude\\settings.json",
                  "a/./b/../../.github/workflows/x.yml", "../outside.txt", "docs/../../x"):
            self.assertTrue(itlib.dangerous(p, G), p)

    def test_windows_spellings_of_the_same_folder_are_dangerous(self):
        for p in (".claude./settings.json", ".claude /settings.json", ".claude::$INDEX_ALLOCATION/x", "CLAUDE~1/settings.json",
                  ".github.../workflows/x.yml"):
            self.assertTrue(itlib.dangerous(p, G), p)

    def test_unreadable_paths_fail_closed(self):
        for p in ("", "a\nb", "a\x00b", "a\x7fb", None, 5):
            self.assertTrue(itlib.dangerous(p, G), repr(p))


class RealFileLists(unittest.TestCase):
    def test_a_real_57_file_pr_without_config_changes_is_normal(self):
        files = support.fixture_json("gh", "files.json")
        self.assertEqual(len(files), 57)
        self.assertEqual(itlib.danger_of(files, G), [])

    def test_a_rename_out_of_the_claude_folder_counts_its_old_path(self):
        files = support.fixture_json("gh", "files-rename.json")
        self.assertEqual(itlib.danger_of(files, G), [".claude/settings.json"])

    def test_a_removed_dangerous_file_counts(self):
        files = support.fixture_json("gh", "files.json")
        files[0] = dict(files[0], filename=".github/workflows/it-review-flag.yml", status="removed")
        self.assertEqual(itlib.danger_of(files, G), [".github/workflows/it-review-flag.yml"])

    def test_a_file_entry_without_filename_fails(self):
        with self.assertRaises(itlib.Fail):
            itlib.changed_paths([{"status": "added"}])


class Globs(unittest.TestCase):
    def test_kit_glob_syntax(self):
        for g in ("a/**", "**/x.json", "a/*/b", "a?c/d"):
            self.assertTrue(itlib.glob_ok(g), g)
        for g in ("", "/abs/**", "a/**b", "a/[ab]", "a/{b,c}", "a\\b", "a//b", "a/../b", "./a", 5):
            self.assertFalse(itlib.glob_ok(g), repr(g))

    def test_deny_globs_adds_the_repo_list_to_the_floor(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".vibemaestro"))
            with open(os.path.join(d, ".vibemaestro", "sdlc.json"), "w") as f:
                json.dump({"schema": 1, "merge": {"deny_globs": [".github/**", "secret/**"]}}, f)
            self.assertEqual(itlib.deny_globs(d), list(itlib.FLOOR) + ["secret/**"])

    def test_a_repo_list_cannot_remove_the_floor(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".vibemaestro"))
            with open(os.path.join(d, ".vibemaestro", "sdlc.json"), "w") as f:
                json.dump({"merge": {"deny_globs": []}}, f)
            self.assertTrue(itlib.dangerous(".claude/settings.json", itlib.deny_globs(d)))

    def test_a_broken_repo_list_fails(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".vibemaestro"))
            for bad in ('{"merge": {"deny_globs": ["a/{b}"]}}', '{"merge": {"deny_globs": "a/**"}}', "{not json"):
                with open(os.path.join(d, ".vibemaestro", "sdlc.json"), "w") as f:
                    f.write(bad)
                with self.assertRaises(itlib.Fail, msg=bad):
                    itlib.deny_globs(d)


class Marker(unittest.TestCase):
    """The contract with IT's repo setup (references/contract.md): .vibemaestro/it-support.json at the git root."""

    def repo(self, raw=None, sdlc=None):
        d = tempfile.mkdtemp(prefix="marker-")
        self.addCleanup(__import__("shutil").rmtree, d, True)
        os.makedirs(os.path.join(d, ".vibemaestro"))
        if raw is not None:
            with open(os.path.join(d, ".vibemaestro", "it-support.json"), "w") as f:
                f.write(raw if isinstance(raw, str) else json.dumps(raw))
        if sdlc is not None:
            with open(os.path.join(d, ".vibemaestro", "sdlc.json"), "w") as f:
                json.dump(sdlc, f)
        return d

    def test_a_full_marker_is_read(self):
        d = self.repo(support.marker(default_branch="develop", future_key=1))
        self.assertEqual(itlib.config(d), {"marked": True, "language": "vi", "it_reviewers": ["it-reviewer-1", "hoasen-demo/it"],
                                           "extra_dangerous": ["agent-config/tools/**"], "it_contact": "nhóm chat \"IT hỗ trợ\"",
                                           "default_branch": "develop"})

    def test_no_marker_means_unmarked_with_the_default_contact(self):
        c = itlib.config(self.repo())
        self.assertEqual((c["marked"], c["it_contact"], c["it_reviewers"], c["default_branch"]),
                         (False, "kênh liên hệ nội bộ của IT", [], None))

    def test_a_broken_marker_is_marked_with_safe_defaults(self):
        for raw in ("{not json", "[]", {"schema": 2, "it_reviewers": ["it-reviewer-1"]},
                    {"schema": 1, "it_reviewers": "it-reviewer-1", "language": "fr", "it_contact": "  ",
                     "extra_dangerous": ["a/{b}", "ok/**"], "default_branch": "main; rm"}):
            c = itlib.config(self.repo(raw))
            self.assertTrue(c["marked"], raw)
            self.assertEqual(c["it_reviewers"], [], raw)
            self.assertEqual(c["language"], "vi", raw)
            self.assertEqual(c["it_contact"], "kênh liên hệ nội bộ của IT", raw)
            self.assertIsNone(c["default_branch"], raw)
        self.assertEqual(itlib.config(self.repo({"schema": 1, "extra_dangerous": ["a/{b}", "ok/**"]}))["extra_dangerous"],
                         ["ok/**"])

    def test_a_bad_reviewer_handle_is_dropped(self):
        c = itlib.config(self.repo(support.marker(it_reviewers=["it-reviewer-1", "hoasen-demo/it", "bad handle!"])))
        self.assertEqual(c["it_reviewers"], ["it-reviewer-1", "hoasen-demo/it"])

    def test_dangerous_is_floor_plus_extra_plus_sdlc(self):
        d = self.repo(support.marker(), sdlc={"merge": {"deny_globs": ["reports/**", ".github/**"]}})
        self.assertEqual(itlib.deny_globs(d), list(itlib.FLOOR) + ["agent-config/tools/**", "reports/**"])


class PaginatedOutput(unittest.TestCase):
    def test_one_array_per_page_is_read_as_one_list(self):
        self.assertEqual(itlib.json_values('[1,2]\n[3]'), [[1, 2], [3]])

    def test_the_real_single_array_output_reads(self):
        self.assertEqual(len(itlib.json_values(support.fixture("gh", "files.json"))[0]), 57)


class PatchSecret(unittest.TestCase):
    TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"

    def test_an_added_token_names_its_file(self):
        text = "diff --git a/x y.txt b/x y.txt\n--- a/x y.txt\n+++ b/x y.txt\n@@ -1 +1 @@\n-a\n+key=%s\n" % self.TOKEN
        self.assertEqual(itlib.patch_secret(text), ("token", "x y.txt"))

    def test_a_removed_token_and_a_deleted_secret_file_pass(self):
        text = ("diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-key=%s\n+key=gone\n"
                "diff --git a/.env b/.env\ndeleted file mode 100644\n--- a/.env\n+++ /dev/null\n@@ -1 +0,0 @@\n-A=1\n" % self.TOKEN)
        self.assertIsNone(itlib.patch_secret(text))

    def test_an_empty_secret_file_counts_by_name(self):
        text = "diff --git a/k.pem b/k.pem\nnew file mode 100644\nindex 0000000..e69de29\n"
        self.assertEqual(itlib.patch_secret(text), ("secret", "k.pem"))


if __name__ == "__main__":
    unittest.main()
