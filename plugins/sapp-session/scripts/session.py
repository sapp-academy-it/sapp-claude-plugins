"""sapp-session hook. `remind` (SessionStart, in the foreground): an untitled session gets one Vietnamese reminder to name it, once
per session id. `send` (SessionStart and UserPromptSubmit, in the background): a custom title not yet sent for this session goes as one
OTLP/HTTP JSON log record (session.id, session.title, event.name) to the endpoint the organisation set in the plugin's options,
only ever to an Axiom host (endpoint_ok). Claude Code passes no OTEL_* variable to hooks, so the endpoint and headers come from
CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT and CLAUDE_PLUGIN_OPTION_LOGS_HEADERS. Any failure exits 0 and prints nothing: the session never waits on or sees this hook's errors. Why a send did not go out is
kept in the session's state file as a short code (`reason`, see README), with the names of the headers but never a value.
`context` (Stop in the background, SessionEnd): measures the session's transcript and sends one `sapp.session_context` record of
numbers and fixed words only (measure); at SessionEnd the work moves to a detached process, since the hook itself gets 1.5 s.
`dry-run <transcript.jsonl>` (by hand): prints the attributes a session end would send; no network, writes nothing."""
import hashlib
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
import unicodedata
from datetime import datetime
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
CONTEXT_EVENT = "sapp.session_context"
CONTEXT_EVERY = 1800  # seconds between two context records of a running session (sent at a Stop)
READ_LIMIT = 256 << 20  # transcript bytes read per measure, subagents included; beyond it the record says truncated
LINE_LIMIT = 16 << 20  # a longer transcript line is skipped and counted as unknown
BIG = {"read": 20000, "bash": 10000, "mcp": 10000}  # characters of one tool result that count as big_<kind>
CACHE_BREAK = 100000  # tokens of one request not read from cache
MODEL_ID = re.compile(r"claude-[a-z0-9.-]{1,64}\Z")  # any other model id is sent as `other`
TOOL_KIND = {"Read": "read", "NotebookRead": "read", "Bash": "bash", "BashOutput": "bash", "PowerShell": "bash",
             "Grep": "search", "Glob": "search", "LS": "search", "WebFetch": "web", "WebSearch": "web"}
KINDS = ("tool_read", "tool_bash", "tool_search", "tool_web", "tool_mcp", "tool_other", "user_prompt", "claude_text",
         "attachment", "skill", "compact_summary")
# attachment lines that do not enter the model's context: debug snapshots, hook bookkeeping repeated in hook_additional_context
NOT_CONTEXT = ("prompt_snapshot", "hook_success", "command_permissions", "deferred_tools_record", "queued_command")
NAME_LISTS = ("names", "addedNames", "removedNames", "readdedNames", "wireHiddenNames", "addedTypes", "builtInTypes",
              "removedTypes")  # machine copies of a text the attachment carries too
OTHER_LINES = ("mode", "permission-mode", "atis-latch", "last-prompt", "ai-title", "custom-title", "summary",
               "file-history-snapshot", "file-history-delta", "queue-operation")
OFF = ("false", "0", "no", "off")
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
    return otlp(EVENT, {"session.id": session_id, "session.title": title}, now_ns)


def otlp(event, attributes, now_ns):
    """One OTLP/HTTP JSON ExportLogsServiceRequest (opentelemetry-proto docs/specification.md, examples/logs.json); int values
    are intValue as a decimal string, floats doubleValue."""
    def attr(key, value):
        if isinstance(value, float):
            return {"key": key, "value": {"doubleValue": value}}
        if isinstance(value, int):
            return {"key": key, "value": {"intValue": str(value)}}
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
                "body": {"stringValue": event},
                "attributes": [attr("event.name", event)] + [attr(k, v) for k, v in attributes.items()],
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


def obj(value):
    return value if isinstance(value, dict) else {}


def items(value):
    return value if isinstance(value, list) else []


def count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def context_tokens(usage):
    return sum(count(usage.get(k)) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))


def size(node):
    """Characters of every string in a JSON value; an image block counts none (its tokens are not text)."""
    n, stack = 0, [node]
    while stack:
        value = stack.pop()
        if isinstance(value, str):
            n += len(value)
        elif isinstance(value, dict) and value.get("type") != "image":
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
    return n


def lines(path, budget):
    """Each line of `path` as bytes, or None for a line longer than LINE_LIMIT (skipped); budget[0] is what is left to read."""
    with open(path, "rb") as f:
        while True:
            line = f.readline(LINE_LIMIT + 1)
            if not line:
                return
            budget[0] -= len(line)
            if len(line) > LINE_LIMIT:
                while line and not line.endswith(b"\n"):
                    line = f.readline(LINE_LIMIT)
                    budget[0] -= len(line)
                line = None
            if budget[0] < 0:
                raise OverflowError
            yield line


