#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DEST="${HOME}/.cursor/skills"
AGENTS="${HOME}/.agents/skills"
RULES="${HOME}/.cursor/rules"
COMMANDS="${HOME}/.cursor/commands"
BIN="${HOME}/.local/bin"
mkdir -p "${DEST}" "${AGENTS}" "${RULES}" "${COMMANDS}" "${BIN}"
for d in "${ROOT}/skills"/*; do
  [[ -d "$d" && -f "$d/SKILL.md" ]] || continue
  name="$(basename "$d")"
  rm -rf "${DEST}/${name}" "${AGENTS}/${name}"
  cp -R "$d" "${DEST}/${name}"
  cp -R "$d" "${AGENTS}/${name}"
  echo "cursor skill ${name}"
done
cp "${ROOT}/cursor/dev-loop/rules/dev-loop.mdc" "${RULES}/dev-loop.mdc"
cp "${ROOT}/cursor/commands/dev-loop.md" "${COMMANDS}/dev-loop.md"
cp "${ROOT}/dev-loop/bin/dev-loop" "${BIN}/dev-loop"
chmod +x "${BIN}/dev-loop"
echo "Cursor port installed."
echo "  command: ${COMMANDS}/dev-loop.md"
echo "  cli: python3 ~/.claude/hooks/dev-loop/cli.py"
echo "  bin: ${BIN}/dev-loop  (put ~/.local/bin on PATH)"
