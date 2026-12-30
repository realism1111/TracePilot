import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from tracepilot import api, harness, policy, repair, tools


def evidence(trace):
    return {"spans": {"method": "label"}, "logs": {"message": "null note"}, "metrics": {"failed": True}}


@pytest.fixture
def lab(monkeypatch):
    def probe(*args, **kwargs):
        return httpx.Response(
            200,
            json={"trace": "a" * 32, "failed": True},
            request=httpx.Request("POST", "http://orders"),
        )

    monkeypatch.setattr(harness.httpx, "post", probe)
    monkeypatch.setattr(tools, "evidence", evidence)

    def verify(case, edit=None):
        return dict(
            target=bool(edit),
            regression=edit != "blank_all",
            compile=True,
            ms=12,
            patch=repair.candidate(case, edit)[1],
        )

    monkeypatch.setattr(repair, "verify", verify)


def execute(c, **kw):
    key = c.post("/api/jobs", json={"case": "note", **kw}).json()["id"]
    path = f"/api/jobs/{key}"
    frames = c.get(path + "/stream").text
    state = json.loads(frames.strip().splitlines()[-1][6:])
    return path, state


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_feedback_and_gate(lab, tmp_path, action):
    with TestClient(api.create(tmp_path / "test.db")) as c:
        path, state = execute(c, control=True)
        assert state["status"] == "pending"
        assert state["tried"] == ["blank_all", "null_guard"]
        assert not state["checks"][0]["regression"]
        assert c.get(path + "/patch").status_code == 409
        assert c.post(path + "/" + action).is_success
        assert c.get(path + "/patch").is_success == (action == "approve")
        assert c.post(path + "/approve").status_code == 409
        assert len(c.get("/api/jobs").json()) == 1


def test_exhaustion(lab, tmp_path):
    with TestClient(api.create(tmp_path / "test.db")) as c:
        path, state = execute(c, control=True, attempts=1)
        assert state["status"] == "blocked"
        assert c.post(path + "/approve").status_code == 409
        assert c.get(path + "/patch").status_code == 409


def test_invalid_input(tmp_path, monkeypatch):
    monkeypatch.delenv("API_MODEL", raising=False)
    with TestClient(api.create(tmp_path / "test.db")) as c:
        for body in [{"case": "other"}, {"case": "fee", "attempts": 9}, {"case": "note", "url": "bad"}]:
            assert c.post("/api/jobs", json=body).status_code == 422
        assert c.post("/api/jobs", json={"case": "fee", "model": "api"}).status_code == 409
        assert (
            c.post("/api/jobs", headers={"Origin": "http://other"}, json={"case": "note"}).status_code
            == 403
        )


def test_restore_after_restart(lab, tmp_path):
    path = tmp_path / "state.db"
    item = dict(
        api.Job(case="note").model_dump(),
        id="paused",
        status="running",
        events=[],
        next="diagnose",
        evidence=evidence(""),
        created=time.time(),
        tried=[],
        checks=[],
        reserved=0,
    )
    api.Store(path).save(item)
    with TestClient(api.create(path)) as c:
        url = "/api/jobs/paused"
        assert c.get(url).json()["status"] == "paused"
        assert c.post(url + "/resume").is_success
        c.get(url + "/stream")
        s = c.get(url).json()
        assert s["status"] == "pending" and s["events"][0]["node"] == "diagnose"


@pytest.mark.parametrize("profile", ["api", "tuned", "local"])
def test_provider(monkeypatch, profile):
    monkeypatch.setenv(profile.upper() + "_URL", "http://model/v1")
    monkeypatch.setenv(profile.upper() + "_KEY", "secret")
    monkeypatch.setenv(profile.upper() + "_MODEL", "fixture")

    def model(url, headers, json, **kw):
        assert url == "http://model/v1/chat/completions"
        assert headers["Authorization"] == "Bearer secret"
        assert "secret" not in str(json)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"choice":"label","reason":"null"}'}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(policy.httpx, "post", model)
    state = dict(evidence=evidence(""), model=profile, reserved=0, budget=10000)
    assert policy.decide(state, "diagnose")[0].choice == "label"
    with pytest.raises(ValueError, match="context_budget"):
        policy.decide(dict(state, budget=1), "diagnose")


def test_tool_restrictions():
    for case, edit in [("fee", "null_guard"), ("note", "arbitrary")]:
        with pytest.raises(ValueError):
            repair.candidate(case, edit)
    with pytest.raises(ValueError):
        tools.read_sample("../test", "spans")


@pytest.mark.parametrize("case", repair.CASES)
def test_java_verification(case):
    if not repair.JUNIT.is_file():
        pytest.fail("Build lab/pom.xml before the Python suite")
    baseline = repair.verify(case)
    assert not baseline["target"] and baseline["regression"]
    result = repair.verify(case, repair.CASES[case][2])
    assert result["target"] and result["regression"] and result["patch"]
