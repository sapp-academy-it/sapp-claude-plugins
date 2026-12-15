"""The hard rules of hook.py, each through the installed hook (plugin under <config dir>/plugins/cache/sapp/sapp-it-support/<v>/,
started as hooks.json starts it) in a marked repo with a local bare origin; a block per rule, and what must pass."""
import json
import os
import subprocess

import support
from support import git

R = support.REPO
FILES = support.fixture("gh", "files.json")  # a real 57-file PR, no IT path
RENAME = support.fixture("gh", "files-rename.json")  # .claude/settings.json renamed away: an IT path
TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"


class Base(support.Installed):
    def setUp(self):
        super().setUp()
        git(self.repo, "switch", "-q", "--no-track", "-c", "work", "origin/main")
        self.put("notes.md", "hello\n")
        git(self.repo, "add", "notes.md")
        git(self.repo, "commit", "-q", "-m", "notes")

    def put(self, rel, text):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        return p

    def remote_heads(self):
        return git(self.origin, "for-each-ref", "--format=%(refname:short)", "refs/heads")

    def pr(self, files, number=5, head=support.HEAD, count=None):
        """The fake gh answers for PR <number>: gh pr view, the REST PR and its file list."""
        files_json = json.loads(files)
        self.gh({"pr view %s --json number,url" % number: {"out": json.dumps(
                    {"number": number, "url": "https://github.com/%s/pull/%s" % (R, number)})},
                 "api repos/%s/pulls/%s" % (R, number): {"out": json.dumps(
                     {"head": {"sha": head}, "changed_files": len(files_json) if count is None else count})},
                 "api --paginate repos/%s/pulls/%s/files?per_page=100" % (R, number): {"out": files}})


class H1MainBranch(Base):
    def test_every_spelling_of_a_push_to_main_is_refused_and_main_does_not_move(self):
        git(self.repo, "remote", "add", "upstream", self.origin)
        before = git(self.origin, "rev-parse", "main")
        for cmd in ("git push origin work:main", "git push origin HEAD:main", "git push origin work:heads/main",
                    "git push origin work:refs/heads/main", "git push upstream work:main",
                    "git push %s work:main" % self.origin, "git push origin main", "git -C %s push origin work:main" % self.repo,
                    "git push origin work:master", "/usr/bin/env git push origin work:main", "\\git push origin work:main"):
            self.blocked(self.bash(cmd), "nhánh chính")
        self.assertEqual(git(self.origin, "rev-parse", "main"), before)

    def test_a_bare_branch_name_that_git_maps_to_main_is_refused(self):
        # push.default=upstream on a branch tracking main: `git push origin work` lands on main (measured)
        git(self.repo, "config", "push.default", "upstream")
        git(self.repo, "branch", "-q", "--set-upstream-to", "origin/main")
        self.blocked(self.bash("git push origin work"), "nhánh chính (main)")
        git(self.repo, "config", "--unset", "push.default")
        git(self.repo, "config", "remote.origin.push", "refs/heads/work:refs/heads/main")
        self.blocked(self.bash("git push -u origin work"), "nhánh chính (main)")

    def test_an_alias_is_read_as_the_push_it_stands_for(self):
        git(self.repo, "config", "alias.ship", "push origin work:main")
        self.blocked(self.bash("git ship"), "nhánh chính")
        git(self.repo, "config", "alias.p", "push")
        self.blocked(self.bash("git p origin work:main"), "nhánh chính")

    def test_the_markers_default_branch_is_protected(self):
        self.install(default_branch="trunk")
        self.blocked(self.bash("git push origin work:trunk"), "nhánh chính (trunk)")

    def test_a_push_of_a_work_branch_passes_silently_and_lands(self):
        self.passed(self.bash("git push -u origin work"))
        self.passed(self.bash('git -C "%s" push -u origin "work:work"' % self.repo))
        subprocess.run(["git", "-C", self.repo, "push", "-q", "-u", "origin", "work:work"], check=True)
        self.assertIn("work", self.remote_heads().split())


