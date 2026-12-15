"""The plugin's PreToolUse hook (hook.py, py.sh): its scope (only Bash commands naming git/gh/curl/wget), (a) secrets in every repo,
(b) merge/push/GitHub-write verdicts only in a repo with the IT marker or for the it-support agent, and fail-open, on the real
hook stdin and real gh output (fixtures/README.md)."""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

import support
import hook

R = "hoasen-demo/sales-agents"
URL = "https://github.com/%s/pull/52" % R
H = support.HEAD
PY_SH = os.path.join(support.SCRIPTS, "py.sh")
HELPER = os.path.join(support.SCRIPTS, "helper.py")


def payload(command, cwd, agent=None, tool="Bash"):
    """The real PreToolUse stdin captured from Claude Code 2.1.345 (fixtures/hook): a main-session call, or a subagent call that
    carries agent_id and agent_type."""
    d = support.fixture_json("hook", "bash-agent.json" if agent else "bash.json")
    d["tool_name"] = tool
    d["tool_input"] = {"command": command, "description": "x"}
    d["cwd"] = cwd
    if agent:
        d["agent_type"] = agent
    return d


class HookCase(support.RepoCase):
    MARKED = True

    def setUp(self):
        super().setUp()
        if self.MARKED:
            self.install()

    def decide(self, cmd, cwd=None, agent=None, tool="Bash"):
        hook.Guard().decide(payload(cmd, cwd or self.repo, agent, tool))

    def allowed(self, cmd, **kw):
        try:
            self.decide(cmd, **kw)
        except hook.Block as e:
            self.fail("blocked %r: %s" % (cmd, e))

    def blocked(self, cmd, says=None, **kw):
        with self.assertRaises(hook.Block, msg=cmd) as c:
            self.decide(cmd, **kw)
        if says:
            self.assertIn(says, str(c.exception), cmd)
        return str(c.exception)

    def write(self, rel, text="x\n"):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        return p

    def pr(self, dangerous=False, approved=False, changed=None, head=H, selectors=("52",), repo_flag=False, path=None,
           reviewer=None):
        files = support.fixture_json("gh", "files.json")
        if dangerous or path:
            files[3] = dict(files[3], filename=path or ".claude/settings.json")
        pull = support.fixture_json("gh", "pull.json")
        pull["head"]["sha"] = head
        if changed is not None:
            pull["changed_files"] = changed
        reviews = support.fixture_json("gh", "reviews-approved.json") if approved else []
        if reviewer:
            for r in reviews:
                r["user"]["login"] = reviewer
        t = {"api repos/%s/pulls/52" % R: {"out": json.dumps(pull)},
             "api --paginate repos/%s/pulls/52/files?per_page=100" % R: {"out": json.dumps(files)},
             "api --paginate repos/%s/pulls/52/reviews?per_page=100" % R: {"out": json.dumps(reviews)}}
        for branch in ("feature-x", "main"):  # a branch selector, and the current branch when there is none
            t["api repos/%s/pulls?head=hoasen-demo:%s&state=open" % (R, branch)] = {"out": json.dumps([{"number": 52}])}
        self.gh(t)


class Scope(HookCase):
    """Commands that do not name git, gh, curl, wget or a web cmdlet are not this hook's business: they pass and start no git."""

    def setUp(self):
        super().setUp()
        real = shutil.which("git")
        self.git_log = os.path.join(self.tmp, "git-log.txt")
        with open(os.path.join(self.bin, "git"), "w") as f:
            f.write("#!/bin/sh\necho \"$*\" >> '%s'\nexec '%s' \"$@\"\n" % (self.git_log, real))
        os.chmod(os.path.join(self.bin, "git"), 0o755)

    def test_ordinary_work_passes_without_running_git(self):
        self.write(".env", "TOKEN=ghp_" + "a" * 36 + "\n")
        for cmd in ("npm install", "npm run build", "npm test", "python3 report.py", "python3 scripts/build_highlight.py",
                    "ls -la", "cat .env", "node scripts/x.js", "rm -rf dist", "cp a b && mv b c", "echo $HOME",
                    "bash deploy.sh", "make", "pytest -q", "cat .github/workflows/ci.yml", "echo digit > x.txt",
                    "eval \"$(conda shell.bash hook)\"", "sed -i s/a/b/ notes.md", "pip install -r requirements.txt"):
            self.allowed(cmd)
        # a marked repo: the hook reads every call (IT's setup is guarded from any command), so it only asks git for the root
        with open(self.git_log) as f:
            self.assertEqual({line.split(None, 2)[2].strip() for line in f}, {"rev-parse --show-toplevel"})
        self.assertEqual(self.gh_calls(), [])
        os.remove(self.git_log)
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        for cmd in ("npm install", "rm -rf dist", "cp a b && mv b c", "bash deploy.sh", "sed -i s/a/b/ notes.md"):
            self.allowed(cmd)
        self.assertFalse(os.path.exists(self.git_log), open(self.git_log).read() if os.path.exists(self.git_log) else "")

    def test_other_tools_pass(self):
        self.pr(dangerous=True)
        for tool in ("Edit", "Write", "Read", "PowerShell", "mcp__github__merge_pull_request"):
            self.allowed("gh pr merge 52 --match-head-commit " + H, tool=tool)
        self.assertEqual(self.gh_calls(), [])

    def test_the_real_edit_and_write_inputs_pass(self):
        for name in ("edit.json", "write.json"):
            d = support.fixture_json("hook", name)
            d["cwd"] = self.repo
            hook.Guard().decide(d)


class MergeVerdicts(HookCase):
    def test_a_normal_pr_merges(self):
        self.pr()
        self.allowed("gh pr merge 52 --squash --delete-branch --match-head-commit " + H)

    def test_a_dangerous_pr_without_it_approval_is_blocked_and_names_it(self):
        self.pr(dangerous=True)
        msg = self.blocked("gh pr merge 52 --squash --match-head-commit " + H, says="PR #52")
        self.assertIn(".claude/settings.json", msg)
        self.assertIn("@it-reviewer-1", msg)
        self.assertNotIn("@hoasen-demo/it", msg)

    def test_a_dangerous_pr_with_it_approval_on_the_head_merges(self):
        self.pr(dangerous=True, approved=True)
        self.allowed("gh pr merge 52 --squash --match-head-commit " + H)

    def test_an_approval_by_a_team_entry_name_does_not_count(self):
        support.git(self.repo, "rm", "-q", ".vibemaestro/it-support.json")
        support.git(self.repo, "commit", "-qm", "rm")
        self.install(it_reviewers=["hoasen-demo/it"])
        self.pr(dangerous=True, approved=True, reviewer="hoasen-demo/it")
        self.blocked("gh pr merge 52 --match-head-commit " + H, says="PR #52")

    def test_approval_on_an_older_head_does_not_count(self):
        self.pr(dangerous=True, approved=True, head="a" * 40)
        self.blocked("gh pr merge 52 --match-head-commit " + "a" * 40, says="PR #52")

    def test_extra_dangerous_and_sdlc_deny_globs_are_dangerous(self):
        self.pr(path="agent-config/tools/send.py")
        self.blocked("gh pr merge 52 --match-head-commit " + H, says="agent-config/tools/send.py")
        self.write(".vibemaestro/sdlc.json", json.dumps({"merge": {"deny_globs": ["reports/**"]}}))
        self.pr(path="reports/weekly/run.py")
        self.blocked("gh pr merge 52 --match-head-commit " + H, says="reports/weekly/run.py")

    def test_an_unreadable_sdlc_json_blocks_the_merge(self):
        self.write(".vibemaestro/sdlc.json", "{not json")
        self.pr()
        self.blocked("gh pr merge 52 --match-head-commit " + H, says="không kiểm được")
        self.allowed("git status")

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
                    "cat x | " + m, "! " + m, "pwsh -Command 'gh pr merge 52 --match-head-commit %s'" % H):
            self.blocked(cmd, says="PR #52")

    def test_a_gh_error_blocks_the_merge(self):
        self.gh({})
        self.blocked("gh pr merge 52 --match-head-commit " + H, says="không kiểm được")


