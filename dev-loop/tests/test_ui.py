from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ui  # noqa: E402
from progress import record  # noqa: E402


def _raise(cmd: str) -> tuple[int, str]:
    raise AssertionError(cmd)


def _open(url: str, data: bytes | None = None) -> str:
    last: Exception | None = None
    for _ in range(20):
        try:
            req = urllib.request.Request(url, data=data)
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.read().decode()
        except (urllib.error.URLError, ConnectionError) as exc:
            last = exc
            time.sleep(0.05)
    raise AssertionError(last)


def _post(url: str, fields: dict[str, str]) -> str:
    return _open(url, urllib.parse.urlencode(fields).encode())


def _get(url: str) -> str:
    return _open(url)


def _yaml(armed: bool, logs: str = "") -> str:
    flag = "true" if armed else "false"
    return (
        "mode: prod\n"
        "deploy:\n"
        f"  armed: {flag}\n"
        "  environment: staging\n"
        "  staging_cmd: stage\n"
        "  health_cmd: health\n"
        "  rollback_cmd: rollback\n"
        "  promote_cmd: promote\n"
        "monitor:\n"
        f"  logs_cmd: '{logs}'\n"
    )


class UiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        os.environ["DEVLOOP_HOME"] = str(self.home)
        os.environ["DEV_CONDUCTOR_SECRETS"] = str(self.home / "missing-secrets.env")
        self.runs = self.home / "runs"
        self.runs.mkdir()

    def tearDown(self) -> None:
        os.environ.pop("DEVLOOP_HOME", None)
        os.environ.pop("DEV_CONDUCTOR_SECRETS", None)
        os.environ.pop("DEVLOOP_CONFIG", None)
        self.tmp.cleanup()

    def _config(self, armed: bool, logs: str = "") -> None:
        path = self.home / "config.yaml"
        path.write_text(_yaml(armed, logs), encoding="utf-8")
        os.environ["DEVLOOP_CONFIG"] = str(path)

    def test_given_empty_when_route_then_ask(self) -> None:
        routed = ui.route_decision("  ")
        self.assertEqual(routed["mode"], "ask")
        self.assertEqual(routed["keys"], [])
        self.assertIn("no /dev-loop command", routed["help"])

    def test_given_key_when_route_then_ticket(self) -> None:
        routed = ui.route_decision("ase-12 --repo ~/dev/app")
        self.assertEqual(routed["mode"], "tickets")
        self.assertEqual(routed["keys"], ["ASE-12"])
        self.assertEqual(routed["repo"], "~/dev/app")
        self.assertIn("named ticket", routed["help"])

    def test_given_sentence_when_route_then_product(self) -> None:
        text = "a board that shows which run is in verify"
        routed = ui.route_decision(text)
        self.assertEqual(routed["mode"], "product")
        self.assertEqual(routed["prompt"], text)
        self.assertIn("Do not start a ticket", routed["help"])

    def test_given_status_when_stage_then_factory_name(self) -> None:
        run = self.runs / "ASE-3"
        record(run, "verify", "ok", ticket="ASE-3")
        self.assertEqual(ui.factory_stage(run), "verify")

        shipped = self.runs / "ASE-4"
        record(shipped, "ship", "pr", ticket="ASE-4", note="#8")
        self.assertEqual(ui.factory_stage(shipped), "PR")

        tests = self.runs / "ASE-5"
        record(tests, "test_writer", "ok", ticket="ASE-5")
        self.assertEqual(ui.factory_stage(tests), "tests")

    def test_given_pack_files_when_no_status_then_interview(self) -> None:
        run = self.runs / "product-board"
        run.mkdir()
        (run / "problem.md").write_text("The board is missing.\n", encoding="utf-8")
        (run / "plan.md").write_text("Ship a local page.\n", encoding="utf-8")
        self.assertEqual(ui.factory_stage(run), "interview")

    def test_given_spec_when_plan_then_only_existing_files(self) -> None:
        run = self.runs / "ASE-9"
        run.mkdir()
        (run / "spec.md").write_text("Build the board.\n", encoding="utf-8")
        (run / "plan.md").write_text("One page.\n", encoding="utf-8")
        names = [doc["name"] for doc in ui.plan_docs(run)]
        self.assertEqual(names, ["plan.md", "spec.md"])

    def test_given_secret_in_spec_when_plan_then_redacted(self) -> None:
        run = self.runs / "ASE-8"
        run.mkdir()
        (run / "spec.md").write_text(
            "mail ada@example.com token ghp_abcdefghijklmnopqrstuvwxyz0123\n"
            "ATLASSIAN_API_TOKEN=do-not-leak-this-token\n",
            encoding="utf-8",
        )
        text = ui.plan_docs(run)[0]["text"]
        self.assertNotIn("ada@example.com", text)
        self.assertNotIn("ghp_", text)
        self.assertNotIn("do-not-leak-this-token", text)
        self.assertIn("[redacted]", text)

    def test_given_unarmed_when_ops_then_runner_stays_idle(self) -> None:
        self._config(False)
        calls: list[str] = []

        def runner(cmd: str) -> tuple[int, str]:
            calls.append(cmd)
            return 0, "ok"

        report = ui.ops_report(ui.load_config(), self.runs, runner=runner)
        self.assertEqual(report["deploy"]["state"], "unarmed")
        self.assertFalse(report["deploy"]["called"])
        self.assertFalse(report["monitor"]["called"])
        self.assertEqual(calls, [])

    def test_given_recorded_rollback_when_unarmed_then_shows_file(self) -> None:
        self._config(False)
        run = self.runs / "ASE-1"
        run.mkdir()
        (run / "deploy.json").write_text(
            json.dumps({"action": "rolled-back", "promoted": False, "release_id": "rel-9"}) + "\n",
            encoding="utf-8",
        )
        (run / "monitor.json").write_text(
            json.dumps({"stories": 0, "state": "no logs command"}) + "\n",
            encoding="utf-8",
        )
        report = ui.ops_report(ui.load_config(), self.runs, runner=lambda cmd: (0, "should-not-run"))
        self.assertEqual(report["deploy"]["state"], "rolled-back")
        self.assertEqual(report["deploy"]["release_id"], "rel-9")
        self.assertFalse(report["deploy"]["called"])
        self.assertEqual(report["deploy"]["config"], "unarmed")
        self.assertEqual(report["monitor"]["stories"], 0)
        self.assertFalse(report["monitor"]["called"])

    def test_given_armed_commands_when_ops_then_calls_deploy(self) -> None:
        self._config(True, logs="tail-logs")
        calls: list[str] = []

        def runner(cmd: str) -> tuple[int, str]:
            calls.append(cmd)
            if cmd == "tail-logs":
                return 0, "invite failed status 500"
            return 0, "ok"

        report = ui.ops_report(ui.load_config(), self.runs, runner=runner)
        self.assertTrue(report["deploy"]["called"])
        self.assertEqual(report["deploy"]["state"], "promoted")
        self.assertIn("stage", calls)
        self.assertNotIn("promote", calls[:1])
        self.assertTrue(report["monitor"]["called"])
        self.assertIn("tail-logs", calls)
        self.assertGreaterEqual(report["monitor"]["stories"], 1)
        self.assertFalse(report["monitor"]["filed"])

    def test_given_gh_json_when_landed_then_splits_merged_and_open(self) -> None:
        payload = [
            {
                "number": 2,
                "title": "feat: board (ASE-2)",
                "state": "MERGED",
                "url": "https://github.com/sardul3/dev-conductor/pull/2",
                "mergedAt": "2026-12-01T00:00:00Z",
                "headRefName": "feat/ASE-2-board",
            },
            {
                "number": 9,
                "title": "feat: rails (ASE-9)",
                "state": "OPEN",
                "url": "https://github.com/sardul3/dev-conductor/pull/9",
                "mergedAt": None,
                "headRefName": "feat/ASE-9-rails",
            },
            {
                "number": 4,
                "title": "wip",
                "state": "CLOSED",
                "url": "https://github.com/sardul3/dev-conductor/pull/4",
                "mergedAt": None,
                "headRefName": "feat/ASE-4-wip",
            },
        ]

        def runner(args: list[str]) -> tuple[int, str]:
            self.assertIn("sardul3/dev-conductor", args)
            self.assertIn("pr", args)
            return 0, json.dumps(payload)

        landed = ui.landed("sardul3/dev-conductor", runner)
        self.assertEqual([row["number"] for row in landed["merged"]], [2])
        self.assertEqual([row["number"] for row in landed["open"]], [9])
        self.assertEqual(landed["merged"][0]["keys"], ["ASE-2"])
        self.assertEqual(landed["error"], "")
        tickets = ui.ticket_board(landed)
        self.assertEqual(tickets["merged"], ["ASE-2"])
        self.assertEqual(tickets["open"], ["ASE-9"])
        self.assertNotIn("ASE-4", tickets["merged"])

    def test_given_gh_failure_when_landed_then_error_not_empty_success(self) -> None:
        landed = ui.landed("sardul3/dev-conductor", lambda args: (1, "authentication required"))
        self.assertEqual(landed["merged"], [])
        self.assertEqual(landed["open"], [])
        self.assertIn("authentication", landed["error"])

    def test_given_run_when_page_then_shows_work_landed_and_place(self) -> None:
        self._config(False)
        run = self.runs / "ASE-3"
        record(run, "verify", "ok", ticket="ASE-3")
        (run / "spec.md").write_text("Show the station.\n<script>alert(1)</script>\n", encoding="utf-8")
        (run / "plan.md").write_text("Keep it one page.\n", encoding="utf-8")
        secret = self.home / "secrets.env"
        secret.write_text(
            "ATLASSIAN_API_TOKEN=do-not-leak-this-token\nATLASSIAN_EMAIL=hidden@example.com\n",
            encoding="utf-8",
        )
        os.environ["DEV_CONDUCTOR_SECRETS"] = str(secret)
        app = ui.FactoryApp(
            gh_runner=lambda args: (
                0,
                json.dumps(
                    [
                        {
                            "number": 3,
                            "title": "feat: station (ASE-3)",
                            "state": "OPEN",
                            "url": "https://github.com/sardul3/dev-conductor/pull/3",
                            "mergedAt": None,
                            "headRefName": "feat/ASE-3-station",
                        }
                    ]
                ),
            ),
            shell_runner=lambda cmd: (_raise(cmd)),
            repo_slug="sardul3/dev-conductor",
        )
        page = ui.render_page(app.model(text="ASE-3 --repo ~/dev/app", selected="ASE-3"))
        self.assertIn("working on", page)
        self.assertIn("Where this run is", page)
        self.assertIn("ASE-3", page)
        self.assertIn("verify", page)
        self.assertIn("Show the station.", page)
        self.assertIn("Keep it one page.", page)
        self.assertNotIn("<script>alert", page)
        self.assertIn("Merged", page)
        self.assertIn("Open", page)
        self.assertIn("unarmed", page)
        self.assertIn("mode: tickets", page)
        self.assertNotIn("do-not-leak-this-token", page)
        self.assertNotIn("hidden@example.com", page)
        self.assertNotIn("coming soon", page.lower())
        self.assertNotIn("disabled", page.lower())

    def test_given_server_when_route_and_start_then_decision_and_starter(self) -> None:
        self._config(False)
        started: list[tuple[str, str]] = []

        def starter(key: str, repo: str) -> dict[str, str]:
            started.append((key, repo))
            return {"ok": True, "detail": f"started {key}"}

        app = ui.FactoryApp(
            gh_runner=lambda args: (0, "[]"),
            shell_runner=lambda cmd: (0, "nope"),
            repo_slug="sardul3/dev-conductor",
            starter=starter,
        )
        server = ui.serve_app(app, host="127.0.0.1", port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        base = f"http://127.0.0.1:{port}"
        try:
            html = _post(base + "/route", {"text": "a quieter deploy story"})
            self.assertIn("mode: product", html)
            self.assertIn("a quieter deploy story", html)

            started_html = _post(base + "/start", {"key": "ASE-6", "repo": "/tmp/app"})
            self.assertIn("started ASE-6", started_html)
            self.assertEqual(started, [("ASE-6", "/tmp/app")])

            missing = _get(base + "/run/not-a-run")
            self.assertIn("no run", missing.lower())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_given_token_in_remote_when_slug_then_owner_repo_only(self) -> None:
        remote = "https://x-access-token:ghp_abcdefghijklmnopqrstuvwxyz@github.com/sardul3/dev-conductor.git"
        slug = ui.parse_github_slug(remote)
        self.assertEqual(slug, "sardul3/dev-conductor")
        self.assertNotIn("ghp_", slug)

    def test_given_parser_when_ui_then_localhost_defaults(self) -> None:
        import cli

        ns = cli.build_parser().parse_args(["ui", "--port", "8765"])
        self.assertEqual(ns.port, 8765)
        self.assertEqual(ns.host, "127.0.0.1")
        self.assertTrue(callable(ns.func))


if __name__ == "__main__":
    unittest.main()