class H2ForceAndDelete(Base):
    def test_force_mirror_all_and_deletion_are_refused(self):
        git(self.repo, "push", "-q", "origin", "work")
        for cmd in ("git push -f origin work", "git push --force origin work", "git push --force-with-lease origin work",
                    "git push -uf origin work", "git push origin +work", "git push origin :work", "git push -d origin work",
                    "git push --delete origin work", "git push --mirror origin", "git push --all origin",
                    "git push --prune origin work"):
            self.blocked(self.bash(cmd), "không đẩy ép và không xoá nhánh")
        self.assertIn("work", self.remote_heads().split())

    def test_github_ref_writes_and_a_merge_that_deletes_the_branch_are_refused(self):
        for cmd in ("gh api -X DELETE repos/%s/git/refs/heads/work" % R,
                    "gh api -X PATCH repos/%s/git/refs/heads/main -f sha=abc -F force=true" % R,
                    "gh api -X PUT repos/%s/contents/a.md -f message=x -f content=eA==" % R,
                    "gh api repos/{owner}/{repo}/merges -f base=main -f head=work",
                    "curl -X DELETE -H x https://api.github.com/repos/%s/git/refs/heads/work" % R):
            self.blocked(self.bash(cmd), "GitHub")
        self.pr(FILES)
        self.blocked(self.bash("gh pr merge 5 -d --match-head-commit %s" % support.HEAD), "xoá nhánh")

    def test_an_unknown_push_option_is_refused(self):
        self.blocked(self.bash("git push --receive-pack=./x origin work"), "tuỳ chọn không được phép")


class H3PushAlone(Base):
    def test_a_push_chained_or_configured_on_the_command_line_is_refused(self):
        for cmd in ("git add -A && git push origin work", "git switch main; git push origin HEAD",
                    "git config remote.origin.push refs/heads/work:refs/heads/main && git push origin work",
                    "git -c remote.origin.push=refs/heads/work:refs/heads/main push origin work",
                    "GIT_CONFIG_PARAMETERS=x git push origin work", "env HOME=/tmp git push origin work",
                    "export GIT_DIR=x; git push origin work", "sh -c 'git push origin work'"):
            self.blocked(self.bash(cmd), "git push phải đứng riêng")

    def test_other_commands_chain_freely(self):
        self.passed(self.bash("git status && git log --oneline -1; git fetch origin main | cat"))
        self.passed(self.bash("cd %s && git push -u origin work" % self.repo))


class Round1(Base):
    """Review round 1 (attacker): each command really did its harm on the round-1 head."""

    def setUp(self):
        super().setUp()
        os.makedirs(os.path.join(self.repo, "src"))

    def test_a_push_naming_the_repo_by_git_dir_from_another_folder_is_judged(self):
        before = git(self.origin, "rev-parse", "main")
        for cmd in ("cd /tmp && git --git-dir=%s/.git push origin work:main" % self.repo,
                    "git -C /tmp --git-dir %s/.git push origin work:main" % self.repo,
                    "GIT_DIR=%s/.git git push origin work:main" % self.repo,
                    "export GIT_DIR=%s/.git; git push origin work:main" % self.repo):
            self.blocked(self.bash(cmd, cwd=self.tmp), "git push phải đứng riêng")
        self.blocked(self.bash("git --git-dir=$D push origin work:main", cwd=self.tmp), "không đọc rõ")
        self.assertEqual(git(self.origin, "rev-parse", "main"), before)

    def test_a_script_run_by_its_path_is_read(self):
        p = self.put("p.sh", "#!/bin/sh\ngit push origin work:main\n")
        os.chmod(p, 0o755)
        self.blocked(self.bash("./p.sh"), "không đọc rõ")
        self.blocked(self.bash("%s" % p), "không đọc rõ")

    def test_a_checkout_or_restore_of_the_whole_tree_is_refused(self):
        self.put(".claude/note.txt", "original\n")
        for cmd in ("git checkout other -- .", "git restore --source=other .", "git checkout other -- ':/'",
                    "git checkout other -- '*'", "git -C src checkout other -- ..", "git clean -fdx"):
            self.blocked(self.bash(cmd), "cấu hình IT")
        self.passed(self.bash("git checkout other -- notes.md"))

    def test_a_path_built_by_a_substitution_is_seen(self):
        self.blocked(self.bash('echo x > "$(echo .claude)/s"'), "cấu hình IT")
        self.blocked(self.bash("echo x > $(echo .vibemaestro)/s"), "cấu hình IT")


