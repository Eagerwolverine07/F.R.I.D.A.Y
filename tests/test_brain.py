"""The brain only practises: whatever it does or fails to do, the ask before it is over and untouched, and its card is written down."""
import json, os, subprocess, sys, time, unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import MagicMock, patch

import atticus
from tests import brain_practice, scratch_dir

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARD = {'want': 'music', 'worker': 'music', 'size': 'simple', 'reply': 'short', 'sure': True}


class Practice(unittest.TestCase):
    def setUp(self):
        self.dir = scratch_dir(self)
        env = patch.dict(os.environ); env.start(); self.addCleanup(env.stop); os.environ.pop('ATTICUS_COMMIT', None)
        self.turn = {'id': 'a1', '_brain': 'the ask', 'reply': 'Playing.', '_monotonic': time.monotonic()}

    def start(self, turn=None):
        with patch.object(atticus.subprocess, 'Popen') as popen: brain_practice(turn or self.turn, 'chat', 'completed')
        return popen

    def test_runs_apart_from_the_ask(self):
        popen = self.start()
        self.assertEqual(popen.call_args.args[0][1:], [atticus.ME, '--decide']); self.assertTrue(popen.call_args.kwargs['start_new_session'])
        popen.return_value.wait.assert_not_called(); popen.return_value.communicate.assert_not_called()
        self.assertEqual(json.loads(popen.return_value.stdin.write.call_args.args[0]), {'ask': 'ask-a1', 'text': 'the ask', 'route': 'chat', 'outcome': 'completed', 'said': 8})

    def test_not_for_reflexes_nor_words_she_had_not_finished(self):
        self.start({'id': 'a1', 'reply': 'x'}).assert_not_called()
        os.environ['ATTICUS_COMMIT'] = str(self.dir / 'commit')
        self.start().assert_not_called()
        (self.dir / 'commit').touch(); self.start().assert_called_once()

    def test_a_failure_to_start_is_noted_and_goes_no_further(self):
        with patch.object(atticus.subprocess, 'Popen', side_effect=OSError('full')), patch.object(atticus, 'task_problem') as problem: brain_practice(self.turn, 'chat', 'completed')
        self.assertIn('could not practise on ask-a1', problem.call_args.args[0])

    def test_every_finished_ask_is_practised_once(self):
        with patch.object(atticus, 'brain_practice') as practice:
            atticus.route_log(self.turn, 'agent', 'handed_off'); atticus.route_log(self.turn, 'agent', 'handed_off')
        practice.assert_called_once_with(self.turn, 'agent', 'handed_off')

    def test_card_is_written_beside_what_happened(self):
        row = {'ask': 'ask-a1', 'text': 'the ask', 'route': 'chat', 'outcome': 'completed', 'said': 8}
        with patch.object(atticus, 'brain_decide', return_value={'card': CARD, 'why': '', 'secs': .7}) as decide: atticus.brain_write(dict(row))
        decide.assert_called_once_with('the ask')
        with patch.object(atticus, 'brain_decide', return_value={'card': None, 'why': 'claude gave no answer'}): atticus.brain_write(dict(row))
        rows = [json.loads(l) for l in (self.dir / 'decisions.jsonl').read_text().splitlines()]
        self.assertEqual([r['card'] for r in rows], [CARD, None]); self.assertEqual(rows[1]['why'], 'claude gave no answer')
        self.assertEqual(rows[0]['ask'], 'ask-a1'); self.assertEqual(rows[0]['route'], 'chat'); self.assertNotIn('text', rows[0])

    def test_two_turns_go_along_and_no_thinking_first(self):
        text = atticus.brain_ask('now', [{'q': q, 'a': 'ok'} for q in ('one', 'two', 'three')])
        self.assertNotIn('one', text); self.assertIn('They said: two', text); self.assertIn('They said: three', text)
        with patch.object(atticus, 'meeting_process', side_effect=lambda *a: self.assertEqual(os.environ['MAX_THINKING_TOKENS'], '0') or MagicMock(stdout=MagicMock(__iter__=lambda s: iter(()))) ) as start:
            os.environ['MAX_THINKING_TOKENS'] = '9'; atticus.brain_decide('x')
        start.assert_called_once()

    def test_missing_claude_is_an_answer_not_a_crash(self):
        with patch.object(atticus, 'meeting_process', side_effect=FileNotFoundError()): got = atticus.brain_decide('x')
        self.assertIsNone(got['card']); self.assertIn('did not start', got['why'])


