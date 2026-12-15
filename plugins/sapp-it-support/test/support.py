"""Test helpers: a throwaway git repo with a local bare origin, optionally the IT marker in it, and a fake `gh` on PATH that answers
from a table (fixtures captured from the real gh, see fixtures/README.md) and logs every call."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(TESTS)
SCRIPTS = os.path.join(PLUGIN, "scripts")
FIX = os.path.join(TESTS, "fixtures")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

HEAD = "668d54b01503d5ec9f78399b642f92507f676880"  # the head sha in the captured PR fixtures
REPO = "hoasen-demo/sales-agents"  # the fictional GitHub repo of the fixtures
ORIGIN_URL = "https://github.com/%s.git" % REPO
FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
table = json.load(open(os.environ["FAKE_GH_TABLE"]))
key = " ".join(sys.argv[1:])
data = sys.stdin.read() if not sys.stdin.isatty() else ""
log = os.environ["FAKE_GH_LOG"]
seen = sum(1 for x in open(log) if json.loads(x)["args"] == sys.argv[1:]) if os.path.exists(log) else 0
with open(log, "a") as f:
    f.write(json.dumps({"args": sys.argv[1:], "stdin": data}) + "\n")
r = table.get(key)
if isinstance(r, list):  # answers in order, the last one repeats
    r = r[min(seen, len(r) - 1)]
if r is None:
    sys.stderr.write("fake gh: no answer for: %s\n" % key)
    sys.exit(1)
sys.stdout.write(r.get("out", ""))
sys.stderr.write(r.get("err", ""))
sys.exit(r.get("rc", 0))
'''


def fixture(*parts, mode="r"):
    with open(os.path.join(FIX, *parts), mode) as f:
        return f.read()


def fixture_json(*parts):
    return json.loads(fixture(*parts))


def marker(**kw):
    """The marker IT's repo setup writes (references/contract.md), fictional organisation."""
    c = {"schema": 1, "it_reviewers": ["it-reviewer-1", "hoasen-demo/it"], "it_contact": "nhóm chat \"IT hỗ trợ\"",
         "language": "vi", "extra_dangerous": ["agent-config/tools/**"], "default_branch": "main"}
    c.update(kw)
    return c


def git(cwd, *args, check=True):
    p = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True)
    if check and p.returncode != 0:
        raise AssertionError("git %s: %s" % (" ".join(args), p.stderr))
    return p.stdout.strip()