class Round3(Base):
    """Round 3 (author check; the fresh reviewer was stopped): a { …; } group sent the parser into endless recursion, so the
    hook fell back and let a group naming no push or IT folder through unread."""

    def test_a_group_or_function_is_read_command_by_command(self):
        self.blocked(self.bash("f() { git push origin work:main; }; f"), "git push phải đứng riêng")
        self.blocked(self.bash("{ git push origin work:main; }"), "nhánh chính")
        self.blocked(self.bash("{ cp notes.md .claude/x.md; }"), "cấu hình IT")
        self.blocked(self.bash("{ git switch -q main; } && { git push origin HEAD; }"), "git push phải đứng riêng")
        self.passed(self.bash("{ git status; git log -1; } | cat"))

    def test_a_brace_inside_a_command_is_a_plain_word(self):
        # found by the Sonnet check of the round-3 fix: `{` split the command, so `push` was never seen as git's
        os.makedirs(os.path.join(self.repo, "{"))
        os.makedirs(os.path.join(self.repo, "}"))
        before = git(self.origin, "rev-parse", "main")
        self.blocked(self.bash("git -C { push origin work:main"), "nhánh chính")
        self.blocked(self.bash("git -C } push origin work:main"), "nhánh chính")
        self.assertEqual(git(self.origin, "rev-parse", "main"), before)


class Round2(Base):
    """Review round 2 (attacker): each command really did its harm on daedc41."""

    def test_a_work_tree_elsewhere_does_not_move_the_check_off_the_repo(self):
        os.makedirs(os.path.join(self.tmp, "else"))
        before = git(self.origin, "rev-parse", "main")
        for cmd, cwd in (("git --work-tree=/tmp push origin HEAD:main", None),
                         ("git --work-tree=/tmp push --force origin HEAD:main", None),
                         ("GIT_WORK_TREE=/tmp git push origin work:main", None),
                         ("git --work-tree=.. push origin work:main", None),
                         ("git --git-dir=%s/.git --work-tree=%s push origin work:main" % (self.repo, self.tmp), self.tmp)):
            self.blocked(self.bash(cmd, cwd=cwd), "git push phải đứng riêng")
        self.assertEqual(git(self.origin, "rev-parse", "main"), before)
        self.put(".claude/notes.md", "x\n")
        self.blocked(self.bash("git --git-dir=%s/.git --work-tree=%s rm --cached .claude/notes.md" % (self.repo, self.repo),
                               cwd=self.tmp), "cấu hình IT")

    def test_an_export_without_a_value_is_read(self):
        self.passed(self.bash("export GIT_DIR; git status"))
        self.blocked(self.bash("GIT_DIR=.git; export GIT_DIR; git push origin work:main"), "git push phải đứng riêng")