class WholeAsk(unittest.TestCase):
    """main() itself, with only Claude's run replaced."""
    def ask(self, prefs=None, client='claude'):
        self.dir = scratch_dir(self); prefs = {'screen': 'never', 'instant': False, **(prefs or {})}
        turns = [{'t': time.time(), 'q': 'who is she', 'a': 'A singer.'}]
        def run(*a, **k): run.brain = atticus.TURN.get('_brain'); return 'Done.', 0, []
        run.ok, run.work, run.ran, run.cmds, run.why, run.handoff, run.handoffs, run.observed = True, False, [], [], '', None, [], []
        fakes = dict(run=run, fast=MagicMock(return_value=None, failed=None), osa=MagicMock(return_value=''), ping=MagicMock(), front=lambda: ('', ''), recent=lambda: turns, licensed=lambda: True,
                     screens=lambda *a: [], describe=lambda *a: '', start_claude=lambda *a: None, client=lambda: client, tool_help=lambda *a, **k: '', relay=lambda *a: None, pref=lambda k, d=None: prefs.get(k, d))
        with patch.object(sys, 'argv', ['atticus.py', 'play her songs']), patch.dict(os.environ), redirect_stdout(StringIO()) as out, \
                patch.object(atticus, 'brain_practice') as practice, patch.multiple(atticus, **{k: v for k, v in fakes.items() if hasattr(atticus, k)}):
            atticus.main()
        self.assertIn('Done.', out.getvalue())
        return run.brain, practice

    def test_the_brain_gets_the_ask_and_the_turn_before(self):
        brain, practice = self.ask()
        self.assertEqual(brain, '<earlier_turns>\nThey said: who is she\nFriday said: A singer.\n</earlier_turns>\n<request>\nplay her songs\n</request>')
        practice.assert_called_once(); self.assertEqual(practice.call_args.args[2], 'completed')
        self.assertNotIn('_brain', (self.dir / 'log.jsonl').read_text() if (self.dir / 'log.jsonl').exists() else '')

    def test_off_switch_and_other_clients(self):
        self.assertIsNone(self.ask({'brain': False})[0])
        self.assertIsNone(self.ask(client='devin')[0])

    def test_settings_has_the_switch_on_by_default(self):
        with open(os.path.join(ROOT, 'ui', 'settings.html')) as f: self.assertIn('data-k="brain"', f.read())
        with open(os.path.join(ROOT, 'Atticus.swift')) as f: self.assertIn('"brain": true', f.read())


class RealProcess(unittest.TestCase):
    def test_decide_command_writes_the_card(self):
        d = scratch_dir(self); claude = d / 'bin' / 'claude'; claude.parent.mkdir()
        claude.write_text('#!/bin/sh\nread x\necho \'%s\'\n' % json.dumps({'type': 'result', 'result': json.dumps(CARD), 'total_cost_usd': .0002})); claude.chmod(0o755)
        home = d / 'home'; (home / '.local' / 'bin').mkdir(parents=True); os.symlink(claude, home / '.local' / 'bin' / 'claude')   # atticus puts this folder first
        env = {**os.environ, 'HOME': str(home), 'ATTICUS_DIR': str(d / 'conf'), 'PATH': f'{claude.parent}:{os.environ["PATH"]}'}
        out = subprocess.run(['/bin/sh', os.path.join(ROOT, 'atticus.py'), '--decide'], input=json.dumps({'ask': 'ask-a1', 'text': 'x', 'route': 'chat', 'outcome': 'completed', 'said': 8}),
                             capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads((d / 'conf' / 'decisions.jsonl').read_text())['card'], CARD)


if __name__ == '__main__': unittest.main()
