---
name: lavish-ui
description: >-
  Use Lavish for a visual ticket when lavish.json says enabled. Use when the
  user says review the screen, UI, UX, layout, CSS, or visual QA, and the
  run dir has lavish enabled. Do not use it for an API-only ticket. Do not
  replace the Jira acceptance criteria.
---

# Lavish UI

Jira remains the source of requirements. Acceptance criteria stay in `spec.md`. Lavish is a visual review aid. It is not a blocking `/dev-loop` stage. Do not fail the ship if Lavish is missing. Do not install SessionStart hooks for it.

The conductor writes `lavish.json` in the run dir with `enabled` and `reason`. Config `lavish.enabled` is `auto` (default: UI repos only), `on`, or `off`. Per-repo overrides live in `lavish.repos`. If `enabled` is false, skip this skill.

A UI repo, for `auto`, has a UI package (`react`, `vue`, `svelte`, `next`, and the same list in `dev-loop/lavish.py`) or a UI config file such as `components.json` or `next.config.js`, including under `frontend/`, `web/`, `ui/`, `client/`, or `apps/web`.

## When

`lavish.json` has `"enabled": true` **and** the issue is visual: screens, CSS, layout, or visual QA.

## Do

1. Confirm the tool responds:

```bash
npx -y lavish-axi --help
npx -y lavish-axi playbook plan
```

`playbook diagram` or `playbook comparison` when the review is a comparison rather than a plan.

2. `npx -y lavish-axi design` before writing HTML.
3. Put artifacts under `.lavish/`. Open one with `npx -y lavish-axi path/to/file.html`.
4. `npx -y lavish-axi poll path/to/file.html`. Fold the notes into `spec.md` or the implementation. The markdown spec stays the contract.
5. If `npx` cannot download the package, say Lavish is unavailable and continue with the spec. Do not block the ticket.

## Do not

- Vendor the upstream skill body into this repo.
- Use Lavish for a backend-only story.
- Run `lavish-axi share` unless the user asks.
- Treat annotations as the system of record.

Upstream: https://github.com/kunchenguid/lavish-axi

## Example

Input: ASE-40 "the invite screen overlaps the footer on a phone", and `lavish.json` is `{"enabled": true, "reason": "auto:ui (orders)"}`.

Run `npx -y lavish-axi design`, write `.lavish/invite.html`, open it, and poll it. Copy the overlap note into `spec.md` as an acceptance case: given a 390px viewport, the footer is below the form. Do not delete the Jira cases.

Input: ASE-12 "GET /health returns ok" and `lavish.json` is `{"enabled": false, "reason": "auto:not-ui (orders)"}`. Do not run Lavish.