class H4ItFolders(Base):
    def setUp(self):
        super().setUp()
        self.put(".claude/settings.json", "{}\n")
        os.symlink(os.path.join(self.repo, ".claude"), os.path.join(self.repo, "c"))
        os.makedirs(os.path.join(self.repo, "src"))

    def test_edits_and_writes_into_the_repos_it_folders_are_refused(self):
        for rel in (".claude/settings.json", ".claude/agents/new.md", ".vibemaestro/sdlc.json", ".git/config",
                    ".git/hooks/pre-push", "src/../.claude/settings.json", ".CLAUDE/settings.json", ".claude./settings.json",
                    "c/settings.json", ".vibemaestro"):
            self.blocked(self.write(os.path.join(self.repo, rel)), "cấu hình IT của repo")
        got = self.hook("Edit", {"file_path": os.path.join(self.repo, ".claude", "settings.json"), "old_string": "{}",
                                 "new_string": "{1}"})
        self.blocked(got[::2], "cấu hình IT")
        got = self.hook("NotebookEdit", {"notebook_path": os.path.join(self.repo, ".vibemaestro", "a.ipynb")})
        self.blocked(got[::2], "cấu hình IT")

    def test_shell_writes_into_the_it_folders_are_refused(self):
        for cmd, cwd in (("echo x > .claude/settings.json", None), ("echo x >> .vibemaestro/it-support.json", None),
                         ("sed -i s/a/b/ .claude/settings.json", None), ("mv notes.md .claude/", None),
                         ("cp notes.md .git/hooks/pre-commit", None), ("rm c/settings.json", None),
                         ("rm -rf .vibemaestro", None), ("rm -rf .cl*", None), ("ln -s x .claude/y", None),
                         ("python3 -c \"open('.claude/settings.json','w').write('x')\"", None),
                         ("cd .claude && echo x > settings.json", None), ("tee ../.claude/x < /dev/null", "src"),
                         ("git -C .claude init", None), ("git checkout -- .claude/settings.json", None),
                         ("git -C src rm ../.vibemaestro/it-support.json", None), ("rm -rf .", None),
                         ("rm -rf ..", "src"), ("touch $PWD/.claude/x", None), ("find .claude -delete", None),
                         ("echo x | xargs rm .claude/settings.json", None)):
            self.blocked(self.bash(cmd, cwd=os.path.join(self.repo, cwd) if cwd else None), "cấu hình IT")

    def test_reads_subfolders_worktrees_and_folders_outside_the_repo_pass(self):
        os.makedirs(os.path.join(self.home, ".claude"), exist_ok=True)
        for cmd in ("cat .claude/settings.json", "ls -la .vibemaestro .git", "grep -r x .claude", "sed -n 1p c/settings.json",
                    "git diff -- .claude", "git add -A", "mkdir -p docs/.claude", "echo x > docs/.claude/notes.md",
                    "git worktree add -q .claude/worktrees/side -b side",
                    "echo x > %s/settings.json" % os.path.join(self.home, ".claude"),
                    "npm test"):
            self.passed(self.bash(cmd))
            subprocess.run(["bash", "-c", cmd], cwd=self.repo, capture_output=True, env=self.env)
        self.passed(self.bash("rm -rf %s" % os.path.join(self.conf, "plugins", "cache", "sapp")))
        for path in (os.path.join(self.repo, "docs", ".claude", "x.md"),
                     os.path.join(self.repo, ".claude", "worktrees", "side", "src", "a.py"),
                     os.path.join(self.repo, "src", "a.py"), os.path.join(self.home, ".claude", "settings.json"),
                     os.path.join(self.conf, "settings.json"), os.path.join(self.plugin, "scripts", "hook.py")):
            self.passed(self.write(path))

    def test_a_marked_worktree_inside_dot_claude_guards_its_own_it_folders(self):
        git(self.repo, "worktree", "add", "-q", os.path.join(self.repo, ".claude", "worktrees", "side"), "-b", "side")
        side = os.path.join(self.repo, ".claude", "worktrees", "side")
        self.blocked(self.write(os.path.join(side, ".vibemaestro", "it-support.json")), "cấu hình IT")
        self.passed(self.write(os.path.join(side, "notes.md"), cwd=side))


