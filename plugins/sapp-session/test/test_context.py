"""The context record (session.py `context`, `measure`, `dry-run`) on a real Claude Code 2.1.290 transcript with its text replaced
(fixtures/transcript, fixtures/README.md), against the same local stand-in for Axiom as test_session."""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import test_session
from test_session import ENDPOINT, PY_SH, SCRIPTS, Case, Endpoint, session

SID = "5e5510a0-0c7a-4e11-8c0d-0000000000f1"
TRANSCRIPTS = os.path.join(test_session.FIX, "transcript")
MARK = "zzleakzz"
# the fixture measured; the token and request numbers were counted again with grep and jq over the fixture (PR body)
FIXTURE = {
    "session.id": SID, "requests": 33, "turns": 2, "compactions": 0, "subagents": 1, "duration_s": 389,
    "input_tokens": 88, "output_tokens": 31135, "cache_read_tokens": 2318360, "cache_creation_tokens": 134545,
    "max_context_tokens": 123863, "first_context_tokens": 40527,
    "models": {"claude-opus-5-5": {"requests": 31, "output_tokens": 31133},
               "claude-haiku-4-5-20251001": {"requests": 2, "output_tokens": 2}},
    # the subagent's meta (fake, real shape) points at the main transcript's Agent call that names `model: haiku`
    "agents": {"claude-haiku-4-5-20251001": {"calls": 1, "named": 1, "unnamed": 0, "unnamed_custom": 0, "skill": 0,
                                             "no_skill": 1}},
    "reads": {"turn_max": 1, "total": 1, "session": 1},
    "ratio_source": "session_fit", "chars_per_token": 2.2,
    "ctx": {"tool_read": {"chars": 23016, "tokens": 10461}, "tool_bash": {"chars": 61448, "tokens": 27930},
            "tool_search": {"chars": 0, "tokens": 0}, "tool_web": {"chars": 0, "tokens": 0},
            "tool_mcp": {"chars": 0, "tokens": 0}, "tool_other": {"chars": 2848, "tokens": 1294},
            "user_prompt": {"chars": 7986, "tokens": 3629}, "claude_text": {"chars": 27932, "tokens": 12696},
            "attachment": {"chars": 54175, "tokens": 24624}, "skill": {"chars": 22896, "tokens": 10407},
            "compact_summary": {"chars": 0, "tokens": 0}},
    "skills_listed": 36, "skills_loaded": 2, "big_reads": 0, "big_bash": 2, "big_mcp": 0,
    "rereads": 1, "cache_breaks": 0, "unknown_lines": 0}


def setUpModule():
    test_session.setUpModule()


def tearDownModule():
    test_session.tearDownModule()


