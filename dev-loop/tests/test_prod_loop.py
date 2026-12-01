from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from urllib.request import Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import load_config
from deploy import ReleaseError, release_cycle
from monitor import classify, draft_stories, file_signal_stories, redact
from poller import decide
from synthetic import PERSONAS, run_personas


def _release(**extra):
    ctx = {
        "deploy_armed": True,
        "environment": "staging",
        "risk": "normal",
        "rollback_armed": True,
        "human": "",
        "migration": "expand",
        "rollback_strategy": "forward",
        "release_id": "rel-1",
        "staging_cmd": "stage",
        "health_cmd": "health",
        "regression_cmd": "regress",
        "promote_cmd": "promote",
        "rollback_cmd": "rollback",
    }
    ctx.update(extra)
    return ctx


class DeployTests(unittest.TestCase):
    def test_given_unarmed_when_release_then_runs_nothing(self) -> None:
        calls: list[str] = []

        def runner(cmd: str) -> tuple[int, str]:
            calls.append(cmd)
            return 0, "ok"

        with self.assertRaises(ReleaseError):
            release_cycle(_release(deploy_armed=False), runner)
        self.assertEqual(calls, [])

    def test_given_healthy_normal_when_release_then_promotes(self) -> None:
        calls: list[str] = []

        def runner(cmd: str) -> tuple[int, str]:
            calls.append(cmd)
            return 0, "ok"

        result = release_cycle(_release(), runner)
        self.assertEqual(calls, ["stage", "health", "regress", "promote"])
        self.assertTrue(result["promoted"])
        self.assertEqual(result["action"], "promoted")

    def test_given_bad_health_when_release_then_rolls_back(self) -> None:
        calls: list[str] = []

        def runner(cmd: str) -> tuple[int, str]:
            calls.append(cmd)
            if cmd == "health" and calls.count("health") == 1:
                return 1, "down"
            return 0, "ok"

        result = release_cycle(_release(), runner)
        self.assertEqual(result["action"], "rolled-back")
        self.assertFalse(result["promoted"])
        self.assertIn("rollback", calls)
        self.assertNotIn("promote", calls)

    def test_given_destructive_redeploy_when_release_then_fails_closed(self) -> None:
        calls: list[str] = []

        def runner(cmd: str) -> tuple[int, str]:
            calls.append(cmd)
            return 0, "ok"

        with self.assertRaises(ReleaseError):
            release_cycle(_release(migration="destructive", rollback_strategy="redeploy"), runner)
        self.assertEqual(calls, [])

    def test_given_sensitive_without_human_when_healthy_then_stays_on_staging(self) -> None:
        calls: list[str] = []

        def runner(cmd: str) -> tuple[int, str]:
            calls.append(cmd)
            return 0, "ok"

        result = release_cycle(_release(risk="sensitive", human=""), runner)
        self.assertEqual(result["action"], "staged")
        self.assertNotIn("promote", calls)

    def test_given_sensitive_with_human_when_healthy_then_promotes(self) -> None:
        calls: list[str] = []

        def runner(cmd: str) -> tuple[int, str]:
            calls.append(cmd)
            return 0, "ok"

        result = release_cycle(_release(risk="sensitive", human="Ada"), runner)
        self.assertTrue(result["promoted"])
        self.assertIn("promote", calls)


