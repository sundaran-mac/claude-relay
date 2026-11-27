# claude-relay

Long Claude Code sessions get slow, costly and forgetful. **claude-relay hands the work to a
fresh session by itself.** When the context reaches 150K tokens, Claude writes a short handoff
note, the session restarts, and the new session continues from the note.

> Community tool. Not made by, or connected with, Anthropic.

## How it works

1. **130K tokens:** Claude says the context is getting big and avoids starting big new work.
2. **150K tokens:** Claude reaches a safe stop (never in the middle of a commit, push, merge,
   migration or deploy) and waits for running subagents and background jobs.
3. Claude writes a handoff note: what is done, what is next, open work, decisions, watch outs.
4. Claude saves the first prompt for the next session, and the session ends.
5. A fresh session starts in the same terminal, with your same flags, and continues from the note.

You keep typing `claude` as usual. Your own settings, hooks and skills stay as they are.

## Install

Needs macOS or Linux, Claude Code, `python3`, and zsh or bash.

```sh
git clone https://github.com/sundaran-mac/claude-relay.git
cd claude-relay
./install.sh
```

Then open a new terminal and run `claude`.

The installer:

| Step | What changes |
|---|---|
| Copies the code | `~/.claude/claude-relay/` |
| Adds a skill | `~/.claude/skills/claude-relay/SKILL.md` |
| Adds three hooks | `~/.claude/settings.json` (a backup is saved first; other entries are kept) |
| Adds the restart loop | one marked block in `~/.zshrc` or `~/.bashrc` |

Running it again is safe: it updates the files and adds nothing twice.
**Update:** `git pull && ./install.sh`.

## Settings

Set these in your shell startup file, before the claude-relay block:

```sh
export CLAUDE_RELAY_WARN=130000    # the warning level, in tokens
export CLAUDE_RELAY_CLEAR=150000   # the handoff level, in tokens
```

## Handoff notes

Notes are saved in `~/.claude/claude-relay/handoff/`. You can read and edit them. You can also
ask for a handoff any time: say "save a handoff and restart fresh".

## Without the terminal loop

The automatic restart needs the `claude` command from a zsh or bash terminal. In the VS Code
extension or the desktop app, Claude still writes the note at 150K, then asks you to type
`/clear`. The new session finds the note by itself.

## Good to know

- **Flags:** the fresh session keeps your flags (for example `--model` or
  `--dangerously-skip-permissions`). It drops your first prompt and any `--continue` or
  `--resume`, so it really starts fresh. For a flag not known to the loop that takes a value,
  write it as `--flag=value`.
- **Safety:** the hook only ends the exact session that saved the prompt, and never while
  background jobs run. If it cannot confirm the session, it ends nothing and shows
  "Type /exit": the loop then starts the fresh session.
- **A `claude` alias:** if your alias only points at the binary, the loop takes it over. An
  alias with arguments turns the loop off; set `CLAUDE_RELAY_BIN=/path/to/claude` and put the
  arguments in Claude Code's settings instead.
- **One-shot runs** (`claude -p ...`) never loop.
- The loop restarts at most 20 times per `claude` command.

## Uninstall

```sh
./uninstall.sh            # keeps your handoff notes
./uninstall.sh --purge    # removes the notes too
```

## Tests

```sh
python3 -m unittest discover -s tests
bash tests/test_install.sh
```

Both run in a temp home folder and never touch your real `~/.claude`.

## License

MIT
