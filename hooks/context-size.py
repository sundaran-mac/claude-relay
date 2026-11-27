#!/usr/bin/env python3
"""claude-relay: the context-size hook.

Every turn re-reads the whole context. A big context costs more on each turn and
recalls less well. This hook measures the live context from the transcript and:

  WARN  (default 130K): on UserPromptSubmit, adds one short reminder (again every +20K).
  CLEAR (default 150K): on UserPromptSubmit and Stop, tells Claude to reach a safe stop,
        write a handoff note and save the first prompt for the next session.
  RESTART: when the session was started by the claude() shell loop (env CLAUDE_RELAY_ID),
        and Claude has saved the next prompt, the next Stop with no background job ends
        the session. The loop then starts a fresh session with that prompt.
        Without the loop (VS Code, desktop app), Claude asks the user to /clear instead.
  SessionStart: points the new session at its handoff note.

Subagents are skipped. A hook must never break the session, so every error is ignored.
Limits: CLAUDE_RELAY_WARN and CLAUDE_RELAY_CLEAR (in tokens).
"""
import datetime
import glob
import json
import os
import subprocess
import sys

WARN = int(os.environ.get('CLAUDE_RELAY_WARN', 130000))
CLEAR = int(os.environ.get('CLAUDE_RELAY_CLEAR', 150000))
AGAIN = 25000  # the clear message repeats after this many more tokens ("Continue 25K more")
HOME = os.path.expanduser('~')
RELAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the install folder
STATE = os.path.join(RELAY, 'state')
HANDOFF = os.path.join(RELAY, 'handoff')
PROMPTS = os.path.join(RELAY, 'prompts')
RELAUNCH = os.path.join(RELAY, 'bin', 'relaunch.sh')
SKILL = '~/.claude/skills/claude-relay/SKILL.md'
RID = os.environ.get('CLAUDE_RELAY_ID', '')


def valid_rid():
    return bool(RID) and RID.replace('-', '').isalnum()


def clear_steps(note, saved, pid):
    head = (f'Follow the claude-relay skill ({SKILL}). '
            '(1) Finish the current step or reach a safe stop. Never stop in the middle of a commit, '
            'push, merge, database migration or deploy. '
            '(2) If subagents or background jobs still run, wait for them to finish first. '
            f'(3) Write the handoff note to {note} with the template in the skill. '
            f'Use pid: {pid or "unknown"} and relay_id: {RID or "none"} in its front matter. '
            f'Handoff note exists now: {"yes" if saved else "no"}. ')
    if valid_rid():
        return head + (
            'AUTOMATIC RESTART: do not ask the user anything. '
            f'(4) Save the first prompt for the next session: run {RELAUNCH} with the prompt on stdin in a '
            "quoted heredoc (<<'END' ... END). The prompt says to continue from the handoff note path above, "
            'and names the next step. Also show that prompt in the chat in a code block, as a backup. '
            '(5) End the turn. The session then restarts fresh with that prompt. '
            f'If relaunch.sh prints NO_WRAPPER, use the manual flow instead: {ask_steps()}')
    return head + '(4) ' + ask_steps()


def ask_steps():
    return ('Ask the user "Context is big. Ready to /clear?" (use AskUserQuestion if you have it; load it '
            'with ToolSearch "select:AskUserQuestion" if it is deferred). Options: "Clear now (Recommended): '
            'type /clear and the new session reads the handoff note" and '
            f'"Continue {AGAIN // 1000}K more". Give the first prompt for the next session in a code block.')


def out(obj):
    print(json.dumps(obj))
    sys.exit(0)


def last_context(path):
    """Tokens the last main-thread call read: input + cache read + cache write."""
    size = os.path.getsize(path)
    for want in (512 * 1024, 4 * 1024 * 1024):
        with open(path, 'rb') as f:
            f.seek(max(0, size - want))
            lines = f.read().decode('utf-8', 'ignore').splitlines()
        if size > want:
            lines = lines[1:]  # the first line may be cut
        for line in reversed(lines):
            if '"compact_boundary"' in line:
                try:
                    return json.loads(line)['compactMetadata']['postTokens'], None
                except (ValueError, KeyError, TypeError):
                    continue
            if '"usage"' not in line or '"assistant"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            m = d.get('message') or {}
            u = m.get('usage') or {}
            if d.get('type') != 'assistant' or d.get('isSidechain') or m.get('model') == '<synthetic>':
                continue
            n = (u.get('input_tokens', 0) + u.get('cache_read_input_tokens', 0)
                 + u.get('cache_creation_input_tokens', 0))
            if n > 0:
                return n, d.get('timestamp')
        if size <= want:
            break
    return None, None


def claude_pid():
    """The pid of the claude process that runs this hook (walks up the parent chain)."""
    p = os.getppid()
    for _ in range(8):
        try:
            r = subprocess.run(['ps', '-o', 'ppid=,comm=', '-p', str(p)],
                               capture_output=True, text=True, timeout=2).stdout.split(None, 1)
        except (OSError, subprocess.SubprocessError):
            return ''
        if len(r) < 2:
            return ''
        if os.path.basename(r[1].strip()).startswith('claude'):
            return str(p)
        p = int(r[0])
    return ''


def front(path):
    meta = {}
    try:
        with open(path, errors='ignore') as f:
            if f.readline().strip() != '---':
                return meta
            for line in f:
                if line.strip() == '---':
                    break
                k, _, v = line.partition(':')
                meta[k.strip()] = v.strip()
    except OSError:
        pass
    return meta


