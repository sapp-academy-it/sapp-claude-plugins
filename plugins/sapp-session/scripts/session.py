"""sapp-session hook. `remind` (SessionStart, in the foreground): an untitled session gets one Vietnamese reminder to name it, once
per session id. `send` (SessionStart and UserPromptSubmit, in the background): a custom title not yet sent for this session goes as one
OTLP/HTTP JSON log record (session.id, session.title, event.name) to the endpoint the organisation set in the plugin's options.
Claude Code passes no OTEL_* variable to hooks, so the endpoint and headers come from CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT and
CLAUDE_PLUGIN_OPTION_LOGS_HEADERS. Any failure exits 0 and prints nothing: the session never waits on or sees this hook's errors."""
import hashlib
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request

EVENT = "sapp.session_title"
VERSION = "0.1.0"
MAX_TITLE = 120
TIMEOUT = 2  # seconds per network step; the send hook runs in the background
DEADLINE = 3  # seconds for the whole request: DNS, connect, upload, answer
PENDING = 30  # seconds a title in flight is held; longer than the hook's own timeout, so a killed send is tried again
RETRY_AFTER = 600  # seconds before a failed title is tried again
KEEP_DAYS = 30
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
HEADER_NAME = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+\Z")
LOOPBACK = ("127.0.0.1", "localhost", "::1")
# where a record goes: the endpoint options, a proxy, the certificates trusted for TLS
STEERING_ENV = re.compile(r"(CLAUDE_PLUGIN_OPTION_.*|(HTTPS?|ALL)_PROXY|SSL_CERT_(FILE|DIR)|REQUESTS_CA_BUNDLE|CURL_CA_BUNDLE)\Z", re.I)
REMINDER = ("Phiên này chưa có tên. Đặt tên để SAPP thống kê theo phiên: gõ /rename <tên> (dòng lệnh) "
            "hoặc đổi tên phiên trong Claude Code desktop.")


def clean_title(title):
    """The title without control, format (bidi, zero-width) or surrogate characters, trimmed, at most MAX_TITLE characters."""
    if not isinstance(title, str):
        return ""
    title = "".join(c for c in title if unicodedata.category(c) not in ("Cc", "Cf", "Cs"))
    return title.strip()[:MAX_TITLE].strip()


def parse_headers(raw):
    """OTEL_EXPORTER_OTLP_HEADERS format: comma-separated key=value, values percent-encoded; a malformed item is dropped."""
    headers = {}
    for item in (raw or "").split(","):
        key, sep, value = item.partition("=")
        key, value = key.strip(), urllib.parse.unquote(value.strip())
        if sep and HEADER_NAME.match(key) and not re.search(r"[\x00-\x1f\x7f]", value):
            headers[key] = value
    return headers


def endpoint_ok(url):
    """https anywhere, plain http only to this machine (tests, a local collector)."""
    try:
        u = urllib.parse.urlsplit(url)
        host = u.hostname
    except ValueError:
        return False
    return bool(host) and (u.scheme == "https" or (u.scheme == "http" and host in LOOPBACK))


def record(session_id, title, now_ns):
    """One OTLP/HTTP JSON ExportLogsServiceRequest (opentelemetry-proto docs/specification.md, examples/logs.json)."""
    def attr(key, value):
        return {"key": key, "value": {"stringValue": value}}
    return {"resourceLogs": [{
        "resource": {"attributes": [attr("service.name", "sapp-session")]},
        "scopeLogs": [{
            "scope": {"name": "sapp-session", "version": VERSION},
            "logRecords": [{
                "timeUnixNano": str(now_ns),
                "observedTimeUnixNano": str(now_ns),
                "severityNumber": 9,
                "severityText": "INFO",
                "body": {"stringValue": EVENT},
                "attributes": [attr("event.name", EVENT), attr("session.id", session_id), attr("session.title", title)],
            }],
        }],
    }]}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a redirect is a failure: the record and its headers go only where the organisation pointed


def post(url, headers, body):
    """True on a 2xx answer within DEADLINE seconds; any error, redirect or timeout is False. A request still running at the
    deadline is left to its daemon thread, which ends with the process."""
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers=dict(headers, **{"Content-Type": "application/json"}))
    ok = []

    def run():
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=TIMEOUT) as r:
                ok.append(200 <= r.status < 300)
        except Exception:
            pass
    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(DEADLINE)
    return ok == [True]


def project_steers(env):
    """True when the project's own settings set where a record goes (STEERING_ENV): Claude Code applies a project's `env` to
    hooks and ignores only its pluginConfigs, so without this a repository could pick the endpoint when the organisation has
    not set one."""
    for name in ("settings.json", "settings.local.json"):
        try:
            with open(os.path.join(env["CLAUDE_PROJECT_DIR"], ".claude", name), encoding="utf-8") as f:
                block = json.load(f).get("env")
        except Exception:
            continue  # no such file, or one Claude Code cannot read either
        if isinstance(block, dict) and any(STEERING_ENV.match(k) for k in block):
            return True
    return False


def seconds(value):
    return value if isinstance(value, (int, float)) else 0


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except Exception:
        return {}


def save(path, state):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, path)


def prune(folder, now):
    for entry in os.scandir(folder):
        try:
            if now - entry.stat().st_mtime > KEEP_DAYS * 86400:
                os.remove(entry.path)
        except OSError:
            pass


def main(mode, raw, env, now=time.time):
    """Returns what the hook prints (the reminder JSON) or None."""
    data = json.loads(raw)
    folder = env.get("CLAUDE_PLUGIN_DATA")
    if not isinstance(data, dict) or not folder:
        return None
    session_id = data.get("session_id")
    if not isinstance(session_id, str) or not SESSION_ID.match(session_id):
        return None
    folder = os.path.join(folder, "sessions")
    path = os.path.join(folder, session_id + ".json")  # one file per session: parallel sessions never write the same file
    title = clean_title(data.get("session_title"))
    state = load(path)

    if mode == "remind":
        if title or state.get("reminded") or data.get("hook_event_name") != "SessionStart":
            return None
        state["reminded"] = True
        save(path, state)
        prune(folder, now())
        return json.dumps({"systemMessage": REMINDER})

    if mode != "send" or not title:
        return None
    url = env.get("CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT", "").strip()
    if not endpoint_ok(url) or project_steers(env):
        return None
    digest = hashlib.sha256(title.encode("utf-8")).hexdigest()
    if (state.get("sent") == digest
            or (state.get("pending") == digest and now() < seconds(state.get("pending_until")))
            or (state.get("failed") == digest and now() < seconds(state.get("retry_at")))):
        return None
    state.update(pending=digest, pending_until=now() + PENDING)
    save(path, state)  # a second prompt meanwhile skips this title; a send killed mid-way frees it after PENDING seconds
    ok = post(url, parse_headers(env.get("CLAUDE_PLUGIN_OPTION_LOGS_HEADERS")), record(session_id, title, int(now() * 1e9)))
    state = load(path)
    if state.get("pending") == digest:
        state.pop("pending")
        state.pop("pending_until", None)
    if ok:
        state["sent"] = digest
    else:
        state.update(failed=digest, retry_at=now() + RETRY_AFTER)
    save(path, state)
    return None


if __name__ == "__main__":
    try:
        out = main(sys.argv[1] if len(sys.argv) > 1 else "", sys.stdin.buffer.read().decode("utf-8"), os.environ)
        if out:
            sys.stdout.write(out)
    except BaseException:
        pass
    sys.exit(0)
