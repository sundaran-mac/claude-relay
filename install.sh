#!/usr/bin/env bash
# claude-relay installer. Safe to run again: it updates the files and adds nothing twice.
#   ./install.sh                 install for your login shell (zsh or bash)
#   ./install.sh --rc <file>     add the shell loop to this file instead
set -euo pipefail

src="$(cd "$(dirname "$0")" && pwd)"
dest="$HOME/.claude/claude-relay"
skill="$HOME/.claude/skills/claude-relay"
settings="$HOME/.claude/settings.json"
rc=""

while [ $# -gt 0 ]; do
  case "$1" in
    --rc) rc="${2:?--rc needs a file}"; shift 2 ;;
    -h|--help) sed -n '2,4p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

case "$(uname -s)" in
  Darwin|Linux) ;;
  *) echo "claude-relay supports macOS and Linux only." >&2; exit 1 ;;
esac
command -v python3 >/dev/null || { echo "python3 is needed. Install it, then run this again." >&2; exit 1; }
command -v claude >/dev/null || echo "Note: the 'claude' command was not found on PATH. Install Claude Code too."

if [ -z "$rc" ]; then
  case "$(basename "${SHELL:-}")" in
    zsh) rc="$HOME/.zshrc" ;;
    bash) rc="$HOME/.bashrc" ;;
    *) echo "Your shell is ${SHELL:-unknown}. Run again with --rc <file> for a zsh or bash startup file." >&2; exit 1 ;;
  esac
fi

echo "1/4 Copy files to $dest"
mkdir -p "$dest/hooks" "$dest/bin" "$dest/shell" "$dest/handoff" "$dest/prompts" "$dest/state"
cp "$src/hooks/context-size.py" "$dest/hooks/"
cp "$src/bin/relaunch.sh" "$dest/bin/"
cp "$src/shell/claude-relay.sh" "$dest/shell/"
chmod +x "$dest/hooks/context-size.py" "$dest/bin/relaunch.sh"

echo "2/4 Install the skill to $skill"
mkdir -p "$skill"
cp "$src/skills/claude-relay/SKILL.md" "$skill/"

echo "3/4 Add the hooks to $settings (your other settings stay as they are)"
python3 -I "$src/lib/settings.py" add "$settings" "$dest/hooks/context-size.py"

echo "4/4 Add the restart loop to $rc"
start='# >>> claude-relay >>>'
if [ -f "$rc" ] && grep -qF "$start" "$rc"; then
  echo "    already there"
else
  {
    printf '\n%s\n' "$start"
    printf '%s\n' '[ -f "$HOME/.claude/claude-relay/shell/claude-relay.sh" ] && . "$HOME/.claude/claude-relay/shell/claude-relay.sh"'
    printf '%s\n' '# <<< claude-relay <<<'
  } >> "$rc"
fi

cat <<EOF

Done. Open a new terminal (or run: source $rc), then start Claude as usual with: claude
At ${CLAUDE_RELAY_CLEAR:-150000} tokens Claude saves a handoff note and continues in a fresh session.
Handoff notes: $dest/handoff
Remove it any time with: ./uninstall.sh
EOF
