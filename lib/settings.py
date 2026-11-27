#!/usr/bin/env python3
"""Add or remove the claude-relay hooks in a Claude Code settings.json.

Usage: python3 -I lib/settings.py add|remove <settings.json> <hook script path>

Only entries whose command points at the claude-relay hook are touched. Every other
hook and setting is kept as it is. A backup is written before any change.
"""
import json
import os
import shutil
import sys
import time

EVENTS = {'UserPromptSubmit': None, 'Stop': None, 'SessionStart': 'startup|clear'}
MARK = 'claude-relay/hooks/context-size.py'


def ours(hook):
    return isinstance(hook, dict) and MARK in str(hook.get('command', ''))


def strip(settings):
    hooks = settings.get('hooks')
    if not isinstance(hooks, dict):
        return
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue
        kept = []
        for g in groups:
            if isinstance(g, dict) and isinstance(g.get('hooks'), list):
                g['hooks'] = [h for h in g['hooks'] if not ours(h)]
                if not g['hooks']:
                    continue
            kept.append(g)
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if not hooks:
        del settings['hooks']


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ('add', 'remove'):
        sys.exit('usage: settings.py add|remove <settings.json> <hook script path>')
    action, path, script = sys.argv[1:]
    settings = {}
    if os.path.exists(path):
        try:
            with open(path) as f:
                settings = json.load(f)
        except ValueError as e:
            sys.exit(f'{path} is not valid JSON ({e}). Fix it first; nothing was changed.')
        if not isinstance(settings, dict):
            sys.exit(f'{path} is not a JSON object. Nothing was changed.')
        backup = f'{path}.bak-claude-relay-{time.strftime("%Y%m%d-%H%M%S")}'
        shutil.copy2(path, backup)
        print(f'Backup: {backup}')
    strip(settings)
    if action == 'add':
        hooks = settings.setdefault('hooks', {})
        if not isinstance(hooks, dict):
            sys.exit(f'"hooks" in {path} is not an object. Nothing was changed.')
        command = f'python3 -I "{script}"'
        for event, matcher in EVENTS.items():
            group = {'hooks': [{'type': 'command', 'command': command, 'timeout': 5}]}
            if matcher:
                group = {'matcher': matcher, **group}
            hooks.setdefault(event, []).append(group)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f'{path}.tmp-claude-relay'
    with open(tmp, 'w') as f:
        json.dump(settings, f, indent=2)
        f.write('\n')
    os.replace(tmp, path)


if __name__ == '__main__':
    main()
