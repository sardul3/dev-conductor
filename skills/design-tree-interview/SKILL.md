---
name: design-tree-interview
description: >-
  Relentless design-tree interview. Use when the user says stress-test this
  plan, grill this design, deep-ask, fill the prompt contract, or "what is
  still undecided". Look up facts. Ask only for decisions. Do not implement
  until they confirm the shared understanding.
---

# Design-tree interview

Treat the work as a tree. Each decision unlocks the decisions that depend on it. Asking a leaf question before its parent is settled produces an answer you cannot use. Asking one question per turn, when three are already unblocked, wastes the user's time and hides the shape of the choice.

## Rounds

The frontier is every question whose prerequisites are already settled. Ask the whole frontier in one round. Number each item. Give your recommended answer every time. Then wait.

```
❓ **Q1** - **<title>**: <body, choices if useful>

➡️ <recommended answer>

---

❓ **Q2** - **<title>**: ...

➡️ <recommended answer>
```

After answers, recompute the frontier. A question that still depends on an open item in this round belongs in the next round.

## Facts versus decisions

- Facts (filesystem, git, tests, types, existing APIs): look them up. Do not ask the user.
- Decisions (product, trade-offs, taste): ask the user. Wait.

### Prompt-enrich session

You cannot Glob, Grep, Explore, or spawn agents. For facts, Read only these files if they exist in the working directory: `README.md`, `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `composer.json`. Infer the stack from those. Do not ask whether the app is Python or Node if `package.json` or `pyproject.toml` already says.

`AskUserQuestion` allows at most 4 options per question. If you need more choices, ask in numbered markdown instead.

When the frontier is empty, follow `session-handoff`: pipe the markdown to `save_handoff.py`, never Write to `/tmp`, and run `~/.claude/hooks/prompt-enrich/launch-clean-claude.sh --file <handoff-path>`. Stop after launch.

Otherwise, dispatch a subagent if the search is large. A running lookup blocks only the questions that depend on it. Ask the rest of the frontier now.

## Stop

The frontier is empty when every branch has been visited and nothing was silently assumed. Do not implement until the user confirms the shared understanding.

If this interview is feeding the prompt-enrich pipeline, also fill the nine contract slots from the tree: role, audience, goal, context, constraints, format, length and tone, success criteria, model profile. Infer slots you already know. Then follow `session-handoff`. Stop after launch.

## Example

Input: "Let support agents edit a shipped order."

Q1 asks which fields support may change after shipment, and recommends "address only, and only before the carrier scan." Q2 asks what the customer sees, and recommends "the new address on the order, and the previous address kept on the shipment record." Do not ask which ORM method to call. That is a fact you will look up during implementation, or a detail that does not belong in the interview.

The frontier is empty when the editable fields, the cutoff, and the audit record are locked. Confirm that list. Then stop.