class Indirection(HookCase):
    UNCLEAR = "lệnh không rõ ràng"

    def test_forms_naming_git_or_gh_that_the_parser_cannot_read_exactly_are_blocked(self):
        for cmd in ("g=gh; $g pr merge 52", "gh pr merge $N", "eval \"gh pr merge 52\"", "curl -s x | bash",
                    "$(echo gh) pr merge 52", "`echo gh` pr merge 52", "echo $(gh pr merge 52)",
                    "sh -c 'gh pr merge \"$1\"' _ 52", "xargs gh pr merge < prs.txt",
                    "find . -name x -exec gh pr merge {} \\;", "gh alias set m 'pr merge'", "gh m 52", "gh extension exec x",
                    "gh auth token", "git credential fill", "git -c alias.p=push p origin main", "git p origin main",
                    "GIT_CONFIG_COUNT=1 git push",
                    "export GH_REPO=x", "git --git-dir=/tmp/x push", "git clone -u 'gh pr merge 1' x y",
                    "git rebase -x 'gh pr merge 1' main", "sudo gh pr merge 52", "cat <<EOF | sh\ngh pr merge 52\nEOF",
                    "python3 -c \"import subprocess; subprocess.run(['gh','pr','merge','52'])\"",
                    "node -e \"require('child_process').execSync('gh pr merge 52')\"", "cmd /c gh pr merge 52",
                    "iex 'gh pr merge 52'", "gh pr view 'unclosed", "gh pr merge 5\\\n2",
                    "py -3 -c \"import os; os.system('gh')\"", "bash m.sh && git status"):
            self.blocked(cmd, says=self.UNCLEAR)

    def test_known_limit_forms_that_never_name_git_or_gh_pass(self):
        """Forms the hook cannot read and that name no git/gh pass, even in a marked repo: blocking every unclear command would
        stop ordinary work. A script file it can read is read there (bash m.sh)."""
        with open(os.path.join(self.repo, "m.sh"), "w") as f:
            f.write("gh pr merge 52 --match-head-commit %s\n" % H)
        for cmd in ("$g pr merge 52", "${G} pr merge", "source ./m.sh", "g{h,} pr merge 52",
                    "echo Z2ggcHIgbWVyZ2U= | base64 -d | sh", "python3 m.py"):
            self.allowed(cmd)
        self.pr(dangerous=True)
        self.blocked("bash m.sh", says="chạm vùng cần IT duyệt")

    def test_the_default_heredoc_commit_is_unclear_and_points_to_it_support(self):
        msg = self.blocked("git commit -m \"$(cat <<'EOF'\nThêm báo cáo\nEOF\n)\"", says=self.UNCLEAR)
        self.assertIn("nhờ it-support lưu việc", msg)

    def test_plain_commits_pass(self):
        self.write("notes.md")
        support.git(self.repo, "add", "notes.md")
        self.write("msg.txt", "Thêm ghi chú\n")
        self.allowed("git commit -m \"Thêm ghi chú tuần\"")
        self.allowed("git commit -F msg.txt")

    def test_a_script_file_named_with_git_is_read_and_its_commands_checked(self):
        self.pr(dangerous=True)
        with open(os.path.join(self.repo, "m.sh"), "w") as f:
            f.write("echo start\ngh pr merge 52 --match-head-commit %s\n" % H)
        self.blocked("bash m.sh && git status", says="PR #52")

    def test_ordinary_git_commands_pass(self):
        for cmd in ("git status", "git add -A && git commit -m \"Thêm báo cáo tuần\"", "git log --oneline -5", "gh pr view 52",
                    "gh pr list --state open", "gh pr create --title x --body y", "gh pr checks 52", "gh api repos/x/y/pulls/52",
                    "gh api graphql -f query='query { viewer { login } }'", "git diff origin/main...HEAD", "git fetch origin",
                    "git merge origin/main", "git switch -c work/x origin/main", "cd docs; git status",
                    "git config user.email a@example.invalid", "curl -s https://example.org/data.csv -o data.csv",
                    "wget https://example.org/a.zip"):
            self.allowed(cmd)


class GithubWrites(HookCase):
    def test_api_and_web_writes_are_blocked(self):
        for cmd in ("gh api -X PUT repos/%s/pulls/52/merge" % R, "gh api --method=PATCH repos/%s/git/refs/heads/main" % R,
                    "gh api repos/%s/pulls/52/merge -f merge_method=squash" % R, "gh api repos/%s/merges -F base=main" % R,
                    "gh api repos/%s/contents/x --input body.json" % R,
                    "gh api graphql -f query='mutation { mergePullRequest(input:{}) { clientMutationId } }'",
                    "gh api graphql -F query=@q.graphql", "gh api -XPUT repos/x/y/pulls/1/merge",
                    "curl -X PUT -H 'Authorization: token x' https://api.github.com/repos/%s/pulls/52/merge" % R,
                    "wget --method=PUT https://api.github.com/x", "curl -K cfg.txt",
                    "Invoke-RestMethod -Method Put https://api.github.com/x"):
            self.blocked(cmd)


class Pushes(HookCase):
    def setUp(self):
        super().setUp()
        support.git(self.repo, "switch", "-q", "-c", "feature")

    def test_push_to_main_in_every_spelling_is_blocked(self):
        for cmd in ("git push origin main", "git push origin HEAD:main", "git push origin HEAD:refs/heads/main",
                    "git push origin feature:main", "git push origin MAIN", "git push origin master",
                    "git push https://github.com/%s.git HEAD:main" % R, "git -C %s push origin main" % self.repo,
                    "git push origin :feature", "git push origin 'refs/heads/*:refs/heads/*'", "git push --all origin",
                    "git push --mirror origin", "git push --tags origin feature", "git push --follow-tags origin feature",
                    "git push --delete origin feature", "git push -d origin feature", "git push --prune origin",
                    "git push --repo=origin", "git push -o ci.skip origin feature", "git push --receive-pack=x origin feature",
                    "git push origin feature:heads/main", "git push origin feature:refs/tags/v1", "git push origin feature:tags/v1",
                    "git push origin HEAD",
                    "git push origin @", "cd %s && git push origin main" % self.repo):
            self.blocked(cmd, cwd=self.tmp if cmd.startswith("cd ") else None)

    def test_force_in_every_spelling_is_blocked(self):
        for cmd in ("git push --force origin feature", "git push -f origin feature", "git push origin +feature",
                    "git push --force-with-lease origin feature", "git push --force-if-includes origin feature",
                    "git push -uf origin feature"):
            self.blocked(cmd)

    def test_a_push_must_name_its_target_branch(self):
        for cmd in ("git push", "git push origin", "git push -u origin"):
            self.blocked(cmd, says="viết rõ nhánh đích")

    def test_pushing_the_work_branch_passes(self):
        for cmd in ("git push origin feature", "git push -u origin feature", "git push -u origin HEAD:refs/heads/feature",
                    "git push origin feature:feature", "git push -u origin \"work/2026-12-12-1430-bao-cao\"",
                    "git push origin feature:fix/main"):
            self.allowed(cmd)

    def test_git_config_never_makes_a_push_pass(self):
        support.git(self.repo, "config", "push.default", "matching")
        self.allowed("git push origin feature")  # an explicit refspec ignores push.default
        support.git(self.repo, "config", "remote.origin.push", "feature:main")
        self.blocked("git push origin feature", says="remote origin")
        support.git(self.repo, "config", "--unset", "remote.origin.push")
        support.git(self.repo, "config", "remote.origin.mirror", "true")
        self.blocked("git push origin feature", says="remote origin")

    def test_the_n1_chains_are_blocked(self):
        """Plain git commands that used to set up a push to main past the guard."""
        self.allowed("git branch -f main feature")  # moves a local branch only
        self.blocked("git remote add --mirror=push m https://github.com/%s.git" % R, says="mirror")
        self.blocked("git remote add --mirror m https://github.com/%s.git" % R, says="mirror")
        support.git(self.repo, "remote", "add", "--mirror=push", "m", self.origin)
        self.blocked("git push m", says="viết rõ nhánh đích")
        self.blocked("git push m feature", says="remote m")
        self.blocked("git config --show-scope remote.origin.push feature:main", says="chỉ được đổi các cài đặt Git")
        self.blocked("echo '[remote \"origin\"] push = feature:main' >> .git/config", says=".git")
        with self.assertRaises(hook.Block):
            hook.Guard().decide(dict(payload("x", self.repo), tool_name="Write",
                                     tool_input={"file_path": os.path.join(self.repo, ".git", "config"), "content": "x"}))

    def test_a_marked_repo_without_default_branch_does_not_push(self):
        self.write(".vibemaestro/it-support.json", json.dumps(dict(support.marker(), default_branch=None)))
        self.blocked("git push origin feature", says="thiếu default_branch")

    def test_the_markers_default_branch_is_protected(self):
        self.write(".vibemaestro/it-support.json", json.dumps(support.marker(default_branch="develop")))
        self.blocked("git push origin feature:develop", says="develop")
        self.blocked("git push origin feature:main", says="main")
        self.allowed("git push origin feature")


class GitConfig(HookCase):
    def test_reads_and_allowlisted_writes_pass(self):
        for cmd in ("git config user.name \"Nguyễn An\"", "git config --global user.email an@example.invalid",
                    "git config --local pull.rebase false", "git config set core.autocrlf true", "git config user.email",
                    "git config --get remote.origin.url", "git config --list", "git config --show-scope --get user.name",
                    "git config get user.name", "git config --get-regexp ^remote"):
            self.allowed(cmd)

    def test_other_writes_are_blocked(self):
        for cmd in ("git config --show-scope remote.origin.push feature:main", "git config remote.origin.push feature:main",
                    "git config alias.p push", "git config --global core.sshCommand x", "git config core.hooksPath /tmp/h",
                    "git config -f x user.name a", "git config --add user.name x",
                    "git config --unset user.name", "git config set remote.origin.mirror true", "git config user.name a b",
                    "git config --replace-all user.name x", "git config --system user.name x", "git config -e",
                    "git config --get-regexp x --add user.name y", "git config user.name --add"):
            self.blocked(cmd, says="chỉ được đổi các cài đặt Git")
        self.blocked("git config --file .git/config user.name x", says=".git")

    def test_unmarked_repos_are_left_alone(self):
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        self.allowed("git config alias.p push")


