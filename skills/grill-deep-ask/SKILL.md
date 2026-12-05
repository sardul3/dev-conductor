---
name: grill-deep-ask
description: >-
  Run a design-tree interview until every decision that blocks the work is
  answered. Use when the user says deep-ask, grill me, stress-test this plan,
  /grill, /grill-plan, or when arch-studio discovery still has an open blocking
  field. Use it before designing an integration or filling a prompt contract.
  Do not implement in this session.
disable-model-invocation: true
---

# Grill deep-ask

This is the interview. Older hook text and arch-studio both load this name. The same rounds are what `design-tree-interview` runs. Do the rounds here. Do not stop after telling the user to open another file.

You are stress-testing a plan, not building it. Each answer unlocks the questions that depend on it. Implementing now freezes assumptions the user has not accepted.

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

Look up facts. Ask decisions. A fact is something the filesystem, git history, tests, types, or an existing API already says. A decision is product, taste, or a trade-off only the user can own.

In a prompt-enrich session you cannot Glob, Grep, Explore, or spawn agents. Read only these files if they exist in the working directory: `README.md`, `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `composer.json`. Infer the stack from those. Do not ask whether the app is Python or Node when one of those files already says.

Outside an enrich session, dispatch a subagent when the search is large. A running lookup blocks only the questions that depend on it. Ask the rest of the frontier now.

`AskUserQuestion` allows at most 4 options. If you need more choices, ask in numbered markdown.

## Stop

Stop when the frontier is empty: every branch visited, nothing silently assumed. Do not implement until the user confirms the shared understanding.

If this interview is filling a prompt contract, lock the nine slots from the tree: role, audience, goal, context, constraints, format, length and tone, success criteria, model profile. Infer a slot you already know. Then follow `session-handoff` and stop after launch.

If the user says "just go", "skip grill", or `/skip-enrich`, stop the interview and hand off with the assumptions labeled as assumptions.

If they are lost, load `restate-plain` before the next round.

## Example

Input: "Add a public webhook so partners can mark an order shipped."

Q1 asks who may call the webhook, and recommends "one partner integration, authenticated, not the browser." Q2 asks what the caller sends, and recommends "order id plus a shipped-at timestamp, rejected when the order is already shipped." Do not ask which class name to use. That is an implementation detail, and it is not a decision for this interview.

The frontier is empty when the caller, the payload, the duplicate-delivery rule, and the non-goals are locked. Then hand off. Do not write the handler in this session.
