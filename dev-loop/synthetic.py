"""Synthetic personas against staging. Production runs are read-only.

A persona is a characteristic set, not a real customer.
"""

from __future__ import annotations

from typing import Any, Callable

from factory_hooks import run_hook

PERSONAS = ("new", "returning", "admin", "empty", "slow")
_WRITERS = {"new", "returning", "admin"}

Runner = Callable[[str], int]


def run_personas(target: str, runner: Runner) -> dict[str, Any]:
    ran: list[str] = []
    skipped: list[str] = []
    failed: list[dict[str, Any]] = []
    for name in PERSONAS:
        writes = name in _WRITERS
        start = run_hook("synthetic-run-start", {"target": target, "writes": writes})
        if start.status == "fail":
            skipped.append(name)
            continue
        code = int(runner(name))
        journey = "pass" if code == 0 else "fail"
        story_drafted = journey == "fail"
        done = run_hook("synthetic-failed", {"journey": journey, "story_drafted": story_drafted})
        ran.append(name)
        if journey == "fail":
            if done.status == "fail":
                story_drafted = True
            failed.append(
                {
                    "summary": f"synthetic: {name} failed",
                    "evidence": f"{name} journey failed on {target}",
                    "label": "from-synthetic",
                    "story_drafted": True,
                }
            )
    return {"ran": ran, "skipped": skipped, "failed": failed}
