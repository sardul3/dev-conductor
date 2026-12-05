---
name: verify-before-done
description: >-
  Prove a claim with a command from this turn before calling work done, fixed,
  or passing, and before a commit or a pull request. Use when the user says
  are we done, did the tests pass, ship it, or mark it complete.
---

# Verify before done

A claim without fresh output is a guess. The previous run, a feeling that it should work, and a linter report are not proof of the test suite. Run the command in this turn, read the output, then say what the output said.

**Iron law:** no success claim without fresh evidence from this turn.

| Claim | Proof | Green |
| --- | --- | --- |
| Tests pass | The project's test command, this turn | Exit 0 and 0 failures |
| Bug fixed | The original failing case, this turn | That case passes |
| Build works | The build command, this turn | Exit 0 |
| Lint clean | The linter, this turn | 0 errors |
| Pre-production gates | `python3 dev-loop/cli.py verify --repo PATH` | Exit 0 and `pr: allowed` in the brief output. See `verify-pipeline`. |

Not proof: a previous run, "should work", another agent said success, a linter standing in for tests.

State the command, run it, read the output, then claim. If it failed, say it failed and quote the failing line.

## Example

Input: "Is the health check done?"

Run `python3 -m unittest tests.test_health -v` in this turn. The output ends with `OK` and the process exits 0. Then say the health test passed, and name the command.

If the output shows `AssertionError: 404 != 200`, say the health check is not done. Do not say it should pass after a restart you did not run.
