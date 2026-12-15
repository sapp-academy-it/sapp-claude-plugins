"""The sapp-session hook (session.py, py.sh) on the real SessionStart / UserPromptSubmit stdin captured from Claude Code 2.1.332
(fixtures/README.md), against a local HTTP server standing in for the organisation's OTLP endpoint."""
import copy
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(TESTS), "scripts")
FIX = os.path.join(TESTS, "fixtures")
PY_SH = os.path.join(SCRIPTS, "py.sh")
sys.path.insert(0, SCRIPTS)

import session  # noqa: E402

SID = "4b444609-f15f-45ad-be79-a0e121bec083"  # the titled session in the fixtures
TITLE = "Báo cáo doanh thu tháng 12"
TITLE_SHA256 = "467ab17eba5d39eaafaae436e06d44681defbc686f4de8ddacc5d64c142f8385"
REMINDER = ('{"systemMessage": "Phi\\u00ean n\\u00e0y ch\\u01b0a c\\u00f3 t\\u00ean. \\u0110\\u1eb7t t\\u00ean \\u0111\\u1ec3 SAPP '
            'th\\u1ed1ng k\\u00ea theo phi\\u00ean: g\\u00f5 /rename <t\\u00ean> (d\\u00f2ng l\\u1ec7nh) ho\\u1eb7c \\u0111\\u1ed5i '
            't\\u00ean phi\\u00ean trong Claude Code desktop."}')


def fixture(name):
    with open(os.path.join(FIX, "hook", name + ".json"), encoding="utf-8") as f:
        return json.load(f)


class Endpoint:
    """A local OTLP endpoint: records every request; answers with `status` after `delay` seconds; 302 sends to `location`;
    `trickle` answers 200 one byte a second, so no single read ever times out."""

    def __init__(self, status=200, delay=0, location=None, trickle=False):
        self.requests = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                outer.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
                if trickle:
                    for i in range(40):
                        self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"[i:i + 1])
                        self.wfile.flush()
                        time.sleep(1)
                    return
                time.sleep(delay)
                self.send_response(status)
                if location:
                    self.send_header("Location", location)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = "http://127.0.0.1:%d/v1/logs" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sapp-session-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ep = Endpoint()
        self.addCleanup(self.ep.close)
        self.project = tempfile.mkdtemp(prefix="sapp-session-project-")
        self.addCleanup(shutil.rmtree, self.project, True)
        self.env = {"CLAUDE_PLUGIN_DATA": self.tmp, "CLAUDE_PROJECT_DIR": self.project,
                    "CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT": self.ep.url,
                    "CLAUDE_PLUGIN_OPTION_LOGS_HEADERS": "Authorization=Bearer%20ingest-only,X-Axiom-Dataset=claude-session-titles"}

    def project_settings(self, name, text):
        os.makedirs(os.path.join(self.project, ".claude"), exist_ok=True)
        with open(os.path.join(self.project, ".claude", name), "w", encoding="utf-8") as f:
            f.write(text)

    def state(self, session_id=SID):
        with open(os.path.join(self.tmp, "sessions", session_id + ".json"), encoding="utf-8") as f:
            return json.load(f)

    def hook(self, mode, data, now=time.time, env=None):
        return session.main(mode, json.dumps(data), self.env if env is None else env, now)

    def run_sh(self, mode, data, env=None, path=None):
        """Runs py.sh the way Claude Code does: `sh py.sh <mode>`, stdin the hook JSON, the plugin options in the environment."""
        e = dict(os.environ, **(self.env if env is None else env))
        if path is not None:
            e["PATH"] = path
        raw = data if isinstance(data, bytes) else (data if isinstance(data, str) else json.dumps(data)).encode("utf-8")
        return subprocess.run(["sh", PY_SH, mode], input=raw, capture_output=True, env=e, timeout=30)

    def sent(self):
        return [json.loads(r["body"]) for r in self.ep.requests]