class GitDirWrites(HookCase):
    def test_shell_writes_into_git_are_blocked_in_any_spelling(self):
        os.symlink(os.path.join(self.repo, ".git"), os.path.join(self.repo, "link"))
        for cmd in ("echo x >> .git/config", "cp x .git/config", "sed -i s/a/b/ .git/config", "tee .GIT/config < x",
                    "cp x .git./config", "cp x GIT~1/config", "cd .git && rm config", "cp x .gi?/config && git status",
                    "cp x link/config && git status",
                    "dd if=x of=.git/config", "D=.git; cp x $D/config", "D=.gi?; cp x $D/config && git status", "rm -rf %s/.git/hooks" % self.repo,
                    "mv x ./sub/../.git/info/exclude", "printf x > .git/hooks/pre-push && git status"):
            self.blocked(cmd, says=".git")

    def test_forms_that_never_name_git_are_read_in_a_marked_repo_only(self):
        """The hook is the only guard of a marked repo, so it reads every call there; elsewhere only commands naming git/gh."""
        os.symlink(os.path.join(self.repo, ".git"), os.path.join(self.repo, "link"))
        for cmd in ("cp x .gi?/config", "cp x link/config"):
            self.blocked(cmd, says=".git")
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        for cmd in ("cp x .gi?/config", "cp x link/config"):
            self.allowed(cmd)

    def test_reads_and_git_itself_pass(self):
        for cmd in ("cat .git/config", "ls .git", "grep url .git/config", "git status", "cat .gitignore && git status",
                    "cp x .github/x.yml && git status", "echo x >> .gitignore && git add .gitignore"):
            self.allowed(cmd)

    def test_the_agents_scratch_folder_is_allowed_and_nothing_else(self):
        for cmd in ("mkdir -p .git/sapp-it-support", "git status --porcelain=v1 -z > .git/sapp-it-support/status",
                    "gh pr checks 52 --json name,bucket > .git/worktrees/w1/sapp-it-support/c.json 2>&1"):
            self.allowed(cmd, agent="it-support")
        for cmd in ("mkdir -p .git/hooks", "git status > .git/config", "git status > .git/sapp-it-support/../config",
                    "ln -s ../config .git/sapp-it-support/x"):
            self.blocked(cmd, agent="it-support")
        os.makedirs(os.path.join(self.repo, ".git", "sapp-it-support"))
        os.symlink(os.path.join(self.repo, ".git", "config"), os.path.join(self.repo, ".git", "sapp-it-support", "x"))
        self.blocked("git status > .git/sapp-it-support/x", agent="it-support", says=".git")

    def test_edit_and_write_tools_into_git_are_blocked(self):
        for tool, ti in (("Write", {"file_path": os.path.join(self.repo, ".git", "config"), "content": "x"}),
                         ("Edit", {"file_path": os.path.join(self.repo, ".GIT", "hooks", "pre-commit"), "old_string": "a",
                                   "new_string": "b"}),
                         ("MultiEdit", {"file_path": os.path.join(self.repo, ".git.", "config"), "edits": []}),
                         ("NotebookEdit", {"notebook_path": ".git/x.ipynb", "new_source": "x"})):
            with self.assertRaises(hook.Block, msg=tool):
                hook.Guard().decide(dict(payload("x", self.repo), tool_name=tool, tool_input=ti))
        for p in ("README.md", ".gitignore", ".github/workflows/ci.yml"):
            hook.Guard().decide(dict(payload("x", self.repo), tool_name="Write",
                                     tool_input={"file_path": os.path.join(self.repo, p), "content": "x"}))

    def test_unmarked_repos_are_left_alone(self):
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        self.allowed("echo x >> .git/info/exclude")
        hook.Guard().decide(dict(payload("x", self.repo), tool_name="Write",
                                 tool_input={"file_path": os.path.join(self.repo, ".git", "config"), "content": "x"}))


class Unmarked(HookCase):
    """No marker: (b) is off, only (a) runs. The same commands HookCase blocks in a marked repo pass here."""
    MARKED = False

    def test_merge_push_and_api_writes_pass(self):
        self.pr(dangerous=True)
        for cmd in ("gh pr merge 52 --match-head-commit " + H, "gh pr merge 52 --admin", "git push origin main",
                    "git push --force origin main", "gh api -X PUT repos/%s/pulls/52/merge" % R, "eval \"gh pr merge 52\"",
                    "git commit -m \"$(cat <<'EOF'\nThêm báo cáo\nEOF\n)\"", "curl -X PUT https://api.github.com/x"):
            self.allowed(cmd)
        self.assertEqual(self.gh_calls(), [])

    def test_a_cd_into_a_marked_repo_turns_b_on(self):
        other = os.path.join(self.tmp, "other")
        subprocess.run(["git", "clone", "-q", self.origin, other], check=True, capture_output=True)
        os.makedirs(os.path.join(other, ".vibemaestro"))
        with open(os.path.join(other, ".vibemaestro", "it-support.json"), "w") as f:
            json.dump(support.marker(), f)
        self.blocked("cd %s && git push origin main" % other, says="nhánh chính")
        self.blocked("git -C %s push origin main" % other, says="nhánh chính")


class Markers(HookCase):
    MARKED = False

    def test_a_broken_marker_still_turns_b_on_with_safe_defaults(self):
        for raw in ("{not json", "[]", json.dumps({"schema": 2, "it_reviewers": ["it-reviewer-1"]}),
                    json.dumps({"schema": 1, "it_reviewers": "it-reviewer-1", "language": "fr"})):
            os.makedirs(os.path.join(self.repo, ".vibemaestro"), exist_ok=True)
            with open(os.path.join(self.repo, ".vibemaestro", "it-support.json"), "w") as f:
                f.write(raw)
            self.blocked("git push origin main", says="thiếu default_branch")
            self.pr(dangerous=True, approved=True)
            msg = self.blocked("gh pr merge 52 --match-head-commit " + H, says="chưa có người duyệt IT bấm Approve")
            self.assertNotIn("@it-reviewer-1", msg)  # no reviewer counts

    def test_an_english_marker_blocks_in_english(self):
        self.install(language="en")
        self.blocked("git push origin main", says="no direct push to the main branch")


class Secrets(HookCase):
    """(a) in a repo without the marker: the hook runs real git on a real repo."""
    MARKED = False
    TOKENS = ("ghp_" + "A1b2" * 9, "github_pat_" + "x" * 50, "sk-" + "Ab3" * 10, "sk-proj-" + "Q1" * 15,
              "AKIA" + "ABCDEFGHIJKLMNOP", "xoxb-" + "1234567890-abc", "-----BEGIN RSA PRIVATE KEY-----")

    def test_staging_a_secret_named_file_is_blocked_in_every_spelling(self):
        self.write(".env", "DB=1\n")
        git = shutil.which("git")
        for cmd in ("git add .env", "git add .", "git add -A", "git add --all", "git stage .", "g'i't add .",
                    git + " add .", "env X=1 git add .", "bash -c \"git add .\"", "git -C %s add ." % self.repo,
                    "ls && git add . && git commit -m x", "cd sub; git add ..".replace("sub", self.repo)):
            self.blocked(cmd, says=".env")

    def test_secret_names(self):
        for name in (".ENV", ".env.production", "keys/id_rsa", "deploy.pem", "certs/server.key", "credentials.json",
                     "service-account-prod.json", "thư mục/.env.local"):
            p = self.write(name)
            self.blocked("git add -A", says=name)
            os.remove(p)
        for name in (".env.example", ".env.sample", ".env.template", "environment.md", "keyboard.txt"):
            self.write(name)
        self.allowed("git add -A")

    def test_secret_contents(self):
        for tok in self.TOKENS:
            p = self.write("báo cáo tuần.md", "ghi chú\n" + tok + "\n")
            self.blocked("git add \"báo cáo tuần.md\"", says="báo cáo tuần.md")
            os.remove(p)
        self.write("notes.md", "task-1234567890123456789012345 sk-short ghp_short AKIA123 sk-learn-compatible-pipeline-wrapper\n")
        self.allowed("git add notes.md")

    def test_a_big_file_is_blocked(self):
        p = os.path.join(self.repo, "video.mp4")
        with open(p, "wb") as f:
            f.truncate(51 * 1024 * 1024)
        self.blocked("git add video.mp4", says="50 MB")
        with open(p, "wb") as f:
            f.truncate(49 * 1024 * 1024)
        self.allowed("git add video.mp4")

    def test_only_what_the_command_stages_counts(self):
        self.write(".env", "X=1\n")
        self.write("report.md")
        self.allowed("git add report.md")
        self.write(".gitignore", ".env\n")
        self.allowed("git add .")
        self.blocked("git add -f .env", says=".env")

    def test_commit_checks_the_staged_files(self):
        self.write("keys/id_ed25519")
        support.git(self.repo, "add", "-f", "keys/id_ed25519")
        self.blocked("git commit -m \"Thêm khoá\"", says="id_ed25519")

    def test_commit_all_checks_tracked_changes(self):
        self.write("config.txt", "ok\n")
        support.git(self.repo, "add", "config.txt")
        support.git(self.repo, "commit", "-qm", "c")
        self.write("config.txt", "token " + self.TOKENS[0] + "\n")
        self.allowed("git commit -m x")
        for cmd in ("git commit -am x", "git commit -a -m x", "git commit --all -m x", "git commit -m x config.txt",
                    "git commit -m x -- config.txt", "git commit -i -m x config.txt"):
            self.blocked(cmd, says="config.txt")

    def test_an_unreadable_commit_command_checks_every_file_a_commit_could_take(self):
        heredoc = "git commit -m \"$(cat <<'EOF'\nThêm báo cáo\nEOF\n)\""
        self.write("report.md")
        support.git(self.repo, "add", "report.md")
        self.allowed(heredoc)
        self.write(".env", "X=1\n")
        self.blocked(heredoc, says=".env")
        self.blocked("eval \"git add .\"", says=".env")

    def test_the_marked_repo_also_checks_secrets(self):
        self.install()
        self.write("x/.env")
        self.blocked("git add x", says="x/.env")