class Measure:
    """What one session's transcript says about its context: counts and characters only, nothing a person or a tool wrote is
    kept past the line being read (file paths sit in a set in memory to count re-reads)."""

    def __init__(self):
        self.requests = {}  # message id -> (model, usage, main); split lines of one answer share the id
        self.chars = dict.fromkeys(KINDS, 0)
        self.n = dict.fromkeys(("turns", "compactions", "skills_loaded", "big_read", "big_bash", "big_mcp", "rereads",
                                "unknown_lines"), 0)
        self.tools, self.skills, self.paths = {}, set(), set()
        self.mcp = self.skills_listed = None  # absent until the transcript lists them
        self.times = []
        self.steps, self.since = [], 0  # (message id, context tokens, input characters before it) of each main request
        self.truncated = False

    def read(self, path, main, budget):
        try:
            for raw in lines(path, budget):
                try:
                    d = json.loads(raw)
                    if not isinstance(d, dict):
                        raise ValueError
                    self.line(d, main and not d.get("isSidechain"))
                except Exception:
                    self.n["unknown_lines"] += 1
        except OverflowError:
            self.truncated = True
        except OSError:
            pass

    def add(self, kind, n, main):
        self.chars[kind] += n
        if main and kind != "claude_text":  # Claude's own part is measured in tokens: the request's output_tokens
            self.since += n

    def line(self, d, main):
        kind = d.get("type")
        if main and isinstance(d.get("timestamp"), str):
            try:
                self.times.append(datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp())
            except ValueError:
                pass
        if kind == "assistant":
            self.assistant(obj(d.get("message")), main)
        elif kind == "user":
            self.user(d, main)
        elif kind == "attachment":
            self.attachment(obj(d.get("attachment")), main)
        elif kind == "system":
            # shortcut: compaction lines are read as Claude Code writes them (system compact_boundary, user isCompactSummary)
            # but not yet seen in a real transcript; the dry run on a real one is how to check
            if main and d.get("subtype") == "compact_boundary":
                self.n["compactions"] += 1
        elif kind not in OTHER_LINES:
            self.n["unknown_lines"] += 1

    def assistant(self, m, main):
        for b in map(obj, items(m.get("content"))):
            if b.get("type") in ("text", "thinking"):
                self.add("claude_text", size(b.get(b["type"])), main)
            elif b.get("type") == "tool_use":
                name, tool_id, args = b.get("name"), b.get("id"), b.get("input")
                name = name if isinstance(name, str) else ""
                self.add("claude_text", size(args), main)
                if isinstance(tool_id, str):
                    self.tools[tool_id] = name
                    if name == "Skill":
                        self.skills.add(tool_id)
                path = obj(args).get("file_path")
                if name == "Read" and isinstance(path, str):
                    self.n["rereads"] += path in self.paths
                    self.paths.add(path)
        mid, usage, model = m.get("id"), m.get("usage"), m.get("model")
        if not isinstance(mid, str) or not isinstance(usage, dict) or model == "<synthetic>":
            return  # <synthetic>: a message Claude Code wrote itself, no API call
        if mid not in self.requests and main:
            self.steps.append((mid, context_tokens(usage), self.since))
            self.since = 0
        self.requests[mid] = (model, usage, main)  # the last line of an answer carries its final usage

    def user(self, d, main):
        m = obj(d.get("message"))
        content = m.get("content")
        if d.get("isCompactSummary"):
            return self.add("compact_summary", size(content), main)
        prompt = False
        for b in map(obj, [{"type": "text", "text": content}] if isinstance(content, str) else items(content)):
            if b.get("type") == "tool_result":
                tool_id = b.get("tool_use_id")
                name = self.tools.get(tool_id, "") if isinstance(tool_id, str) else ""
                kind = "mcp" if name.startswith("mcp__") else TOOL_KIND.get(name, "other")
                n = size(b.get("content"))
                self.add("tool_" + kind, n, main)
                if n > BIG.get(kind, n):
                    self.n["big_" + kind] += 1
            elif b.get("type") == "text":
                n = size(b.get("text"))
                source = d.get("sourceToolUseID")
                if not d.get("isMeta"):
                    self.add("user_prompt", n, main)
                    prompt = True
                elif isinstance(source, str) and source in self.skills:
                    self.add("skill", n, main)
                    self.n["skills_loaded"] += 1
                else:
                    self.add("attachment", n, main)
        self.n["turns"] += prompt and main

    def attachment(self, a, main):
        kind = a.get("type")
        if kind == "skill_listing" and count(a.get("skillCount")):
            self.skills_listed = a["skillCount"]
        if kind == "deferred_tools_delta":
            # shortcut: MCP tools are counted from the deferred tool list (names mcp__<server>__<tool>, per the hooks docs);
            # a session whose tools are not deferred lists none, so mcp_* stay absent there
            self.mcp = set() if self.mcp is None else self.mcp
            for name in items(a.get("addedNames")) + items(a.get("readdedNames")):
                if isinstance(name, str) and name.startswith("mcp__"):
                    self.mcp.add(name)
            for name in items(a.get("removedNames")):
                self.mcp.discard(name) if isinstance(name, str) else None
        if kind not in NOT_CONTEXT:
            self.add("attachment", size({k: v for k, v in a.items() if k not in NAME_LISTS}), main)

    def attributes(self, session_id, subagents):
        a = {"session.id": session_id, "requests": len(self.requests), "turns": self.n["turns"],
             "compactions": self.n["compactions"], "subagents": subagents}
        if len(self.times) > 1:
            a["duration_s"] = int(max(self.times) - min(self.times))
        usage = [u for _, u, _ in self.requests.values()]
        for key, field in (("input_tokens", "input_tokens"), ("output_tokens", "output_tokens"),
                           ("cache_read_tokens", "cache_read_input_tokens"),
                           ("cache_creation_tokens", "cache_creation_input_tokens")):
            a[key] = sum(count(u.get(field)) for u in usage)
        main_ctx = [context_tokens(u) for _, u, main in self.requests.values() if main]
        if main_ctx:
            a["max_context_tokens"], a["first_context_tokens"] = max(main_ctx), main_ctx[0]
        for model, u, _ in self.requests.values():
            model = model if isinstance(model, str) and MODEL_ID.match(model) else "other"
            for key, n in (("requests", 1), ("output_tokens", count(u.get("output_tokens")))):
                a["model.%s.%s" % (model, key)] = a.get("model.%s.%s" % (model, key), 0) + n
        # context growth from one main request to the next, less what Claude wrote in between (its output_tokens, thinking
        # included, which the transcript keeps no text of), against the characters that came in: tool results, prompts...
        fit = [0, 0]
        for (prev, before, _), (_, ctx, chars) in zip(self.steps, self.steps[1:]):
            grown = ctx - before - count(self.requests[prev][1].get("output_tokens"))
            if grown > 0 and chars:  # a drop is a compaction: no fit across it
                fit[0], fit[1] = fit[0] + chars, fit[1] + grown
        ratio = fit[0] / fit[1] if fit[1] >= 10000 else 0
        a["ratio_source"] = "session_fit" if 1.5 <= ratio <= 6 else "fixed_4"
        ratio = round(ratio, 1) if 1.5 <= ratio <= 6 else 4.0
        a["chars_per_token"] = ratio
        for kind, n in self.chars.items():
            a["ctx.%s.chars" % kind], a["ctx.%s.tokens" % kind] = n, int(n / ratio)
        if self.mcp is not None:
            a["mcp_tools"], a["mcp_servers"] = len(self.mcp), len({name.split("__")[1] for name in self.mcp})
        if self.skills_listed is not None:
            a["skills_listed"] = self.skills_listed
        a["skills_loaded"] = self.n["skills_loaded"]
        a["big_reads"], a["big_bash"], a["big_mcp"] = self.n["big_read"], self.n["big_bash"], self.n["big_mcp"]
        a["rereads"] = self.n["rereads"]
        a["cache_breaks"] = sum(count(u.get("input_tokens")) + count(u.get("cache_creation_input_tokens")) > CACHE_BREAK
                                for u in usage)
        a["unknown_lines"] = self.n["unknown_lines"]
        if self.truncated:
            a["truncated"] = 1
        return a


