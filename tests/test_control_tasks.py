"""The Control Room's Tasks panel reads only the one task list: what shows, in what order, with failures kept visible (the page: test_command_center)."""
import importlib.util, json, os, re, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_ctrl_tasks', ROOT / 'atticus.py')
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
PAGE = (ROOT / 'ui' / 'control.html').read_text()
NOW = time.time()


def ev(event, identifier, at, **fields):
    return {'event': event, 'id': identifier, 'at': at, **fields}


class Scratch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(self.dir.cleanup)
        for p in (mock.patch.object(a, 'DIR', self.dir.name), mock.patch.object(a, 'NEWS_DIR', os.path.join(self.dir.name, 'newsroom'))):
            p.start(); self.addCleanup(p.stop)
        self.addCleanup(a.TURN.clear)
        p = mock.patch.object(a, 'markets_refresh_soon', return_value=False); p.start(); self.addCleanup(p.stop)   # no real background fetch from a test
        p = mock.patch.object(a, 'background_refresh_soon', return_value=False); p.start(); self.addCleanup(p.stop)

    def write(self, *rows):
        with open(a.tasks_path(), 'a') as f: f.writelines(json.dumps(r) + '\n' for r in rows)


class PanelDataTests(Scratch):
    def test_live_first_then_recent_endings_and_old_ones_gone(self):
        self.write(ev('task.created', 'agent-a', NOW - 300, kind='agent', title='Inbox triage'), ev('task.started', 'agent-a', NOW - 200, progress='Reading mail'),
                   ev('task.created', 'agent-b', NOW - 600, kind='agent', title='Laptop research'), ev('task.started', 'agent-b', NOW - 500),
                   ev('task.failed', 'agent-b', NOW - 400, why='The site blocked the search.'),
                   ev('task.created', 'agent-c', NOW - 100, kind='agent', title='Draft email'), ev('task.waiting', 'agent-c', NOW - 90, status='needs-you'),
                   ev('task.created', 'news-1', NOW - 5000, kind='newsroom', title='News briefing'), ev('task.completed', 'news-1', NOW - 4000),
                   ev('task.created', 'agent-d', NOW - 50, kind='agent', title='Never mind'), ev('task.cancelled', 'agent-d', NOW - 40))
        rows = a.control_tasks(NOW)
        self.assertEqual([(r['title'], r['status']) for r in rows],
                         [('Draft email', 'needs-you'), ('Inbox triage', 'running'), ('Laptop research', 'failed'), ('Never mind', 'cancelled')])
        self.assertEqual(rows[1]['step'], 'Reading mail'); self.assertEqual(rows[2]['why'], 'The site blocked the search.')
        self.assertIn('failed', [r['status'] for r in a.control_tasks(NOW + 1390)])   # ended 400 s ago: still there just under 30 minutes later…
        self.assertNotIn('failed', [r['status'] for r in a.control_tasks(NOW + 1410)])   # …then it makes room

    def test_a_job_that_went_quiet_shows_as_failed_with_its_reason(self):
        self.write(ev('task.created', 'timer-1', NOW - 900, kind='timer', title='tea timer', ends=NOW - 700, deadline=NOW - 400), ev('task.started', 'timer-1', NOW - 900))
        [row] = a.control_tasks(NOW)
        self.assertEqual((row['status'], row['why']), ('failed', 'It never reported going off.'))

    def test_timer_time_left_and_retries(self):
        self.write(ev('task.created', 'timer-1', NOW - 10, kind='timer', title='tea timer', ends=NOW + 192, deadline=NOW + 492), ev('task.started', 'timer-1', NOW - 10),
                   ev('task.created', 'agent-a', NOW - 300, kind='agent', title='Report'), ev('task.started', 'agent-a', NOW - 290),
                   ev('task.failed', 'agent-a', NOW - 200), ev('task.started', 'agent-a', NOW - 100))
        rows = {r['title']: r for r in a.control_tasks(NOW)}
        self.assertEqual(rows['tea timer']['left'], 192); self.assertEqual(rows['Report']['retries'], 1)
        self.write(ev('task.completed', 'timer-1', NOW))
        self.assertNotIn('left', {r['title']: r for r in a.control_tasks(NOW)}['tea timer'])

    def test_never_more_than_fits(self):
        self.write(*[e for i in range(20) for e in (ev('task.created', f'agent-{i}', NOW - i, kind='agent', title=f'Job {i}'), ev('task.started', f'agent-{i}', NOW - i))])
        self.assertEqual(len(a.control_tasks(NOW)), 8)
        self.assertEqual(a.control_tasks(NOW)[0]['title'], 'Job 0')   # newest first within a status

    def test_long_words_are_cut(self):
        self.write(ev('task.created', 'agent-a', NOW, kind='agent', title='T' * 300), ev('task.failed', 'agent-a', NOW, why='W' * 900, progress='P' * 900))
        [row] = a.control_tasks(NOW)
        self.assertEqual((len(row['title']), len(row['why']), len(row['step'])), (40, 90, 60))

    def test_problems_count_only_today(self):
        old = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(NOW - 2 * 86400))
        with open(os.path.join(self.dir.name, 'tasks-problems.log'), 'w') as f: f.write(f'{old} old problem\nnot a dated line\n')
        a.task_problem('Could not record task.started for x')
        self.assertEqual([r['line'] for r in a.problem_rows()], ['Could not record task.started for x'])


