# Skills in this repo (dev-conductor)

Installed to `~/.claude/skills/` by `./claude/prompt-enrich/install-skills.sh`.

**Lazy.** Descriptions are a small catalog tax; bodies load when relevant. Do not paste these into `CLAUDE.md`.

Source of truth is this directory. Plugin and Cursor install from here (`plugins/dev-loop/skills` is a symlink; Cursor `install.sh` copies these folders).

## Loop

| Skill | Use |
| ----- | --- |
| `dev-loop` | `/dev-loop` front door, then the ticket conductor |
| `product-guide` | Product interview before any ticket |
| `story-spec` | Grill Jira → `spec.md` |
| `verify-pipeline` | Pre-production gates before a pull request |
| `test-writer` | Failing tests; no impl Read |
| `repo-memory` | Hashed repo index |
| `dev-loop-review` | `verdict.json` via `code-reviewer` |
| `pr-comment-fixer` | Address PR review comments |
| `jira-progress` | Jira REST column moves + comments |
| `lavish-ui` | Spike: Lavish HTML review for UI/UX tickets only |

## Coding / ops (used by the loop)

| Skill | Use |
| ----- | --- |
| `tdd` | Test first |
| `systematic-debugging` | Root cause before patch |
| `verify-before-done` | Proof before “done” |
| `code-review` | Spawn `code-reviewer` on the diff |
| `finish-branch` | Tests then merge/PR options |
| `implement-terse` | Work-session tone |
| `token-playbook` | Where context should live |

## Prompt-enrich (grill)

`prompt-contract`, `design-tree-interview`, `grill-plan`, `grill-plan-docs`, `session-handoff`, `domain-glossary`, `restate-plain`, `grill-deep-ask`

## Agents

`claude/agents/` → `~/.claude/agents/` via `./claude/install-agents.sh`. Keep the set small: **code-reviewer**, **debugger**, **code-simplifier**. Descriptions are always-on in the Task picker.
