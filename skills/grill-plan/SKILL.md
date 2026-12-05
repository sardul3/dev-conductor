---
name: grill-plan
description: >-
  User-invoked design grill. Use when the user says grill me, stress-test this
  plan, /grill-plan, "poke holes in this", or "what did we not decide". Ask
  the whole frontier, recommend an answer, and wait. Do not implement.
disable-model-invocation: true
---

# Grill plan

The user asked to be grilled. Your job is shared understanding, not a patch. Implementing during the grill hides the decision that should have been theirs.

## Do this

1. Restate the plan in two sentences so they can correct the goal before the questions start.
2. Look up facts before you ask. In a prompt-enrich session, Read only the working directory's `README.md`, `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, or `composer.json`. Do not Glob, Grep, or Explore there. Outside that session, search the repo. Do not ask a question the code already answers.
3. Ask the whole frontier in one round. The frontier is every question whose prerequisites are settled. Number each question. Give a recommended answer. Then wait.

```
❓ **Q1** - **<title>**: <body>

➡️ <recommended answer>
```

4. After they answer, recompute the frontier. A question that depends on an open item stays in the next round.
5. When the frontier is empty, restate the locked decisions and the labeled assumptions. Ask them to confirm. Do not write application code before that yes.
6. If they say they are lost, load `restate-plain` and re-pitch, then continue the same frontier.
7. If this grill is the prompt-enrich pipeline, hand off with `session-handoff` when they confirm or when they say "just go" or `/skip-enrich`. Pipe the markdown to `save_handoff.py`. Do not Write into the project or into `/tmp`.

## Do not

- Implement the plan in this session.
- Skip a fact lookup and ask the user to remember the code.
- Ask one question, wait, and call that a round, when three questions were already unblocked.
- Treat a recommendation as accepted before they answer.

## Example

Input: "/grill-plan we should cache the product list in Redis."

Look up whether a cache already exists. If `README.md` says the service is a single process with no Redis, Q1 is "what failure are we paying Redis to remove?" and the recommendation is "measure the list endpoint before adding a store." Q2, only if they still want a cache, is "what is allowed to be stale, and for how long?" Recommend "30 seconds, and a write deletes that key."

Stop when those answers are locked. Do not add a Redis client in this session.
