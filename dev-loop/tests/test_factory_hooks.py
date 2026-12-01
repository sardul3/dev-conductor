from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory_hooks import CATALOG, checks_green, run_hook, run_stage


CASES = [
    ("product-interview-start", {"stakeholder": "Ada"}, {}),
    ("product-pack-before-file", {"approved": "Ada", "pack_clean": True}, {"approved": "Ada", "pack_clean": False}),
    ("product-filed", {"epic": "LAB-1"}, {}),
    ("session-start", {"cwd": "/work"}, {}),
    ("issue-fetched", {"key": "LAB-1"}, {"key": "nope"}),
    ("spec-before-approve", {"spec": "Owners can invite a teammate."}, {}),
    ("spec-approved", {"approved": "Ada"}, {"approved": "  "}),
    ("plan-required", {"risk": "safe"}, {"risk": "normal"}),
    ("test-writer-pre-tool", {"stage": "test-writer", "path": "src/test/InviteTest.java"}, {"stage": "test-writer", "path": "src/main/Invite.java"}),
    ("tests-written", {"tests": "src/test/InviteTest.java"}, {}),
    ("writer-before-edit", {"paths": ["src/main/Invite.java"], "ticket_paths": ["src/main"]}, {"paths": ["src/main/Other.java"], "ticket_paths": ["src/test"]}),
    ("fixer-guard", {"tests_unchanged": True, "thresholds_unchanged": True, "within_ticket": True}, {"tests_unchanged": False, "thresholds_unchanged": True, "within_ticket": True}),
    ("verify-before", {"test_cmd": "pytest"}, {}),
    ("verify-failed", {"verify": "red", "detail": "InviteTest failed"}, {"verify": "green"}),
    ("verify-passed", {"verify": "green"}, {"verify": "red"}),
    ("review-before", {"spec": "Owners can invite a teammate."}, {}),
    ("review-blocker", {"verdict": "good"}, {"verdict": "blocker"}),
    ("commit-before", {"branch": "feat/LAB-1"}, {"branch": "main"}),
    ("push-before", {"branch": "feat/LAB-1"}, {"branch": "master"}),
    ("pr-before-create", {"verify": "green"}, {"verify": "red"}),
    ("pr-opened", {"pr": 4}, {"pr": 0}),
    ("checks-required", {"rollup": [{"name": "ci", "state": "SUCCESS"}], "required": ["ci"]}, {"rollup": [{"name": "lint", "state": "SUCCESS"}], "required": ["ci"]}),
    ("checks-green", {"rollup": [{"name": "ci", "state": "SUCCESS"}]}, {"rollup": []}),
    ("merge-before", {"rollup": [{"name": "ci", "state": "SUCCESS"}], "required": ["ci"], "review": "APPROVED", "risk": "normal"}, {"rollup": [{"name": "ci", "state": "SUCCESS"}], "required": ["ci"], "review": "APPROVED", "risk": "sensitive", "human": ""}),
    ("merged", {"sha": "abc123"}, {}),
    ("deploy-before", {"deploy_armed": True, "environment": "staging"}, {"deploy_armed": False, "environment": "staging"}),
    ("staging-health", {"health": "ok"}, {"health": "down"}),
    ("promote-before", {"health": "ok", "rollback_armed": True, "risk": "sensitive", "human": "Ada"}, {"health": "ok", "rollback_armed": True, "risk": "sensitive", "human": ""}),
    ("rollout-failed", {"rollback_started": True}, {"rollback_started": False}),
    ("rollback-done", {"release_id": "rel-1", "health": "ok"}, {"release_id": "", "health": "ok"}),
    ("logs-ingested", {"text": "invite failed status=500"}, {"text": "user ada@example.com failed"}),
    ("signal-classified", {"kind": "new"}, {"kind": "maybe"}),
    ("story-from-signal", {"kind": "new", "stories_today": 1, "story_cap": 5}, {"kind": "new", "stories_today": 5, "story_cap": 5}),
    ("synthetic-run-start", {"target": "staging", "writes": True}, {"target": "production", "writes": True}),
    ("synthetic-failed", {"journey": "fail", "story_drafted": True}, {"journey": "fail", "story_drafted": False}),
    ("budget-burned", {"budget": "ok"}, {"budget": "burned"}),
    ("oncall-lesson", {"lesson": "The canary error rate rose before the rollback."}, {}),
]


class FactoryHookTests(unittest.TestCase):
    def test_catalog_hosts_every_prod_hook(self) -> None:
        names = [hook.name for hook in CATALOG]
        self.assertEqual(names, [name for name, _good, _bad in CASES])
        self.assertGreaterEqual(len(names), 30)
        self.assertEqual(len(names), len(set(names)))

    def test_each_hook_passes_a_good_context_and_fails_a_bad_one(self) -> None:
        for name, good, bad in CASES:
            with self.subTest(name=name, side="good"):
                self.assertEqual(run_hook(name, good).status, "pass")
            with self.subTest(name=name, side="bad"):
                self.assertEqual(run_hook(name, bad).status, "fail")

    def test_unknown_hook_fails(self) -> None:
        self.assertEqual(run_hook("not-a-hook", {}).status, "fail")

    def test_merge_stage_stops_when_checks_are_missing(self) -> None:
        results = run_stage("merge", {"rollup": [], "required": ["ci"], "review": "APPROVED"})
        self.assertEqual([item.name for item in results], ["checks-required"])
        self.assertEqual(results[0].status, "fail")

    def test_empty_rollup_is_not_green(self) -> None:
        ok, detail = checks_green([], ("ci",))
        self.assertFalse(ok)
        self.assertIn("no checks", detail)

    def test_cli_hooks_lists_the_catalog(self) -> None:
        from cli import main

        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["hooks"])
        self.assertEqual(code, 0)
        text = buf.getvalue()
        self.assertIn("checks-green", text)
        self.assertIn("rollback-done", text)