class AgentRules(HookCase):
    MARKED = False
    NAMES = ("sapp-it-support:it-support", "it-support")

    def test_the_agent_runs_git_gh_the_helper_and_reads(self):
        helper = "sh %s helper.py info --root %s" % (PY_SH, self.repo)
        for name in self.NAMES:
            for cmd in ("git status --porcelain=v1 -z --untracked-files=all > .git/sapp-it-support/s", "gh pr view 52", helper,
                        "python3 -I %s info --root ." % HELPER, "mkdir -p .git/sapp-it-support", "cd %s" % self.repo,
                        "claude --version", "ls ~/.claude/plugins/cache/sapp/sapp-it-support/*/scripts/py.sh",
                        "git push -u origin work/x",
                        "gh pr checks work/x --json name,bucket > .git/sapp-it-support/c.json 2>&1"):
                self.allowed(cmd, agent=name)

    def test_anything_else_is_blocked_for_the_agent(self):
        for name in self.NAMES:
            for cmd in ("rm -rf x", "npm test", "python3 x.py", "sh other.sh", "curl https://example.org",
                        "sh %s hook.py" % PY_SH, "git status; rm -rf x", "claude -p hi", "$(echo git) status"):
                self.blocked(cmd, agent=name)

    def test_b_applies_to_the_agent_in_an_unmarked_repo(self):
        support.git(self.repo, "switch", "-q", "-c", "feature")
        self.blocked("git push origin main", agent="it-support", says="nhánh chính")
        self.blocked("git push --force origin feature", agent="it-support")
        self.blocked("gh api -X POST repos/x/y/issues", agent="it-support")
        self.pr(dangerous=True)
        self.blocked("gh pr merge 52 --match-head-commit " + H, agent="it-support", says="không bao giờ merge")

    def test_the_agent_never_merges_a_dangerous_pr_even_when_it_approved(self):
        self.install()
        self.pr(dangerous=True, approved=True)
        self.allowed("gh pr merge 52 --match-head-commit " + H)  # the main session may, IT approved
        self.blocked("gh pr merge 52 --match-head-commit " + H, agent="sapp-it-support:it-support", says="không bao giờ merge")
        self.pr()
        self.allowed("gh pr merge 52 --squash --delete-branch --match-head-commit " + H, agent="sapp-it-support:it-support")

    def test_other_agents_are_not_held_to_the_list(self):
        for name in ("writer", "probe-agent", "other:it-support"):
            self.allowed("rm -rf x", agent=name)
            self.allowed("git push origin main", agent=name)


class FailOpen(HookCase):
    def cli(self, stdin):
        return subprocess.run([sys.executable, "-I", os.path.join(support.SCRIPTS, "hook.py")], input=stdin,
                              capture_output=True)

    def test_the_real_inputs_pass(self):
        for name in ("bash.json", "bash-agent.json", "edit.json", "write.json"):
            d = support.fixture_json("hook", name)
            d["cwd"] = self.repo
            p = self.cli(json.dumps(d).encode())
            self.assertEqual(p.returncode, 0, (name, p.stderr.decode()))

    def test_bad_input_passes(self):
        d = payload("git push origin main", self.repo)
        bad = [b"", b"not json", b"[]", b"null", b"\xff\xfe", json.dumps({"tool_name": "Bash"}).encode(),
               json.dumps(dict(d, tool_input={"command": 5})).encode(), json.dumps(dict(d, tool_input="git push")).encode(),
               json.dumps(dict(d, tool_name=None)).encode(), json.dumps(dict(d, cwd="relative/dir")).encode(),
               json.dumps(dict(d, cwd=os.path.join(self.tmp, "gone"))).encode(),
               json.dumps(dict(d, agent_type=["it-support"])).encode()]
        for b in bad:
            p = self.cli(b)
            self.assertEqual((p.returncode, p.stderr), (0, b""), b)

    def test_a_crash_inside_the_hook_passes(self):
        g = hook.Guard()
        g.shell = None  # any internal error
        with self.assertRaises(TypeError):
            g.decide(payload("git push origin main", self.repo))
        code = ("import sys, hook; hook.Guard.shell = None; "
                "sys.stdin = open(sys.argv[1]); sys.exit(hook.main())")
        p_in = os.path.join(self.tmp, "in.json")
        with open(p_in, "w") as f:
            json.dump(payload("git push origin main", self.repo), f)
        p = subprocess.run([sys.executable, "-c", code.replace("open(sys.argv[1])", "open(sys.argv[1], 'rb')"), p_in],
                           cwd=support.SCRIPTS, capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr.decode())

    def test_a_block_exits_3_with_the_reason(self):
        p = self.cli(json.dumps(payload("git push origin main", self.repo)).encode())
        self.assertEqual(p.returncode, 3)
        self.assertIn("Bị rào của IT chặn: không đẩy thẳng lên nhánh chính", p.stderr.decode())


class Launcher(HookCase):
    MARKED = False

    def sh(self, path_dirs, *args, stdin=b""):
        env = dict(os.environ, PATH=os.pathsep.join(path_dirs))
        return subprocess.run(["/bin/sh", PY_SH] + list(args), input=stdin, capture_output=True, env=env)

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
        for t in ("git", "dirname", "cat", "tr", "grep", "sed"):
            src = shutil.which(t)
            if not os.path.exists(os.path.join(d, t)):
                os.symlink(src, os.path.join(d, t))
        return d

    def real_python(self):
        return os.path.dirname(sys.executable)

    def secret_stdin(self):
        self.write(".env")
        return json.dumps(payload("git add .env", self.repo)).encode()

    def test_a_block_comes_through_as_exit_2(self):
        p = self.sh([self.real_python(), self.tools()], "hook.py", stdin=self.secret_stdin())
        self.assertEqual(p.returncode, 2, p.stderr.decode())
        self.assertIn(".env", p.stderr.decode())

    def test_no_python_at_all_passes(self):
        p = self.sh([self.tools()], "hook.py", stdin=self.secret_stdin())
        self.assertEqual((p.returncode, p.stderr), (0, b""))

    def test_a_command_without_git_words_starts_no_python(self):
        log = os.path.join(self.tmp, "py-log")
        spy = self.fake("python3", "echo \"$*\" >> '%s'; exec '%s' \"$@\"" % (log, sys.executable))
        for cmd in ("npm test", "ls -la", "python3 report.py", "echo \"done\" > level.txt"):
            for indent in (None, 1):
                p = self.sh([spy, self.tools()], "hook.py", stdin=json.dumps(payload(cmd, self.repo), indent=indent).encode())
                self.assertEqual(p.returncode, 0)
        self.assertFalse(os.path.exists(log))
        self.write(".env")
        for cmd in ("git add .env", "g\"i\"t add .env", "g\\it add .env"):
            for indent in (None, 1):
                d = json.dumps(payload(cmd, self.repo), indent=indent).encode()
                self.assertEqual(self.sh([spy, self.tools()], "hook.py", stdin=d).returncode, 2, cmd)
        self.assertTrue(os.path.exists(log))

    def test_an_edit_into_git_reaches_the_hook_and_others_start_no_python(self):
        self.install()
        log = os.path.join(self.tmp, "py-log")
        spy = self.fake("python3", "echo \"$*\" >> '%s'; exec '%s' \"$@\"" % (log, sys.executable))
        for p, rc in (("README.md", 0), ("notes/tuần 1.md", 0), (".git/config", 2), (".GIT/hooks/pre-push", 2),
                      (".claude/x.json", 2), (".vibemaestro/it-support.json", 2)):
            d = dict(payload("x", self.repo), tool_name="Write", tool_input={"file_path": os.path.join(self.repo, p),
                                                                            "content": "x"})
            self.assertEqual(self.sh([spy, self.tools()], "hook.py", stdin=json.dumps(d).encode()).returncode, rc, p)
        self.assertTrue(os.path.exists(log))  # a marked repo: every call reaches hook.py
        os.remove(log)
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        os.makedirs(os.path.join(self.repo, "notes"), exist_ok=True)
        d = dict(payload("x", os.path.join(self.repo, "notes")), tool_name="Write",
                 tool_input={"file_path": os.path.join(self.repo, "notes", "tuần 1.md"), "content": "x"})
        self.assertEqual(self.sh([spy, self.tools()], "hook.py", stdin=json.dumps(d).encode()).returncode, 0)
        self.assertFalse(os.path.exists(log))  # elsewhere an edit naming no git starts no Python

    def test_a_missing_filter_tool_still_runs_the_hook(self):
        d = os.path.join(self.tmp, "no-sed")
        os.makedirs(d)
        for t in ("git", "dirname", "cat", "tr", "grep"):
            os.symlink(shutil.which(t), os.path.join(d, t))
        p = self.sh([self.real_python(), d], "hook.py", stdin=self.secret_stdin())
        self.assertEqual(p.returncode, 2, p.stderr.decode())

    def test_a_store_stub_python3_is_skipped_for_py_dash_3(self):
        stub = self.fake("python3", 'echo "Python was not found; run without arguments to install from the Microsoft Store"; '
                                    "exit 9009")
        py = self.fake("py", 'if [ "$1" = -3 ]; then shift; fi; exec %s "$@"' % sys.executable)
        p = self.sh([stub, py, self.tools()], "hook.py", stdin=self.secret_stdin())
        self.assertEqual(p.returncode, 2, p.stderr.decode())

    def test_a_python_older_than_3_9_is_skipped(self):
        old = self.fake("python3", 'case "$*" in *version_info*) exit 1;; esac; exit 2')
        p = self.sh([old, self.tools()], "hook.py", stdin=self.secret_stdin())
        self.assertEqual(p.returncode, 0)

    def test_a_hook_that_crashes_passes(self):
        crash = self.fake("python3", 'case "$*" in *version_info*) exit 0;; esac; exit 1')
        p = self.sh([crash, self.tools()], "hook.py", stdin=self.secret_stdin())
        self.assertEqual(p.returncode, 0)

    def test_q7_a_missing_hook_script_does_not_block(self):
        d = os.path.join(self.tmp, "plugin-copy")
        os.makedirs(d)
        shutil.copy(PY_SH, d)
        env = dict(os.environ, PATH=os.pathsep.join([self.real_python(), self.tools()]))
        p = subprocess.run(["/bin/sh", os.path.join(d, "py.sh"), "hook.py"], input=self.secret_stdin(), capture_output=True,
                           env=env)
        self.assertEqual(p.returncode, 0, p.stderr.decode())

    def test_the_helper_without_python_says_so(self):
        p = self.sh([self.tools()], "helper.py", "info", "--root", self.repo)
        self.assertEqual(p.returncode, 2)
        self.assertIn("Python 3.9", p.stderr.decode())

    def test_an_unknown_script_name_is_refused(self):
        self.assertEqual(self.sh([self.real_python(), self.tools()], "flag_push.py").returncode, 64)
        self.assertEqual(self.sh([self.real_python(), self.tools()], "../x.py").returncode, 64)


