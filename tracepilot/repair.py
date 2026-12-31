"""Compile trusted fixtures with a reviewed control edit or a validated Java expression."""

import difflib
import os
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "lab"
SOURCE = LAB / "src/main/java/dev/tracepilot/OrderService.java"
TEST = LAB / "verification/OrderContract.java"
JUNIT = LAB / "target/junit.jar"
CASES = {
    "note": ("label", "return note.strip();", "null_guard"),
    "fee": ("deliveryFee", "return cents > 5000 ? 0 : 499;", "inclusive"),
    "total": ("subtotal", "return cents * quantity;", "widen_first"),
}
# Second choice in each pair is an intentionally inadequate control.
EDITS = {
    "null_guard": ("note", 'return note == null ? "" : note.strip();'),
    "blank_all": ("note", 'return "";'),
    "inclusive": ("fee", "return cents >= 5000 ? 0 : 499;"),
    "free_all": ("fee", "return 0;"),
    "widen_first": ("total", "return (long) cents * quantity;"),
    "widen_last": ("total", "return (long) (cents * quantity);"),
}
RELATIVE = "lab/src/main/java/dev/tracepilot/OrderService.java"


def candidate(case, edit):
    source = SOURCE.read_text(encoding="utf8")
    before = CASES[case][1]
    if edit is None:
        return source, ""
    if edit not in EDITS or EDITS[edit][0] != case or source.count(before) != 1:
        raise ValueError("edit_denied")
    changed = source.replace(before, EDITS[edit][1])
    patch = "".join(
        difflib.unified_diff(
            source.splitlines(True), changed.splitlines(True), "a/" + RELATIVE, "b/" + RELATIVE
        )
    )
    return changed, patch


def execute(cwd, *args, allowed=(0,)):
    clean = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TMPDIR", "TMP", "TEMP", "JAVA_HOME", "LANG"}
    }
    clean.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(
        args,
        cwd=cwd,
        env=clean,
        timeout=35,
        capture_output=True,
        encoding="utf8",
        errors="replace",
        stdin=subprocess.DEVNULL,
    )
    if result.returncode not in allowed:
        raise RuntimeError(f"{args[0]}_failed")
    return result


def verify(case, edit=None, *, proposal=None):
    if case not in CASES or not JUNIT.is_file():
        raise ValueError("lab_not_built")
    if proposal is not None:
        from .edits import build

        generated = build(proposal["method"], proposal["expression"])
        source, patch = generated.source, generated.patch
    else:
        source, patch = candidate(case, edit)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="tp-") as tmp:
        repo = Path(tmp)
        work = repo / "trial"
        execute(repo, "git", "init", "-q")
        (repo / SOURCE.name).write_bytes(SOURCE.read_bytes())
        execute(repo, "git", "add", SOURCE.name)
        execute(
            repo,
            "git",
            "-c",
            "user.name=TracePilot",
            "-c",
            "user.email=lab@example.invalid",
            "commit",
            "-qm",
            "baseline",
        )
        execute(repo, "git", "worktree", "add", "-q", "--detach", str(work), "HEAD")
        (work / SOURCE.name).write_text(source, encoding="utf8")
        compiled = execute(
            work,
            "javac",
            "-J-Duser.language=en",
            "-J-Xmx128m",
            "-proc:none",
            "-encoding",
            "UTF-8",
            "-d",
            ".",
            "-cp",
            str(JUNIT),
            SOURCE.name,
            str(TEST),
            allowed=(0, 1),
        )
        if compiled.returncode:
            if proposal is None:
                raise RuntimeError("javac_failed")
            return {
                "compile": False,
                "target": None,
                "regression": None,
                "patch": patch,
                "ms": round((time.monotonic() - start) * 1000),
                "feedback": compiled.stderr.replace(str(work), "<trial>").replace(
                    str(TEST), "OrderContract.java"
                )[:600],
            }
        checks = {}
        failures = []
        for method in [case, "regression"]:
            result = execute(
                work,
                "java",
                "-Duser.language=en",
                "-Xmx128m",
                "-jar",
                str(JUNIT),
                "execute",
                "--class-path",
                ".",
                "--select-method",
                f"dev.tracepilot.OrderContract#{method}",
                "--fail-if-no-tests",
                "--disable-banner",
                "--disable-ansi-colors",
                "--details=summary",
                allowed=(0, 1),
            )
            if "1 tests successful" not in result.stdout and "1 tests failed" not in result.stdout:
                raise RuntimeError("test_infrastructure")
            checks[method] = result.returncode == 0
            if result.returncode:
                detail = next(
                    (line.strip() for line in result.stdout.splitlines() if "=>" in line),
                    "contract failed",
                )
                failures.append(f"{method}: {detail[:280]}")
        return {
            "compile": True,
            "target": checks[case],
            "regression": checks["regression"],
            "ms": round((time.monotonic() - start) * 1000),
            "patch": patch,
            "feedback": "\n".join(failures),
        }
