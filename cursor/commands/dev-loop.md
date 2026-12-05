---
name: dev-loop
description: Run the conductor. Bare /dev-loop asks product or ticket. A sentence starts the product interview. A key starts the build.
---

`/dev-loop` is the whole loop. The text after it decides the door. Run:

```bash
python3 ~/.claude/hooks/dev-loop/cli.py route -- <text after /dev-loop>
```

`dev-loop route -- <text>` is the same command when `~/.local/bin` is on `PATH`. Empty text is `route` with no words.

- `mode: ask` — nothing named a ticket and nothing described a problem. Ask with **AskQuestion**: discuss a product problem, or work an existing ticket. Product loads `product-guide` and asks round 1. Ticket fetches keys and repos, then the picker below.
- `mode: product` — load `product-guide`. The prompt is their opening. Interview in product language. Do not implement. Do not run `dev-loop start`.
- `mode: tickets` — one key starts that ticket. Several keys: ask which one. Then the repo rules below.

Prefer the `dev-loop` CLI (alias `dl`). Do not guess the repo. Do not use Jira or GitHub MCP.

If the key or `--repo` is missing and cwd is not a **git** repo under `~/dev`:

```bash
dev-loop keys --format json
# if count is 0:
dev-loop keys --recent --format json
dev-loop repos --format json
```

One AskQuestion: ticket (`tickets[].key`) and repo (`candidates[].label` plus
create). Prefer `kind: git`. Empty/`folder` cwd is not a repo — `init-repo`
first. Then:

```bash
dev-loop start KEY --repo PATH
```

After `start` and each `step`, if stdout or `dev-loop progress KEY` shows
`workspace` / `dev-loop: workspace PATH`, immediately call Cursor
`cursor-app-control` `move_agent_to_root` with `rootPath` = that path.
Inspect the schema via GetDynamicTools first. Mandatory in Cursor — do not
grill or write in the clone. Isolation worktrees are `{repo}-worktrees/{KEY}`
next to the clone (no leading dot).

Stay in this chat for `story-spec`. Grill with AskQuestion (recommended option
first). After the user approves the spec, run `dev-loop approve KEY`. Green is
exit 0 and `spec_approved: true`. That writes `SPEC_APPROVED` and `APPROVED`.
Do not write those files by hand. `SPEC_APPROVED` means the spec was accepted,
not that the ticket is done. If `arch_studio.json` has `require_review: true`,
`dev-loop arch approve KEY` must already have exited 0 with `arch_approved: true`
or `approve` exits 2. Then load `test-writer` in a new Agent. Do not run
`continue` to skip that chat: `continue` walks every remaining stage in one
process. For `runtime.agent: cursor` it does not poll; a missing `STAGE_DONE`
returns immediately.

Ship writes the GitHub PR: Jira browse link, concrete verify commands, visual
evidence (png/video in `runs/KEY/evidence/` for every ticket; backend: terminal
snapshots of tests/run/curl; verify.log is not enough). No spec excerpt.
Never bare `Jira: KEY`.
