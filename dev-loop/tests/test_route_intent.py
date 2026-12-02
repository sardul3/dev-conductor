from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from route_intent import route_intent  # noqa: E402


class RouteIntentTests(unittest.TestCase):
    def test_given_empty_when_route_then_ask(self) -> None:
        routed = route_intent("  ")
        self.assertEqual(routed["mode"], "ask")
        self.assertEqual(routed["keys"], [])
        self.assertEqual(routed["prompt"], "")

    def test_given_repo_flag_only_when_route_then_ask(self) -> None:
        routed = route_intent("--repo ~/dev/app")
        self.assertEqual(routed["mode"], "ask")
        self.assertEqual(routed["repo"], "~/dev/app")

    def test_given_one_key_when_route_then_ticket(self) -> None:
        routed = route_intent("lcn-2 --repo ~/dev/app")
        self.assertEqual(routed["mode"], "tickets")
        self.assertEqual(routed["keys"], ["LCN-2"])
        self.assertEqual(routed["repo"], "~/dev/app")

    def test_given_two_keys_when_route_then_both(self) -> None:
        routed = route_intent("ASE-1 JOB-2")
        self.assertEqual(routed["mode"], "tickets")
        self.assertEqual(routed["keys"], ["ASE-1", "JOB-2"])

    def test_given_product_sentence_when_route_then_interview(self) -> None:
        text = "a platform where they can create job postings with ease"
        routed = route_intent(text)
        self.assertEqual(routed["mode"], "product")
        self.assertEqual(routed["prompt"], text)
        self.assertEqual(routed["keys"], [])

    def test_given_sentence_with_a_key_when_route_then_product(self) -> None:
        routed = route_intent("the ASE-9 story is the wrong problem")
        self.assertEqual(routed["mode"], "product")
        self.assertIn("ASE-9", routed["prompt"])

    def test_given_cli_route_when_empty_then_help_says_chat_not_shell(self) -> None:
        from io import StringIO
        from contextlib import redirect_stdout

        import cli

        buf = StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["route"])
        self.assertEqual(rc, 0)
        text = buf.getvalue()
        self.assertIn("mode: ask", text)
        self.assertIn("no /dev-loop command", text)

    def test_given_cli_route_when_key_then_brief_says_tickets(self) -> None:
        from io import StringIO
        from contextlib import redirect_stdout

        import cli

        buf = StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["route", "JOB-4"])
        self.assertEqual(rc, 0)
        self.assertIn("mode: tickets", buf.getvalue())
        self.assertIn("keys: JOB-4", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
