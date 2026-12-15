"""The it-support agent's real command shapes through the real hook, with the plugin where Claude Code installs it
(<config dir>/plugins/cache/sapp/sapp-it-support/<version>/scripts) and the hook started the way hooks.json starts it (sh py.sh
hook.py, the PreToolUse JSON on stdin): the commands of a failed field test, and every command the skill prescribes for save,
send and update, taken from SKILL.md as written, run one per call."""
import json
import os
import re
import shlex
import shutil
import subprocess

import support

SKILL = os.path.join(support.PLUGIN, "skills", "it-support-steps", "SKILL.md")
AGENT = "sapp-it-support:it-support"
with open(os.path.join(support.PLUGIN, ".claude-plugin", "plugin.json")) as f:
    VERSION = json.load(f)["version"]


class Installed(support.RepoCase):
    """self.repo as a marked department repo; the plugin installed under a fake HOME (self.conf is the Claude config dir)."""

    def setUp(self):
        super().setUp()
        self.install()
        self.home = os.path.join(self.tmp, "home")
        self.conf = os.path.join(self.home, ".claude")
        self.env = dict(os.environ, HOME=self.home)
        self.env.pop("CLAUDE_CONFIG_DIR", None)

    def put_plugin(self, cache):
        """Copy scripts/ to <cache>/sapp/sapp-it-support/<version>/scripts; returns that folder."""
        dst = os.path.join(cache, "sapp", "sapp-it-support", VERSION, "scripts")
        shutil.copytree(support.SCRIPTS, dst, ignore=shutil.ignore_patterns("__pycache__"))
        return dst

    def use(self, scripts):
        self.scripts = scripts
        self.py_sh = os.path.join(scripts, "py.sh")

    def hook(self, cmd, cwd=None, agent=AGENT, file=None):
        """(exit code, stderr) of the installed hook judging a Bash call (of the it-support agent, or with agent=None of the main
        session), or with file= a Write of that file."""
        d = support.fixture_json("hook", "bash-agent.json" if agent else "bash.json")
        d.update(tool_name="Bash", tool_input={"command": cmd, "description": "x"}, cwd=cwd or self.repo)
        if agent:
            d["agent_type"] = agent
        if file:
            d.update(tool_name="Write", tool_input={"file_path": file, "content": "x"})
        p = subprocess.run(["sh", self.py_sh, "hook.py"], input=json.dumps(d), capture_output=True, text=True, env=self.env)
        return p.returncode, p.stderr.strip()


class FieldReplay(Installed):
    """The 7 commands the agent ran in the field test (paths swapped for this machine's): 3 and 7 chain the helper after other
    commands, so the hook does not see the helper standing alone and refuses; the agent must never write them."""

    def field(self, conf):
        helper = 'sh "%s" helper.py info --root "%s" --remote-head "origin/main" --origin "%s"' % (
            self.py_sh, self.repo, support.ORIGIN_URL)
        return [
            ("git rev-parse --show-toplevel", 0),
            ('cd "%s" && git rev-parse --git-path sapp-it-support && git symbolic-ref --short -q refs/remotes/origin/HEAD; '
             'git config --get remote.origin.url; ls -la it-thu; ls ~/.claude/plugins/cache/sapp/sapp-it-support/*/scripts/py.sh'
             % self.repo, 0),
            ('cd "%s" && mkdir -p .git/sapp-it-support && cat it-thu/kiem-tra.md && %s' % (self.repo, helper), 2),
            (helper, 0),
            ("git rev-parse --show-toplevel && git rev-parse --git-path sapp-it-support && git symbolic-ref --short -q "
             "refs/remotes/origin/HEAD; git config --get remote.origin.url; git branch --show-current", 0),
            ("ls ~/.claude/plugins/cache/sapp/sapp-it-support/*/scripts/py.sh", 0),
            ('mkdir -p ".git/sapp-it-support" && ' + helper, 2),
        ]

    def replay(self):
        got = []
        for i, (cmd, want) in enumerate(self.field(self.conf), 1):
            rc, err = self.hook(cmd)
            got.append((i, rc))
            if want:
                self.assertIn("agent it-support chỉ chạy git, gh, script trợ giúp", err, i)
        self.assertEqual(got, [(1, 0), (2, 0), (3, 2), (4, 0), (5, 0), (6, 0), (7, 2)])

    def test_under_dot_claude(self):
        self.use(self.put_plugin(os.path.join(self.conf, "plugins", "cache")))
        self.replay()

    def test_under_a_config_dir_not_named_dot_claude(self):
        self.conf = os.path.join(self.tmp, "cau hình Claude")
        self.env["CLAUDE_CONFIG_DIR"] = self.conf
        self.use(self.put_plugin(os.path.join(self.conf, "plugins", "cache")))
        self.replay()

    def test_with_the_cache_folder_a_link(self):
        real = os.path.join(self.tmp, "real-cache")
        self.put_plugin(real)
        os.makedirs(os.path.join(self.conf, "plugins"))
        os.symlink(real, os.path.join(self.conf, "plugins", "cache"))
        self.use(os.path.join(self.conf, "plugins", "cache", "sapp", "sapp-it-support", VERSION, "scripts"))
        self.replay()


