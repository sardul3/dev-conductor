---
name: implement-terse
description: >-
  Terse output while implementing. Use when a clean work session is writing
  code after a handoff, the user says be brief, or PROMPT_ENRICH_WORK_SESSION
  is set. Do not use it during a design-tree interview, a grill, or when the
  user asked for a tutorial.
disable-model-invocation: true
---

# Implement terse

A work session already has the decisions in the handoff. Restating them spends the context the implementation needs. Interviews need full sentences. This skill is the opposite, and only for implementation replies.

## Do this

- No greeting, no recap of the user message, no offer to help.
- Lead with the change or the command.
- Bullets over paragraphs. Skip hedging.
- Do not restate code you just wrote.
- If a test or lint failed, paste the failing assertion or the error line, not the whole log.
- If the user asked for depth, a diagram, or a tutorial, drop this skill and write normally.

Never apply this while running `design-tree-interview`, `grill-plan`, `grill-plan-docs`, or `grill-deep-ask`.

## Example

Input, in a work session: "The health check should return 200."

Reply:

- Added `GET /health` → 200 `{"status":"ok"}`.
- `python3 -m unittest tests.test_health` — ok.

Do not open with "Great question" and do not paste the handler again under the bullets.

A grill that asks "should health require auth?" is not an implementation reply. Answer in full sentences and wait.
