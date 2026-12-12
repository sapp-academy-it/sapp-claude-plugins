"""The merge guard (guard.py): verdicts on every merge and push form, file protection, fail-closed, on real hook stdin and real
gh output (fixtures/README.md)."""
import copy
import json
import os
import subprocess
import sys
import unittest

import support
import guard

R = "hoasen-demo/sales-agents"
URL = "https://github.com/%s/pull/52" % R
H = support.HEAD


def payload(tool, **ti):
    """The real PreToolUse stdin captured from Claude Code 2.1.345 (fixtures/hook), with another tool input."""
    name = {"Bash": "bash.json", "Edit": "edit.json", "Write": "write.json"}.get(tool, "bash.json")
    d = support.fixture_json("hook", name)
    d["tool_name"] = tool
    d["tool_input"] = ti
    return d


class GuardCase(support.RepoCase):
    def setUp(self):
        super().setUp()
        self.cfg = self.install()
        self.g = guard.Guard(self.repo)

    def run_bash(self, cmd, cwd=None, tool="Bash", agent=None):
        d = payload(tool, command=cmd, description="x")
        d["cwd"] = cwd or self.repo
        if agent:
            d["agent_type"] = agent
        guard.Guard(self.repo).decide(d)

    def allowed(self, cmd, **kw):
        try:
            self.run_bash(cmd, **kw)
        except (guard.Block, guard.Unclear) as e:
            self.fail("blocked %r: %s" % (cmd, e))

    def blocked(self, cmd, says=None, **kw):
        with self.assertRaises((guard.Block, guard.Unclear), msg=cmd) as c:
            self.run_bash(cmd, **kw)
        if says:
            self.assertIn(says, str(c.exception), cmd)
        return str(c.exception)

    def pr(self, dangerous=False, approved=False, changed=None, head=H, selectors=("52",), repo_flag=False):
        files = support.fixture_json("gh", "files.json")
        if dangerous:
            files[3] = dict(files[3], filename=".claude/settings.json")
        pull = support.fixture_json("gh", "pull.json")
        pull["head"]["sha"] = head
        if changed is not None:
            pull["changed_files"] = changed
        reviews = support.fixture_json("gh", "reviews-approved.json") if approved else []
        view = json.dumps({"number": 52, "url": URL})
        t = {"api repos/%s/pulls/52" % R: {"out": json.dumps(pull)},
             "api --paginate repos/%s/pulls/52/files?per_page=100" % R: {"out": json.dumps(files)},
             "api --paginate repos/%s/pulls/52/reviews?per_page=100" % R: {"out": json.dumps(reviews)}}
        for s in selectors:
            sel = [s] if s else []
            t[" ".join(["pr", "view"] + sel + (["-R", R] if repo_flag else []) + ["--json", "number,url"])] = {"out": view}
        self.gh(t)


