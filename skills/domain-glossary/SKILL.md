---
name: domain-glossary
description: Maintain CONTEXT.md glossary and sparse ADRs. Use when sharpening domain language, writing CONTEXT.md, or recording a hard-to-reverse decision.
---

# Domain glossary

This is for **changing** the domain model, not for merely reading vocabulary.

## Layout

Single context:

```
CONTEXT.md
docs/adr/
```

Multiple contexts: root `CONTEXT-MAP.md` points at each bounded context’s `CONTEXT.md` and local `docs/adr/`.

Create files only when you have content. First resolved term → create `CONTEXT.md`. First real architectural trade-off → create `docs/adr/`.

## During the session

- If the user contradicts `CONTEXT.md`, stop and pick one meaning.
- Replace vague words with one canonical term.
- Stress-test relationships with concrete edge-case scenarios.
- If they describe behavior, check the code. Surface mismatches.
- Update `CONTEXT.md` **when the term is resolved**, not in a batch at the end.
- `CONTEXT.md` is a **glossary only**. No implementation details, no scratch notes.

## Glossary shape

```markdown
# Glossary

## Term
One-paragraph definition. Example in the domain. Not-this (what people confuse it with).
```

## ADRs (rare)

Offer an ADR only when all three hold: hard to reverse, surprising without context, real trade-off. Skip otherwise.

```markdown
# NNNN - Title

## Context
## Decision
## Consequences
```

When feedback (self-review or user/PR review) resolves a term or hard-to-reverse decision, update here. For non-glossary conventions (AGENTS.md, path-scoped rules), load `agent-memory` instead.

## Example

Input: the user says "account" and the code uses it for both the billing customer and the login.

Stop. Ask which one they mean. When they pick "the billing customer," write `CONTEXT.md` immediately:

```markdown
# Glossary

## Customer
The person who pays. Example: a shop owner with one invoice per month. Not the login user, and not a teammate invite.
```

An ADR is the next file only if the choice is hard to reverse, surprising without the context, and a real trade-off. "We will use Postgres" with no alternative considered does not get an ADR.
