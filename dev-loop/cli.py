#!/usr/bin/env python3
"""dev-loop CLI. After install: python3 ~/.claude/hooks/dev-loop/cli.py"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from brief import Document, emit, fail  # noqa: E402
from brief.ports import (  # noqa: E402
    HomePort,
    InferPort,
    KeysPort,
    PollPort,
    ProgressPort,
    ReposPort,
    StatusPort,
    TicketPort,
)
from config import example_yaml, load_config  # noqa: E402
from conductor import continue_loop, fetch_issue, require_key, require_repo, start  # noqa: E402
from memory import index_is_fresh, load_or_build  # noqa: E402
from paths import run_dir  # noqa: E402
from state import load_state  # noqa: E402
from verify_infer import infer_recipe, run_verify  # noqa: E402


def _cfg(ns: argparse.Namespace):
    path = getattr(ns, "config", None)
    return load_config(Path(path).expanduser() if path else None)


def _fmt(ns: argparse.Namespace) -> str:
    return str(getattr(ns, "format", None) or "brief")


def _full(ns: argparse.Namespace) -> bool:
    return bool(getattr(ns, "full", False))


def _show(text: str) -> int:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def cmd_home(ns: argparse.Namespace) -> int:
    return _show(HomePort().view(fmt=_fmt(ns), full=_full(ns)))


def cmd_route(ns: argparse.Namespace) -> int:
    from route_intent import route_intent

    words = [word for word in (ns.words or []) if word != "--"]
    routed = route_intent(" ".join(words))
    mode = str(routed["mode"])
    help_line = {
        "ask": "In the agent chat, /dev-loop asks product or ticket. A shell has no /dev-loop command. Run `route -- <sentence>` or `route KEY`.",
        "tickets": "Start the named ticket. Several keys: ask which one.",
        "product": "Load product-guide. Their text is the opening. Do not start a ticket.",
    }[mode]
    keys = routed["keys"] if isinstance(routed["keys"], list) else []
    doc = Document(
        bin="cli.py",
        description=f"route {mode}",
        meta={
            "mode": mode,
            "keys": " ".join(str(key) for key in keys),
            "repo": routed["repo"] or "",
            "prompt": routed["prompt"] or "",
        },
        help=(help_line,),
    )
    return _show(emit(doc, fmt=_fmt(ns), full=_full(ns)))


def cmd_keys(ns: argparse.Namespace) -> int:
    return _show(KeysPort().view(cfg=_cfg(ns), fmt=_fmt(ns), full=_full(ns)))


def cmd_start(ns: argparse.Namespace) -> int:
    from budget import BudgetExhausted
    from pick import resolve_repo

    cfg = _cfg(ns)
    repo = resolve_repo(cfg, ns.repo, require=None)
    try:
        start(ns.key, repo, cfg)
    except BudgetExhausted as exc:
        return fail(str(exc), code=2)
    return 0


def cmd_continue(ns: argparse.Namespace) -> int:
    from budget import BudgetExhausted
    from pick import resolve_repo

    cfg = _cfg(ns)
    if ns.repo:
        repo = resolve_repo(cfg, ns.repo, require=None)
    else:
        st = load_state()
        repo = Path(st["repo"]).expanduser() if st.get("repo") else resolve_repo(cfg, None, require=None)
    wait = not ns.no_wait
    try:
        return continue_loop(ns.key, repo, cfg, wait=wait)
    except BudgetExhausted as exc:
        return fail(str(exc), code=2)


def cmd_repos(ns: argparse.Namespace) -> int:
    from pick import candidates_payload

    payload = candidates_payload(_cfg(ns))
    if _fmt(ns) == "json":
        print(json.dumps(payload, indent=2))
        return 0
    return _show(ReposPort().view(payload=payload, fmt="brief", full=_full(ns)))


def cmd_init_repo(ns: argparse.Namespace) -> int:
    from pick import init_repo

    dest = init_repo(_cfg(ns), ns.name)
    return _show(
        emit(
            Document(
                bin="cli.py",
                description="created repo",
                meta={"path": str(dest)},
                help=["Run `cli.py start <key> --repo " + str(dest) + "`"],
            ),
            fmt=_fmt(ns),
            full=_full(ns),
        )
    )


def cmd_fetch(ns: argparse.Namespace) -> int:
    dest = fetch_issue(require_key(ns.key), _cfg(ns))
    issue_path = dest / "issue.json"
    issue = {}
    if issue_path.is_file():
        try:
            issue = json.loads(issue_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            issue = {}
    return _show(TicketPort().view(issue=issue, path=str(issue_path), fmt=_fmt(ns), full=_full(ns)))


def cmd_memory(ns: argparse.Namespace) -> int:
    cfg = _cfg(ns)
    repo = Path(ns.repo).expanduser().resolve() if ns.repo else Path.cwd()
    repo = require_repo(repo, cfg)
    if ns.force:
        from memory import regenerate

        mem = regenerate(repo)
        fresh = "regenerated"
    else:
        was_fresh = index_is_fresh(repo)
        mem = load_or_build(repo)
        fresh = "fresh" if was_fresh else "rebuilt"
    return _show(
        emit(
            Document(
                bin="cli.py",
                description="repo memory",
                meta={"path": str(mem), "state": fresh},
                help=["Run `cli.py start <key> --repo " + str(repo) + "`"],
            ),
            fmt=_fmt(ns),
        )
    )




def cmd_agent_memory(ns: argparse.Namespace) -> int:
    """Apply durable metadata from a verdict.json into the target repo."""
    from agent_memory import ApplyError, apply_verdict_file
    from paths import run_dir

    repo = Path(ns.repo).expanduser().resolve() if ns.repo else Path.cwd()
    if ns.verdict:
        verdict_path = Path(ns.verdict).expanduser().resolve()
    elif ns.key:
        verdict_path = run_dir(str(ns.key)) / "verdict.json"
    else:
        return fail("pass --verdict PATH or --key TICKET", code=2)
    if not verdict_path.is_file():
        return fail(f"no verdict at {verdict_path}", code=2)
    try:
        results = apply_verdict_file(repo, verdict_path)
    except ApplyError as exc:
        return fail(str(exc), code=2)
    except json.JSONDecodeError as exc:
        return fail(f"verdict unreadable: {exc}", code=2)
    applied = sum(1 for r in results if r.get("status") == "applied")
    rejected = sum(1 for r in results if r.get("status") == "rejected")
    return _show(
        emit(
            Document(
                bin="cli.py",
                description="agent-memory apply",
                meta={
                    "repo": str(repo),
                    "verdict": str(verdict_path),
                    "applied": applied,
                    "rejected": rejected,
                    "results": results,
                },
                help=["Write durable metadata[] on verdict.json; harness applies AGENTS.md / path-scoped rules."],
            ),
            fmt=_fmt(ns),
            full=_full(ns),
        )
    )


def cmd_verify(ns: argparse.Namespace) -> int:
    cfg = _cfg(ns)
    repo = Path(ns.repo).expanduser().resolve() if ns.repo else Path.cwd()
    repo = require_repo(repo, cfg)
    key = ns.key or load_state().get("ticket") or "LOCAL"
    run = run_dir(str(key))
    if not cfg.verification.enabled:
        return run_verify(repo, cfg, run / "verify.log")
    from gitutil import default_branch, is_git_repo, run_git
    from verify_pipeline import run_for_config

    changed: list[str] = []
    if is_git_repo(repo):
        base = default_branch(repo)
        out = run_git(repo, "diff", "--name-only", f"{base}...HEAD", check=False)
        changed = [line for line in out.splitlines() if line.strip()]
        if not changed:
            out = run_git(repo, "diff", "--name-only", "HEAD", check=False)
            changed = [line for line in out.splitlines() if line.strip()]
    spec = (run / "spec.md").read_text(encoding="utf-8") if (run / "spec.md").is_file() else ""
    human = (run / "HUMAN_APPROVED").read_text(encoding="utf-8") if (run / "HUMAN_APPROVED").is_file() else ""
    explicit = (run / "risk-class").read_text(encoding="utf-8").strip() if (run / "risk-class").is_file() else ""
    result = run_for_config(
        repo,
        cfg,
        run,
        changed=changed,
        spec=spec,
        human_text=human,
        explicit_risk=explicit,
    )
    rows = [
        {"name": item.name, "stage": item.stage, "status": item.status, "detail": item.detail}
        for item in result.checks
    ]
    doc = Document(
        bin="cli.py",
        description=f"verify {result.risk}: {result.reason}",
        meta={"pr": "allowed" if result.pr_allowed else "blocked", "exit": str(result.exit_code)},
        help=("Open the PR only when pr=allowed. The bundle is verify-bundle/ in the run dir.",),
    )
    doc.add_table("checks", ["stage", "name", "status", "detail"], rows)
    print(emit(doc, fmt=_fmt(ns), full=_full(ns)), end="")
    return int(result.exit_code or 0)


def cmd_status(ns: argparse.Namespace) -> int:
    return _show(StatusPort().view(fmt=_fmt(ns), full=_full(ns)))


def cmd_progress(ns: argparse.Namespace) -> int:
    key = ns.key or load_state().get("ticket")
    if not key:
        return fail("no ticket — pass KEY or start a loop first", code=2)
    run = run_dir(str(key))
    if not run.is_dir():
        return fail(f"no run dir {run}", code=2)
    if _full(ns):
        from progress import backfill

        backfill(run)
        print((run / "progress.md").read_text(encoding="utf-8"))
        return 0
    return _show(ProgressPort().view(key=str(key), run=run, fmt=_fmt(ns), full=False))


def cmd_infer(ns: argparse.Namespace) -> int:
    cfg = _cfg(ns)
    repo = Path(ns.repo).expanduser().resolve() if ns.repo else Path.cwd()
    r = infer_recipe(repo, cfg)
    if r is None:
        return fail("cannot infer", code=2)
    return _show(InferPort().view(recipe=r, fmt=_fmt(ns), full=_full(ns)))


def cmd_print_example(_: argparse.Namespace) -> int:
    print(example_yaml())
    return 0


def cmd_eval(ns: argparse.Namespace) -> int:
    from eval_harness import run_eval

    return run_eval(_cfg(ns), Path(ns.repo).expanduser() if ns.repo else None)


def cmd_poll(ns: argparse.Namespace) -> int:
    from poller import poll_once

    actions = poll_once(_cfg(ns))
    return _show(PollPort().view(actions=list(actions), fmt=_fmt(ns), full=_full(ns)))


def cmd_install_poller(ns: argparse.Namespace) -> int:
    from poller import install_poller

    dest = install_poller(_cfg(ns), load=None if ns.load is None else bool(ns.load))
    return _show(
        emit(
            Document(bin="cli.py", description="poller plist", meta={"path": str(dest)}),
            fmt=_fmt(ns),
        )
    )


def cmd_product_file(ns: argparse.Namespace) -> int:
    from config import jira_creds
    from product_guide import PackError, file_pack, pack_problems

    cfg = _cfg(ns)
    raw = str(getattr(ns, "run", "") or "").strip()
    if not raw:
        return fail("product-file needs --run")
    run = Path(raw).expanduser()
    problems = pack_problems(run)
    if problems:
        return fail("; ".join(problems))
    try:
        base, email, token = jira_creds(cfg)
        result = file_pack(
            run,
            project=cfg.jira.project,
            epic_type=cfg.product.epic_type,
            story_type=cfg.product.story_type,
            label=cfg.product.label,
            base=base,
            email=email,
            token=token,
            timeout=cfg.jira.timeout_sec,
        )
    except PackError as exc:
        return fail(str(exc))
    rows = [
        {"rank": "-", "key": result["epic"], "summary": result.get("epic_summary") or "epic"},
    ]
    rows.extend(
        {"rank": str(row["rank"]), "key": row["key"], "summary": row["summary"]}
        for row in result["stories"]
    )
    doc = Document(
        bin="cli.py",
        description="product filed",
        meta={"epic": result["epic"], "stories": str(len(result["stories"]))},
        help=["Run /dev-loop on a child key. The epic is the product record."],
    )
    doc.add_table("issues", ["rank", "key", "summary"], rows)
    return _show(emit(doc, fmt=_fmt(ns), full=_full(ns)))


def _run_shell(cmd: str) -> tuple[int, str]:
    import subprocess

    if not str(cmd or "").strip():
        return 1, "command is blank"
    proc = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return proc.returncode, ((proc.stdout or "") + (proc.stderr or "")).strip()


def _stories_today(path: Path) -> int:
    import json
    from datetime import date

    if not path.is_file():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return 0
    if str(data.get("day") or "") != date.today().isoformat():
        return 0
    return int(data.get("count") or 0)


def _remember_stories(path: Path, count: int) -> None:
    import json
    from datetime import date

    path.write_text(json.dumps({"day": date.today().isoformat(), "count": count}) + "\n", encoding="utf-8")


def cmd_deploy(ns: argparse.Namespace) -> int:
    from deploy import ReleaseError, release_cycle

    cfg = _cfg(ns)
    deploy = cfg.deploy
    ctx = {
        "deploy_armed": deploy.armed,
        "environment": deploy.environment,
        "migration": deploy.migration,
        "rollback_strategy": deploy.rollback_strategy,
        "rollback_armed": deploy.rollback_armed,
        "release_id": deploy.release_id,
        "risk": deploy.risk,
        "human": deploy.human,
        "staging_cmd": deploy.staging_cmd,
        "health_cmd": deploy.health_cmd,
        "regression_cmd": deploy.regression_cmd,
        "promote_cmd": deploy.promote_cmd,
        "rollback_cmd": deploy.rollback_cmd,
    }
    try:
        result = release_cycle(ctx, _run_shell)
    except ReleaseError as exc:
        return fail(str(exc))
    doc = Document(
        bin="cli.py",
        description="release",
        meta={"action": result.get("action") or "", "release": result.get("release_id") or ""},
    )
    return _show(emit(doc, fmt=_fmt(ns), full=_full(ns)))


def cmd_monitor(ns: argparse.Namespace) -> int:
    from config import jira_creds
    from monitor import draft_stories, file_signal_stories
    from paths import config_dir

    cfg = _cfg(ns)
    _code, text = _run_shell(cfg.monitor.logs_cmd)
    if not text.strip():
        return fail("logs command returned no text")
    day_path = config_dir() / "monitor-day.json"
    opened = _stories_today(day_path)
    drafts = draft_stories(
        text,
        known=cfg.monitor.known,
        stories_today=opened,
        story_cap=cfg.monitor.story_cap,
        budget=cfg.monitor.budget,
    )
    if not drafts:
        doc = Document(bin="cli.py", description="monitor", meta={"stories": "0"})
        return _show(emit(doc, fmt=_fmt(ns), full=_full(ns)))
    base, email, token = jira_creds(cfg)
    keys = file_signal_stories(
        drafts,
        project=cfg.jira.project,
        issue_type=cfg.product.story_type,
        base=base,
        email=email,
        token=token,
        parent=cfg.monitor.parent,
    )
    _remember_stories(day_path, opened + len(keys))
    doc = Document(bin="cli.py", description="monitor", meta={"stories": str(len(keys))})
    doc.add_table("stories", ["key", "summary"], [{"key": key, "summary": draft["summary"]} for key, draft in zip(keys, drafts)])
    return _show(emit(doc, fmt=_fmt(ns), full=_full(ns)))


def cmd_synthetic(ns: argparse.Namespace) -> int:
    from config import jira_creds
    from monitor import file_signal_stories
    from synthetic import run_personas

    cfg = _cfg(ns)
    commands = cfg.synthetic.commands

    def runner(name: str) -> int:
        code, _text = _run_shell(str(commands.get(name) or ""))
        return code

    result = run_personas(cfg.synthetic.target, runner)
    drafts = list(result["failed"])
    keys: list[str] = []
    if drafts:
        base, email, token = jira_creds(cfg)
        keys = file_signal_stories(
            drafts,
            project=cfg.jira.project,
            issue_type=cfg.product.story_type,
            base=base,
            email=email,
            token=token,
        )
    doc = Document(
        bin="cli.py",
        description="synthetic",
        meta={"ran": str(len(result["ran"])), "skipped": str(len(result["skipped"])), "failed": str(len(keys))},
    )
    return _show(emit(doc, fmt=_fmt(ns), full=_full(ns)))


def cmd_hooks(ns: argparse.Namespace) -> int:
    from factory_hooks import CATALOG

    doc = Document(
        bin="cli.py",
        description="factory hooks",
        meta={"count": str(len(CATALOG))},
        help=["fail hooks stop the stage. observe hooks record and continue."],
    )
    doc.add_table(
        "hooks",
        ["name", "stage", "mode"],
        [{"name": hook.name, "stage": hook.stage, "mode": hook.mode} for hook in CATALOG],
    )
    return _show(emit(doc, fmt=_fmt(ns), full=_full(ns)))


def cmd_jira_progress(ns: argparse.Namespace) -> int:
    from jira_workflow import jira_progress_ok, progress

    cfg = _cfg(ns)
    key = require_key(ns.key)
    report = progress(cfg, key, ns.event, ns.comment or "")
    _show(
        emit(
            Document(
                bin="cli.py",
                description="jira workflow",
                meta={
                    "key": key,
                    "event": str(report.get("event") or ns.event),
                    "enabled": str(report.get("enabled") or ""),
                    "column": str(report.get("column") or ""),
                    "transition": str(report.get("transition") or ""),
                    "comment": str(report.get("comment") or ""),
                    "deploy": str(report.get("deploy") or ""),
                },
                help=("A column move is green only when transition is moved and this command exits 0.",),
            ),
            fmt=_fmt(ns),
        )
    )
    return 0 if jira_progress_ok(report) else 2


def _gate_show(ns: argparse.Namespace, description: str, status: dict) -> int:
    return _show(
        emit(
            Document(
                bin="cli.py",
                description=description,
                meta={
                    "enabled": bool(status["enabled"]),
                    "require_review": bool(status["require_review"]),
                    "arch_approved": bool(status["arch_approved"]),
                    "spec_approved": bool(status["spec_approved"]),
                    "reason": str(status.get("reason") or ""),
                },
                help=("spec_approved true means the spec was accepted, not that the ticket is done.",),
            ),
            fmt=_fmt(ns),
        )
    )


def cmd_approve(ns: argparse.Namespace) -> int:
    from spec_gate import approve_spec

    key = require_key(ns.key)
    run = run_dir(key)
    try:
        status = approve_spec(run, getattr(ns, "by", "") or "")
    except SystemExit as exc:
        return fail(str(exc), code=2)
    return _gate_show(ns, f"spec approved {key}", status)


def cmd_arch_status(ns: argparse.Namespace) -> int:
    from spec_gate import arch_status

    key = require_key(ns.key)
    return _gate_show(ns, f"arch status {key}", arch_status(run_dir(key)))


def cmd_arch_approve(ns: argparse.Namespace) -> int:
    from spec_gate import arch_approve

    key = require_key(ns.key)
    status = arch_approve(run_dir(key), getattr(ns, "note", "") or "")
    return _gate_show(ns, f"arch approved {key}", status)


def cmd_arch_reject(ns: argparse.Namespace) -> int:
    from spec_gate import arch_reject

    key = require_key(ns.key)
    try:
        status = arch_reject(run_dir(key), getattr(ns, "note", "") or "")
    except SystemExit as exc:
        return fail(str(exc), code=2)
    return _gate_show(ns, f"arch rejected {key}", status)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dev-loop")
    p.add_argument("--config", help="config.yaml path (or DEVLOOP_CONFIG)")
    p.add_argument("--format", choices=["brief", "json"], default="brief", help="agent output (default brief)")
    p.add_argument("--full", action="store_true", help="do not clip long fields")
    sub = p.add_subparsers(dest="cmd", required=False)

    s = sub.add_parser("keys", help="Open Jira keys (brief)")
    s.set_defaults(func=cmd_keys)

    s = sub.add_parser("route", help="Choose a product interview or a ticket from /dev-loop text")
    s.add_argument("words", nargs=argparse.REMAINDER, help="The text after /dev-loop")
    s.set_defaults(func=cmd_route)

    s = sub.add_parser("start", help="Fetch issue, memory, launch spec grill")
    s.add_argument("key")
    s.add_argument("--repo")
    s.set_defaults(func=cmd_start)

    s = sub.add_parser("continue", help="After spec approved: test-writer through PR")
    s.add_argument("key")
    s.add_argument("--repo")
    s.add_argument("--no-wait", action="store_true")
    s.set_defaults(func=cmd_continue)

    s = sub.add_parser("fetch")
    s.add_argument("key")
    s.set_defaults(func=cmd_fetch)

    s = sub.add_parser("memory")

    s.add_argument("--repo")
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_memory)

    s = sub.add_parser("agent-memory", help="Apply verdict.metadata[] into AGENTS.md / path-scoped rules")
    s.add_argument("--repo", help="Target git repo (default: cwd)")
    s.add_argument("--verdict", help="Path to verdict.json")
    s.add_argument("--key", help="Ticket key; reads runs/KEY/verdict.json")
    s.set_defaults(func=cmd_agent_memory)

    s = sub.add_parser("verify")
    s.add_argument("--repo")
    s.add_argument("--key")
    s.set_defaults(func=cmd_verify)

    s = sub.add_parser("infer")
    s.add_argument("--repo")
    s.set_defaults(func=cmd_infer)

    s = sub.add_parser("status")
    s.set_defaults(func=cmd_status)

    s = sub.add_parser("progress", help="Stage timeline (brief; --full for progress.md)")
    s.add_argument("key", nargs="?")
    s.set_defaults(func=cmd_progress)

    s = sub.add_parser("example-config")
    s.set_defaults(func=cmd_print_example)

    s = sub.add_parser("eval", help="Run configured keys through builtin adapters (test mode)")
    s.add_argument("--repo")
    s.set_defaults(func=cmd_eval)

    s = sub.add_parser("poll", help="Poll watched PRs (launchd). Not a skill, not MCP.")
    s.set_defaults(func=cmd_poll)

    s = sub.add_parser("install-poller", help="Write LaunchAgent plist; load only if poller.enabled")
    s.add_argument("--load", action="store_true", default=None)
    s.add_argument("--no-load", action="store_false", dest="load")
    s.set_defaults(func=cmd_install_poller)

    s = sub.add_parser("repos", help="Candidate repos (brief; --format json for the picker)")
    s.set_defaults(func=cmd_repos)

    s = sub.add_parser("init-repo", help="Create a new git repo under ~/dev (optional gh create)")
    s.add_argument("name")
    s.set_defaults(func=cmd_init_repo)

    s = sub.add_parser("product-file", help="File an approved product pack as an epic and child stories")
    s.add_argument("--run", required=True, help="Run dir with the product pack and PRODUCT_APPROVED")
    s.set_defaults(func=cmd_product_file)

    s = sub.add_parser("deploy", help="Deploy to staging, promote or roll back")
    s.set_defaults(func=cmd_deploy)

    s = sub.add_parser("monitor", help="Read logs and file stories for new signals")
    s.set_defaults(func=cmd_monitor)

    s = sub.add_parser("synthetic", help="Run persona journeys against staging")
    s.set_defaults(func=cmd_synthetic)

    s = sub.add_parser("hooks", help="List the production-loop hook catalog")
    s.set_defaults(func=cmd_hooks)

    s = sub.add_parser("jira-progress", help="Transition/comment a Jira issue by workflow event name")
    s.add_argument("key")
    s.add_argument("--event", default="on_start", choices=["on_start", "on_pr", "on_merge", "on_block", "on_waiting"])
    s.add_argument("--comment", default="")
    s.set_defaults(func=cmd_jira_progress)

    s = sub.add_parser("approve", help="Record that the user accepted spec.md")
    s.add_argument("key")
    s.add_argument("--by", default="", help="Name written into SPEC_APPROVED")
    s.set_defaults(func=cmd_approve)

    arch = sub.add_parser("arch", help="Architecture review files for a ticket")
    arch_sub = arch.add_subparsers(dest="arch_cmd", required=True)
    st = arch_sub.add_parser("status", help="Show architecture and spec approval")
    st.add_argument("key")
    st.set_defaults(func=cmd_arch_status)
    ap = arch_sub.add_parser("approve", help="Write ARCH_APPROVED")
    ap.add_argument("key")
    ap.add_argument("--note", default="")
    ap.set_defaults(func=cmd_arch_approve)
    rj = arch_sub.add_parser("reject", help="Write ARCH_REJECTED and clear ARCH_APPROVED")
    rj.add_argument("key")
    rj.add_argument("--note", required=True)
    rj.set_defaults(func=cmd_arch_reject)
    return p


def main(argv: list[str] | None = None) -> int:
    ns = build_parser().parse_args(argv)
    func = getattr(ns, "func", None) or cmd_home
    return int(func(ns) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
