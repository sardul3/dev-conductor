from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.request import Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import load_config
from product_guide import PackError, file_pack


PRD = """# Invite teammates

## Problem
Owners share passwords today.

## Users
Account owners.

## Non-users
People who only read public pages.

## Outcome
An owner can give a teammate access without sending a password.

## Success
A new teammate gets in without the owner's password.

## Now
Invite and remove one teammate.

## Next
Several teams on one account.

## Never
Selling extra seats.

## Risks
An owner may invite the wrong person.

## Assumptions
The owner already has an account.
"""

STORIES = """# Stories

## 1. Invite a teammate

Priority: must
Deadline: 2026-12-01
Outcome: An owner can give a teammate access without sending a password.
Acceptance:
- The owner names the teammate and the teammate can get in.
- The owner can take that access away.
Out of scope:
- Billing for extra seats.

## 2. Remove a teammate

Priority: should
Deadline: none
Outcome: An owner can see who has access and take it away.
Acceptance:
- The owner sees the people who can get in.
Out of scope:
- Removing the owner.

## 3. Leave a note

Priority: later
Deadline: none
Outcome: An owner can tell the teammate why they were invited.
Acceptance:
- The teammate sees a short note from the owner.
Out of scope:
- A long message thread.
"""


def _write_pack(root: Path, *, approved: str = "Ada", prd: str = PRD, stories: str = STORIES) -> None:
    (root / "problem.md").write_text(
        "Owners share a password. They asked for a way to let a teammate in.\n",
        encoding="utf-8",
    )
    (root / "prd.md").write_text(prd, encoding="utf-8")
    (root / "plan.md").write_text(
        "First slice is inviting one teammate. Later slices follow that.\n",
        encoding="utf-8",
    )
    (root / "decisions.md").write_text(
        "Deadline stays on the first slice. Recommendation was the same.\n",
        encoding="utf-8",
    )
    (root / "stories.md").write_text(stories, encoding="utf-8")
    if approved is not None:
        (root / "PRODUCT_APPROVED").write_text(approved, encoding="utf-8")


class FakeResp:
    def __init__(self, payload: dict) -> None:
        self._payload = json.dumps(payload).encode()

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> FakeResp:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _file(root: Path, urlopen):
    return file_pack(
        root,
        project="LAB",
        epic_type="Epic",
        story_type="Story",
        label="product-guide",
        base="https://ex.atlassian.net",
        email="a@b.com",
        token="tok",
        urlopen=urlopen,
    )


