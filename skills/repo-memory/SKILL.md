---
name: repo-memory
description: >-
  Load or rebuild the hashed repo index and skip a repo tour when the hash
  still matches. Use when the user says /dev-loop, "what is in this repo",
  "do we already have a contract", "skip explore", or when story-spec needs
  INDEX.md and contracts.md. Use it before Grep or an Explore agent.
---

# Repo memory

A full-tree search repeats work the index already did, and it goes stale the moment HEAD or a tracked file changes. The index is a hash of HEAD plus tracked file bytes. No embeddings. If the hash matches, read the index. If it does not, rebuild it. Do not Explore either way once this command exits 0.

## Command

Installed CLI, from any repo:

```bash
python3 ~/.claude/hooks/dev-loop/cli.py memory [--repo PATH] [--force]
```

From a checkout of this repo the same subcommand is `python3 dev-loop/cli.py memory`.

`--force` rebuilds even when the hash matches. Use it when the index text is wrong and the hash is not, for example after the contract globs in config changed.

Files land in `~/.config/dev-conductor/dev-loop/memory/<repo-folder>/`:

| File | What it is |
| --- | --- |
| `HASH` | SHA-256 of HEAD plus tracked bytes. |
| `INDEX.md` | HEAD, tracked-file count, stack markers, top-level names. |
| `contracts.md` | Excerpts of public contract files (controllers, OpenAPI, protobuf). Tests are skipped. |

Contract globs come from config (`memory.contract_globs`). Do not hardcode a second list in chat.

## Green

Exit 0 and one of these `state:` lines:

| state | Meaning | What you do |
| --- | --- | --- |
| `fresh` | The hash matched before this call. | Read `INDEX.md` and `contracts.md`. Do not Explore. |
| `rebuilt` | The hash was stale. The command just rewrote the three files. | Read the new files. Do not Explore. |
| `regenerated` | You passed `--force`. | Read the new files. Do not Explore. |

```
bin: cli.py
description: repo memory
path: /home/you/.config/dev-conductor/dev-loop/memory/orders
state: fresh
count: 0
help[1]:
  Run `cli.py start <key> --repo /path`
```

Exit non-zero means the repo was rejected (not a git repo, denylisted, missing GitHub remote, or outside `~/dev` when that is required). That is not an index. Fix the repo error. Do not pretend the index is fresh.

## Example

Input: "Start ASE-12 in ~/dev/orders. Don't wander the tree."

Run `python3 ~/.claude/hooks/dev-loop/cli.py memory --repo ~/dev/orders`. The output says `state: rebuilt` the first time and `state: fresh` the next time, if nothing was committed in between. Open `INDEX.md` for the stack and `contracts.md` for the public API excerpts. Do not spawn Explore.
