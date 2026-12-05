---
name: pr-comment-fixer
description: >-
  Address GitHub pull request review comments on the feature branch. Use when
  the user says address the PR comments, respond to review, checks failed, or
  when the /dev-loop poller launches a fixer. Use gh. Do not use GitHub MCP.
---

# PR comment fixer

A review comment is either a small correction or a design change. Treating a design change as a rename skips the decision. Treating a typo as a design review stalls the pull request. Classify first, then change the branch the PR already tracks.

Input: `pr-comments.md` in the run dir (`~/.config/dev-conductor/dev-loop/runs/KEY/`).

## Do this

1. Read the comments. Classify each one.
   - **Simple:** rename, import, typo, or an obvious test.
   - **Needs reasoning:** design, API shape, or security.
   Ignore a comment that only restates the code. If a comment is factually wrong about the diff, say so in the `gh pr comment` note and do not change the code to match the mistake.
2. Simple, and the behavior changes: write a failing test first (`tdd`), then the code. Do not weaken a test except for a compile error, a syntax error, simple IO, or a contradiction with the spec.
3. Needs reasoning: decide in this session, then implement. Do not bounce a nit to another agent.
4. Stay on the feature branch. Conventional commit (`feat` or `fix`, plus the Jira key). Never commit to `main` or `master`. Never force-push. Never rewrite pushed history.
5. `gh pr comment N --body "..."` with a short note of what changed. Re-request review with `gh pr edit` or `gh api` as the repo already does. Do not use GitHub MCP or Jira MCP.
6. Write `STAGE_DONE` in the run dir when the comments you accepted are on the branch and the note is posted.

If a review comment corrects a durable agent convention (handshake, isolation, secrets, stack law), load `agent-memory` and update one relevant file before `STAGE_DONE`. Skip a one-ticket nit.

## Green

`git status` is clean on the feature branch, `git log -1` is not `main` or `master`, and `gh pr view N --json reviews,comments` shows your note. `STAGE_DONE` exists in the run dir. The tests you added fail before the fix and pass after it.

## Example

Input: `pr-comments.md` says "health returns `OK` text; the spec says JSON `status: ok`."

That changes behavior. Add a failing test that expects `{"status":"ok"}`. Watch it fail on the current text body. Change the handler. Watch the test pass. Commit on `feat/ASE-12-health`. `gh pr comment 14 --body "Health now returns the JSON body from the spec."` Write `STAGE_DONE`.

A comment that says "nit: rename `h` to `response`" is simple and does not need a new behavior test if the rename does not change the response.