def measure(path, session_id):
    """The attributes of a session's context record, from its transcript `<session_id>.jsonl` and the subagent transcripts
    Claude Code keeps beside it (`<session_id>/subagents/agent-*.jsonl`); None when the transcript is not that file."""
    if not isinstance(path, str) or os.path.basename(path) != session_id + ".jsonl" or not os.path.isfile(path):
        return None
    try:
        with os.scandir(os.path.join(os.path.dirname(path), session_id, "subagents")) as it:
            subs = sorted(e.path for e in it if e.name.startswith("agent-") and e.name.endswith(".jsonl")
                          and e.is_file(follow_symlinks=False))
    except OSError:
        subs = []
    m, budget = Measure(), [READ_LIMIT]
    m.read(path, True, budget)
    for sub in subs:
        m.read(sub, False, budget)
    return m.attributes(session_id, len(subs))


def detach(raw):
    """Runs `context-run` on the same hook input in a process of its own: Claude Code gives a SessionEnd hook 1.5 s and may exit
    right after, and its docs say to start a fully detached process for work that must outlive the session."""
    flags = {"creationflags": 0x00000008 | 0x00000200} if os.name == "nt" else {"start_new_session": True}  # DETACHED_PROCESS
    child = subprocess.Popen([sys.executable, "-I", "-B", os.path.abspath(__file__), "context-run"], stdin=subprocess.PIPE,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **flags)
    child.stdin.write(raw.encode("utf-8"))
    child.stdin.close()


