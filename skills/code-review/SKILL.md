---
name: code-review
description: >-
  Review the diff by spawning the code-reviewer agent, not by rereading this
  chat. Use when the user says review this, before merge, before the PR, "a
  second pass", or when /dev-loop has a diff ready for review.
---

# Code review

The authoring chat already believes the change is right. A review that reads that chat repeats the same blind spots. The reviewer sees the diff and the spec, and reports only findings it would bet on.

## When

- After a non-trivial feature or bugfix.
- Before commit or PR when the user wants a check.
- When you are stuck and a second pass would help.

## Do this

1. Scope is `git diff` against the default branch, or named SHAs, unless the user names files.
2. Spawn the **code-reviewer** agent. Give it: what changed, what it should do, and the base and head if you know them. The reviewer is read-only. It does not edit files and it does not commit.
3. Act on critical and major findings. Do not rubber-stamp. A minor style note is not a blocker unless the project rules say it is.

The reviewer covers real bugs, authz, secrets, silent failures (swallowed errors, fake fallbacks), test gaps on new branches, type and invariant holes, and comments in the diff that are wrong. Confidence 80 or better only.

Why a separate agent: this chat watched the code get written, so it will explain away the same hole.
The reviewer has no such memory. That is the point of the spawn.
Pass the spec's expected behavior in the spawn prompt so a missing test is judged against the seam, not against the author's intention.

Read the review in this order: summary, critical, major, minor. Fix critical and major before you claim the review is done. Quote the `path:line` in the commit or the reply so the next reader can find the hunk.

If the reviewer returns no critical or major items, say that, and name the diff command you gave it. An empty review with no diff attached is not a review. Re-spawn with the diff rather than filling the verdict yourself.

## Do not

- Ask the reviewer to re-implement the change.
- Paste secrets into the prompt.
- Treat style nits as blockers unless the project rules say so.

If a finding is a missing durable convention, flag it for `agent-memory`. The reviewer does not write `AGENTS.md` or rules.

## Example

Input: "Review the health endpoint before I open the PR."

Spawn code-reviewer with: base `main`, head `feat/ASE-12-health`, expected behavior `GET /health` returns 200 `{"status":"ok"}` with no auth. Ask it to read `git diff main...HEAD`.

A finding "`health.py:12` returns 200 when the database is down, and no test covers that" is major. Add the failing test and the status you and the user agreed. A finding "rename the local variable" is minor. Do not block the PR on it.
