"""Local factory board. Reads the conductor on disk and talks to gh.

Secrets stay in the secrets file. This page never prints their values.
"""

from __future__ import annotations

import html
import json
import re
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlparse

from config import load_config
from monitor import redact
from paths import runs_dir
from progress import load_status
from route_intent import route_intent
from state import load_state

KEY_RE = re.compile(r"\b([A-Z][A-Z0-9]+-\d+)\b")
RUN_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")
_ASSIGN = re.compile(
    r"(?i)\b([A-Z0-9_.-]*(?:token|secret|password|api_key|apikey|authorization)[A-Z0-9_.-]*)\s*[:=]\s*\S+"
)
_QUERY_SECRET = re.compile(r"(?i)([?&](?:access_)?(?:token|key|password|secret)=)[^&\s]+")

FACTORY_STAGES = ("interview", "spec", "tests", "verify", "review", "PR")
_STAGE_MAP = {
    "product": "interview",
    "interview": "interview",
    "fetch": "spec",
    "spec": "spec",
    "test_writer": "tests",
    "test-writer": "tests",
    "tests": "tests",
    "writer": "tests",
    "verify": "verify",
    "review": "review",
    "simplify": "review",
    "agent-memory": "review",
    "ship": "PR",
    "shipped": "PR",
    "shipped-local": "PR",
    "ship-failed": "PR",
}
PLAN_FILES = ("problem.md", "prd.md", "plan.md", "decisions.md", "stories.md", "spec.md")
PACK_FILES = ("problem.md", "prd.md", "plan.md", "decisions.md", "stories.md")
DEPLOY_FILES = ("deploy.json", "deploy-result.json", "release.json", "rollback.json", "rollback-result.json")
MONITOR_FILES = ("monitor.json", "monitor-result.json")
ROUTE_HELP = {
    "ask": "In the agent chat, /dev-loop asks product or ticket. A shell has no /dev-loop command. Run `route -- <sentence>` or `route KEY`.",
    "tickets": "Start the named ticket. Several keys: ask which one.",
    "product": "Load product-guide. Their text is the opening. Do not start a ticket.",
}

ShellRunner = Callable[[str], tuple[int, str]]
GhRunner = Callable[[list[str]], tuple[int, str]]
Starter = Callable[[str, str], dict[str, str]]


def redact_public(text: str) -> str:
    cleaned = redact(text or "")
    cleaned = _ASSIGN.sub(lambda match: match.group(1) + "=[redacted]", cleaned)
    return _QUERY_SECRET.sub(lambda match: match.group(1) + "[redacted]", cleaned)


def parse_github_slug(remote: str) -> str:
    raw = (remote or "").strip()
    if not raw:
        return ""
    if raw.startswith("git@"):
        path = raw.split(":", 1)[-1]
    else:
        if "://" in raw and "@" in raw.split("://", 1)[-1]:
            raw = raw.split("://", 1)[0] + "://" + raw.split("@", 1)[-1]
        marker = "github.com/"
        idx = raw.lower().find(marker)
        path = raw[idx + len(marker) :] if idx >= 0 else ""
    if path.endswith(".git"):
        path = path[: -len(".git")]
    parts = [part for part in path.split("/") if part]
    if len(parts) < 2:
        return ""
    return parts[0] + "/" + parts[1]


def github_slug(repo: Path) -> str:
    from gitutil import github_remote

    remote = github_remote(repo)
    return parse_github_slug(remote or "")


def route_decision(text: str) -> dict[str, Any]:
    routed = route_intent(text)
    mode = str(routed["mode"])
    keys = [str(key) for key in routed["keys"]] if isinstance(routed["keys"], list) else []
    return {
        "mode": mode,
        "keys": keys,
        "repo": str(routed["repo"] or ""),
        "prompt": str(routed["prompt"] or ""),
        "help": ROUTE_HELP[mode],
        "text": text,
    }


def _safe_run_name(name: str) -> bool:
    return bool(RUN_NAME.fullmatch(name or ""))


