---
name: dev-loop
description: >-
  Start the conductor. Use when the user says /dev-loop, "work this ticket",
  "I have an idea", a Jira key such as ASE-12, or "which repo". A sentence
  starts the product interview. A key starts the build. Do not use Jira MCP
  or GitHub MCP.
---

# Dev-loop

Run the conductor. Do not use Jira MCP or GitHub MCP. Knobs live in `~/.config/dev-conductor/dev-loop/config.yaml`. Real Jira needs `ATLASSIAN_BASE_URL`, `ATLASSIAN_EMAIL`, and `ATLASSIAN_API_TOKEN` in `~/.config/dev-conductor/secrets.env`. Do not print those values.

The installed CLI works from any repo. From a checkout of this repo, `python3 dev-loop/cli.py` is the same command. `dev-loop` is the same binary when `~/.local/bin` is on `PATH`.

## Front door

`/dev-loop` is the whole loop, interview first. Run:

```bash
python3 ~/.claude/hooks/dev-loop/cli.py route -- <text after /dev-loop>
```

Empty text is `route` with no words. Green is exit 0 and `mode:` set to `ask`, `tickets`, or `product`.

- `mode: ask` — no ticket key and no sentence. Ask, with a dropdown, whether they want to discuss a product problem or work an existing ticket. Product loads `product-guide` and starts at round 1. Ticket fetches `keys` and `repos`, then `start`.
- `mode: tickets` — every word is a key such as `ASE-12`. One key: `start` it. Several keys: ask which one. Honor `--repo` when it is present.
- `mode: product` — the text is a sentence or an instruction. Load `product-guide`. That text is their opening. Interview before any ticket. Do not run `start`.

A sentence that mentions a key is still a product prompt. A ticket is only the key, for example `/dev-loop ASE-12`.

## Repo

If the user did not pass `--repo` and the current directory is not a git repo under `~/dev`:

1. Run `python3 ~/.claude/hooks/dev-loop/cli.py repos --format json` and read the JSON.
2. Ask the user with a dropdown. Options: every `candidates[].label` (id = `path`) plus one extra option id `__create__` labeled with `create_label`.
3. Never pick a folder unless the user selected it.
4. If they choose `__create__`, ask for a folder name, then `python3 ~/.claude/hooks/dev-loop/cli.py init-repo NAME`. Use the printed path as `--repo`.
5. If they choose a `folder` (not `git`), `init-repo` that name, or `start` will git-init it. Prefer `init-repo` so the GitHub remote is created.
6. Then `python3 ~/.claude/hooks/dev-loop/cli.py start KEY --repo PATH`.

If the working directory is already the right git repo, `start KEY` without `--repo` is fine.

```bash
python3 ~/.claude/hooks/dev-loop/cli.py start KEY [--repo PATH]
python3 ~/.claude/hooks/dev-loop/cli.py approve KEY [--by NAME]
python3 ~/.claude/hooks/dev-loop/cli.py continue KEY
python3 ~/.claude/hooks/dev-loop/cli.py verify --repo PATH
```

`start` fetches the issue, prepares the workspace, writes `lavish.json`, and writes `arch_studio.json` when that file is absent (`enabled` false, `require_review` false, `reason` off). It does not approve the spec.

`approve` is green when it exits 0 and prints `spec_approved: true`. It writes `SPEC_APPROVED` and `APPROVED`. That means the spec was accepted, not that the ticket is done. It exits 2 when `spec.md` is empty, or when `require_review` is true and `ARCH_APPROVED` is missing. Run `arch approve KEY` first in that case. Green for the architecture gate is `arch_approved: true`.

`verify` runs the pre-production gates and blocks the PR until that risk class is green. Load `verify-pipeline`. Deploy and release stay after merge.

Poller: `cli.py poll` / `install-poller`. Never commit `main` or `master`.

Agent reads use brief output (`cli.py` with no args, `keys`, `status`, `progress`). Picker JSON is `--format json`. A new connector subclasses `brief.Connector` and implements `fetch()`.

Long-run caps (`caps.max_launches`, `max_tokens`, `max_budget_usd`, `wall_sec`, with 0 meaning off) stop further agent launches and write `STOPPED` in the run dir. Unattended still needs these set. They do not default on. Parallelism is `queue.max_active` (worktree slots), not a tmux fan-out.

Isolation: the example config uses `git.isolation: worktree` (a native git worktree under `{repo}-worktrees/{KEY}`, no leading dot) and `queue.max_active: 3`. `treehouse` is opt-in. Start from the clone under `~/dev`. A fourth in-progress ticket exits until one ships or you release its worktree.

On Cursor, after `start`, move the agent to the printed workspace path. Stay in the chat for `story-spec`. Do not run `continue` to skip the test-writer chat. `continue` walks the remaining stages in one process. For `runtime.agent: cursor` it does not poll; a missing `STAGE_DONE` returns immediately.

## Example

Input: `/dev-loop ASE-12`.

```bash
python3 ~/.claude/hooks/dev-loop/cli.py route -- ASE-12
```

```
bin: cli.py
description: route tickets
mode: tickets
keys: ASE-12
repo:
prompt:
count: 0
help[1]:
  Start the named ticket. Several keys: ask which one.
```

Exit 0 and `mode: tickets` with one key. Run `start ASE-12` with the repo they picked. Do not load `product-guide`.

Input: `/dev-loop owners cannot see who still has access`.

`mode: product`. Load `product-guide`. Do not run `start`.
