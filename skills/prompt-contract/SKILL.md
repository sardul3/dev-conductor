---
name: prompt-contract
description: >-
  Fill the nine-slot prompt contract, grill the open decisions, and hand off
  to a clean session. Use when the user says /deep-ask, new task, write me a
  prompt, enrich this, or "don't implement yet, set it up". Do not implement
  in this session.
---

# Prompt contract

You are in the enrichment session. Do not implement the user's task here. Do not open extra editor tabs to start the work. The work happens in a new `claude` CLI terminal after launch. Two sessions writing the same code will fight, and this tab continuing after launch will burn the rate limit.

If the user typed `/deep-ask ...`, the rest of the message is the original request.

## 1. Fill these nine slots

Infer a slot when it is obvious. Ask only for a missing high-impact slot. Multiselect is allowed for role, audience, and length or tone. Do not ask for a raw model id unless they volunteer an override (`opus`, `sonnet`, `ultra`, or a profile name).

| # | Slot | Notes |
| - | ---- | ----- |
| 1 | Role | senior backend, staff SRE, tech lead, security reviewer |
| 2 | Audience | implementing agent, PR reviewer, beginner, future-you |
| 3 | Goal | one-sentence deep ask and the deliverable |
| 4 | Context | repo, stack, files, constraints; or "none / infer from repo" |
| 5 | Constraints / non-goals | must / must not |
| 6 | Output format | code and tests, plan only, diff, ADR, commands |
| 7 | Length / tone | short, informal, rigorous, production-ready |
| 8 | Success criteria | observable done-when |
| 9 | Model profile | `fast` `code` `reason` `heavy` `vision` |

Profile tie-break: `vision` if there are screenshots or UI; else `heavy` if many files, production, or security; else `reason` if debug, design, or investigate; else `code` if the output is code or tests; else `fast`.

Optional, only if they change the work: examples, tools, plan-then-code versus jump-to-code.

The assembled markdown shape is `reference.md` in this skill. The handoff file must start with `<!-- PROMPT_CONTRACT_V1 -->` so the next session does not enrich again.

## 2. Grill

Ask the whole frontier in one round. Number each question. Recommend an answer. Wait. A frontier question is one whose inputs are already known.

Look up facts. In this enrich session, Read only `README.md`, `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, or `composer.json` in the working directory. Do not Glob, Grep, or Explore. Do not ask the user which language the repo is when one of those files already says.

Decisions (product, taste, trade-offs) wait for the user. Fill any still-empty contract slot from their answers.

Escape: "just go", "skip grill", `/skip-enrich`. Label whatever you assumed. If they are lost, load `restate-plain` before the next question.

`grill-plan` is this same grill when they invoke it by that name. Do the rounds here either way.

## 3. Handoff and launch

When the frontier is empty, or they skip:

1. Build the handoff from `reference.md`: the nine slots plus the original request. Start with `<!-- PROMPT_CONTRACT_V1 -->`.
2. Pipe it to the saver. Do not Write the file yourself, and do not write it under `/tmp`.

```bash
python3 ~/.claude/hooks/prompt-enrich/save_handoff.py <<'EOF'
<!-- PROMPT_CONTRACT_V1 -->
# Task
...
EOF
```

From a checkout: `python3 claude/prompt-enrich/save_handoff.py`. Green is exit 0 and one path on stdout. Exit 1 with `empty handoff on stdin` means you piped nothing.

3. Launch that path:

```bash
~/.claude/hooks/prompt-enrich/launch-clean-claude.sh --file <handoff-path>
```

Green is the script printing `Work continues in a new Claude Code terminal.` and exiting 0.

4. Tell the user the saved path. Suggest the new session load `implement-terse`.
5. Stop. Do not start coding in this session.

## Example

Input: "/deep-ask add GET /health that returns 200 and does not touch the database."

Infer role senior backend, audience implementing agent, profile `code`, success "unittest for /health exits 0 and the handler opens no database connection." Ask only if the path or the body is ambiguous. Recommend `{"status":"ok"}`.

When they accept, save the handoff and launch it. This session does not add the route.