def factory_stage(run: Path) -> str:
    data = load_status(run)
    current = data.get("current") if isinstance(data.get("current"), dict) else None
    raw = str((current or {}).get("stage") or "")
    mapped = _STAGE_MAP.get(raw)
    if mapped:
        return mapped
    for event in reversed(list(data.get("history") or [])):
        if not isinstance(event, dict):
            continue
        mapped = _STAGE_MAP.get(str(event.get("stage") or ""))
        if mapped:
            return mapped
    if (run / "pr.md").is_file():
        return "PR"
    if (run / "verdict.json").is_file():
        return "review"
    if (run / "verify-result.json").is_file() or (run / "verify.log").is_file():
        return "verify"
    if (run / "spec.md").is_file():
        return "spec"
    if any((run / name).is_file() for name in PACK_FILES) or run.name.lower().startswith("product"):
        return "interview"
    if (run / "issue.json").is_file() or (run / "issue.md").is_file():
        return "spec"
    return "interview" if run.name.lower().startswith("product") else "spec"


def issue_brief(run: Path) -> dict[str, str]:
    path = run / "issue.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        "key": str(data.get("key") or ""),
        "summary": redact_public(str(data.get("summary") or "")),
        "status": str(data.get("status") or ""),
    }


def plan_docs(run: Path) -> list[dict[str, str]]:
    docs: list[dict[str, str]] = []
    for name in PLAN_FILES:
        path = run / name
        if not path.is_file():
            continue
        text = redact_public(path.read_text(encoding="utf-8", errors="replace"))
        docs.append({"name": name, "text": text})
    return docs


def run_info(run: Path, *, with_docs: bool = False) -> dict[str, Any]:
    data = load_status(run)
    current = data.get("current") if isinstance(data.get("current"), dict) else {}
    return {
        "name": run.name,
        "stage": factory_stage(run),
        "raw_stage": str((current or {}).get("stage") or ""),
        "raw_status": str((current or {}).get("status") or ""),
        "path": str(run),
        "mtime": run.stat().st_mtime,
        "issue": issue_brief(run),
        "docs": plan_docs(run) if with_docs else [],
    }


def list_runs(root: Path | None = None) -> list[dict[str, Any]]:
    base = root or runs_dir()
    if not base.is_dir():
        return []
    rows = []
    for child in base.iterdir():
        if not child.is_dir() or child.name.startswith("."):
            continue
        if not _safe_run_name(child.name):
            continue
        rows.append(run_info(child))
    rows.sort(key=lambda row: float(row["mtime"]), reverse=True)
    return rows


def _newest(root: Path, names: tuple[str, ...]) -> Path | None:
    found: list[Path] = []
    if not root.is_dir():
        return None
    for child in root.iterdir():
        if not child.is_dir():
            continue
        for name in names:
            path = child / name
            if path.is_file():
                found.append(path)
    if not found:
        return None
    return max(found, key=lambda path: (path.stat().st_mtime, path.name))