class RepoCase(unittest.TestCase):
    """A clone (self.repo) of a bare origin (self.origin) on branch main, one commit; self.bin holds the fake gh."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="rb-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.origin = os.path.join(self.tmp, "origin.git")
        self.repo = os.path.join(self.tmp, "repo")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.origin], check=True)
        subprocess.run(["git", "clone", "-q", self.origin, self.repo], check=True, capture_output=True)
        git(self.repo, "config", "user.email", "staff@example.invalid")
        git(self.repo, "config", "user.name", "Staff")
        git(self.repo, "switch", "-q", "-c", "main")
        with open(os.path.join(self.repo, "README.md"), "w") as f:
            f.write("# Sales agents\n")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-q", "-m", "init")
        git(self.repo, "push", "-q", "-u", "origin", "main")
        git(self.repo, "remote", "set-head", "origin", "main")
        # origin reads as the GitHub repo the gh fixtures name; git still reaches the local bare origin
        git(self.repo, "config", "remote.origin.url", ORIGIN_URL)
        git(self.repo, "config", "url.%s.insteadOf" % self.origin, ORIGIN_URL)
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        with open(os.path.join(self.bin, "gh"), "w") as f:
            f.write(FAKE_GH.replace("/usr/bin/env python3", sys.executable))
        os.chmod(os.path.join(self.bin, "gh"), 0o755)
        self.table_path = os.path.join(self.tmp, "gh-table.json")
        self.log_path = os.path.join(self.tmp, "gh-log.jsonl")
        self.gh({})
        env = {"PATH": self.bin + os.pathsep + os.environ["PATH"], "FAKE_GH_TABLE": self.table_path,
               "FAKE_GH_LOG": self.log_path, "GIT_TERMINAL_PROMPT": "0"}
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
                                 for k, v in old.items()])

    def gh(self, table):
        with open(self.table_path, "w") as f:
            json.dump(table, f)

    def gh_calls(self):
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path) as f:
            return [json.loads(x) for x in f]

    def install(self, raw=None, **kw):
        """Write the IT marker (or raw text in its place) and commit it on main."""
        os.makedirs(os.path.join(self.repo, ".vibemaestro"), exist_ok=True)
        with open(os.path.join(self.repo, ".vibemaestro", "it-support.json"), "w") as f:
            f.write(raw if raw is not None else json.dumps(marker(**kw)))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "setup")
        git(self.repo, "push", "-q", "origin", "main")


with open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json")) as f:
    VERSION = json.load(f)["version"]
AGENT = "sapp-it-support:it-support"


class Installed(RepoCase):
    """self.repo is a marked department repo; the plugin sits where Claude Code installs it
    (<config dir>/plugins/cache/sapp/sapp-it-support/<version>/) under a fake HOME, and the hook starts the way hooks.json starts
    it (sh <plugin>/scripts/py.sh, the PreToolUse JSON on stdin). CONFIG_DIR: a config dir not named .claude, set through
    CLAUDE_CONFIG_DIR."""

    CONFIG_DIR = None

    def setUp(self):
        super().setUp()
        self.install()
        self.home = os.path.join(self.tmp, "home")
        self.conf = os.path.join(self.tmp, self.CONFIG_DIR) if self.CONFIG_DIR else os.path.join(self.home, ".claude")
        self.plugin = os.path.join(self.conf, "plugins", "cache", "sapp", "sapp-it-support", VERSION)
        for part in ("scripts", "hooks", ".claude-plugin"):
            shutil.copytree(os.path.join(PLUGIN, part), os.path.join(self.plugin, part),
                            ignore=shutil.ignore_patterns("__pycache__"))
        os.makedirs(self.home, exist_ok=True)
        self.env = dict(os.environ, HOME=self.home)
        self.env.pop("CLAUDE_CONFIG_DIR", None)
        if self.CONFIG_DIR:
            self.env["CLAUDE_CONFIG_DIR"] = self.conf
        with open(os.path.join(PLUGIN, "hooks", "hooks.json")) as f:
            entry = json.load(f)["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.hook_cmd = entry.replace("${CLAUDE_PLUGIN_ROOT}", self.plugin)

    def hook(self, tool, tool_input, cwd=None, agent=None):
        """(exit code, stdout, stderr) of the installed hook judging one tool call (of the it-support agent with agent=True)."""
        d = fixture_json("hook", "bash-agent.json" if agent else "bash.json")
        d.update(tool_name=tool, tool_input=tool_input, cwd=cwd or self.repo)
        p = subprocess.run(["sh", "-c", self.hook_cmd], input=json.dumps(d), capture_output=True, text=True, env=self.env)
        return p.returncode, p.stdout, p.stderr.strip()

    def bash(self, cmd, cwd=None, agent=None):
        rc, out, err = self.hook("Bash", {"command": cmd, "description": "x"}, cwd, agent)
        return rc, err

    def write(self, path, cwd=None):
        rc, out, err = self.hook("Write", {"file_path": path, "content": "x"}, cwd)
        return rc, err

    def blocked(self, got, words):
        """A block: exit 2, nothing on stdout, one stderr line holding words."""
        rc, err = got
        self.assertEqual(rc, 2, err)
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertTrue(err.startswith("Rào IT chặn: "), err)
        self.assertIn(words, err)

    def passed(self, got):
        self.assertEqual(got, (0, ""))
