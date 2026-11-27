#!/usr/bin/env bash
# Tests install.sh, uninstall.sh and the shell restart loop, in a temp HOME.
# A fake `claude` command stands in for Claude Code. Run: bash tests/test_install.sh
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/home"
mkdir -p "$HOME/.claude" "$tmp/bin"
fail() { echo "FAIL: $*" >&2; exit 1; }

# Existing user settings and rc file must survive.
cat > "$HOME/.claude/settings.json" <<'EOF'
{"model": "opus", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "my-own-hook.sh"}]}]}}
EOF
echo 'export MY_THING=1' > "$HOME/.zshrc"

SHELL=/bin/zsh bash "$root/install.sh" >/dev/null
SHELL=/bin/zsh bash "$root/install.sh" >/dev/null   # second run adds nothing twice

python3 -I - "$HOME/.claude/settings.json" <<'EOF'
import json, sys
s = json.load(open(sys.argv[1]))
assert s['model'] == 'opus', s
cmds = [h['command'] for e in s['hooks'].values() for g in e for h in g['hooks']]
assert 'my-own-hook.sh' in cmds, cmds
ours = [c for c in cmds if 'claude-relay/hooks/context-size.py' in c]
assert len(ours) == 3, ours
EOF
[ "$(grep -c '# >>> claude-relay >>>' "$HOME/.zshrc")" = 1 ] || fail "rc block missing or twice"
grep -q 'MY_THING' "$HOME/.zshrc" || fail "rc lost user lines"
[ -f "$HOME/.claude/skills/claude-relay/SKILL.md" ] || fail "skill not installed"
echo "ok install"

# The fake claude logs its arguments. On the first run it saves a next prompt,
# the way relaunch.sh does when the context is big.
cat > "$tmp/bin/claude" <<EOF
#!/bin/sh
printf '%s|' "\$@" >> "$tmp/calls"; echo >> "$tmp/calls"
p="\$HOME/.claude/claude-relay/prompts/\$CLAUDE_RELAY_ID.prompt"
[ -f "$tmp/once" ] || { touch "$tmp/once"; echo "Continue from the note" > "\$p"; }
exit 0
EOF
chmod +x "$tmp/bin/claude"

for sh in zsh bash; do
  command -v "$sh" >/dev/null || { echo "skip $sh (not installed)"; continue; }
  rm -f "$tmp/calls" "$tmp/once"
  PATH="$tmp/bin:$PATH" "$sh" -c '. "$HOME/.claude/claude-relay/shell/claude-relay.sh"; claude --model opus --dangerously-skip-permissions -c "first task"'
  expected='--model|opus|--dangerously-skip-permissions|-c|first task|
--model|opus|--dangerously-skip-permissions|Continue from the note|'
  [ "$(cat "$tmp/calls")" = "$expected" ] || fail "$sh loop calls were: $(cat "$tmp/calls")"
  ls "$HOME/.claude/claude-relay/prompts/"*.prompt >/dev/null 2>&1 && fail "$sh left a prompt file"

  # A one-shot print run never loops.
  rm -f "$tmp/calls"; touch "$tmp/once"
  PATH="$tmp/bin:$PATH" "$sh" -c '. "$HOME/.claude/claude-relay/shell/claude-relay.sh"; claude -p "hi"'
  [ "$(wc -l < "$tmp/calls" | tr -d ' ')" = 1 ] || fail "$sh print mode looped"

  # An alias to the real binary is replaced by the loop.
  rm -f "$tmp/calls" "$tmp/once"
  "$sh" -c "alias claude='$tmp/bin/claude'"'; . "$HOME/.claude/claude-relay/shell/claude-relay.sh"; claude "go"'
  [ "$(wc -l < "$tmp/calls" | tr -d ' ')" = 2 ] || fail "$sh alias case: $(cat "$tmp/calls")"
  echo "ok loop in $sh"
done

bash "$root/uninstall.sh" >/dev/null
python3 -I - "$HOME/.claude/settings.json" <<'EOF'
import json, sys
s = json.load(open(sys.argv[1]))
cmds = [h['command'] for e in s['hooks'].values() for g in e for h in g['hooks']]
assert cmds == ['my-own-hook.sh'], cmds
assert s['model'] == 'opus'
EOF
grep -q 'claude-relay' "$HOME/.zshrc" && fail "rc block not removed"
grep -q 'MY_THING' "$HOME/.zshrc" || fail "uninstall lost user lines"
[ -d "$HOME/.claude/skills/claude-relay" ] && fail "skill not removed"
echo "ok uninstall"
echo "ALL PASS"
