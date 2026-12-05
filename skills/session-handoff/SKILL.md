---
name: session-handoff
description: >-
  Compact this conversation into a handoff file and launch a clean session.
  Use when the user says handoff, launch a clean session, the grill is done,
  or the prompt contract is full. Do not implement in this session.
argument-hint: "What the next session should focus on"
disable-model-invocation: true
---

# Session handoff

The enrichment session is full of questions. If it also writes the code, the next turn pays for both and the work session starts from a muddy prompt. Write a handoff a new agent can execute, then stop.

**Do not use the Write tool** for the handoff. It is sandboxed to the git worktree, and `/tmp` writes are rejected. **Do not write the handoff into the project.**

## Save

Pipe the markdown to the saver. From a checkout:

```bash
python3 claude/prompt-enrich/save_handoff.py <<'EOF'
<!-- PROMPT_CONTRACT_V1 -->

# Prompt contract
...
EOF
```

Installed path: `python3 ~/.claude/hooks/prompt-enrich/save_handoff.py`.

Optional `--runs-dir`, or `PROMPT_ENRICH_RUNS_DIR`. The default directory is `~/.claude/prompt-enrichment/runs/`.

Green is exit 0 and stdout is one absolute path ending in `.md`. The file starts with `<!-- PROMPT_CONTRACT_V1 -->`. The saver adds that marker if you forgot it, and moves it to the first line if it was lower down.

Not green: exit 1 and stderr `empty handoff on stdin`. You piped nothing. Pipe the markdown and run it again.

## Launch

```bash
~/.claude/hooks/prompt-enrich/launch-clean-claude.sh --file <that-path>
```

From a checkout: `bash claude/prompt-enrich/launch-clean-claude.sh --file <that-path>`.

The script prints the saved prompt path and `Work continues in a new Claude Code terminal.` Exit 0 means it tried to open the terminal, or it could not and printed the `bash <runner>` command for you to run. Either line is the handoff completing. Do not start coding in this session. Tell the user the path. Suggest the new session load `implement-terse`.

`--dry-run` prints the same lines and `Dry run. Manual: bash <runner>` without opening a terminal. Use it when you only need the path.

## Must include

- Goal of the next session (use the user's argument if they passed one).
- Shared understanding: decisions already locked.
- Open questions, labeled, if any remain.
- Paths or URLs to specs, plans, ADRs, issues, and commits. Do not paste those files.
- Suggested skills the next agent should load.
- Model profile (`fast`, `code`, `reason`, `heavy`, `vision`) if known.

Start the file with `<!-- PROMPT_CONTRACT_V1 -->`.

## Must not

- Duplicate a long spec that is already on disk.
- Include API keys, passwords, tokens, or unnecessary personal data.
- Tell the next agent to re-run the grill unless the frontier is still non-empty.
- Write under `/tmp` or `$TMPDIR`.

## Example

The grill locked: `GET /health` returns 200 `{"status":"ok"}` with no auth, and it must not touch the database.

Pipe a handoff whose goal is "implement that health check with a failing test first", whose success criterion is the test command exiting 0, and whose skills are `tdd` and `implement-terse`. The saver prints `/home/you/.claude/prompt-enrichment/runs/handoff-2026-12-05T14-00-00Z.md`. Launch that path. Stop.
