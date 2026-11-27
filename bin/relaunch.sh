#!/bin/sh
# claude-relay: saves the first prompt for the next fresh session.
# Claude runs it when the context is big, with the prompt on stdin:
#   ~/.claude/claude-relay/bin/relaunch.sh <<'END'
#   Continue from ~/.claude/claude-relay/handoff/<note>.md, section "Next, in order".
#   END
# The claude() shell loop reads the saved prompt when this session ends.
set -eu
id="${CLAUDE_RELAY_ID:-}"
if [ -z "$id" ]; then
  echo "NO_WRAPPER: this session was not started by the claude-relay shell loop. Ask the user to /clear instead." >&2
  exit 2
fi
case "$id" in *[!A-Za-z0-9-]*) echo "bad CLAUDE_RELAY_ID" >&2; exit 2 ;; esac
prompt=$(cat)
if [ -z "$(printf '%s' "$prompt" | tr -d '[:space:]')" ]; then
  echo "EMPTY: give the next prompt on stdin" >&2
  exit 1
fi
dir="$(cd "$(dirname "$0")/.." && pwd)/prompts"
mkdir -p "$dir"
tmp="$dir/.$id.$$"
printf '%s\n' "$prompt" > "$tmp"
mv "$tmp" "$dir/$id.prompt"
echo "SAVED: the session restarts fresh when this turn ends (after background jobs finish)."