class MergeVerdicts(GuardCase):
    def test_a_normal_pr_merges(self):
        self.pr()
        self.allowed("gh pr merge 52 --squash --delete-branch --match-head-commit " + H)

    def test_a_dangerous_pr_without_it_approval_is_blocked_and_names_it(self):
        self.pr(dangerous=True)
        msg = self.blocked("gh pr merge 52 --squash --match-head-commit " + H, says="PR #52")
        self.assertIn(".claude/settings.json", msg)
        self.assertIn("@it-reviewer-1", msg)

    def test_a_dangerous_pr_with_it_approval_on_the_head_merges(self):
        self.pr(dangerous=True, approved=True)
        self.allowed("gh pr merge 52 --squash --match-head-commit " + H)

    def test_approval_on_an_older_head_does_not_count(self):
        self.pr(dangerous=True, approved=True, head="a" * 40)
        self.blocked("gh pr merge 52 --match-head-commit " + "a" * 40, says="PR #52")

    def test_merge_without_match_head_commit_is_blocked(self):
        self.pr()
        self.blocked("gh pr merge 52 --squash", says="--match-head-commit")

    def test_a_head_that_moved_after_the_check_is_blocked(self):
        self.pr()
        self.blocked("gh pr merge 52 --match-head-commit " + "b" * 40, says="668d54b")

    def test_a_pr_with_more_files_than_read_is_blocked(self):
        self.pr(changed=3001)
        self.blocked("gh pr merge 52 --match-head-commit " + H, says="3001")

    def test_auto_and_admin_merges_are_blocked(self):
        self.pr()
        for f in ("--auto", "--admin", "--disable-auto", "--unknown-flag"):
            self.blocked("gh pr merge 52 %s --match-head-commit %s" % (f, H))

    def test_every_selector_form_is_checked(self):
        self.pr(dangerous=True, selectors=("52", URL, "feature-x", ""))
        for sel in ("52", URL, "feature-x", ""):
            self.blocked(("gh pr merge %s --match-head-commit %s" % (sel, H)).replace("  ", " "), says="PR #52")

    def test_repo_flag_before_and_after_merge_is_checked(self):
        self.pr(dangerous=True, repo_flag=True)
        self.blocked("gh pr merge -R %s 52 --match-head-commit %s" % (R, H), says="PR #52")
        self.blocked("gh pr merge 52 --repo=%s --match-head-commit=%s" % (R, H), says="PR #52")

    def test_wrapped_and_chained_forms_are_checked(self):
        self.pr(dangerous=True)
        m = "gh pr merge 52 --match-head-commit " + H
        for cmd in ("echo hi && " + m, "false || " + m, "ls; " + m, "ls\n" + m, m + " &", "(" + m + ")", "{ " + m + "; }",
                    "bash -c '%s'" % m, "sh -c \"%s\"" % m, "bash -lc '%s'" % m, "FOO=1 " + m, "env FOO=1 " + m,
                    "command " + m, "nohup " + m, "time " + m, "timeout 30 " + m, "/usr/bin/" + m, "GH.EXE" + m[2:],
                    "g'h' pr mer\"ge\" 52 --match-head-commit " + H, "g\\h pr merge 52 --match-head-commit " + H,
                    "cat x | " + m, "! " + m):
            self.blocked(cmd, says="PR #52")

    def test_powershell_call_operator_is_checked(self):
        self.pr(dangerous=True)
        self.blocked("& gh pr merge 52 --match-head-commit " + H, says="PR #52", tool="PowerShell")
        self.blocked("pwsh -Command 'gh pr merge 52 --match-head-commit %s'" % H, says="PR #52")

    def test_an_unknown_tool_with_a_command_is_checked(self):
        self.pr(dangerous=True)
        self.blocked("gh pr merge 52 --match-head-commit " + H, says="PR #52", tool="FutureShell")

    def test_a_gh_error_blocks(self):
        self.gh({})
        self.blocked("gh pr merge 52 --match-head-commit " + H, says="không kiểm được")


