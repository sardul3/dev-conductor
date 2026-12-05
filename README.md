# dev-conductor

Jira REST → spec → tests → TDD → verify → review → `gh pr`. Claude Code plugin plus a Cursor install of the same skills. No Jira or GitHub MCP.

https://github.com/sardul3/dev-conductor

## Install

```bash
git clone https://github.com/sardul3/dev-conductor.git
cd dev-conductor
./install.sh
```

Installs the CLI to `~/.claude/hooks/dev-loop/`, the `/dev-loop` slash command, loop skills and agents, prompt-enrich (spec grill), and the Cursor port (`~/.cursor/skills`, `~/.agents/skills`).

Optional path-scoped stack rules (Java, Python/ML, LLM, TypeScript, k8s, …) live in `.envfiles/rules/` and are **not** always-on:

```bash
./.envfiles/install-rules.sh
```

```bash
claude plugin marketplace add /path/to/dev-conductor
```

## Use

```bash
/dev-loop PROJ-123
# or
python3 ~/.claude/hooks/dev-loop/cli.py start PROJ-123 --repo /path/to/repo
```

Config: `~/.config/dev-conductor/dev-loop/config.yaml`  
Secrets: `~/.config/dev-conductor/secrets.env` (`ATLASSIAN_*`). Never commit.

Isolation: `git.isolation: worktree` (default) uses native `git worktree` under `.{repo}-worktrees/{KEY}`. `treehouse` remains opt-in. Eval uses `none`. Concurrent tickets: `queue.max_active: 3`.

Eval (fake Jira): `python3 dev-loop/cli.py --config dev-loop/config.test.yaml eval --repo /path/to/lab-repo`

In the agent chat, `/dev-loop` with no text asks whether this is a product problem or an existing ticket. The shell has no `/dev-loop` command. A sentence starts the product interview. A key such as `ASE-12` starts the build. After `./install.sh`, `python3 ~/.claude/hooks/dev-loop/cli.py route` prints that choice from any repo.

The factory board is that same choice, plus the runs already on disk:

```bash
python3 dev-loop/cli.py ui
```

http://127.0.0.1:8765/ routes a bare ask, a sentence, or a Jira key the way `route` does. A ticket start from the page needs a repo path and calls `start`. A sentence stays the opening for product-guide; the page does not run the interview. The board lists each run's station (interview, spec, tests, verify, review, PR) and reads the product pack, spec, and plan from that run directory. Landed pull requests come from `gh pr list` for this repo. With no live target, deploy and monitor show the last result recorded in the run directory, including unarmed. Opening the page runs deploy when it is armed and the staging, health, and rollback commands are set, and runs `monitor.logs_cmd` when that is set. Log output is redacted. The page drafts monitor stories and does not file them.

The product interview writes a pack. After `PRODUCT_APPROVED`, file one epic and ordered child stories. Then `/dev-loop` that child key. The epic is the product record. The technical spec is still written later, on that child.

```bash
python3 dev-loop/cli.py product-file --run ~/.config/dev-conductor/dev-loop/runs/product-<slug>
```

Pre-production gates (static, ordered tests, boot smoke, new CVEs, artifact bundle) run inside `verify` before a PR. Risk class is `safe`, `normal`, or `sensitive` in config.

```bash
python3 dev-loop/cli.py verify --repo /path/to/repo
```

The run dir then has `verify.log`, `verify-result.json` (`pr_allowed`), and `verify-bundle/`. A sensitive ticket also needs a person's name in `HUMAN_APPROVED` and threat-model plus pen-test sections in the spec. PIT floor starts at 75% killed, on the diff only.

A pull request merges only when `poller.auto_merge` is on, `poller.required_checks` names at least one check, the review is approved, and every named check is `SUCCESS`. The default name is `ci`. An empty check list is not green. A blocker review goes back to fix. A sensitive pull request also needs a person's name.

```bash
python3 dev-loop/cli.py hooks
python3 dev-loop/cli.py deploy
python3 dev-loop/cli.py monitor
python3 dev-loop/cli.py synthetic
```

`deploy` stays unarmed until `deploy.armed` is true and the staging, health, and rollback commands are set. A bad health check or a failed regression runs the rollback command. A destructive migration cannot roll back by redeploying the old build. Safe and normal work promote when staging is healthy and rollback is armed. Sensitive production waits for `deploy.human`. `monitor` redacts emails and tokens, then files a story for a new signal under the daily cap. `synthetic` runs the new, returning, admin, empty, and slow personas against staging. On production it runs only the read-only personas. A failed journey becomes a story. Neither command edits the repo.

## Layout

| Path | Contents |
| ---- | -------- |
| `dev-loop/` | Conductor CLI, config, fake-jira, tests |
| `plugins/dev-loop/` | Claude plugin (`skills` / `agents` / `commands` symlink to sources) |
| `skills/` | Loop + grill skills |
| `claude/agents/` | `code-reviewer`, `debugger`, `code-simplifier` |
| `claude/commands/dev-loop.md` | `/dev-loop` |
| `claude/prompt-enrich/` | Spec grill + launch |
| `cursor/dev-loop/` | Cursor `install.sh` + `dev-loop.mdc` |
| `install.sh` | One-shot install |
| `.envfiles/` | Canonical `AGENTS.md` / `CLAUDE.md` plus path-scoped `rules/` |

## Tests

```bash
python3 -m unittest discover -s dev-loop/tests -v
python3 -m unittest discover -s claude/prompt-enrich/tests -v
```