class RoundOne(HookCase):
    """Round-1 review findings Q1-Q9, each red at 66972442 and green after the fix."""
    MARKED = False
    TOKEN = "ghp_" + "A1b2" * 9

    def ignored_env(self):
        self.write(".gitignore", ".env\n")
        self.write(".env", "GH=" + self.TOKEN + "\n")

    def test_q1_shell_keywords_do_not_hide_git(self):
        self.ignored_env()
        for cmd in ("if true; then git add -f .env && git commit -m x; fi", "while true; do git add -f .env; done",
                    "until false; do git add -f .env; done", "if ! git add -f .env; then echo x; fi",
                    "for x in 1; do git add -f .env; done", "case a in a) git add -f .env;; esac", "{ git add -f .env; }"):
            self.blocked(cmd, says=".env")
        self.install()
        support.git(self.repo, "switch", "-q", "-c", "feat")
        for cmd in ("if true; then git push origin feat:main; fi", "for x in 1; do git push origin feat:main; done",
                    "coproc git push origin feat:main"):
            self.blocked(cmd, says="nhánh chính")
        self.pr()
        self.blocked("if true; then gh pr merge 52 --admin; fi", says="--admin")

    def test_q2_unreadable_adds_that_force_see_ignored_files(self):
        self.ignored_env()
        for cmd in ("git add -f .env{,} && git commit -m x", "f=.env; git add -f $f && git commit -m x",
                    "echo .env | xargs git add -f && git commit -m x", "echo .env | xargs -n 1 git add -f",
                    "echo .env | xargs -I {} git add -f {}",
                    "printf '.env' | git add -f --pathspec-from-file=- && git commit -m x",
                    "git update-index --add .env", "find . -name .env -exec git add -f {} +"):
            self.blocked(cmd, says=".env")
        self.allowed("git commit -m \"$(cat <<'EOF'\nThêm báo cáo\nEOF\n)\"")  # a correctly ignored .env is fine

    def test_q3_the_agent_cannot_write_git_config_files(self):
        """A line in any Git config runs a program on the next git command, so the agent never writes one (review round 1, D2);
        the person's own sessions are not judged outside the repo (owner, 15/12/2026)."""
        home = os.path.join(self.tmp, "home")
        os.makedirs(os.path.join(home, ".config", "git"))
        other = os.path.join(self.tmp, "other")
        support.git(self.tmp, "init", "-q", other)
        for cmd in ("printf '[core]\\n\\tfsmonitor = touch PWNED\\n' >> .git/config", "echo x > .git/hooks/pre-commit",
                    "printf x >> %s/.gitconfig && git status" % home, "echo x > %s/.config/git/config" % home,
                    "printf x > %s/.git/config" % other):
            self.blocked(cmd, agent="it-support")
        for cmd in ("printf x >> %s/.gitconfig && git status" % home, "printf x > %s/.git/config && git status" % other):
            self.allowed(cmd)
        with self.assertRaises(hook.Block):
            hook.Guard().decide(dict(payload("x", self.repo, agent="it-support"), tool_name="Write",
                                     tool_input={"file_path": os.path.join(home, ".gitconfig"), "content": "x"}))

    def test_q5_a_big_dataset_does_not_block_an_unrelated_unclear_command(self):
        with open(os.path.join(self.repo, "dataset.csv"), "wb") as f:
            f.truncate(60 * 1024 * 1024)
        self.allowed("echo \"$(date) remember: git add only the report\" >> notes.md")
        self.blocked("git add dataset.csv", says="50 MB")  # a readable add still checks the size

    def test_q6_a_token_written_in_the_same_command_is_seen(self):
        self.blocked("echo %s > notes.txt && git add notes.txt && git commit -m x" % self.TOKEN, says="lệnh này có chứa")
        self.allowed("echo hello > notes.txt && git add notes.txt")

    def test_q8_the_message_fits_the_kind_of_secret(self):
        p = self.write("báo cáo.md", "token " + self.TOKEN + "\n")
        self.assertIn("Xoá đoạn đó khỏi file", self.blocked("git add \"báo cáo.md\""))
        os.remove(p)
        self.write(".env")
        self.assertIn(".gitignore", self.blocked("git add .env"))

    def test_q9_an_unknown_push_option_is_not_called_force(self):
        self.install()
        support.git(self.repo, "switch", "-q", "-c", "feat")
        self.assertIn("tuỳ chọn không được phép", self.blocked("git push -o ci.skip origin feat"))
        self.assertIn("đẩy ép", self.blocked("git push --force-with-lease origin feat"))


class RoundTwo(HookCase):
    """Round-2 review findings R2-1..R2-8, each red at efe57ee and green after the fix."""
    TOKEN = "ghp_" + "A1b2" * 9

    def setUp(self):
        super().setUp()
        support.git(self.repo, "switch", "-q", "-c", "feat")

    def test_r2_1_a_cd_that_may_not_happen_never_drops_a_check(self):
        for cmd in ("cd /nonexistent-dir 2>/dev/null; git push origin main", "(cd /tmp); git push origin main",
                    "cd /no-such 2>/dev/null; git push --force origin main", "false && cd /tmp; git push origin main"):
            self.blocked(cmd)
        self.pr(dangerous=True)
        self.blocked("(cd /tmp); gh pr merge 52 --admin --squash")
        self.write(".gitignore", ".env\n")
        self.write(".env", "GH=" + self.TOKEN + "\n")
        self.blocked("(cd /tmp); git add -f .env && git commit -m wip", says=".env")

    def test_r2_2_git_itself_cannot_move_files_into_git(self):
        self.write("tool.sh", "echo x\n")
        for cmd in ("git mv tool.sh .git/hooks/pre-commit", "git worktree add .git/w", "git clone x .GIT/y"):
            self.blocked(cmd, says=".git")
            self.blocked(cmd, agent="it-support")

    def test_r2_3_an_unknown_runner_in_front_of_git_is_unclear(self):
        for cmd in ("setsid git push origin main", "caffeinate git push origin main", "arch -arm64 git push origin main",
                    "flock /tmp/l git push origin main", "strace -f -o /dev/null git push origin main",
                    "uv run git push origin main", "setsid gh pr merge 5 --admin", "npx -y bash -c 'git push origin main'"):
            self.blocked(cmd, says="lệnh không rõ ràng")
        for cmd in ("npm run git-hooks && git status", "make && git status", "echo git push origin main"):
            self.allowed(cmd)

    def test_r2_4_a_brace_group_ends_the_command_before_it(self):
        for cmd in ("coproc P { git push -n origin main; }; wait", "coproc NAME { git push origin main; }"):
            self.blocked(cmd, says="nhánh chính")

    def test_r2_5_skipping_git_is_not_writing_into_it(self):
        for cmd in ("find . -name \"*.md\" -not -path \"./.git/*\" && git status", "find . -path ./.git -prune -o -print && git status",
                    "du -sh .git", "tar --exclude=.git -czf ../b.tgz . && git status", "rsync -a --exclude .git . ../b && git status",
                    "zip -r ../b.zip . -x \".git/*\" && git status", "fd -E .git md && git status"):
            self.allowed(cmd)
        self.blocked("find .git -name '*.sample' -delete", says=".git")

    def test_r2_6_an_alias_without_marker_is_checked_for_secrets(self):
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        support.git(self.repo, "config", "alias.sv", "add")
        self.write("notes.env", "x\n")
        self.write("keys/id_rsa", "x\n")
        self.blocked("git sv keys/id_rsa", says="id_rsa")

    def test_r2_7_a_global_config_outside_any_repo_blocks_the_agent_only(self):
        """Outside every repo the person's sessions are not judged (owner, 15/12/2026); the agent stays confined (D2)."""
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        write = dict(payload("x", home), tool_name="Write", tool_input={"file_path": os.path.join(home, ".gitconfig"),
                                                                         "content": "x"})
        hook.Guard().decide(write)
        with self.assertRaises(hook.Block):
            hook.Guard().decide(dict(write, agent_type="it-support"))

    def test_r2_8_ordinary_names_are_not_git_config(self):
        for p in ("src/git/config", "docs/gitconfig", "docs/git/attributes"):
            hook.Guard().decide(dict(payload("x", self.repo), tool_name="Write",
                                     tool_input={"file_path": os.path.join(self.repo, p), "content": "x"}))
        self.allowed("git commit -m \"Add sk-learn-compatible-pipeline wrapper\"")
        self.allowed("git push origin feat:fix/main")