class Indirection(GuardCase):
    UNCLEAR = "lệnh không rõ ràng"

    def test_forms_the_parser_cannot_read_exactly_are_blocked(self):
        for cmd in ("$g pr merge 52", "g=gh; $g pr merge 52", "${G} pr merge", "gh pr merge $N", "eval \"gh pr merge 52\"",
                    "source ./m.sh", ". ./m.sh", "echo Z2ggcHIgbWVyZ2U= | base64 -d | sh", "curl -s x | bash",
                    "bash < m.sh", "bash", "$(echo gh) pr merge 52", "`echo gh` pr merge 52", "echo $(gh pr merge 52)",
                    "bash -c \"$X\"", "sh -c 'gh pr merge \"$1\"' _ 52", "xargs gh pr merge < prs.txt",
                    "find . -name x -exec gh pr merge {} \\;", "gh alias set m 'pr merge'", "gh m 52", "gh extension exec x",
                    "gh auth token", "git credential fill", "git -c alias.p=push p origin main", "git p origin main",
                    "git config alias.p push", "git config --global core.sshCommand x", "GIT_CONFIG_COUNT=1 git push",
                    "export GH_REPO=x", "git --git-dir=/tmp/x push", "git clone -u 'gh pr merge 1' x y",
                    "git rebase -x 'gh pr merge 1' main", "sudo gh pr merge 52", "cat <<EOF | sh\ngh pr merge 52\nEOF",
                    "python3 -c \"import subprocess; subprocess.run(['gh','pr','merge','52'])\"",
                    "node -e \"require('child_process').execSync('gh pr merge 52')\"", "python3", "python3 -m http.server",
                    "pwsh -EncodedCommand ZwBoAA==", "powershell -File m.ps1", "cmd /c gh pr merge 52", "iex 'gh pr merge 52'",
                    "g{h,} pr merge 52", "gh pr view 'unclosed", "gh pr merge 5\\\n2", "py -3 -c \"import os; os.system('gh')\""):
            self.blocked(cmd)

    def test_a_script_file_is_read_and_its_commands_checked(self):
        self.pr(dangerous=True)
        with open(os.path.join(self.repo, "m.sh"), "w") as f:
            f.write("echo start\ngh pr merge 52 --match-head-commit %s\n" % H)
        self.blocked("bash m.sh", says="PR #52")
        self.blocked("sh ./m.sh", says="PR #52")

    def test_a_python_script_that_starts_programs_is_blocked(self):
        with open(os.path.join(self.repo, "m.py"), "w") as f:
            f.write("import subprocess\nsubprocess.run(['gh', 'pr', 'merge', '52'])\n")
        self.blocked("python3 m.py", says="m.py (gh)")

    def test_a_data_script_runs(self):
        with open(os.path.join(self.repo, "report.py"), "w") as f:
            f.write("import csv\nrows = list(csv.reader(open('data.csv')))\nprint(len(rows))\n")
        self.allowed("python3 report.py")
        self.allowed("python3 -c \"print(sum(range(10)))\"")

    def test_ordinary_commands_pass(self):
        for cmd in ("ls -la", "npm test", "cat README.md | grep Sales", "python3 -m pytest -q", "git status",
                    "git add -A && git commit -m \"Thêm báo cáo tuần\"", "git log --oneline -5", "gh pr view 52",
                    "gh pr list --state open", "gh pr create --title x --body y", "gh pr checks 52", "gh api repos/x/y/pulls/52",
                    "gh api graphql -f query='query { viewer { login } }'", "git diff origin/main...HEAD", "git fetch origin",
                    "git merge origin/main", "git switch -c work/x origin/main", "echo $HOME", "pytest", "cd docs && ls",
                    "git config user.email a@example.invalid", "curl -s https://example.org/data.csv -o data.csv"):
            self.allowed(cmd)


class GithubWrites(GuardCase):
    def test_api_writes_are_blocked(self):
        for cmd in ("gh api -X PUT repos/%s/pulls/52/merge" % R, "gh api --method=PATCH repos/%s/git/refs/heads/main" % R,
                    "gh api repos/%s/pulls/52/merge -f merge_method=squash" % R, "gh api repos/%s/merges -F base=main" % R,
                    "gh api repos/%s/contents/x --input body.json" % R,
                    "gh api graphql -f query='mutation { mergePullRequest(input:{}) { clientMutationId } }'",
                    "gh api graphql -F query=@q.graphql", "gh api -XPUT repos/x/y/pulls/1/merge",
                    "curl -X PUT -H 'Authorization: token x' https://api.github.com/repos/%s/pulls/52/merge" % R,
                    "wget --method=PUT https://api.github.com/x", "curl -K cfg.txt", "Invoke-RestMethod -Method Put https://api.github.com/x"):
            self.blocked(cmd)

    def test_mcp_tools_that_write_to_github_are_blocked(self):
        for tool in ("mcp__github__merge_pull_request", "mcp__github__push_files", "mcp__github__create_or_update_file",
                     "mcp__github__create_issue", "mcp__plugin_x_git__git_push", "mcp__gitea__update_ref"):
            with self.assertRaises(guard.Block, msg=tool):
                self.g.decide(dict(payload("Bash", x=1), tool_name=tool))
        for tool in ("mcp__github__get_pull_request", "mcp__github__list_commits", "mcp__slack__post_message"):
            self.g.decide(dict(payload("Bash", x=1), tool_name=tool))