def _read_record(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = {"detail": raw[:500]}
    if not isinstance(data, dict):
        data = {"detail": raw[:500]}
    stories = data.get("stories")
    if isinstance(stories, list):
        count: int | None = len(stories)
    elif stories is None:
        count = None
    else:
        try:
            count = int(stories)
        except (TypeError, ValueError):
            count = None
    state = str(data.get("action") or data.get("state") or "")
    return {
        "state": state,
        "release_id": str(data.get("release_id") or ""),
        "promoted": data.get("promoted") if isinstance(data.get("promoted"), bool) else None,
        "stories": count,
        "run": path.parent.name,
        "file": path.name,
        "detail": redact_public(str(data.get("detail") or data.get("error") or "")),
    }


def _history_record(root: Path, stages: set[str]) -> dict[str, Any] | None:
    newest_path: Path | None = None
    newest_event: dict[str, Any] | None = None
    if not root.is_dir():
        return None
    for child in root.iterdir():
        if not child.is_dir():
            continue
        status = child / "status.json"
        if not status.is_file():
            continue
        data = load_status(child)
        event = None
        for item in data.get("history") or []:
            if isinstance(item, dict) and str(item.get("stage") or "") in stages:
                event = item
        if event is None:
            continue
        if newest_path is None or status.stat().st_mtime >= newest_path.stat().st_mtime:
            newest_path = status
            newest_event = event
    if newest_path is None or newest_event is None:
        return None
    return {
        "state": str(newest_event.get("status") or newest_event.get("stage") or ""),
        "release_id": "",
        "promoted": None,
        "stories": None,
        "run": newest_path.parent.name,
        "file": "status.json",
        "detail": redact_public(str(newest_event.get("note") or "")),
    }


def _deploy_live(cfg: Any) -> bool:
    deploy = cfg.deploy
    return bool(
        deploy.armed
        and str(deploy.staging_cmd or "").strip()
        and str(deploy.health_cmd or "").strip()
        and str(deploy.rollback_cmd or "").strip()
    )


def _deploy_ctx(cfg: Any) -> dict[str, Any]:
    deploy = cfg.deploy
    return {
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


def _blank_deploy(cfg: Any, record: dict[str, Any] | None) -> dict[str, Any]:
    armed = bool(cfg.deploy.armed)
    if record and record.get("state"):
        state = str(record["state"])
        source = "recorded"
    elif not armed or not _deploy_live(cfg):
        state = "unarmed" if not armed else "no live target"
        source = "config"
    else:
        state = "unarmed"
        source = "config"
    return {
        "state": state,
        "called": False,
        "config": "unarmed" if not armed else "armed",
        "release_id": str((record or {}).get("release_id") or ""),
        "promoted": None if record is None else record.get("promoted"),
        "source": source,
        "run": str((record or {}).get("run") or ""),
        "file": str((record or {}).get("file") or ""),
        "detail": str((record or {}).get("detail") or ""),
        "error": "",
    }


def ops_report(cfg: Any, runs_root: Path, runner: ShellRunner | None = None) -> dict[str, Any]:
    shell = runner or _run_shell
    deploy_path = _newest(runs_root, DEPLOY_FILES)
    deploy_record = _read_record(deploy_path) if deploy_path else _history_record(runs_root, {"deploy", "rollback"})
    monitor_path = _newest(runs_root, MONITOR_FILES)
    monitor_record = _read_record(monitor_path) if monitor_path else _history_record(runs_root, {"monitor"})

    if _deploy_live(cfg):
        from deploy import ReleaseError, release_cycle

        try:
            result = release_cycle(_deploy_ctx(cfg), shell)
            deploy = {
                "state": str(result.get("action") or ""),
                "called": True,
                "config": "armed" if cfg.deploy.armed else "unarmed",
                "release_id": str(result.get("release_id") or ""),
                "promoted": result.get("promoted") if isinstance(result.get("promoted"), bool) else None,
                "source": "command",
                "run": "",
                "file": "",
                "detail": redact_public(str(result.get("detail") or "")),
                "error": "",
            }
        except ReleaseError as exc:
            message = redact_public(str(exc))
            deploy = {
                "state": "unarmed" if "not armed" in message else "error",
                "called": True,
                "config": "armed" if cfg.deploy.armed else "unarmed",
                "release_id": "",
                "promoted": None,
                "source": "command",
                "run": "",
                "file": "",
                "detail": "",
                "error": message,
            }
    else:
        deploy = _blank_deploy(cfg, deploy_record)

    logs = str(cfg.monitor.logs_cmd or "").strip()
    if logs:
        try:
            _code, text = shell(logs)
        except Exception as exc:  # noqa: BLE001 — show the failure, do not invent a green monitor
            monitor = {
                "called": True,
                "filed": False,
                "stories": 0,
                "state": "error",
                "source": "command",
                "run": "",
                "file": "",
                "text": "",
                "error": redact_public(str(exc)),
            }
        else:
            from monitor import draft_stories

            cleaned = redact_public(text)
            drafts = draft_stories(
                cleaned,
                known=cfg.monitor.known,
                stories_today=0,
                story_cap=int(cfg.monitor.story_cap or 0),
                budget=str(cfg.monitor.budget or "ok"),
            )
            monitor = {
                "called": True,
                "filed": False,
                "stories": len(drafts),
                "state": "drafted",
                "source": "command",
                "run": "",
                "file": "",
                "text": cleaned[:2000],
                "error": "",
                "summaries": [redact_public(str(item.get("summary") or "")) for item in drafts],
            }
    else:
        stories = 0 if not monitor_record or monitor_record.get("stories") is None else int(monitor_record["stories"])
        monitor = {
            "called": False,
            "filed": False,
            "stories": stories,
            "state": str((monitor_record or {}).get("state") or "no logs command"),
            "source": "recorded" if monitor_record else "config",
            "run": str((monitor_record or {}).get("run") or ""),
            "file": str((monitor_record or {}).get("file") or ""),
            "text": str((monitor_record or {}).get("detail") or ""),
            "error": "",
            "summaries": [],
        }
    return {"deploy": deploy, "monitor": monitor}


def _ticket_keys(*parts: str) -> list[str]:
    found: list[str] = []
    for key in KEY_RE.findall(" ".join(parts)):
        if key not in found:
            found.append(key)
    return found


def landed(repo: str, runner: GhRunner) -> dict[str, Any]:
    empty: dict[str, Any] = {"repo": repo, "merged": [], "open": [], "closed": [], "error": ""}
    if not repo or "/" not in repo:
        empty["error"] = "no GitHub repo"
        return empty
    args = [
        "gh",
        "pr",
        "list",
        "--repo",
        repo,
        "--state",
        "all",
        "--limit",
        "50",
        "--json",
        "number,title,state,url,mergedAt,headRefName",
    ]
    try:
        code, text = runner(args)
    except Exception as exc:  # noqa: BLE001
        empty["error"] = redact_public(str(exc)) or "gh failed"
        return empty
    if code != 0:
        empty["error"] = redact_public(text).strip() or "gh failed"
        return empty
    try:
        data = json.loads(text or "[]")
    except json.JSONDecodeError:
        empty["error"] = "gh did not return JSON"
        return empty
    if not isinstance(data, list):
        empty["error"] = "gh did not return a list"
        return empty
    merged: list[dict[str, Any]] = []
    opened: list[dict[str, Any]] = []
    closed: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        state = str(item.get("state") or "").upper()
        row = {
            "number": item.get("number"),
            "title": redact_public(str(item.get("title") or "")),
            "url": str(item.get("url") or ""),
            "state": state,
            "keys": _ticket_keys(str(item.get("title") or ""), str(item.get("headRefName") or "")),
        }
        if state == "MERGED" or item.get("mergedAt"):
            merged.append(row)
        elif state == "OPEN":
            opened.append(row)
        else:
            closed.append(row)
    return {"repo": repo, "merged": merged, "open": opened, "closed": closed, "error": ""}


def ticket_board(pulls: dict[str, Any]) -> dict[str, list[str]]:
    merged: list[str] = []
    opened: list[str] = []
    seen_merged: set[str] = set()
    seen_open: set[str] = set()
    for row in pulls.get("merged") or []:
        for key in row.get("keys") or []:
            if key not in seen_merged:
                seen_merged.add(key)
                merged.append(key)
    for row in pulls.get("open") or []:
        for key in row.get("keys") or []:
            if key not in seen_merged and key not in seen_open:
                seen_open.add(key)
                opened.append(key)
    return {"merged": merged, "open": opened}


def _working() -> dict[str, Any]:
    state = load_state()
    pr_number = state.get("pr_number")
    return {
        "ticket": str(state.get("ticket") or ""),
        "stage": str(state.get("stage") or ""),
        "repo": str(state.get("repo") or ""),
        "branch": str(state.get("branch") or ""),
        "pr_number": pr_number if isinstance(pr_number, int) else None,
    }


class FactoryApp:
    def __init__(
        self,
        *,
        gh_runner: GhRunner | None = None,
        shell_runner: ShellRunner | None = None,
        repo_slug: str | None = None,
        starter: Starter | None = None,
        config_loader: Callable[[], Any] | None = None,
    ) -> None:
        self.gh_runner = gh_runner or default_gh
        self.shell_runner = shell_runner or _run_shell
        if repo_slug is None:
            repo_slug = github_slug(Path(__file__).resolve().parents[1])
        self.repo_slug = repo_slug
        self.starter = starter or default_start
        self.config_loader = config_loader or load_config

    def model(
        self,
        text: str = "",
        selected: str = "",
        notice: str = "",
        missing: str = "",
        routed: bool = False,
    ) -> dict[str, Any]:
        cfg = self.config_loader()
        decision = route_decision(text) if routed or text else None
        runs = list_runs()
        chosen = selected
        if not chosen and decision and len(decision["keys"]) == 1:
            chosen = decision["keys"][0]
        if not chosen:
            chosen = str(_working().get("ticket") or "")
        selected_info = None
        if chosen and _safe_run_name(chosen):
            path = runs_dir() / chosen
            if path.is_dir():
                selected_info = run_info(path, with_docs=True)
            elif not missing:
                missing = chosen
        elif chosen and not missing:
            missing = chosen
        pulls = landed(self.repo_slug, self.gh_runner)
        return {
            "decision": decision,
            "notice": redact_public(notice),
            "working": _working(),
            "runs": runs,
            "selected": selected_info,
            "missing": missing,
            "landed": pulls,
            "tickets": ticket_board(pulls),
            "ops": ops_report(cfg, runs_dir(), runner=self.shell_runner),
            "repo_slug": self.repo_slug,
        }


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _clip(text: str, limit: int = 20000) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n\n… {len(text) - limit} more characters in the file"


def _href(url: str) -> str:
    if url.startswith("https://github.com/") or url.startswith("https://www.github.com/"):
        return _e(url)
    return ""


def _rail(stage: str) -> str:
    items = []
    for name in FACTORY_STAGES:
        cls = "station now" if name == stage else "station"
        items.append(f'<li class="{cls}">{_e(name)}</li>')
    return '<ol class="rail">' + "".join(items) + "</ol>"


def _pr_list(rows: list[dict[str, Any]], empty: str) -> str:
    if not rows:
        return f"<p>{_e(empty)}</p>"
    items = []
    for row in rows:
        number = row.get("number")
        title = _e(row.get("title") or "")
        keys = ", ".join(str(key) for key in row.get("keys") or [])
        href = _href(str(row.get("url") or ""))
        label = f"#{number} {title}" if title else f"#{number}"
        link = f'<a href="{href}">{_e(label)}</a>' if href else _e(label)
        key_bit = f" <span class=\"keys\">{_e(keys)}</span>" if keys else ""
        items.append(f"<li>{link}{key_bit}</li>")
    return "<ul>" + "".join(items) + "</ul>"


def _deploy_block(deploy: dict[str, Any]) -> str:
    config = str(deploy.get("config") or "")
    state = str(deploy.get("state") or "")
    lines = [f"Config is {config}.", f"State: {state}."]
    if deploy.get("called"):
        lines.append("Called deploy.")
    else:
        lines.append("Deploy was not called.")
    if deploy.get("source") == "recorded" and deploy.get("file"):
        lines.append(f"Last recorded result: {deploy.get('run')}/{deploy.get('file')}.")
    if deploy.get("release_id"):
        lines.append(f"Release: {deploy.get('release_id')}.")
    if isinstance(deploy.get("promoted"), bool):
        lines.append("Promoted: yes." if deploy["promoted"] else "Promoted: no.")
    if deploy.get("detail"):
        lines.append(str(deploy["detail"]))
    if deploy.get("error"):
        lines.append(str(deploy["error"]))
    return "".join(f"<p>{_e(line)}</p>" for line in lines)


def _monitor_block(monitor: dict[str, Any]) -> str:
    lines = [f"State: {monitor.get('state')}.", f"Stories: {monitor.get('stories')}."]
    if monitor.get("called"):
        lines.append("Called the logs command. Drafts stay on this page. Nothing was filed in Jira.")
    else:
        lines.append("Monitor was not called.")
        if monitor.get("source") == "recorded" and monitor.get("file"):
            lines.append(f"Last recorded result: {monitor.get('run')}/{monitor.get('file')}.")
    body = "".join(f"<p>{_e(line)}</p>" for line in lines)
    summaries = monitor.get("summaries") or []
    if summaries:
        items = "".join(f"<li>{_e(item)}</li>" for item in summaries)
        body += "<ul>" + items + "</ul>"
    if monitor.get("text"):
        body += f"<pre>{_e(_clip(str(monitor['text']), 2000))}</pre>"
    if monitor.get("error"):
        body += f"<p>{_e(monitor['error'])}</p>"
    return body


def render_page(model: dict[str, Any]) -> str:
    working = model.get("working") or {}
    runs = list(model.get("runs") or [])
    selected = model.get("selected")
    decision = model.get("decision")
    landed_rows = model.get("landed") or {}
    tickets = model.get("tickets") or {}
    ops = model.get("ops") or {}
    repo = str(model.get("repo_slug") or "")
    notice = str(model.get("notice") or "")
    missing = str(model.get("missing") or "")

    ticket = str(working.get("ticket") or "")
    if ticket:
        work_line = f"Current ticket {ticket}"
        if working.get("stage"):
            work_line += f", conductor stage {working['stage']}"
        if working.get("repo"):
            work_line += f", repo {working['repo']}"
        if working.get("pr_number"):
            work_line += f", pull request {working['pr_number']}"
    elif runs:
        work_line = "No current ticket in state.json. Runs on disk are listed below."
    else:
        work_line = "No current ticket and no runs on disk."

    run_rows = []
    if not runs:
        run_rows.append("<p>No runs on disk.</p>")
    else:
        for row in runs:
            conductor = " / ".join(part for part in (row.get("raw_stage"), row.get("raw_status")) if part)
            run_rows.append(
                "<li>"
                f'<a href="/run/{_e(row["name"])}">#{_e(row["name"])}</a> '
                f'<span class="station-name">{_e(row["stage"])}</span> '
                f'<span class="conductor">{_e(conductor)}</span>'
                "</li>"
            )
    track = "<ul class=\"runs\">" + "".join(run_rows) + "</ul>" if runs else "".join(run_rows)

    if selected:
        conductor = " / ".join(
            part for part in (selected.get("raw_stage"), selected.get("raw_status")) if part
        )
        issue = selected.get("issue") or {}
        summary = str(issue.get("summary") or "")
        where = (
            f"<p class=\"run-name\">{_e(selected['name'])}</p>"
            + _rail(str(selected.get("stage") or ""))
            + f"<p>Path: {_e(selected.get('path') or '')}</p>"
            + (f"<p>Conductor: {_e(conductor)}</p>" if conductor else "")
            + (f"<p>{_e(summary)}</p>" if summary else "")
        )
        docs = selected.get("docs") or []
        if docs:
            blocks = []
            for doc in docs:
                blocks.append(f"<h3>{_e(doc['name'])}</h3><pre>{_e(_clip(doc['text']))}</pre>")
            where += "<h3 class=\"plan\">Plan</h3>" + "".join(blocks)
        else:
            where += "<p>No product pack, spec, or plan files in this run.</p>"
    elif missing:
        where = f"<p>No run { _e(missing) }.</p>"
    else:
        where = "<p>No run selected.</p>"

    decision_html = ""
    if decision:
        keys = " ".join(decision.get("keys") or []) or "—"
        decision_html = (
            "<div class=\"decision\">"
            f"<p>mode: {_e(decision['mode'])}</p>"
            f"<p>keys: {_e(keys)}</p>"
            f"<p>repo: {_e(decision.get('repo') or '')}</p>"
            f"<p>prompt: {_e(decision.get('prompt') or '')}</p>"
            f"<p>{_e(decision.get('help') or '')}</p>"
            "</div>"
        )
        if decision.get("mode") == "tickets":
            forms = []
            for key in decision.get("keys") or []:
                forms.append(
                    '<form method="post" action="/start">'
                    f'<input type="hidden" name="key" value="{_e(key)}">'
                    f'<label>Repo for {_e(key)} <input name="repo" value="{_e(decision.get("repo") or "")}"></label> '
                    f'<button type="submit">Start {_e(key)}</button>'
                    "</form>"
                )
            decision_html += "".join(forms)

    text_value = str((decision or {}).get("text") or "")
    notice_html = f"<p class=\"notice\">{_e(notice)}</p>" if notice else ""
    gh_error = str(landed_rows.get("error") or "")
    gh_html = f"<p>gh: {_e(gh_error)}</p>" if gh_error else ""
    merged_tickets = ", ".join(tickets.get("merged") or []) or "none"
    open_tickets = ", ".join(tickets.get("open") or []) or "none"
    closed_html = ""
    closed_rows = list(landed_rows.get("closed") or [])
    if closed_rows:
        closed_html = "<h3>Closed</h3>" + _pr_list(closed_rows, "")

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Code factory</title>
<style>
:root {{
  --ink: #1a2744;
  --paper: #e7eef3;
  --card: #f7fafc;
  --band: #143044;
  --teal: #0f6e6e;
  --landed: #1f7a4d;
  --open: #9a4630;
  --line: #b7c5d1;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  background: var(--paper);
  color: var(--ink);
  font: 16px/1.45 "Avenir Next", "Trebuchet MS", "Segoe UI", sans-serif;
}}
header {{
  background: var(--band);
  color: #f4f8fb;
  padding: 1.25rem 1.5rem 1.4rem;
}}
header p {{ margin: 0.2rem 0 0; letter-spacing: 0.04em; }}
h1 {{
  margin: 0;
  font-family: "Century Gothic", "Avenir Next", "Trebuchet MS", sans-serif;
  font-weight: 700;
  font-size: 2rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}}
main {{ padding: 1rem 1.25rem 2rem; display: grid; gap: 0.9rem; }}
section {{
  background: var(--card);
  border: 1px solid var(--line);
  padding: 0.9rem 1rem 1rem;
}}
h2 {{ margin: 0 0 0.6rem; font-size: 1.05rem; letter-spacing: 0.06em; text-transform: uppercase; }}
.grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 0.9rem; }}
label {{ display: block; margin-bottom: 0.45rem; }}
input[name="text"], input[name="repo"] {{
  width: min(100%, 36rem);
  border: 1px solid var(--line);
  background: white;
  color: var(--ink);
  font: inherit;
  padding: 0.35rem 0.45rem;
}}
button {{
  background: var(--teal);
  color: white;
  border: 0;
  font: inherit;
  padding: 0.4rem 0.8rem;
  cursor: pointer;
}}
.rail {{ display: flex; flex-wrap: wrap; gap: 0.35rem; list-style: none; padding: 0; margin: 0.4rem 0 0.8rem; }}
.station {{
  border: 1px solid var(--line);
  padding: 0.2rem 0.55rem;
  background: white;
}}
.station.now {{ background: var(--teal); color: white; border-color: var(--teal); }}
.runs {{ list-style: none; padding: 0; margin: 0; }}
.runs li {{ padding: 0.28rem 0; border-bottom: 1px solid var(--line); }}
.station-name {{ font-weight: 700; }}
.conductor {{ color: #3d4d63; }}
pre {{
  white-space: pre-wrap;
  font-family: "DejaVu Sans Mono", ui-monospace, monospace;
  font-size: 0.86rem;
  background: white;
  border: 1px solid var(--line);
  padding: 0.6rem;
}}
a {{ color: var(--teal); }}
.merged h3 {{ color: var(--landed); }}
.open h3 {{ color: var(--open); }}
.notice {{ background: #d7ebe8; padding: 0.45rem 0.6rem; }}
@media (max-width: 800px) {{ .grid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<header>
  <h1>Code factory</h1>
  <p>{_e(repo or "no GitHub repo")}</p>
</header>
<main>
  <section id="working">
    <h2>What we're working on</h2>
    <p>{_e(work_line)}</p>
  </section>
  <div class="grid">
    <section id="initiate">
      <h2>Initiate</h2>
      <form method="post" action="/route">
        <label>Route text <input name="text" value="{_e(text_value)}"></label>
        <button type="submit">Route</button>
      </form>
      {decision_html}
      {notice_html}
    </section>
    <section id="where">
      <h2>Where this run is</h2>
      {where}
    </section>
  </div>
  <section id="track">
    <h2>Track</h2>
    {track}
  </section>
  <div class="grid">
    <section id="landed" class="merged">
      <h2>Landed</h2>
      {gh_html}
      <h3>Merged</h3>
      {_pr_list(list(landed_rows.get("merged") or []), "No merged pull requests.")}
      <p>Tickets: {_e(merged_tickets)}</p>
      {closed_html}
    </section>
    <section class="open">
      <h2>Open</h2>
      {_pr_list(list(landed_rows.get("open") or []), "No open pull requests.")}
      <p>Tickets: {_e(open_tickets)}</p>
    </section>
  </div>
  <div class="grid">
    <section id="deploy">
      <h2>Deploy</h2>
      {_deploy_block(ops.get("deploy") or {})}
    </section>
    <section id="monitor">
      <h2>Monitor</h2>
      {_monitor_block(ops.get("monitor") or {})}
    </section>
  </div>
</main>
</body>
</html>
"""
    return page


def _run_shell(cmd: str) -> tuple[int, str]:
    if not str(cmd or "").strip():
        return 1, "command is blank"
    proc = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return proc.returncode, redact_public(((proc.stdout or "") + (proc.stderr or "")).strip())


def default_gh(args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(args, capture_output=True, text=True, timeout=25)
    if proc.returncode != 0:
        return proc.returncode, redact_public((proc.stderr or proc.stdout or "").strip())
    return 0, proc.stdout or ""


def default_start(key: str, repo: str) -> dict[str, str]:
    from conductor import start

    try:
        start(key, Path(repo).expanduser(), load_config())
    except SystemExit as exc:
        return {"ok": False, "detail": redact_public(str(exc))}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "detail": redact_public(str(exc))}
    return {"ok": True, "detail": f"started {key}"}


class FactoryHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        return

    def _html(self, body: str, status: int = 200) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _app(self) -> FactoryApp:
        return self.server.app  # type: ignore[attr-defined]

    def _form(self) -> dict[str, list[str]] | None:
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            return None
        if length < 0 or length > 20000:
            return None
        raw = self.rfile.read(length).decode("utf-8", "replace")
        return parse_qs(raw, keep_blank_values=True)

    def do_GET(self) -> None:  # noqa: N802
        app = self._app()
        parsed = urlparse(self.path)
        if parsed.path == "/":
            selected = (parse_qs(parsed.query).get("run") or [""])[0]
            self._html(render_page(app.model(selected=selected)))
            return
        if parsed.path.startswith("/run/"):
            name = unquote(parsed.path[len("/run/") :]).strip("/")
            if not _safe_run_name(name):
                self._html(render_page(app.model(missing=name or self.path)))
                return
            self._html(render_page(app.model(selected=name)))
            return
        self._html(render_page(app.model(missing=parsed.path)), 404)

    def do_POST(self) -> None:  # noqa: N802
        app = self._app()
        parsed = urlparse(self.path)
        form = self._form()
        if form is None:
            self._html(render_page(app.model(notice="Request was rejected.")), 413)
            return
        if parsed.path == "/route":
            text = (form.get("text") or [""])[0]
            self._html(render_page(app.model(text=text, routed=True)))
            return
        if parsed.path == "/start":
            key = (form.get("key") or [""])[0].strip().upper()
            repo = (form.get("repo") or [""])[0].strip()
            if not re.fullmatch(r"[A-Z][A-Z0-9]+-\d+", key):
                self._html(render_page(app.model(notice="Start needs one Jira key.")))
                return
            if not repo or any(char in repo for char in "\n\r\x00") or len(repo) > 500:
                self._html(render_page(app.model(notice="A ticket start needs a repo path.")))
                return
            result = app.starter(key, repo)
            detail = redact_public(str((result or {}).get("detail") or ""))
            self._html(render_page(app.model(notice=detail, selected=key)))
            return
        self._html(render_page(app.model(missing=parsed.path)), 404)


def serve_app(app: FactoryApp, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("ui listens on localhost only")
    bind = "::1" if host == "::1" else "127.0.0.1"
    server = ThreadingHTTPServer((bind, port), FactoryHandler)
    server.app = app  # type: ignore[attr-defined]
    return server


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    app = FactoryApp()
    server = serve_app(app, host=host, port=port)
    bound_port = server.server_address[1]
    shown = "127.0.0.1" if host in {"localhost", "127.0.0.1"} else host
    print(f"dev-loop: factory ui at http://{shown}:{bound_port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