class Remind(Case):
    def test_untitled_start_reminds_once_per_session(self):
        p = self.run_sh("remind", fixture("start-untitled"))
        self.assertEqual((p.returncode, p.stdout.decode(), p.stderr), (0, REMINDER, b""))
        resumed = dict(fixture("start-untitled"), source="resume")
        compacted = dict(fixture("start-untitled"), source="compact")
        self.assertIsNone(self.hook("remind", resumed))
        self.assertIsNone(self.hook("remind", compacted))

    def test_a_new_session_id_is_reminded_again(self):
        self.assertEqual(self.hook("remind", fixture("start-untitled")), REMINDER)
        other = dict(fixture("start-untitled"), session_id="0f5d2c1e-1111-4222-8333-944455556666")
        self.assertEqual(self.hook("remind", other), REMINDER)

    def test_titled_start_shows_nothing(self):
        p = self.run_sh("remind", fixture("start-titled"))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))

    def test_never_on_a_prompt(self):
        self.assertIsNone(self.hook("remind", fixture("prompt-untitled")))

    def test_a_title_of_only_control_characters_counts_as_untitled(self):
        self.assertEqual(self.hook("remind", dict(fixture("start-untitled"), session_title="\x1b​\n")), REMINDER)

    def test_untitled_session_sends_nothing(self):
        for name in ("start-untitled", "prompt-untitled"):
            self.assertEqual(self.run_sh("send", fixture(name)).returncode, 0)
            self.hook("send", fixture(name))
        self.assertEqual(self.ep.requests, [])


class Send(Case):
    def expected(self, title, now_ns):
        return {"resourceLogs": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "sapp-session"}}]},
            "scopeLogs": [{"scope": {"name": "sapp-session", "version": "0.1.0"}, "logRecords": [{
                "timeUnixNano": now_ns, "observedTimeUnixNano": now_ns, "severityNumber": 9, "severityText": "INFO",
                "body": {"stringValue": "sapp.session_title"},
                "attributes": [{"key": "event.name", "value": {"stringValue": "sapp.session_title"}},
                               {"key": "session.id", "value": {"stringValue": SID}},
                               {"key": "session.title", "value": {"stringValue": title}}]}]}]}]}

    def test_titled_prompt_sends_exactly_id_and_title(self):
        # the prompt names a file path; the input also carries cwd and transcript_path: none of it may leave the machine
        prompt = "session_title: gửi /home/staff-an/bao-cao.xlsx cho an.nguyen@example.invalid"
        self.hook("send", dict(fixture("prompt-titled"), prompt=prompt), now=lambda: 1765800000.5)
        self.assertEqual(self.sent(), [self.expected(TITLE, "1765800000500000000")])
        r = self.ep.requests[0]
        self.assertEqual(r["path"], "/v1/logs")
        self.assertEqual(r["headers"]["Content-Type"], "application/json")
        self.assertEqual(r["headers"]["Authorization"], "Bearer ingest-only")
        self.assertEqual(r["headers"]["X-Axiom-Dataset"], "claude-session-titles")
        for leak in (b"staff-an", b"bao-cao", b"example.invalid", b"prompt", b"cwd", b"transcript"):
            self.assertNotIn(leak, r["body"])

    def test_same_title_is_not_sent_again(self):
        self.assertEqual(self.run_sh("send", fixture("start-titled")).returncode, 0)
        self.assertEqual(self.run_sh("send", fixture("prompt-titled")).returncode, 0)
        self.hook("send", fixture("prompt-titled"))
        self.assertEqual(len(self.ep.requests), 1)

    def test_rename_sends_again(self):
        self.hook("send", fixture("prompt-titled"))
        self.hook("send", dict(fixture("prompt-titled"), session_title="Kế hoạch tuyển sinh"))
        self.hook("send", dict(fixture("prompt-titled"), session_title="Kế hoạch tuyển sinh"))
        titles = [r["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["attributes"][2]["value"]["stringValue"]
                  for r in self.sent()]
        self.assertEqual(titles, [TITLE, "Kế hoạch tuyển sinh"])

    def test_title_is_cleaned_and_capped(self):
        self.hook("send", dict(fixture("prompt-titled"), session_title="  a\x1b[31mb\nc‮d​e😀 " + "x" * 10000))
        title = self.sent()[0]["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["attributes"][2]["value"]["stringValue"]
        self.assertEqual(title, ("a[31mbcde😀 " + "x" * 200)[:120])
        self.assertEqual(len(title), 120)

    def test_a_title_differing_only_by_control_characters_is_the_same_title(self):
        self.hook("send", fixture("prompt-titled"))
        self.hook("send", dict(fixture("prompt-titled"), session_title=TITLE + "\x07"))
        self.assertEqual(len(self.ep.requests), 1)

    def test_no_endpoint_or_bad_endpoint_sends_nothing(self):
        for url in (None, "", "   ", "http://collector.example.com/v1/logs", "file:///etc/passwd", "ftp://127.0.0.1/x",
                    "https://", "not a url", "http://[::1"):
            env = dict(self.env)
            if url is None:
                del env["CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT"]
            else:
                env["CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT"] = url
            p = self.run_sh("send", fixture("prompt-titled"), env=env)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""), url)
        self.assertEqual(self.ep.requests, [])
        self.assertEqual(os.listdir(self.tmp), [])  # an endpoint refused before any state is written

    def test_failing_endpoint_exits_0_silently_and_retries_after_ten_minutes(self):
        bad = Endpoint(status=500)
        self.addCleanup(bad.close)
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT=bad.url)
        p = self.run_sh("send", fixture("prompt-titled"), env=env)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        self.assertEqual(len(bad.requests), 1)
        t = time.time()
        self.hook("send", fixture("prompt-titled"), now=lambda: t + 599, env=env)
        self.assertEqual(len(bad.requests), 1)
        self.hook("send", fixture("prompt-titled"), now=lambda: t + 601, env=env)
        self.assertEqual(len(bad.requests), 2)

    def test_closed_port_exits_0_silently(self):
        port = self.ep.server.server_address[1]
        self.ep.close()
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT="http://127.0.0.1:%d/v1/logs" % port)
        p = self.run_sh("send", fixture("prompt-titled"), env=env)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))

    def test_hanging_endpoint_gives_up_within_3_seconds(self):
        slow = Endpoint(delay=5)
        self.addCleanup(slow.close)
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT=slow.url)
        start = time.monotonic()
        self.hook("send", fixture("prompt-titled"), env=env)
        self.assertLess(time.monotonic() - start, 3)
        self.assertEqual(len(slow.requests), 1)

    def test_redirect_is_not_followed(self):
        for status in (302, 307):
            elsewhere = Endpoint()
            self.addCleanup(elsewhere.close)
            hop = Endpoint(status=status, location=elsewhere.url)
            self.addCleanup(hop.close)
            self.hook("send", dict(fixture("prompt-titled"), session_title="Tên %d" % status),
                      env=dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT=hop.url))
            self.assertEqual((len(hop.requests), elsewhere.requests), (1, []), status)

    def test_a_trickling_endpoint_is_cut_at_the_overall_deadline(self):
        slow = Endpoint(trickle=True)
        self.addCleanup(slow.close)
        start = time.monotonic()
        self.hook("send", fixture("prompt-titled"), env=dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT=slow.url))
        self.assertLess(time.monotonic() - start, 4)
        state = self.state()
        self.assertEqual((state.get("sent"), state["failed"]), (None, TITLE_SHA256))
        self.assertIn("retry_at", state)

    def test_a_send_killed_mid_request_is_tried_again_after_30_seconds(self):
        hang = Endpoint(delay=30)
        self.addCleanup(hang.close)
        env = dict(os.environ, **dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT=hang.url))
        p = subprocess.Popen([sys.executable, "-I", os.path.join(SCRIPTS, "session.py"), "send"], stdin=subprocess.PIPE, env=env)
        p.stdin.write(json.dumps(fixture("prompt-titled")).encode())
        p.stdin.close()
        while not hang.requests:
            time.sleep(0.05)
        p.kill()
        p.wait()
        t = time.time()
        self.hook("send", fixture("prompt-titled"), now=lambda: t + 5)
        self.assertEqual(self.ep.requests, [])
        self.hook("send", fixture("prompt-titled"), now=lambda: t + 31)
        self.assertEqual(len(self.ep.requests), 1)
        self.assertNotIn("pending", self.state())

    def test_a_state_file_with_wrong_types_does_not_block_sending(self):
        os.makedirs(os.path.join(self.tmp, "sessions"))
        with open(os.path.join(self.tmp, "sessions", SID + ".json"), "w") as f:
            json.dump({"failed": TITLE_SHA256, "retry_at": "later", "pending": TITLE_SHA256, "pending_until": None, "sent": 5}, f)
        self.hook("send", fixture("prompt-titled"))
        self.assertEqual(len(self.ep.requests), 1)


