"""The Control Room's Agents panel reads only the one task list: what shows, in what order, with failures kept visible."""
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
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        for p in (mock.patch.object(a, 'DIR', self.dir.name), mock.patch.object(a, 'NEWS_DIR', os.path.join(self.dir.name, 'newsroom'))):
            p.start(); self.addCleanup(p.stop)
        self.addCleanup(a.TURN.clear)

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
        self.assertEqual(a.control_problems(), 1)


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
        self.assertEqual((state['problems'], state['last'], state['reading']), (0, None, False))

    def test_latest_ask_and_its_path(self):
        a.begin_turn('what time is it'); a.log_turn('what time is it', "It's 9.", time.time(), model='instant', path='instant', attempt_usd=[]); a.TURN.clear()
        last = self.quiet_state()['last']
        self.assertEqual((last['route'], last['outcome'], last['words']), ('fast', 'completed', 'what time is it'))
        self.assertRegex(last['at'], r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$')

    def test_a_failing_part_leaves_the_rest_and_is_written_down(self):
        with mock.patch.object(a, 'control_tasks', side_effect=RuntimeError('boom')):
            state = self.quiet_state()
        self.assertNotIn('tasks', state); self.assertIn('transcript', state); self.assertIn('problems', state)
        self.assertIn('Control Room could not read tasks: RuntimeError: boom', a.task_problems()[-1])
        self.assertEqual(self.quiet_state()['problems'], 1)   # and the panel then says so

    def test_the_real_command(self):
        a.task_event('task.created', 'agent-x', kind='agent', title='Inbox triage'); a.task_event('task.started', 'agent-x', progress='Reading mail')
        out = subprocess.run(['/bin/sh', str(ROOT / 'atticus.py'), '--control-state'], capture_output=True, text=True, timeout=120,
                             env={**os.environ, 'ATTICUS_DIR': self.dir.name})
        self.assertEqual(out.returncode, 0, out.stderr)
        state = json.loads(out.stdout)
        self.assertEqual(state['tasks'][0]['title'], 'Inbox triage')


@unittest.skipUnless(shutil.which('node'), 'needs node to run the page script')
class PageTests(unittest.TestCase):
    """The panel's own script, run as written, on the states the Python side makes."""

    def render(self, state):
        script = PAGE[PAGE.index('<script>') + 8:]
        pieces = [re.search(r'^const esc = .*$', script, re.M)[0], re.search(r'^const mmss = .*$', script, re.M)[0],
                  script[script.index('const ENDED'):script.index('window.control = {')]]
        code = '\n'.join(pieces) + '\nprocess.stdout.write(taskRows(JSON.parse(process.argv[1])))'
        return subprocess.run(['node', '-e', code, json.dumps(state)], capture_output=True, text=True, timeout=60, check=True).stdout

    def test_each_kind_and_status(self):
        html = self.render({'tasks': [
            {'kind': 'agent', 'title': 'Draft email', 'status': 'needs-you', 'step': '', 'why': '', 'retries': 0},
            {'kind': 'newsroom', 'title': 'News briefing', 'status': 'running', 'step': 'Gathering the news', 'why': '', 'retries': 0},
            {'kind': 'timer', 'title': 'tea timer', 'status': 'running', 'step': '', 'why': '', 'retries': 0, 'left': 192},
            {'kind': 'agent', 'title': 'Laptop research', 'status': 'failed', 'step': '', 'why': 'The site blocked the search.', 'retries': 2},
            {'kind': 'timer', 'title': 'pasta timer', 'status': 'done', 'step': 'Went off', 'why': '', 'retries': 0}],
            'problems': 2, 'briefing': '9:00 AM', 'last': {'at': '2026-12-03 20:31:05', 'route': 'fast', 'words': 'what time is it'}})
        for piece in ('DRAFT EMAIL', 'NEEDS YOU', 'NEWSROOM', 'GATHERING THE NEWS', 'TIMER · TEA', '3:12 LEFT', 'LAPTOP RESEARCH', 'FAILED · RETRY 2',
                      'The site blocked the search.', 'TIMER · PASTA', 'WENT OFF', '2 PROBLEMS TODAY', 'DAILY BRIEFING', '9:00 AM',
                      '20:31:05 <b>FAST</b> · what time is it'):
            self.assertIn(piece, html)
        self.assertLess(html.index('DRAFT EMAIL'), html.index('NEWSROOM'))
        self.assertIn('color:var(--rose)">FAILED', html); self.assertIn('color:var(--rose)">NEEDS YOU', html)

    def test_words_are_shown_never_run(self):
        html = self.render({'tasks': [{'kind': 'agent', 'title': '<img src=x onerror=alert(1)>', 'status': 'failed', 'step': '', 'retries': 0,
                                       'why': '"><script>alert(2)</script>'}], 'last': {'at': 'x', 'route': '<b>', 'words': '<i>hi</i>'}})
        self.assertNotIn('<img', html); self.assertNotIn('<script', html); self.assertNotIn('<i>hi', html)
        self.assertIn('&lt;img src=x onerror=alert(1)&gt;'.upper().replace('&LT;', '&lt;').replace('&GT;', '&gt;'), html)

    def test_empty_and_missing_parts(self):
        html = self.render({})
        self.assertIn('Nothing running.', html); self.assertIn('<b>friday</b> core online', html)
        self.assertIn('NOTHING', self.render({'tasks': [{'kind': 'agent', 'title': 'Nothing', 'status': 'queued', 'retries': 0}]}).upper())
        self.assertIn('READING ALOUD', self.render({'reading': True}))
        self.assertIn('1 PROBLEM TODAY', self.render({'problems': 1}))


WHOLE_PAGE = r"""
// The page's whole script, run as written against a stand-in DOM that remembers what is written to each element.
const vm = require('vm')
function stub(store = {}) {
  const f = function () { return stub() }
  return new Proxy(f, {
    get(t, k) { if (k === Symbol.toPrimitive) return () => 0; if (k === 'then') return undefined; return k in store ? store[k] : (store[k] = stub()) },
    set(t, k, v) { store[k] = v; return true },
    apply() { return stub() },
  })
}
const elements = {}
const document = stub({ getElementById: id => elements[id] || (elements[id] = stub({ id })) })
const window = stub({ matchMedia: () => ({ matches: false, addEventListener() {} }) })
const ctx = { document, window, matchMedia: window.matchMedia, setInterval: () => 0, setTimeout: () => 0, clearTimeout: () => 0,
              requestAnimationFrame: () => 0, performance: { now: () => 0 }, console }
ctx.globalThis = ctx
vm.createContext(ctx)
vm.runInContext(process.argv[1], ctx)
const calls = JSON.parse(process.argv[2])
for (const [name, ...args] of calls) ctx.window.control[name](...args)
const read = (id, key) => elements[id] ? String(elements[id][key]) : ''
process.stdout.write(JSON.stringify({ agents: read('agents', 'innerHTML'), running: read('running', 'textContent'),
                                      talk: read('talk', 'innerHTML'), live: read('live', 'innerHTML') }))
"""


@unittest.skipUnless(shutil.which('node'), 'needs node to run the page script')
class WholePageTests(unittest.TestCase):
    """The full update() and live() as written: a clash or slip anywhere in them would blank the whole Control Room."""

    def run_page(self, calls):
        script = PAGE[PAGE.index('<script>') + 8:PAGE.rindex('</script>')]
        window_control = 'window.control = {'
        self.assertIn(window_control, script)
        out = subprocess.run(['node', '-e', WHOLE_PAGE, script, json.dumps(calls)], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_a_full_refresh_with_live_words_on_screen(self):
        state = {'tasks': [{'kind': 'agent', 'title': 'Inbox triage', 'status': 'needs-you', 'step': '', 'why': '', 'retries': 0},
                           {'kind': 'timer', 'title': 'tea timer', 'status': 'running', 'step': '', 'why': '', 'retries': 0, 'left': 61}],
                 'transcript': [{'you': 'hello', 'friday': 'Hi, boss.'}], 'last': {'at': '2026-12-03 20:31:05', 'route': 'chat', 'words': 'hello'}}
        out = self.run_page([['live', 'heard', 'what time is it'], ['update', state], ['live', 'answer', "It's nine."], ['update', state]])
        self.assertIn('INBOX TRIAGE', out['agents']); self.assertIn('1:01 LEFT', out['agents']); self.assertEqual(out['running'], '1 NEED YOU')
        self.assertIn('Hi, boss.', out['talk']); self.assertIn('It&#39;s nine.'.replace('&#39;', "'"), out['live'])

    def test_counts_and_an_empty_screen(self):
        out = self.run_page([['update', {}]])
        self.assertIn('Nothing running.', out['agents']); self.assertEqual(out['running'], '')
        out = self.run_page([['update', {'tasks': [{'kind': 'agent', 'title': 'A', 'status': 'running', 'retries': 0},
                                                   {'kind': 'agent', 'title': 'B', 'status': 'failed', 'why': 'x', 'retries': 0}]}]])
        self.assertEqual(out['running'], '1 RUNNING')   # a failed job is shown, never counted as running


class PageWiringTests(unittest.TestCase):
    def test_update_uses_only_the_task_list(self):
        update = PAGE[PAGE.index('  update(s) {'):PAGE.index('  live(kind, text) {')]
        self.assertIn("$('agents').innerHTML = taskRows(s)", update)
        self.assertNotIn('s.agents', PAGE); self.assertNotIn('s.timers', PAGE)
        self.assertIn("needs ? needs + ' NEED YOU' : active.length ? active.length + ' RUNNING' : ''", update)

    def test_reactor_is_thirty_percent_smaller(self):
        self.assertIn('.reactor{position:relative;width:min(70%,43.4vh);aspect-ratio:1}', PAGE)   # 0.7 × (100%, 62vh)

    def test_light_on_the_mac(self):
        self.assertIn('body.paused .layer,body.paused .cur{animation-play-state:paused}', PAGE)
        self.assertIn('@media (prefers-reduced-motion:reduce){.layer,.cur{animation:none}}', PAGE)
        self.assertIn('#agents{display:flex;flex-direction:column;gap:10px;font-size:12px;flex:1;min-height:0;overflow-y:auto}', PAGE)


if __name__ == '__main__': unittest.main()
