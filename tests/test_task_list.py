"""F.R.I.D.A.Y's one task list (agents, Newsroom, timers) and the log of each ask's path. Pure Python, scratch folders."""
import importlib.util, json, os, stat, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_tasks', ROOT / 'atticus.py')
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
agents_spec = importlib.util.spec_from_file_location('agents_fixture', ROOT / 'tests' / 'test_agents.py')
fixture = importlib.util.module_from_spec(agents_spec); agents_spec.loader.exec_module(fixture)   # the fake Claude worker


class Scratch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        p = mock.patch.object(a, 'DIR', self.dir.name); p.start(); self.addCleanup(p.stop)

    def events(self):
        return a.task_rows()

    def task(self, identifier, now=None):
        return a.task_fold(a.task_rows(), now).get(identifier)


class FoldTests(Scratch):
    def test_a_job_from_created_to_done(self):
        a.task_event('task.created', 'x', kind='agent', title='Research', parent='ask-1', agent='Researcher')
        a.task_event('task.started', 'x', progress='Reading')
        a.task_event('task.progress', 'x', progress='Writing')
        a.task_event('task.completed', 'x')
        t = self.task('x')
        self.assertEqual((t['kind'], t['title'], t['parent'], t['agent'], t['status'], t['progress'], t['retries']),
                         ('agent', 'Research', 'ask-1', 'Researcher', 'done', 'Writing', 0))
        self.assertIsNotNone(t['ended'])
        self.assertEqual([r['event'] for r in self.events()], ['task.created', 'task.started', 'task.progress', 'task.completed'])

    def test_replaying_updates_changes_nothing(self):
        rows = [{'event': 'task.created', 'id': 'x', 'at': 1, 'kind': 'agent'}, {'event': 'task.started', 'id': 'x', 'at': 2},
                {'event': 'task.completed', 'id': 'x', 'at': 3}]
        once = a.task_fold(rows, now=10)
        again = a.task_fold(rows + [dict(r, at=r['at'] + 5) for r in rows[:1]] + rows[2:], now=10)   # a restarted reporter says created/done again
        self.assertEqual(once['x']['status'], 'done'); self.assertEqual(again['x']['status'], 'done')
        self.assertEqual(again['x']['ended'], 3); self.assertEqual(again['x']['retries'], 0)

    def test_resumed_after_ending_counts_a_retry(self):
        for event in ('task.created', 'task.started', 'task.failed', 'task.started', 'task.cancelled', 'task.started', 'task.completed'):
            a.task_event(event, 'x', why='Network down' if event == 'task.failed' else None)
        t = self.task('x')
        self.assertEqual((t['status'], t['retries'], t['why']), ('done', 2, ''))

    def test_waiting_carries_its_kind(self):
        a.task_event('task.created', 'x'); a.task_event('task.waiting', 'x', status='needs-you')
        self.assertEqual(self.task('x')['status'], 'needs-you')
        with self.assertRaises(ValueError): a.task_event('task.exploded', 'x')
        with self.assertRaises(ValueError): a.task_event('task.waiting', 'x', status='sleeping')

    def test_past_its_deadline_without_word_is_a_failure_with_a_reason(self):
        a.task_event('task.created', 'timer-1', kind='timer', title='tea timer', deadline=time.time() - 1)
        a.task_event('task.started', 'timer-1')
        t = self.task('timer-1')
        self.assertEqual(t['status'], 'failed'); self.assertEqual(t['why'], 'It never reported going off.')
        a.task_event('task.created', 'news', kind='newsroom', deadline=time.time() - 1)
        self.assertEqual(self.task('news')['why'], 'It stopped reporting.')
        a.task_event('task.created', 'later', deadline=time.time() + 60)
        self.assertEqual(self.task('later')['status'], 'queued')
        a.task_event('task.completed', 'timer-1')   # word came late (the Mac slept): it did go off
        self.assertEqual(self.task('timer-1')['status'], 'done')

    def test_torn_and_foreign_lines_are_skipped(self):
        a.task_event('task.created', 'x')
        with open(a.tasks_path(), 'a') as f: f.write('{"event": "task.started", "id": "x", "at"\n[1,2]\n{"event":"task.started","id":7,"at":1}\n')
        a.task_event('task.started', 'x')
        self.assertEqual(self.task('x')['status'], 'running'); self.assertEqual(len(self.events()), 2)

    def test_private_and_never_raises_on_a_bad_disk(self):
        a.task_event('task.created', 'x')
        self.assertEqual(stat.S_IMODE(os.stat(a.tasks_path()).st_mode), 0o600)
        with mock.patch.object(a, 'DIR', os.path.join(a.tasks_path(), 'not-a-folder')):
            self.assertEqual(a.task_event('task.created', 'y')['id'], 'y')

    def test_list_puts_live_jobs_first(self):
        for i, end in enumerate(('task.completed', None, 'task.failed', None)):
            a.task_event('task.created', f't{i}'); a.task_event('task.started', f't{i}')
            if end: a.task_event(end, f't{i}')
            time.sleep(.002)
        self.assertEqual([t['id'] for t in a.task_list()], ['t3', 't1', 't2', 't0'])


