"""Spec and architecture approval files the skills tell the agent to write."""

from __future__ import annotations

import json
from pathlib import Path

from progress import record

DEFAULT_ARCH = {"enabled": False, "require_review": False, "reason": "off"}


def write_default_arch_manifest(run: Path) -> Path:
    """Write arch_studio.json once. A later edit of the file is kept."""
    path = run / "arch_studio.json"
    if path.is_file():
        return path
    path.write_text(json.dumps(DEFAULT_ARCH, indent=2) + "\n", encoding="utf-8")
    return path


def _read_manifest(run: Path) -> dict:
    path = run / "arch_studio.json"
    if not path.is_file():
        return dict(DEFAULT_ARCH)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"dev-loop: arch_studio.json is not valid JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise SystemExit("dev-loop: arch_studio.json must be an object")
    return data


def arch_status(run: Path) -> dict:
    data = _read_manifest(run)
    spec = run / "spec.md"
    has_spec = spec.is_file() and bool(spec.read_text(encoding="utf-8").strip())
    return {
        "enabled": bool(data.get("enabled")),
        "require_review": bool(data.get("require_review")),
        "reason": str(data.get("reason") or ""),
        "arch_approved": (run / "ARCH_APPROVED").is_file(),
        "spec_approved": (run / "SPEC_APPROVED").is_file() or (run / "APPROVED").is_file(),
        "has_spec": has_spec,
    }


def arch_approve(run: Path, note: str = "") -> dict:
    run.mkdir(parents=True, exist_ok=True)
    text = note.strip() or "architecture approved"
    (run / "ARCH_APPROVED").write_text(text + "\n", encoding="utf-8")
    rejected = run / "ARCH_REJECTED"
    if rejected.is_file():
        rejected.unlink()
    record(run, "arch", "approved", ticket=run.name, note=text)
    return arch_status(run)


def arch_reject(run: Path, note: str) -> dict:
    text = (note or "").strip()
    if not text:
        raise SystemExit("dev-loop: arch reject needs --note")
    run.mkdir(parents=True, exist_ok=True)
    (run / "ARCH_REJECTED").write_text(text + "\n", encoding="utf-8")
    approved = run / "ARCH_APPROVED"
    if approved.is_file():
        approved.unlink()
    record(run, "arch", "rejected", ticket=run.name, note=text)
    return arch_status(run)


def approve_spec(run: Path, approver: str = "") -> dict:
    spec = run / "spec.md"
    if not spec.is_file() or not spec.read_text(encoding="utf-8").strip():
        raise SystemExit(f"dev-loop: spec.md is missing or empty in {run}")
    status = arch_status(run)
    if status["require_review"] and not status["arch_approved"]:
        raise SystemExit("dev-loop: architecture review required — ARCH_APPROVED missing")
    who = approver.strip() or "spec approved"
    run.mkdir(parents=True, exist_ok=True)
    (run / "SPEC_APPROVED").write_text(who + "\n", encoding="utf-8")
    (run / "APPROVED").write_text("", encoding="utf-8")
    (run / "SESSION_DONE").write_text("", encoding="utf-8")
    (run / "STAGE_DONE").write_text("", encoding="utf-8")
    record(run, "spec", "approved", ticket=run.name, note=who)
    return arch_status(run)
