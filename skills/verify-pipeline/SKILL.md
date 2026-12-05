---
name: verify-pipeline
description: >-
  Run the pre-production gates before a pull request. Use when the user says
  verify the ticket, before commit, before gh pr, "is this safe to ship",
  or when /dev-loop reaches verify. Green is exit 0 and pr_allowed true.
---

# Verify pipeline

The conductor runs this before a pull request. A failed gate stops the run. The fixer may not edit the tests that define the bug, lower a coverage or mutation floor, or edit files outside the ticket. Smell auto-fix is capped (`verification.fix_cap`) and only touches files this ticket changed.

## Command

Installed:

```bash
python3 ~/.claude/hooks/dev-loop/cli.py verify --repo PATH
```

From a checkout of this repo:

```bash
python3 dev-loop/cli.py verify --repo PATH
```

Add `--key KEY` when a run dir exists so the spec, the risk class, and `HUMAN_APPROVED` are read from `~/.config/dev-conductor/dev-loop/runs/KEY/`.

Risk class is `verification.risk_class`, or the contents of `risk-class` in the run dir, unless a protected path (auth, payment, migration, privacy) escalates the ticket to sensitive.

| Class | Gates |
| --- | --- |
| safe | Static, unit, diff coverage. No docker, browser, or diagrams. |
| normal | Static through boot, diff coverage, mutation on the diff (floor 75% killed), new CVEs, artifact bundle. |
| sensitive | All of that, property and fuzz by default, and a named person in `HUMAN_APPROVED`. No auto-fix. |

Static runs in parallel: API doc diff, contract tests, lint, banned comments, architecture, antipatterns. A comment needs `lint:allow-comment:` plus a reason.

Tests stop at the first red suite: unit, component, integration, functional, acceptance, regression, then property and fuzz on the changed module when those tests exist. Coverage is the diff, not the whole tree. Mutation starts at 75% killed.

Boot runs only if the repo starts. Smoke is that health check. Browser runs only when the diff touches UI.

Snyk, or `verification.commands.security`, fails new CVEs in the diff or in a dependency this ticket added. Baseline ids in `.devloop/cve-baseline.json` are recorded, not failed again.

Threat model and pen test are headings in `spec.md` for sensitive work, not a scanner.

## Green

The process exits 0, the brief line `pr: allowed` is present, `exit: 0` is present, and `runs/KEY/verify-result.json` has `"pr_allowed": true` and `"waiting_human": false`. The `reason` is `gates passed`, or `named human <name>` for a sensitive ticket that has a name.

```
bin: cli.py
description: verify normal: gates passed
pr: allowed
exit: 0
count: 4
checks[4]{stage,name,status,detail}:
  A,lint,pass,ok
```

`verify-result.json`:

```json
{
  "risk": "normal",
  "exit_code": 0,
  "pr_allowed": true,
  "waiting_human": false,
  "reason": "gates passed"
}
```

Not green:

- Exit 1, `pr: blocked`, or `"pr_allowed": false`. Read the failing `checks[].detail`. The reason is the first red gate, such as `static gate failed`.
- Exit 3, `waiting_human: true`, reason `waiting for named human`. Sensitive work has no name in `HUMAN_APPROVED`. Do not open the PR. Ask a named person to write that file.

The bundle is `verify-bundle/` in the run dir (logs, coverage, mutation, health, and diagrams when the diff is not safe or tiny). Open the PR only when `pr_allowed` is true, and link the bundle from the body.

Deploy, release, and post-release checks (canary, soak, chaos, RUM) are not this command. They stay after merge.

## Borrowed checks, encoded here

- API doc diff and contract tests when those commands are configured.
- Architecture check when a command is set.
- New CVE versus the baseline. Report it. Do not rewrite the repo to hide it.
- Health check with boot, only if the repo starts.
- Sensitive work stops for a named person. Do not deploy from the ticket.

## Example

Input: "Verify ~/dev/orders before the PR for ASE-12."

Run `python3 dev-loop/cli.py verify --repo ~/dev/orders --key ASE-12`. The brief says `pr: allowed` and `exit: 0`. Open `verify-result.json` and confirm `"pr_allowed": true`. Then the PR may be opened, with a link to `verify-bundle/`.

If the brief says `pr: blocked` and a check detail says `pit killed 40% (min 75%)`, the PR stays closed. Add tests that kill the surviving mutants on the diff, or the floor stays red. Do not lower the floor.