class Pushes(GuardCase):
    def setUp(self):
        super().setUp()
        support.git(self.repo, "switch", "-q", "-c", "feature")

    def test_push_to_main_in_every_spelling_is_blocked(self):
        for cmd in ("git push origin main", "git push origin HEAD:main", "git push origin HEAD:refs/heads/main",
                    "git push origin feature:main", "git push origin MAIN", "git push origin master",
                    "git push https://github.com/%s.git HEAD:main" % R, "git -C %s push origin main" % self.repo,
                    "git push origin :feature", "git push origin 'refs/heads/*:refs/heads/*'", "git push --all origin",
                    "git push --mirror origin", "git push --delete origin feature", "git push -d origin feature",
                    "git push --prune origin", "git push --repo=origin", "git push -o ci.skip origin feature",
                    "git push --receive-pack=x origin feature"):
            self.blocked(cmd)

    def test_force_in_every_spelling_is_blocked(self):
        for cmd in ("git push --force origin feature", "git push -f origin feature", "git push origin +feature",
                    "git push --force-with-lease origin feature", "git push --force-if-includes origin feature",
                    "git push -uf origin feature"):
            self.blocked(cmd)

    def test_pushing_the_work_branch_passes(self):
        self.allowed("git push origin feature")
        self.allowed("git push -u origin feature")
        self.allowed("git push -u origin HEAD:refs/heads/feature")
        self.allowed("git push")

    def test_a_bare_push_on_main_is_blocked(self):
        support.git(self.repo, "switch", "-q", "main")
        self.blocked("git push", says="main")
        self.blocked("git push origin", says="main")
        self.blocked("git push origin HEAD", says="main")

    def test_a_bare_push_from_a_branch_tracking_main_is_blocked(self):
        support.git(self.repo, "branch", "-q", "--set-upstream-to=origin/main")
        self.blocked("git push", says="origin/main")

    def test_push_default_matching_or_a_configured_push_refspec_is_blocked(self):
        support.git(self.repo, "config", "push.default", "matching")
        self.blocked("git push", says="matching")
        support.git(self.repo, "config", "--unset", "push.default")
        support.git(self.repo, "config", "remote.origin.push", "refs/heads/*:refs/heads/*")
        self.blocked("git push origin", says="remote.*.push")

    def test_a_bare_push_after_cd_reads_the_new_folder(self):
        support.git(self.repo, "switch", "-q", "main")
        self.blocked("cd %s && git push" % self.repo, cwd=self.tmp, says="main")
        self.blocked("cd - && git push")

    def test_a_detached_head_push_is_blocked(self):
        support.git(self.repo, "switch", "-q", "--detach")
        self.blocked("git push origin HEAD")


