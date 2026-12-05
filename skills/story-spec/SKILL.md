---
name: story-spec
description: >-
  Turn a Jira story into a technical spec by grilling seams, acceptance, and
  non-goals. Use when the user says write the spec, /dev-loop is in the spec
  stage, "grill this ticket", or "don't implement yet". Do not write
  application code. Do not open a pull request.
---

# Story spec

The spec is the contract the tests will pin. Designing internals here produces tests that break on a refactor and a review that argues about file layout. Lock the public seams and the cases. Leave the implementation to the writer.

## Do this

1. Read the Jira markdown in the prompt or `issue.md` in the run dir (`~/.config/dev-conductor/dev-loop/runs/KEY/`).
2. Load the repo index. Run `python3 ~/.claude/hooks/dev-loop/cli.py memory --repo PATH`. Green is exit 0 and `state: fresh`, `rebuilt`, or `regenerated`. Read `INDEX.md` and `contracts.md`. Do not Explore when that command exited 0.
3. Interview with the design-tree rounds: ask every unblocked question in one round, recommend an answer, wait. Facts come from the index and the issue. Decisions come from the user.
4. Lock seams (the public APIs the tests will call), acceptance cases, non-goals, and the data shape. Do not design private helpers.
5. Write `spec.md` in the run dir with: summary, seams, Given/When/Then cases, non-goals.
6. Ask the user to approve the spec. On yes, record it. Do not write the handshake files by hand.

```bash
python3 ~/.claude/hooks/dev-loop/cli.py approve KEY --by "Their Name"
```

From a checkout: `python3 dev-loop/cli.py approve KEY --by "Their Name"`.

Green is exit 0 and `spec_approved: true`. The command writes `SPEC_APPROVED`, `APPROVED`, `SESSION_DONE`, and `STAGE_DONE`. `SPEC_APPROVED` means the spec was accepted, not that the ticket is done.

Exit 2 with `ARCH_APPROVED missing` means `arch_studio.json` has `require_review: true`. Run `dev-loop arch approve KEY` first (green is `arch_approved: true`), then `approve` again.

If `lavish.json` in the run dir has `"enabled": true` and the issue is UI or UX, load `lavish-ui`. Keep the acceptance criteria in this `spec.md`. Do not replace the ticket with HTML.

If the grill exposes a missing durable convention, note it for the writer. Do not invent `AGENTS.md` or rules during spec. After review, `agent-memory` owns that write.

## Do not

- Write application code.
- Open a pull request.
- Treat a yes on the spec as a yes on the ticket.
- Call `approve` before `spec.md` has content. Empty `spec.md` exits 2.

## Example

Input: issue ASE-12, "GET /health returns ok for the load balancer."

Seam: `GET /health`. Case: Given the process is up, when a client calls `GET /health`, then the status is 200 and the body is `{"status":"ok"}`. Non-goal: authentication on that route.

`spec.md` holds those three and nothing about the function name. After the user says yes, `dev-loop approve ASE-12 --by "Sagar"` prints `spec_approved: true`.
