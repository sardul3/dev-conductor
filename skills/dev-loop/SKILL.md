---
name: dev-loop
description: Start the conductor. Use when the user says /dev-loop, with or without a ticket key. A sentence starts the product interview. A key starts the build.
---

# Dev-loop

Run the conductor. Do not use Jira MCP or GitHub MCP. Knobs live in `~/.config/dev-conductor/dev-loop/config.yaml`. Real Jira needs `ATLASSIAN_BASE_URL`, `ATLASSIAN_EMAIL`, `ATLASSIAN_API_TOKEN` in `~/.config/dev-conductor/secrets.env`.

## Front door

`/dev-loop` is the whole loop, interview first. Run:

```bash
python3 ~/.claude/hooks/dev-loop/cli.py route -- <text after /dev-loop>
```

That path is the installed CLI. It works from any repo. `dev-loop route` is the same command when `~/.local/bin` is on `PATH`.

- `mode: ask` — no ticket key and no sentence. Ask, with a dropdown, whether they want to discuss a product problem or work an existing ticket. Product loads `product-guide` and starts at round 1. Ticket fetches `keys` and `repos` and then `start`.
- `mode: tickets` — every word is a key such as `ASE-12`. One key: `start` it. Several keys: ask which one. Honor `--repo` when it is present.
- `mode: product` — the text is a sentence or an instruction. Load `product-guide`. That text is their opening. Interview before any ticket. Do not run `start`.

A sentence that mentions a key is still a product prompt. A ticket is only the key, for example `/dev-loop ASE-12`.

## Repo (do not guess)

If the user did not pass `--repo` and the current directory is not a git repo under `~/dev`:

1. Run `python3 ~/.claude/hooks/dev-loop/cli.py repos --format json` and read the JSON.
2. **Ask the user with a dropdown** (Cursor: AskQuestion). Options: every `candidates[].label` (id = `path`) plus one extra option id `__create__` labeled with `create_label`.
3. Never pick a folder unless the user selected it.
4. If they choose `__create__`, ask for a folder name, then:
   `python3 ~/.claude/hooks/dev-loop/cli.py init-repo NAME`
   Use the printed path as `--repo`.
5. If they choose a `folder` (not `git`), `init-repo` that name or `start` will git-init it. Prefer `init-repo` so GitHub remote is created.
6. Then:
   `python3 ~/.claude/hooks/dev-loop/cli.py start KEY --repo PATH`

If cwd is already the right git repo, `start KEY` without `--repo` is fine.

```bash
python3 ~/.claude/hooks/dev-loop/cli.py start KEY [--repo PATH]
python3 ~/.claude/hooks/dev-loop/cli.py continue KEY
python3 ~/.claude/hooks/dev-loop/cli.py verify --repo PATH
```

`verify` runs the pre-production gates (static, tests, boot, new CVEs, artifacts) and blocks the PR until that risk class is green. Load `verify-pipeline`. Deploy and release stay after merge.

Poller: `cli.py poll` / `install-poller`. Never commit `main`/`master`.
Agent reads use brief output (`cli.py` with no args, `keys`, `status`, `progress`). Picker JSON is `--format json`. New connector: `brief.Connector` + `fetch()`.

Long-run caps (`caps.max_launches` / `max_tokens` / `max_budget_usd` / `wall_sec`, 0 = off) stop further agent launches and write `STOPPED` in the run dir. Unattended still needs these set; they do not default on. Parallelism is `queue.max_active` (worktree/treehouse slots), not tmux fan-out.

Isolation: example config uses `git.isolation: worktree` (native git worktree under `.{repo}-worktrees/{KEY}`) and `queue.max_active: 3`. `treehouse` remains opt-in. Start from the clone under `~/dev`. A fourth in-progress ticket exits until one ships or you release its worktree/lease.