class OnlyGuard(Installed):
    """The plugin's hook is a marked repo's only guard: IT's setup at the repo root is refused for the main session too, even for
    a command naming no git (here through a link); the person's own config folder outside the repo is not judged."""

    def setUp(self):
        super().setUp()
        self.use(self.put_plugin(os.path.join(self.conf, "plugins", "cache")))
        os.makedirs(os.path.join(self.repo, ".claude"))
        os.symlink(os.path.join(self.repo, ".claude"), os.path.join(self.repo, "c"))

    def test_the_repos_setup_is_refused_and_the_config_folder_passes(self):
        for cmd, file, rc in (("x", os.path.join(self.repo, ".claude", "x.json"), 2), ("rm c/x", None, 2),
                              ("rm -rf .vibemaestro", None, 2), ("x", os.path.join(self.conf, "x.json"), 0),
                              ("rm -rf %s" % os.path.join(self.conf, "plugins", "cache", "sapp"), None, 0),
                              ("x", os.path.join(self.home, "notes.md"), 0), ("npm test", None, 0)):
            got = self.hook(cmd, agent=None, file=file)
            self.assertEqual(got[0], rc, (cmd, file, got[1]))
            if rc:
                self.assertIn("cấu hình IT của repo", got[1])

    def test_an_unmarked_repo_is_not_judged(self):
        os.remove(os.path.join(self.repo, ".vibemaestro", "it-support.json"))
        self.assertEqual(self.hook("rm c/x", agent=None), (0, ""))
        self.assertEqual(self.hook("x", agent=None, file=os.path.join(self.repo, ".claude", "x.json")), (0, ""))


def sections():
    """{heading: [command spans]} of SKILL.md: every `…` span that is a git, gh or HELPER command."""
    with open(SKILL, encoding="utf-8") as f:
        text = f.read()
    out = {}
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        head, body = part.split("\n", 1)
        out[head.strip()] = [c for c in re.findall(r"`([^`\n]+)`", body) if re.match(r"^(git|gh|HELPER) ", c)]
    return out, text


