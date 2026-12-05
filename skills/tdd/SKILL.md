---
name: tdd
description: >-
  Test first, watch the test fail, then implement the smallest change that
  passes. Use when the user says implement, fix this bug, add this behavior,
  TDD, red-green, or "write the code" after a spec exists. Use it before any
  production edit for non-trivial logic.
---

# TDD

Production code written before a failing test has nothing to prove it was necessary, and the test you write afterward tends to match whatever the code already does, including the bug. One vertical slice (one test, enough code, the next test) keeps the seam honest. Writing the whole suite and then the implementation is a horizontal slice: the tests drift from the behavior before anything runs.

**Iron law:** no production code without a failing test first, for non-trivial logic.

Tests verify behavior at public seams, not internals.

## Cycle

1. **Red.** One test that states the behavior through a public API. Run it. Confirm it fails because the behavior is missing, not because the test does not compile.
2. **Green.** The smallest change that passes. Do not reshape the test to match leftover production code.
3. **Refactor.** Stay green. Extract duplication only after green.

## Rules

- Name tests Given/When/Then.
- Test at the seams in the spec (HTTP handler, service port). Never private helpers.
- Do not skip the red run.
- If you implemented first, delete the production change and start from the test, unless the user forbids deleting it.
- Work sessions: `implement-terse`. Grill sessions: do not implement.

## Example

Spec: `GET /health` returns 200 and `{"status":"ok"}`.

Red: the test in `test-writer` fails with 404. That is the right failure.

Green: add the route and nothing else. Re-run the same command. Exit 0, and that test passes.

Refactor only if a second endpoint duplicated the response helper. Re-run. Still exit 0.

A private `build_payload()` test is the wrong seam. Delete it.
