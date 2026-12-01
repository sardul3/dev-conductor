"""Named gates for the production loop.

Slice 1 hosts the catalog and the green check. Deploy, monitoring, and
synthetic personas fail closed until a later slice arms them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

FAIL_STATES = {"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED"}
_KEY = re.compile(r"^[A-Z][A-Z0-9]+-\d+$")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_TOKEN = re.compile(r"AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]+")
_PROTECTED = {"main", "master"}


@dataclass(frozen=True)
class Hook:
    name: str
    stage: str
    mode: str


@dataclass(frozen=True)
class HookResult:
    name: str
    status: str
    detail: str


def checks_green(rollup: list[dict[str, Any]] | None, required: tuple[str, ...] = ("ci",)) -> tuple[bool, str]:
    items = list(rollup or [])
    if not items:
        return False, "no checks reported"
    by_name: dict[str, str] = {}
    for item in items:
        name = str(item.get("name") or "").strip()
        state = str(item.get("state") or item.get("conclusion") or "").upper()
        if state in FAIL_STATES:
            return False, f"{name or 'check'} {state}"
        if name:
            by_name[name] = state
    missing = [name for name in required if by_name.get(name) != "SUCCESS"]
    if missing:
        return False, "missing " + ", ".join(missing)
    return True, "green"


def _pass(name: str, detail: str = "ok") -> HookResult:
    return HookResult(name, "pass", detail)


def _fail(name: str, detail: str) -> HookResult:
    return HookResult(name, "fail", detail)


def _text(ctx: dict[str, Any], key: str) -> str:
    return str(ctx.get(key) or "").strip()


def _impl_path(path: str) -> bool:
    normalized = path.replace("\\", "/")
    wrapped = f"/{normalized.strip('/')}/"
    if "/test/" in wrapped or "/tests/" in wrapped:
        return False
    return "/src/main/" in wrapped


def _under(path: str, roots: list[str]) -> bool:
    for root in roots:
        base = str(root).rstrip("/")
        if base and (path == base or path.startswith(base + "/")):
            return True
    return False


def _rollup(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    raw = ctx.get("rollup")
    return list(raw) if isinstance(raw, list) else []


def _required(ctx: dict[str, Any]) -> tuple[str, ...]:
    raw = ctx.get("required")
    if raw is None:
        return ("ci",)
    return tuple(str(item) for item in raw)


def _h_stakeholder(ctx: dict[str, Any]) -> HookResult:
    name = "product-interview-start"
    return _pass(name) if _text(ctx, "stakeholder") else _fail(name, "stakeholder is blank")


def _h_pack(ctx: dict[str, Any]) -> HookResult:
    name = "product-pack-before-file"
    if not _text(ctx, "approved") or ctx.get("pack_clean") is not True:
        return _fail(name, "pack is not approved and clean")
    return _pass(name)


def _h_epic(ctx: dict[str, Any]) -> HookResult:
    name = "product-filed"
    return _pass(name) if _text(ctx, "epic") else _fail(name, "epic is blank")


def _h_cwd(ctx: dict[str, Any]) -> HookResult:
    name = "session-start"
    return _pass(name) if _text(ctx, "cwd") else _fail(name, "cwd is blank")


def _h_key(ctx: dict[str, Any]) -> HookResult:
    name = "issue-fetched"
    return _pass(name) if _KEY.match(_text(ctx, "key")) else _fail(name, "key is not a Jira key")


def _h_spec(ctx: dict[str, Any]) -> HookResult:
    name = "spec-before-approve"
    return _pass(name) if _text(ctx, "spec") else _fail(name, "spec is blank")


def _h_approved(ctx: dict[str, Any]) -> HookResult:
    name = "spec-approved"
    return _pass(name) if _text(ctx, "approved") else _fail(name, "approval is blank")


def _h_plan(ctx: dict[str, Any]) -> HookResult:
    name = "plan-required"
    if _text(ctx, "risk").lower() == "safe" or _text(ctx, "plan"):
        return _pass(name)
    return _fail(name, "normal and sensitive work need a plan")


def _h_test_writer(ctx: dict[str, Any]) -> HookResult:
    name = "test-writer-pre-tool"
    if _text(ctx, "stage") == "test-writer" and _impl_path(_text(ctx, "path")):
        return _fail(name, "test-writer cannot read implementation")
    return _pass(name)


def _h_tests(ctx: dict[str, Any]) -> HookResult:
    name = "tests-written"
    return _pass(name) if _text(ctx, "tests") else _fail(name, "tests are blank")


def _h_writer(ctx: dict[str, Any]) -> HookResult:
    name = "writer-before-edit"
    paths = [str(item) for item in (ctx.get("paths") or [])]
    roots = [str(item) for item in (ctx.get("ticket_paths") or [])]
    if paths and all(_under(path, roots) for path in paths):
        return _pass(name)
    return _fail(name, "edit is outside the ticket")


def _h_fixer(ctx: dict[str, Any]) -> HookResult:
    name = "fixer-guard"
    if ctx.get("tests_unchanged") is True and ctx.get("thresholds_unchanged") is True and ctx.get("within_ticket") is True:
        return _pass(name)
    return _fail(name, "fixer moved a test, a threshold, or the ticket boundary")


def _h_verify_before(ctx: dict[str, Any]) -> HookResult:
    name = "verify-before"
    return _pass(name) if _text(ctx, "test_cmd") else _fail(name, "test command is blank")


def _h_verify_failed(ctx: dict[str, Any]) -> HookResult:
    name = "verify-failed"
    if _text(ctx, "verify") == "red" and _text(ctx, "detail"):
        return _pass(name)
    return _fail(name, "a red verify needs a detail")


def _h_verify_passed(ctx: dict[str, Any]) -> HookResult:
    name = "verify-passed"
    return _pass(name) if _text(ctx, "verify") == "green" else _fail(name, "verify is not green")


def _h_review_before(ctx: dict[str, Any]) -> HookResult:
    name = "review-before"
    return _pass(name) if _text(ctx, "spec") else _fail(name, "spec is blank")


def _h_blocker(ctx: dict[str, Any]) -> HookResult:
    name = "review-blocker"
    if _text(ctx, "verdict").lower() == "blocker":
        return _fail(name, "blocker review")
    return _pass(name)


def _h_branch(name: str, ctx: dict[str, Any]) -> HookResult:
    if _text(ctx, "branch").lower() in _PROTECTED:
        return _fail(name, "refusing main or master")
    if not _text(ctx, "branch"):
        return _fail(name, "branch is blank")
    return _pass(name)


def _h_pr_before(ctx: dict[str, Any]) -> HookResult:
    name = "pr-before-create"
    return _pass(name) if _text(ctx, "verify") == "green" else _fail(name, "verify is not green")


def _h_pr_opened(ctx: dict[str, Any]) -> HookResult:
    name = "pr-opened"
    try:
        number = int(ctx.get("pr") or 0)
    except (TypeError, ValueError):
        number = 0
    return _pass(name) if number > 0 else _fail(name, "pull request number is missing")


def _h_checks_required(ctx: dict[str, Any]) -> HookResult:
    name = "checks-required"
    ok, detail = checks_green(_rollup(ctx), _required(ctx))
    return _pass(name) if ok else _fail(name, detail)


def _h_checks_green(ctx: dict[str, Any]) -> HookResult:
    name = "checks-green"
    ok, detail = checks_green(_rollup(ctx), ())
    return _pass(name) if ok else _fail(name, detail)


def _h_merge_before(ctx: dict[str, Any]) -> HookResult:
    name = "merge-before"
    ok, detail = checks_green(_rollup(ctx), _required(ctx))
    if not ok:
        return _fail(name, detail)
    if _text(ctx, "review").upper() != "APPROVED":
        return _fail(name, "review is not approved")
    if _text(ctx, "risk").lower() == "sensitive" and not _text(ctx, "human"):
        return _fail(name, "sensitive work needs a named person")
    return _pass(name)


def _h_merged(ctx: dict[str, Any]) -> HookResult:
    name = "merged"
    return _pass(name) if _text(ctx, "sha") else _fail(name, "sha is blank")


def _h_deploy(ctx: dict[str, Any]) -> HookResult:
    name = "deploy-before"
    if ctx.get("deploy_armed") is True and _text(ctx, "environment") in {"staging", "production"}:
        return _pass(name)
    return _fail(name, "deploy is not armed")


def _h_health(ctx: dict[str, Any]) -> HookResult:
    name = "staging-health"
    return _pass(name) if _text(ctx, "health") == "ok" else _fail(name, "staging is not healthy")


def _h_promote(ctx: dict[str, Any]) -> HookResult:
    name = "promote-before"
    if _text(ctx, "health") != "ok" or ctx.get("rollback_armed") is not True:
        return _fail(name, "promote needs a healthy staging slot and an armed rollback")
    if _text(ctx, "risk").lower() == "sensitive" and not _text(ctx, "human"):
        return _fail(name, "sensitive production needs a named person")
    return _pass(name)


def _h_rollout(ctx: dict[str, Any]) -> HookResult:
    name = "rollout-failed"
    return _pass(name) if ctx.get("rollback_started") is True else _fail(name, "rollback has not started")


def _h_rollback(ctx: dict[str, Any]) -> HookResult:
    name = "rollback-done"
    if _text(ctx, "release_id") and _text(ctx, "health") == "ok":
        return _pass(name)
    return _fail(name, "rollback did not return a healthy release")


def _h_logs(ctx: dict[str, Any]) -> HookResult:
    name = "logs-ingested"
    text = str(ctx.get("text") or "")
    if _EMAIL.search(text) or _TOKEN.search(text):
        return _fail(name, "log text contains an email or a token")
    if not text.strip():
        return _fail(name, "log text is blank")
    return _pass(name)


def _h_signal(ctx: dict[str, Any]) -> HookResult:
    name = "signal-classified"
    if _text(ctx, "kind") in {"noise", "known", "new"}:
        return _pass(name)
    return _fail(name, "kind must be noise, known, or new")


def _h_story(ctx: dict[str, Any]) -> HookResult:
    name = "story-from-signal"
    if _text(ctx, "kind") != "new":
        return _pass(name)
    try:
        opened = int(ctx.get("stories_today") or 0)
        cap = int(ctx.get("story_cap") or 0)
    except (TypeError, ValueError):
        return _fail(name, "story cap is not a number")
    if opened < cap:
        return _pass(name)
    return _fail(name, "daily story cap is full")


def _h_synthetic(ctx: dict[str, Any]) -> HookResult:
    name = "synthetic-run-start"
    target = _text(ctx, "target")
    if target == "staging":
        return _pass(name)
    if target == "production" and ctx.get("writes") is False:
        return _pass(name)
    return _fail(name, "production synthetic runs are read-only")


def _h_journey(ctx: dict[str, Any]) -> HookResult:
    name = "synthetic-failed"
    if _text(ctx, "journey") == "pass" or ctx.get("story_drafted") is True:
        return _pass(name)
    return _fail(name, "a failed journey needs a drafted story")


def _h_budget(ctx: dict[str, Any]) -> HookResult:
    name = "budget-burned"
    return _pass(name) if _text(ctx, "budget") == "ok" else _fail(name, "error budget is burned")


def _h_lesson(ctx: dict[str, Any]) -> HookResult:
    name = "oncall-lesson"
    return _pass(name) if _text(ctx, "lesson") else _fail(name, "lesson is blank")


Handler = Callable[[dict[str, Any]], HookResult]

HANDLERS: dict[str, Handler] = {
    "product-interview-start": _h_stakeholder,
    "product-pack-before-file": _h_pack,
    "product-filed": _h_epic,
    "session-start": _h_cwd,
    "issue-fetched": _h_key,
    "spec-before-approve": _h_spec,
    "spec-approved": _h_approved,
    "plan-required": _h_plan,
    "test-writer-pre-tool": _h_test_writer,
    "tests-written": _h_tests,
    "writer-before-edit": _h_writer,
    "fixer-guard": _h_fixer,
    "verify-before": _h_verify_before,
    "verify-failed": _h_verify_failed,
    "verify-passed": _h_verify_passed,
    "review-before": _h_review_before,
    "review-blocker": _h_blocker,
    "commit-before": lambda ctx: _h_branch("commit-before", ctx),
    "push-before": lambda ctx: _h_branch("push-before", ctx),
    "pr-before-create": _h_pr_before,
    "pr-opened": _h_pr_opened,
    "checks-required": _h_checks_required,
    "checks-green": _h_checks_green,
    "merge-before": _h_merge_before,
    "merged": _h_merged,
    "deploy-before": _h_deploy,
    "staging-health": _h_health,
    "promote-before": _h_promote,
    "rollout-failed": _h_rollout,
    "rollback-done": _h_rollback,
    "logs-ingested": _h_logs,
    "signal-classified": _h_signal,
    "story-from-signal": _h_story,
    "synthetic-run-start": _h_synthetic,
    "synthetic-failed": _h_journey,
    "budget-burned": _h_budget,
    "oncall-lesson": _h_lesson,
}

CATALOG: tuple[Hook, ...] = (
    Hook("product-interview-start", "product", "observe"),
    Hook("product-pack-before-file", "product", "fail"),
    Hook("product-filed", "product", "fail"),
    Hook("session-start", "ticket", "observe"),
    Hook("issue-fetched", "ticket", "fail"),
    Hook("spec-before-approve", "ticket", "fail"),
    Hook("spec-approved", "ticket", "fail"),
    Hook("plan-required", "ticket", "fail"),
    Hook("test-writer-pre-tool", "ticket", "fail"),
    Hook("tests-written", "ticket", "fail"),
    Hook("writer-before-edit", "ticket", "fail"),
    Hook("fixer-guard", "ticket", "fail"),
    Hook("verify-before", "ticket", "fail"),
    Hook("verify-failed", "ticket", "fail"),
    Hook("verify-passed", "ticket", "fail"),
    Hook("review-before", "ticket", "observe"),
    Hook("review-blocker", "ticket", "fail"),
    Hook("commit-before", "ticket", "fail"),
    Hook("push-before", "ticket", "fail"),
    Hook("pr-before-create", "ticket", "fail"),
    Hook("pr-opened", "ticket", "observe"),
    Hook("checks-required", "merge", "fail"),
    Hook("checks-green", "merge", "fail"),
    Hook("merge-before", "merge", "fail"),
    Hook("merged", "merge", "observe"),
    Hook("deploy-before", "deploy", "fail"),
    Hook("staging-health", "deploy", "fail"),
    Hook("promote-before", "deploy", "fail"),
    Hook("rollout-failed", "deploy", "fail"),
    Hook("rollback-done", "deploy", "fail"),
    Hook("logs-ingested", "monitor", "fail"),
    Hook("signal-classified", "monitor", "fail"),
    Hook("story-from-signal", "monitor", "fail"),
    Hook("synthetic-run-start", "monitor", "fail"),
    Hook("synthetic-failed", "monitor", "fail"),
    Hook("budget-burned", "monitor", "fail"),
    Hook("oncall-lesson", "monitor", "observe"),
)


def run_hook(name: str, ctx: dict[str, Any] | None = None) -> HookResult:
    handler = HANDLERS.get(name)
    if handler is None:
        return _fail(name, "unknown hook")
    return handler(dict(ctx or {}))


def run_stage(stage: str, ctx: dict[str, Any] | None = None) -> list[HookResult]:
    results: list[HookResult] = []
    payload = dict(ctx or {})
    for hook in CATALOG:
        if hook.stage != stage:
            continue
        result = run_hook(hook.name, payload)
        results.append(result)
        if hook.mode == "fail" and result.status == "fail":
            break
    return results
