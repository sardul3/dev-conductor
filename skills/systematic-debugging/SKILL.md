---
name: systematic-debugging
description: >-
  Find the root cause before changing code. Use when the user says this test
  failed, it works on my machine, the bug is back, unexpected behavior, or
  "just patch it". Use it before proposing a fix.
---

# Systematic debugging

A patch that hides the symptom ships the next failure with a different message. Finish the investigation before editing production code.

**Iron law:** no fix until the root-cause phase is done.

## Phase 1 — root cause

1. Read the full error: status, stack, line, stderr. Not the first line only.
2. Reproduce it, or gather enough evidence if it is intermittent (timestamps, inputs, how often).
3. Check what changed: the diff, the last green run, the environment.
4. Form one hypothesis. Add a log or a failing test that would prove that hypothesis and disprove the neighbor hypothesis.

## Phase 2 — pattern

Decide whether this is a known class: nil, race, wrong working directory, stale config, timeout. Reuse that class's fix. Do not copy an unrelated fix because the error text looks similar.

## Phase 3 — fix

The smallest change that addresses the cause. Add or keep a regression test that failed before the fix.

## Phase 4 — prove

Run the command that failed. Show the output. Then check one nearby path that should still work.

If four attempts fail, stop and report: what you observed, what you ruled out, and the next probe. Do not attempt a fifth speculative patch.

## Example

Input: `GET /health` returns 500 and the log says `connection refused 127.0.0.1:5432`.

Phase 1: the stack is the database client inside the health handler. It reproduces on every call. The diff from yesterday added a database ping to `/health`. Hypothesis: health now requires Postgres, and Postgres is not running in this environment.

Phase 2: this is a wrong dependency in a liveness check, not a random 500.

Phase 3: the regression test calls `/health` with the database client closed and expects 200, because the load balancer only needs the process. Watch it fail with 500. Remove the ping from the liveness route.

Phase 4: the test exits 0. A nearby `GET /ready`, if the spec has one, still returns 503 when the database is closed. That is the readiness check, and it should stay red.