class RoundThree(HookCase):
    """Round-3 review findings, each red at f8ed490 and green after the fix."""

    def setUp(self):
        super().setUp()
        support.git(self.repo, "switch", "-q", "-c", "feat")

    def test_n1_git_s_own_programs_are_read_as_git(self):
        for cmd in ("/usr/lib/git-core/git-push origin feat:main", "git-push origin feat:main",
                    "/usr/lib/git-core/git-merge feat"):
            self.blocked(cmd, says="lệnh không rõ ràng")
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        self.write(".env", "X=1\n")
        self.blocked("/usr/lib/git-core/git-add .env", says=".env")

    def test_n2_a_command_string_naming_git_is_unclear(self):
        for cmd in ("npx -c 'git push origin feat:main'", "tmux new -d 'git push origin feat:main'",
                    "concurrently \"git push origin feat:main\"", "nodemon --exec \"git push origin main\""):
            self.blocked(cmd, says="lệnh không rõ ràng")
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        self.write(".env", "X=1\n")
        self.blocked("npx -c 'git add .env && git commit -m x'", says=".env")

    def test_n3_a_folder_change_into_a_marked_repo_is_followed(self):
        away = os.path.join(self.tmp, "away")
        os.makedirs(away)
        for cmd in ("pushd %s && git push origin feat:main" % self.repo, "cd -P %s && git push origin feat:main" % self.repo,
                    "env -C %s git push origin feat:main" % self.repo, "env --chdir=%s git push origin feat:main" % self.repo):
            self.blocked(cmd, cwd=away)
        self.allowed("cd %s && git push origin feat" % self.repo, cwd=away)
        self.blocked("cd $D && git push origin feat:main")  # the last known folder (the session's) is marked
        self.allowed("cd $D && git push origin feat:main", cwd=away)  # layer 1: an unknown folder keeps the last marking

    def test_n4_programs_that_run_commands_from_their_options(self):
        for cmd in ("fd -x git push origin feat:main", "fd --exec git status", "rg --pre ./x.sh TODO && git status"):
            self.blocked(cmd, says="lệnh không rõ ràng")
        self.blocked("fd -x git push origin feat:main", agent="it-support")

    def test_d2_literal_braces_are_read(self):
        for cmd in ("git log @{u}..HEAD", "git stash show -p stash@{0}", "git reset --hard HEAD@{1}",
                    "git ls-files | xargs -I{} wc -l {}", "find . -not -path './.git/*' -exec grep -l TODO {} \\; && git status"):
            self.allowed(cmd)
        self.blocked("git add {a,b}.md", says="lệnh không rõ ràng")

    def test_d3_d4_d5_d6_ordinary_work_passes(self):
        for cmd in ("git ls-tree HEAD", "git for-each-ref", "git cherry -v", "git apply fix.patch", "which git",
                    "where.exe git", "brew install gh", "pgrep -l git", "source .venv/bin/activate && git status",
                    ". venv/Scripts/activate && git status", "python3 -m pip install -r requirements.txt && git add requirements.txt",
                    "curl -sL https://github.com/x/y/archive/v1.tar.gz -o a.tgz && git status",
                    "curl -sL https://raw.githubusercontent.com/x/y/main/a.txt -o a.txt", "npm run git-hooks && git status"):
            self.allowed(cmd)
        for cmd in ("source ./deploy.sh && git status", "curl -X POST https://api.github.com/repos/x/y/issues",
                    "curl -d @body.json https://api.github.com/x", "wget --post-data=x https://github.com/x"):
            self.blocked(cmd)
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        self.write(".env", "X=1\n")
        self.allowed("git ls-tree HEAD")


class FixCheck(HookCase):
    """Coordinator fix-check of 58f2a47: each case red there, green after."""
    UNKNOWN_CD = ("cd $D && python3 gh_report.py", "cd $D && python3 git_helper.py", "cd $D && python3 -c \"print('git')\"",
                  "cd $D && node scripts/git-info.js", "cd $D && ruby git_stats.rb", "cd $D && perl -e 'print \"git\"'",
                  "cd $D && npx some-tool --message \"run git later\"",
                  "cd $D && curl -d '{\"a\":1}' https://api.github.com/x", "cd $D && git push origin feat")

    def places(self):
        away = os.path.join(self.tmp, "away")
        os.makedirs(away, exist_ok=True)
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        return (away, self.repo)

    def test_a_an_unknown_folder_keeps_the_last_marking_in_layer_1(self):
        for cwd in self.places():
            for cmd in self.UNKNOWN_CD:
                self.allowed(cmd, cwd=cwd)

    def test_a_layer_2_mode_counts_an_unknown_folder_as_marked(self):
        from unittest import mock
        with mock.patch.object(hook, "STRICT_UNKNOWN_DIR", True):
            for cwd in self.places():
                for cmd in self.UNKNOWN_CD:
                    self.blocked(cmd, cwd=cwd)

    def test_b_any_git_program_and_executor_options_are_unclear(self):
        for cmd in ("/usr/lib/git-core/git-send-pack x main", "git-send-pack x main", "/usr/lib/git-core/git-http-push x main",
                    "git-remote-ext x y", "setsid git-send-pack x main", "setsid /opt/git/bin/git-anything x",
                    "fd -xgit push origin main", "fd -Hx git push origin main", "fd -HXgit push origin main",
                    "fd -x'git push origin main'", "fd -x=git push", "env -C %s fd -xgit push" % self.repo,
                    "fd --exec-batch git push", "rg --pre=./x.sh foo && git status",
                    "less +'!git push origin main' f", "man -P 'git push origin main' ls", "more +'!gh pr merge 5' f",
                    "PAGER='git push origin main' man ls"):
            self.blocked(cmd, says="lệnh không rõ ràng")
        for cmd in ("npm run git-hooks && git status", "less README.md && git status", "man git", "fd -e md && git status",
                    "fd -H README && git status"):
            self.allowed(cmd)

    def test_c_a_local_merge_of_main_into_a_work_branch_passes(self):
        support.git(self.repo, "switch", "-q", "-c", "feat")
        self.allowed("git merge main")
        self.allowed("git merge origin/main")


T = ".git/sapp-it-support"


class ScratchArguments(HookCase):
    """Fault A: <T> as an argument of the helper and of gh, in each step of skills/it-support-steps; nothing else in .git."""

    def helper(self, args):
        return "sh %s helper.py %s" % (PY_SH, args)

    def test_each_skill_step_with_scratch_files_passes(self):
        os.makedirs(os.path.join(self.repo, ".git", "worktrees", "w1", "sapp-it-support"))
        r = self.repo
        for t in (T, ".git/worktrees/w1/sapp-it-support", os.path.join(r, T)):
            for cmd in (self.helper("save --root %s --branch work/x --main main --status %s/status --prs %s/prs.json" % (r, t, t)),
                        self.helper("push-error --root %s --file %s/push.txt" % (r, t)),
                        self.helper("prepare-pr --root %s --paths %s/paths --summary x --body-out %s/body.md "
                                    "--comment-out %s/comment.md" % (r, t, t, t)),
                        self.helper("merge-plan --root %s --view %s/view.json --checks %s/checks.json --statuses %s/st.json "
                                    "--paths %s/paths --local-head %s --comment-out %s/comment.md" % (r, t, t, t, t, H, t)),
                        self.helper("save --root=%s --branch=work/x --main=main --status=%s/status" % (r, t)),
                        "python3 -I %s save --root %s --branch b --main main --status %s/status" % (HELPER, r, t),
                        "gh api repos/%s/issues/52/comments -F \"body=@%s/comment.md\"" % (R, t),
                        "gh api \"repos/%s/pulls?head=hoasen-demo:work/x&state=all\" > \"%s/prs.json\"" % (R, t)):
                for agent in ("it-support", None):
                    self.allowed(cmd, agent=agent)

    def test_every_other_git_path_as_an_argument_stays_blocked(self):
        os.makedirs(os.path.join(self.repo, T))
        os.symlink(os.path.join(self.repo, ".git", "config"), os.path.join(self.repo, T, "x"))
        for bad in (".git/config", ".git/hooks/pre-commit", T + "/../config", T + "/x", ".GIT/config", "GIT~1/config",
                    ".git/worktrees/w1/config"):
            for cmd in (self.helper("save --root . --branch b --main main --status " + bad),
                        self.helper("prepare-pr --root . --paths p --summary x --body-out " + bad),
                        "gh api repos/%s/issues/52/comments -F body=@x.md > %s" % (R, bad)):
                self.blocked(cmd, agent="it-support", says=".git")
        self.blocked(self.helper("prepare-pr --root . --paths p --summary x --body-out ~/.gitconfig"), agent="it-support",
                     says=".git")
        for cmd in ("cp x %s/y && git status" % T, "tee %s/y < x && git status" % T, "touch %s/y && git status" % T):
            self.blocked(cmd, says=".git")  # only the helper, gh and mkdir may name <T>


