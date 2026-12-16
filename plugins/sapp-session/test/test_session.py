"""The sapp-session hook (session.py, py.sh) on the real SessionStart / UserPromptSubmit stdin captured from Claude Code 2.1.332
(fixtures/README.md), against a local TLS server standing in for Axiom's OTLP endpoint."""
import http.server
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(TESTS), "scripts")
FIX = os.path.join(TESTS, "fixtures")
PY_SH = os.path.join(SCRIPTS, "py.sh")
sys.path.insert(0, SCRIPTS)

import session  # noqa: E402

SID = "4b444609-f15f-45ad-be79-a0e121bec083"  # the titled session in the fixtures
TITLE = "Báo cáo doanh thu tháng 12"
ENDPOINT = "https://api.axiom.co/v1/logs"
TITLE_SHA256 = "467ab17eba5d39eaafaae436e06d44681defbc686f4de8ddacc5d64c142f8385"
REMINDER = ('{"systemMessage": "Phi\\u00ean n\\u00e0y ch\\u01b0a c\\u00f3 t\\u00ean. \\u0110\\u1eb7t t\\u00ean \\u0111\\u1ec3 SAPP '
            'th\\u1ed1ng k\\u00ea theo phi\\u00ean: g\\u00f5 /rename <t\\u00ean> (d\\u00f2ng l\\u1ec7nh) ho\\u1eb7c \\u0111\\u1ed5i '
            't\\u00ean phi\\u00ean trong Claude Code desktop."}')


CERT_DIR = CERT = KEY = None


def setUpModule():
    """A throwaway self-signed certificate for api.axiom.co and *.axiom.co, which the tests trust through SSL_CERT_FILE."""
    global CERT_DIR, CERT, KEY
    CERT_DIR = tempfile.mkdtemp(prefix="sapp-session-cert-")
    CERT, KEY = os.path.join(CERT_DIR, "cert.pem"), os.path.join(CERT_DIR, "key.pem")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", KEY, "-out", CERT, "-days", "2",
                    "-subj", "/CN=api.axiom.co", "-addext", "subjectAltName=DNS:api.axiom.co,DNS:*.axiom.co"],
                   check=True, capture_output=True)


def tearDownModule():
    shutil.rmtree(CERT_DIR, True)


def fixture(name):
    with open(os.path.join(FIX, "hook", name + ".json"), encoding="utf-8") as f:
        return json.load(f)


