#!/usr/bin/env python3
"""Print git and GitHub facts for finishing a branch. Does not merge, push, or delete."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def _git(repo: Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=False,
        capture_output=True,
        text=True,
    )
    return proc.returncode, (proc.stdout or "").strip()


def _default_branch(repo: Path) -> str:
    for name in ("main", "master"):
        code, _ = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}")
        if code == 0:
            return name
    code, name = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    return name if code == 0 else ""


def _gh() -> tuple[bool, bool]:
    if shutil.which("gh") is None:
        return False, False
    env = os.environ.copy()
    env["GH_PROMPT_DISABLED"] = "1"
    try:
        proc = subprocess.run(
            ["gh", "auth", "status"],
            check=False,
            capture_output=True,
            text=True,
            timeout=8,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired):
        return True, False
    return True, proc.returncode == 0


def status(repo: Path) -> dict:
    path = repo.expanduser().resolve()
    gh_installed, gh_authenticated = _gh()
    base = {
        "path": str(path),
        "is_git": False,
        "branch": "",
        "default_branch": "",
        "on_default": False,
        "dirty": False,
        "remote_url": "",
        "has_github_remote": False,
        "gh_installed": gh_installed,
        "gh_authenticated": gh_authenticated,
        "options": ["leave"],
    }
    code, _ = _git(path, "rev-parse", "--is-inside-work-tree")
    if code != 0:
        return base
    branch_code, branch = _git(path, "rev-parse", "--abbrev-ref", "HEAD")
    default = _default_branch(path)
    dirty_code, porcelain = _git(path, "status", "--porcelain")
    remote_code, remote = _git(path, "remote", "get-url", "origin")
    remote_url = remote if remote_code == 0 else ""
    on_default = bool(branch) and branch == default
    dirty = dirty_code == 0 and bool(porcelain)
    has_github = "github.com" in remote_url.lower()
    options = ["leave"]
    clean_feature = branch_code == 0 and not on_default and not dirty and branch != "HEAD"
    if clean_feature:
        options.insert(0, "merge-local")
    if clean_feature and has_github and gh_authenticated:
        options.insert(0, "push-pr")
    return {
        "path": str(path),
        "is_git": True,
        "branch": branch if branch_code == 0 else "",
        "default_branch": default,
        "on_default": on_default,
        "dirty": dirty,
        "remote_url": remote_url,
        "has_github_remote": has_github,
        "gh_installed": gh_installed,
        "gh_authenticated": gh_authenticated,
        "options": options,
    }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) > 1:
        print("usage: branch_status.py [REPO]", file=sys.stderr)
        return 2
    repo = Path(args[0]) if args else Path.cwd()
    if not repo.expanduser().exists():
        print(f"path does not exist: {repo}", file=sys.stderr)
        return 2
    json.dump(status(repo), sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