class ProtectedFiles(GuardCase):
    def edit(self, path, tool="Edit"):
        d = payload(tool, file_path=path, old_string="a", new_string="b")
        guard.Guard(self.repo).decide(d)

    def test_editing_the_it_config_is_blocked_in_any_spelling(self):
        for rel in (".claude/settings.json", ".claude/it-support/guard.py", ".CLAUDE/settings.json", ".claude./x",
                    "docs/../.claude/agents/it-support.md", ".vibemaestro/sdlc.json", ".claude/settings.local.json"):
            with self.assertRaises(guard.Block, msg=rel):
                self.edit(os.path.join(self.repo, rel))
        with self.assertRaises(guard.Block):
            self.edit(os.path.join(self.repo, ".claude", "x.ipynb"), tool="NotebookEdit")

    def test_editing_through_a_symlink_into_the_config_is_blocked(self):
        os.symlink(os.path.join(self.repo, ".claude"), os.path.join(self.repo, "docs-link"))
        with self.assertRaises(guard.Block):
            self.edit(os.path.join(self.repo, "docs-link", "settings.json"), tool="Write")

    def test_editing_work_files_passes(self):
        self.edit(os.path.join(self.repo, "README.md"))
        self.edit(os.path.join(self.repo, "agent-config", ".claude", "settings.json"))  # a product folder: IT reviews its PR

    def test_shell_writes_to_the_config_are_blocked(self):
        for cmd in ("echo x > .claude/settings.json", "sed -i s/a/b/ .claude/it-support/guard.py", "rm -rf .claude",
                    "cp x .cl?ude/settings.json", "mv .vibemaestro/sdlc.json /tmp", "cd .claude && rm settings.json",
                    "D=.claude; rm $D/settings.json", "tee .claude/settings.local.json < x"):
            self.blocked(cmd)

    def test_reading_the_config_passes(self):
        for cmd in ("cat .claude/settings.json", "ls .claude/it-support", "git diff .claude", "grep hook .claude/settings.json",
                    "sh .claude/it-support/py.sh itsupport.py status"):
            self.allowed(cmd)

    def test_a_changed_tracked_config_file_blocks_every_later_call(self):
        with open(os.path.join(self.repo, ".claude", "it-support", "config.json"), "a") as f:
            f.write(" ")
        self.blocked("ls", says=".claude/it-support/config.json")
        with self.assertRaises(guard.Block):
            self.edit(os.path.join(self.repo, "README.md"))

    def test_a_local_settings_file_that_turns_hooks_off_blocks(self):
        with open(os.path.join(self.repo, ".claude", "settings.local.json"), "w") as f:
            json.dump({"disableAllHooks": True}, f)
        self.blocked("ls", says="settings.local.json")


class AgentAllowlist(GuardCase):
    def test_the_agent_runs_only_its_listed_commands(self):
        self.allowed("sh .claude/it-support/py.sh itsupport.py status", agent="it-support")
        self.allowed("git status", agent="it-support")
        self.allowed("gh pr view 52", agent="it-support")
        for cmd in ("git push origin feature", "git commit -m x", "ls; rm -rf x", "gh pr merge 52",
                    "sh .claude/it-support/py.sh itsupport.py save --message \"a; b\"", "python3 x.py"):
            self.blocked(cmd, agent="it-support", says="it-support")

    def test_a_plugin_prefixed_agent_name_is_the_agent(self):
        self.blocked("git commit -m x", agent="dept:it-support", says="it-support")

    def test_other_agents_are_not_held_to_the_list(self):
        self.allowed("git commit -m x", agent="writer")


