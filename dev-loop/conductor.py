#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

from config import DevLoopConfig, jira_creds, load_config
from gitutil import current_branch, default_branch, denylisted, github_remote, is_git_repo, repo_slug, run_git, under_dev
from jira_client import get_issue
from memory import load_or_build
from paths import run_dir
from agent_memory import apply_from_verdict
from prompts import review_prompt, simplify_prompt, spec_prompt, test_writer_prompt, writer_prompt
from evidence import capture_evidence
from jira_workflow import progress
from ship import ensure_feature_branch, pr_body, ship_work
from state import load_state, update_state
from touched import changed_since, load_snapshot, save_snapshot, snapshot_tree
from verify_infer import run_verify
from verify_pipeline import fixer_violation, is_test_path, run_for_config
from watch import add_watch
from progress import backfill, record
from treehouse import prepare_workspace, release_lease, workspace_for_run
from budget import BudgetExhausted, check_and_charge, check_budget, counts_against_budget, remaining_session_usd, stop_run
from lavish import decide_lavish
from spec_gate import write_default_arch_manifest

ISSUE_KEY = re.compile(r"^[A-Z][A-Z0-9]+-\d+$")


def require_key(key: str) -> str:
    k = key.strip().upper()
    if not ISSUE_KEY.match(k):
        raise SystemExit(f"dev-loop: bad ticket key {key!r}")
    return k


def require_repo(path: Path, cfg: DevLoopConfig, *, check_location: bool = True) -> Path:
    repo = path.resolve()
    if not is_git_repo(repo):
        raise SystemExit(f"dev-loop: {repo} is not a git repo")
    slug = repo_slug(repo)
    if cfg.allowlist and slug not in cfg.allowlist:
        raise SystemExit(f"dev-loop: {slug} not in repo.allowlist {cfg.allowlist}")
    if denylisted(repo, cfg.denylist):
        raise SystemExit(f"dev-loop: {slug} is denylisted")
    if cfg.git.require_github_remote and github_remote(repo) is None:
        raise SystemExit(f"dev-loop: {repo} has no GitHub remote (git.require_github_remote)")
    if check_location and not under_dev(repo, cfg.dev_root) and not cfg.git.allow_outside_dev and os.environ.get("DEVLOOP_ALLOW_OUTSIDE") != "1":
        raise SystemExit(f"dev-loop: {repo} is not under {cfg.dev_root}")
    return repo


def issue_markdown(issue: dict) -> str:
    comments = "\n".join(f"- {c}" for c in issue.get("comments") or [])
    return (
        f"**{issue.get('key')}** {issue.get('summary')}\n\n"
        f"Type: {issue.get('issuetype')}  Status: {issue.get('status')}\n\n"
        f"{issue.get('description') or ''}\n\n"
        f"## Comments\n{comments or '_none_'}\n"
    )


def fetch_issue(key: str, cfg: DevLoopConfig | None = None) -> Path:
    cfg = cfg or load_config()
    base, email, token = jira_creds(cfg)
    issue = get_issue(
        base,
        email,
        token,
        key,
        issue_path=cfg.jira.issue_path,
        fields=cfg.jira.fields,
        timeout=cfg.jira.timeout_sec,
        comment_limit=cfg.jira.comment_limit,
    )
    dest = run_dir(key)
    (dest / "issue.json").write_text(json.dumps(issue, indent=2) + "\n", encoding="utf-8")
    (dest / "issue.md").write_text(issue_markdown(issue), encoding="utf-8")
    return dest


