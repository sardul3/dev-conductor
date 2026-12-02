#!/usr/bin/env bash
# Install the Jira-to-PR loop + prompt-enrich + loop agents/skills on this Mac.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
"${ROOT}/claude/prompt-enrich/install.sh"
"${ROOT}/dev-loop/install.sh"
"${ROOT}/claude/install-agents.sh"
echo
echo "dev-conductor installed."
echo "  chat: type /dev-loop in the agent chat. The shell has no /dev-loop command."
echo "  shell: python3 ~/.claude/hooks/dev-loop/cli.py route"
echo "  config: ~/.config/dev-conductor/dev-loop/config.yaml"
