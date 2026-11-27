---
name: claude-relay
description: Save a handoff note and continue in a fresh session. Use when the claude-relay hook says the context is big, or when the user says "handoff", "fresh session", "save a handoff", "time to clear" or "restart fresh".
---

# claude-relay: hand off to a fresh session

A big context costs more on every turn and recalls less well. So when it gets big,
the work moves to a fresh session through a short handoff note.

The hook `~/.claude/claude-relay/hooks/context-size.py` measures the context:

- **Warn level (default 130K):** say it in one short line. Do not start a big new task.
- **Clear level (default 150K):** run the steps below. The hook message gives the note
  path, the pid and the relay id.

When the user asks for a handoff before that, run the same steps. Note path:
`~/.claude/claude-relay/handoff/<folder name>-<first 8 characters of the session id>.md`.

## Steps

1. **Reach a safe stop.** Finish the current step, or park it. Never stop in the middle of a
   commit, a push, a merge, a database migration or a deploy.
2. **Wait for running work.** If subagents or background jobs still run, let them finish.
3. **Write the handoff note** with the template below. Keep it under 60 lines. Write what the
   next session needs to continue, not the story of this one. Link files; do not copy them.
4. **Restart.**
   - **Automatic (the session was started by the `claude` shell loop):** do not ask the user.
     Save the first prompt for the next session:

     ```sh
     ~/.claude/claude-relay/bin/relaunch.sh <<'END'
     Continue from ~/.claude/claude-relay/handoff/<note>.md. Start with "Next, in order", step 1.
     END
     ```

     The prompt names the note and the next step. If the user gave a standing instruction
     for this work (for example, permission to commit), repeat it in the prompt, because the
     new session does not see this chat. Show the same prompt in the chat in a code block, as
     a backup. Then end the turn. The session restarts by itself.
   - **Manual (`relaunch.sh` prints `NO_WRAPPER`, for example in VS Code or the desktop app):**
     ask "Context is big. Ready to /clear?" with the options "Clear now (Recommended)" and
     "Continue 25K more". Use AskUserQuestion when you have it. Give the first prompt for the
     next session in a code block. After `/clear`, the hook points the new session at the note.
5. **In the new session:** read the note, change its front matter line to `status: picked`,
   and tell the user in one line what comes next.

## Handoff note template

```markdown
---
session_id: <full session id>
pid: <from the hook message>
relay_id: <from the hook message>
cwd: <full path of the working folder>
branch: <git branch, or none>
created: <YYYY-MM-DD HH:MM with time zone>
context_tokens: <from the hook message>
status: open
---
# Handoff: <the goal, in one line>

## Done this session
## Next, in order
## Open work            (branches, pull requests, their state and what they wait on)
## Running or parked jobs   (what, id, how to check)
## Decisions made        (who decided, what)
## Watch outs
```

Keep `cwd` as the exact working folder path: the hook uses it to find notes for that folder.
