---
name: restate-plain
description: >-
  Re-pitch the last turn in plain technical English. Use when the user says
  wait what, I'm lost, say that again, re-pitch, or "that did not land".
  Use it in the middle of a grill before asking another question.
disable-model-invocation: true
---

# Restate plain

The last message did not land. Another question on top of a misunderstood one produces a confident wrong decision. Stop the interview or the implementation talk and re-pitch.

## Do this

1. Two sentences of context: where the work is, and what is already locked.
2. What was just proposed or done, in simple technical English. Short sentences. One idea each. No slang. No stacked clauses.
3. If `CONTEXT.md` or `CONTEXT-MAP.md` exists, use those terms only. Do not introduce a synonym for a term the glossary already named.
4. Ask one question: did that match what they thought was happening?

Wait for the answer. If they say no, ask what they thought the last step was. Do not defend the previous wording. Then continue from their correction.

## Do not

- Add a new design question in the same message as the re-pitch.
- Paste the previous message again with the same words.
- Apologize for a paragraph. The re-pitch is the repair.

## Example

Input: "Wait, what? I thought we were only talking about the invoice."

Context: we are in round 2 of a refund grill. Locked so far: a refund returns money, not inventory.

Re-pitch: "We have only agreed that a refund returns money. The last question asked whether a second refund of the same payment is allowed. I recommended no. I have not asked about invoices yet."

Then: "Did that match what you thought was happening?"
