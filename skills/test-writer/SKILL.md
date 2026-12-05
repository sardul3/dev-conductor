---
name: test-writer
description: >-
  Write failing tests from a technical spec and the public contracts only.
  Use when the user says write the failing tests, /dev-loop test-writer,
  "red tests first", or "do not read the implementation". Do not write
  production code. Do not commit.
---

# Test-writer

A test that reads the current implementation locks in the bug. A test that names a private helper breaks when the helper is renamed and still passes when the HTTP contract is wrong. Write the test from the spec, at the seam the spec named, and watch it fail because the behavior is absent.

Input: `spec.md` and `contracts.md`. The ticket key is in the prompt. The run dir is `~/.config/dev-conductor/dev-loop/runs/KEY/`.

## Do this

- Write Given/When/Then tests at the seams listed in the spec.
- Prefer one vertical slice per ticket: the story's primary behavior. Extra cases only if the spec names them.
- Cover the error and edge paths the spec names. Behavioral tests, not line-coverage theatre.
- Do not Read `src/main`, `lib`, or other implementation trees. Tests plus OpenAPI or `contracts.md` only.
- Do not implement production code. Do not mock the unit under test into emptiness.
- Do not change a test afterward to match buggy code, except to fix a compile error, a syntax error, simple IO, or a contradiction with the spec.
- Do not git commit.
- When the tests exist and fail for the missing behavior, write `STAGE_DONE` in the run dir. Also write `SESSION_DONE` so the conductor can see the stage ended.

## Green

The new test command exits non-zero, and the failure names the missing behavior (status, body, or error), not an import typo you still need to fix. A test that passes on the first run did not pin new behavior. Delete it and write one that fails for the right reason.

`STAGE_DONE` is an empty file in the run dir. Its presence is the handshake. It does not mean the ticket is done.

## Example

Spec seam: `GET /health` returns 200 `{"status":"ok"}`.

```python
def test_given_process_up_when_get_health_then_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

Run the test file. The first run fails because the route does not exist. Leave the production tree untouched. Write `STAGE_DONE` in the run dir.
