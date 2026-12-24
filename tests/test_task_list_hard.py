"""The task list under stress: injected faults, crashes and restarts, real timers, real processes, many writers.
The rule under test: a job's real outcome and the list never disagree without a visible reason."""
import importlib.util, json, os, signal, stat, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_tasks_hard', ROOT / 'atticus.py')
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
agents_spec = importlib.util.spec_from_file_location('agents_fixture_hard', ROOT / 'tests' / 'test_agents.py')
fixture = importlib.util.module_from_spec(agents_spec); agents_spec.loader.exec_module(fixture)   # the fake Claude worker
MAPPED = {k: v[1] for k, v in a.AGENT_TASK.items()}


class Scratch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        p = mock.patch.object(a, 'DIR', self.dir.name); p.start(); self.addCleanup(p.stop)
        self.addCleanup(a.TURN.clear)

    def task(self, identifier, now=None):
        return a.task_fold(a.task_rows(), now).get(identifier)

    def problems(self):
        return a.task_problems(50)

    def until(self, check, secs=8, why=''):
        deadline = time.monotonic() + secs
        while time.monotonic() < deadline:
            if check(): return
            time.sleep(.03)
        self.fail(f'timed out {why}; tasks: {[(t["id"], t["status"]) for t in a.task_list()]}; problems: {self.problems()}')

    def fake_mac(self):
        """afplay, say, osascript and open that only note they were called."""
        bin_dir = Path(self.dir.name) / 'bin'; bin_dir.mkdir(exist_ok=True)
        calls = Path(self.dir.name) / 'calls.txt'
        for name in ('afplay', 'say', 'osascript', 'open'):
            (bin_dir / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{calls}"\n'); (bin_dir / name).chmod(0o755)
        env = mock.patch.dict(os.environ, {'PATH': f'{bin_dir}:{os.environ["PATH"]}', 'ATTICUS_DIR': self.dir.name})
        env.start(); self.addCleanup(env.stop)
        return calls


class FaultTests(Scratch):
    """When recording fails, the job carries on and the failure is written down where --tasks shows it."""

    def test_disk_full_while_recording(self):
        real = os.write
        def full(fd, data):
            if b'"event"' in data: raise OSError(28, 'No space left on device')
            return real(fd, data)
        with mock.patch.object(a.os, 'write', full):
            row = a.task_event('task.created', 'x', kind='newsroom')
        self.assertEqual(row['id'], 'x')
        self.assertEqual(a.task_rows(), [])
        self.assertIn('Could not record task.created for x: OSError: [Errno 28] No space left on device', self.problems()[-1])

    def test_short_write_is_a_problem_not_a_torn_record(self):
        real = os.write
        with mock.patch.object(a.os, 'write', lambda fd, data: real(fd, data[:5]) if b'"event"' in data else real(fd, data)):
            a.task_event('task.created', 'x')
        self.assertIn('short write', self.problems()[-1])
        a.task_event('task.created', 'y')   # the torn bytes are skipped; later records still read
        self.assertEqual([r['id'] for r in a.task_rows()], ['y'])

    def test_unrecordable_fields(self):
        a.task_event('task.created', 'x', title=object())
        self.assertIn('TypeError', self.problems()[-1])

    def test_unreadable_list(self):
        os.mkdir(a.tasks_path())   # something that is not a file where the list should be
        self.assertEqual(a.task_list(), [])
        self.assertIn('Could not read the task list', self.problems()[-1])
        a.task_event('task.created', 'x')
        self.assertIn('Could not record task.created for x', self.problems()[-1])

    def test_a_folder_that_cannot_exist_raises_nothing(self):
        Path(self.dir.name, 'file').write_text('')
        with mock.patch.object(a, 'DIR', os.path.join(self.dir.name, 'file', 'below')):
            a.task_event('task.created', 'x'); a.route_write({'ask': 'ask-1'}); a.task_problem('nowhere to go')
            self.assertEqual(a.task_list(), []); self.assertEqual(a.routes(), [])

    def test_problems_stay_small_and_private(self):
        for i in range(400): a.task_problem(f'problem {i} ' + 'x' * 100)
        path = os.path.join(self.dir.name, 'tasks-problems.log')
        self.assertLess(os.path.getsize(path), 30_000)
        self.assertTrue(self.problems()[-1].endswith('problem 399 ' + 'x' * 100))
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        a.task_problem('line\nbreak')
        self.assertTrue(self.problems()[-1].endswith('line break'))

    def test_route_write_failure_is_a_problem_and_the_ask_goes_on(self):
        with mock.patch.object(a, 'locked_append', side_effect=OSError('disk gone')):
            a.begin_turn('hello'); a.log_turn('hello', 'Hi.', time.time())
        self.assertEqual(a.TURN['status'], 'completed')
        self.assertIn('Could not record the path of ask-', self.problems()[-1])

    def test_cli_shows_problems(self):
        a.task_problem('Could not record task.started for x')
        out = subprocess.run(['/bin/sh', str(ROOT / 'atticus.py'), '--tasks'], capture_output=True, text=True, timeout=60,
                             env={**os.environ, 'ATTICUS_DIR': self.dir.name})
        self.assertTrue(json.loads(out.stdout)['problems'][-1].endswith('Could not record task.started for x'))


class QuietJobTests(Scratch):
    """A job that stops reporting shows as failed, with a reason; a later word brings it back."""

    def test_agent_quiet_for_two_hours(self):
        a.task_event('task.created', 'agent-1', kind='agent'); a.task_event('task.started', 'agent-1')
        now = time.time()
        self.assertEqual(self.task('agent-1', now + 3600)['status'], 'running')
        t = self.task('agent-1', now + 2 * 3600 + 5)
        self.assertEqual((t['status'], t['why']), ('failed', 'It stopped reporting for 2 hours.'))
        a.task_event('task.waiting', 'agent-1', status='needs-you')
        self.assertEqual(self.task('agent-1', now + 10 * 3600)['status'], 'needs-you')   # waiting on you is never "quiet"

    def test_a_late_word_after_quiet_brings_it_back(self):
        rows = [{'event': 'task.created', 'id': 'agent-1', 'at': 0, 'kind': 'agent'}, {'event': 'task.started', 'id': 'agent-1', 'at': 1}]
        self.assertEqual(a.task_fold(rows, now=3 * 3600)['agent-1']['status'], 'failed')
        rows.append({'event': 'task.progress', 'id': 'agent-1', 'at': 3 * 3600, 'progress': 'Still here'})
        t = a.task_fold(rows, now=3 * 3600 + 5)['agent-1']
        self.assertEqual((t['status'], t['progress'], t['retries']), ('running', 'Still here', 0))

    def test_ask_killed_midway_shows_lost(self):
        code = ('import importlib.util,os,sys,signal;s=importlib.util.spec_from_file_location("x",sys.argv[1]);m=importlib.util.module_from_spec(s);'
                'sys.argv=["atticus.py"];s.loader.exec_module(m);m.begin_turn("summarise my inbox");os.kill(os.getpid(),signal.SIGKILL)')
        p = subprocess.run([sys.executable, '-c', code, str(ROOT / 'atticus.py')], env={**os.environ, 'ATTICUS_DIR': self.dir.name}, timeout=60)
        self.assertEqual(p.returncode, -signal.SIGKILL)
        self.assertEqual([(r['outcome'], r['words']) for r in a.routes()], [('running', 'summarise my inbox')])
        self.assertEqual([(r['outcome'], r['route']) for r in a.routes(now=time.time() + 31 * 60)], [('lost', None)])

    def test_job_process_killed_midway_fails_at_its_deadline(self):
        code = ('import importlib.util,os,sys,signal;s=importlib.util.spec_from_file_location("x",sys.argv[1]);m=importlib.util.module_from_spec(s);'
                'sys.argv=["atticus.py"];s.loader.exec_module(m);m.newsroom=lambda:os.kill(os.getpid(),signal.SIGKILL);m.newsroom_task()')
        subprocess.run([sys.executable, '-c', code, str(ROOT / 'atticus.py')], env={**os.environ, 'ATTICUS_DIR': self.dir.name}, timeout=60)
        [t] = a.task_list()
        self.assertEqual(t['status'], 'running')   # restarted reader: still there, nothing lost
        [t] = a.task_list(now=time.time() + 901)
        self.assertEqual((t['status'], t['why']), ('failed', 'It stopped reporting.'))

    def test_probe_asks_are_not_lost(self):
        a.begin_turn('play jazz'); a.checkpoint(status='not_handled'); a.route_log(a.TURN, 'fast', 'not_handled')
        self.assertEqual(a.routes(now=time.time() + 3600), [])


class RealTimerTests(Scratch):
    """Real shells, real sleep, real signals: only the Mac's sounds are stand-ins."""
    def setUp(self):
        super().setUp(); self.addCleanup(self.rung)   # before its folder goes: a shell still writing there made the removal fail on her Mac (23 Dec)

    def rung(self):
        """Wait until every timer's shell has ended."""
        for row in a.saved_timers():
            try: os.waitpid(row['pid'], 0)
            except ChildProcessError: pass   # already ended and collected

    def test_a_timer_goes_off_and_reports(self):
        calls = self.fake_mac()
        a.start_timer(1, 'tea timer', 'Your tea timer is done.')
        identifier = a.timers()[0]['task']
        self.assertEqual(self.task(identifier)['status'], 'running')
        self.until(lambda: self.task(identifier)['status'] == 'done', why='timer should go off')
        said = calls.read_text()
        self.assertIn('say Your tea timer is done.', said); self.assertEqual(said.count('afplay'), 3)
        self.assertEqual(self.task(identifier)['progress'], 'Went off'); self.assertEqual(self.problems(), [])

    def test_a_cancelled_timer_never_reports_going_off(self):
        calls = self.fake_mac()
        a.start_timer(2, 'pasta timer', 'Pasta is done.')
        row = a.timers()[0]
        self.assertEqual(a.quick_timer('cancel my timer'), 'Cancelled your pasta timer.')
        time.sleep(3)
        _, status = os.waitpid(row['pid'], 0)
        self.assertTrue(os.WIFSIGNALED(status)); self.assertEqual(os.WTERMSIG(status), signal.SIGTERM)   # the shell was stopped, not finished
        t = self.task(row['task'])
        self.assertEqual((t['status'], t['why']), ('cancelled', 'You cancelled it.'))
        self.assertFalse(calls.exists() and 'Pasta' in calls.read_text())
        self.assertEqual([r['event'] for r in a.task_rows()], ['task.created', 'task.started', 'task.cancelled'])

    def test_a_timer_whose_report_cannot_run_fails_visibly(self):
        self.fake_mac()
        with mock.patch.object(a, 'ME', os.path.join(self.dir.name, 'missing.py')):
            a.start_timer(1, 'egg timer', 'Eggs.')
        identifier = a.timers()[0]['task']
        self.rung()
        self.assertEqual(self.task(identifier)['status'], 'running')
        t = self.task(identifier, now=time.time() + 400)
        self.assertEqual((t['status'], t['why']), ('failed', 'It never reported going off.'))

    def test_two_timers_at_once(self):
        self.fake_mac()
        a.start_timer(1, 'one', 'One.'); a.start_timer(1, 'two', 'Two.')
        ids = [r['task'] for r in a.timers()]
        self.until(lambda: all(self.task(i)['status'] == 'done' for i in ids), why='both timers')


class NewsroomRealTests(Scratch):
    def test_no_internet_through_the_real_command(self):
        self.fake_mac()
        dead = 'http://127.0.0.1:9'
        out = subprocess.run(['/bin/sh', str(ROOT / 'atticus.py'), '--newsroom'], capture_output=True, text=True, timeout=120,
                             env={**os.environ, 'HTTPS_PROXY': dead, 'HTTP_PROXY': dead, 'https_proxy': dead, 'http_proxy': dead,
                                  'ATTICUS_APP': os.path.join(self.dir.name, 'no-app')})   # never signals the real running F.R.I.D.A.Y
        self.assertIn('No briefing.', out.stdout)
        [t] = a.task_list()
        self.assertEqual((t['kind'], t['status'], t['why']), ('newsroom', 'failed', 'No news source could be reached.'))


class ManyWritersTests(Scratch):
    def test_threads_and_processes_together_with_trimming(self):
        code = ('import importlib.util,sys;w=sys.argv[2];s=importlib.util.spec_from_file_location("x",sys.argv[1]);m=importlib.util.module_from_spec(s);'
                'sys.argv=["atticus.py"];s.loader.exec_module(m);m.TASK_COMPACT_BYTES=3000;m.ROUTE_KEEP_BYTES=3000\n'
                'for i in range(80):\n m.task_event("task.created",f"{w}-{i}",title="é✓ "+w);m.task_event("task.started",f"{w}-{i}");m.route_write({"ask":f"ask-{w}-{i}","outcome":"completed"})')
        procs = [subprocess.Popen([sys.executable, '-c', code, str(ROOT / 'atticus.py'), f'p{n}'], env={**os.environ, 'ATTICUS_DIR': self.dir.name}) for n in range(4)]
        with mock.patch.object(a, 'TASK_COMPACT_BYTES', 3000):
            threads = [threading.Thread(target=lambda n=n: [a.task_event('task.created', f't{n}-{i}') for i in range(80)]) for n in range(3)]
            for t in threads: t.start()
            for t in threads: t.join()
        for p in procs: self.assertEqual(p.wait(timeout=120), 0)
        tasks = a.task_fold(a.task_rows())
        self.assertEqual(len(tasks), 4 * 80 + 3 * 80)   # nothing live was trimmed or lost
        self.assertEqual(sum(t['title'] == 'é✓ p2' for t in tasks.values()), 80)
        with open(a.tasks_path(), encoding='utf-8') as f:
            for line in f: json.loads(line)   # no line torn by two writers
        self.assertEqual(self.problems(), [])

    def test_trimming_keeps_live_jobs_forever(self):
        old = time.time() - 30 * 86400
        with open(a.tasks_path(), 'w') as f:
            f.write(json.dumps({'event': 'task.created', 'id': 'ancient-live', 'at': old}) + '\n')
            f.write(json.dumps({'event': 'task.started', 'id': 'ancient-live', 'at': old}) + '\n')
            f.writelines(json.dumps({'event': e, 'id': f'old{i}', 'at': old}) + '\n' for i in range(200) for e in ('task.created', 'task.completed'))
        with mock.patch.object(a, 'TASK_COMPACT_BYTES', 1000): a.task_event('task.created', 'fresh')
        self.assertEqual(set(a.task_fold(a.task_rows())), {'ancient-live', 'fresh'})


class AgentAgreementTests(Scratch):
    """Every way an agent can end, the list says the same as the agent's own record."""

    def setUp(self):
        super().setUp()
        p = mock.patch.multiple(a, HOME=self.dir.name, PREFS=str(Path(self.dir.name) / 'settings.json'),
                                pref=lambda k, d: {'safe': True, 'agentUserTools': False, 'draw': False}.get(k, d))
        p.start(); self.addCleanup(p.stop)
        self.worker = Path(self.dir.name) / 'worker.py'; self.worker.write_text(fixture.WORKER)
        self.procs = []
        self.manager = self.make(); self.addCleanup(lambda: self.manager.close())

    def make(self):
        def launch(row):
            proc = subprocess.Popen([sys.executable, str(self.worker)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                    start_new_session=True, cwd=row['directory'], env={**os.environ, 'FIXTURE_MODEL_OFFER': a.MODEL_OFFER})
            proc.ask = row['directory']; self.procs.append(proc); return proc
        return a.Agents(emit=lambda e: None, launch=launch)

    def agree(self):
        for row in self.manager.rows.values():
            if row.get('status') == 'idle': continue
            t = self.task('agent-' + row['id'])
            self.assertIsNotNone(t, row['id'])
            self.assertEqual(t['status'], MAPPED[row['status']], f'agent {row["status"]} but list {t["status"]}')

    def run_to_end(self, brief, always_die=False):
        row = self.manager.prepare({'title': brief[:20], 'brief': brief, 'context': '', 'connectors': []})
        if always_die: Path(row['directory'], 'die-always').write_text('')
        self.manager.start(row['id'])
        self.until(lambda: row.get('status') in ('done', 'failed', 'stopped') and self.task('agent-' + row['id'])['status'] in a.TASK_ENDED, why=brief)
        return row

    def test_done_failed_and_worker_crash(self):
        self.assertEqual(self.run_to_end('Fixture brief')['status'], 'done')
        self.assertEqual(self.run_to_end('FAIL fixture')['status'], 'failed')
        recovered = self.run_to_end('DIE once')   # the worker crashes, is started again once, and finishes
        self.assertEqual(recovered['status'], 'done')
        crashed = self.run_to_end('DIE fixture', always_die=True)
        self.assertEqual(crashed['status'], 'failed')
        self.assertTrue(self.task('agent-' + crashed['id'])['why'])   # a crash always carries a reason
        self.agree(); self.assertEqual(self.problems(), [])

    def test_cancel_while_running_and_while_offered(self):
        running = self.manager.prepare({'title': 'Wait', 'brief': 'WAIT fixture', 'context': '', 'connectors': []})
        self.manager.start(running['id'])
        self.until(lambda: self.task('agent-' + running['id'])['status'] == 'running')
        offered = self.manager.prepare({'title': 'Offer', 'brief': 'WAIT other', 'context': '', 'connectors': []})
        for row in (running, offered): self.manager.command({'action': 'cancel', 'id': row['id']})
        self.until(lambda: all(self.task('agent-' + r['id'])['status'] == 'cancelled' for r in (running, offered)))
        self.agree()

    def test_restart_mid_task(self):
        row = self.manager.prepare({'title': 'Long', 'brief': 'WAIT fixture', 'context': '', 'connectors': []})
        self.manager.start(row['id'])
        self.until(lambda: self.task('agent-' + row['id'])['status'] == 'running')
        self.manager.close()
        for p in self.procs:
            try: p.kill()
            except OSError: pass
        self.manager = self.make()   # the app restarted: a new manager, a new memory of what it reported
        self.until(lambda: self.manager.rows[row['id']].get('status') != 'running' or self.task('agent-' + row['id'])['retries'] > 0, why='revive')
        time.sleep(.5)
        self.agree()
        self.assertEqual(sum(r['event'] == 'task.created' for r in a.task_rows()), 1)
        self.assertEqual(self.problems(), [])

    def test_a_broken_hook_never_stops_the_agent(self):
        with mock.patch.object(a, 'agent_task_update', side_effect=RuntimeError('boom')):
            row = self.manager.prepare({'title': 'Go', 'brief': 'Fixture brief', 'context': '', 'connectors': []})
            self.manager.start(row['id'])
            self.until(lambda: row.get('status') == 'done', why='agent should finish anyway')
        self.assertTrue(any('Could not follow agent ' + row['id'] + ': RuntimeError: boom' in p for p in self.problems()))

    def test_steps_reach_the_list_but_not_every_tick(self):
        row = self.manager.prepare({'title': 'Steps', 'brief': 'WAIT fixture', 'context': '', 'connectors': []})
        seen = {}
        a.agent_task_update(dict(row, status='running', step='One'), seen)
        for i in range(20): a.agent_task_update(dict(row, status='running', step=f'Step {i}'), seen)   # within a second: held back
        progress = [r for r in a.task_rows() if r['event'] == 'task.progress']
        self.assertEqual(progress, [])
        seen[row['id']] = (seen[row['id']][0], seen[row['id']][1], time.time() - 2)
        a.agent_task_update(dict(row, status='running', step='Later'), seen)
        self.assertEqual(self.task('agent-' + row['id'])['progress'], 'Later')
        a.agent_task_update(dict(row, status='done', step='Step 19'), seen)   # the final status is never held back
        self.assertEqual(self.task('agent-' + row['id'])['status'], 'done')


class RouteAgreementTests(Scratch):
    def test_every_ending_has_exactly_one_route(self):
        endings = {
            'fast': lambda: a.log_turn('t', 'r', time.time(), model='instant', path='instant', attempt_usd=[]),
            'chat': lambda: a.log_turn('t', 'r', time.time()),
            'agent': lambda: (a.checkpoint(handoff_ids=['h']), a.end_turn('handed_off', emit=False), a.log_turn('t', '', time.time())),
            'failed': lambda: a.end_turn('failed', emit=False),
            'crashed': lambda: a.end_turn('crashed', emit=False),
            'exit': lambda: a.end_turn(),
        }
        for name, end in endings.items():
            a.begin_turn('t'); end(); a.end_turn()   # the exit hook always runs too
        rows = a.routes()
        self.assertEqual(len(rows), len(endings))
        self.assertEqual([(r['route'], r['outcome']) for r in rows],
                         [('fast', 'completed'), ('chat', 'completed'), ('agent', 'handed_off'), ('chat', 'failed'), ('chat', 'crashed'), ('chat', 'cancelled')])
        with open(os.path.join(self.dir.name, 'routes.jsonl')) as f: lines = [json.loads(l) for l in f]
        self.assertEqual(sum(l.get('outcome') == 'started' for l in lines), len(endings))
        self.assertEqual(len(lines), 2 * len(endings))

    def test_the_real_quick_command_path(self):
        out = subprocess.run(['/bin/sh', str(ROOT / 'atticus.py'), '--fast', 'what is 2 plus 2'], capture_output=True, text=True, timeout=60,
                             env={**os.environ, 'ATTICUS_DIR': self.dir.name})
        self.assertIn('4', out.stdout)
        [r] = a.routes()
        self.assertEqual((r['route'], r['how'], r['outcome'], r['words']), ('fast', 'instant', 'completed', 'what is 2 plus 2'))

    def test_a_probe_that_is_not_a_quick_command(self):
        out = subprocess.run(['/bin/sh', str(ROOT / 'atticus.py'), '--fast', 'write me a poem about the sea'], capture_output=True, text=True, timeout=60,
                             env={**os.environ, 'ATTICUS_DIR': self.dir.name})
        self.assertEqual(out.returncode, 1)
        self.assertEqual(a.routes(now=time.time() + 3600), [])   # handed to the full ask, which logs its own path


if __name__ == '__main__': unittest.main()
