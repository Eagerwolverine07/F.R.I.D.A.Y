"""F.R.I.D.A.Y Phase 2: after a restart an interrupted task is picked back up only when that is safe, and a task never
does the same send, buy or delete twice without a fresh yes. Scratch folders, no real agents."""
import importlib.util, io, json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_resume', ROOT / 'atticus.py')
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
AGENT = 'cd' * 16


class Restart(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory(); self.addCleanup(self.root.cleanup)
        p = mock.patch.multiple(a, DIR=self.root.name, HOME=self.root.name, PREFS=str(Path(self.root.name) / 'settings.json'), pref=lambda k, d: d)
        p.start(); self.addCleanup(p.stop)
        self.m = a.Agents(emit=lambda e: None, launch=lambda r: None)

    def row(self, age_hours=0, **extra):
        r = self.m.new(); r.update({'title': 'Fixture', 'brief': 'Do it', 'status': 'running', **extra})
        self.m.rows[r['id']] = r; self.m.save(r)
        log = Path(r['directory'], 'log.jsonl'); log.write_text('{"event":"claude"}\n')
        then = time.time() - age_hours * 3600; os.utime(log, (then, then))
        return r['id']

    def restart(self):
        """What the app does when she quits and opens it again: a fresh manager reads the saved rows."""
        self.m.close()
        self.m = a.Agents(emit=lambda e: None, launch=lambda r: None); self.addCleanup(self.m.close)
        return self.m

    def problems(self):
        return '\n'.join(a.task_problems(50))

    def test_a_recent_task_resumes_and_must_look_before_writing_again(self):
        i = self.row(age_hours=1)
        r = self.restart().rows[i]
        self.assertEqual((r['status'], r['step'], r['resumes']), ('queued', 'Resuming…', 1))
        self.assertIn('never repeat a verified change', r['followup'])
        self.assertTrue(os.path.exists(os.path.join(a.agent_gate_dir(r['directory']), 'uncertain-write')))   # the gate makes it look first

    def test_a_task_waiting_on_her_resumes_without_the_look_first_rule(self):
        i = self.row(age_hours=1, status='needs-you', question={'q': 'Send it?'})
        r = self.restart().rows[i]
        self.assertEqual(r['status'], 'queued')
        self.assertFalse(os.path.exists(os.path.join(a.agent_gate_dir(r['directory']), 'uncertain-write')))   # nothing was running: nothing in flight

    def test_an_old_task_is_not_picked_back_up_and_says_why(self):
        i = self.row(age_hours=a.RESUME_MAX_HOURS + 1)
        r = self.restart().rows[i]
        self.assertEqual((r['status'], r['errorKind']), ('failed', 'restart'))
        self.assertIn('was off for 7 hours', r['step']); self.assertIn('Ask again', r['step'])
        self.assertIsNone(r['followup']); self.assertIn('Not resumed after restart: Fixture', self.problems())
        saved = json.loads(Path(r['directory'], 'state.json').read_text())
        self.assertEqual(saved['status'], 'failed')   # written down, so the next restart does not try it either
        self.m.drain(); self.assertEqual(r['status'], 'failed')

    def test_a_task_cut_off_again_and_again_stops_instead_of_looping(self):
        i = self.row(age_hours=0)
        for n in range(1, a.RESUME_MAX + 1):
            r = self.restart().rows[i]
            self.assertEqual((r['status'], r['resumes']), ('queued', n))
            r['status'] = 'running'; self.m.save(r)
        r = self.restart().rows[i]
        self.assertEqual(r['status'], 'failed'); self.assertIn(f'restarted {a.RESUME_MAX + 1} times', r['step'])
        self.assertIn('Not resumed after restart', self.problems())

    def test_a_finished_task_is_left_alone(self):
        i = self.row(age_hours=a.RESUME_MAX_HOURS + 5, status='done', ended=time.time())
        r = self.restart().rows[i]
        self.assertEqual(r['status'], 'done'); self.assertNotIn('resumes', r); self.assertEqual(self.problems(), '')

    def test_the_task_list_shows_the_reason(self):
        i = self.row(age_hours=a.RESUME_MAX_HOURS + 1)
        self.restart()
        task = next(t for t in a.task_list() if t.get('id') == i or t.get('agent') == i or i in json.dumps(t))
        self.assertIn('was off for', json.dumps(task))


class Repeat(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        for p in (mock.patch.object(a, 'DIR', self.dir.name), mock.patch.object(a, 'PREFS', os.path.join(self.dir.name, 'prefs.json')),
                  mock.patch.dict(os.environ, {'ATTICUS_CLIENT': 'claude'})):
            p.start(); self.addCleanup(p.stop)
        for k in ('ATTICUS_AGENT', 'ATTICUS_ASK', 'ATTICUS_COMMIT'): os.environ.pop(k, None)
        self.ask = os.path.join(self.dir.name, 'agents', AGENT); os.makedirs(self.ask)

    def gate(self, tool, inp, answer=None, agent=True, safe=True, allowed=False):
        env = {'ATTICUS_ASK': self.ask}
        if agent: env['ATTICUS_AGENT'] = AGENT
        asked = []
        def fake_ask(j, secs): asked.append(j); return answer
        with mock.patch.dict(os.environ, env), mock.patch.object(a, 'ask_user', side_effect=fake_ask), mock.patch.object(a, 'preview_commands'), \
             mock.patch.object(a, 'connector_annotations', return_value={}), mock.patch.object(a, 'pref', lambda k, d: safe if k == 'safe' else d), \
             mock.patch.object(a, 'task_allowed', return_value=allowed), \
             mock.patch('sys.stdin', io.StringIO(json.dumps({'tool_name': tool, 'tool_input': inp}))), mock.patch('sys.stdout', new_callable=io.StringIO) as out:
            a.gate()
        text = out.getvalue()
        hook = json.loads(text)['hookSpecificOutput'] if text else {'permissionDecision': 'allow'}
        return hook['permissionDecision'], hook.get('permissionDecisionReason', ''), asked

    SEND = ('mcp__gmail__send_message', {'to': 'sam@example.com', 'body': 'Running late'})

    def test_the_second_identical_send_asks_and_names_the_first(self):
        self.assertEqual(self.gate(*self.SEND, answer='y')[0], 'allow')
        ok, why, asked = self.gate(*self.SEND, answer='n')
        self.assertEqual(ok, 'deny'); self.assertEqual(len(asked), 1)
        self.assertRegex(asked[0]['q'], r'already did this exact send at \d\d:\d\d\. Do it again\?')
        self.assertIn('did not want it again', why)

    def test_a_yes_to_the_repeat_lets_it_through_with_one_card_only(self):
        self.gate(*self.SEND, answer='y')
        ok, _, asked = self.gate(*self.SEND, answer='y')
        self.assertEqual(ok, 'allow'); self.assertEqual(len(asked), 1); self.assertIn('Do it again?', asked[0]['q'])

    def test_a_repeat_asks_even_with_safe_mode_off_or_allowed_for_the_task(self):
        self.gate(*self.SEND, answer='y', allowed=True)
        for kw in ({'safe': False}, {'allowed': True}):
            ok, _, asked = self.gate(*self.SEND, answer=None, **kw)
            self.assertEqual(ok, 'deny', kw); self.assertIn('Do it again?', asked[0]['q'])

    def test_a_different_send_is_not_a_repeat(self):
        self.gate(*self.SEND, answer='y')
        ok, _, asked = self.gate('mcp__gmail__send_message', {'to': 'sam@example.com', 'body': 'On my way'}, answer='y')
        self.assertEqual(ok, 'allow'); self.assertNotIn('Do it again?', asked[0]['q'])

    def test_a_refused_send_is_not_remembered(self):
        self.gate(*self.SEND, answer='n')
        _, _, asked = self.gate(*self.SEND, answer='n')
        self.assertNotIn('Do it again?', asked[0]['q'])

    def test_sandbox_and_timing_details_do_not_hide_a_repeat(self):
        cmd = {'command': 'rm notes-draft.txt'}
        self.gate('Bash', cmd, answer='y')
        _, _, asked = self.gate('Bash', {**cmd, 'timeout': 9000, 'description': 'again', 'dangerouslyDisableSandbox': True}, answer='n')
        self.assertIn('Do it again?', asked[0]['q'])

    def test_the_memory_survives_a_restart_and_lives_where_the_task_cannot_write(self):
        self.gate(*self.SEND, answer='y')
        path = Path(self.dir.name, 'agent-gates', AGENT, 'done-actions.jsonl')
        entry = json.loads(path.read_text().splitlines()[-1])
        self.assertEqual((entry['category'], entry['what']), ('send', 'mcp__gmail__send_message'))
        self.assertNotIn(self.ask, str(path))

    def test_other_kinds_and_main_asks_are_not_tracked(self):
        self.gate('mcp__notes__create_note', {'title': 'x'}, answer='y')
        self.assertNotIn('Do it again?', self.gate('mcp__notes__create_note', {'title': 'x'}, answer='y')[2][0]['q'])
        self.gate(*self.SEND, answer='y', agent=False)
        self.assertFalse(Path(self.dir.name, 'agent-gates', AGENT, 'done-actions.jsonl').exists())

    def test_an_unreadable_memory_asks_and_says_so(self):
        path = Path(self.dir.name, 'agent-gates', AGENT); path.mkdir(parents=True)
        (path / 'done-actions.jsonl').mkdir()   # a folder where the file should be: reading fails
        ok, _, asked = self.gate(*self.SEND, answer=None)
        self.assertEqual(ok, 'deny'); self.assertIn('already did this exact send at earlier', asked[0]['q'])
        self.assertIn('Could not read', '\n'.join(a.task_problems(50)))

    def test_buy_and_delete_are_tracked_too(self):
        for tool in ('mcp__shop__buy_item', 'mcp__drive__delete_file'):
            self.gate(tool, {'id': 1}, answer='y')
            self.assertIn('Do it again?', self.gate(tool, {'id': 1}, answer='n')[2][0]['q'], tool)


if __name__ == '__main__':
    unittest.main()