def read_lines(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


MAIN = read_lines(os.path.join(TRANSCRIPTS, SID + ".jsonl"))


def first(pred):
    return copy.deepcopy(next(d for d in MAIN if pred(d)))


def tool_use(name, args, tool_id, msg_id, model="claude-opus-5-5", usage=None):
    """A real assistant tool_use line with its call, message id and usage replaced."""
    d = first(lambda d: d["type"] == "assistant" and d["message"]["content"][0]["type"] == "tool_use")
    d["message"].update(id=msg_id, model=model, content=[{"type": "tool_use", "id": tool_id, "name": name, "input": args}])
    if usage:
        d["message"]["usage"].update(usage)
    return d


def tool_result(tool_id, text):
    d = first(lambda d: d["type"] == "user" and isinstance(d["message"]["content"], list)
              and d["message"]["content"][0]["type"] == "tool_result")
    d["message"]["content"] = [{"type": "tool_result", "tool_use_id": tool_id, "content": text}]
    d["toolUseResult"] = {"stdout": text}
    return d


def prompt(text):
    d = first(lambda d: d.get("promptSource") == "typed")
    d["message"]["content"] = text
    return d


def write(folder, lines, session_id=SID, subagents=(), metas=()):
    """metas[i] is agent-<i>.meta.json: a dict as JSON, a str as is, None for no file."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, session_id + ".jsonl")
    with open(path, "w", encoding="utf-8") as f:
        f.writelines((x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)) + "\n" for x in lines)
    for i, sub in enumerate(subagents):
        os.makedirs(os.path.join(folder, session_id, "subagents"), exist_ok=True)
        with open(os.path.join(folder, session_id, "subagents", "agent-%d.jsonl" % i), "w", encoding="utf-8") as f:
            f.writelines(json.dumps(x) + "\n" for x in sub)
    for i, m in enumerate(metas):
        if m is not None:
            with open(os.path.join(folder, session_id, "subagents", "agent-%d.meta.json" % i), "w", encoding="utf-8") as f:
                f.write(m if isinstance(m, str) else json.dumps(m))
    return path


def decode(v):
    if "kvlistValue" in v:
        return {a["key"]: decode(a["value"]) for a in v["kvlistValue"]["values"]}
    return int(v["intValue"]) if "intValue" in v else v.get("doubleValue", v.get("stringValue"))


def sent_attrs(body):
    return {a["key"]: decode(a["value"]) for a in body["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["attributes"]}


def leaves(value):
    return [x for v in value.values() for x in leaves(v)] if isinstance(value, dict) else [value]


class ContextCase(Case):
    def setUp(self):
        super().setUp()
        self.transcript = os.path.join(TRANSCRIPTS, SID + ".jsonl")

    def state(self, session_id=SID):
        return super().state(session_id)

    def data(self, event="Stop", **kw):
        return dict({"session_id": SID, "transcript_path": self.transcript, "cwd": "/home/staff-an/du-an",
                     "hook_event_name": event}, **kw)

    def run_ctx(self, event="Stop", now=time.time, env=None, **kw):
        """The hook's work as it runs in the background (`context-run`: what a Stop does in place and SessionEnd's child does)."""
        return session.main("context-run", json.dumps(self.data(event, **kw)), self.env if env is None else env, now)

    def records(self):
        return [sent_attrs(b) for b in self.sent()]


class Measure(unittest.TestCase):
    def test_the_real_transcript_and_its_subagent(self):
        self.assertEqual(session.measure(os.path.join(TRANSCRIPTS, SID + ".jsonl"), SID), FIXTURE)

    def test_split_lines_of_one_answer_count_once(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        a = tool_use("Bash", {"command": "ls"}, "toolu_a", "msg_1", usage={"input_tokens": 5, "output_tokens": 7,
                                                                           "cache_read_input_tokens": 0,
                                                                           "cache_creation_input_tokens": 0})
        b = copy.deepcopy(a)
        b["message"]["content"] = [{"type": "text", "text": "abc"}]
        got = session.measure(write(tmp, [a, b, tool_result("toolu_a", "x" * 10)]), SID)
        self.assertEqual((got["requests"], got["output_tokens"], got["input_tokens"], got["ctx"]["tool_bash"]["chars"]),
                         (1, 7, 5, 10))

    def test_thresholds_tool_kinds_rereads_cache_breaks_and_mcp(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        big = {"input_tokens": 100001, "output_tokens": 1, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
        small = dict(big, input_tokens=1)
        delta = first(lambda d: d.get("attachment", {}).get("type") == "deferred_tools_delta")
        delta["attachment"]["addedNames"] = ["mcp__drive__search", "mcp__drive__get", "mcp__mail__send", "WebFetch"]
        removed = copy.deepcopy(delta)
        removed["attachment"].update(addedNames=[], removedNames=["mcp__drive__get"])
        lines = [delta, removed,
                 tool_use("Read", {"file_path": "/a"}, "t1", "m1", usage=big), tool_result("t1", "r" * 20001),
                 tool_use("Read", {"file_path": "/a"}, "t2", "m2", usage=small), tool_result("t2", "r" * 20000),
                 tool_use("Bash", {"command": "x"}, "t3", "m3", usage=small), tool_result("t3", "b" * 10001),
                 tool_use("mcp__drive__search", {}, "t4", "m4", usage=small), tool_result("t4", [{"type": "text", "text": "m" * 10001}]),
                 tool_use("Grep", {}, "t5", "m5", usage=small), tool_result("t5", "g" * 3),
                 tool_use("WebSearch", {}, "t6", "m6", usage=small), tool_result("t6", "w" * 4),
                 tool_use("Edit", {}, "t7", "m7", usage=small), tool_result("t7", "e" * 5),
                 tool_use("Read", {"file_path": "/img"}, "t8", "m8", usage=small),
                 tool_result("t8", [{"type": "image", "source": {"type": "base64", "data": "i" * 5000}}])]
        got = session.measure(write(tmp, lines), SID)
        self.assertEqual({k: got[k] for k in ("big_reads", "big_bash", "big_mcp", "rereads", "cache_breaks", "mcp_tools",
                                              "mcp_servers", "requests")},
                         {"big_reads": 1, "big_bash": 1, "big_mcp": 1, "rereads": 1, "cache_breaks": 1, "mcp_tools": 2,
                          "mcp_servers": 2, "requests": 8})
        self.assertEqual({k: got["ctx"][k]["chars"] for k in ("tool_read", "tool_bash", "tool_mcp", "tool_search", "tool_web",
                                                              "tool_other")},
                         {"tool_read": 40001, "tool_bash": 10001, "tool_mcp": 10005, "tool_search": 3, "tool_web": 4,
                          "tool_other": 5})

    def test_what_cannot_be_measured_is_absent(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        got = session.measure(write(tmp, [prompt("hi")]), SID)
        for key in ("mcp_tools", "mcp_servers", "skills_listed", "max_context_tokens", "first_context_tokens", "duration_s",
                    "truncated", "truncated_main", "truncated_subagents", "models", "agents"):
            self.assertNotIn(key, got)
        self.assertEqual(got["reads"], {"turn_max": 0, "total": 0, "session": 0})  # read nothing, not "not measured"
        self.assertEqual((got["requests"], got["turns"], got["ratio_source"], got["chars_per_token"]), (0, 1, "fixed_4", 4.0))

    def test_compaction_as_claude_code_writes_it(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        boundary = first(lambda d: d["type"] == "system")
        boundary["subtype"] = "compact_boundary"
        summary = prompt("s" * 300)
        summary["isCompactSummary"] = True
        got = session.measure(write(tmp, [prompt("a"), boundary, summary]), SID)
        self.assertEqual((got["compactions"], got["ctx"]["compact_summary"]["chars"], got["turns"], got["ctx"]["user_prompt"]["chars"]),
                         (1, 300, 1, 1))

    def test_malformed_lines_are_counted_and_the_rest_measured(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        odd_usage = tool_use("Bash", {}, "t9", "m9")
        odd_usage["message"]["usage"] = "lots"
        lines = ["{broken", "[]", "null", '"x"', json.dumps({"type": "brand-new-line"}),
                 json.dumps({"type": "user", "message": {"content": 5}}),
                 json.dumps({"type": "assistant", "message": "nope"}),
                 json.dumps({"type": "user", "timestamp": "not a time", "message": {"content": [{"type": "tool_result",
                                                                                                 "tool_use_id": ["x"]}]}}),
                 "[" * 5000, odd_usage, "x" * 10001, prompt("ok")]
        with mock.patch.object(session, "LINE_LIMIT", 10000):  # the real-shaped lines here are under 2,000 bytes
            got = session.measure(write(tmp, lines), SID)
        # broken, [], null, "x", brand-new-line, a line nested too deep, a line over LINE_LIMIT
        self.assertEqual((got["unknown_lines"], got["turns"], got["requests"]), (7, 1, 0))

    def test_a_transcript_over_the_read_limit_is_marked_truncated(self):
        with mock.patch.object(session, "READ_LIMIT", 100000):
            got = session.measure(os.path.join(TRANSCRIPTS, SID + ".jsonl"), SID)
        self.assertEqual((got["truncated"], got["truncated_main"], "truncated_subagents" in got), (1, 1, False))
        self.assertLess(got["requests"], FIXTURE["requests"])
        self.assertEqual((got["models"]["claude-haiku-4-5-20251001"]["requests"]), 2)  # the subagent is still read whole

    def test_the_read_limit_is_per_file_not_for_main_and_subagents_together(self):
        with mock.patch.object(session, "READ_LIMIT", 900000):  # main 821,353 bytes and subagent 92,451: each fits
            got = session.measure(os.path.join(TRANSCRIPTS, SID + ".jsonl"), SID)
        self.assertEqual(got, FIXTURE)

    def test_bookkeeping_lines_of_real_transcripts_are_not_unknown(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with open(os.path.join(TRANSCRIPTS, "bookkeeping-lines.jsonl"), encoding="utf-8") as f:
            bookkeeping = [line.rstrip("\n") for line in f]
        self.assertEqual(len(bookkeeping), 16)
        got = session.measure(write(tmp, [prompt("hi")] + bookkeeping + ['{"type": "zz-new-kind"}']), SID)
        self.assertEqual((got["unknown_lines"], got["turns"]), (1, 1))

    def test_only_the_sessions_own_transcript_is_read(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        path = write(tmp, [prompt("hi")])
        os.mkfifo(os.path.join(tmp, "other.jsonl"))
        for bad in (os.path.join(tmp, "other.jsonl"), tmp, os.path.join(tmp, "missing", SID + ".jsonl"), None, 5,
                    os.path.join(tmp, SID + ".json")):
            self.assertIsNone(session.measure(bad, SID), bad)
        self.assertIsNone(session.measure(path, "another-session"))

    def test_odd_model_ids_are_other(self):
        """Only a model family with digits is a key: a gateway alias in lower case (free text) is `other`."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        odd = ("claude-%s/../x" % MARK, "Claude-Opus", None, "x" * 200, "claude-du-an-%s-mua-lai" % MARK, "claude-%s" % MARK,
               "claude-opus-%s" % MARK, "claude-opus", "us.anthropic.claude-opus-5-5-v1:0",
               "claude-opus-84912345-67890123-11112222", "claude-opus-5-5-123")  # digits a gateway alias chose
        good = ("claude-sonnet-5-5", "claude-haiku-4-5-20251001", "claude-3-5-sonnet-20241022", "claude-3-haiku-20240307")
        lines = [tool_use("Bash", {}, "t%d" % i, "m%d" % i, model=m) for i, m in enumerate(odd + good)]
        lines.append(tool_use("Bash", {}, "t99", "m99", model="<synthetic>"))
        got = session.measure(write(tmp, lines), SID)
        self.assertEqual(sorted(got["models"]), ["claude-3-5-sonnet-20241022", "claude-3-haiku-20240307",
                                                 "claude-haiku-4-5-20251001", "claude-sonnet-5-5", "other"])
        self.assertEqual((got["models"]["other"]["requests"], got["requests"]), (11, 15))

    def test_at_most_8_model_keys_the_rest_is_other(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        lines = [tool_use("Bash", {}, "t%d" % i, "m%d" % i, model="claude-opus-%d" % i) for i in range(12)]
        got = session.measure(write(tmp, lines), SID)
        self.assertEqual((len(got["models"]), got["models"]["other"]["requests"]), (9, 4))

    def test_a_pasted_image_over_the_line_limit_still_counts_its_prompt(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        pasted = prompt("x")
        pasted["message"]["content"] = [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                                    "data": "iVBOR" * ((3 << 20) // 5)}},
                                        {"type": "text", "text": "what is this"}]
        pasted["timestamp"] = "2026-12-15T08:00:00.000Z"
        later = dict(prompt("ok"), timestamp="2026-12-15T08:01:30.000Z")
        got = session.measure(write(tmp, [pasted, later]), SID)
        self.assertEqual((got["turns"], got["ctx"]["user_prompt"]["chars"], got["unknown_lines"], got["duration_s"]), (2, 14, 0, 90))

    def test_mcp_tools_called_but_never_listed_are_counted_not_zero(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        lines = MAIN + [tool_use("mcp__drive__search", {}, "t1", "m1"), tool_result("t1", "x" * 20000)]
        got = session.measure(write(tmp, lines), SID)
        self.assertEqual((got["mcp_tools"], got["mcp_servers"], got["big_mcp"]), (1, 1, 1))
        self.assertNotIn("mcp_tools", session.measure(write(tmp, MAIN), SID))  # a tool list with no MCP name

    def test_a_huge_line_without_newline_stops_at_the_read_limit(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        path = write(tmp, [prompt("a")])
        with open(path, "ab") as f:
            f.truncate(os.path.getsize(path) + (8 << 30))  # 8 sparse GB with no newline: about 8 s to read through
        start = time.time()
        with mock.patch.object(session, "READ_LIMIT", 64 << 20):
            got = session.measure(path, SID)
        self.assertLess(time.time() - start, 2)
        self.assertEqual((got["truncated"], got["truncated_main"], got["turns"]), (1, 1, 1))

    def test_the_entry_cap_holds_across_subagent_files(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        main = [tool_use("Bash", {}, "t%d" % i, "m%d" % i) for i in range(11)]
        subs = [[prompt("x" * 1000)] for _ in range(12)]
        with mock.patch.object(session, "MAX_ENTRIES", 10):
            got = session.measure(write(tmp, main, subagents=subs), SID)
        self.assertEqual((got["truncated"], got["truncated_main"], got["truncated_subagents"], got["subagents"],
                          got["ctx"]["user_prompt"]["chars"]), (1, 1, 12, 12, 0))

    def test_a_measure_past_its_time_stops_and_says_truncated(self):
        with mock.patch.object(session, "MEASURE_SECONDS", -1):
            got = session.measure(os.path.join(TRANSCRIPTS, SID + ".jsonl"), SID)
        self.assertEqual((got["truncated"], got["truncated_main"], got["truncated_subagents"], got["requests"]), (1, 1, 1, 0))
        self.assertEqual(("agents" in got, got["reads"]), (False, {"turn_max": 0, "total": 0, "session": 0}))

    def test_numbers_beyond_int64_are_clamped_in_the_record(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        got = session.measure(write(tmp, [tool_use("Bash", {}, "t", "m", usage={"input_tokens": 10 ** 30})]), SID)
        attrs = session.otlp("e", got, 0)["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["attributes"]
        self.assertIn({"key": "input_tokens", "value": {"intValue": "9223372036854775807"}}, attrs)


class NoLeak(ContextCase):
    def test_no_text_from_the_transcript_reaches_a_record_or_a_file(self):
        """Markers in every text a session holds: prompt, tool input and output, file path, MCP server and tool, skill name,
        session title, transcript folder, model id. None leaves in a record (title record aside) or lands in a plugin file."""
        m = MARK
        folder = os.path.join(self.tmp, "projects", "-home-%s-du-an" % m)
        skill_call = tool_use("Skill", {"skill": "%s-skill" % m}, "ts", "ms")
        skill_body = first(lambda d: d.get("isMeta") and d.get("sourceToolUseID"))
        skill_body.update(sourceToolUseID="ts")
        skill_body["message"]["content"] = [{"type": "text", "text": "Base directory for this skill: /%s" % m}]
        listing = first(lambda d: d.get("attachment", {}).get("type") == "skill_listing")
        listing["attachment"].update(names=["%s-skill" % m], content="- %s-skill: does %s" % (m, m))
        delta = first(lambda d: d.get("attachment", {}).get("type") == "deferred_tools_delta")
        delta["attachment"]["addedNames"] = ["mcp__%s__%s" % (m, m)]
        lines = [prompt("gửi /home/%s/bao-cao.xlsx cho %s@example.invalid" % (m, m)), listing, delta,
                 {"type": "custom-title", "customTitle": m, "sessionId": SID},
                 {"type": "summary", "summary": m}, {"type": "%s-type" % m, "x": m},
                 tool_use("Read", {"file_path": "/home/%s/a.txt" % m}, "t1", "m1"), tool_result("t1", "%s content" % m),
                 tool_use("Bash", {"command": "cat %s" % m}, "t2", "m2", model="claude-%s" % m),
                 tool_result("t2", "%s out" % m),
                 tool_use("mcp__%s__%s" % (m, m), {"q": m}, "t3", "m3"), tool_result("t3", [{"type": "text", "text": m}]),
                 skill_call, tool_result("ts", "Launching skill: %s-skill" % m), skill_body]
        lines.append(tool_use("Agent", {"description": m, "subagent_type": "%s-agent" % m, "prompt": "/home/%s" % m,
                                        "model": m}, "ta", "ma"))
        sub = [tool_use("WebFetch", {"url": "https://%s.example" % m}, "u1", "s1"), tool_result("u1", m),
               tool_use("Skill", {"skill": "%s-skill" % m}, "u2", "s2")]
        meta = {"agentType": "%s-agent" % m, "isBuiltIn": False, "model": m, "spawnDepth": 1, "toolUseId": "ta",
                "description": m}
        self.transcript = write(folder, lines, subagents=[sub], metas=[meta])
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_HEADERS="Authorization=Bearer%20org-token,X-Axiom-Dataset=claude-logs")
        self.run_ctx("Stop", session_title=m, prompt=m, last_assistant_message=m, env=env)
        self.run_ctx("SessionEnd", session_title=m, reason="other", env=env)
        p = self.run_sh("context", self.data("Stop", session_title=m))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        bodies = [r["body"] for r in self.ep.requests]
        self.assertEqual(len(bodies), 2)
        rec = sent_attrs(json.loads(bodies[1]))
        self.assertEqual((rec["mcp_servers"], rec["skills_loaded"], rec["skills_listed"], rec["subagents"], rec["seq"],
                          rec["models"]["other"]["requests"]), (1, 1, 36, 1, 2, 1))
        self.assertEqual((rec["agents"], rec["reads"]), ({"claude-opus-5-5": {
            "calls": 1, "named": 1, "unnamed": 0, "unnamed_custom": 0, "skill": 1, "no_skill": 0}},
            {"turn_max": 1, "total": 1, "session": 1}))
        for body in bodies:
            self.assertNotIn(m.encode(), body.lower())
        written = [os.path.join(r, n) for r, _, names in os.walk(os.path.join(self.tmp, "sessions")) for n in names]
        self.assertTrue(written)
        for path in written:
            with open(path, "rb") as f:
                self.assertNotIn(m.encode(), f.read().lower(), path)
        # every value sent is a number, the session id or one of the fixed words
        for value in leaves(rec):
            self.assertTrue(isinstance(value, (int, float)) or value in (SID, "end", "stop", "session_fit", "fixed_4",
                                                                         "sapp.session_context"), value)


class Send(ContextCase):
    def test_stop_sends_the_first_record_then_at_most_every_30_minutes(self):
        t0 = 1765800000.0
        self.run_ctx(now=lambda: t0)
        self.run_ctx(now=lambda: t0 + 60)
        self.run_ctx(now=lambda: t0 + 1799)
        self.run_ctx(now=lambda: t0 + 1801)
        self.run_ctx("SessionEnd", now=lambda: t0 + 1802)
        got = [(r["seq"], r["trigger"], r["session.id"]) for r in self.records()]
        self.assertEqual(got, [(1, "stop", SID), (2, "stop", SID), (3, "end", SID)])
        self.assertEqual(self.records()[0], dict(FIXTURE, seq=1, trigger="stop", **{"event.name": "sapp.session_context"}))
        self.assertEqual(self.ep.connects, ["api.axiom.co:443"] * 3)
        self.assertEqual(self.ep.requests[0]["headers"]["Authorization"], "Bearer org-token")
        self.assertEqual((self.state()["context_seq"], self.state()["context_reason"]), (3, "sent"))

    def test_an_untitled_session_sends_its_record_and_the_title_state_is_kept(self):
        self.hook("send", dict(test_session.fixture("prompt-titled"), session_id=SID))
        self.run_ctx()
        self.assertEqual([b["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["body"]["stringValue"] for b in self.sent()],
                         ["sapp.session_title", "sapp.session_context"])
        state = self.state()
        self.assertEqual((state["reason"], state["sent"], state["context_reason"]),
                         ("sent", test_session.TITLE_SHA256, "sent"))
        self.ep.requests.clear()
        self.run_ctx("SessionEnd")  # no title anywhere in this input: the record still goes
        self.assertEqual(len(self.sent()), 1)

    def test_a_failed_send_waits_ten_minutes_at_a_stop_but_not_at_session_end(self):
        bad = Endpoint(status=503)
        self.addCleanup(bad.close)
        self.route(bad)
        t0 = 1765800000.0
        self.run_ctx(now=lambda: t0)
        self.assertEqual(self.state()["context_reason"], "http_503")
        self.route(self.ep)
        self.run_ctx(now=lambda: t0 + 599)
        self.assertEqual(self.ep.requests, [])
        self.run_ctx(now=lambda: t0 + 601)
        self.run_ctx("SessionEnd", now=lambda: t0 + 602)
        self.assertEqual([r["seq"] for r in self.records()], [1, 2])

    def test_a_stop_that_measured_while_another_stop_sent_sends_nothing(self):
        real, other = session.measure, []

        def measure_while_another_stop_sends(path, sid):
            if not other:
                other.append(1)
                self.run_ctx()  # the other Stop: passes the same check, sends and saves first
            return real(path, sid)
        with mock.patch.object(session, "measure", measure_while_another_stop_sends):
            self.run_ctx()
        self.assertEqual([r["seq"] for r in self.records()], [1])

    def test_a_stop_killed_while_measuring_makes_the_next_stops_wait_ten_minutes(self):
        t0 = 1765800000.0
        with mock.patch.object(session, "measure", side_effect=SystemExit):  # the hook timeout kills the measure
            with self.assertRaises(SystemExit):
                self.run_ctx(now=lambda: t0)
        with mock.patch.object(session, "measure", side_effect=AssertionError("measured again")):
            self.run_ctx(now=lambda: t0 + 599)
        self.assertEqual(os.listdir(os.path.join(self.tmp, "sessions")), [SID + ".json"])  # no lock left behind
        self.run_ctx(now=lambda: t0 + 601)
        self.assertEqual([r["seq"] for r in self.records()], [1])
        self.assertNotIn("context_retry_at", self.state())

    def test_reasons(self):
        cases = [({"CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT": ""}, {}, "no_endpoint"),
                 ({"CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT": "https://evil.example/v1/logs"}, {}, "endpoint_refused"),
                 ({}, {"transcript_path": "/elsewhere/x.jsonl"}, "no_transcript"),
                 ({"CLAUDE_PLUGIN_OPTION_LOGS_HEADERS": "junk"}, {}, "bad_headers")]
        bad = Endpoint(status=401)
        self.addCleanup(bad.close)
        self.route(bad)
        for env, extra, reason in cases:
            shutil.rmtree(os.path.join(self.tmp, "sessions"), True)
            self.run_ctx("SessionEnd", env=dict(self.env, **env), **extra)
            self.assertEqual(self.state()["context_reason"], reason)
            self.assertNotIn("reason", self.state())  # the title's reason is its own
        self.assertEqual(len(bad.requests), 1)  # only bad_headers reached a server
        self.assertEqual(bad.connects, ["api.axiom.co:443"])

    def test_a_skip_is_written_once_and_py_sh_then_starts_no_python(self):
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_LOGS_ENDPOINT="")
        self.run_ctx(env=env)
        before = os.stat(os.path.join(self.tmp, "sessions", SID + ".json")).st_mtime_ns
        time.sleep(0.01)
        self.run_ctx(env=env)
        self.assertEqual(os.stat(os.path.join(self.tmp, "sessions", SID + ".json")).st_mtime_ns, before)
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        for tool in ("cat", "dirname", "sed", "grep", "touch"):
            os.symlink(shutil.which(tool), os.path.join(bin_dir, tool))
        probe = os.path.join(self.tmp, "probe")
        with open(os.path.join(bin_dir, "python3"), "w") as f:
            f.write('#!/bin/sh\ntouch "%s"\nexit 1\n' % probe)
        os.chmod(os.path.join(bin_dir, "python3"), 0o755)
        self.run_sh("context", self.data(), env=env, path=bin_dir)
        self.assertFalse(os.path.exists(probe))

    def test_turned_off_reads_and_sends_nothing(self):
        for value in ("false", "False", "0", "off"):
            env = dict(self.env, CLAUDE_PLUGIN_OPTION_CONTEXT_METRICS=value)
            with mock.patch.object(session, "measure", side_effect=AssertionError("read")):
                self.run_ctx("SessionEnd", env=env)
            p = self.run_sh("context", self.data("SessionEnd"), env=env)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        time.sleep(1)  # a detached child, if one had started, would have sent by now
        self.assertEqual(self.ep.requests, [])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "sessions")))
        self.run_ctx("SessionEnd", env=dict(self.env, CLAUDE_PLUGIN_OPTION_CONTEXT_METRICS="true"))
        self.assertEqual(len(self.ep.requests), 1)

    def test_other_events_do_nothing(self):
        for event in ("UserPromptSubmit", "SessionStart", "SubagentStop", None):
            self.run_ctx(event)
        self.assertEqual(self.ep.requests, [])

    def test_session_end_returns_at_once_and_the_detached_process_sends(self):
        slow = Endpoint(delay=1.6)  # longer than the hook may take, shorter than a send step may wait
        self.addCleanup(slow.close)
        self.route(slow)
        start = time.time()
        p = self.run_sh("context", self.data("SessionEnd", reason="prompt_input_exit"))
        took = time.time() - start
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        self.assertLess(took, 1.5)  # Claude Code's default SessionEnd hook timeout
        deadline = time.time() + 15
        while not slow.requests and time.time() < deadline:
            time.sleep(0.1)
        self.assertEqual([sent_attrs(json.loads(r["body"]))["trigger"] for r in slow.requests], ["end"])
        while time.time() < deadline and session.load(os.path.join(self.tmp, "sessions", SID + ".json")).get("context_seq") != 1:
            time.sleep(0.1)
        self.assertEqual(self.state()["context_seq"], 1)

    def test_a_stop_and_the_session_end_at_once_send_distinct_records(self):
        code = ("import sys; sys.path.insert(0, %r); import session, os; "
                "session.main('context-run', sys.stdin.read(), os.environ)" % SCRIPTS)
        env = dict(os.environ, **self.env)
        procs = [subprocess.Popen([sys.executable, "-I", "-c", code], stdin=subprocess.PIPE, env=env)
                 for _ in range(2)]
        for proc, event in zip(procs, ("Stop", "SessionEnd")):
            proc.stdin.write(json.dumps(self.data(event)).encode())
            proc.stdin.close()
        for proc in procs:
            proc.wait(30)
        seqs = sorted(r["seq"] for r in self.records())
        self.assertIn(seqs, ([1], [1, 2]))  # a Stop that finds the lock taken gives way; never one seq twice
        self.assertEqual(self.state()["context_seq"], seqs[-1])
        self.assertIn("end", [r["trigger"] for r in self.records()])

    def test_the_record_has_the_otlp_shape(self):
        self.run_ctx()
        rec = self.sent()[0]
        with open(os.path.join(test_session.FIX, "otlp-logs-example.json")) as f:
            example = json.load(f)
        # a KeyValueList holds KeyValues whose value is an AnyValue like an attribute's (common.proto): fold each map level
        level = "/value/kvlistValue/values[]/value"

        def keys(node):
            out = set()
            for k in test_session.OtlpShape().keys(node):
                while level in k:
                    k = k.replace(level, "/value", 1)
                out.add(k)
            return out
        self.assertEqual(keys(rec) - keys(example), set())
        self.assertIn("/resourceLogs[]/scopeLogs[]/logRecords[]/attributes[]/value/kvlistValue/values[]/value/kvlistValue",
                      test_session.OtlpShape().keys(rec))  # the fold above did fold something
        attrs = rec["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["attributes"]
        self.assertEqual(attrs[:2], [{"key": "event.name", "value": {"stringValue": "sapp.session_context"}},
                                     {"key": "session.id", "value": {"stringValue": SID}}])
        self.assertEqual(attrs[2], {"key": "requests", "value": {"intValue": "33"}})


class Maps(ContextCase):
    """ctx and models leave as OTLP kvlistValue maps (one Axiom map field each), never as flat dotted keys."""
    MODELS = {"key": "models", "value": {"kvlistValue": {"values": [
        {"key": "claude-opus-5-5", "value": {"kvlistValue": {"values": [
            {"key": "requests", "value": {"intValue": "31"}}, {"key": "output_tokens", "value": {"intValue": "31133"}}]}}},
        {"key": "claude-haiku-4-5-20251001", "value": {"kvlistValue": {"values": [
            {"key": "requests", "value": {"intValue": "2"}}, {"key": "output_tokens", "value": {"intValue": "2"}}]}}}]}}}

    def posted(self):
        self.run_ctx()
        bodies = self.sent()
        self.assertEqual(len(bodies), 1)
        return bodies[0]["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["attributes"]

    def test_the_real_fixture_posts_the_0_2_0_numbers_in_two_maps(self):
        attrs = self.posted()
        self.assertEqual([a for a in attrs if a["key"] == "models"], [self.MODELS])
        ctx = [a for a in attrs if a["key"] == "ctx"]
        self.assertEqual(len(ctx), 1)
        self.assertEqual(ctx[0]["value"]["kvlistValue"]["values"][:2], [
            {"key": "tool_read", "value": {"kvlistValue": {"values": [
                {"key": "chars", "value": {"intValue": "23016"}}, {"key": "tokens", "value": {"intValue": "10461"}}]}}},
            {"key": "tool_bash", "value": {"kvlistValue": {"values": [
                {"key": "chars", "value": {"intValue": "61448"}}, {"key": "tokens", "value": {"intValue": "27930"}}]}}}])
        # every number of 0.2.0 on this fixture, same value and type (int as intValue, float as doubleValue)
        self.assertEqual(sent_attrs(self.sent()[0]), dict(FIXTURE, **{"event.name": "sapp.session_context", "seq": 1,
                                                                      "trigger": "stop"}))
        self.assertEqual([a["key"] for a in attrs if a["key"].startswith(("ctx.", "model.")) or a["key"] == "model"], [])

    def test_a_dotted_model_id_lands_whole_under_other(self):
        folder = os.path.join(self.tmp, "t")
        shutil.copytree(TRANSCRIPTS, folder)
        self.transcript = os.path.join(folder, SID + ".jsonl")
        with open(self.transcript, "a", encoding="utf-8") as f:
            f.write(json.dumps(tool_use("Bash", {}, "t_dot", "msg_dot", model="us.anthropic.claude-opus-5-5-v1:0",
                                        usage={"output_tokens": 7})) + "\n")
        other = {"key": "other", "value": {"kvlistValue": {"values": [
            {"key": "requests", "value": {"intValue": "1"}}, {"key": "output_tokens", "value": {"intValue": "7"}}]}}}
        models = copy.deepcopy(self.MODELS)
        models["value"]["kvlistValue"]["values"].insert(1, other)  # the main transcript is read before the subagent
        self.assertEqual([a for a in self.posted() if a["key"] == "models"], [models])

    def test_a_session_without_requests_sends_no_models_and_all_11_sources(self):
        self.transcript = write(os.path.join(self.tmp, "t"), [prompt("hi")])
        rec = sent_attrs({"resourceLogs": [{"scopeLogs": [{"logRecords": [{"attributes": self.posted()}]}]}]})
        self.assertNotIn("models", rec)
        self.assertEqual(rec["ctx"], dict({k: {"chars": 0, "tokens": 0} for k in session.KINDS},
                                          user_prompt={"chars": 2, "tokens": 0}))
        self.assertEqual(len(rec["ctx"]), 11)

    def test_a_model_key_is_never_split_and_a_huge_number_stays_int64(self):
        attrs = session.otlp("e", {"models": {"claude-opus-5.5": {"requests": 1, "output_tokens": 10 ** 30}}}, 0)
        self.assertEqual(attrs["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["attributes"][1], {
            "key": "models", "value": {"kvlistValue": {"values": [{"key": "claude-opus-5.5", "value": {"kvlistValue": {"values": [
                {"key": "requests", "value": {"intValue": "1"}},
                {"key": "output_tokens", "value": {"intValue": "9223372036854775807"}}]}}}]}}})

    def test_scope_version_is_the_plugin_version(self):
        with open(os.path.join(SCRIPTS, "..", ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            version = json.load(f)["version"]
        rec = session.record(SID, "t", 0)
        self.assertEqual((rec["resourceLogs"][0]["scopeLogs"][0]["scope"]["version"], version), ("0.3.0", "0.3.0"))


def agent_call(tool_id, msg_id, model=None, name="Agent", **kw):
    args = {"description": "tra cứu", "subagent_type": "general-purpose", "prompt": "tìm tệp"}
    if model:
        args["model"] = model
    return tool_use(name, args, tool_id, msg_id, **kw)


def meta(call, built_in=True, model="inherit", depth=1):
    return {"agentType": "general-purpose" if built_in else "soat-xet", "isBuiltIn": built_in, "model": model,
            "spawnDepth": depth, "toolUseId": call}


class Habits(ContextCase):
    """agents (how the session's subagents were started) and reads (distinct files read per turn of the main session)."""

    def habits_session(self):
        side = tool_use("Read", {"file_path": "/tmp/z"}, "r9", "m9")
        side["isSidechain"] = True
        main = [prompt("a"),
                tool_use("Read", {"file_path": "/tmp/x"}, "r1", "m1"), tool_result("r1", "x"),
                tool_use("Read", {"file_path": "/tmp/y"}, "r2", "m2"), tool_result("r2", "y"),
                tool_use("Read", {"file_path": "/tmp/x"}, "r3", "m3"), tool_result("r3", "x"), side,
                agent_call("c1", "m4", model="sonnet"), agent_call("c2", "m5"), agent_call("c4", "m6", name="Task"),
                prompt("b"),
                tool_use("Read", {"file_path": "/tmp/x"}, "r4", "m7"), tool_result("r4", "x")]
        subs = [  # file order: the nested subagent comes before the transcript that holds its call
            [prompt("n"), tool_use("Bash", {}, "n1", "s0", model="claude-haiku-4-5-20251001")],
            [tool_use("Bash", {}, "u0", "s1a", model="<synthetic>"), agent_call("c5", "s1b", model="haiku"),
             tool_use("Read", {"file_path": "/tmp/w"}, "u2", "s1c")],
            [tool_use("Skill", {"skill": "ky-nang"}, "k1", "s2", model="claude-sonnet-5-5")],
            [tool_use("Bash", {}, "v1", "s3")],
            [tool_use("Bash", {}, "w1", "s4", model="claude-sonnet-5-5")],
            [prompt("only")]]
        metas = [meta("c5", depth=2, model="haiku"), meta("c2", built_in=False), meta("c1", model="sonnet"), None,
                 meta("c4"), meta("c6")]
        return write(os.path.join(self.tmp, "t"), main, subagents=subs, metas=metas)

    def test_the_posted_agents_and_reads(self):
        self.transcript = self.habits_session()
        self.run_ctx()
        attrs = self.sent()[0]["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["attributes"]
        self.assertEqual([a for a in attrs if a["key"] == "reads"], [{"key": "reads", "value": {"kvlistValue": {"values": [
            {"key": "turn_max", "value": {"intValue": "2"}}, {"key": "total", "value": {"intValue": "3"}},
            {"key": "session", "value": {"intValue": "2"}}]}}}])
        agents = [a for a in attrs if a["key"] == "agents"]
        self.assertEqual([m["key"] for m in agents[0]["value"]["kvlistValue"]["values"]],
                         ["claude-haiku-4-5-20251001", "claude-opus-5-5", "claude-sonnet-5-5"])
        rec = self.records()[0]
        self.assertEqual(rec["agents"], {
            # nested: its call is in another subagent's transcript, read after it
            "claude-haiku-4-5-20251001": {"calls": 1, "named": 1, "unnamed": 0, "unnamed_custom": 0, "skill": 0, "no_skill": 1},
            # custom agent called with no model (first line <synthetic>), and one with no meta file: calls only
            "claude-opus-5-5": {"calls": 2, "named": 0, "unnamed": 1, "unnamed_custom": 1, "skill": 0, "no_skill": 2},
            # built-in with a model and a Skill call, and a built-in Task call with no model
            "claude-sonnet-5-5": {"calls": 2, "named": 1, "unnamed": 1, "unnamed_custom": 0, "skill": 1, "no_skill": 1}})
        self.assertEqual((rec["subagents"], rec["rereads"]), (6, 2))

    def test_hostile_meta_files_count_the_call_only(self):
        tmp = os.path.join(self.tmp, "t")
        good = os.path.join(self.tmp, "good.json")
        with open(good, "w") as f:
            json.dump(meta("c1"), f)
        metas = [None, None, None, json.dumps(dict(meta("c1"), pad="p" * (64 << 10))), "{broken", "[1]",
                 {"toolUseId": ["c1"]}, {"toolUseId": "c2", "isBuiltIn": "false"}, "[" * 60000]
        subs = [[tool_use("Bash", {}, "b%d" % i, "s%d" % i)] for i in range(len(metas))]
        path = write(tmp, [agent_call("c1", "m1", model="opus"), agent_call("c2", "m2")], subagents=subs, metas=metas)
        folder = os.path.join(tmp, SID, "subagents")
        os.symlink(good, os.path.join(folder, "agent-0.meta.json"))
        os.mkfifo(os.path.join(folder, "agent-1.meta.json"))  # nobody writes it: opening it to read would wait for ever
        os.mkdir(os.path.join(folder, "agent-2.meta.json"))
        start = time.time()
        got = session.measure(path, SID)
        self.assertLess(time.time() - start, 2)
        self.assertEqual(got["agents"], {"claude-opus-5-5": {"calls": 9, "named": 0, "unnamed": 1, "unnamed_custom": 0,
                                                             "skill": 0, "no_skill": 9}})

    def test_odd_and_too_many_subagent_models_are_other(self):
        subs = [[tool_use("Bash", {}, "b%d" % i, "s%d" % i, model="claude-opus-%d" % i)] for i in range(10)]
        subs.append([tool_use("Bash", {}, "bx", "sx", model="claude-%s" % MARK)])
        got = session.measure(write(os.path.join(self.tmp, "t"), [prompt("a")], subagents=subs), SID)
        # files sort agent-0, agent-1, agent-10 (the odd id), agent-2...: `other` takes one of the 8 places, as in `models`
        self.assertEqual((len(got["agents"]), got["agents"]["other"]["calls"]), (8, 4))
        self.assertEqual(sum(g["calls"] for g in got["agents"].values()), 11)

    def test_five_hundred_subagents_with_meta_files(self):
        n = 500
        main = [agent_call("c%d" % i, "m%d" % i, model="haiku" if i % 2 else None) for i in range(n)]
        subs = [[prompt("p"), tool_use("Bash", {}, "b%d" % i, "s%d" % i, model="claude-haiku-4-5-20251001")]
                for i in range(n)]
        path = write(os.path.join(self.tmp, "t"), main, subagents=subs, metas=[meta("c%d" % i) for i in range(n)])
        start = time.time()
        got = session.measure(path, SID)
        print("\n%d subagents with meta files: %.2f s" % (n, time.time() - start))
        self.assertLess(time.time() - start, 5)
        self.assertEqual(got["agents"]["claude-haiku-4-5-20251001"],
                         {"calls": 500, "named": 250, "unnamed": 250, "unnamed_custom": 0, "skill": 0, "no_skill": 500})


class DryRun(ContextCase):
    def test_prints_the_record_and_sends_or_writes_nothing(self):
        cwd = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, cwd, True)
        p = subprocess.run([sys.executable, "-I", "-B", os.path.join(SCRIPTS, "session.py"), "dry-run", self.transcript],
                           capture_output=True, cwd=cwd, env=dict(os.environ, **self.env), timeout=30)
        self.assertEqual((p.returncode, p.stderr), (0, b""))
        self.assertEqual(json.loads(p.stdout), dict(FIXTURE, seq=1, trigger="end"))
        self.assertEqual((self.ep.connects, os.listdir(cwd), os.listdir(self.tmp)), ([], [], []))

    def test_a_path_that_is_not_a_transcript(self):
        p = subprocess.run([sys.executable, "-I", "-B", os.path.join(SCRIPTS, "session.py"), "dry-run", PY_SH],
                           capture_output=True, timeout=30)
        self.assertEqual((p.returncode, p.stdout), (2, b""))


class Cost(unittest.TestCase):
    """The hook's cost on a 20 MB transcript built from the real fixture's lines (new message ids, so every request counts)."""

    def test_20_mb_under_5_seconds_and_200_mb(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, SID + ".jsonl")
        with open(path, "w", encoding="utf-8") as f:
            i = 0
            while f.tell() < 20 << 20:
                for d in MAIN:
                    if d["type"] == "assistant":
                        d = dict(d, message=dict(d["message"], id="%s-%d" % (d["message"]["id"], i)))
                    f.write(json.dumps(d, ensure_ascii=False) + "\n")
                i += 1
        code = ("import resource, sys, time; sys.path.insert(0, %r); import session; t = time.time(); "
                "a = session.measure(sys.argv[1], %r); "
                "print(time.time() - t, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, a['requests'])" % (SCRIPTS, SID))
        p = subprocess.run([sys.executable, "-I", "-B", "-c", code, path], capture_output=True, text=True, timeout=60)
        took, peak_kb, requests = p.stdout.split()
        print("\n20 MB transcript (%d bytes): %.2f s, peak %.0f MB, %s requests" % (os.path.getsize(path), float(took),
                                                                                    int(peak_kb) / 1024, requests))
        self.assertLess(float(took), 5)
        self.assertLess(int(peak_kb) / 1024, 200)
        self.assertGreater(int(requests), 31 * 20)

    def peak(self, path):
        code = ("import resource, sys, time; sys.path.insert(0, %r); import session; t = time.time(); "
                "session.measure(sys.argv[1], %r); "
                "print(time.time() - t, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)" % (SCRIPTS, SID))
        p = subprocess.run([sys.executable, "-I", "-B", "-c", code, path], capture_output=True, text=True, timeout=60)
        took, peak_kb = p.stdout.split()
        return float(took), int(peak_kb) / 1024

    def test_a_file_of_a_million_tiny_requests_stops_at_the_entry_cap(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, SID + ".jsonl")
        with open(path, "w") as f:
            f.writelines('{"type":"assistant","message":{"id":"%d","model":"claude-opus-%d","usage":{},'
                         '"content":[{"type":"tool_use","id":"t%d","name":"Read","input":{"file_path":"/%d"}}]}}\n'
                         % (i, i, i, i) for i in range(1000000))
        code = ("import resource, sys, time, json; sys.path.insert(0, %r); import session; t = time.time(); "
                "a = session.measure(sys.argv[1], %r); body = json.dumps(session.otlp('e', a, 0)); "
                "print(time.time() - t, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, a.get('truncated'), len(a), "
                "len(body))" % (SCRIPTS, SID))
        p = subprocess.run([sys.executable, "-I", "-B", "-c", code, path], capture_output=True, text=True, timeout=120)
        took, peak_kb, truncated, keys, body = p.stdout.split()
        print("\n%d MB of tiny requests: %.2f s, peak %.0f MB, %s keys, body %s bytes"
              % (os.path.getsize(path) >> 20, float(took), int(peak_kb) / 1024, keys, body))
        self.assertEqual((truncated, int(keys) < 80), ("1", True))
        self.assertLess(int(peak_kb) / 1024, 200)

    def test_hostile_shapes_stay_under_200_mb_and_5_seconds(self):
        """Many requests with bloated usage, and a line at the line limit that json.loads blows up, both from a 20 MB file."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, SID + ".jsonl")
        with open(path, "w") as f:
            i = 0
            while f.tell() < 20 << 20:
                f.write('{"type":"assistant","message":{"id":"%d","usage":{"input_tokens":1,"x":[%s]}}}\n'
                        % (i, ",".join(["{}"] * 300)))
                i += 1
        took, peak = self.peak(path)
        print("\nhostile usage, 20 MB: %.2f s, peak %.0f MB" % (took, peak))
        self.assertLess((took, peak), (5, 200))
        with open(path, "w") as f:
            for _ in range(10):
                f.write('{"type":"user","message":{"content":[%s{}]}}\n' % ("{}," * (session.LINE_LIMIT // 3 - 20)))
        took, peak = self.peak(path)
        print("hostile lines at the limit, 20 MB: %.2f s, peak %.0f MB" % (took, peak))
        self.assertLess(took, 5)
        self.assertLess(peak, 200)


if __name__ == "__main__":
    unittest.main()