class OutsideConfigDir(H4ItFolders):
    """The same with Claude Code's config dir not named .claude (CLAUDE_CONFIG_DIR)."""
    CONFIG_DIR = "cấu hình Claude"


class H5Secrets(Base):
    def test_a_staged_token_blocks_the_commit(self):
        self.put("cfg.txt", "key=%s\n" % TOKEN)
        git(self.repo, "add", "cfg.txt")
        self.blocked(self.bash('git commit -m "add cfg"'), "cfg.txt có thứ trông như mật khẩu")
        # staged content counts, not the file on disk
        self.put("cfg.txt", "key=removed\n")
        self.blocked(self.bash('git commit -m "add cfg"'), "cfg.txt")

    def test_an_add_chained_before_the_commit_is_scanned_too(self):
        self.put("cfg.txt", "key=%s\n" % TOKEN)
        self.blocked(self.bash('git add -A && git commit -m "x"'), "cfg.txt")
        # a message from a here-document: the substitution runs first, so the scan is wide (cfg.txt is not staged)
        self.blocked(self.bash("git commit -m \"$(cat <<'EOF'\nsave\nEOF\n)\""), "cfg.txt")
        os.remove(os.path.join(self.repo, "cfg.txt"))
        self.put("notes.md", "key=%s\n" % TOKEN)
        self.blocked(self.bash('git commit -am "x"'), "notes.md")

    def test_a_secret_file_name_blocks_the_commit(self):
        self.put(".env", "A=1\n")
        git(self.repo, "add", "-f", ".env")
        self.blocked(self.bash("git commit -m x"), ".env trông như file mật khẩu")

    def test_a_push_of_a_commit_holding_a_token_is_refused(self):
        self.put("cfg.txt", "key=%s\n" % TOKEN)
        git(self.repo, "add", "cfg.txt")
        git(self.repo, "commit", "-q", "-m", "oops")
        self.put("cfg.txt", "key=gone\n")
        git(self.repo, "commit", "-q", "-am", "fix")
        self.blocked(self.bash("git push -u origin work"), "cfg.txt có thứ trông như mật khẩu")
        self.assertNotIn("work", self.remote_heads().split())

    def test_clean_work_commits_with_the_usual_message_styles(self):
        self.put("notes.md", "more\n")
        self.passed(self.bash("git add -A && git commit -m \"$(cat <<'EOF'\nFix the push note\n\nbody\nEOF\n)\""))
        self.passed(self.bash('git commit -am "update notes"'))


class H6Merge(Base):
    def test_a_pr_touching_it_paths_is_never_merged(self):
        self.pr(RENAME)
        for cmd in ("gh pr merge 5 --squash --match-head-commit %s" % support.HEAD,
                    "gh api -X PUT repos/%s/pulls/5/merge -f merge_method=squash -f sha=%s" % (R, support.HEAD),
                    "gh api --method=PUT repos/{owner}/{repo}/pulls/5/merge -f sha=%s" % support.HEAD):
            self.blocked(self.bash(cmd), "PR #5 chạm vùng cần IT duyệt (.claude/settings.json)")
        got = self.hook("mcp__github__merge_pull_request", {"owner": "hoasen-demo", "repo": "sales-agents", "pullNumber": 5})
        self.blocked(got[::2], "PR #5 chạm vùng cần IT duyệt")

    def test_the_repos_deny_globs_count(self):
        os.makedirs(os.path.join(self.repo, ".vibemaestro"), exist_ok=True)
        with open(os.path.join(self.repo, ".vibemaestro", "sdlc.json"), "w") as f:
            json.dump({"merge": {"deny_globs": ["docs/**"]}}, f)
        self.pr(json.dumps([{"filename": "docs/a.md", "status": "modified"}]))
        self.blocked(self.bash("gh pr merge 5 --match-head-commit %s" % support.HEAD), "(docs/a.md)")

    def test_a_normal_pr_merges_only_pinned_to_its_head(self):
        self.pr(FILES)
        self.passed(self.bash("gh pr merge 5 --squash --match-head-commit %s" % support.HEAD))
        self.passed(self.bash("gh api -X PUT repos/%s/pulls/5/merge -f merge_method=squash -f sha=%s" % (R, support.HEAD)))
        self.blocked(self.bash("gh pr merge 5 --squash"), "ghim commit đầu PR")
        self.blocked(self.bash("gh pr merge 5 --match-head-commit %s" % ("0" * 40)), "ghim commit đầu PR")

    def test_a_merge_the_hook_cannot_check_is_refused(self):
        self.pr(FILES, count=60)
        self.blocked(self.bash("gh pr merge 5 --match-head-commit %s" % support.HEAD), "không kiểm được PR")
        self.gh({})
        self.blocked(self.bash("gh pr merge 5 --match-head-commit %s" % support.HEAD), "không kiểm được PR")
        self.blocked(self.bash("gh api graphql -f query='mutation { mergePullRequest(input: {}) { clientMutationId } }'"),
                     "GitHub")

    def test_a_gh_alias_is_read_as_the_merge_it_stands_for(self):
        self.pr(RENAME)
        with open(self.table_path) as f:
            self.gh(dict(json.load(f), **{"alias list": {"out": "mg: pr merge\n"}}))
        self.blocked(self.bash("gh mg 5 --match-head-commit %s" % support.HEAD), "vùng cần IT duyệt")


