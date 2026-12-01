"""Read logs, redact them, and draft Jira stories. The monitor does not edit code."""

from __future__ import annotations

import re
from typing import Any

from factory_hooks import run_hook
from jira_client import jira_request
from product_guide import text_to_adf

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_TOKEN = re.compile(r"AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]+")


def redact(text: str) -> str:
    cleaned = _EMAIL.sub("[redacted]", text or "")
    return _TOKEN.sub("[redacted]", cleaned)


def classify(text: str, known: list[str] | tuple[str, ...]) -> str:
    line = (text or "").strip()
    lowered = line.lower()
    if not line or "level=debug" in lowered or lowered.startswith("debug"):
        return "noise"
    for item in known:
        token = str(item or "").strip()
        if token and token in line:
            return "known"
    return "new"


def draft_stories(
    text: str,
    *,
    known: list[str] | tuple[str, ...] | None = None,
    stories_today: int = 0,
    story_cap: int = 5,
    budget: str = "ok",
) -> list[dict[str, str]]:
    if run_hook("budget-burned", {"budget": budget}).status == "fail":
        return []
    cleaned = redact(text)
    drafts: list[dict[str, str]] = []
    opened = int(stories_today)
    for line in cleaned.splitlines():
        kind = classify(line, known or [])
        gate = run_hook("signal-classified", {"kind": kind})
        if gate.status == "fail":
            continue
        if kind != "new":
            continue
        room = run_hook(
            "story-from-signal",
            {"kind": "new", "stories_today": opened, "story_cap": story_cap},
        )
        if room.status == "fail":
            break
        ingested = run_hook("logs-ingested", {"text": line})
        if ingested.status == "fail":
            continue
        drafts.append(
            {
                "summary": "monitor: " + line[:80],
                "evidence": line,
                "kind": "new",
                "label": "from-monitor",
            }
        )
        opened += 1
    return drafts


def file_signal_stories(
    drafts: list[dict[str, Any]],
    *,
    project: str,
    issue_type: str,
    base: str,
    email: str,
    token: str,
    urlopen: Any = None,
    timeout: int = 20,
    parent: str = "",
) -> list[str]:
    keys: list[str] = []
    for draft in drafts:
        evidence = redact(str(draft.get("evidence") or ""))
        fields: dict[str, Any] = {
            "project": {"key": project},
            "summary": str(draft.get("summary") or "monitor signal"),
            "issuetype": {"name": issue_type},
            "labels": [str(draft.get("label") or "from-monitor")],
            "description": text_to_adf(evidence),
        }
        if parent:
            fields["parent"] = {"key": parent}
        data = jira_request(
            base,
            email,
            token,
            "/rest/api/3/issue",
            timeout=timeout,
            urlopen=urlopen,
            method="POST",
            payload={"fields": fields},
        )
        key = str((data or {}).get("key") or "").strip()
        if not key:
            raise RuntimeError("Jira create returned no issue key")
        keys.append(key)
    return keys