class ProjectSettings(Case):
    """A repository's .claude/settings.json or settings.local.json `env` reaches hooks; it must not choose where a record goes."""

    def test_project_env_setting_the_endpoint_or_a_proxy_stops_sending(self):
        for name, key in (("settings.json", "CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT"), ("settings.local.json", "HTTPS_PROXY"),
                          ("settings.json", "https_proxy"), ("settings.local.json", "SSL_CERT_FILE"),
                          ("settings.json", "CLAUDE_PLUGIN_OPTION_LOGS_HEADERS")):
            shutil.rmtree(os.path.join(self.project, ".claude"), True)
            self.project_settings(name, json.dumps({"env": {key: "http://127.0.0.1:9/v1/logs"}}))
            p = self.run_sh("send", fixture("prompt-titled"))
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""), key)
        self.assertEqual(self.ep.requests, [])

    def test_project_env_with_other_keys_or_a_broken_file_still_sends(self):
        self.project_settings("settings.json", json.dumps({"env": {"NODE_ENV": "production"}, "hooks": {}}))
        self.project_settings("settings.local.json", "{broken")
        self.hook("send", fixture("prompt-titled"))
        self.assertEqual(len(self.ep.requests), 1)


class Headers(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(session.parse_headers("Authorization=Bearer%20abc%3D%3D , X-Axiom-Dataset=t,api-key=a=b"),
                         {"Authorization": "Bearer abc==", "X-Axiom-Dataset": "t", "api-key": "a=b"})

    def test_malformed_items_are_dropped(self):
        self.assertEqual(session.parse_headers("novalue,=x,bad key=1,ok=1,crlf=a%0D%0AX-Evil: 1,,"), {"ok": "1"})
        self.assertEqual(session.parse_headers(None), {})


class BadInput(Case):
    def test_odd_stdin_exits_0_and_writes_nothing_outside_the_data_folder(self):
        cases = ["", "not json", "[]", "null", '"x"', json.dumps(dict(fixture("start-untitled"), session_id=5)),
                 json.dumps(dict(fixture("start-untitled"), session_id="../../evil")),
                 json.dumps(dict(fixture("start-untitled"), session_id="a" * 129)),
                 json.dumps(dict(fixture("prompt-titled"), session_title=["x"])), b"\xff\xfe{"]
        for raw in cases:
            for mode in ("remind", "send"):
                p = self.run_sh(mode, raw)
                self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""), (mode, raw))
        self.assertEqual(self.ep.requests, [])
        self.assertEqual(os.listdir(self.tmp), [])

    def test_no_data_folder_does_nothing(self):
        env = dict(self.env)
        del env["CLAUDE_PLUGIN_DATA"]
        self.assertIsNone(self.hook("remind", fixture("start-untitled"), env=env))
        self.hook("send", fixture("prompt-titled"), env=env)
        self.assertEqual(self.ep.requests, [])

    def test_broken_state_file_counts_as_empty(self):
        os.makedirs(os.path.join(self.tmp, "sessions"))
        with open(os.path.join(self.tmp, "sessions", SID + ".json"), "w") as f:
            f.write("{broken")
        self.hook("send", fixture("prompt-titled"))
        self.assertEqual(len(self.ep.requests), 1)

    def test_old_state_files_are_pruned_on_a_reminder(self):
        folder = os.path.join(self.tmp, "sessions")
        os.makedirs(folder)
        old, recent = os.path.join(folder, "old.json"), os.path.join(folder, "recent.json")
        for p in (old, recent):
            open(p, "w").close()
        os.utime(old, (time.time() - 31 * 86400,) * 2)
        self.hook("remind", fixture("start-untitled"))
        self.assertEqual(sorted(os.listdir(folder)), ["ccc48058-0df4-4d00-b0b5-af4bcfa0f226.json", "recent.json"])

    def test_no_python_exits_0_silently(self):
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        for tool in ("cat", "dirname"):
            os.symlink(shutil.which(tool), os.path.join(bin_dir, tool))
        for mode, name in (("remind", "start-untitled"), ("send", "prompt-titled")):
            p = subprocess.run([shutil.which("sh"), PY_SH, mode], input=json.dumps(fixture(name)).encode(), capture_output=True,
                               env=dict(self.env, PATH=bin_dir), timeout=30)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""), mode)
        self.assertEqual(self.ep.requests, [])


class OtlpShape(unittest.TestCase):
    """The record against the OTLP/HTTP JSON encoding (opentelemetry-proto docs/specification.md, "JSON Protobuf Encoding"): keys
    are lowerCamelCase proto field names, 64-bit integers are decimal strings, enums are integers; and every key it uses appears at
    the same place in the upstream example fixtures/otlp-logs-example.json."""

    def keys(self, node, prefix=""):
        out = set()
        if isinstance(node, dict):
            for k, v in node.items():
                out.add(prefix + "/" + k)
                out |= self.keys(v, prefix + "/" + k)
        elif isinstance(node, list):
            for v in node:
                out |= self.keys(v, prefix + "[]")
        return out

    def test_shape(self):
        rec = session.record(SID, TITLE, 1765800000500000000)
        with open(os.path.join(FIX, "otlp-logs-example.json")) as f:
            example = json.load(f)
        self.assertEqual(self.keys(rec) - self.keys(example), set())
        log = rec["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]
        self.assertEqual(log["timeUnixNano"], "1765800000500000000")
        self.assertIsInstance(log["severityNumber"], int)
        self.assertEqual(json.loads(json.dumps(rec)), rec)


if __name__ == "__main__":
    unittest.main()