class SkillFlow(Installed):
    """Save, send (push + PR create) and update-from-main, each command exactly as SKILL.md writes it, one per call: the hook
    lets it through and it does the step. The repo path has spaces and Vietnamese letters, and the agent stands in a subfolder."""

    def setUp(self):
        super().setUp()
        place = os.path.join(self.tmp, "Kho phòng ban")
        os.makedirs(place)
        os.rename(self.repo, os.path.join(place, "bán hàng"))
        self.repo = os.path.join(place, "bán hàng")
        # a push naming only the branch would land on the branch it tracks (main, after switch -c N origin/main)
        support.git(self.repo, "config", "push.default", "upstream")
        self.cwd = os.path.join(self.repo, "bao-cao")
        os.makedirs(self.cwd)
        self.use(self.put_plugin(os.path.join(self.conf, "plugins", "cache")))
        self.steps, text = sections()
        launch = re.search(r"Script trợ giúp \(gọi là `HELPER` dưới đây\): `([^`]+)`", text).group(1)
        self.helper = launch.replace("${CLAUDE_PLUGIN_ROOT}", os.path.dirname(self.scripts))
        self.v = {"chủ": support.REPO.split("/")[0], "tên việc": "báo cáo tháng 12",
                  "mô tả việc bằng lời người dùng, một dòng": "Thêm báo cáo tháng 12", "tóm tắt việc": "Báo cáo tháng 12",
                  "tiêu đề ngắn": "Báo cáo tháng 12"}

    def step(self, section, prefix):
        """The one command of that section starting with prefix, placeholders filled, HELPER expanded."""
        found = [c for c in self.steps[section] if c.startswith(prefix)]
        self.assertEqual(len(found), 1, (section, prefix, found))
        cmd = re.sub(r"<([^<>]+)>", lambda m: self.v[m.group(1)], found[0])
        return re.sub(r"^HELPER ", lambda m: self.helper + " ", cmd)

    def run_step(self, section, prefix, ok=True):
        cmd = self.step(section, prefix)
        rc, err = self.hook(cmd, self.cwd)
        self.assertEqual(rc, 0, "hook refused %r: %s" % (cmd, err))
        # stdin closed, as in Claude Code's Bash tool: the fake gh reads stdin and would wait on an inherited open pipe
        p = subprocess.run(["sh", "-c", cmd], cwd=self.cwd, capture_output=True, text=True, env=self.env,
                           stdin=subprocess.DEVNULL)
        if ok:
            self.assertEqual(p.returncode, 0, "%r: %s%s" % (cmd, p.stdout, p.stderr))
        return p.stdout.strip()

    def gh_key(self, section, prefix):
        return " ".join(shlex.split(self.step(section, prefix))[1:])

    def prepare(self):
        self.v["R"] = self.run_step("Chuẩn bị (đầu mỗi việc)", "git rev-parse --show-toplevel")
        self.assertEqual(self.v["R"], self.repo)
        self.v["O"] = self.run_step("Chuẩn bị (đầu mỗi việc)", 'git -C "<R>" symbolic-ref')
        self.v["U"] = self.run_step("Chuẩn bị (đầu mỗi việc)", 'git -C "<R>" config --get remote.origin.url')
        info = dict(x.split(": ", 1) for x in self.run_step("Chuẩn bị (đầu mỗi việc)", "HELPER info").splitlines())
        self.v.update(M=info["main"], P=info["repo"], T=info["scratch"])
        self.assertEqual((self.v["M"], self.v["P"]), ("main", support.REPO))
        self.assertEqual(self.v["T"], os.path.join(self.repo, ".git", "sapp-it-support"))
        self.assertTrue(os.path.isdir(self.v["T"]))
        self.v["B"] = self.run_step("Chuẩn bị (đầu mỗi việc)", 'git -C "<R>" branch --show-current')

    def save(self):
        s = "Lưu việc (\"lưu việc giúp tôi\", \"lưu lại\")"
        with open(os.path.join(self.cwd, "thang-12.md"), "w") as f:
            f.write("# Báo cáo tháng 12\n")
        self.run_step(s, 'git -C "<R>" status --porcelain=v1 -z')
        self.assertEqual(self.run_step(s, "HELPER save").splitlines()[0], "new-branch main")
        self.run_step(s, 'git -C "<R>" fetch origin')
        self.v["N"] = self.run_step(s, "HELPER branch-name")
        self.run_step(s, 'git -C "<R>" switch -c')
        self.run_step(s, 'git -C "<R>" add -A')
        self.run_step(s, 'git -C "<R>" commit -m')
        self.v["B"] = self.v["N"]
        self.assertEqual(support.git(self.repo, "log", "-1", "--format=%s"), "Thêm báo cáo tháng 12")
        self.assertEqual(support.git(self.repo, "branch", "--show-current"), self.v["N"])

    def send(self):
        s = "Gửi lên / tạo PR (\"gửi lên\", \"tạo PR\", \"nộp\")"
        self.assertEqual(self.run_step(s, 'git -C "<R>" status --porcelain=v1'), "")
        main = support.git(self.origin, "rev-parse", "refs/heads/main")
        self.run_step(s, 'git -C "<R>" push')
        self.assertEqual(support.git(self.origin, "rev-parse", "refs/heads/" + self.v["B"]), support.git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(support.git(self.origin, "rev-parse", "refs/heads/main"), main)
        self.run_step(s, 'git -C "<R>" diff')
        self.assertEqual(self.run_step(s, "HELPER prepare-pr").splitlines()[0], "normal")
        url = "https://github.com/%s/pull/7" % support.REPO
        self.gh({self.gh_key(s, 'gh api "repos/<P>/pulls?head='): {"out": ""},
                 self.gh_key(s, 'gh api "repos/<P>/pulls" -f'): {"out": url + "\n"}})
        self.assertEqual(self.run_step(s, 'gh api "repos/<P>/pulls?head='), "")
        self.assertEqual(self.run_step(s, 'gh api "repos/<P>/pulls" -f'), url)
        create = [c["args"] for c in self.gh_calls() if "base=main" in c["args"]]
        self.assertEqual(len(create), 1)
        self.assertIn("body=@%s/body.md" % self.v["T"], create[0])
        with open(os.path.join(self.v["T"], "body.md"), encoding="utf-8") as f:
            self.assertTrue(f.read().startswith("## Việc này làm gì\n\nBáo cáo tháng 12\n"))

    def update(self):
        s = "Cập nhật với nhánh chính (\"cập nhật\", \"lấy bản mới\")"
        other = os.path.join(self.tmp, "other")
        subprocess.run(["git", "clone", "-q", self.origin, other], check=True, capture_output=True)
        with open(os.path.join(other, "moi.md"), "w") as f:
            f.write("mới\n")
        support.git(other, "add", "moi.md")
        support.git(other, "-c", "user.name=IT", "-c", "user.email=it@example.invalid", "commit", "-qm", "main moves")
        support.git(other, "push", "-q", "origin", "main")
        self.assertEqual(self.run_step(s, 'git -C "<R>" status --porcelain=v1'), "")
        self.run_step(s, 'git -C "<R>" fetch origin')
        self.run_step(s, 'git -C "<R>" merge --no-edit')
        support.git(self.repo, "merge-base", "--is-ancestor", support.git(other, "rev-parse", "HEAD"), "HEAD")
        self.assertTrue(os.path.exists(os.path.join(self.repo, "moi.md")))

    def test_save_send_and_update_pass_the_hook_and_do_the_work(self):
        self.prepare()
        self.save()
        self.send()
        self.update()

    def test_no_step_chains_commands_or_changes_folder(self):
        spans = [c for cs in self.steps.values() for c in cs]
        self.assertGreater(len(spans), 30)
        for c in spans:
            self.assertNotRegex(c, r"&&|\|\||;|\|", c)
        with open(SKILL, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(re.findall(r"`(?:cd|mkdir) [^`]*`", text), [])