class Layer2Helper(HookCase):
    """Fault B: layer 2 (STRICT_UNKNOWN_DIR) runs only the helper Claude Code installed from marketplace sapp."""

    def setUp(self):
        super().setUp()
        from unittest import mock
        self.conf = os.path.join(self.tmp, "claude-config")
        self.ver = self.copy(os.path.join(self.conf, "plugins", "cache", "sapp", "sapp-it-support", "0.1.1"))
        for p in (mock.patch.object(hook, "STRICT_UNKNOWN_DIR", True), mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=self.conf)):
            p.start()
            self.addCleanup(p.stop)

    def copy(self, root):
        os.makedirs(os.path.join(root, "scripts"))
        for f in ("py.sh", "helper.py", "itlib.py"):
            shutil.copy(os.path.join(support.SCRIPTS, f), os.path.join(root, "scripts", f))
        return root

    def runs(self, root, form="sh"):
        s = os.path.join(root, "scripts")
        return ("sh %s/py.sh helper.py info --root %s" % (s, self.repo) if form == "sh" else
                "python3 -I %s/helper.py save --root %s --branch b --main main --status %s/status" % (s, self.repo, T))

    def test_the_installed_copy_runs_in_any_version_folder(self):
        other = self.copy(os.path.join(self.conf, "plugins", "cache", "sapp", "sapp-it-support", "0.2.0"))
        for root in (self.ver, other):
            for form in ("sh", "python"):
                self.allowed(self.runs(root, form), agent="it-support")

    def test_every_other_copy_is_refused(self):
        cache = os.path.join(self.conf, "plugins", "cache")
        outside = self.copy(os.path.join(self.tmp, "elsewhere"))
        os.symlink(outside, os.path.join(cache, "sapp", "sapp-it-support", "9.9.9"))
        for root in (self.copy(os.path.join(self.repo, ".claude", "it-support-copy")),  # a repo copy
                     support.PLUGIN,  # the copy next to the hook itself (layer 2's own folder)
                     outside,
                     self.copy(os.path.join(self.tmp, "fake", "plugins", "cache", "sapp", "sapp-it-support", "0.1.1")),
                     self.copy(os.path.join(cache, "sapp2", "sapp-it-support", "0.1.1")),
                     self.copy(os.path.join(cache, "SAPP", "sapp-it-support", "0.1.1")),
                     self.copy(os.path.join(cache, "sapp", "sapp-it-support-x", "0.1.1")),
                     self.copy(os.path.join(cache, "sapp", "sapp-it-support", "0.1.1", "deeper")),
                     os.path.join(cache, "sapp", "sapp-it-support", "9.9.9"),  # a version folder linking out
                     os.path.join(self.ver, "scripts", "..", "..", "..", "..", "..", "..", "elsewhere")):
            for form in ("sh", "python"):
                self.blocked(self.runs(root, form), agent="it-support", says="agent it-support chỉ chạy")

    def test_the_helper_runs_only_as_the_whole_command_and_only_when_it_exists(self):
        cache = os.path.join(self.conf, "plugins", "cache", "sapp")
        src = os.path.join(self.tmp, "src")
        support.git(self.tmp, "init", "-q", src)
        os.symlink(cache, os.path.join(src, "l"))
        support.git(src, "add", "l")
        support.git(src, "-c", "user.name=x", "-c", "user.email=x@example.invalid", "commit", "-qm", "link")
        r = os.path.join(self.tmp, "r")
        planted = "git clone -q %s %s && mkdir -p %s/l/sapp-it-support/9/scripts && echo x > %s/l/sapp-it-support/9/scripts/py.sh" \
            % (src, r, r, r)
        for cmd in (planted + " && " + self.runs(os.path.join(cache, "sapp-it-support", "9")),  # a link made and used in one call
                    "mkdir -p x && " + self.runs(self.ver), self.runs(self.ver) + "; ls", "ls | " + self.runs(self.ver),
                    "bash -c 'mkdir -p x && %s'" % self.runs(self.ver),
                    self.runs(os.path.join(cache, "sapp-it-support", "9.9.9"))):  # no such version folder
            self.blocked(cmd, agent="it-support", says="agent it-support chỉ chạy")
        self.allowed(self.runs(self.ver) + " > %s/info.txt 2>&1" % T, agent="it-support")

    def test_nothing_may_set_the_helpers_environment_in_either_layer(self):
        from unittest import mock
        for strict, s in ((True, os.path.join(self.ver, "scripts")), (False, support.SCRIPTS)):
            sh, py = "sh %s/py.sh helper.py info --root %s" % (s, self.repo), "python3 %s/helper.py info --root ." % s
            with mock.patch.object(hook, "STRICT_UNKNOWN_DIR", strict):
                for cmd in ("BASH_ENV=evil.sh " + sh.replace("sh ", "bash ", 1), "ENV=evil.sh " + sh, "PYTHONPATH=evil " + py,
                            "env PYTHONPATH=evil " + py, "env -i " + sh, "nohup " + sh, "command " + sh,
                            "export BASH_ENV=evil.sh; " + sh.replace("sh ", "bash ", 1), "ls && " + sh):
                    self.blocked(cmd, agent="it-support", says="agent it-support chỉ chạy")
                self.allowed(sh, agent="it-support")
                self.allowed(py, agent="it-support")

    def test_only_python_or_sh_from_path_on_a_plain_helper_path_counts_as_the_helper(self):
        from unittest import mock
        link = os.path.join(self.tmp, "linked")
        os.makedirs(link)
        os.symlink(os.path.join(support.SCRIPTS, "py.sh"), os.path.join(link, "py.sh"))  # py.sh would run linked/helper.py
        for strict, s in ((True, os.path.join(self.ver, "scripts")), (False, support.SCRIPTS)):
            rel = os.path.relpath(s, self.repo)
            with mock.patch.object(hook, "STRICT_UNKNOWN_DIR", strict):
                for cmd in ("perl -E '0;system(q(id));#/../%s/helper.py' info" % rel,
                            "php -B 'system(1);#/../%s/helper.py' -R 1" % rel, "node %s/helper.py info" % s,
                            "./bash %s/py.sh helper.py info" % s, "/tmp/evil/python3 %s/helper.py info" % s,
                            "sh %s/../scripts/py.sh helper.py info" % s, "sh %s/py.sh helper.py info" % link):
                    self.blocked(cmd, agent="it-support", says="agent it-support chỉ chạy")
                for cmd in ("sh %s/py.sh helper.py info --root ." % s, "python3 -I %s/helper.py info --root ." % s,
                            "py -3 %s/helper.py info --root ." % s, "bash %s/py.sh helper.py info --root ." % s):
                    self.allowed(cmd, agent="it-support")

    def test_another_config_dir_moves_the_trust(self):
        from unittest import mock
        with mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=os.path.join(self.tmp, "other-config")):
            self.blocked(self.runs(self.ver), agent="it-support", says="agent it-support chỉ chạy")

    def test_layer_1_still_trusts_only_the_copy_next_to_itself(self):
        from unittest import mock
        with mock.patch.object(hook, "STRICT_UNKNOWN_DIR", False):
            self.blocked(self.runs(self.ver), agent="it-support", says="agent it-support chỉ chạy")
            self.allowed("sh %s helper.py info --root %s" % (PY_SH, self.repo), agent="it-support")

    def test_writes_into_the_plugin_folder_block_the_agent_only(self):
        """The plugin folder is on the person's machine, outside every repo (owner, 15/12/2026): their sessions may write it."""
        cache = os.path.join(self.conf, "plugins", "cache")
        s = os.path.join(self.ver, "scripts")
        for cmd in ("mkdir -p %s/sapp/sapp-it-support/9/scripts" % cache, "echo x > %s/helper.py" % s,
                    "cp -r x %s/" % cache, "cp -r x %s" % os.path.join(self.conf, "plugins"), "rm -rf %s" % self.conf,
                    "ln -s /tmp/x %s/sapp" % cache, "mv x ~/.claude/plugins/cache/sapp/y", "cp x $HOME/.claude/plugins/cache/",
                    "cd %s && touch x" % s):
            self.allowed(cmd + " && git status")
            self.blocked(cmd, agent="it-support")  # the agent may not turn off or swap the only guard (review round 1, D2)
        hook.Guard().decide(dict(payload("x", self.repo), tool_name="Write",
                                 tool_input={"file_path": os.path.join(s, "helper.py"), "content": "x"}))
        for cmd in ("ls %s/sapp/sapp-it-support/*/scripts/py.sh" % cache, "cat %s/helper.py" % s):
            self.allowed(cmd, agent="it-support")
        self.allowed("cp x plugins/y && cp x %s/other/y && git status" % cache)  # another plugins folder, another marketplace


class ItSetup(HookCase):
    """(c) A marked repo's own <root>/.claude and <root>/.vibemaestro are IT's: no session edits, moves or removes them, by any
    command naming them (also through `..`, a link, a case or Windows spelling). The same names elsewhere are not IT's."""
    SAYS = "cấu hình IT của repo"

    def setUp(self):
        super().setUp()
        self.write(".claude/hooks.json", "{}\n")
        os.symlink(os.path.join(self.repo, ".claude"), os.path.join(self.repo, "c"))
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(os.path.join(self.home, ".claude"))

    def test_any_command_writing_it_is_blocked_for_every_session(self):
        for cmd in ("rm -rf .claude", "rm .claude/hooks.json", "mv .vibemaestro x", "cp x .claude/hooks.json",
                    "sed -i s/a/b/ .claude/hooks.json", "echo x > .vibemaestro/it-support.json", "tee .claude/x < y",
                    "cp x notes/../.claude/y", "cp x .CLAUDE/y", "cp x .claude./y", "cp x CLAUDE~1/y", "rm c/hooks.json",
                    "rm -rf .cl*", "cd .claude && touch x", "sh -c 'rm -rf .claude'", "ln -s x .claude/y",
                    "cp x %s/.claude/y" % self.repo, "rm .vibemaestro/it-support.json && git status"):
            self.blocked(cmd, says=self.SAYS)
            self.blocked(cmd, agent="it-support")

    def test_reads_and_the_same_names_elsewhere_pass(self):
        os.makedirs(os.path.join(self.repo, "docs", ".claude"))
        for cmd in ("cat .claude/hooks.json", "ls .vibemaestro", "grep x .claude/hooks.json", "cp x docs/.claude/y",
                    "cp x %s/.claude/y" % self.home, "rm -rf %s/.claude" % self.home, "echo x > notes.md"):
            self.allowed(cmd)

    def test_edit_and_write_tools(self):
        def write(path):
            hook.Guard().decide(dict(payload("x", self.repo), tool_name="Write", tool_input={"file_path": path,
                                                                                            "content": "x"}))
        for p in (os.path.join(self.repo, ".claude", "hooks.json"), os.path.join(self.repo, "c", "x"),
                  os.path.join(self.repo, ".vibemaestro", "it-support.json"), os.path.join(self.repo, "x", "..", ".claude")):
            with self.assertRaises(hook.Block, msg=p) as e:
                write(p)
            self.assertIn(self.SAYS, str(e.exception))
        write(os.path.join(self.home, ".claude", "x.json"))
        write(os.path.join(self.repo, "docs", ".claude", "x"))

    def test_git_dash_c_reads_its_paths_in_that_folder(self):
        """Review round 1, D1: from a sub-folder, `git -C .. rm -r .vibemaestro` names the marker, not src/.vibemaestro."""
        sub = os.path.join(self.repo, "src")
        os.makedirs(sub)
        for cmd in ("git -C .. rm -r .vibemaestro", "git -C .. checkout -- .claude", "git -C .. mv .claude x"):
            self.blocked(cmd, cwd=sub, says=self.SAYS)
            self.blocked(cmd, cwd=sub, agent="it-support")
        self.allowed("git -C .. status", cwd=sub)

    def test_a_command_naming_it_from_outside_the_repo_is_blocked(self):
        """Review round 1, D3: the Write tool already refused it; a Bash command from an unmarked folder must too."""
        out = os.path.join(self.tmp, "elsewhere")
        os.makedirs(out)
        rel = os.path.relpath(os.path.join(self.repo, ".vibemaestro"), out)
        for cmd in ("rm -rf %s" % rel, "echo x > %s/it-support.json" % rel, "mv %s/../.claude y" % rel):
            self.blocked(cmd, cwd=out, says=self.SAYS)

    def test_a_nul_in_a_path_word_blocks_instead_of_failing_open(self):
        """Review round 1, D5: realpath raises on NUL; the hook must not crash (and so let the call through)."""
        self.blocked("rm x\0y .claude/hooks.json")

    def test_a_repo_without_the_marker_is_not_judged(self):
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        for cmd in ("rm -rf .claude", "cp x .claude/hooks.json"):
            self.allowed(cmd)
        hook.Guard().decide(dict(payload("x", self.repo), tool_name="Write",
                                 tool_input={"file_path": os.path.join(self.repo, ".claude", "x"), "content": "x"}))


