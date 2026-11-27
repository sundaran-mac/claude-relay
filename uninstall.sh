#!/usr/bin/env bash
# claude-relay uninstaller. Removes the hooks, the skill, the shell loop and the code.
# Your handoff notes are kept unless you pass --purge.
#   ./uninstall.sh [--rc <file>] [--purge]
set -euo pipefail

src="$(cd "$(dirname "$0")" && pwd)"
dest="$HOME/.claude/claude-relay"
settings="$HOME/.claude/settings.json"
purge=0
rcs=("$HOME/.zshrc" "$HOME/.bashrc")

while [ $# -gt 0 ]; do
  case "$1" in
    --rc) rcs=("${2:?--rc needs a file}"); shift 2 ;;
    --purge) purge=1; shift ;;
    -h|--help) sed -n '2,4p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

if [ -f "$settings" ]; then
  echo "Remove the hooks from $settings"
  python3 -I "$src/lib/settings.py" remove "$settings" "$dest/hooks/context-size.py"
fi

for rc in "${rcs[@]}"; do
  if [ -f "$rc" ] && grep -qF '# >>> claude-relay >>>' "$rc"; then
    echo "Remove the restart loop from $rc"
    tmp="$rc.tmp-claude-relay"
    awk '/^# >>> claude-relay >>>$/{skip=1; next} /^# <<< claude-relay <<<$/{skip=0; next} !skip' "$rc" > "$tmp"
    cat "$tmp" > "$rc" && rm -f "$tmp"
  fi
done

echo "Remove the skill and the code"
rm -rf "$HOME/.claude/skills/claude-relay"
rm -rf "$dest/hooks" "$dest/bin" "$dest/shell" "$dest/prompts" "$dest/state"
if [ "$purge" = 1 ]; then
  rm -rf "$dest"
else
  [ -d "$dest/handoff" ] && echo "Kept your handoff notes in $dest/handoff (use --purge to remove them)."
fi
echo "Done. Open a new terminal so the plain claude command is back."