class MonitorTests(unittest.TestCase):
    def test_given_secret_when_redact_then_email_and_token_are_gone(self) -> None:
        raw = "user ada@example.com token ghp_abc123 key AKIAIOSFODNN7EXAMPLE"
        cleaned = redact(raw)
        self.assertNotIn("ada@example.com", cleaned)
        self.assertNotIn("ghp_", cleaned)
        self.assertNotIn("AKIA", cleaned)

    def test_given_known_line_when_classify_then_known(self) -> None:
        self.assertEqual(classify("cache miss on invite", ["cache miss"]), "known")

    def test_given_debug_line_when_classify_then_noise(self) -> None:
        self.assertEqual(classify("level=debug heartbeat", []), "noise")

    def test_given_new_line_when_draft_then_one_story_under_the_cap(self) -> None:
        text = "level=error invite failed\nlevel=debug heartbeat\nlevel=error invite failed again"
        drafts = draft_stories(text, known=[], stories_today=4, story_cap=5)
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0]["kind"], "new")
        self.assertNotIn("patch", drafts[0])

    def test_given_email_when_draft_then_evidence_is_redacted(self) -> None:
        drafts = draft_stories("level=error ada@example.com failed", known=[], stories_today=0, story_cap=5)
        self.assertNotIn("ada@example.com", drafts[0]["evidence"])

    def test_given_draft_when_file_then_posts_a_story_and_returns_the_key(self) -> None:
        captured: list[dict] = []

        class Resp:
            def read(self) -> bytes:
                return json.dumps({"key": "LAB-9"}).encode()

            def __enter__(self) -> Resp:
                return self

            def __exit__(self, *args: object) -> None:
                return None

        def urlopen(req: Request, timeout: int = 0) -> Resp:
            captured.append(json.loads(req.data.decode()))
            return Resp()

        keys = file_signal_stories(
            [{"summary": "monitor: invite failed", "evidence": "status 500", "label": "from-monitor"}],
            project="LAB",
            issue_type="Story",
            base="https://ex.atlassian.net",
            email="a@b.com",
            token="tok",
            urlopen=urlopen,
        )
        self.assertEqual(keys, ["LAB-9"])
        self.assertEqual(captured[0]["fields"]["summary"], "monitor: invite failed")
        self.assertEqual(captured[0]["fields"]["labels"], ["from-monitor"])


class SyntheticTests(unittest.TestCase):
    def test_personas_are_characteristics(self) -> None:
        self.assertEqual(PERSONAS, ("new", "returning", "admin", "empty", "slow"))

    def test_given_staging_when_run_then_every_persona_runs(self) -> None:
        seen: list[str] = []

        def runner(name: str) -> int:
            seen.append(name)
            return 0

        result = run_personas("staging", runner)
        self.assertEqual(seen, list(PERSONAS))
        self.assertEqual(result["failed"], [])

    def test_given_production_when_run_then_writers_are_skipped(self) -> None:
        seen: list[str] = []

        def runner(name: str) -> int:
            seen.append(name)
            return 0

        result = run_personas("production", runner)
        self.assertEqual(seen, ["empty", "slow"])
        self.assertEqual(result["skipped"], ["new", "returning", "admin"])

    def test_given_failed_journey_when_run_then_story_is_drafted(self) -> None:
        def runner(name: str) -> int:
            return 1 if name == "new" else 0

        result = run_personas("staging", runner)
        self.assertEqual(len(result["failed"]), 1)
        self.assertTrue(result["failed"][0]["story_drafted"])
        self.assertIn("new", result["failed"][0]["summary"])


class ProdConfigTests(unittest.TestCase):
    def test_given_example_when_load_then_deploy_is_unarmed(self) -> None:
        cfg = load_config(Path(__file__).resolve().parents[1] / "config.yaml.example")
        self.assertFalse(cfg.deploy.armed)
        self.assertEqual(cfg.deploy.rollback_strategy, "forward")
        self.assertEqual(cfg.monitor.story_cap, 5)
        self.assertEqual(cfg.synthetic.target, "staging")
        self.assertEqual(cfg.poller.required_checks, ["ci"])


class AutoMergeTests(unittest.TestCase):
    def test_given_auto_merge_without_required_names_when_decide_then_wait(self) -> None:
        pr = {
            "state": "OPEN",
            "reviewDecision": "APPROVED",
            "statusCheckRollup": [{"name": "ci", "state": "SUCCESS"}],
        }
        self.assertEqual(decide(pr, auto_merge=True, required=()), "wait")
