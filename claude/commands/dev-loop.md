Run the conductor. Interview first, then the Jira → spec → tests → TDD → verify → review → PR path.

Usage: `/dev-loop`, `/dev-loop <sentence>`, or `/dev-loop PROJ-123` with an optional `--repo /path`.

Decide with:

```bash
python3 ~/.claude/hooks/dev-loop/cli.py route $ARGUMENTS
```

- `mode: ask` — ask whether they want a product interview or an existing ticket.
- `mode: product` — load `product-guide`. Their text is the opening. Do not `start` a ticket.
- `mode: tickets` — one key runs `start`. Several keys: ask which one.

If `--repo` is missing and cwd is not a git repo under `~/dev`, **do not guess**. Run:

```bash
python3 ~/.claude/hooks/dev-loop/cli.py repos
```

Then ask the user with a **dropdown**: each candidate path plus “Create a new folder/repo”. Do not guess a repo. After they pick:

```bash
python3 ~/.claude/hooks/dev-loop/cli.py start KEY --repo PATH
```

New project: `python3 ~/.claude/hooks/dev-loop/cli.py init-repo FOLDER-NAME` then start with that path.

After spec approval (`SPEC_APPROVED` or `APPROVED` in the run dir), check `progress.md` for which stage is current:

```bash
python3 ~/.claude/hooks/dev-loop/cli.py continue KEY --repo PATH
```

Requires GitHub remote, `gh` auth, and Atlassian secrets in `~/.config/dev-conductor/secrets.env`. No Jira/GitHub MCP.

Example config uses a native git worktree (`git.isolation: worktree`) and caps concurrent tickets at `queue.max_active: 3`. `treehouse` is opt-in. Eval config sets isolation `none`.

After the user accepts the spec, run `dev-loop approve KEY`. Green is exit 0 and `spec_approved: true`. Then `continue KEY`.