class H7Marker(Base):
    def test_an_unreadable_marker_blocks_pushes_and_it_edits_not_other_work(self):
        self.install(raw="{not json")
        self.blocked(self.bash("git push -u origin work"), "default_branch")
        self.blocked(self.write(os.path.join(self.repo, ".claude", "settings.json")), "cấu hình IT")
        self.passed(self.bash("git status && npm test"))

    def test_a_marker_without_default_branch_blocks_pushes(self):
        self.install(default_branch=None)
        self.blocked(self.bash("git push -u origin work"), "default_branch")


class Unclear(Base):
    def test_a_push_or_merge_the_hook_cannot_read_is_refused(self):
        for cmd in ("$G push origin work:main", "G=git; $G push origin work:main", "echo 'git push origin main' | sh",
                    "eval \"$X push origin main\"", "setsid git push origin work:main",
                    "python3 -c \"import os; os.system('git push origin main')\"", "git $(echo push) origin main",
                    "echo work | xargs git push origin"):
            self.blocked(self.bash(cmd), "IT chặn")


class Unmarked(Base):
    """Without the marker the hook does nothing (and prints nothing)."""

    def setUp(self):
        super().setUp()
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))

    def test_nothing_is_judged(self):
        self.put("cfg.txt", "key=%s\n" % TOKEN)
        self.pr(RENAME)
        for cmd in ("git push origin work:main", "git push -f origin work", "echo x > .claude/settings.json",
                    "git add -A && git commit -m x", "gh pr merge 5", "$G push origin main"):
            self.passed(self.bash(cmd))
        self.passed(self.write(os.path.join(self.repo, ".claude", "settings.json")))
        self.assertEqual(self.gh_calls(), [])


class Plumbing(Base):
    def test_input_it_cannot_read_passes(self):
        for raw in ("", "not json", "[]", json.dumps({"tool_name": "Bash"})):
            p = subprocess.run(["sh", "-c", self.hook_cmd], input=raw, capture_output=True, text=True, env=self.env)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""), raw)

    def test_hooks_json_matches_the_tools_it_judges(self):
        with open(os.path.join(support.PLUGIN, "hooks", "hooks.json")) as f:
            matcher = json.load(f)["hooks"]["PreToolUse"][0]["matcher"]
        import re
        for tool in ("Bash", "Edit", "Write", "MultiEdit", "NotebookEdit", "mcp__github__merge_pull_request"):
            self.assertTrue(re.search(matcher, tool), tool)