def owns_session(pid, sid):
    """True only when Claude Code's own record says this pid runs this session id.
    If the record is missing or different, the hook never ends the process."""
    try:
        with open(os.path.join(HOME, '.claude', 'sessions', f'{pid}.json')) as f:
            return bool(sid) and json.load(f).get('sessionId') == sid
    except (OSError, ValueError, AttributeError):
        return False


def relaunch(inp):
    """If Claude saved a next prompt for this shell loop, end this session so the loop restarts it."""
    if not valid_rid() or not os.path.isfile(os.path.join(PROMPTS, f'{RID}.prompt')):
        return
    if inp.get('background_tasks'):
        return  # never end running jobs; the next Stop tries again
    pid = claude_pid()
    if not pid or not owns_session(pid, inp.get('session_id', '')):
        out({'systemMessage': 'claude-relay: handoff saved. Type /exit and a fresh session starts with it.'})
    # Detached, so this hook returns first and the turn is saved before the session ends.
    subprocess.Popen(['/bin/sh', '-c', f'sleep 1; kill -TERM {pid}'], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out({'systemMessage': 'claude-relay: restarting fresh with the saved handoff prompt.'})


def session_start(inp):
    source = inp.get('source')
    if source not in ('clear', 'startup'):
        return
    pid, cwd = claude_pid(), inp.get('cwd', '')
    now = datetime.datetime.now().timestamp()
    mine, nearby = [], []
    for p in sorted(glob.glob(os.path.join(HANDOFF, '*.md')), key=os.path.getmtime):
        m = front(p)
        if m.get('status') != 'open' or now - os.path.getmtime(p) > 86400:
            continue
        if source == 'startup' and valid_rid() and m.get('relay_id') == RID:
            mine.append(p)
        elif source == 'clear' and pid and m.get('pid') == pid:
            mine.append(p)
        elif m.get('cwd') == cwd:
            nearby.append(p)
    if mine:
        msg = (f'HANDOFF: this session continues from {mine[-1]}. Read it first, then change its '
               'front matter line to "status: picked". Tell the user in one line what is next.')
    elif nearby:
        msg = ('HANDOFF: open handoff notes from the last 24 hours for this folder: '
               + ', '.join(nearby[-3:]) + '. Mention them in one line. Read one only if the user asks.')
    else:
        return
    out({'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': msg}})


def clean_old_state():
    now = datetime.datetime.now().timestamp()
    for f in glob.glob(os.path.join(STATE, '*.json')):
        if now - os.path.getmtime(f) > 2 * 86400:
            os.remove(f)


def main():
    try:
        inp = json.load(sys.stdin)
    except ValueError:
        return
    if inp.get('agent_id'):
        return  # subagents have their own context and end on their own
    event, sid = inp.get('hook_event_name'), inp.get('session_id', '')
    if event == 'SessionStart':
        return session_start(inp)
    if event == 'Stop':
        relaunch(inp)
    path = inp.get('transcript_path') or ''
    if not sid or not os.path.isfile(path):
        return
    ctx, ts = last_context(path)
    if not ctx:
        return
    os.makedirs(STATE, exist_ok=True)
    sfile = os.path.join(STATE, f'{os.path.basename(sid)}.json')
    if ctx < WARN:
        if os.path.exists(sfile):
            os.remove(sfile)  # re-arm after /compact
        return
    try:
        with open(sfile) as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    k = ctx // 1000
    folder = os.path.basename(inp.get('cwd', '').rstrip('/')) or 'session'
    note = os.path.join(HANDOFF, f'{folder}-{sid[:8]}.md')

    if event == 'UserPromptSubmit':
        cold = ''
        if ts:
            then = datetime.datetime.fromisoformat(ts.replace('Z', '+00:00'))
            if (datetime.datetime.now(datetime.timezone.utc) - then).total_seconds() > 3600:
                cold = (' The prompt cache expired (idle over 1 hour), so this turn re-reads the whole '
                        'context at full price: a good moment to clear.')
        if ctx < CLEAR:
            if ctx < st.get('warn_at', 0) + 20000:
                return
            st['warn_at'] = ctx
            msg = (f'CONTEXT SIZE {k}K (warn {WARN // 1000}K, clear at {CLEAR // 1000}K). Say it in one short '
                   f'line at the top. Plan a safe stop soon; do not start a big new task in this session.{cold}')
        else:
            if ctx < st.get('clear_at', 0) + AGAIN:
                return
            st['clear_at'] = ctx
            msg = (f'CONTEXT SIZE {k}K, over the {CLEAR // 1000}K clear level. '
                   f'{clear_steps(note, os.path.exists(note), claude_pid())}{cold}')
        with open(sfile, 'w') as f:
            json.dump(st, f)
        out({'hookSpecificOutput': {'hookEventName': 'UserPromptSubmit', 'additionalContext': msg}})

    if event == 'Stop' and ctx >= CLEAR:
        if inp.get('stop_hook_active') or inp.get('background_tasks'):
            return  # never loop, never interrupt running jobs
        if ctx < st.get('stop_at', 0) + AGAIN:
            return
        st['stop_at'] = ctx
        with open(sfile, 'w') as f:
            json.dump(st, f)
        clean_old_state()
        reason = (f'CONTEXT SIZE {k}K (clear level {CLEAR // 1000}K). '
                  f'{clear_steps(note, os.path.exists(note), claude_pid())}')
        out({'decision': 'block', 'reason': reason,
             'systemMessage': f'claude-relay: context {k}K. Claude will save a handoff note and start fresh.'})


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        pass  # a hook must never break the session
    sys.exit(0)
