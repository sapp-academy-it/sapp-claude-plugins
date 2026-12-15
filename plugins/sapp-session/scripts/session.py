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
import time
import unicodedata
import urllib.parse
import urllib.request

EVENT = "sapp.session_title"
VERSION = "0.1.0"
MAX_TITLE = 120
TIMEOUT = 2  # seconds per network step; the send hook runs in the background
RETRY_AFTER = 600  # seconds before a failed title is tried again
KEEP_DAYS = 30
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
HEADER_NAME = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+\Z")
LOOPBACK = ("127.0.0.1", "localhost", "::1")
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
    """True on a 2xx answer; any error, redirect or timeout is False."""
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers=dict(headers, **{"Content-Type": "application/json"}))
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=TIMEOUT) as r:
            return 200 <= r.status < 300
    except Exception:
        return False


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
    if not endpoint_ok(url):
        return None
    digest = hashlib.sha256(title.encode("utf-8")).hexdigest()
    if state.get("sent") == digest or (state.get("failed") == digest and now() < state.get("retry_at", 0)):
        return None
    state.update(sent=digest)
    save(path, state)  # marked before the POST, so a second prompt in flight does not send the same title again
    if not post(url, parse_headers(env.get("CLAUDE_PLUGIN_OPTION_LOGS_HEADERS")), record(session_id, title, int(now() * 1e9))):
        state = load(path)
        if state.get("sent") == digest:
            del state["sent"]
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