class CompactTests(Scratch):
    def test_drops_only_long_finished_jobs(self):
        old = time.time() - 20 * 86400
        rows = [{'event': 'task.created', 'id': 'old', 'at': old}, {'event': 'task.completed', 'id': 'old', 'at': old + 1},
                {'event': 'task.created', 'id': 'old-live', 'at': old}, {'event': 'task.started', 'id': 'old-live', 'at': old + 1},
                {'event': 'task.created', 'id': 'recent', 'at': time.time() - 86400}, {'event': 'task.failed', 'id': 'recent', 'at': time.time() - 86000}]
        with open(a.tasks_path(), 'w') as f: f.writelines(json.dumps(r) + '\n' for r in rows)
        with mock.patch.object(a, 'TASK_COMPACT_BYTES', 10): a.task_event('task.created', 'new')   # the next write trims
        self.assertEqual({r['id'] for r in self.events()}, {'old-live', 'recent', 'new'})
        self.assertEqual(stat.S_IMODE(os.stat(a.tasks_path()).st_mode), 0o600)

    def test_many_writers_lose_nothing_even_while_compacting(self):
        code = ('import importlib.util,sys;w=sys.argv[2];s=importlib.util.spec_from_file_location("x",sys.argv[1]);m=importlib.util.module_from_spec(s);'
                'sys.argv=["atticus.py"];s.loader.exec_module(m);m.TASK_COMPACT_BYTES=2000\n'
                'for i in range(60):\n m.task_event("task.created",f"{w}-{i}");m.task_event("task.started",f"{w}-{i}")')
        env = {**os.environ, 'ATTICUS_DIR': self.dir.name}
        procs = [subprocess.Popen([sys.executable, '-c', code, str(ROOT / 'atticus.py'), f'w{n}'], env=env) for n in range(4)]
        for p in procs: self.assertEqual(p.wait(timeout=120), 0)
        tasks = a.task_fold(a.task_rows())
        self.assertEqual(len(tasks), 240)
        self.assertTrue(all(t['status'] == 'running' for t in tasks.values()))


class TimerTests(Scratch):
    def setUp(self):
        super().setUp()
        self.started = []
        class Proc:
            pid = 4242
        def popen(args, **kw): self.started.append(args); return Proc()
        p = mock.patch.object(a.subprocess, 'Popen', popen); p.start(); self.addCleanup(p.stop)

    def test_set_go_off_and_cancel(self):
        a.start_timer(300, 'tea timer', 'Your tea timer is done.')
        row = a.timers()[0]
        identifier = row['task']
        t = self.task(identifier)
        self.assertEqual((t['kind'], t['title'], t['status']), ('timer', 'tea timer', 'running'))
        self.assertAlmostEqual(t['deadline'], row['ends'] + 300, places=2)
        self.assertTrue(self.started[0][2].endswith(f'--timer-done {identifier}'))
        a.timer_done(identifier)
        self.assertEqual(self.task(identifier)['status'], 'done')
        a.start_timer(60, 'pasta timer', 'done')
        other = a.timers()[-1]['task']
        with mock.patch.object(a.os, 'killpg'): self.assertEqual(a.quick_timer('cancel my timer'), 'Cancelled 2 timers and alarms.')
        self.assertEqual(self.task(other)['status'], 'cancelled')
        self.assertEqual(self.task(other)['why'], 'You cancelled it.')
        self.assertEqual(self.task(identifier)['status'], 'done')   # already went off: cancelling later doesn't rewrite it
        self.assertEqual(self.task(identifier)['why'], '')

    def test_only_a_known_running_timer_can_be_marked_done(self):
        for bad in ('newsroom-0123456789ab', 'timer-../../x', 'timer-0123456789ab'):
            a.timer_done(bad)
        self.assertEqual(self.events(), [])
        a.task_event('task.created', 'timer-NOT A ID', kind='timer'); a.task_event('task.started', 'timer-NOT A ID')
        a.timer_done('timer-NOT A ID')   # only the ids F.R.I.D.A.Y makes, even for a timer the list knows
        self.assertEqual(self.task('timer-NOT A ID')['status'], 'running')
        a.task_event('task.created', 'timer-0123456789ab', kind='timer'); a.task_event('task.cancelled', 'timer-0123456789ab')
        a.timer_done('timer-0123456789ab')
        self.assertEqual(self.task('timer-0123456789ab')['status'], 'cancelled')

    def test_the_timer_shell_reaches_the_list(self):
        mock.patch.stopall()
        p = mock.patch.object(a, 'DIR', self.dir.name); p.start(); self.addCleanup(p.stop)
        a.task_event('task.created', 'timer-00000000abcd', kind='timer'); a.task_event('task.started', 'timer-00000000abcd')
        subprocess.run(['/bin/sh', str(ROOT / 'atticus.py'), '--timer-done', 'timer-00000000abcd'], check=True, timeout=60,
                       env={**os.environ, 'ATTICUS_DIR': self.dir.name}, capture_output=True)
        self.assertEqual(self.task('timer-00000000abcd')['status'], 'done')


