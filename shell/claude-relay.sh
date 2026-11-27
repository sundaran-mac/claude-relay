# claude-relay: the restart loop. Sourced from ~/.zshrc or ~/.bashrc by install.sh.
#
# You still type `claude` as usual. When the context gets big, Claude saves a handoff
# note and the first prompt for the next session, and the hook ends the session.
# This loop then starts a fresh session with that prompt, with your same flags.
# No saved prompt means a normal exit, so the loop stops.

# If `claude` is an alias (some installers add one), remember its target and remove the
# alias, because an alias would hide the function below.
if [ -z "${CLAUDE_RELAY_BIN:-}" ]; then
  _claude_relay_alias=$(alias claude 2>/dev/null) || _claude_relay_alias=
  if [ -n "$_claude_relay_alias" ]; then
    _claude_relay_alias=${_claude_relay_alias#alias }
    _claude_relay_alias=${_claude_relay_alias#claude=}
    _claude_relay_alias=${_claude_relay_alias#\'}
    _claude_relay_alias=${_claude_relay_alias%\'}
    case "$_claude_relay_alias" in
      "~/"*) _claude_relay_alias="$HOME/${_claude_relay_alias#\~/}" ;;
    esac
    case "$_claude_relay_alias" in
      *" "*) echo "claude-relay: 'claude' is an alias with arguments, so the restart loop is off. See the README." >&2 ;;
      *) CLAUDE_RELAY_BIN=$_claude_relay_alias; unalias claude 2>/dev/null ;;
    esac
  fi
  unset _claude_relay_alias
fi

_claude_relay_run() {
  if [ -n "${CLAUDE_RELAY_BIN:-}" ]; then
    "$CLAUDE_RELAY_BIN" "$@"
  else
    command claude "$@"
  fi
}

# "function name {" form, so zsh does not expand a leftover alias while defining it.
function claude {
  # Inside a relay session already, or a one-shot print run: no loop.
  if [ -n "${CLAUDE_RELAY_ID:-}" ]; then _claude_relay_run "$@"; return; fi
  local a
  for a in "$@"; do
    case "$a" in -p|--print|-h|--help|-v|--version) _claude_relay_run "$@"; return ;; esac
  done

  local id="$(date +%s)-$$-$RANDOM" n=0 rc next skip=0
  local f="${CLAUDE_RELAY_HOME:-$HOME/.claude/claude-relay}/prompts/$id.prompt"
  CLAUDE_RELAY_ID=$id _claude_relay_run "$@"
  rc=$?
  if [ ! -s "$f" ]; then rm -f -- "$f"; return $rc; fi

  # Keep the flags for the next session. Drop the first prompt, and drop the flags
  # that would reopen the old session instead of a fresh one.
  local -a keep
  keep=()
  for a in "$@"; do
    if [ "$skip" = 1 ]; then keep+=("$a"); skip=0; continue; fi
    if [ "$skip" = 2 ]; then skip=0; case "$a" in -*) ;; *) continue ;; esac; fi
    case "$a" in
      -c|--continue|--fork-session) ;;
      -r|--resume|--session-id) skip=2 ;;
      --resume=*|--session-id=*) ;;
      --model|--permission-mode|--settings|--setting-sources|--agent|--agents|--fallback-model|\
      --append-system-prompt|--system-prompt|--mcp-config|--add-dir|--plugin-dir|\
      --allowedTools|--allowed-tools|--disallowedTools|--disallowed-tools)
        keep+=("$a"); skip=1 ;;
      -*) keep+=("$a") ;;
      *) ;;
    esac
  done

  while [ -s "$f" ] && [ "$n" -lt 20 ]; do
    next=$(cat -- "$f"); rm -f -- "$f"; n=$((n + 1))
    printf '\033[33mclaude-relay: fresh session %s, starting with the saved handoff prompt.\033[0m\n' "$n"
    CLAUDE_RELAY_ID=$id _claude_relay_run "${keep[@]}" "$next"
    rc=$?
  done
  rm -f -- "$f"
  return $rc
}
