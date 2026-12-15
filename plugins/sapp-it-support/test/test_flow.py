"""The skill's own commands, taken from SKILL.md as written, run one per call through the installed hook (as the it-support agent)
in a marked repo with a local bare origin and a fake gh: save, send with a new PR, and update from main pass the hook and do
the step; with no gh on PATH, the access check fails the way the skill's fallback row names. The repo path has spaces and
Vietnamese letters, and the agent stands in a subfolder."""
import json
import os
import re
import shutil
import subprocess

import support
from support import git

SKILL = os.path.join(support.PLUGIN, "skills", "it-support-steps", "SKILL.md")
BRANCH = "work/2026-12-15-bao-cao-tuan"


def sections():
    """{heading: [`git …` / `gh …` spans]} of SKILL.md, and its whole text."""
    with open(SKILL, encoding="utf-8") as f:
        text = f.read()
    out = {}
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        head, body = part.split("\n", 1)
        out[head.strip()] = [c for c in re.findall(r"`([^`\n]+)`", body) if re.match(r"^(git|gh) ", c)]
    return out, text


class Flow(support.Installed):
    def setUp(self):
        super().setUp()
        place = os.path.join(self.tmp, "Kho phòng ban")
        os.makedirs(place)
        os.rename(self.repo, os.path.join(place, "bán hàng"))
        self.repo = os.path.join(place, "bán hàng")
        self.sub = os.path.join(self.repo, "bao-cao")
        os.makedirs(self.sub)
        self.spans, self.text = sections()
        self.vals = {"<M>": "main", "<P>": support.REPO, "<chủ>": "hoasen-demo"}

    def cmd(self, section, prefix, **more):
        """The one span of section starting with prefix, its <…> filled in."""
        key = next(k for k in self.spans if k.startswith(section))
        found = [c for c in self.spans[key] if c.startswith(prefix)]
        self.assertEqual(len(found), 1, (section, prefix, found))
        c = found[0]
        for k, v in dict(self.vals, **more).items():
            c = c.replace(k, v)
        self.assertNotIn("<", c.replace("<chủ>", ""), c)
        return c

    def step(self, section, prefix, ok=True, env=None, **more):
        """Judge the command with the hook (it must pass silently), then run it; (rc, stdout, stderr)."""
        c = self.cmd(section, prefix, **more)
        self.assertEqual(self.bash(c, cwd=self.sub, agent=True), (0, ""), c)
        p = subprocess.run(["bash", "-c", c], cwd=self.sub, capture_output=True, text=True, env=env or self.env,
                           stdin=subprocess.DEVNULL)
        if ok:
            self.assertEqual(p.returncode, 0, (c, p.stderr))
        return p.returncode, p.stdout.strip(), p.stderr.strip()

    def prepare(self, env=None):
        self.vals["<R>"] = self.step("Chuẩn bị", "git rev-parse --show-toplevel", env=env)[1]
        self.assertEqual(self.vals["<R>"], self.repo)
        self.assertEqual(self.step("Chuẩn bị", "git -C \"<R>\" config --get remote.origin.url", env=env)[1],
                         support.ORIGIN_URL)
        self.vals["<B>"] = self.step("Chuẩn bị", "git -C \"<R>\" branch --show-current", env=env)[1]

    def save(self, env=None):
        with open(os.path.join(self.sub, "tuần 50.md"), "w", encoding="utf-8") as f:
            f.write("Doanh số tuần 50\n")
        self.assertTrue(self.step("Lưu việc", 'git -C "<R>" status --porcelain', env=env)[1])
        self.assertEqual(self.vals["<B>"], "main")  # on main: a new branch first
        self.step("Lưu việc", 'git -C "<R>" fetch origin', env=env)
        self.step("Lưu việc", 'git -C "<R>" switch --no-track -c', env=env, **{"<N>": BRANCH})
        self.vals["<B>"] = BRANCH
        self.step("Lưu việc", 'git -C "<R>" add -A', env=env)
        self.step("Lưu việc", 'git -C "<R>" commit -m', env=env,
                  **{"<mô tả việc bằng lời người dùng, một dòng>": "Thêm báo cáo tuần 50"})
        self.assertEqual(git(self.repo, "branch", "--show-current"), BRANCH)
        self.assertEqual(git(self.repo, "show", "--name-only", "--format=", "HEAD"), '"bao-cao/tu\\341\\272\\247n 50.md"')
        self.assertEqual(git(self.repo, "rev-parse", "main"), git(self.repo, "rev-parse", "origin/main"))

    def test_save_send_open_pr_and_update_from_main(self):
        self.gh({"api repos/%s --jq .full_name" % support.REPO: {"out": support.REPO + "\n"},
                 "api repos/%s/pulls?head=hoasen-demo:%s&state=open --jq .[].html_url" % (support.REPO, BRANCH): {"out": ""},
                 "api repos/%s/pulls -f base=main -f head=%s -f title=Báo cáo tuần 50 -f body=Thêm báo cáo tuần 50. "
                 "Không chạm vùng cần IT duyệt. --jq .html_url" % (support.REPO, BRANCH):
                     {"out": "https://github.com/%s/pull/7\n" % support.REPO}})
        self.prepare()
        self.assertEqual(self.step("Dò đường GitHub", "gh api \"repos")[1], support.REPO)
        self.save()
        # send: push the work branch, list the files, open the PR
        self.assertEqual(self.step("Gửi lên", 'git -C "<R>" status --porcelain')[1], "")
        self.step("Gửi lên", 'git -C "<R>" push -u origin')
        self.assertIn(BRANCH, git(self.origin, "for-each-ref", "--format=%(refname:short)", "refs/heads").split())
        self.assertEqual(git(self.origin, "rev-parse", "main"), git(self.repo, "rev-parse", "main"))
        self.assertEqual(self.step("Gửi lên", 'git -C "<R>" diff --name-only')[1], '"bao-cao/tu\\341\\272\\247n 50.md"')
        self.assertEqual(self.step("Gửi lên", 'gh api "repos/<P>/pulls?head=')[1], "")
        url = self.step("Gửi lên", 'gh api "repos/<P>/pulls" -f', **{"<tiêu đề ngắn>": "Báo cáo tuần 50",
                        "<việc này làm gì, vài dòng; có chạm vùng cần IT duyệt không, file nào>":
                        "Thêm báo cáo tuần 50. Không chạm vùng cần IT duyệt."})[1]
        self.assertEqual(url, "https://github.com/%s/pull/7" % support.REPO)
        # update from main: someone else changed main meanwhile
        other = os.path.join(self.tmp, "other")
        subprocess.run(["git", "clone", "-q", self.origin, other], check=True, capture_output=True)
        git(other, "-c", "user.name=B", "-c", "user.email=b@example.invalid", "commit", "-q", "--allow-empty", "-m", "news")
        git(other, "push", "-q", "origin", "main")
        self.assertEqual(self.step("Cập nhật", 'git -C "<R>" status --porcelain')[1], "")
        self.step("Cập nhật", 'git -C "<R>" fetch origin')
        self.step("Cập nhật", 'git -C "<R>" merge --no-edit')
        self.assertEqual(git(self.repo, "merge-base", "--is-ancestor", "origin/main", "HEAD", check=False), "")
        self.assertEqual(git(self.repo, "log", "-1", "--format=%s", "HEAD^2"), "news")

    def test_without_gh_the_access_check_takes_the_skills_fallback_row_and_saving_still_works(self):
        nogh = os.path.join(self.tmp, "nogh")
        os.makedirs(nogh)
        for prog in ("git", "sh", "bash", "python3", "dirname", "cat"):
            os.symlink(shutil.which(prog), os.path.join(nogh, prog))
        env = dict(self.env, PATH=nogh)
        self.prepare(env)
        rc, out, err = self.step("Dò đường GitHub", "gh api \"repos", ok=False, env=env)
        self.assertEqual(rc, 127)
        self.assertIn("not found", err)
        row = next(line for line in self.text.splitlines() if line.startswith("| `command not found`"))
        self.assertIn("Máy này chưa có GitHub CLI (gh) nên chưa gửi được lên GitHub", row)
        self.assertIn("công cụ GitHub sẵn có của phiên", row)
        self.save(env)
        self.assertEqual(self.gh_calls(), [])