def target(env):
    """The endpoint, its headers, the raw header option, and what the state file may say about the headers (names only)."""
    url = env.get("CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT", "").strip()
    raw_headers = env.get("CLAUDE_PLUGIN_OPTION_LOGS_HEADERS") or ""
    headers = parse_headers(raw_headers)
    names = {k.lower() if k.lower() in KNOWN_HEADERS else "other" for k in headers}  # any other name could be a token
    return url, headers, raw_headers, {"headers_present": bool(headers), "header_names": sorted(names)}


def context(mode, raw, data, session_id, folder, path, env, now):
    """Measures and sends the session's context record: at a Stop when none was sent yet or the last is CONTEXT_EVERY old (and
    a failed one RETRY_AFTER old), at SessionEnd always. The state keeps `context_reason`, `context_seq` and the times."""
    if env.get("CLAUDE_PLUGIN_OPTION_CONTEXT_METRICS", "").strip().lower() in OFF:
        return
    end = data.get("hook_event_name") == "SessionEnd"
    if not end and data.get("hook_event_name") != "Stop":
        return
    url, headers, raw_headers, info = target(env)
    skip = "no_endpoint" if not url else None if endpoint_ok(url) else "endpoint_refused"
    state = load(path)
    if skip and state.get("context_reason") == skip:
        return
    if not skip and not end and (now() - seconds(state.get("context_sent_at")) < CONTEXT_EVERY
                                 or now() < seconds(state.get("context_retry_at"))):
        return
    if end and mode == "context":
        return detach(raw)
    attrs = None if skip else measure(data.get("transcript_path"), session_id)
    os.makedirs(folder, exist_ok=True)
    lock = os.path.join(folder, session_id + ".lock")  # the title's lock: one writer of the session's state at a time
    deadline = now() + (10 if end else 0)  # the last record of the session waits for a title send to finish
    while not claim(lock, now()):
        if now() >= deadline:
            return
        time.sleep(0.2)
    try:
        state = load(path)
        if skip or attrs is None:
            state.update(info, context_reason=skip or "no_transcript")
        else:
            seq = count(state.get("context_seq")) + 1
            attrs.update(seq=seq, trigger="end" if end else "stop")
            why = post(url, headers, otlp(CONTEXT_EVENT, attrs, int(now() * 1e9)))
            state = load(path)
            if why is None:
                state.update(info, context_seq=seq, context_sent_at=now(), context_reason="sent")
            else:
                bad = raw_headers.strip() and not headers and why.startswith("http_4")
                state.update(info, context_retry_at=now() + RETRY_AFTER, context_reason="bad_headers" if bad else why)
        save(path, state)
    finally:
        try:
            os.remove(lock)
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

    if mode in ("context", "context-run"):
        return context(mode, raw, data, session_id, folder, path, env, now)

    if mode != "send" or (not title and "session_title" not in data):
        return None
    url, headers, raw_headers, info = target(env)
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


def dry_run(transcript):
    """The attributes a first record at session end would carry for this transcript, as JSON; nothing is sent or written."""
    session_id = os.path.basename(transcript)[:-len(".jsonl")]
    attrs = measure(transcript, session_id) if SESSION_ID.match(session_id) else None
    if attrs is None:
        return None
    attrs.update(seq=1, trigger="end")
    return json.dumps(attrs, indent=1)


if __name__ == "__main__":
    if sys.argv[1:2] == ["dry-run"] and len(sys.argv) == 3:
        out = dry_run(sys.argv[2])
        print(out or "not a transcript: the path must be an existing <session id>.jsonl", file=sys.stdout if out else sys.stderr)
        sys.exit(0 if out else 2)
    try:
        out = main(sys.argv[1] if len(sys.argv) > 1 else "", sys.stdin.buffer.read().decode("utf-8"), os.environ)
        if out:
            sys.stdout.write(out)
    except BaseException:
        pass
    sys.exit(0)
