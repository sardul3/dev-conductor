---
name: dev-loop-review
description: >-
  Staff review for /dev-loop after verify is green and before the pull
  request. Use when the user says review the ticket, write verdict.json, or
  /dev-loop is at the review stage. Spawn code-reviewer on the diff. Do not
  re-run the suite here.
---

# Dev-loop review

Verify already ran. Running it again here burns the budget and mixes a red suite with a design finding. Review the diff. Record a verdict the conductor can read. The conductor re-verifies after a pass that changes code.

## Do this

1. Spawn `code-reviewer` on `git diff` against the default branch. Point it at `verify.log` in the run dir. Do not re-run the full suite in this stage.
2. The reviewer covers real bugs, authz, secrets, silent failures (swallowed errors, fake fallbacks), test gaps on new branches, type and invariant holes, and comment rot in the diff. Confidence 80 or better only.
3. Write `verdict.json` in the run dir (`~/.config/dev-conductor/dev-loop/runs/KEY/`):

```json
{"verdict": "good", "summary": "one sentence", "risks": []}
```

`verdict` is one of: `excellent`, `good`, `good-with-risks`, `needs_improvement`, `blocker`.

`excellent` or `good` ships. Anything else goes back to the writer, up to the retry cap in config. After the cap, still ship, and put the risks in the PR body.

4. Write `SESSION_DONE` and `STAGE_DONE` in the run dir.
5. If the verdict shows a durable convention miss (not a one-off bug), add `metadata[]` and load `agent-memory`. Do not invent an ADR or an always-on rule.

```json
{
  "verdict": "good-with-risks",
  "summary": "Health is correct; the liveness rule was missing from AGENTS.md.",
  "risks": ["liveness must not call the database"],
  "metadata": [
    {
      "target": "agents",
      "text": "Liveness does not call the database. Readiness does.",
      "reason": "review assumed health should ping Postgres"
    }
  ]
}
```

The conductor applies `metadata[]` when `agent_memory.auto_apply` is true (the default) and writes `memory-applied.json`. You can also run `python3 ~/.claude/hooks/dev-loop/cli.py agent-memory --repo REPO --key KEY`. Green for that command is exit 0. `applied` greater than 0 means a file changed. `rejected` greater than 0 means that item was refused (secrets, always-apply, or `durable: false`).

## Do not

- Commit.
- Open the pull request. Ship does that.
- Spawn extra marketplace agents.
- Mark `excellent` to skip a finding you actually believe.

## Example

Input: verify exited 0 with `pr: allowed` for ASE-12, and the diff adds `GET /health`.

Spawn code-reviewer on `git diff main...HEAD`. It reports no defect. Write `verdict.json` with `"verdict": "good"` and a one-sentence summary. Write `STAGE_DONE`. Do not run the unit suite again in this stage.

If the reviewer reports that `/health` pings Postgres, the verdict is `needs_improvement`, not `good`. The writer removes the ping and adds the regression test. You do not edit the production file in the review stage.
