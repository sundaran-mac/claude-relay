"""Tests for hooks/context-size.py. Run: python3 -m unittest discover -s tests

Every test runs the hook with HOME set to a temp folder, so the hook can never find a
real Claude Code session record and never ends a real process.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class HookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, 'home')
        self.relay = os.path.join(self.home, '.claude', 'claude-relay')
        for d in ('hooks', 'bin', 'prompts', 'handoff'):
            os.makedirs(os.path.join(self.relay, d))
        shutil.copy(os.path.join(ROOT, 'hooks', 'context-size.py'), os.path.join(self.relay, 'hooks'))
        shutil.copy(os.path.join(ROOT, 'bin', 'relaunch.sh'), os.path.join(self.relay, 'bin'))
        self.transcript = os.path.join(self.tmp, 't.jsonl')

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def context(self, tokens):
        line = {'type': 'assistant', 'timestamp': '2099-01-01T00:00:00Z',
                'message': {'model': 'x', 'usage': {'input_tokens': 10, 'cache_read_input_tokens': tokens - 10,
                                                    'cache_creation_input_tokens': 0}}}
        with open(self.transcript, 'a') as f:
            f.write(json.dumps({'type': 'user', 'message': 'hi'}) + '\n' + json.dumps(line) + '\n')

    def run_hook(self, event, rid='', **extra):
        inp = {'hook_event_name': event, 'session_id': 'abcdef1234567890',
               'transcript_path': self.transcript, 'cwd': '/work/my-app', **extra}
        env = {'HOME': self.home, 'PATH': os.environ['PATH']}
        if rid:
            env['CLAUDE_RELAY_ID'] = rid
        r = subprocess.run(['python3', '-I', os.path.join(self.relay, 'hooks', 'context-size.py')],
                           input=json.dumps(inp), capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def test_small_context_is_silent(self):
        self.context(50000)
        self.assertIsNone(self.run_hook('UserPromptSubmit'))
        self.assertIsNone(self.run_hook('Stop'))

    def test_warn_once_then_clear(self):
        self.context(131000)
        msg = self.run_hook('UserPromptSubmit')['hookSpecificOutput']['additionalContext']
        self.assertIn('CONTEXT SIZE 131K', msg)
        self.assertIsNone(self.run_hook('UserPromptSubmit'))
        self.context(151000)
        msg = self.run_hook('UserPromptSubmit')['hookSpecificOutput']['additionalContext']
        self.assertIn('over the 150K clear level', msg)

    def test_clear_without_loop_asks_the_user(self):
        self.context(160000)
        msg = self.run_hook('UserPromptSubmit')['hookSpecificOutput']['additionalContext']
        self.assertIn('Ready to /clear?', msg)
        self.assertNotIn('AUTOMATIC RESTART', msg)
        self.assertIn(os.path.join(self.relay, 'handoff', 'my-app-abcdef12.md'), msg)

    def test_clear_with_loop_saves_the_prompt(self):
        self.context(160000)
        msg = self.run_hook('UserPromptSubmit', rid='123-45-678')['hookSpecificOutput']['additionalContext']
        self.assertIn('AUTOMATIC RESTART', msg)
        self.assertIn(os.path.join(self.relay, 'bin', 'relaunch.sh'), msg)
        self.assertIn('relay_id: 123-45-678', msg)

    def test_stop_blocks_once_per_25k(self):
        self.context(160000)
        self.assertEqual(self.run_hook('Stop')['decision'], 'block')
        self.assertIsNone(self.run_hook('Stop'))
        self.context(186000)
        self.assertEqual(self.run_hook('Stop')['decision'], 'block')

    def test_stop_never_loops_or_interrupts_jobs(self):
        self.context(160000)
        self.assertIsNone(self.run_hook('Stop', stop_hook_active=True))
        self.assertIsNone(self.run_hook('Stop', background_tasks=[{'id': 'x'}]))

    def test_subagents_are_skipped(self):
        self.context(160000)
        self.assertIsNone(self.run_hook('Stop', agent_id='sub1'))

    def test_compact_resets(self):
        self.context(160000)
        with open(self.transcript, 'a') as f:
            f.write(json.dumps({'type': 'system', 'subtype': 'compact_boundary',
                                'compactMetadata': {'postTokens': 20000}}) + '\n')
        self.assertIsNone(self.run_hook('UserPromptSubmit'))

    def test_saved_prompt_without_session_record_never_kills(self):
        self.context(160000)
        with open(os.path.join(self.relay, 'prompts', '123-45-678.prompt'), 'w') as f:
            f.write('continue\n')
        out = self.run_hook('Stop', rid='123-45-678')
        self.assertIn('Type /exit', out['systemMessage'])

    def test_relaunch_script(self):
        script = os.path.join(self.relay, 'bin', 'relaunch.sh')
        env = {'HOME': self.home, 'PATH': os.environ['PATH']}
        r = subprocess.run(['sh', script], input='next', capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 2)
        self.assertIn('NO_WRAPPER', r.stderr)
        env['CLAUDE_RELAY_ID'] = '123-45-678'
        r = subprocess.run(['sh', script], input='  ', capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 1)
        r = subprocess.run(['sh', script], input='Continue from note', capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(self.relay, 'prompts', '123-45-678.prompt')) as f:
            self.assertEqual(f.read(), 'Continue from note\n')
        env['CLAUDE_RELAY_ID'] = '../evil'
        r = subprocess.run(['sh', script], input='x', capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 2)

    def write_note(self, relay_id='', cwd='/work/my-app', status='open'):
        path = os.path.join(self.relay, 'handoff', 'my-app-abcdef12.md')
        with open(path, 'w') as f:
            f.write(f'---\nrelay_id: {relay_id}\ncwd: {cwd}\nstatus: {status}\n---\n# Handoff\n')
        return path

    def test_session_start_finds_own_note(self):
        path = self.write_note(relay_id='123-45-678')
        out = self.run_hook('SessionStart', rid='123-45-678', source='startup')
        self.assertIn(f'continues from {path}', out['hookSpecificOutput']['additionalContext'])

    def test_session_start_mentions_folder_notes(self):
        self.write_note()
        out = self.run_hook('SessionStart', source='startup')
        self.assertIn('open handoff notes', out['hookSpecificOutput']['additionalContext'])

    def test_session_start_ignores_picked_notes(self):
        self.write_note(status='picked')
        self.assertIsNone(self.run_hook('SessionStart', source='startup'))


if __name__ == '__main__':
    unittest.main()