def launch_prompt(prompt: str, repo: Path, run: Path, name: str, cfg: DevLoopConfig) -> Path:
    dest = run / f"prompt-{name}.md"
    dest.write_text(prompt, encoding="utf-8")
    if counts_against_budget(cfg):
        try:
            check_and_charge(cfg, run, prompt=prompt, name=name)
        except BudgetExhausted as exc:
            stop_run(cfg, run, str(exc))
            print(f"dev-loop: stopped — {exc}")
            raise
    if cfg.runtime.no_launch or cfg.runtime.agent == "none" or os.environ.get("DEVLOOP_NO_LAUNCH") == "1":
        print(f"dev-loop: wrote {dest} (no_launch)")
        return dest
    script = Path(os.path.expanduser(cfg.runtime.launch_script))
    if cfg.runtime.agent == "cursor":
        print(f"dev-loop: cursor agent — prompt at {dest}")
        return dest
    if not script.is_file():
        print(f"dev-loop: launch script missing ({script}). Prompt written to {dest}")
        return dest
    env = os.environ.copy()
    usd = remaining_session_usd(cfg, run)
    if usd is not None:
        env["DEVLOOP_MAX_BUDGET_USD"] = str(usd)
    subprocess.Popen(
        ["bash", str(script), "--file", str(dest), "--cwd", str(repo)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    print(f"dev-loop: launched {name} → {dest}")
    return dest


def _no_poll(cfg: DevLoopConfig) -> bool:
    return cfg.runtime.builtin_adapters or cfg.runtime.agent in {"none", "cursor"}


def wait_file(path: Path, cfg: DevLoopConfig) -> bool:
    if _no_poll(cfg):
        return path.is_file()
    start = time.time()
    timeout = max(1, int(cfg.runtime.wait_timeout_sec))
    interval = max(0.05, float(cfg.runtime.poll_interval_sec))
    while time.time() - start < timeout:
        if path.is_file():
            return True
        time.sleep(interval)
    return False


def wait_session_done(run: Path, cfg: DevLoopConfig) -> bool:
    if _no_poll(cfg):
        return (run / "STAGE_DONE").is_file() or (run / "SESSION_DONE").is_file()
    start = time.time()
    timeout = max(1, int(cfg.runtime.wait_timeout_sec))
    interval = max(0.05, float(cfg.runtime.poll_interval_sec))
    while time.time() - start < timeout:
        if (run / "STAGE_DONE").is_file() or (run / "SESSION_DONE").is_file():
            return True
        time.sleep(interval)
    return False


def spec_is_approved(run: Path) -> bool:
    return (run / "APPROVED").is_file() or (run / "SPEC_APPROVED").is_file()


def _clear_stage_done(run: Path) -> None:
    for name in ("STAGE_DONE", "SESSION_DONE"):
        p = run / name
        if p.is_file():
            p.unlink()


def _mark_done(run: Path) -> None:
    (run / "STAGE_DONE").write_text("", encoding="utf-8")
    (run / "SESSION_DONE").write_text("", encoding="utf-8")


def _maybe_adapter(stage: str, key: str, repo: Path, run: Path, cfg: DevLoopConfig, **kwargs: object) -> None:
    if not cfg.runtime.builtin_adapters:
        return
    from adapters import run_stage

    run_stage(stage, key=key, repo=repo, run=run, cfg=cfg, **kwargs)
    _mark_done(run)


def _issue_labels(issue: dict) -> list[str]:
    labels = issue.get("labels") or []
    if isinstance(labels, str):
        return [labels]
    names: list[str] = []
    for item in labels:
        if isinstance(item, dict):
            names.append(str(item.get("name") or ""))
        else:
            names.append(str(item))
    return [name for name in names if name]


def _save_defining(repo: Path, run: Path) -> None:
    tree = snapshot_tree(repo)
    defining = {rel: digest for rel, digest in tree.items() if is_test_path(rel)}
    (run / "defining-tests.json").write_text(json.dumps(defining, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _floors(cfg: DevLoopConfig) -> dict[str, float]:
    return {
        "pit": float(cfg.verification.pit_min_pct),
        "coverage": float(cfg.verification.coverage_min_pct),
    }


def _floors_after(cfg: DevLoopConfig, repo: Path, edited: set[str]) -> dict[str, float]:
    floors = _floors(cfg)
    for rel in edited:
        if not rel.endswith((".yaml", ".yml", ".toml", ".json")):
            continue
        path = repo / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for key, pat in (
            ("pit", r"pit_min_pct:\s*([0-9.]+)"),
            ("coverage", r"coverage_min_pct:\s*([0-9.]+)"),
        ):
            match = re.search(pat, text)
            if match:
                floors[key] = float(match.group(1))
    return floors


def _guard_fixer(repo: Path, cfg: DevLoopConfig, run: Path, baseline: dict[str, str], pre_tree: dict[str, str]) -> str:
    path = run / "defining-tests.json"
    if not path.is_file():
        return ""
    before = json.loads(path.read_text(encoding="utf-8"))
    post = snapshot_tree(repo)
    after = {rel: post.get(rel, "") for rel in before}
    ticket = {rel for rel, digest in pre_tree.items() if baseline.get(rel) != digest}
    ticket.update(rel for rel in baseline if rel not in pre_tree)
    edited = {rel for rel in set(pre_tree) | set(post) if pre_tree.get(rel) != post.get(rel)}
    return fixer_violation(before, after, ticket, edited, _floors(cfg), _floors_after(cfg, repo, edited))


def _run_gates(repo: Path, cfg: DevLoopConfig, run: Path, spec: str, issue: dict, snap_path: Path) -> tuple[int, str]:
    """Return (exit code, action). action is ok, fail, or wait."""
    if not cfg.verification.enabled:
        rc = run_verify(repo, cfg, run / "verify.log")
        return rc, "ok" if rc == 0 else "fail"
    changed = changed_since(repo, load_snapshot(snap_path))
    explicit = (run / "risk-class").read_text(encoding="utf-8").strip() if (run / "risk-class").is_file() else ""
    human = (run / "HUMAN_APPROVED").read_text(encoding="utf-8") if (run / "HUMAN_APPROVED").is_file() else ""
    outcome = run_for_config(
        repo,
        cfg,
        run,
        changed=changed,
        spec=spec,
        human_text=human,
        explicit_risk=explicit,
        labels=_issue_labels(issue),
    )
    if outcome.waiting_human:
        return outcome.exit_code, "wait"
    return outcome.exit_code, "ok" if outcome.exit_code == 0 else "fail"


def start(key: str, repo: Path, cfg: DevLoopConfig | None = None) -> None:
    cfg = cfg or load_config()
    origin = require_repo(repo, cfg)
    key = require_key(key)
    run = fetch_issue(key, cfg)
    repo = prepare_workspace(origin, cfg, run)
    load_or_build(repo)
    issue = json.loads((run / "issue.json").read_text(encoding="utf-8"))
    update_state(
        ticket=key,
        repo=str(repo),
        origin_repo=str(origin),
        stage="spec",
        slug=repo_slug(origin),
        pr_number=None,
    )
    record(run, "fetch", "ok", ticket=key, note=str(repo))
    record(run, "spec", "started", ticket=key)
    progress(cfg, key, "on_start", f"dev-loop started in {repo.name}")
    _clear_stage_done(run)
    for name in ("APPROVED",):
        p = run / name
        if p.is_file():
            p.unlink()
    lv = decide_lavish(cfg, repo)
    (run / "lavish.json").write_text(
        json.dumps({"enabled": lv.enabled, "reason": lv.reason}, indent=2) + "\n",
        encoding="utf-8",
    )
    write_default_arch_manifest(run)
    if cfg.stages_enabled.get("spec", True):
        prompt = spec_prompt(key, run, repo, issue_markdown(issue), lavish=lv.enabled)
        launch_prompt(prompt, repo, run, "spec", cfg)
        _maybe_adapter("spec", key, repo, run, cfg, issue=issue)
    if cfg.spec_auto_approve:
        if not (run / "spec.md").is_file():
            (run / "spec.md").write_text(issue_markdown(issue), encoding="utf-8")
        (run / "APPROVED").write_text("", encoding="utf-8")
        (run / "SPEC_APPROVED").write_text("spec auto-approved\n", encoding="utf-8")
        record(run, "spec", "auto_approved", ticket=key, note="autonomy.spec_approval=auto")
        print(f"dev-loop: auto-approved spec for {key}")
    else:
        record(run, "spec", "waiting_approval", ticket=key, artifact="spec.md", note="human gate — spec, not the whole ticket")
        print(f"dev-loop: spec waiting approval. Read `{run / 'progress.md'}`.")
        print(f"Accept: touch `{run / 'SPEC_APPROVED'}` (or APPROVED), then continue {key}")
    if cfg.runtime.auto_continue and spec_is_approved(run):
        continue_loop(key, repo, cfg, wait=not cfg.runtime.no_launch)


def continue_loop(key: str, repo: Path | None = None, cfg: DevLoopConfig | None = None, wait: bool = True) -> int:
    cfg = cfg or load_config()
    key = require_key(key)
    st = load_state()
    origin = Path(repo or st.get("origin_repo") or st.get("repo") or os.getcwd())
    run = run_dir(key)
    leased = (run / "lease.json").is_file()
    repo = workspace_for_run(run, origin)
    repo = require_repo(repo, cfg, check_location=not leased)
    lv = decide_lavish(cfg, repo)
    (run / "lavish.json").write_text(
        json.dumps({"enabled": lv.enabled, "reason": lv.reason}, indent=2) + "\n",
        encoding="utf-8",
    )
    backfill(run)
    if counts_against_budget(cfg):
        ok, reason = check_budget(cfg, run)
        if not ok:
            stop_run(cfg, run, reason)
            print(f"dev-loop: stopped — {reason}")
            raise BudgetExhausted(reason)
    if not spec_is_approved(run):
        raise SystemExit(f"dev-loop: spec not approved — see {run / 'progress.md'}")
    if not (run / "SPEC_APPROVED").is_file() and (run / "APPROVED").is_file():
        (run / "SPEC_APPROVED").write_text("spec approved\n", encoding="utf-8")
        record(run, "spec", "approved", ticket=key, note="human")
    spec = (run / "spec.md").read_text(encoding="utf-8") if (run / "spec.md").is_file() else ""
    issue = json.loads((run / "issue.json").read_text(encoding="utf-8")) if (run / "issue.json").is_file() else {"summary": key}
    summary = str(issue.get("summary") or key)
    mem = load_or_build(repo)
    contracts = (mem / "contracts.md").read_text(encoding="utf-8") if (mem / "contracts.md").is_file() else ""

    ensure_feature_branch(
        repo,
        key,
        summary,
        never_commit=cfg.git.never_commit_branches,
        pattern=cfg.git.branch_pattern,
        slug_max_len=cfg.git.slug_max_len,
    )
    snap_path = run / "baseline.json"
    save_snapshot(snap_path, snapshot_tree(repo))

    if cfg.stages_enabled.get("test_writer", True):
        update_state(stage="test-writer", ticket=key, repo=str(repo))
        record(run, "test_writer", "started", ticket=key)
        _clear_stage_done(run)
        launch_prompt(test_writer_prompt(key, run, repo, spec, contracts), repo, run, "test-writer", cfg)
        _maybe_adapter("test_writer", key, repo, run, cfg, spec=spec)
        if wait and not cfg.runtime.builtin_adapters and not wait_session_done(run, cfg):
            record(run, "test_writer", "timeout", ticket=key)
            raise SystemExit("dev-loop: test-writer timed out")
        record(run, "test_writer", "ok", ticket=key)

    if cfg.verification.enabled:
        _save_defining(repo, run)

    verify_log = ""
    writer_n = max(1, cfg.caps.writer_retries)
    if cfg.stages_enabled.get("writer", True) or cfg.stages_enabled.get("verify", True):
        for attempt in range(1, writer_n + 1):
            pre_tree = snapshot_tree(repo) if attempt > 1 and cfg.verification.enabled else {}
            if cfg.stages_enabled.get("writer", True):
                update_state(stage="writer", ticket=key, attempt=attempt)
                record(run, "writer", "started", ticket=key, note=f"attempt {attempt}")
                _clear_stage_done(run)
                launch_prompt(writer_prompt(key, run, repo, spec, verify_log, lavish=lv.enabled), repo, run, f"writer-{attempt}", cfg)
                _maybe_adapter("writer", key, repo, run, cfg, spec=spec, attempt=attempt)
                if wait and not cfg.runtime.builtin_adapters and not wait_session_done(run, cfg):
                    raise SystemExit("dev-loop: writer timed out")
                if attempt > 1 and cfg.verification.enabled:
                    refused = _guard_fixer(repo, cfg, run, load_snapshot(snap_path), pre_tree)
                    if refused:
                        record(run, "verify", "fixer_refused", ticket=key, note=refused)
                        print(f"dev-loop: fixer refused — {refused}")
                        update_state(stage="fixer-refused")
                        progress(cfg, key, "on_block", refused)
                        return 1
            if not cfg.stages_enabled.get("verify", True):
                break
            rc, action = _run_gates(repo, cfg, run, spec, issue, snap_path)
            verify_log = (run / "verify.log").read_text(encoding="utf-8") if (run / "verify.log").is_file() else ""
            if action == "wait":
                record(run, "verify", "waiting_human", ticket=key, note="named human gate")
                update_state(stage="waiting-human")
                print(f"dev-loop: gates green. Write a name in `{run / 'HUMAN_APPROVED'}` before the PR.")
                return rc
            if rc == 0:
                record(run, "verify", "ok", ticket=key, note=f"attempt {attempt}")
                break
            record(run, "verify", "failed", ticket=key, note=f"attempt {attempt} exit {rc}")
            if attempt == writer_n:
                print(f"dev-loop: verify still red after {writer_n} writer attempts; not opening a PR")
                update_state(stage="failed-verify")
                record(run, "verify", "exhausted", ticket=key)
                progress(cfg, key, "on_block", "verify still red after writer retries")
                return rc

    if cfg.stages_enabled.get("simplify", False):
        update_state(stage="simplify", ticket=key)
        record(run, "simplify", "started", ticket=key)
        _clear_stage_done(run)
        launch_prompt(simplify_prompt(key, run, repo, spec), repo, run, "simplify", cfg)
        _maybe_adapter("simplify", key, repo, run, cfg)
        if wait and not cfg.runtime.builtin_adapters and not wait_session_done(run, cfg):
            record(run, "simplify", "timeout", ticket=key)
            raise SystemExit("dev-loop: simplify timed out")
        if cfg.stages_enabled.get("verify", True):
            rc, action = _run_gates(repo, cfg, run, spec, issue, snap_path)
            if action == "wait":
                record(run, "verify", "waiting_human", ticket=key, note="named human gate")
                update_state(stage="waiting-human")
                print(f"dev-loop: gates green. Write a name in `{run / 'HUMAN_APPROVED'}` before the PR.")
                return rc
            if rc != 0:
                record(run, "verify", "failed", ticket=key, note="after simplify")
                print("dev-loop: verify red after simplify; not opening a PR")
                update_state(stage="failed-verify")
                progress(cfg, key, "on_block", "verify red after simplify")
                return rc
        record(run, "simplify", "ok", ticket=key)

    evidence_md = ""
    if cfg.evidence.enabled:
        evidence_md = capture_evidence(cfg, repo, run / "evidence.md")

    verdict: dict = {"verdict": cfg.review.default_verdict, "summary": "", "risks": []}
    if cfg.stages_enabled.get("review", True):
        review_n = max(1, cfg.caps.review_retries)
        for attempt in range(1, review_n + 1):
            update_state(stage="review", attempt=attempt)
            record(run, "review", "started", ticket=key, note=f"attempt {attempt}")
            _clear_stage_done(run)
            launch_prompt(review_prompt(key, run, repo, spec), repo, run, f"review-{attempt}", cfg)
            _maybe_adapter("review", key, repo, run, cfg)
            if wait and not cfg.runtime.builtin_adapters and not wait_session_done(run, cfg):
                raise SystemExit("dev-loop: review timed out")
            if (run / "verdict.json").is_file():
                try:
                    verdict = json.loads((run / "verdict.json").read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    verdict = {"verdict": "needs_improvement", "summary": "unreadable verdict.json"}
            v = str(verdict.get("verdict") or "").lower().replace(" ", "-")
            verdict["verdict"] = v
            if cfg.agent_memory.auto_apply and isinstance(verdict.get("metadata"), list) and verdict.get("metadata"):
                results = apply_from_verdict(repo, verdict)
                (run / "memory-applied.json").write_text(
                    json.dumps(results, indent=2) + "\n", encoding="utf-8"
                )
                record(
                    run,
                    "agent-memory",
                    "applied" if any(r.get("status") == "applied" for r in results) else "noop",
                    ticket=key,
                    note=str(len(results)),
                )
            if v in set(cfg.review.pass_verdicts):
                record(run, "review", "pass", ticket=key, note=v)
                if cfg.stages_enabled.get("verify", True):
                    rc, action = _run_gates(repo, cfg, run, spec, issue, snap_path)
                    if action == "wait":
                        record(run, "verify", "waiting_human", ticket=key, note="named human gate")
                        update_state(stage="waiting-human")
                        print(f"dev-loop: gates green. Write a name in `{run / 'HUMAN_APPROVED'}` before the PR.")
                        return rc
                    if rc != 0:
                        record(run, "verify", "failed_after_review", ticket=key, note=f"attempt {attempt}")
                        if attempt < review_n and cfg.stages_enabled.get("writer", True):
                            verify_log = (run / "verify.log").read_text(encoding="utf-8") if (run / "verify.log").is_file() else ""
                            pre_tree = snapshot_tree(repo) if cfg.verification.enabled else {}
                            launch_prompt(
                                writer_prompt(key, run, repo, spec, f"verify failed after review\n{verify_log}", lavish=lv.enabled),
                                repo,
                                run,
                                f"rewrite-verify-{attempt}",
                                cfg,
                            )
                            _maybe_adapter("writer", key, repo, run, cfg, spec=spec, attempt=attempt)
                            if cfg.verification.enabled:
                                refused = _guard_fixer(repo, cfg, run, load_snapshot(snap_path), pre_tree)
                                if refused:
                                    record(run, "verify", "fixer_refused", ticket=key, note=refused)
                                    print(f"dev-loop: fixer refused — {refused}")
                                    update_state(stage="fixer-refused")
                                    progress(cfg, key, "on_block", refused)
                                    return 1
                            continue
                        print("dev-loop: verify red after review; not opening a PR")
                        update_state(stage="failed-verify")
                        progress(cfg, key, "on_block", "verify red after review")
                        return rc
                break
            record(run, "review", "rewrite", ticket=key, note=v)
            if v in set(cfg.review.rewrite_verdicts) and attempt < review_n and cfg.stages_enabled.get("writer", True):
                update_state(stage="writer")
                _clear_stage_done(run)
                pre_tree = snapshot_tree(repo) if cfg.verification.enabled else {}
                launch_prompt(writer_prompt(key, run, repo, spec, f"review: {v}\n{verdict}", lavish=lv.enabled), repo, run, f"rewrite-{attempt}", cfg)
                _maybe_adapter("writer", key, repo, run, cfg, spec=spec, attempt=attempt)
                if cfg.verification.enabled:
                    refused = _guard_fixer(repo, cfg, run, load_snapshot(snap_path), pre_tree)
                    if refused:
                        record(run, "verify", "fixer_refused", ticket=key, note=refused)
                        print(f"dev-loop: fixer refused — {refused}")
                        update_state(stage="fixer-refused")
                        progress(cfg, key, "on_block", refused)
                        return 1
                continue
            break

    if not cfg.stages_enabled.get("ship", True):
        update_state(stage="skipped-ship", ticket=key)
        return 0

    rels = changed_since(repo, load_snapshot(snap_path))
    (run / "touched.txt").write_text("\n".join(rels) + ("\n" if rels else ""), encoding="utf-8")
    bundle = ""
    if cfg.verification.enabled:
        result_path = run / "verify-result.json"
        data: dict = {}
        if result_path.is_file():
            try:
                data = json.loads(result_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = {}
        if not data.get("pr_allowed"):
            reason = str(data.get("reason") or "verification gates did not pass")
            stage = "waiting-human" if data.get("waiting_human") else "gates-blocked"
            update_state(stage=stage, ticket=key)
            record(run, "ship", "blocked", ticket=key, note=reason)
            print(f"dev-loop: not opening a PR — {reason}")
            return int(data.get("exit_code") or 1)
        bundle = str(data.get("bundle") or "")
    body = pr_body(key, summary, spec, verdict, True, evidence=evidence_md, bundle=bundle)
    (run / "pr.md").write_text(body, encoding="utf-8")
    try:
        prs = ship_work(repo, rels, key, summary, spec, verdict, cfg, evidence=evidence_md, bundle=bundle)
    except Exception as exc:  # noqa: BLE001
        branch = current_branch(repo)
        update_state(stage="ship-failed", error=str(exc), branch=branch)
        print(f"dev-loop: commit local; push/PR failed: {exc}")
        return 1
    branch = current_branch(repo)
    if cfg.git.merge_to_default_after_ship:
        base = default_branch(repo)
        run_git(repo, "checkout", base)
        run_git(repo, "merge", "--no-edit", branch)
    if not cfg.git.push:
        update_state(stage="shipped-local", pr_number=None, branch=branch, pr_numbers=[])
        record(run, "ship", "local", ticket=key, note=branch)
        release_lease(run, cfg)
        print(f"dev-loop: local commit on {branch} (git.push false)")
        return 0
    for prn in prs:
        add_watch({"pr": prn, "repo": str(repo), "key": key, "branch": branch})
    last = prs[-1] if prs else None
    update_state(stage="shipped", pr_number=last, pr_numbers=prs, branch=branch)
    if last:
        progress(cfg, key, "on_pr", f"PR #{last} opened on {branch}")
        record(run, "ship", "pr", ticket=key, note=f"#{last} {branch}")
        print(f"dev-loop: PR #{last} on {branch}" + (f" (stack {len(prs)})" if len(prs) > 1 else ""))
    else:
        record(run, "ship", "pushed", ticket=key, note=branch)
        print(f"dev-loop: pushed {branch} (no PR number parsed)")
    release_lease(run, cfg)
    return 0
