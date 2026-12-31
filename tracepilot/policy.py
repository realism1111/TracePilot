"""Offline teaching policy, isolated from autonomous repair."""

import os

from pydantic import BaseModel, ConfigDict, Field

from .repair import CASES, EDITS

PROFILES = ("rules", "api", "local", "tuned")
REASONS = {
    "label": "A nullable note is dereferenced before checking for null.",
    "deliveryFee": "The shipping threshold incorrectly excludes equality at 5000 cents.",
    "subtotal": "Two int operands overflow before Java promotes the result to long.",
}


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    choice: str = Field(min_length=1, max_length=60)
    reason: str = Field(min_length=1, max_length=400)


def available(name):
    return name == "rules" or (
        name in PROFILES and all(os.getenv(name.upper() + suffix) for suffix in ("_URL", "_MODEL"))
    )


def decide(state, role):
    evidence = state["evidence"]
    method = evidence["spans"]["method"]
    diagnosis = role == "diagnose"
    choices = (
        list(REASONS)
        if diagnosis
        else [
            k
            for k, (key, _) in EDITS.items()
            if CASES[key][0] == state["method"] and k not in state["tried"]
        ]
    )
    if not choices:
        raise ValueError("no_candidates")
    if state["model"] == "rules":
        if diagnosis:
            return Decision(choice=method, reason=REASONS[method]), 0
        choice = choices[-1] if state["control"] and not state["tried"] else choices[0]
        return Decision(choice=choice, reason=EDITS[choice][1]), 0

    raise ValueError("rules_only")