class NewsroomTests(Scratch):
    def run_news(self, **kw):
        with mock.patch.object(a, 'newsroom', **kw): return a.newsroom_task()

    def only(self):
        tasks = list(a.task_fold(a.task_rows()).values()); self.assertEqual(len(tasks), 1); return tasks[0]

    def test_done(self):
        self.assertEqual(self.run_news(return_value='/x/2026.md'), '/x/2026.md')
        t = self.only(); self.assertEqual((t['kind'], t['title'], t['status'], t['progress']), ('newsroom', 'News briefing', 'done', 'Briefing ready'))

    def test_no_sources_is_a_failure_with_a_reason(self):
        self.run_news(return_value='')
        t = self.only(); self.assertEqual((t['status'], t['why']), ('failed', 'No news source could be reached.'))

    def test_a_crash_is_recorded_and_still_raised(self):
        with self.assertRaises(RuntimeError): self.run_news(side_effect=RuntimeError('boom'))
        t = self.only(); self.assertEqual((t['status'], t['why']), ('failed', 'It crashed (RuntimeError).'))


class AgentTaskTests(Scratch):
    def setUp(self):
        super().setUp()
        p = mock.patch.multiple(a, HOME=self.dir.name, PREFS=str(Path(self.dir.name) / 'settings.json'),
                                pref=lambda k, d: {'safe': True, 'agentUserTools': False, 'draw': False}.get(k, d))
        p.start(); self.addCleanup(p.stop)
        worker = Path(self.dir.name) / 'worker.py'; worker.write_text(fixture.WORKER)
        def launch(row):
            proc = subprocess.Popen([sys.executable, str(worker)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                    start_new_session=True, cwd=row['directory'], env={**os.environ, 'FIXTURE_MODEL_OFFER': a.MODEL_OFFER})
            proc.ask = row['directory']; return proc
        self.manager = a.Agents(emit=lambda e: None, launch=launch); self.addCleanup(self.manager.close)

    def until(self, check):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if check(): return
            time.sleep(.02)
        self.fail(f'timed out; events: {[(r["event"], r.get("status")) for r in self.events()]}')

    def test_offered_running_done_with_its_ask_as_parent(self):
        row = self.manager.prepare({'title': 'Fixture task', 'brief': 'Fixture brief', 'context': 'Known', 'connectors': [],
                                    'handoffId': 'h1', 'turn_timing': {'id': '77-1', 'start': 0, 'clock_epoch': 0}})
        identifier = 'agent-' + row['id']
        self.assertEqual(self.task(identifier)['status'], 'waiting')   # offered: waiting for a yes
        self.manager.start(row['id'])
        self.until(lambda: (self.task(identifier) or {}).get('status') == 'done')
        t = self.task(identifier)
        self.assertEqual((t['kind'], t['title'], t['parent'], t['retries']), ('agent', 'Fixture task', 'ask-77-1', 0))
        seen = [r.get('status') for r in self.events() if r['id'] == identifier and r['event'] != 'task.progress']
        self.assertEqual(seen[:3], [None, 'waiting', 'running']); self.assertEqual(seen[-1], 'done')
        self.assertEqual(sum(r['event'] == 'task.created' for r in self.events()), 1)

    def test_failed_and_cancelled(self):
        row = self.manager.prepare({'title': 'Bad', 'brief': 'FAIL fixture', 'context': '', 'connectors': []})
        self.manager.start(row['id'])
        self.until(lambda: (self.task('agent-' + row['id']) or {}).get('status') == 'failed')
        other = self.manager.prepare({'title': 'Never mind', 'brief': 'WAIT fixture', 'context': '', 'connectors': []})
        self.manager.command({'action': 'cancel', 'id': other['id']})
        self.until(lambda: (self.task('agent-' + other['id']) or {}).get('status') == 'cancelled')

    def test_a_spare_warm_agent_is_not_a_task(self):
        spare = self.manager.new(); self.manager.save(spare)
        self.assertEqual(self.events(), [])


class RouteTests(Scratch):
    def routes(self):
        return a.routes()

    def tearDown(self):
        a.TURN.clear()

    def test_fast_chat_and_agent(self):
        a.begin_turn('what time is it'); a.log_turn('what time is it', "It's 9.", time.time(), model='instant', path='instant', attempt_usd=[])
        a.begin_turn('who wrote Dune'); a.log_turn('who wrote Dune', 'Frank Herbert.', time.time(), cost=.001)
        a.begin_turn('research five laptops'); a.checkpoint(handoff_ids=['h1', 'h2']); a.end_turn('handed_off', emit=False)
        a.log_turn('research five laptops', '', time.time())   # the later log row must not log the route twice
        r = self.routes()
        self.assertEqual([(x['route'], x['outcome'], x['words']) for x in r],
                         [('fast', 'completed', 'what time is it'), ('chat', 'completed', 'who wrote Dune'), ('agent', 'handed_off', 'research five laptops')])
        self.assertEqual(r[2]['handoffs'], 2); self.assertTrue(r[0]['ask'].startswith('ask-'))
        self.assertTrue(all(isinstance(x['secs'], float) for x in r))
        with open(os.path.join(self.dir.name, 'log.jsonl')) as f: log = [json.loads(l) for l in f]
        self.assertEqual([x['route'] for x in log if 'route' in x], ['fast', 'chat', 'agent'])

    def test_a_cancelled_shortcut_is_still_fast_and_logged_once(self):
        a.begin_turn('open notes'); a.TURN['path'] = 'shortcut'; a.end_turn('cancelled', emit=False)
        a.log_turn('open notes', 'The user said no.', time.time(), model='instant', path='shortcut', attempt_usd=[])
        self.assertEqual([(x['route'], x['outcome'], x['how']) for x in self.routes()], [('fast', 'cancelled', 'shortcut')])

    def test_an_ask_stopped_midway_is_logged(self):
        a.begin_turn('summarise my inbox'); a.end_turn()
        self.assertEqual([(x['route'], x['outcome']) for x in self.routes()], [('chat', 'cancelled')])

    def test_long_words_are_cut(self):
        a.begin_turn('x' * 500); a.end_turn()
        self.assertEqual(len(self.routes()[0]['words']), 120)


class CommandLineTests(Scratch):
    def cli(self, *args):
        out = subprocess.run(['/bin/sh', str(ROOT / 'atticus.py'), *args], capture_output=True, text=True, timeout=60,
                             env={**os.environ, 'ATTICUS_DIR': self.dir.name})
        self.assertEqual(out.returncode, 0, out.stderr); return json.loads(out.stdout)

    def test_tasks_and_routes(self):
        self.assertEqual(self.cli('--tasks'), {'tasks': [], 'problems': []}); self.assertEqual(self.cli('--routes'), {'routes': [], 'problems': []})
        a.task_event('task.created', 'x', kind='newsroom', title='News briefing'); a.task_event('task.started', 'x')
        a.begin_turn('hello'); a.log_turn('hello', 'Hi.', time.time()); a.TURN.clear()
        self.assertEqual([(t['id'], t['status']) for t in self.cli('--tasks')['tasks']], [('x', 'running')])
        self.assertEqual([r['route'] for r in self.cli('--routes')['routes']], ['chat'])


if __name__ == '__main__': unittest.main()
