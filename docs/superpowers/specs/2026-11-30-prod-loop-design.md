# Production loop

Date: 2026-11-30
Status: implemented. Deploy, monitor, and synthetic personas run configured local commands. They do not call a cloud provider.
Repo: `dev-conductor`

## Goal

Close the loop after a pull request. A green merge is allowed only when every required check for the risk class passed. Staging deploy, production promote, rollback, live monitoring, and synthetic personas come after that gate. This change hosts the hook catalog and makes the green check real. It does not deploy, scrape logs, or start personas.

## Loop

1. Product guide writes the pack and files one epic plus ordered child stories.
2. `/dev-loop` builds one child and opens a pull request.
3. The poller merges only when the required checks are green and `poller.auto_merge` is on.
4. A later slice deploys that merge to staging, then promotes or rolls back.
5. A later slice reads logs and metrics, and synthetic personas walk the live staging tenant. New signals become Jira stories. They do not push code.

Risk class:

- Safe and normal merge when the required automated checks are green. No extra human approval.
- Sensitive merge waits until a named person is recorded. That name is a required check, not a GitHub status.
- Sensitive production promote waits for a named person. Safe and normal promote when staging is healthy and rollback is armed. Promote is a later slice.

An empty GitHub check list is not green. A missing required check is not green. A blocker review is red and goes back to fix. It does not ship.

## Slice 1

Host the hooks below in `dev-loop/factory_hooks.py`. Each hook has a name, a stage, a mode (`fail` or `observe`), and a handler. `run_stage` runs that stage in catalog order and stops on the first `fail` hook that fails. `cli.py hooks` prints the catalog.

`checks_green` is the one definition of green. `poller.decide` uses it.

- No reported checks: not green. Decision is `wait` unless a review or a failed check already said `fix`.
- A check state of `FAILURE`, `ERROR`, `CANCELLED`, `TIMED_OUT`, or `ACTION_REQUIRED`: `fix`.
- Every name in `poller.required_checks` must be present and `SUCCESS`. The default list is `ci`. `SKIPPED` does not satisfy a required name.
- `verdict` of `blocker` on the pull request: `fix`.
- Risk `sensitive` and a blank human name: not green, so the decision stays `wait` even when `ci` passed and the pull request is approved.
- `auto_merge` stays off unless config turns it on. When it is on, green plus an approved review merges. When it is off, that same state alerts.

Deploy, monitor, and synthetic handlers are hosted now. They fail closed unless the context proves the condition. Nothing in this slice calls a cloud provider.

## Hook catalog

| Hook | Stage | Mode | Passes when |
| --- | --- | --- | --- |
| product-interview-start | product | observe | `stakeholder` is non-empty |
| product-pack-before-file | product | fail | `approved` is non-empty and `pack_clean` is true |
| product-filed | product | fail | `epic` is non-empty |
| session-start | ticket | observe | `cwd` is non-empty |
| issue-fetched | ticket | fail | `key` matches a Jira key |
| spec-before-approve | ticket | fail | `spec` is non-empty |
| spec-approved | ticket | fail | `approved` is non-empty |
| plan-required | ticket | fail | risk is `safe`, or `plan` is non-empty |
| test-writer-pre-tool | ticket | fail | `stage` is not `test-writer`, or `path` does not look like implementation |
| tests-written | ticket | fail | `tests` is non-empty |
| writer-before-edit | ticket | fail | every path in `paths` is under `ticket_paths` |
| fixer-guard | ticket | fail | `tests_unchanged`, `thresholds_unchanged`, and `within_ticket` are true |
| verify-before | ticket | fail | `test_cmd` is non-empty |
| verify-failed | ticket | fail | `verify` is `red` and `detail` is non-empty |
| verify-passed | ticket | fail | `verify` is `green` |
| review-before | ticket | observe | `spec` is non-empty |
| review-blocker | ticket | fail | `verdict` is not `blocker` |
| commit-before | ticket | fail | `branch` is not `main` or `master` |
| push-before | ticket | fail | `branch` is not `main` or `master` |
| pr-before-create | ticket | fail | `verify` is `green` |
| pr-opened | ticket | observe | `pr` is a positive number |
| checks-required | merge | fail | every required name is `SUCCESS` |
| checks-green | merge | fail | the rollup is non-empty and none of the fail states above appear |
| merge-before | merge | fail | checks are green, review is `APPROVED`, and sensitive work has `human` |
| merged | merge | observe | `sha` is non-empty |
| deploy-before | deploy | fail | `deploy_armed` is true and `environment` is `staging` or `production` |
| staging-health | deploy | fail | `health` is `ok` |
| promote-before | deploy | fail | staging health is `ok`, rollback is armed, and sensitive work has `human` |
| rollout-failed | deploy | fail | `rollback_started` is true |
| rollback-done | deploy | fail | `release_id` is non-empty and `health` is `ok` |
| logs-ingested | monitor | fail | `text` is non-empty and has no email address and no `AKIA` or `ghp_` token |
| signal-classified | monitor | fail | `kind` is `noise`, `known`, or `new` |
| story-from-signal | monitor | fail | `kind` is not `new`, or `stories_today` is below `story_cap` |
| synthetic-run-start | monitor | fail | `target` is `staging`, or `target` is `production` and `writes` is false |
| synthetic-failed | monitor | fail | `journey` is `pass`, or `story_drafted` is true |
| budget-burned | monitor | fail | `budget` is `ok` |
| oncall-lesson | monitor | observe | `lesson` is non-empty |

That is 37 hooks. A caller that does not recognize a name gets a failure.

## Later slices

Implemented in `dev-loop/deploy.py`, `dev-loop/monitor.py`, and `dev-loop/synthetic.py`.

2. Auto-merge stays off by default. Turning it on with an empty `required_checks` list does not merge.
3. `cli.py deploy` runs the configured staging, health, regression, promote, and rollback commands. Safe and normal promote when staging is healthy and rollback is armed. Sensitive production waits for `deploy.human`. A destructive migration with `rollback_strategy: redeploy` fails closed.
4. `cli.py monitor` runs `monitor.logs_cmd`, redacts emails and tokens, classifies each line, and files a Jira story for a new signal while `stories_today` is under `story_cap`. It does not edit code.
5. `cli.py synthetic` runs the new, returning, admin, empty, and slow personas. Production skips the personas that write. A failed journey is filed as a story.

## Tests

`dev-loop/tests/test_factory_hooks.py` covers the catalog size, a failing and a passing context for every hook, and `run_stage` stopping on the first failing gate.

`dev-loop/tests/test_poller.py` covers an empty rollup, a missing `ci` check, a blocker verdict, and a sensitive pull request with no human name. None of those merge.

## Out of this change

A hosted cloud account, a metrics vendor, and a scheduler of our own. The poller interval remains the place to call `monitor` and `synthetic`. `auto_merge` stays off until a repo sets it.
