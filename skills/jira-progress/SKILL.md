---
name: jira-progress
description: >-
  Move a Jira issue across the configured columns and comment as /dev-loop
  progresses. Use when the user says start the story, move the ticket, in
  review, blocked, waiting, merged, or "update Jira". REST only. Do not use
  Jira MCP.
---

# Jira progress

Column names live in config, not in the ticket id. Looking up a transition by a hardcoded id breaks the day the board is renamed. The CLI looks up the transition by the name in `workflow:` and tells you whether the card actually moved.

Config: `~/.config/dev-conductor/dev-loop/config.yaml`.

| Event | Default column | When |
| --- | --- | --- |
| `on_start` | In Progress | The ticket build starts |
| `on_pr` | In Review | A pull request is open |
| `on_merge` | Done | The pull request merged. Also comments the deploy ticket. |
| `on_block` | Blocked | Verify stayed red, or a budget stop |
| `on_waiting` | Waiting | A person has to act |

Change the yaml when the board uses different names. Do not hardcode transition ids.

## Command

```bash
python3 ~/.claude/hooks/dev-loop/cli.py jira-progress KEY --event on_start|on_pr|on_merge|on_block|on_waiting --comment "..."
```

From a checkout: `python3 dev-loop/cli.py jira-progress KEY --event on_pr --comment "..."`.

Requires `workflow.enabled: true` and `ATLASSIAN_BASE_URL`, `ATLASSIAN_EMAIL`, `ATLASSIAN_API_TOKEN` in `~/.config/dev-conductor/secrets.env` (or `jira.auth: none` against a fake Jira). Do not print those values.

On `on_merge`, the CLI also comments `workflow.deploy_ticket_key`, or the first issue from `deploy_ticket_jql`.

Do not use Jira MCP.

## Green

A column move is green only when the process exits 0 **and** `transition: moved`.

```
bin: cli.py
description: jira workflow
key: ASE-12
event: on_pr
enabled: true
column: In Review
transition: moved
comment: posted
deploy: noop
count: 0
```

| transition | Meaning |
| --- | --- |
| `moved` | The issue is in `column`. |
| `noop` | No column was configured for that event, or `enabled: false`. The board did not change. |
| `missing` | The board has no transition with that name. Exit 2. Fix the yaml. |
| `failed` | The REST call failed. Exit 2. Read the `dev-loop: jira` line. |
| `skipped` | Credentials are missing. Exit 2. The board did not change. |

`enabled: false` with exit 0 and `transition: noop` is a successful command and a failed move. Do not tell the user the card moved.

`comment: posted` means the comment landed. `comment: failed` exits 2. `deploy: updated` on merge means the deploy ticket was commented. `deploy: noop` means no deploy ticket was configured.

## Example

Input: "ASE-12's PR is up. Move it to review."

Run `python3 ~/.claude/hooks/dev-loop/cli.py jira-progress ASE-12 --event on_pr --comment "PR opened"`.

Green output has `transition: moved` and `column: In Review`. If the output says `transition: missing` and `column: In Review`, the board does not have a transition named In Review. Change `workflow.on_pr` to the board's real name and run the command again. Do not claim the card moved.
