"""Test helpers: a throwaway git repo with a local bare origin, the setup installed into it, and a fake `gh` on PATH that answers
from a table (fixtures captured from the real gh, see fixtures/README.md) and logs every call."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(TESTS)
SKILL = os.path.dirname(SCRIPTS)
TOOLING = os.path.join(SKILL, "assets", "tooling")
FIX = os.path.join(TESTS, "fixtures")
for p in (TOOLING, SCRIPTS):
    if p not in sys.path:
        sys.path.insert(0, p)

import bootstrap  # noqa: E402

HEAD = "668d54b01503d5ec9f78399b642f92507f676880"  # the head sha in the captured PR fixtures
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


def org(**kw):
    c = {"language": "vi", "it_reviewers": ["it-reviewer-1"], "it_team": "hoasen-demo/it",
         "it_contact": "nhóm chat \"IT hỗ trợ\"", "extra_dangerous_paths": ["agent-config/tools/**"]}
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

    def install(self, **kw):
        """Write the setup into the repo and commit it on main (test setup only; the real skill opens a PR)."""
        o = org(**kw)
        for rel, _, new in bootstrap.changes(self.repo, bootstrap.render(self.repo, o, "main")):
            p = os.path.join(self.repo, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write(new)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "setup")
        git(self.repo, "push", "-q", "origin", "main")
        return o
