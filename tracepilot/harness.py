"""LangGraph orchestrates roles. The runtime records every completed boundary."""

import os
import time
from typing import TypedDict

import httpx
from langgraph.graph import END, START, StateGraph

from . import agent, policy, repair, tools


def planner(s):
    r = httpx.post(f"{tools.LAB_URL}/probe/{s['case']}", timeout=10, trust_env=False)
    r.raise_for_status()
    obs = r.json()
    if not obs["failed"]:
        raise ValueError("not_reproduced")
    s["trace"] = obs["trace"]
    return ("collect" if s["model"] == "rules" else "agent"), s["trace"]


def collect(s):
    s["evidence"] = tools.evidence(s["trace"])
    s["transport"] = os.getenv("TOOL_TRANSPORT", "http")
    return "diagnose", s["evidence"]["logs"]["message"]


def diagnose(s):
    decision, charge = policy.decide(s, "diagnose")
    s["reserved"] += charge
    s.update(method=decision.choice, reason=decision.reason)
    if decision.choice != repair.CASES[s["case"]][0]:
        return "blocked", "diagnosis_mismatch"
    return "baseline", decision.reason


def baseline(s):
    check = repair.verify(s["case"])
    s["baseline"] = check
    if check["target"] or not check["regression"]:
        return "blocked", "invalid_baseline"
    return ("code" if s["model"] == "rules" else "verify"), "reproduced"


def code(s):
    decision, charge = policy.decide(s, "code")
    s["reserved"] += charge
    if decision.choice in s["tried"]:
        return "blocked", "repeated_edit"
    _, patch = repair.candidate(s["case"], decision.choice)
    s["tried"].append(decision.choice)
    s.update(patch=patch, proposal=decision.reason)
    return "verify", decision.choice


def verify(s):
    if s["model"] == "rules":
        result = repair.verify(s["case"], s["tried"][-1])
    else:
        result = repair.verify(s["case"], proposal=s["proposals"][-1])
    if result.pop("patch") != s["patch"]:
        return "blocked", "source_changed"
    s["checks"].append(result)
    s["feedback"] = result
    if result["compile"] and result["target"] and result["regression"]:
        return "review", "passed"
    if len(s["tried"]) >= s["attempts"]:
        return "blocked", "attempt_limit"
    return ("code" if s["model"] == "rules" else "agent"), "retry"


def review(s):
    if not (
        s["checks"][-1]["compile"]
        and s["checks"][-1]["target"]
        and s["checks"][-1]["regression"]
        and s["baseline"]["regression"]
        and not s["baseline"]["target"]
        and s["patch"]
    ):
        raise ValueError("review_denied")
    return "pending", "human_review"


NODES = {
    "agent": agent.step,
    "plan": planner,
    "collect": collect,
    "diagnose": diagnose,
    "baseline": baseline,
    "code": code,
    "verify": verify,
    "review": review,
}


class GraphState(TypedDict):
    task: dict


def run(task, save, stopping):
    """Checkpoint after each completed operation. Resume at the next graph node."""
    graph = StateGraph(GraphState)

    def dispatch(data):
        s = data["task"]
        name = s["next"]
        if stopping():
            s["status"] = "paused"
            save(s)
            return {"task": s}
        start = time.monotonic()
        try:
            target, message = NODES[name](s)
        except Exception as exc:
            target = "failed"
            # No raw endpoint errors, model payloads, secret-bearing paths or environment.
            message = (
                str(exc)
                if type(exc) in (ValueError, RuntimeError)
                and str(exc)
                in {
                    "context_budget",
                    "invalid_decision",
                    "lab_not_built",
                    "not_reproduced",
                    "java_failed",
                    "git_failed",
                    "javac_failed",
                    "test_infrastructure",
                    "no_candidates",
                    "edit_denied",
                    "invalid_sample",
                    "review_denied",
                }
                else type(exc).__name__
            )
        s["events"].append(
            {
                "node": name,
                "message": message,
                "time": time.time(),
                "ms": round((time.monotonic() - start) * 1000),
                "to": target,
            }
        )
        if target in NODES:
            s["next"] = target
        else:
            s["status"] = target
        save(s)
        return {"task": s}

    def route(data):
        s = data["task"]
        return s["next"] if s["status"] == "running" else END

    for key in NODES:
        graph.add_node(key, dispatch)
        graph.add_conditional_edges(key, route)
    graph.add_conditional_edges(START, route)
    graph.compile().invoke({"task": task}, config={"recursion_limit": 25})