class StateTests(Scratch):
    def quiet_state(self):
        with mock.patch.object(a.subprocess, 'run', side_effect=OSError), mock.patch.object(a, 'weather_data', return_value=None), \
             mock.patch.object(a, 'spotify_connected', return_value=False):
            return json.loads(json.dumps(a.control_state()))

    def test_reads_only_the_task_list(self):
        os.makedirs(os.path.join(self.dir.name, 'agents', 'x1'))   # an agent's own record that never reached the list: not shown
        Path(self.dir.name, 'agents', 'x1', 'context.json').write_text(json.dumps({'title': 'Ghost', 'status': 'running', 'created': NOW}))
        with mock.patch.object(a, 'timers', return_value=[{'label': 'ghost timer', 'ends': NOW + 90}]):
            a.task_event('task.created', 'news-1', kind='newsroom', title='News briefing'); a.task_event('task.started', 'news-1', progress='Gathering the news')
            state = self.quiet_state()
        self.assertEqual([(t['title'], t['step']) for t in state['tasks']], [('News briefing', 'Gathering the news')])
        self.assertNotIn('agents', state); self.assertNotIn('timers', state)
        self.assertEqual((state['needsLook'], state['last'], state['reading']), ([], None, False))

    def test_latest_ask_and_its_path(self):
        a.begin_turn('what time is it'); a.log_turn('what time is it', "It's 9.", time.time(), model='instant', path='instant', attempt_usd=[]); a.TURN.clear()
        last = self.quiet_state()['last']
        self.assertEqual((last['route'], last['outcome'], last['words']), ('fast', 'completed', 'what time is it'))
        self.assertRegex(last['at'], r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$')

    def test_each_turn_says_when_it_was_logged(self):   # the page ends the live copy by this time
        a.log_turn('hello', 'Hi, boss.', time.time(), model='instant', path='instant', attempt_usd=[]); a.TURN.clear()
        [turn] = self.quiet_state()['transcript']
        self.assertLess(abs(turn['at'] - time.time()), 5); self.assertEqual(a.log_time('garbage'), 0); self.assertEqual(a.log_time(None), 0)

    def test_a_failing_part_leaves_the_rest_and_is_written_down(self):
        with mock.patch.object(a, 'control_tasks', side_effect=RuntimeError('boom')):
            state = self.quiet_state()
        self.assertNotIn('tasks', state); self.assertIn('transcript', state); self.assertEqual(len(state['needsLook']), 1)   # and the pill says so in the same reading
        self.assertIn('Control Room could not read tasks: RuntimeError: boom', a.task_problems()[-1])

    def test_the_real_command(self):
        a.task_event('task.created', 'agent-x', kind='agent', title='Inbox triage'); a.task_event('task.started', 'agent-x', progress='Reading mail')
        out = subprocess.run(['/bin/sh', str(ROOT / 'atticus.py'), '--control-state'], capture_output=True, text=True, timeout=120,
                             env={**os.environ, 'ATTICUS_DIR': self.dir.name})
        self.assertEqual(out.returncode, 0, out.stderr)
        state = json.loads(out.stdout)
        self.assertEqual(state['tasks'][0]['title'], 'Inbox triage')


if __name__ == '__main__': unittest.main()