class Endpoint:
    """A local stand-in for Axiom's OTLP endpoint, reached the way a real send goes: https to api.axiom.co through a CONNECT proxy
    (HTTPS_PROXY), TLS with a throwaway certificate for api.axiom.co and *.axiom.co (trusted through SSL_CERT_FILE). Records every
    tunnel target and every request; answers `status` after `delay` seconds; a 3xx points to `location`; `trickle` answers 200 one
    byte a second, so no single read ever times out."""

    def __init__(self, status=200, delay=0, location=None, trickle=False):
        self.requests, self.connects = [], []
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
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(CERT, KEY)
        self.server.socket = tls.wrap_socket(self.server.socket, server_side=True)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.proxy_socket = socket.socket()
        self.proxy_socket.bind(("127.0.0.1", 0))
        self.proxy_socket.listen(16)
        self.proxy = "http://127.0.0.1:%d" % self.proxy_socket.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                client, _ = self.proxy_socket.accept()
            except OSError:
                return
            threading.Thread(target=self._tunnel, args=(client,), daemon=True).start()

    def _tunnel(self, client):
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = client.recv(4096)
            if not chunk:
                return client.close()
            head += chunk
        self.connects.append(head.split(b" ")[1].decode())
        upstream = socket.create_connection(self.server.server_address)
        client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
        for a, b in ((client, upstream), (upstream, client)):
            threading.Thread(target=self._pipe, args=(a, b), daemon=True).start()

    @staticmethod
    def _pipe(a, b):
        try:
            while True:
                data = a.recv(65536)
                if not data:
                    break
                b.sendall(data)
        except OSError:
            pass
        for s in (a, b):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            s.close()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.proxy_socket.close()


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sapp-session-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ep = Endpoint()
        self.addCleanup(self.ep.close)
        self.env = {"CLAUDE_PLUGIN_DATA": self.tmp, "CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT": ENDPOINT,
                    "CLAUDE_PLUGIN_OPTION_LOGS_HEADERS": "Authorization=Bearer%20org-token,X-Axiom-Dataset=claude-logs"}
        # urllib and ssl read the proxy and the trusted certificates from the process environment, in this process and in py.sh
        unset = ("NO_PROXY", "no_proxy", "https_proxy", "all_proxy", "ALL_PROXY")  # an empty lowercase one would drop HTTPS_PROXY
        old = {k: os.environ.get(k) for k in unset + ("SSL_CERT_FILE", "HTTPS_PROXY")}
        for k in unset:
            os.environ.pop(k, None)
        os.environ["SSL_CERT_FILE"] = CERT
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in old.items()])
        self.route(self.ep)

    def route(self, endpoint_or_proxy):
        """Sends from now on go through this endpoint's proxy (or a bare proxy URL)."""
        os.environ["HTTPS_PROXY"] = getattr(endpoint_or_proxy, "proxy", endpoint_or_proxy)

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
        return subprocess.run([shutil.which("sh"), PY_SH, mode], input=raw, capture_output=True, env=e, timeout=30)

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
            "scopeLogs": [{"scope": {"name": "sapp-session", "version": "0.3.0"}, "logRecords": [{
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
        self.assertEqual(r["headers"]["Authorization"], "Bearer org-token")
        self.assertEqual(r["headers"]["X-Axiom-Dataset"], "claude-logs")
        self.assertEqual(self.ep.connects, ["api.axiom.co:443"])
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

    def test_an_endpoint_that_is_not_axiom_gets_nothing(self):
        for url in (None, "", "   ", "http://api.axiom.co/v1/logs", "https://api.axiom.co:8443/v1/logs",
                    "https://user@api.axiom.co/v1/logs", "https://api.axiom.co@evil.example/v1/logs",
                    "https://api.axiom.co\\@evil.example/v1/logs", "https://evilaxiom.co/v1/logs", "https://axiom.co/v1/logs",
                    "https://api.axiom.co.evil.example/v1/logs", "https://api.axiom.co./v1/logs", "https://127.0.0.1/v1/logs",
                    "https://[::1]/v1/logs", "https://api%2eaxiom.co/v1/logs", "file:///etc/passwd", "https://", "not a url",
                    "https://api.axiom.co:99999/v1/logs", "http://[::1", "https://status.axiom.co/v1/logs",
                    "https://www.axiom.co/v1/logs", "https://x.api.axiom.co/v1/logs", "https://eu-central-1.aws.edge.axiom.co.evil/"):
            env = dict(self.env)
            if url is None:
                del env["CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT"]
            else:
                env["CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT"] = url
            p = self.run_sh("send", fixture("prompt-titled"), env=env)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""), url)
        self.assertEqual((self.ep.connects, self.ep.requests), ([], []))
        self.assertEqual(os.listdir(os.path.join(self.tmp, "sessions")), [SID + ".json"])  # only the reason is written
        self.assertEqual(self.state()["reason"], "endpoint_refused")  # the last url of the loop

    def test_axiom_api_and_edge_endpoints_are_accepted(self):
        # the hosts of axiom.co/docs/reference/edge-deployments
        for url in (ENDPOINT, "https://API.Axiom.co/v1/logs", "https://api.axiom.co:443/v1/logs",
                    "https://us-east-1.aws.edge.axiom.co/v1/logs", "https://eu-central-1.aws.edge.axiom.co/v1/logs"):
            self.assertTrue(session.endpoint_ok(url), url)

    def test_a_rename_while_the_old_title_is_in_flight_sends_each_title_once(self):
        slow = Endpoint(delay=1.5)  # under the 2 s read timeout: the old title's send succeeds, last
        self.addCleanup(slow.close)
        self.route(slow)
        p = self.start_send()  # the old title, TITLE
        while not slow.requests:
            time.sleep(0.05)
        self.route(self.ep)  # the new title's send answers at once, before the old one does
        renamed = dict(fixture("prompt-titled"), session_title="Kế hoạch tuyển sinh")
        self.hook("send", renamed)  # the session's lock is held: this prompt skips, the next one sends
        p.wait(timeout=30)
        self.hook("send", renamed)
        self.hook("send", renamed)

        def titles(endpoint):
            return [json.loads(r["body"])["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["attributes"][2]["value"]
                    ["stringValue"] for r in endpoint.requests]
        self.assertEqual((titles(slow), titles(self.ep)), ([TITLE], ["Kế hoạch tuyển sinh"]))

    def test_failing_endpoint_exits_0_silently_and_retries_after_ten_minutes(self):
        bad = Endpoint(status=500)
        self.addCleanup(bad.close)
        self.route(bad)
        p = self.run_sh("send", fixture("prompt-titled"))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        self.assertEqual(len(bad.requests), 1)
        t = time.time()
        self.hook("send", fixture("prompt-titled"), now=lambda: t + 599)
        self.assertEqual(len(bad.requests), 1)
        self.hook("send", fixture("prompt-titled"), now=lambda: t + 601)
        self.assertEqual(len(bad.requests), 2)

    def test_unreachable_network_exits_0_silently(self):
        closed = socket.socket()
        closed.bind(("127.0.0.1", 0))
        port = closed.getsockname()[1]
        closed.close()
        self.route("http://127.0.0.1:%d" % port)
        p = self.run_sh("send", fixture("prompt-titled"))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))

    def test_hanging_endpoint_gives_up_within_3_seconds(self):
        slow = Endpoint(delay=5)
        self.addCleanup(slow.close)
        self.route(slow)
        start = time.monotonic()
        self.hook("send", fixture("prompt-titled"))
        self.assertLess(time.monotonic() - start, 3.5)
        self.assertEqual(len(slow.requests), 1)

    def test_redirect_is_not_followed(self):
        for status in (302, 307):
            hop = Endpoint(status=status, location="https://elsewhere.axiom.co/v1/logs")
            self.addCleanup(hop.close)
            self.route(hop)
            self.hook("send", dict(fixture("prompt-titled"), session_title="Tên %d" % status))
            self.assertEqual((hop.connects, len(hop.requests)), (["api.axiom.co:443"], 1), status)

    def test_a_trickling_endpoint_is_cut_at_the_overall_deadline(self):
        slow = Endpoint(trickle=True)
        self.addCleanup(slow.close)
        self.route(slow)
        start = time.monotonic()
        self.hook("send", fixture("prompt-titled"))
        self.assertLess(time.monotonic() - start, 4)
        state = self.state()
        self.assertEqual((state.get("sent"), state["failed"]), (None, TITLE_SHA256))
        self.assertIn("retry_at", state)

    def start_send(self):
        """session.py send in its own process, as the background hook runs it."""
        p = subprocess.Popen([sys.executable, "-I", os.path.join(SCRIPTS, "session.py"), "send"], stdin=subprocess.PIPE,
                             env=dict(os.environ, **self.env))
        p.stdin.write(json.dumps(fixture("prompt-titled")).encode())
        p.stdin.close()
        return p

    def test_a_send_killed_mid_request_is_tried_again_after_30_seconds(self):
        hang = Endpoint(delay=30)
        self.addCleanup(hang.close)
        self.route(hang)
        p = self.start_send()
        while not hang.requests:
            time.sleep(0.05)
        p.kill()
        p.wait()
        self.route(self.ep)
        t = time.time()
        self.hook("send", fixture("prompt-titled"), now=lambda: t + 5)
        self.assertEqual(self.ep.requests, [])
        self.hook("send", fixture("prompt-titled"), now=lambda: t + 31)
        self.assertEqual(len(self.ep.requests), 1)
        self.assertEqual(sorted(os.listdir(os.path.join(self.tmp, "sessions"))), [SID + ".json"])  # the lock is gone

    def test_sends_started_together_send_one_record(self):
        slow = Endpoint(delay=1)
        self.addCleanup(slow.close)
        self.route(slow)
        for p in [self.start_send() for _ in range(6)]:
            p.wait(timeout=30)
        self.assertEqual(len(slow.requests), 1)
        self.assertEqual(self.state()["sent"], TITLE_SHA256)

    def test_a_state_file_with_wrong_types_does_not_block_sending(self):
        os.makedirs(os.path.join(self.tmp, "sessions"))
        with open(os.path.join(self.tmp, "sessions", SID + ".json"), "w") as f:
            json.dump({"failed": TITLE_SHA256, "retry_at": "later", "sent": 5}, f)
        self.hook("send", fixture("prompt-titled"))
        self.assertEqual(len(self.ep.requests), 1)


class Reason(Case):
    """Why a send did not go out: a short code in the session's state file, with header names and never a value."""
    MARK = "SECRETMARK-9c1d"

    def bad_endpoint(self, **kw):
        ep = Endpoint(**kw)
        self.addCleanup(ep.close)
        self.route(ep)
        return ep

    def reason(self, name="prompt-titled", env=None):
        self.hook("send", fixture(name), env=env)
        return self.state()["reason"]

    def test_http_status_codes(self):
        for status in (400, 401, 403, 500):
            self.bad_endpoint(status=status)
            self.assertEqual(self.reason(), "http_%d" % status)
            self.assertEqual(self.state()["failed"], TITLE_SHA256)
            os.remove(os.path.join(self.tmp, "sessions", SID + ".json"))

    def test_a_redirect_is_its_status(self):
        self.bad_endpoint(status=302, location="https://elsewhere.axiom.co/v1/logs")
        self.assertEqual(self.reason(), "http_302")

    def test_network(self):
        closed = socket.socket()
        closed.bind(("127.0.0.1", 0))
        port = closed.getsockname()[1]
        closed.close()
        self.route("http://127.0.0.1:%d" % port)
        self.assertEqual(self.reason(), "network")

    def test_tls(self):
        other = os.path.join(self.tmp, "other.pem")  # a certificate that is not the endpoint's: the chain does not verify
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", os.path.join(self.tmp, "k.pem"),
                        "-out", other, "-days", "2", "-subj", "/CN=other.example"], check=True, capture_output=True)
        os.environ["SSL_CERT_FILE"] = other
        self.assertEqual(self.reason(), "tls")

    def test_timeout(self):
        self.bad_endpoint(delay=5)
        self.assertEqual(self.reason(), "timeout")

    def test_trickle_hits_the_deadline(self):
        self.bad_endpoint(trickle=True)
        self.assertEqual(self.reason(), "timeout")

    def test_bad_headers(self):
        self.bad_endpoint(status=401)  # unparseable headers draw a 401: the cause is told, not the answer
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_HEADERS="Bearer " + self.MARK)
        self.assertEqual(self.reason(env=env), "bad_headers")
        self.assertEqual((self.state()["headers_present"], self.state()["header_names"]), (False, []))

    def test_missing_headers_are_a_401_not_bad_headers(self):
        self.bad_endpoint(status=401)
        env = dict(self.env)
        del env["CLAUDE_PLUGIN_OPTION_LOGS_HEADERS"]
        self.assertEqual(self.reason(env=env), "http_401")
        self.assertEqual((self.state()["headers_present"], self.state()["header_names"]), (False, []))

    def test_no_endpoint(self):
        for url in ("", "   "):
            self.assertEqual(self.reason(env=dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT=url)), "no_endpoint")
            os.remove(os.path.join(self.tmp, "sessions", SID + ".json"))
        self.assertEqual(self.ep.requests, [])

    def test_endpoint_refused(self):
        for url in ("http://api.axiom.co/v1/logs", "https://evil.example/v1/logs", "not a url"):
            self.assertEqual(self.reason(env=dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT=url)), "endpoint_refused")
        self.assertEqual((self.ep.connects, self.ep.requests), ([], []))

    def test_no_title(self):
        for title in ("", "\x1b\u200b\n", ["x"]):
            self.hook("send", dict(fixture("prompt-titled"), session_title=title))
            self.assertEqual(self.state()["reason"], "no_title")
            os.remove(os.path.join(self.tmp, "sessions", SID + ".json"))
        self.assertEqual(self.ep.requests, [])

    def test_a_raw_ssl_error_is_tls_and_a_wrapped_one_too(self):
        err = ssl.SSLCertVerificationError(1, "certificate verify failed")
        err.reason = "CERTIFICATE_VERIFY_FAILED"  # what OpenSSL sets: a string of its own, not a wrapped cause
        self.assertEqual((session.failure(err), session.failure(urllib.error.URLError(err))), ("tls", "tls"))
        self.assertEqual((session.failure(socket.timeout()), session.failure(urllib.error.URLError(OSError()))),
                         ("timeout", "network"))

    def test_a_token_in_a_header_name_is_not_recorded(self):
        for raw in (self.MARK + "==", self.MARK + "=", "Authorization=x," + self.MARK + "=y"):
            self.hook("send", fixture("prompt-titled"), env=dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_HEADERS=raw))
            with open(os.path.join(self.tmp, "sessions", SID + ".json"), "rb") as f:
                self.assertNotIn(self.MARK.lower().encode(), f.read().lower(), raw)
            self.assertIn("other", self.state()["header_names"])
            os.remove(os.path.join(self.tmp, "sessions", SID + ".json"))

    def test_junk_headers_do_not_hide_a_network_failure(self):
        closed = socket.socket()
        closed.bind(("127.0.0.1", 0))
        port = closed.getsockname()[1]
        closed.close()
        self.route("http://127.0.0.1:%d" % port)
        self.assertEqual(self.reason(env=dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_HEADERS="Bearer x")), "network")

    def test_the_reason_goes_back_to_sent_when_the_endpoint_comes_back(self):
        self.assertEqual(self.reason(), "sent")
        self.assertEqual(self.reason(env=dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT="")), "no_endpoint")
        self.assertEqual(self.reason(), "sent")
        self.assertEqual(len(self.ep.requests), 1)  # not sent a second time
        self.assertEqual(self.state()["sent"], TITLE_SHA256)

    def test_success_is_sent_and_names_the_headers(self):
        self.assertEqual(self.reason(), "sent")
        state = self.state()
        self.assertEqual((state["sent"], state["headers_present"], state["header_names"]),
                         (TITLE_SHA256, True, ["authorization", "x-axiom-dataset"]))
        self.assertNotIn("failed", state)

    def test_a_later_success_replaces_the_failure_reason(self):
        self.bad_endpoint(status=401)
        self.assertEqual(self.reason(), "http_401")
        self.route(self.ep)
        t = time.time()
        self.hook("send", fixture("prompt-titled"), now=lambda: t + 601)
        self.assertEqual(self.state()["reason"], "sent")

    def test_a_skip_is_written_once_per_session(self):
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT="")
        self.hook("send", fixture("prompt-titled"), env=env)
        path = os.path.join(self.tmp, "sessions", SID + ".json")
        os.utime(path, (1, 1))
        self.hook("send", fixture("prompt-titled"), env=env)
        self.assertEqual(os.stat(path).st_mtime, 1)  # not rewritten
        self.hook("send", fixture("prompt-titled"), env=dict(env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT="http://x.example"))
        self.assertEqual(self.state()["reason"], "endpoint_refused")

    def test_a_skip_keeps_what_was_sent_and_the_retry_state(self):
        self.hook("send", fixture("prompt-titled"))
        self.hook("send", fixture("prompt-titled"), env=dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT=""))
        self.assertEqual((self.state()["sent"], self.state()["reason"]), (TITLE_SHA256, "no_endpoint"))

    def test_py_sh_starts_no_python_once_no_endpoint_is_recorded(self):
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        for tool in ("cat", "dirname", "sed", "grep", "touch"):
            os.symlink(shutil.which(tool), os.path.join(bin_dir, tool))
        probe = os.path.join(self.tmp, "probe")
        with open(os.path.join(bin_dir, "python3"), "w") as f:  # a Python that only notes it was started
            f.write('#!/bin/sh\ntouch "%s"\nexit 1\n' % probe)
        os.chmod(os.path.join(bin_dir, "python3"), 0o755)
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT="")

        def started():
            self.run_sh("send", fixture("prompt-titled"), env=env, path=bin_dir)
            seen = os.path.exists(probe)
            if seen:
                os.remove(probe)
            return seen
        self.assertTrue(started())  # nothing recorded yet: Python is asked
        self.hook("send", fixture("prompt-titled"), env=env)
        self.assertFalse(started())  # recorded: the shell stops before Python
        self.hook("send", fixture("prompt-titled"), env=dict(env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT="http://x.example"))
        self.assertTrue(started())  # the state says something else now

    def test_no_value_ever_lands_in_a_file_the_plugin_writes(self):
        secret_headers = "Authorization=Bearer%%20%s,X-Axiom-Dataset=%s,X-Api-Key=%s" % ((self.MARK,) * 3)
        secret_url = "https://user:%s@evil.example/v1/logs?token=%s" % (self.MARK, self.MARK)
        bad = Endpoint(status=401)
        self.addCleanup(bad.close)
        runs = [(self.ep, {}), (bad, {}), (bad, {"CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT": ""}),
                (bad, {"CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT": secret_url}),
                (bad, {"CLAUDE_PLUGIN_OPTION_LOGS_HEADERS": "Bearer " + self.MARK})]
        for i, (ep, extra) in enumerate(runs):
            self.route(ep)
            env = dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_HEADERS=secret_headers)
            env.update(extra)
            self.hook("send", dict(fixture("prompt-titled"), session_title="Tên %d" % i), env=env)
            self.run_sh("send", dict(fixture("prompt-titled"), session_title="Tên sh %d" % i), env=env)
        written = []
        for root, _, names in os.walk(self.tmp):
            written += [os.path.join(root, n) for n in names]
        self.assertTrue(written)
        for path in written:
            with open(path, "rb") as f:
                text = f.read()
            for needle in (self.MARK, "evil.example", "org-token"):
                self.assertNotIn(needle.encode().lower(), text.lower(), (path, needle))
        self.assertEqual(self.state()["header_names"], [])  # the last run's headers were not parseable