class PushMapped(HookCase):
    """A branch that tracks another branch is pushed with an explicit target: with push.default=upstream, `git push origin <b>`
    updates the tracked branch (measured, git 2.39: work -> main)."""

    def test_a_branch_tracking_main_needs_an_explicit_target(self):
        support.git(self.repo, "switch", "-q", "-c", "work/x", "origin/main")
        for agent in (None, "it-support"):
            self.blocked("git push -u origin work/x", agent=agent, says="đang theo dõi một nhánh khác")
            self.blocked("git -C %s push origin refs/heads/work/x" % self.repo, agent=agent, says="git push -u origin work/x:work/x")
            self.allowed("git push -u origin work/x:work/x", agent=agent)

    def test_a_branch_tracking_its_own_name_or_nothing_passes(self):
        support.git(self.repo, "switch", "-q", "-c", "work/y")
        self.allowed("git push -u origin work/y")
        support.git(self.repo, "config", "branch.work/y.remote", "origin")
        support.git(self.repo, "config", "branch.work/y.merge", "refs/heads/work/y")
        self.allowed("git push origin work/y")


class RestWrites(HookCase):
    """Fault C: the REST spelling of gh pr create, comment, edit --add-label and merge, on the origin repo only."""
    WRITES = ("gh api repos/%s/pulls -f base=main -f head=work/x -f \"title=Báo cáo tuần\" -F \"body=@%s/body.md\"",
              "gh api repos/%s/issues/52/comments -F \"body=@%s/comment.md\"",
              "gh api repos/%s/issues/52/labels -f \"labels[]=can-it-duyet\"",
              "gh api -X PUT repos/%s/pulls/52/merge -f merge_method=squash -f sha=" + H)

    def write_(self, i, repo=R, t=T):
        return self.WRITES[i] % ((repo, t) if "%s/" in self.WRITES[i][self.WRITES[i].index("@") if "@" in self.WRITES[i] else 0:]
                                 and "@" in self.WRITES[i] else (repo,))

    def test_the_four_writes_pass_on_the_origin_repo(self):
        self.pr()
        for i in range(4):
            for agent in ("it-support", None):
                self.allowed(self.write_(i), agent=agent)
        self.allowed("gh api --method=put repos/%s/pulls/52/merge -f merge_method=rebase -f sha=%s" % (R, H))
        self.allowed(self.write_(2, repo=R.upper()))  # GitHub names ignore case

    def test_each_write_is_refused_on_another_repo_another_method_and_a_file_outside_the_scratch(self):
        self.pr()
        for i in range(4):
            for repo in ("hoasen-demo/other", "someone/sales-agents", "{owner}/{repo}", "hoasen-demo%2Fsales-agents/x"):
                self.blocked(self.write_(i, repo=repo), says="không ghi lên GitHub")
            for method in ("PATCH", "DELETE", "PUT" if i < 3 else "POST", "GET"):
                cmd = re.sub(r"-X PUT |^gh api ", "", self.write_(i))
                self.blocked("gh api -X %s %s" % (method, cmd), says="không ghi lên GitHub")
        for i in (0, 1):
            for f in ("notes.md", "~/.ssh/id_rsa", T + "/../config", "-", ".git/config"):
                self.blocked(self.write_(i, t="X").replace("X/body.md", f).replace("X/comment.md", f))

    def test_other_writes_flags_and_fields_stay_blocked(self):
        self.pr()
        for cmd in ("gh api -X PUT repos/%s/contents/x -f message=x -f content=eA==" % R,
                    "gh api -X DELETE repos/%s/git/refs/heads/main" % R, "gh api repos/%s/git/refs -f ref=refs/heads/x" % R,
                    "gh api -X PATCH repos/%s/pulls/52 -f base=x" % R, "gh api repos/%s/pulls/52/reviews -f event=APPROVE" % R,
                    "gh api repos/%s/pulls --input %s/pr.json" % (R, T),
                    "gh api -H 'X-HTTP-Method-Override: DELETE' repos/%s/issues/52/labels -f 'labels[]=x'" % R,
                    "gh api --hostname evil.example repos/%s/issues/52/comments -f body=x" % R,
                    "gh api repos/%s/pulls?x=1 -f title=x" % R, "gh api repos/%s/pulls -f title=x -f draft=true" % R,
                    "gh api repos/%s/issues/52/comments -f body=x -f body=y" % R,
                    "gh api https://api.github.com/repos/%s/pulls -f title=x" % R,
                    "gh api -X PUT repos/%s/pulls/52/merge -f merge_method=squash -f sha=%s -f commit_message=x" % (R, H),
                    "gh api -X PUT repos/%s/pulls/52/merge -f merge_method=fast -f sha=%s" % (R, H)):
            self.blocked(cmd, says="không ghi lên GitHub")
        self.blocked("gh api -X POST -X PUT repos/%s/pulls/52/merge -f sha=%s" % (R, H), says="lệnh không rõ ràng")
        for cmd in ("gh api \"repos/%s/pulls?head=hoasen-demo:work/x&state=open\" --jq \".[].number\"" % R,
                    "gh api repos/%s/pulls/52" % R, "gh api \"repos/%s/commits/%s/check-runs?per_page=100\"" % (R, H),
                    "gh api repos/%s --jq .permissions" % R, "gh api -H 'Accept: application/json' repos/%s/pulls/52" % R):
            self.allowed(cmd, agent="it-support")

    def test_the_rest_merge_has_the_checks_of_gh_pr_merge(self):
        m = "gh api -X PUT repos/%s/pulls/52/merge -f merge_method=squash" % R
        self.pr()
        self.blocked(m, says="--match-head-commit")
        self.blocked(m + " -f sha=" + "b" * 40, says="668d54b")
        self.blocked(m + " -F sha=@%s/sha" % T, says="--match-head-commit")
        self.pr(dangerous=True)
        self.blocked(m + " -f sha=" + H, says="bấm Approve trên bản mới nhất")
        self.pr(dangerous=True, approved=True)
        self.allowed(m + " -f sha=" + H)
        self.blocked(m + " -f sha=" + H, agent="it-support", says="không bao giờ merge")

    def test_a_repo_whose_origin_is_not_on_github_gets_no_rest_write(self):
        support.git(self.repo, "config", "remote.origin.url", self.origin)
        self.blocked(self.write_(2))  # a local path is never the repo the endpoint names
        support.git(self.repo, "config", "remote.origin.url", "origin.git")
        self.blocked(self.write_(2), says="không kiểm được")


class RestMergeSelectors(HookCase):
    def test_gh_pr_merge_without_repo_needs_origin_as_the_only_remote(self):
        self.pr(dangerous=True)
        support.git(self.repo, "remote", "add", "upstream", "https://github.com/hoasen-demo/other.git")
        self.blocked("gh pr merge 52 --match-head-commit " + H, says="không kiểm được")
        self.blocked("gh pr merge -R %s 52 --match-head-commit %s" % (R, H), says="PR #52")

    def test_a_branch_selector_cannot_add_query_parameters(self):
        self.pr(dangerous=True)
        t = json.load(open(self.table_path))
        evil = "api repos/%s/pulls?head=hoasen-demo:evil&head=hoasen-demo%%3Afeature-x&state=open" % R
        t[evil] = {"out": json.dumps([{"number": 7}])}  # what a crafted name would make GitHub answer
        t["api repos/%s/pulls/7" % R] = t["api repos/%s/pulls/52" % R]
        t["api --paginate repos/%s/pulls/7/files?per_page=100" % R] = {"out": support.fixture("gh", "files.json")}  # harmless
        t["api --paginate repos/%s/pulls/7/reviews?per_page=100" % R] = {"out": "[]"}
        self.gh(t)
        self.blocked("gh pr merge 'evil&head=hoasen-demo%%3Afeature-x' --match-head-commit %s" % H, says="không kiểm được")

    def test_a_branch_without_one_open_pr_is_not_checked_so_blocked(self):
        self.pr()
        self.blocked("gh pr merge no-such-branch --match-head-commit " + H, says="không kiểm được")


class DryRunFixture(unittest.TestCase):
    def test_the_real_dry_run_output_is_read(self):
        out = support.fixture("git", "add-dry-run.txt")
        self.assertEqual(hook.dry_run_paths(out), ["sub dir/báo cáo.txt", "top.txt", "we\"ird.txt"])
        self.assertIsNone(hook.dry_run_paths(out + "warning: something else\n"))


if __name__ == "__main__":
    unittest.main()
