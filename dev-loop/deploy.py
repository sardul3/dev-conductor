"""Staging deploy, promote, and rollback.

Commands come from config. This module does not call a cloud provider.
A destructive migration cannot roll back by redeploying the old build.
"""

from __future__ import annotations

from typing import Any, Callable

from factory_hooks import run_hook

Runner = Callable[[str], tuple[int, str]]


class ReleaseError(RuntimeError):
    pass


def release_cycle(ctx: dict[str, Any], runner: Runner) -> dict[str, Any]:
    armed = ctx.get("deploy_armed") is True
    environment = str(ctx.get("environment") or "staging")
    gate = run_hook("deploy-before", {"deploy_armed": armed, "environment": environment})
    if gate.status == "fail":
        raise ReleaseError(gate.detail)
    if str(ctx.get("migration") or "") == "destructive" and str(ctx.get("rollback_strategy") or "") == "redeploy":
        raise ReleaseError("a destructive migration cannot roll back by redeploying the old build")

    stage_code, _stage_out = runner(str(ctx.get("staging_cmd") or ""))
    if stage_code != 0:
        return {"action": "failed", "promoted": False, "release_id": str(ctx.get("release_id") or "")}

    if _unhealthy(ctx, runner):
        return _rollback(ctx, runner)
    if str(ctx.get("regression_cmd") or "").strip():
        regress_code, _regress_out = runner(str(ctx["regression_cmd"]))
        if regress_code != 0:
            return _rollback(ctx, runner)

    promote = run_hook(
        "promote-before",
        {
            "health": "ok",
            "rollback_armed": ctx.get("rollback_armed") is True,
            "risk": str(ctx.get("risk") or "normal"),
            "human": str(ctx.get("human") or ""),
        },
    )
    if promote.status == "fail":
        return {"action": "staged", "promoted": False, "release_id": str(ctx.get("release_id") or ""), "detail": promote.detail}

    promote_code, _promote_out = runner(str(ctx.get("promote_cmd") or ""))
    if promote_code != 0:
        return _rollback(ctx, runner)
    return {"action": "promoted", "promoted": True, "release_id": str(ctx.get("release_id") or "")}


def _unhealthy(ctx: dict[str, Any], runner: Runner) -> bool:
    code, _out = runner(str(ctx.get("health_cmd") or ""))
    health = "ok" if code == 0 else "down"
    gate = run_hook("staging-health", {"health": health})
    return gate.status == "fail"


def _rollback(ctx: dict[str, Any], runner: Runner) -> dict[str, Any]:
    if str(ctx.get("migration") or "") == "destructive" and str(ctx.get("rollback_strategy") or "") == "redeploy":
        raise ReleaseError("a destructive migration cannot roll back by redeploying the old build")
    started = run_hook("rollout-failed", {"rollback_started": True})
    if started.status == "fail":
        raise ReleaseError(started.detail)
    rollback_code, _rollback_out = runner(str(ctx.get("rollback_cmd") or ""))
    health_code, _health_out = runner(str(ctx.get("health_cmd") or ""))
    health = "ok" if rollback_code == 0 and health_code == 0 else "down"
    done = run_hook(
        "rollback-done",
        {"release_id": str(ctx.get("release_id") or ""), "health": health},
    )
    if done.status == "fail":
        raise ReleaseError(done.detail)
    return {"action": "rolled-back", "promoted": False, "release_id": str(ctx.get("release_id") or "")}
