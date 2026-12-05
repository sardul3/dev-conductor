---
name: grill-plan-docs
description: >-
  Grill a plan and write the glossary and ADRs as terms and trade-offs lock.
  Use when the user says grill with docs, /grill-plan-docs, "write this down
  as we decide", or "capture the language and the decision". Do not implement
  the plan in this session.
disable-model-invocation: true
---

# Grill plan and docs

Interview and write in the same session. A term that stays in chat will be redefined next week. A hard-to-reverse choice that stays in chat will be relitigated. Write the file when the answer locks, not in a batch at the end.

## Interview

Ask the whole frontier in one round. Number each question. Recommend an answer. Wait.

Facts come from the repo. In a prompt-enrich session, Read only `README.md`, `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, or `composer.json`. Decisions come from the user.

If they contradict an existing `CONTEXT.md` term, stop and pick one meaning before the next question.

## Write when it locks

Create a file only when you have a sentence to put in it.

| What just locked | File | Shape |
| --- | --- | --- |
| A domain term | `CONTEXT.md` | Glossary only. No implementation notes. |
| Several bounded contexts | `CONTEXT-MAP.md` plus one `CONTEXT.md` each | The map points at each glossary. |
| Hard to reverse, surprising without context, and a real trade-off | `docs/adr/NNNN-title.md` | Context, decision, consequences. |

Skip the ADR when any of the three is missing. "We picked the obvious library" is not an ADR.

Glossary entry:

```markdown
# Glossary

## Term
One paragraph. An example in the domain. Not-this: the thing people confuse it with.
```

ADR:

```markdown
# NNNN - Title

## Context
## Decision
## Consequences
```

Update `CONTEXT.md` on the turn the term is resolved. Do not collect terms in a scratch list and flush them at the end of the session.

## Stop

When the frontier is empty, restate the decisions, the terms you wrote, and any ADR path. Ask them to confirm. Do not implement until they do.

If they are lost, load `restate-plain` before writing another paragraph.

## Example

Input: "Grill the refund flow and write down what we mean."

Q1: "Does refund mean money returned, or also the inventory coming back?" Recommend "money returned; inventory is a separate restock." When they agree, append `## Refund` to `CONTEXT.md` before Q2.

Q2, now unblocked: "May a refund exceed the captured amount?" Recommend "no, and a second refund of the remainder is a new refund." That is a rule, not yet an ADR.

An ADR appears only if they also choose, for example, to store refunds in a different service than payments, and that split is expensive to undo. Otherwise do not create `docs/adr/`.
