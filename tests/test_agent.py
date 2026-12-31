"""Script the model only. Use the real checkout, compiler, JUnit runner and graph."""

import json

import httpx
import pytest

from tracepilot import agent, api, edits, harness, repair, tools


def job():
    return dict(
        api.Job(case="fee", model="local", attempts=3).model_dump(),
        next="plan",
        status="running",
        reserved=0,
        events=[],
        checks=[],
        tried=[],
    )


def response(data):
    return httpx.Response(200, json=data, request=httpx.Request("POST", "https://example.invalid"))


@pytest.mark.parametrize(
    "expression",
    [
        "x",
        "cents; return 0",
        "note.toUpperCase()",
        r"\u000a",
        "a" * 400,
        "java.lang.String.valueOf(cents)",
        "new String()",
        "cents\n* 0",
        "this.label(null)",
    ],
)
def test_rejected_edits(expression):
    with pytest.raises(ValueError):
        edits.build("deliveryFee", expression)


def test_no_source_escape():
    with pytest.raises(ValueError):
        edits.build("../Other", "0")
    with pytest.raises(ValueError, match="no_change"):
        edits.build("deliveryFee", "return cents > 5000 ? 0 : 499;")
    assert "note.trim()" in edits.build("label", 'note == null ? "" : note.trim()').source


@pytest.mark.parametrize("profile,mode", [("api", "tools"), ("local", "schema"), ("tuned", "tools")])
def test_provider(monkeypatch, profile, mode):
    key = profile.upper()
    monkeypatch.setenv(key + "_URL", "http://model/v1")
    monkeypatch.setenv(key + "_KEY", "secret")
    monkeypatch.setenv(key + "_MODEL", "fixture")
    monkeypatch.setenv(key + "_PROTOCOL", mode)

    def model(url, headers, json, **kw):
        assert url == "http://model/v1/chat/completions"
        assert headers["Authorization"] == "Bearer secret"
        assert "secret" not in str(json)
        if mode == "schema":
            assert "response_format" in json
            msg = {"content": '{"tool":"read_spans"}'}
        else:
            assert "tools" in json
            msg = {"tool_calls": [{"function": {"name": "read_spans", "arguments": "{}"}}]}
        return response({"choices": [{"message": msg}]})

    monkeypatch.setattr(agent.httpx, "post", model)
    s = dict(job(), model=profile)
    assert agent.request(s, agent.options(s)) == ("read_spans", {})
    with pytest.raises(ValueError, match="context_budget"):
        agent.request(dict(s, budget=1), agent.options(s))


def test_generated_feedback_loop(monkeypatch):
    original = repair.SOURCE.read_bytes()
    monkeypatch.setenv("LOCAL_URL", "http://model/v1")
    monkeypatch.setenv("LOCAL_MODEL", "fixture")
    monkeypatch.setenv("LOCAL_PROTOCOL", "tools")
    monkeypatch.setattr(
        tools,
        "observe",
        lambda trace, kind, transport: {"message": "fee at 5000 expected 0, actual 499"},
    )
    sequence = iter(
        [
            ("read_logs", {}),
            ("search_code", {"query": "deliveryFee"}),
            ("read_file", {"file": "OrderService.java"}),
            ("propose_patch", dict(method="deliveryFee", expression="499L", reason="bad type")),
            ("propose_patch", dict(method="deliveryFee", expression="0", reason="too broad")),
            (
                "propose_patch",
                dict(
                    method="deliveryFee", expression="cents < 5000 ? 499 : 0", reason="include equality"
                ),
            ),
        ]
    )

    def post(url, **kwargs):
        if "/probe/" in url:
            return response({"trace": "a" * 32, "failed": True})
        body = kwargs["json"]
        state = json.loads(body["messages"][-1]["content"])
        name, args = next(sequence)
        assert name in [tool["function"]["name"] for tool in body["tools"]]
        if args.get("expression") == "0":
            assert "incompatible types" in state["test_result"]["feedback"]
        if args.get("expression", "").startswith("cents"):
            assert "expected" in state["test_result"]["feedback"].lower()
        fn = {"name": name, "arguments": json.dumps(args)}
        return response({"choices": [{"message": {"tool_calls": [{"function": fn}]}}]})

    monkeypatch.setattr(agent.httpx, "post", post)
    s = job()
    harness.run(s, lambda s: None, lambda: False)
    assert s["status"] == "pending", s["events"]
    assert [r["regression"] for r in s["checks"]] == [None, False, True]
    assert "return cents < 5000 ? 499 : 0;" in s["patch"]
    assert s["proposals"][-1]["line"] == 10
    assert original == repair.SOURCE.read_bytes()


def test_untrusted_tool_and_repeat_limit(monkeypatch):
    monkeypatch.setenv("LOCAL_URL", "http://model/v1")
    monkeypatch.setenv("LOCAL_MODEL", "fixture")
    monkeypatch.setenv("LOCAL_PROTOCOL", "schema")

    def post(*args, **kwargs):
        return response(
            {"choices": [{"message": {"content": '{"tool":"read_file","file":"../invalid"}'}}]}
        )

    monkeypatch.setattr(agent.httpx, "post", post)
    s = job()
    for _ in range(3):
        target, _ = agent.step(s)
    assert target == "blocked" and not s.get("files")
    s["calls"] = [{}] * agent.MAX_CALLS
    assert agent.step(s) == ("blocked", "tool_limit")


def test_retry_constraint_only_after_overflow():
    s = job()
    s["proposals"] = [{"method": "subtotal", "expression": "(long) ( cents * quantity )"}]

    def expression():
        return agent.parameters("propose_patch", s)["properties"]["expression"]

    assert "pattern" not in expression()
    s["feedback"] = {"feedback": "total: expected: <3000000000> but was: <-1294967296>"}
    assert "pattern" in expression()
    s["feedback"] = {"feedback": "expected: <499> but was: <0>"}
    assert "pattern" not in expression()


def test_model_resume_at_tool_boundary(monkeypatch):
    state = dict(job(), next="agent", trace="a" * 32)
    monkeypatch.setattr(agent, "request", lambda *_: ("read_logs", {}))
    monkeypatch.setattr(tools, "observe", lambda *_: {"message": "incorrect fee"})
    harness.run(state, lambda _: None, lambda: bool(state["events"]))
    assert state["status"] == "paused" and state["next"] == "agent"
    assert "read_logs" not in agent.options(state)
    assert "propose_patch" not in agent.options(state)
    state["status"] = "running"
    monkeypatch.setattr(agent, "request", lambda *_: ("read_file", {"file": "OrderService.java"}))
    harness.run(state, lambda _: None, lambda: len(state["events"]) == 2)
    assert "propose_patch" in agent.options(state)
    assert [c["name"] for c in state["calls"]] == ["read_logs", "read_file"]
