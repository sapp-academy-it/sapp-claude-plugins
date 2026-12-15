"""sapp-session hook. `remind` (SessionStart, in the foreground): an untitled session gets one Vietnamese reminder to name it, once
per session id. `send` (SessionStart and UserPromptSubmit, in the background): a custom title not yet sent for this session goes as one
OTLP/HTTP JSON log record (session.id, session.title, event.name) to the endpoint the organisation set in the plugin's options,
only ever to an Axiom host (endpoint_ok). Claude Code passes no OTEL_* variable to hooks, so the endpoint and headers come from
CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT and CLAUDE_PLUGIN_OPTION_LOGS_HEADERS. Any failure exits 0 and prints nothing: the session never waits on or sees this hook's errors. Why a send did not go out is
kept in the session's state file as a short code (`reason`, see README), with the names of the headers but never a value."""
import hashlib
import json
import os
import re
import socket
import ssl
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

EVENT = "sapp.session_title"
VERSION = "0.1.0"
MAX_TITLE = 120
TIMEOUT = 2  # seconds per network step; the send hook runs in the background
DEADLINE = 3  # seconds for the whole request: DNS, connect, upload, answer
PENDING = 30  # seconds a send's lock holds; longer than the hook's own timeout, so a killed send is tried again
RETRY_AFTER = 600  # seconds before a failed title is tried again
KEEP_DAYS = 30
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
HEADER_NAME = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+\Z")
# the only header names the state file may name: an admin can paste a bare token into logs_headers, and it parses as a name
KNOWN_HEADERS = ("authorization", "x-axiom-dataset", "x-axiom-org-id", "x-api-key")
# Axiom's API host and its regional edge hosts, as axiom.co/docs/reference/edge-deployments lists them
AXIOM_HOSTS = ("api.axiom.co", "us-east-1.aws.edge.axiom.co", "eu-central-1.aws.edge.axiom.co")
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
    """Only https to one of AXIOM_HOSTS, on the default port, with no user info: whatever sets the option, the record and its
    headers (the ingest token) are addressed to Axiom's API. A proxy and trusted certificates set in the environment are still
    honoured (a company proxy must keep working), so they can see what is sent."""
    try:
        u = urllib.parse.urlsplit(url)
        host, port = u.hostname, u.port
    except ValueError:
        return False
    return u.scheme == "https" and "@" not in u.netloc and port in (None, 443) and host in AXIOM_HOSTS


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


def failure(error):
    """The reason code of a failed request: timeout, tls or network (an HTTP status is told apart by the caller)."""
    if isinstance(error, urllib.error.URLError):
        error = error.reason  # URLError wraps the cause; a raw ssl.SSLError has a `reason` of its own that is not one
    if isinstance(error, socket.timeout):
        return "timeout"
    return "tls" if isinstance(error, ssl.SSLError) else "network"


def post(url, headers, body):
    """None on a 2xx answer within DEADLINE seconds; otherwise why not: http_<status> (a redirect too), tls, timeout or network.
    A request still running at the deadline is left to its daemon thread, which ends with the process."""
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers=dict(headers, **{"Content-Type": "application/json"}))
    out = []

    def run():
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=TIMEOUT) as r:
                out.append(None if 200 <= r.status < 300 else "http_%d" % r.status)
        except urllib.error.HTTPError as e:
            out.append("http_%d" % e.code)
        except Exception as e:
            out.append(failure(e))
    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(DEADLINE)
    return out[0] if out else "timeout"


def claim(lock, now):
    """True when this process now holds `lock` (created atomically); a lock older than PENDING seconds is left by a send killed
    mid-way and is taken over by whichever process renames it first."""
    for _ in range(2):
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            try:
                if now - os.stat(lock).st_mtime < PENDING:
                    return False
                stale = "%s.%d.stale" % (lock, os.getpid())
                os.rename(lock, stale)
                if now - os.stat(stale).st_mtime < PENDING:
                    os.replace(stale, lock)  # another process took the stale lock between our stat and rename: give it back
                    return False
                os.remove(stale)
            except OSError:
                return False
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

    if mode != "send" or (not title and "session_title" not in data):
        return None
    url = env.get("CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT", "").strip()
    raw_headers = env.get("CLAUDE_PLUGIN_OPTION_LOGS_HEADERS") or ""
    headers = parse_headers(raw_headers)
    # what the state file says about the headers: names only, never a value
    names = {k.lower() if k.lower() in KNOWN_HEADERS else "other" for k in headers}  # any other name could be a token
    info = {"headers_present": bool(headers), "header_names": sorted(names)}
    skip = "no_title" if not title else "no_endpoint" if not url else None if endpoint_ok(url) else "endpoint_refused"
    digest = hashlib.sha256(title.encode("utf-8")).hexdigest()

    def due(state):
        if skip:  # a skip is written once: again only when the file says something else
            return any(state.get(k) != v for k, v in dict(info, reason=skip).items())
        if state.get("sent") == digest:
            return state.get("reason") != "sent"  # a skip was recorded after the send: only the reason is stale
        return not (state.get("failed") == digest and now() < seconds(state.get("retry_at")))
    if not due(state):
        return None
    os.makedirs(folder, exist_ok=True)
    lock = os.path.join(folder, session_id + ".lock")  # per session: one writer of the session's state at a time
    if not claim(lock, now()):
        return None  # another prompt of this session is sending; a newer title goes at the next prompt
    try:
        if not due(load(path)):
            return None  # sent while this process was starting
        if skip:
            state = load(path)
            state.update(info, reason=skip)
        elif load(path).get("sent") == digest:
            state = load(path)
            state.update(info, reason="sent")  # nothing to send again
        else:
            why = post(url, headers, record(session_id, title, int(now() * 1e9)))
            state = load(path)
            if why is None:
                state.update(info, sent=digest, reason="sent")
            else:
                # a logs_headers that gives no valid header is the likelier cause of a 4xx (a 401) than the answer itself
                bad = raw_headers.strip() and not headers and why.startswith("http_4")
                state.update(info, failed=digest, retry_at=now() + RETRY_AFTER, reason="bad_headers" if bad else why)
        save(path, state)
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass
    return None


if __name__ == "__main__":
    try:
        out = main(sys.argv[1] if len(sys.argv) > 1 else "", sys.stdin.buffer.read().decode("utf-8"), os.environ)
        if out:
            sys.stdout.write(out)
    except BaseException:
        pass
    sys.exit(0)
