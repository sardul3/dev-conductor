"""Gates the skills tell agents to run. These fail until the commands are real."""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cli
import memory
from conductor import wait_session_done
from config import DevLoopConfig, GitCfg, JiraCfg, WorkflowCfg
from jira_workflow import jira_progress_ok, progress
from spec_gate import (
    approve_spec,
    arch_approve,
    arch_reject,
    arch_status,
    write_default_arch_manifest,
)

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"


class FakeResp:
    def __init__(self, payload: dict | None) -> None:
        self._payload = json.dumps(payload).encode() if payload is not None else b""

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> FakeResp:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _git_init(root: Path) -> None:
    subprocess.check_call(
        ["git", "init", "-b", "main"],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.check_call(["git", "config", "user.email", "t@t.com"], cwd=root)
    subprocess.check_call(["git", "config", "user.name", "t"], cwd=root)
    (root / "README.md").write_text("hi\n", encoding="utf-8")
    subprocess.check_call(["git", "add", "-A"], cwd=root)
    subprocess.check_call(["git", "commit", "-m", "init"], cwd=root, stdout=subprocess.DEVNULL)


class MemoryStateTests(unittest.TestCase):
    def test_given_stale_index_when_memory_then_rebuilt_then_fresh(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            repo.mkdir()
            _git_init(repo)
            mem_root = Path(td) / "memhome"
            orig = memory.memory_dir

            def fake_memory_dir(slug: str) -> Path:
                path = mem_root / slug
                path.mkdir(parents=True, exist_ok=True)
                return path

            memory.memory_dir = fake_memory_dir  # type: ignore[assignment]
            orig_cfg = cli._cfg
            cli._cfg = lambda ns: DevLoopConfig(
                git=GitCfg(require_github_remote=False, allow_outside_dev=True)
            )
            try:
                first = _run_memory(repo, force=False)
                self.assertIn("state: rebuilt", first)
                second = _run_memory(repo, force=False)
                self.assertIn("state: fresh", second)
                forced = _run_memory(repo, force=True)
                self.assertIn("state: regenerated", forced)
            finally:
                memory.memory_dir = orig  # type: ignore[assignment]
                cli._cfg = orig_cfg


def _run_memory(repo: Path, force: bool) -> str:
    ns = argparse.Namespace(
        repo=str(repo), force=force, config=None, format="brief", full=False
    )
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cli.cmd_memory(ns)
    self_out = buf.getvalue()
    if code != 0:
        raise AssertionError(self_out)
    return self_out


class JiraProgressTests(unittest.TestCase):
    def _cfg(self, enabled: bool = True) -> DevLoopConfig:
        return DevLoopConfig(
            jira=JiraCfg(base_url="https://example.test", auth="none"),
            workflow=WorkflowCfg(enabled=enabled, on_start="In Progress", comment_on_progress=True),
        )

    def test_given_named_transition_when_progress_then_moved_and_comment_posted(self) -> None:
        def urlopen(req: object, timeout: int = 0) -> FakeResp:
            method = req.get_method()  # type: ignore[attr-defined]
            if method == "GET":
                return FakeResp({"transitions": [{"id": "11", "name": "In Progress"}]})
            return FakeResp({})

        report = progress(self._cfg(), "ASE-1", "on_start", "started", urlopen=urlopen)
        self.assertEqual(report["transition"], "moved")
        self.assertEqual(report["column"], "In Progress")
        self.assertEqual(report["comment"], "posted")
        self.assertEqual(report["deploy"], "noop")
        self.assertTrue(jira_progress_ok(report))

    def test_given_unknown_column_when_progress_then_missing(self) -> None:
        def urlopen(req: object, timeout: int = 0) -> FakeResp:
            return FakeResp({"transitions": [{"id": "11", "name": "In Progress"}]})

        report = progress(self._cfg(), "ASE-1", "on_pr", "", urlopen=urlopen)
        self.assertEqual(report["transition"], "missing")
        self.assertFalse(jira_progress_ok(report))

    def test_given_workflow_off_when_progress_then_noop_not_a_move(self) -> None:
        report = progress(self._cfg(enabled=False), "ASE-1", "on_start", "started")
        self.assertEqual(report["enabled"], "false")
        self.assertEqual(report["transition"], "noop")
        self.assertTrue(jira_progress_ok(report))

    def test_given_missing_transition_when_cli_then_exit_2(self) -> None:
        import jira_workflow

        orig = jira_workflow.progress
        orig_cfg = cli._cfg
        jira_workflow.progress = lambda *args, **kwargs: {  # type: ignore[assignment]
            "enabled": "true",
            "event": "on_start",
            "column": "In Progress",
            "transition": "missing",
            "comment": "noop",
            "deploy": "noop",
        }
        cli._cfg = lambda ns: DevLoopConfig()
        ns = argparse.Namespace(
            key="ASE-1", event="on_start", comment="", config=None, format="brief", full=False
        )
        try:
            code = cli.cmd_jira_progress(ns)
        finally:
            jira_workflow.progress = orig  # type: ignore[assignment]
            cli._cfg = orig_cfg
        self.assertEqual(code, 2)


class SpecGateTests(unittest.TestCase):
    def test_given_no_spec_when_approve_then_refuses(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            with self.assertRaises(SystemExit) as ctx:
                approve_spec(run)
            self.assertIn("spec.md", str(ctx.exception))

    def test_given_arch_required_when_approve_then_refuses_until_arch_approved(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            (run / "spec.md").write_text("# Spec\n\nSeam: GET /health returns ok.\n", encoding="utf-8")
            (run / "arch_studio.json").write_text(
                json.dumps({"enabled": True, "require_review": True, "reason": "on"}) + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(SystemExit) as ctx:
                approve_spec(run, "Sagar")
            self.assertIn("ARCH_APPROVED", str(ctx.exception))
            arch_approve(run, "trust boundary accepted")
            status = approve_spec(run, "Sagar")
            self.assertTrue(status["spec_approved"])
            self.assertTrue(status["arch_approved"])
            self.assertIn("Sagar", (run / "SPEC_APPROVED").read_text(encoding="utf-8"))
            self.assertTrue((run / "APPROVED").is_file())

    def test_given_note_when_reject_then_clears_arch_approval(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            arch_approve(run, "ok")
            self.assertTrue(arch_status(run)["arch_approved"])
            with self.assertRaises(SystemExit):
                arch_reject(run, "  ")
            status = arch_reject(run, "trust boundary missing")
            self.assertFalse(status["arch_approved"])
            self.assertIn("trust boundary", (run / "ARCH_REJECTED").read_text(encoding="utf-8"))

    def test_given_existing_manifest_when_default_write_then_keeps_it(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            first = write_default_arch_manifest(run)
            data = json.loads(first.read_text(encoding="utf-8"))
            self.assertFalse(data["require_review"])
            first.write_text(
                json.dumps({"enabled": True, "require_review": True, "reason": "on"}) + "\n",
                encoding="utf-8",
            )
            write_default_arch_manifest(run)
            kept = json.loads(first.read_text(encoding="utf-8"))
            self.assertTrue(kept["require_review"])


class CursorWaitTests(unittest.TestCase):
    def test_given_cursor_agent_when_stage_file_missing_then_does_not_poll(self) -> None:
        cfg = DevLoopConfig()
        cfg.runtime.agent = "cursor"
        cfg.runtime.wait_timeout_sec = 5
        cfg.runtime.poll_interval_sec = 0.05
        with tempfile.TemporaryDirectory() as td:
            started = time.time()
            self.assertFalse(wait_session_done(Path(td), cfg))
            self.assertLess(time.time() - started, 1.0)


class FinishBranchTests(unittest.TestCase):
    def test_given_feature_branch_when_status_then_json_facts(self) -> None:
        script = ROOT / "skills" / "finish-branch" / "scripts" / "branch_status.py"
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            repo.mkdir()
            _git_init(repo)
            subprocess.check_call(["git", "checkout", "-b", "feat/ase-12"], cwd=repo, stdout=subprocess.DEVNULL)
            (repo / "README.md").write_text("dirty\n", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(script), str(repo)],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertTrue(data["is_git"])
            self.assertEqual(data["branch"], "feat/ase-12")
            self.assertFalse(data["on_default"])
            self.assertTrue(data["dirty"])
            self.assertIn("leave", data["options"])


class SkillCompletenessTests(unittest.TestCase):
    def test_every_skill_is_shippable(self) -> None:
        banned = ("todo", "fixme", "coming soon", "future phase", "meant for a future")
        skills = sorted(path for path in SKILLS.iterdir() if (path / "SKILL.md").is_file())
        self.assertGreaterEqual(len(skills), 20)
        for skill in skills:
            text = (skill / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"), skill.name)
            parts = text.split("---", 2)
            self.assertEqual(len(parts), 3, skill.name)
            front, body = parts[1], parts[2]
            self.assertIn(f"name: {skill.name}", front, skill.name)
            flat = " ".join(front.split())
            self.assertTrue(
                "Use when" in flat or "Use for" in flat,
                skill.name,
            )
            self.assertGreater(len(front), 80, skill.name)
            lowered = text.lower()
            for phrase in banned:
                self.assertNotIn(phrase, lowered, skill.name)
            self.assertNotIn("This name exists so older hook text still resolves", text, skill.name)
            self.assertIn("## Example", body, skill.name)
            prose = [line for line in body.splitlines() if line.strip()]
            self.assertGreater(len(prose), 15, skill.name)
            self.assertNotRegex(body, r"(?m)^Follow `~/.claude/skills/", skill.name)
