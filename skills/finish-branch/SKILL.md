---
name: finish-branch
description: >-
  Finish a branch after tests pass: merge locally, open a pull request, or
  leave the branch with the exact commands. Use when the user says finish
  the branch, merge this, open the PR, or "tests are green, what now".
  Do not push or merge until they pick an option.
---

# Finish a development branch

Guessing the remote, the default branch, or whether `gh` is logged in is how a finish lands on `main` or opens a PR from a dirty tree. Read the facts from the script, then offer choices. Execute one choice only after they pick it.

## 1. Verify

Run the project's test or build command in this turn (`verify-before-done`). Stop if it is red. A finish on a red tree ships the failure.

## 2. Read the branch facts

From this skill's directory:

```bash
python3 scripts/branch_status.py [REPO]
```

After install, the same file is `~/.claude/skills/finish-branch/scripts/branch_status.py` or `~/.cursor/skills/finish-branch/scripts/branch_status.py`.

The script prints JSON and does not merge, push, or delete.

Green is exit 0 and a JSON object. `"is_git": false` means the path is not a repository. Stop. Do not invent a remote.

`"dirty": true` means tracked or untracked changes are uncommitted. Stop. Show that the tree is dirty. Do not merge and do not open a PR until they commit or discard.

`"on_default": true` means the branch is `main` or `master`. Do not merge it into itself. Do not commit to it from this skill.

`"options"` lists what you may offer:

| Option | When it appears | What it means |
| --- | --- | --- |
| `push-pr` | Clean feature branch, GitHub remote, `gh` authenticated | Push and `gh pr create` |
| `merge-local` | Clean feature branch, not on the default branch | Merge into the default branch locally |
| `leave` | Always | Print the commands and do nothing |

## 3. Offer, then execute

Ask which option they want. Do not push or open a PR unless they asked.

- **merge-local.** Check out the default branch, merge the feature branch, run the tests again. Never force-push `main` or `master`. Never skip hooks unless they asked.
- **push-pr.** `git push -u origin <branch>` then `gh pr create`. Title and body from the change. Never force-push.
- **leave.** Print the exact commands. Do not run them.

Cleanup (delete the local branch) only if they ask after a merge.

If this is a prompt-enrich work session, keep the recap short.

## Example

Input: "Tests passed. Finish the branch."

`branch_status.py` prints `"branch": "feat/ase-12"`, `"on_default": false`, `"dirty": true`, `"options": ["leave"]`. Tell them the tree is dirty and that the only honest option is to leave it. Do not push.

After they commit and the script prints `"options": ["push-pr", "merge-local", "leave"]`, ask which one. On `push-pr`, push that branch and run `gh pr create`.
