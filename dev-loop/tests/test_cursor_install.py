from __future__ import annotations

import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class CursorInstallTests(unittest.TestCase):
    def test_given_install_when_home_is_fresh_then_every_skill_and_command_land(self) -> None:
        home = Path(self.id().replace(".", "-"))
        # keep the fixture under /tmp so it is not inside the repo
        home = Path("/tmp") / home.name
        if home.exists():
            subprocess.check_call(["rm", "-rf", str(home)])
        env = os.environ.copy()
        env["HOME"] = str(home)
        subprocess.check_call(["bash", str(ROOT / "cursor/dev-loop/install.sh")], env=env, cwd=ROOT)
        skills = home / ".cursor/skills"
        expected = sorted(
            path.name
            for path in (ROOT / "skills").iterdir()
            if path.is_dir() and (path / "SKILL.md").is_file()
        )
        installed = sorted(path.name for path in skills.iterdir() if path.is_dir())
        self.assertEqual(installed, expected)
        command = (home / ".cursor/commands/dev-loop.md").read_text(encoding="utf-8")
        self.assertIn("cli.py route", command)
        skill = (skills / "dev-loop/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("~/.claude/hooks/dev-loop/cli.py route", skill)
        self.assertTrue((home / ".local/bin/dev-loop").is_file())
        self.assertFalse((skills / "README.md").exists())