class ProductGuideTests(unittest.TestCase):
    def test_given_blank_approval_when_file_then_creates_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_pack(root, approved="  \n")
            calls: list[Request] = []

            def urlopen(req: Request, timeout: int = 0) -> FakeResp:
                calls.append(req)
                return FakeResp({"key": "LAB-1"})

            with self.assertRaises(PackError):
                _file(root, urlopen)
            self.assertEqual(calls, [])
            self.assertFalse((root / "jira.json").is_file())

    def test_given_missing_prd_heading_when_file_then_creates_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_pack(root, prd=PRD.replace("## Risks\nAn owner may invite the wrong person.\n\n", ""))
            calls: list[Request] = []

            def urlopen(req: Request, timeout: int = 0) -> FakeResp:
                calls.append(req)
                return FakeResp({"key": "LAB-1"})

            with self.assertRaises(PackError):
                _file(root, urlopen)
            self.assertEqual(calls, [])

    def test_given_code_fence_when_file_then_creates_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_pack(root)
            (root / "problem.md").write_text("See ```this``` later.\n", encoding="utf-8")
            calls: list[Request] = []

            def urlopen(req: Request, timeout: int = 0) -> FakeResp:
                calls.append(req)
                return FakeResp({"key": "LAB-1"})

            with self.assertRaises(PackError):
                _file(root, urlopen)
            self.assertEqual(calls, [])

    def test_given_source_path_when_file_then_creates_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_pack(root)
            (root / "decisions.md").write_text("Look at src/App.tsx for the flow.\n", encoding="utf-8")
            calls: list[Request] = []

            def urlopen(req: Request, timeout: int = 0) -> FakeResp:
                calls.append(req)
                return FakeResp({"key": "LAB-1"})

            with self.assertRaises(PackError):
                _file(root, urlopen)
            self.assertEqual(calls, [])

    def test_given_architecture_heading_when_file_then_creates_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_pack(root)
            (root / "plan.md").write_text("## Architecture\nA quiet note.\n", encoding="utf-8")
            calls: list[Request] = []

            def urlopen(req: Request, timeout: int = 0) -> FakeResp:
                calls.append(req)
                return FakeResp({"key": "LAB-1"})

            with self.assertRaises(PackError):
                _file(root, urlopen)
            self.assertEqual(calls, [])

    def test_given_valid_pack_when_file_then_epic_then_stories_in_order(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_pack(root)
            calls: list[Request] = []
            keys = ["LAB-10", "LAB-11", "LAB-12", "LAB-13"]

            def urlopen(req: Request, timeout: int = 0) -> FakeResp:
                calls.append(req)
                return FakeResp({"key": keys[len(calls) - 1]})

            result = _file(root, urlopen)
            self.assertEqual(len(calls), 4)
            bodies = [json.loads(req.data.decode()) for req in calls]
            self.assertEqual(bodies[0]["fields"]["issuetype"]["name"], "Epic")
            self.assertEqual(bodies[0]["fields"]["summary"], "Invite teammates")
            self.assertNotIn("parent", bodies[0]["fields"])
            self.assertEqual(bodies[0]["fields"]["project"]["key"], "LAB")
            self.assertEqual(bodies[0]["fields"]["labels"], ["product-guide"])
            self.assertEqual([b["fields"]["summary"] for b in bodies[1:]], [
                "1. Invite a teammate",
                "2. Remove a teammate",
                "3. Leave a note",
            ])
            for body in bodies[1:]:
                self.assertEqual(body["fields"]["parent"]["key"], "LAB-10")
                self.assertEqual(body["fields"]["issuetype"]["name"], "Story")
            self.assertEqual(result["epic"], "LAB-10")
            saved = json.loads((root / "jira.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["epic"], "LAB-10")
            self.assertEqual([row["key"] for row in saved["stories"]], ["LAB-11", "LAB-12", "LAB-13"])
            self.assertEqual([row["rank"] for row in saved["stories"]], [1, 2, 3])

    def test_given_second_story_fails_when_file_then_stops_before_third(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_pack(root)
            calls: list[Request] = []

            def urlopen(req: Request, timeout: int = 0) -> FakeResp:
                calls.append(req)
                if len(calls) == 1:
                    return FakeResp({"key": "LAB-1"})
                if len(calls) == 2:
                    return FakeResp({"key": "LAB-2"})
                raise RuntimeError("jira down")

            with self.assertRaises(PackError) as caught:
                _file(root, urlopen)
            self.assertIn("LAB-1", str(caught.exception))
            self.assertEqual(len(calls), 3)
            saved = json.loads((root / "jira.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["epic"], "LAB-1")
            self.assertEqual([row["key"] for row in saved["stories"]], ["LAB-2"])

    def test_given_rank_gap_when_file_then_creates_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gapped = STORIES.replace("## 2. Remove a teammate", "## 3. Remove a teammate")
            _write_pack(root, stories=gapped)
            calls: list[Request] = []

            def urlopen(req: Request, timeout: int = 0) -> FakeResp:
                calls.append(req)
                return FakeResp({"key": "LAB-1"})

            with self.assertRaises(PackError):
                _file(root, urlopen)
            self.assertEqual(calls, [])

    def test_given_product_block_when_load_then_issue_types(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config.yaml"
            path.write_text(
                "product:\n  epic_type: Initiative\n  story_type: Feature\n  label: guided\n",
                encoding="utf-8",
            )
            cfg = load_config(path)
            self.assertEqual(cfg.product.epic_type, "Initiative")
            self.assertEqual(cfg.product.story_type, "Feature")
            self.assertEqual(cfg.product.label, "guided")

    def test_given_no_product_block_when_load_then_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config.yaml"
            path.write_text("mode: prod\n", encoding="utf-8")
            cfg = load_config(path)
            self.assertEqual(cfg.product.epic_type, "Epic")
            self.assertEqual(cfg.product.story_type, "Story")
            self.assertEqual(cfg.product.label, "product-guide")