class Lock(unittest.TestCase):
    CLAIM = "import sys, time; sys.path.insert(0, %r); import session; print(session.claim(sys.argv[1], time.time()))" % SCRIPTS

    def test_a_stale_lock_another_process_took_over_meanwhile_stays_theirs(self):
        """Process A finds the lock stale; before A renames it, process B takes it over and holds a fresh lock. A must not
        take B's fresh lock: only one of them sends."""
        tmp = tempfile.mkdtemp(prefix="sapp-session-lock-")
        self.addCleanup(shutil.rmtree, tmp, True)
        lock = os.path.join(tmp, "s.lock")
        open(lock, "w").close()
        os.utime(lock, (time.time() - 60,) * 2)
        real_stat, other = os.stat, []

        def stat(path, *a, **kw):
            st = real_stat(path, *a, **kw)
            if not other:  # A has just seen the stale lock: B runs now, in its own process
                b = subprocess.run([sys.executable, "-I", "-c", self.CLAIM, lock], capture_output=True, text=True, timeout=30)
                other.append(b.stdout.strip())
            return st
        with mock.patch.object(session.os, "stat", stat):
            mine = session.claim(lock, time.time())
        self.assertEqual((other, mine), (["True"], False))
        self.assertEqual(os.listdir(tmp), ["s.lock"])
        self.assertLess(time.time() - os.stat(lock).st_mtime, 30)  # B's fresh lock is still in place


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
                 b"\xff\xfe{"]
        for raw in cases:
            for mode in ("remind", "send"):
                p = self.run_sh(mode, raw)
                self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""), (mode, raw))
        self.assertEqual(self.ep.requests, [])
        self.assertEqual(os.listdir(self.tmp), [])

    def test_a_title_that_is_not_a_string_records_no_title_and_sends_nothing(self):
        p = self.run_sh("send", dict(fixture("prompt-titled"), session_title=["x"]))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        self.assertEqual(self.ep.requests, [])
        self.assertEqual(self.state()["reason"], "no_title")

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