class FailClosed(GuardCase):
    def cli(self, stdin, root=None):
        g = os.path.join(root or self.repo, ".claude", "it-support", "guard.py")
        return subprocess.run([sys.executable, "-I", g], input=stdin, capture_output=True)

    def test_the_real_bash_and_edit_inputs_pass(self):
        for name in ("bash.json", "edit.json", "write.json"):
            d = support.fixture_json("hook", name)
            d["cwd"] = self.repo
            if "file_path" in d["tool_input"]:
                d["tool_input"]["file_path"] = os.path.join(self.repo, os.path.basename(d["tool_input"]["file_path"]))
            p = self.cli(json.dumps(d).encode())
            self.assertEqual(p.returncode, 0, (name, p.stderr.decode()))

    def test_bad_input_exits_2_with_a_reason(self):
        d = support.fixture_json("hook", "bash.json")
        d["cwd"] = self.repo
        bad = [b"", b"not json", b"[]", b"null", b"\xff\xfe",
               json.dumps({"tool_name": "Bash"}).encode(),
               json.dumps(dict(d, tool_input={"command": 5})).encode(),
               json.dumps(dict(d, tool_input="gh pr merge")).encode(),
               json.dumps(dict(d, tool_name=None)).encode(),
               json.dumps(dict(d, cwd="relative/dir")).encode(),
               json.dumps(dict(d, agent_type=["it-support"])).encode()]
        for b in bad:
            p = self.cli(b)
            self.assertEqual(p.returncode, 2, b)
            self.assertIn("Bị rào của IT chặn", p.stderr.decode(), b)

    def test_a_missing_or_broken_config_blocks(self):
        d = support.fixture_json("hook", "bash.json")
        d["cwd"] = self.repo
        cfg = os.path.join(self.repo, ".claude", "it-support", "config.json")
        os.rename(cfg, cfg + ".x")
        self.assertEqual(self.cli(json.dumps(d).encode()).returncode, 2)

    def test_the_english_setup_blocks_in_english(self):
        support.git(self.repo, "rm", "-rq", ".claude")
        support.git(self.repo, "commit", "-qm", "rm")
        self.install(language="en")
        p = self.cli(b"not json")
        self.assertEqual(p.returncode, 2)
        self.assertIn("Blocked by the IT guard", p.stderr.decode())


class Launcher(GuardCase):
    def sh(self, path_dirs, *args, stdin=b""):
        env = dict(os.environ, PATH=os.pathsep.join(path_dirs))
        return subprocess.run(["/bin/sh", os.path.join(self.repo, ".claude", "it-support", "py.sh")] + list(args),
                              input=stdin, capture_output=True, env=env)

    def fake(self, name, body):
        d = os.path.join(self.tmp, "fakes-" + name)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, name)
        with open(p, "w") as f:
            f.write("#!/bin/sh\n" + body + "\n")
        os.chmod(p, 0o755)
        return d

    def tools(self):
        d = os.path.join(self.tmp, "tools")
        os.makedirs(d, exist_ok=True)
        for t in ("git", "dirname"):
            src = subprocess.run(["sh", "-c", "command -v " + t], capture_output=True, text=True).stdout.strip()
            if not os.path.exists(os.path.join(d, t)):
                os.symlink(src, os.path.join(d, t))
        return d

    def test_no_python_at_all_blocks(self):
        p = self.sh([self.tools()], "guard.py", stdin=b"{}")
        self.assertEqual(p.returncode, 2)
        self.assertIn("Python 3.9", p.stderr.decode())

    def test_a_store_stub_python3_is_skipped_for_py_dash_3(self):
        stub = self.fake("python3", 'echo "Python was not found; run without arguments to install from the Microsoft Store"; '
                                    "exit 9009")
        py = self.fake("py", 'if [ "$1" = -3 ]; then shift; fi; exec %s "$@"' % sys.executable)
        d = support.fixture_json("hook", "bash.json")
        d["cwd"] = self.repo
        p = self.sh([stub, py, self.tools()], "guard.py", stdin=json.dumps(d).encode())
        self.assertEqual(p.returncode, 0, p.stderr.decode())

    def test_a_python_older_than_3_9_is_skipped(self):
        old = self.fake("python3", 'case "$*" in *version_info*) exit 1;; esac; exit 0')
        p = self.sh([old, self.tools()], "guard.py", stdin=b"{}")
        self.assertEqual(p.returncode, 2)

    def test_a_guard_that_crashes_blocks(self):
        crash = self.fake("python3", 'case "$*" in *version_info*) exit 0;; esac; exit 1')
        p = self.sh([crash, self.tools()], "guard.py", stdin=b"{}")
        self.assertEqual(p.returncode, 2)

    def test_an_unknown_script_name_is_refused(self):
        self.assertEqual(self.sh([os.path.dirname(sys.executable), self.tools()], "flag_push.py").returncode, 2)
        self.assertEqual(self.sh([os.path.dirname(sys.executable), self.tools()], "../x.py").returncode, 2)


if __name__ == "__main__":
    unittest.main()
