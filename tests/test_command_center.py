"""F.R.I.D.A.Y Command Center (the Control Room window): markets, live feed, today, ask paths, and the page that shows them."""
import importlib.util, json, os, re, shutil, subprocess, sys, tempfile, time, unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_cc', ROOT / 'atticus.py')
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
PAGE = (ROOT / 'ui' / 'control.html').read_text()
REAL_REFRESH_SOON = a.markets_refresh_soon
REAL_BACKGROUND_SOON = a.background_refresh_soon
SWIFT = (ROOT / 'Atticus.swift').read_text()


class Scratch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        for p in (mock.patch.object(a, 'DIR', self.dir.name), mock.patch.object(a, 'NEWS_DIR', os.path.join(self.dir.name, 'newsroom'))):
            p.start(); self.addCleanup(p.stop)
        self.addCleanup(a.TURN.clear)
        p = mock.patch.object(a, 'markets_refresh_soon', return_value=False); p.start(); self.addCleanup(p.stop)   # no real background fetch from a test
        p = mock.patch.object(a, 'background_refresh_soon', return_value=False); p.start(); self.addCleanup(p.stop)   # nor weather, music or calendar

    def write(self, *rows):
        with open(a.tasks_path(), 'a') as f: f.writelines(json.dumps(r) + '\n' for r in rows)


def ev(event, identifier, at, **fields): return {'event': event, 'id': identifier, 'at': at, **fields}


class MarketTests(Scratch):
    def quote(self, name, symbol, digits=2):
        self.calls.append((symbol, digits))
        return None if symbol in self.down else {'name': name, 'price': 1.16421 if digits == 4 else 6812.4, 'change_pct': -0.5 if symbol.startswith('^D') else 0.4}

    def setUp(self):
        super().setUp(); self.calls, self.down = [], set()
        p = mock.patch.object(a, 'news_quote', side_effect=self.quote); p.start(); self.addCleanup(p.stop)
        self.popen = mock.patch.object(a.subprocess, 'Popen').start(); self.addCleanup(mock.patch.stopall)
        p = mock.patch.object(a, 'markets_refresh_soon', REAL_REFRESH_SOON); p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(a, 'background_refresh_soon', REAL_BACKGROUND_SOON); p.start(); self.addCleanup(p.stop)

    def age(self, name, secs):
        path = os.path.join(self.dir.name, name); t = time.time() - secs; os.utime(path, (t, t))

    def test_every_ticker_in_three_groups_with_currency_precision(self):
        self.assertEqual(a.markets_refresh(), 'ok')
        m = a.control_markets()
        self.assertEqual([g['label'] for g in m['groups']], ['EXCHANGES', 'STOCKS', 'INDIA', 'CURRENCIES'])
        self.assertEqual(sum(len(g['items']) for g in m['groups']), 25)
        self.assertEqual([q['name'] for q in m['groups'][2]['items']], ['NIFTY 50', 'SENSEX', 'BANK NIFTY', 'RELIANCE', 'TCS', 'HDFC BANK', 'INFOSYS'])
        self.assertEqual(dict(self.calls)['^NSEI'], 2); self.assertEqual(dict(self.calls)['RELIANCE.NS'], 2)   # rupee prices keep 2 decimals
        self.assertEqual(dict(self.calls)['EURUSD=X'], 4); self.assertEqual(dict(self.calls)['BTC-USD'], 2); self.assertEqual(dict(self.calls)['AAPL'], 2)
        dow = next(q for q in m['groups'][0]['items'] if q['name'] == 'DOW'); self.assertEqual(dow['pct'], -0.5)

    def test_the_panel_never_looks_anything_up_itself(self):
        """The freeze: 25 lookups took longer than the 5-second refresh. The panel must only ever read a file."""
        with mock.patch.object(a, 'news_quote', side_effect=lambda *x: time.sleep(30)):
            start = time.time(); self.assertIsNone(a.control_markets()); took = time.time() - start
        self.assertLess(took, 0.5)
        self.assertEqual(self.calls, [])
        self.popen.assert_called_once()   # the lookups were handed to a process of their own
        args, kw = self.popen.call_args
        self.assertEqual(args[0], ['/bin/sh', a.ME, '--markets-refresh'])
        self.assertEqual(kw['env']['ATTICUS_DIR'], self.dir.name)   # it writes where this reading looks
        self.assertTrue(kw['start_new_session'])
        for stream in ('stdin', 'stdout', 'stderr'): self.assertEqual(kw[stream], a.subprocess.DEVNULL)   # never holds the window's pipe open

    def test_fresh_prices_start_nothing(self):
        a.markets_refresh(); n = len(self.calls)
        m = a.control_markets(); a.control_markets()
        self.assertEqual(len(m['groups']), 4); self.assertEqual(len(self.calls), n)
        self.popen.assert_not_called()

    def test_stale_prices_are_shown_while_one_fetch_starts_and_not_another_for_two_minutes(self):
        a.markets_refresh(); old = a.control_markets()
        self.age('control-markets.json', a.MARKETS_SECS + 1)
        self.assertEqual(a.control_markets(), old)   # the last prices stay on screen meanwhile
        self.assertEqual(a.control_markets(), old)
        self.assertEqual(self.popen.call_count, 1)   # every 5 s, but only one start
        self.age('control-markets.try', a.MARKETS_RETRY_SECS + 1)
        a.control_markets(); self.assertEqual(self.popen.call_count, 2)

    def test_offline_keeps_the_last_prices_and_their_time(self):
        self.down = {'AAPL'}
        self.assertEqual(a.markets_refresh(), 'ok'); m = a.control_markets()
        self.assertNotIn('AAPL', [q['name'] for g in m['groups'] for q in g['items']])
        self.down = {s for _, items in a.MARKET_GROUPS for _, s in items}   # now nothing answers
        self.assertEqual(a.markets_refresh(), 'Offline: kept the last prices.')
        self.assertEqual(a.control_markets()['at'], m['at'])

    def test_every_run_leaves_its_outcome_and_length(self):
        a.markets_refresh()
        with open(os.path.join(self.dir.name, 'control-markets.last')) as f: last = json.load(f)
        self.assertEqual(last['result'], 'ok'); self.assertLess(last['secs'], 5); self.assertLess(time.time() - last['at'], 5)

    def test_only_one_fetch_at_a_time(self):
        Path(self.dir.name, 'control-markets.lock').touch()
        self.assertEqual(a.markets_refresh(), 'Already fetching.'); self.assertEqual(self.calls, [])
        self.age('control-markets.lock', a.MARKETS_FETCH_DEADLINE * 2 + 5)   # left by a fetch that was killed
        self.assertEqual(a.markets_refresh(), 'ok')
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, 'control-markets.lock')))   # and let go of afterwards

    def test_a_hung_fetch_gives_up_writes_it_down_and_lets_go(self):
        with mock.patch.object(a, 'MARKETS_FETCH_DEADLINE', 1), mock.patch.object(a, 'control_markets_fetch', side_effect=lambda: time.sleep(30)):
            start = time.time(); self.assertEqual(a.markets_refresh(), 'Failed.'); took = time.time() - start
        self.assertLess(took, 5)
        self.assertIn('could not read markets: TimeoutError', a.task_problems()[-1])
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, 'control-markets.lock')))
        self.assertEqual(a.signal.alarm(0), 0); self.assertEqual(a.signal.getsignal(a.signal.SIGALRM), a.signal.SIG_DFL)

    def test_a_fetch_that_cannot_start_is_written_down(self):
        self.popen.side_effect = OSError('no such file')
        self.assertIsNone(a.control_markets())
        self.assertIn('could not start the markets fetch: OSError: no such file', a.task_problems()[-1])

    def test_the_command_line_runs_it_and_always_ends_the_process(self):
        with mock.patch.object(a, 'markets_refresh', return_value='ok') as run, mock.patch.object(a.os, '_exit') as end, \
             mock.patch('builtins.print') as out, mock.patch.object(a.sys, 'argv', ['atticus.py', '--markets-refresh']):
            a.main()
        run.assert_called_once_with(); out.assert_called_once_with('ok'); end.assert_called_once_with(0)


class RealMarketsProcessTests(unittest.TestCase):
    """The real command, through a pipe the way the window reads it: it must answer at once and leave the fetch running on its own."""

    def test_the_window_gets_its_answer_without_waiting_for_the_markets(self):
        with tempfile.TemporaryDirectory() as home:
            start = time.time()
            out = subprocess.run(['/bin/sh', str(ROOT / 'atticus.py'), '--control-state'], capture_output=True, text=True, timeout=60,
                                 env={**os.environ, 'ATTICUS_DIR': home})
            took = time.time() - start
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn('markets', json.loads(out.stdout))
            self.assertLess(took, 4)   # the pipe closed at once: the background fetch does not hold it open
            self.assertTrue(os.path.exists(os.path.join(home, 'control-markets.try')))   # and the fetch was started
            last = os.path.join(home, 'control-markets.last')
            for _ in range((a.MARKETS_FETCH_DEADLINE + 15) * 10):   # the fetch finishes on its own, online or not, and says how it went
                if os.path.exists(last): break
                time.sleep(0.1)
            self.assertTrue(os.path.exists(last), 'the background markets fetch never finished')
            with open(last) as f: self.assertIn(json.load(f)['result'], ('ok', 'Offline: kept the last prices.'))
            self.assertFalse(os.path.exists(os.path.join(home, 'control-markets.lock')))   # and let go of its lock


class CalendarTests(Scratch):
    def reply(self, stdout=None, error=None):
        def run(cmd, **kw):
            self.cmd, self.sent = cmd, json.loads(kw['input'])
            if error: raise error
            return subprocess.CompletedProcess(cmd, 0, stdout, '')
        return mock.patch.object(a.subprocess, 'run', side_effect=run)

    def test_todays_timed_events(self):
        out = json.dumps({'events': [{'title': 'Team sync', 'start': '2026-12-03T13:30:00-05:00'},
                                     {'title': 'Holiday', 'start': '2026-12-03T00:00:00-05:00', 'allDay': True}, {'title': 'Broken'}]})
        with self.reply(out): rows = a.control_calendar(datetime.fromisoformat('2026-12-03T15:00:00-05:00'))
        self.assertEqual(self.cmd, [a.APP, '--calendar'])
        self.assertEqual((self.sent['action'], self.sent['from'][:19], self.sent['to'][:19]), ('list', '2026-12-03T00:00:00', '2026-12-03T23:59:59'))   # the whole day
        self.assertEqual([r['title'] for r in rows], ['Team sync'])   # all-day and broken rows left out
        self.assertEqual(rows[0]['start'], datetime.fromisoformat('2026-12-03T13:30:00-05:00').timestamp())

    def test_no_access_no_app_or_a_hang_is_none(self):
        with self.reply('{"error": "Calendar access is off"}'): self.assertIsNone(a.control_calendar())
        with self.reply('not json'): self.assertIsNone(a.control_calendar())
        with self.reply(error=FileNotFoundError()): self.assertIsNone(a.control_calendar())
        with self.reply(error=subprocess.TimeoutExpired('x', 10)): self.assertIsNone(a.control_calendar())


class TodayTests(Scratch):
    def today(self, now, cal=(), when=(9, 0)):
        # the Today panel reads the calendar file the background fetch keeps, never the helper itself
        with mock.patch.object(a, 'control_background', side_effect=lambda name: (list(cal), 1) if name == 'calendar' else (None, None)), \
             mock.patch.object(a, 'briefing_time', return_value=when):
            return a.control_today(now)

    def test_in_time_order_with_done_next_later(self):
        now = datetime(2026, 12, 3, 21, 0).timestamp()
        self.write(ev('task.created', 'news-1', now - 43000, kind='newsroom'), ev('task.completed', 'news-1', now - 42900),
                   ev('task.created', 'timer-1', now - 60, kind='timer', title='pasta timer', ends=now + 480, deadline=now + 780), ev('task.started', 'timer-1', now - 60),
                   ev('task.created', 'timer-2', now - 3000, kind='timer', title='tea timer', ends=now - 2700), ev('task.cancelled', 'timer-2', now - 2900))
        rows = self.today(now, cal=[{'title': 'Team sync', 'start': now - 27000}])
        self.assertEqual([(r['title'], r['state']) for r in rows],
                         [('Daily briefing', 'done'), ('Team sync', 'done'), ('pasta timer', 'next'), ('Daily briefing · tomorrow', 'later')])   # a cancelled timer isn't shown

    def test_the_briefing_is_done_only_if_it_really_ran(self):
        now = datetime(2026, 12, 3, 12, 0).timestamp()
        self.assertEqual(self.today(now)[0]['state'], 'missed')
        self.write(ev('task.created', 'news-1', now - 9000, kind='newsroom'), ev('task.failed', 'news-1', now - 8900, why='No news source could be reached.'))
        self.assertEqual(self.today(now)[0]['state'], 'failed')
        self.write(ev('task.created', 'news-2', now - 600, kind='newsroom'), ev('task.completed', 'news-2', now - 500))
        self.assertEqual(self.today(now)[0]['state'], 'done')
        self.assertEqual(self.today(datetime(2026, 12, 3, 8, 0).timestamp())[0]['state'], 'next')   # before 9: still to come

    def test_a_timer_that_never_went_off_shows_it(self):
        now = datetime(2026, 12, 3, 21, 0).timestamp()
        self.write(ev('task.created', 'timer-1', now - 1000, kind='timer', title='egg timer', ends=now - 700, deadline=now - 400), ev('task.started', 'timer-1', now - 1000))
        self.assertIn(('egg timer', 'failed'), [(r['title'], r['state']) for r in self.today(now, when=None)])

    def test_at_most_five_keeping_what_is_ahead(self):
        now = datetime(2026, 12, 3, 15, 0).timestamp()
        cal = [{'title': f'Past {i}', 'start': now - 3600 * (i + 1)} for i in range(4)] + [{'title': f'Next {i}', 'start': now + 600 * (i + 1)} for i in range(4)]
        rows = self.today(now, cal=cal, when=None)
        self.assertEqual(len(rows), 5)
        self.assertEqual([r['state'] for r in rows], ['done', 'done', 'next', 'later', 'later'])   # the last two that happened, then what's coming
        self.assertEqual(self.today(now, cal=[], when=None), [])


class FeedAndPathTests(Scratch):
    def test_feed_needs_you_first_then_newest_endings_of_the_last_day(self):
        now = time.time()
        self.write(ev('task.created', 'agent-1', now - 100, kind='agent', title='Draft email'), ev('task.waiting', 'agent-1', now - 90, status='needs-you'),
                   ev('task.created', 'agent-2', now - 500, kind='agent', title='Research'), ev('task.failed', 'agent-2', now - 20, why='Blocked.'),   # newer than the ask for your yes
                   ev('task.created', 'timer-1', now - 800, kind='timer', title='tea timer'), ev('task.completed', 'timer-1', now - 700, progress='Went off'),
                   ev('task.created', 'news-1', now - 90000, kind='newsroom', title='News briefing'), ev('task.completed', 'news-1', now - 89000),
                   ev('task.created', 'agent-3', now - 50, kind='agent', title='Working'), ev('task.started', 'agent-3', now - 40))
        feed = a.control_feed(now)
        self.assertEqual([(f['title'], f['status'], f['sub']) for f in feed],
                         [('Draft email', 'needs-you', 'Waiting for your yes'), ('Research', 'failed', 'Blocked.'), ('tea timer', 'done', 'Went off')])

    def test_paths_count_today_only_with_average_time(self):
        today, yesterday = time.strftime('%Y-%m-%d'), time.strftime('%Y-%m-%d', time.localtime(time.time() - 86400))
        rows = [{'ask': 'ask-1', 'at': f'{today} 09:00:00', 'route': 'fast', 'secs': 0.2, 'outcome': 'completed'},
                {'ask': 'ask-2', 'at': f'{today} 09:01:00', 'route': 'fast', 'secs': 0.4, 'outcome': 'completed'},
                {'ask': 'ask-3', 'at': f'{today} 09:02:00', 'route': 'chat', 'secs': 6.0, 'outcome': 'completed'},
                {'ask': 'ask-4', 'at': f'{yesterday} 09:00:00', 'route': 'agent', 'secs': 40, 'outcome': 'handed_off'},
                {'ask': 'ask-5', 'at': f'{today} 09:03:00', 'outcome': 'started'}]
        with open(os.path.join(self.dir.name, 'routes.jsonl'), 'w') as f: f.writelines(json.dumps(r) + '\n' for r in rows)
        self.assertEqual(a.control_paths(), {'fast': {'count': 2, 'avg': 0.3}, 'chat': {'count': 1, 'avg': 6.0}, 'agent': {'count': 0, 'avg': None}})


class ApprovalsInboxTests(Scratch):
    def agent(self, identifier, title, question, status='needs-you'):
        a.task_event('task.created', 'agent-' + identifier, kind='agent', title=title)
        a.task_event('task.waiting', 'agent-' + identifier, status=status)
        folder = os.path.join(self.dir.name, 'agents', identifier); os.makedirs(folder)
        with open(os.path.join(folder, 'state.json'), 'w') as f: json.dump({'id': identifier, 'status': status, 'question': question}, f)

    def test_waiting_cards_with_their_exact_question(self):
        self.agent('a' * 32, 'Reply to Kyle', {'q': 'Allow this connector action?', 'cmd': 'mcp__Gmail__send_message\n{"to": "k"}', '_a': '/x/1', 'task': True})
        self.agent('b' * 32, 'Laptop research', {'pick': 'Which budget?', 'options': ['Under $1000', 'Under $1500'], '_a': '/x/2'})
        self.agent('c' * 32, 'Notes', {'need': 'connector', 'app': 'Notion', 'q': 'Connect Notion in Claude', '_a': '/x/3'})
        inbox = a.control_approvals()
        by = {w['id'][0]: w for w in inbox['waiting']}
        self.assertEqual((by['a']['kind'], by['a']['q'], by['a']['question'], by['a']['category']), ('allow', 'Allow this connector action?', '/x/1', 'sending messages or posting'))
        self.assertTrue(by['a']['detail'].startswith('Gmail: send message'))
        self.assertEqual((by['b']['kind'], by['b']['q'], by['b']['detail']), ('pick', 'Which budget?', 'Under $1000, Under $1500'))
        self.assertEqual(by['c']['kind'], 'setup')   # a setup card is never answered from here: it opens its task

    def test_answered_or_running_tasks_are_not_waiting(self):
        self.agent('a' * 32, 'Done already', {'q': 'Send this?', '_a': '/x/1'})
        with open(os.path.join(self.dir.name, 'agents', 'a' * 32, 'state.json'), 'w') as f: json.dump({'status': 'running', 'question': {'q': 'Send this?', '_a': '/x/1'}}, f)   # answered and working again; the task list has not caught up
        self.agent('b' * 32, 'Running', {}, status='running')
        self.assertEqual(a.control_approvals()['waiting'], [])

    def test_restrictions_and_todays_refusals(self):
        with open(a.approvals_path(), 'w') as f: json.dump({'levels': {'buy': 'restricted', 'files': 'auto', 'send': 'auto'}}, f)
        a.approval_gate('Buy this?', ''); a.approval_gate('Buy this?', '')
        with open(os.path.join(self.dir.name, 'tasks-problems.log'), 'a') as f: f.write('2001-01-01 10:00:00 Restricted delete refused: Delete something?\n')   # another day
        inbox = a.control_approvals()
        self.assertEqual((inbox['refusedCount'], inbox['refused'][0]['category']), (2, 'buying or paying'))
        self.assertEqual(inbox['restricted'], ['buying or paying']); self.assertEqual(inbox['auto'], ['changing files'])   # Auto on sending is never real, so never shown

    def test_a_broken_levels_file_does_not_flood_the_log(self):
        with open(a.approvals_path(), 'w') as f: f.write('{broken')
        for _ in range(5): a.control_approvals()
        self.assertFalse(any('approvals.json' in line for line in a.task_problems(50)))   # every 5 s for hours would push real problems out

    def test_four_at_most_and_the_rest_counted(self):
        for i in range(6): self.agent(str(i) * 32 if i < 10 else '', f'T{i}', {'q': 'Send this?', '_a': f'/x/{i}'})
        inbox = a.control_approvals()
        self.assertEqual((len(inbox['waiting']), inbox['more']), (4, 2))

    def test_reads_only_local_files(self):
        self.agent('a' * 32, 'Reply', {'q': 'Send this?', '_a': '/x/1'})
        with mock.patch.object(a.subprocess, 'run', side_effect=AssertionError('no subprocess in the refresh')), \
             mock.patch.object(a.subprocess, 'Popen', side_effect=AssertionError('no subprocess in the refresh')), \
             mock.patch.object(a.urllib.request, 'urlopen', side_effect=AssertionError('no network in the refresh')):
            self.assertEqual(len(a.control_approvals()['waiting']), 1)


class StateTests(Scratch):
    def state(self, **patches):
        base = {'control_system': {'cpu': 1}, 'weather_data': None, 'spotify_connected': False, 'control_calendar': [], 'control_markets_fetch': None, 'briefing_time': None}
        base.update(patches)
        ps = [mock.patch.object(a, k, return_value=v) if not isinstance(v, Exception) else mock.patch.object(a, k, side_effect=v) for k, v in base.items()]
        for p in ps: p.start()
        try: return json.loads(json.dumps(a.control_state()))
        finally:
            for p in ps: p.stop()

    def test_every_panel_is_in_the_state(self):
        s = self.state()
        for key in ('system', 'weather', 'music', 'tasks', 'needsLook', 'last', 'feed', 'today', 'paths', 'markets', 'approvals', 'reading', 'transcript'):
            self.assertIn(key, s)

    def test_each_new_part_can_fail_alone(self):
        for part in ('control_feed', 'control_today', 'control_paths', 'control_markets', 'control_approvals'):
            s = self.state(**{part: RuntimeError('boom')})
            name = part.removeprefix('control_')
            self.assertNotIn(name, s); self.assertIn('tasks', s); self.assertIn('transcript', s)
            self.assertIn(f'Control Room could not read {name}: RuntimeError: boom', a.task_problems()[-1])


WHOLE_PAGE = r"""
const vm = require('vm')
function stub(store = {}) {
  const f = function () { return stub() }
  return new Proxy(f, {
    get(t, k) { if (k === Symbol.toPrimitive) return () => 0; if (k === 'then') return undefined; if (k === Symbol.iterator) return function* () {}; return k in store ? store[k] : (store[k] = stub()) },
    set(t, k, v) { store[k] = v; return true },
    apply() { return stub() },
  })
}
const elements = {}, posted = []
const el = id => elements[id] || (elements[id] = stub({ id, firstChild: stub(), style: stub({}),
  setAttribute(k, v) { if (k === 'src') this.__src = v; if (k === 'aria-label') this.__aria = v },
  getAttribute(k) { return k === 'src' ? (this.__src === undefined ? null : this.__src) : null },
  removeAttribute(k) { if (k === 'src') this.__src = '' },
  getBoundingClientRect: () => ({ left: 0, width: 200 }),
  parentElement: stub({ classList: stub({ toggle: () => {} }) }),
  classList: stub({ toggle(name, on) { if (name === 'on') elements[id].__on = on } }) }))
const clickers = []
const buttons = { '[data-say]': ['say', 'brief me'], '[data-music]': ['music', 'toggle'] }
const document = stub({ getElementById: el, querySelectorAll: sel => buttons[sel] ? [stub({ dataset: { [buttons[sel][0]]: buttons[sel][1] }, addEventListener: (e, f) => clickers.push(f), classList: stub({ toggle: () => {} }) })] : [] })
const window = stub({ matchMedia: () => ({ matches: false }), webkit: { messageHandlers: { control: { postMessage: m => posted.push(m) } } } })
const FIXED = Number(process.argv[4] || 0)   // the page reads the clock; pin it so "10 min ago" cannot drift to 11 during a long test run
let skew = 0, quiet = () => {}
class FakeDate extends Date {
  constructor(...a) { if (a.length === 0 && FIXED) super(FIXED); else super(...a) }
  static now() { return (FIXED || Date.now()) + skew }
}
const ctx = { document, window, matchMedia: window.matchMedia, setInterval: () => 0, setTimeout: f => { quiet = f; return 0 }, clearTimeout: () => 0, requestAnimationFrame: () => 0, console, Date: FakeDate, Math, JSON, String, Number }
el('seek').addEventListener = (e, f) => { if (e === 'click') ctx.__seek = f }
el('approvals').addEventListener = (e, f) => { if (e === 'click') ctx.__approvals = f }
ctx.globalThis = ctx
vm.createContext(ctx)
vm.runInContext(process.argv[1], ctx)
for (const [name, ...args] of JSON.parse(process.argv[2])) { if (name === 'quiet') quiet(); else if (name === 'wait') skew += args[0] * 1000; else ctx.window.control[name](...args) }
const before = { playLabel: elements.playBtn ? String(elements.playBtn.__aria) : '', progWidth: elements.prog ? String(elements.prog.style.width) : '', on: elements.playBtn ? elements.playBtn.__on === true : null }
clickers.forEach(f => f())
if (ctx.__seek) ctx.__seek({ clientX: 50 })   // a quarter along a 200-wide strip
const read = (id, key) => elements[id] ? String(elements[id][key]) : ''
const out = {}
for (const id of ['approvals', 'limits', 'waitingN', 'agents', 'running', 'feed', 'feedN', 'today', 'todayN', 'ovHealth', 'tape', 'marketsAt', 'talk', 'live', 'statusText', 'mode', 'clock', 'ampm', 'wchip', 'song', 'artist'])
  out[id] = read(id, ['waitingN', 'running', 'feedN', 'todayN', 'marketsAt', 'statusText', 'mode', 'ampm', 'song', 'artist'].includes(id) ? 'textContent' : 'innerHTML')
out.clockText = elements.clock ? String(elements.clock.firstChild.textContent) : ''
out.art = elements.art && elements.art.__src !== undefined ? String(elements.art.__src) : ''
out.playLabel = before.playLabel; out.playLabelAfterClick = elements.playBtn ? String(elements.playBtn.__aria) : ''
out.progBefore = before.progWidth
out.pauseIconBefore = before.on; out.seeks = (JSON.parse(process.argv[3] || '[]')).map(x => { posted.length = 0; if (ctx.__seek) ctx.__seek({ clientX: x }); return posted.slice() })
out.progWidth = elements.prog ? String(elements.prog.style.width) : ''
out.knobLeft = elements.knob ? String(elements.knob.style.left) : ''
out.atText = elements.at ? String(elements.at.textContent) : ''
out.posted = posted
out.approvalPosts = (JSON.parse(process.argv[5] || '[]')).map(d => { posted.length = 0; const parent = stub({}); const b = stub({ dataset: d, parentElement: parent })
  if (ctx.__approvals) ctx.__approvals({ target: { closest: () => b } }); return { posted: posted.slice(), after: String(parent.innerHTML) } })
process.stdout.write(JSON.stringify(out))
"""
NOW = time.time()
STATE = {
    'system': {'cpu': 34, 'memory': 72, 'battery': 88},
    'weather': {'temp': 41, 'unit': 'F', 'sky': 'CLEAR', 'place': 'Boston'},
    'music': {'title': 'Bad Habit', 'artist': 'Steve Lacy', 'playing': True, 'at': 102000, 'length': 232000},
    'transcript': [{'you': 'hello', 'friday': 'Hi, boss.'}],
    'tasks': [{'kind': 'agent', 'title': 'reply to Kyle', 'status': 'needs-you', 'step': 'Ready for your yes', 'why': '', 'retries': 0},
              {'kind': 'timer', 'title': 'pasta timer', 'status': 'running', 'step': '', 'why': '', 'retries': 0, 'left': 522},
              {'kind': 'agent', 'title': 'Laptop research', 'status': 'failed', 'step': '', 'why': 'The review site blocked the search.', 'retries': 1}],
    'feed': [{'kind': 'agent', 'status': 'needs-you', 'title': 'reply to Kyle', 'sub': 'Waiting for your yes', 'at': NOW - 30},
             {'kind': 'timer', 'status': 'done', 'title': 'tea timer', 'sub': 'Went off', 'at': NOW - 600}],
    'today': [{'at': NOW - 3600, 'title': 'Team sync', 'kind': 'calendar', 'state': 'done'}, {'at': NOW + 480, 'title': 'pasta timer', 'kind': 'timer', 'state': 'next'},
              {'at': NOW - 7200, 'title': 'Daily briefing', 'kind': 'briefing', 'state': 'missed'}],
    'paths': {'fast': {'count': 18, 'avg': 0.1}, 'chat': {'count': 9, 'avg': 6.2}, 'agent': {'count': 3, 'avg': 41.0}},
    'overview': {'holding': None,
                 'health': [{'name': 'Voice', 'text': 'Pandora (Deepgram)', 'tone': 'ok'}, {'name': 'Calendar', 'text': 'not read', 'tone': 'bad'}]},
    'markets': {'groups': [{'label': 'STOCKS', 'items': [{'name': 'AAPL', 'price': 284.12, 'pct': 0.66}, {'name': 'TSLA', 'price': 402.33, 'pct': -1.87}]},
                           {'label': 'CURRENCIES', 'items': [{'name': 'EUR/USD', 'price': 1.1642, 'pct': None}]}], 'at': NOW - 60},
    'needsLook': [{'t': NOW, 'at': '12:00', 'kind': 'task', 'text': 'Failed: Laptop research', 'sub': ''}], 'reading': False,
}


@unittest.skipUnless(shutil.which('node'), 'needs node to run the page script')
class PageTests(unittest.TestCase):
    """The page's whole script, run as written: a slip anywhere in it would blank the whole Control Room."""

    def run_page(self, calls, clicks_at=(), presses=()):
        script = PAGE[PAGE.index('<script>') + 8:PAGE.rindex('</script>')]
        out = subprocess.run(['node', '-e', WHOLE_PAGE, script, json.dumps(calls), json.dumps(list(clicks_at)), str(round(NOW * 1000)), json.dumps(list(presses))], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_the_approvals_inbox(self):
        st = {**STATE, 'approvals': {'waiting': [
            {'id': 'a' * 32, 'title': 'reply to Kyle', 'kind': 'allow', 'q': 'Allow this connector action?', 'detail': 'Gmail: send message\n{"to":"<b>k</b>"}',
             'question': '/x/answers/1', 'at': NOW, 'category': 'sending messages or posting'},
            {'id': 'b' * 32, 'title': 'Laptop research', 'kind': 'pick', 'q': 'Which budget?', 'detail': 'Under $1000', 'question': '/x/answers/2', 'at': NOW},
            {'id': 'c' * 32, 'title': 'Third', 'kind': 'allow', 'q': 'Send this?', 'detail': '', 'question': '/x/answers/3', 'at': NOW}],
            'more': 1, 'refused': [{'at': '22:14', 'category': 'buying or paying', 'agent': '', 'q': 'Buy this?'}], 'refusedCount': 2,
            'restricted': ['buying or paying'], 'auto': []}}
        o = self.run_page([['update', st]], presses=[{'approve': 'a' * 32, 'q': '/x/answers/1', 'a': 'y'}, {'approve': 'a' * 32, 'q': '/x/answers/1', 'a': 'n'}, {'open': 'b' * 32}])
        self.assertEqual(o['waitingN'], '4 waiting')
        self.assertIn('Reply to Kyle', o['approvals']); self.assertIn('Sending', o['approvals']); self.assertIn('Gmail: send message', o['approvals'])
        self.assertIn('&lt;b&gt;k&lt;/b&gt;', o['approvals']); self.assertNotIn('<b>k</b>', o['approvals'])   # words from a task are shown, never run
        self.assertIn('data-approve="' + 'a' * 32 + '" data-q="/x/answers/1" data-a="y"', o['approvals'])
        self.assertIn('data-open="' + 'b' * 32 + '"', o['approvals'])   # a pick has no yes/no here: it opens its task
        self.assertNotIn('Third', o['approvals']); self.assertIn('+2 more waiting', o['approvals'])   # two shown, the rest counted
        self.assertIn('Never: <b>buying or paying</b>', o['limits']); self.assertIn('2 refused today · last 22:14', o['limits'])
        yes, no, opened = o['approvalPosts']
        self.assertEqual(yes['posted'], [{'approve': 'a' * 32, 'question': '/x/answers/1', 'answer': 'y'}]); self.assertIn('Allowed', yes['after'])
        self.assertEqual(no['posted'], [{'approve': 'a' * 32, 'question': '/x/answers/1', 'answer': 'n'}]); self.assertIn('Not allowed', no['after'])
        self.assertEqual(opened['posted'], [{'openTask': 'b' * 32}])

    def test_an_empty_inbox_says_so(self):
        o = self.run_page([['update', {**STATE, 'approvals': {'waiting': [], 'more': 0, 'refused': [], 'refusedCount': 0, 'restricted': [], 'auto': []}}]])
        self.assertEqual((o['approvals'], o['waitingN']), ('', 'Nothing waiting for your yes.'))   # said beside the title, so an empty panel takes no room
        self.assertEqual(o['limits'], 'Every risky action asks first')
        o = self.run_page([['update', {k: v for k, v in STATE.items() if k != 'approvals'}]])   # an older helper with no inbox: the page still draws
        self.assertEqual((o['approvals'], o['waitingN']), ('', 'Nothing waiting for your yes.'))

    def test_a_full_screen_of_real_shaped_data(self):
        o = self.run_page([['update', STATE]])
        for piece in ('Reply to Kyle', 'Needs you', 'Pasta timer', '8:42', 'Laptop research', 'Failed', 'Retry 1', 'The review site blocked the search.'):
            self.assertIn(piece, o['agents'])
        self.assertEqual(o['running'], '1 need you')
        self.assertIn('Reply to Kyle', o['feed']); self.assertIn('Tea timer', o['feed']); self.assertIn('10 min ago', o['feed'])
        for piece in ('Team sync', 'Done', 'Pasta timer', 'In 8 min', 'Daily briefing', 'Not run'): self.assertIn(piece, o['today'])
        for piece in ('Voice', 'Pandora (Deepgram)', 'class="ok"', 'Calendar', 'class="bad"'): self.assertIn(piece, o['ovHealth'])
        self.assertIn('<span class="up">▲ 0.66%</span>', o['tape']); self.assertIn('<span class="down">▼ 1.87%</span>', o['tape'])
        self.assertIn('1.1642', o['tape']); self.assertEqual(o['tape'].count('AAPL'), 2)   # twice: the line comes round without a gap
        self.assertIn('<b>Stocks</b><s>AAPL</s>', o['tape']); self.assertEqual((o['tape'].count('<b>Stocks</b>'), o['tape'].count('<b>Currencies</b>')), (2, 2))
        self.assertTrue(o['marketsAt'].startswith('Updated '))
        self.assertEqual(o['statusText'], '1 thing needs a look')   # a failed job turns the pill
        self.assertIn('Hi, boss.', o['talk']); self.assertIn('Boston · <b>41°F</b> Clear', o['wchip']); self.assertEqual(o['song'], 'Bad Habit')

    def test_live_words_then_the_finished_turn(self):
        o = self.run_page([['update', STATE], ['live', 'heard', 'what time is it'], ['live', 'answer', "It's nine."], ['mode', 'talk']])
        self.assertIn('what time is it', o['live']); self.assertIn("It's nine.", o['live']); self.assertEqual(o['mode'], 'SPEAKING')
        self.assertIn('Hi, boss.', o['talk'])   # the earlier turns stay in the transcript above the words in flight

    ON_SCREEN = staticmethod(lambda o, words: (o['talk'] + o['live']).count(words))

    def test_a_reply_is_never_shown_twice(self):
        """22 Dec: "Open control room in full screen" opened the window halfway, so the page got the answer but never the question."""
        turn = {'you': 'Open control room in full screen.', 'friday': 'Going full screen.', 'at': int(NOW) - 1}
        logged = {**STATE, 'transcript': [turn]}
        say = ['live', 'answer', 'Going full screen.']
        quiet = ['quiet']   # the 4 seconds after the last of the answer, when it counts as finished
        o = self.run_page([say, quiet, ['update', logged]]); self.assertEqual(self.ON_SCREEN(o, 'Going full screen.'), 1)
        o = self.run_page([['update', logged], say, ['update', logged], quiet, ['update', logged]]); self.assertEqual(self.ON_SCREEN(o, 'Going full screen.'), 1)
        # the log holds the whole reply, the page only the end of it: known by its time
        o = self.run_page([['live', 'answer', 'screen.'], quiet, ['update', logged]]); self.assertEqual(o['live'], '')
        # sent again long after it was logged: known by its words, whatever Markdown it carries
        old = {**STATE, 'transcript': [{**turn, 'friday': '**Going** full screen.', 'at': NOW - 60}]}
        o = self.run_page([say, quiet, ['update', old]]); self.assertEqual(self.ON_SCREEN(o, 'Going full screen.</p>'), 1)
        # the question reached the page but was logged in other words (a hearing fix): still one turn
        o = self.run_page([['live', 'heard', 'open controlled room'], say, quiet, ['update', {**STATE, 'transcript': [{**turn, 'at': int(NOW)}]}]])
        self.assertEqual(o['live'], '')

    def test_a_turn_still_going_stays(self):
        last = {**STATE, 'transcript': [{'you': 'what time is it', 'friday': "It's nine.", 'at': int(NOW) - 30}]}
        # the same question again: the earlier turn in the log is not this one
        o = self.run_page([['live', 'heard', 'what time is it'], ['quiet'], ['update', last]]); self.assertIn('what time is it', o['live'])
        o = self.run_page([['live', 'heard', 'what time is it'], ['live', 'answer', "It's nine."], ['quiet'], ['update', last]]); self.assertIn("It's nine.", o['live'])
        o = self.run_page([['live', 'answer', 'Something new'], ['quiet'], ['update', last]]); self.assertIn('Something new', o['live'])   # not logged yet
        now = {**STATE, 'transcript': [{'you': 'x', 'friday': 'Half of', 'at': NOW + 1}]}
        o = self.run_page([['live', 'heard', 'x'], ['live', 'answer', 'Half of'], ['update', now]]); self.assertIn('Half of', o['live'])   # still streaming
        o = self.run_page([['live', 'heard', 'one'], ['live', 'answer', '1'], ['wait', 60], ['live', 'heard', 'two'], ['quiet'], ['update', {**STATE, 'transcript': [{'you': 'one', 'friday': '1', 'at': NOW + 5}]}]])
        self.assertIn('two', o['live'])   # a new question starts its own turn: the last one's log line does not end it

    def test_the_transcript_is_plain_words(self):
        def shown(text): return self.run_page([['update', {**STATE, 'transcript': [{'you': 'q', 'friday': text, 'at': 1}]}]])['talk'].split('» </span>')[1].split('</p>')[0]
        for text, plain in (('The playground is set to **Aura 2**, with *Thalia*.', 'The playground is set to Aura 2, with Thalia.'), ('# Plan\n## Two', 'Plan\nTwo'),
                            ('Run `2**3**2` or `__init__`', 'Run 2**3**2 or __init__'), ('See [the docs](https://x.y/z) and __this__', 'See the docs and this'),
                            ('2 * 3 * 4 and snake_case_name and a*b*c', '2 * 3 * 4 and snake_case_name and a*b*c'), ('**One** and **two**', 'One and two'),
                            ('***Both***', 'Both'), ('*note: 2 * 3', '*note: 2 * 3'), ('**<b>x</b>**', '&lt;b&gt;x&lt;/b&gt;')):
            self.assertEqual(shown(text), plain, text)
        self.assertIn('» </span>set to Aura', self.run_page([['live', 'answer', 'set to **Aura']])['live'])   # half streamed: no stray stars either

    def test_songs_show_as_cards(self):
        def talk(text): return self.run_page([['update', {**STATE, 'transcript': [{'you': 'play music', 'friday': text, 'at': 1}]}]])['talk']
        for text, song, by in (('Already playing Born to Shine by Diljit Dosanjh.', 'Born to Shine', 'Diljit Dosanjh · already playing'),
                               ('Picking up where you left off: Stand by Me by Ben E. King.', 'Stand by Me', 'Ben E. King · playing'),
                               ('Playing Bad Habit by Steve Lacy on Spotify.', 'Bad Habit', 'Steve Lacy on Spotify · playing')):
            self.assertIn(f'<b>♪ {song}</b><small>{by}</small>', talk(text), text)
        for text in ('Playing chess by the window.', 'Going full screen.', 'Already playing Born to Shine.'):
            self.assertNotIn('class="tune"', talk(text), text)
        self.assertIn('&lt;i&gt;', talk('Already playing <i> by <i>.'))
        self.assertIn('<button id="send" aria-label="Send">', PAGE)

    def test_twelve_hour_clock(self):
        o = self.run_page([])
        self.assertRegex(o['clockText'], r'^\d{1,2}:\d\d:\d\d$'); self.assertIn(o['ampm'], ('AM', 'PM'))

    def test_buttons_say_their_words(self):   # Latest briefing: the same as saying "show my briefing"
        self.assertEqual(self.run_page([])['posted'], [{'ready': True}, {'send': 'brief me'}, {'music': 'toggle'}])
        self.assertIn('data-say="show my briefing"', PAGE); self.assertNotIn('QUICK COMMANDS', PAGE)

    def test_empty_offline_and_all_well(self):
        o = self.run_page([['update', {'needsLook': []}]])
        self.assertEqual([o[k] for k in ('agents', 'feed', 'today')], ['', '', '']); self.assertEqual([o[k] for k in ('running', 'feedN', 'todayN')], ['Nothing running.', 'Nothing yet today.', 'Nothing scheduled.'])
        self.assertIn('No prices yet', o['tape']); self.assertEqual(o['marketsAt'], 'Offline'); self.assertEqual(o['statusText'], 'All systems nominal')
        o = self.run_page([['update', {'needsLook': []}], ['update', STATE]]); self.assertEqual((o['feedN'], o['todayN']), ('', ''))   # and it goes once there is something
        for st in ({'reading': True}, {'tasks': [{**STATE['tasks'][2]}]}): self.assertEqual(self.run_page([['update', {'needsLook': [], **st}]])['running'], '')   # a row is showing, so not "nothing"
        o = self.run_page([['update', {'needsLook': []}]])
        self.assertEqual(o['ovHealth'], '')   # an older helper with no overview: the page still draws
        row = {'t': NOW, 'at': '12:00', 'kind': 'problem', 'text': 'x', 'sub': ''}
        o = self.run_page([['update', {'needsLook': [row, row]}]])
        self.assertEqual(o['statusText'], '2 things need a look'); self.assertEqual(o['feed'], '')   # the pill only, not the feed as well
        self.assertEqual(self.run_page([['update', {}]])['statusText'], 'Couldn’t check itself')   # a check that failed never reads as all well
        self.assertNotIn('All systems nominal</span>', PAGE)   # nor does a page still waiting for its first reading

    def test_words_are_shown_never_run(self):
        bad = '<img src=x onerror=alert(1)>'
        state = {'tasks': [{'kind': 'agent', 'title': bad, 'status': 'failed', 'why': bad, 'retries': 0}],
                 'feed': [{'kind': 'agent', 'status': 'failed', 'title': bad, 'sub': bad, 'at': NOW}],
                 'today': [{'at': NOW, 'title': bad, 'kind': 'calendar', 'state': 'next'}],
                 'markets': {'groups': [{'label': bad, 'items': [{'name': bad, 'price': 1, 'pct': 1}]}], 'at': NOW},
                 'transcript': [{'you': bad, 'friday': bad}], 'weather': {'temp': 1, 'unit': 'F', 'sky': bad, 'place': bad},
                 'music': {'title': bad, 'artist': bad, 'at': 0, 'length': 1}}
        o = self.run_page([['update', state]])
        o2 = self.run_page([['update', state], ['live', 'heard', bad], ['live', 'answer', bad]])
        self.assertNotIn('<img', o2['live'])
        for key in ('agents', 'feed', 'today', 'tape', 'talk', 'wchip'):
            self.assertNotIn('<img', o[key], key)


class NowPlayingPageTests(PageTests):
    """The Now Playing panel: the cover, the buttons, and the bar you click to jump."""

    def playing(self, **over):
        return {'music': {'connected': True, 'title': 'Bad Habit', 'artist': 'Steve Lacy', 'playing': True, 'at': 60000, 'length': 200000, **over}}

    def test_cover_buttons_and_bar(self):
        art = 'https://i.scdn.co/image/ab67616d0000b273abc'
        o = self.run_page([['update', self.playing(art=art)]])
        self.assertEqual(o['art'], art)
        self.assertEqual(o['progBefore'], '30%')   # a minute into a 200-second song
        self.assertIn({'music': 'toggle'}, o['posted'])   # the clicked button went straight to Spotify
        self.assertIn({'music': 'seek', 'ms': 50000}, o['posted'])   # a click a quarter along the bar
        self.assertEqual(o['progWidth'], '25%'); self.assertEqual(o['knobLeft'], '25%'); self.assertEqual(o['atText'], '0:50')   # the bar jumps at once, not at the next reading
        self.assertEqual(o['playLabelAfterClick'], 'Play')   # pressing pause shows play straight away

    def test_a_cover_from_anywhere_but_spotify_is_refused(self):
        for bad in ('https://evil.example/cover.jpg', 'javascript:alert(1)', '/etc/passwd', 'data:text/html,<script>',
                    'http://i.scdn.co/image/a', 'https://i.scdn.co.evil.example/image/a', 'https://i.scdn.co/image/a?x=y'):
            self.assertEqual(self.run_page([['update', self.playing(art=bad)]])['art'], '', bad)

    def test_the_button_says_what_it_does(self):
        self.assertEqual(self.run_page([['update', self.playing()]])['playLabel'], 'Pause')
        self.assertEqual(self.run_page([['update', self.playing(playing=False)]])['playLabel'], 'Play')
        self.assertIn('Paused', self.run_page([['update', self.playing(playing=False)]])['artist'])

    def test_nothing_playing_and_spotify_not_connected(self):
        o = self.run_page([['update', {'music': {'connected': False}}]])
        self.assertEqual(o['song'], 'Nothing playing'); self.assertIn('not connected', o['artist'])
        self.assertEqual(o['art'], ''); self.assertEqual(o['atText'], '')
        o = self.run_page([['update', {'music': {'connected': True}}]])
        self.assertIn('play some music', o['artist'])

    def test_a_click_past_either_end_of_the_bar(self):
        o = self.run_page([['update', self.playing()]], clicks_at=(-40, 0, 200, 900))
        self.assertEqual([p[0]['ms'] for p in o['seeks']], [0, 0, 200000, 200000])   # never before the start, never past the end

    def test_the_icon_matches_what_the_music_is_doing(self):
        self.assertIs(self.run_page([['update', self.playing()]])['pauseIconBefore'], True)   # playing: the button offers pause
        self.assertIs(self.run_page([['update', self.playing(playing=False)]])['pauseIconBefore'], False)
        self.assertIs(self.run_page([['update', {'music': {'connected': True}}]])['pauseIconBefore'], False)

    def test_a_dead_bar_is_never_seekable(self):
        self.assertNotIn({'music': 'seek', 'ms': 0}, self.run_page([['update', {'music': {'connected': True}}]])['posted'])


class PageWiringTests(unittest.TestCase):
    def test_fits_the_mac_and_stays_light(self):
        self.assertIn('.reactor{position:relative;width:min(80%,34vh);aspect-ratio:1}', PAGE)   # about 300 px on a 1410 × 880 window, the most that fits
        self.assertNotIn('<footer', PAGE)   # no bottom bar: the talk box lives in the transcript, Latest briefing under the live feed
        tbox = PAGE[PAGE.index('<section class="tbox">'):PAGE.index('</section>', PAGE.index('<section class="tbox">'))]
        self.assertIn('<form id="ask">', tbox); self.assertIn('<input id="text"', tbox)
        fbox = PAGE[PAGE.index('<section class="fbox">'):PAGE.index('</section>', PAGE.index('<section class="fbox">'))]
        self.assertIn('data-say="show my briefing"', fbox)
        self.assertIn('.scroll{flex:1 1 0;min-height:0;overflow-y:auto', PAGE)   # the transcript box keeps its size: it scrolls, never grows the row
        self.assertIn("if (pinning) { pinning = false; return } follow = atBottom()", PAGE)   # only your own scrolling stops it following
        self.assertIn('header{display:grid;grid-template-columns:repeat(3,minmax(0,1fr))', PAGE)   # the clock sits over the core
        self.assertIn('.row3{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}', PAGE)
        self.assertIn('<small>Spotify</small>', PAGE); self.assertNotIn('Spotify_Logo', PAGE)   # the word, never their logo
        for label in ('Previous song', 'Next song'): self.assertIn(f'aria-label="{label}"', PAGE)
        self.assertIn("img-src https://i.scdn.co https://mosaic.scdn.co", PAGE)   # the page may load pictures from Spotify and nowhere else
        self.assertIn("default-src 'none'", PAGE); self.assertIn("form-action 'none'", PAGE)
        self.assertIn('ART.test(m.art', PAGE)

    def test_the_app_passes_the_buttons_through_to_spotify(self):
        handler = SWIFT[SWIFT.index('if b["ready"] != nil'):SWIFT.index('if b["close"] != nil')]
        self.assertIn('["previous", "toggle", "next", "seek"].contains(action)', handler)   # nothing else is ever run
        self.assertIn('["--music", action, String(max(0, ms))]', handler)   # a jump can never be a negative number
        self.assertIn('self?.refresh()', handler)   # the panel catches up the moment Spotify answers
        self.assertIn('body.paused .layer,body.paused .tape,body.paused .pill i{animation-play-state:paused}', PAGE)
        self.assertIn('@media (prefers-reduced-motion:reduce){.layer,.tape,.pill i{animation:none!important}', PAGE)
        allowed = r'https://(?:i\.scdn\.co|mosaic\.scdn\.co|image-cdn-(?:ak|fa)\.spotifycdn\.com)'   # album covers, named in the rule below
        self.assertNotRegex(PAGE, rf'https?://(?!www\.w3\.org|i\.scdn\.co|mosaic\.scdn\.co|image-cdn-(?:ak|fa)\.spotifycdn\.com)')   # nothing else reaches the network
        policy = re.search(r'Content-Security-Policy" content="([^"]+)"', PAGE)[1]
        self.assertTrue(all(re.fullmatch(rf'{allowed}', h) for h in re.findall(r'https://\S+', policy)))   # every address in the rule is Spotify's
        for host in re.findall(r'https://\S+', PAGE):
            self.assertRegex(host.rstrip('",'), allowed)   # and the page names no other

    def test_every_hook_the_app_calls_is_there(self):
        for hook in ('update(s) {', 'live(kind, text) {', 'pause(on) {', 'mode(name) {', 'level(v) {', 'post({ready:true})', 'post({close:true})', "post({send:t})", 'post({send:b.dataset.say})'):
            self.assertIn(hook, PAGE)
        for hook in ('control.pause(false)', 'control.pause(true)', 'control.update(', "control.mode('", 'control.level(', 'control.live(...'):
            self.assertIn(hook, SWIFT)


if __name__ == '__main__': unittest.main()


class ArtTests(Scratch):
    """The album cover is Spotify's own web address, handed straight to the page: nothing is downloaded or kept here."""

    def test_only_spotifys_own_image_servers_are_passed_on(self):
        for good in ('https://i.scdn.co/image/ab67616d0000b273abc', 'https://mosaic.scdn.co/640/x', 'https://image-cdn-ak.spotifycdn.com/image/abc'):
            self.assertEqual(a.control_art(good), good)
        for bad in ('https://evil.example/cover.jpg', 'http://i.scdn.co/image/a', 'https://i.scdn.co.evil.example/image/a',
                    'file:///etc/passwd', 'javascript:alert(1)', 'data:image/jpeg;base64,abc', '', None, 42):
            self.assertIsNone(a.control_art(bad), bad)

    def test_nothing_is_downloaded_or_written_to_disk(self):
        with mock.patch.object(a.subprocess, 'run', side_effect=AssertionError('nothing may be downloaded')), \
             mock.patch.object(a.urllib.request, 'urlopen', side_effect=AssertionError('nothing may be downloaded')):
            self.assertTrue(a.control_art('https://i.scdn.co/image/abc'))
        self.assertFalse(os.path.isdir(os.path.join(self.dir.name, 'art')))

    def test_the_cover_reaches_the_panel_at_a_sensible_size(self):
        images = [{'url': 'https://i.scdn.co/image/small', 'width': 64}, {'url': 'https://i.scdn.co/image/mid', 'width': 300}, {'url': 'https://i.scdn.co/image/huge', 'width': 640}]
        with mock.patch.object(a, 'spotify_connected', return_value=True), mock.patch.object(a, 'spotify_api', return_value={
                'is_playing': True, 'progress_ms': 1000, 'item': {'name': 'Bad Habit', 'duration_ms': 232000, 'artists': [{'name': 'Steve Lacy'}], 'album': {'images': images}}}):
            self.assertEqual(a.control_music()['art'], 'https://i.scdn.co/image/mid')   # ~300 px: sharp on a Retina screen, small to fetch

    def test_a_song_with_no_cover_at_all(self):
        with mock.patch.object(a, 'spotify_connected', return_value=True), mock.patch.object(a, 'spotify_api', return_value={
                'is_playing': False, 'item': {'name': 'x', 'artists': [], 'album': {}}}):
            m = a.control_music()
        self.assertIsNone(m['art']); self.assertEqual(m['title'], 'x'); self.assertFalse(m['playing'])


class WholeScreenTests(Scratch):
    """One stalled or broken reading must never take the whole Command Center down with it."""

    def setUp(self):
        super().setUp()   # this Mac's own readings differ from a test machine's: pin the one we assert on
        p = mock.patch.object(a, 'control_system', return_value={'cpu': 11}); p.start(); self.addCleanup(p.stop)

    def test_a_failing_music_reading_leaves_every_other_panel_standing(self):
        with mock.patch.object(a, 'control_music_now', side_effect=OSError('Spotify went away')):
            state = a.control_state()
        self.assertNotIn('music', state)   # Now Playing goes quiet
        for panel in ('system', 'tasks', 'feed', 'today', 'paths', 'transcript'): self.assertIn(panel, state)   # the rest still shows

    def test_any_panel_can_fail_and_the_rest_still_show(self):
        for name, target in (('weather', 'control_weather'), ('system', 'control_system'), ('markets', 'control_markets'), ('today', 'control_today')):
            with mock.patch.object(a, target, side_effect=RuntimeError('boom')):
                state = a.control_state()
            self.assertIn('transcript', state, name)   # the reading carried on to the end
            self.assertFalse(state.get(name), name)

    def test_a_panel_that_fails_outright_is_written_down(self):
        with mock.patch.object(a, 'control_tasks', side_effect=RuntimeError('boom')):
            a.control_state()
        self.assertIn('could not read tasks', open(os.path.join(self.dir.name, 'tasks-problems.log')).read())


class MusicButtonTests(Scratch):
    """Now Playing's buttons: what each one sends to Spotify, and what happens when Spotify says no."""

    def setUp(self):
        super().setUp(); self.calls = []; self.player = {'is_playing': True}
        self.api = mock.patch.object(a, 'spotify_api', side_effect=lambda method, path, data=None, query=None: self.calls.append((method, path, query)) or (self.player if path == '/me/player' else None))
        self.api.start(); self.addCleanup(self.api.stop)
        p = mock.patch.object(a, 'spotify_connected', return_value=True); p.start(); self.addCleanup(p.stop)

    def test_each_button_sends_the_right_thing(self):
        self.assertEqual(a.control_music_action('previous'), 'ok'); self.assertEqual(self.calls[-1], ('POST', '/me/player/previous', None))
        self.assertEqual(a.control_music_action('next'), 'ok'); self.assertEqual(self.calls[-1], ('POST', '/me/player/next', None))
        self.calls.clear()
        with mock.patch.object(a, 'spotify_resume') as resume:
            self.assertEqual(a.control_music_action('toggle'), 'ok')
        self.assertEqual(self.calls, [('GET', '/me/player', None), ('PUT', '/me/player/pause', None)])   # it was playing: ask, then pause
        resume.assert_not_called()
        self.player = {'is_playing': False}
        with mock.patch.object(a, 'spotify_resume') as resume:
            self.assertEqual(a.control_music_action('toggle'), 'ok'); resume.assert_called_once()   # paused: pick up where it left off

    def test_a_jump_is_always_a_real_place_in_the_song(self):
        self.assertEqual(a.control_music_action('seek', '58000'), 'ok'); self.assertEqual(self.calls[-1], ('PUT', '/me/player/seek', {'position_ms': 58000}))
        a.control_music_action('seek', -5); self.assertEqual(self.calls[-1][2], {'position_ms': 0})   # never before the start
        self.assertIn('did not do it', a.control_music_action('seek', 'half way'))   # nonsense is caught, not crashed on

    def test_nothing_it_was_not_asked_to_do(self):
        for bad in ('shuffle', 'volume', '', 'play; rm -rf /', '/me/player/queue'):
            self.assertEqual(a.control_music_action(bad), 'Unknown action.', bad)
        self.assertEqual(self.calls, [])

    def test_when_spotify_is_not_connected_or_says_no(self):
        with mock.patch.object(a, 'spotify_connected', return_value=False):
            self.assertEqual(a.control_music_action('next'), 'Spotify is not connected.')
        self.assertEqual(self.calls, [])
        for problem in (a.SpotifyError('no device'), OSError('offline')):
            with mock.patch.object(a, 'spotify_api', side_effect=problem):
                self.assertIn('did not do it', a.control_music_action('next'))

    def test_the_panel_catches_up_at_once(self):
        cache = os.path.join(self.dir.name, 'control-music.json')
        with open(cache, 'w') as f: json.dump({'at': time.time(), 'value': {'title': 'old song'}}, f)
        a.control_music_action('next')
        self.assertFalse(os.path.exists(cache))   # the next reading is fresh, not the 9-second-old one
        a.control_music_action('next')   # and a missing cache file is no trouble

    def test_the_app_can_run_it_from_the_command_line(self):
        for args, wanted in ((['--music', 'next'], ('next', '')), (['--music', 'seek', '1000'], ('seek', '1000'))):
            with mock.patch.object(a, 'control_music_action', return_value='ok') as action, mock.patch('builtins.print') as out, mock.patch.object(a.sys, 'argv', ['atticus.py'] + args):
                a.main(); action.assert_called_once_with(*wanted); out.assert_called_once_with('ok')


class DeadlineTests(Scratch):
    """A reading that sticks must not freeze the screen: it gives up and shows what it has."""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(a, 'control_system', return_value={'cpu': 11}); p.start(); self.addCleanup(p.stop)

    def test_a_stuck_reading_gives_up_and_hands_over_what_it_gathered(self):
        with mock.patch.object(a, 'CONTROL_DEADLINE', 1), mock.patch.object(a, 'control_feed', side_effect=lambda: time.sleep(30)):
            start = time.time(); state = a.control_state_timed(); took = time.time() - start
        self.assertLess(took, 5)   # not thirty
        self.assertTrue(state['slow'])
        self.assertIn('system', state); self.assertIn('tasks', state)   # everything read before the stall still reaches the screen
        self.assertNotIn('feed', state)
        self.assertIn('gave up after 1s', open(os.path.join(self.dir.name, 'tasks-problems.log')).read())

    def test_a_stall_inside_a_cached_reading_still_gives_up(self):
        """4-5 Dec: the stopwatch fired inside the cached markets reading and was swallowed there as an ordinary failure."""
        with mock.patch.object(a, 'CONTROL_DEADLINE', 1), mock.patch.object(a, 'control_weather_now', lambda: a.control_cached('weather', 0, lambda: time.sleep(30))):
            start = time.time(); state = a.control_state_timed(); took = time.time() - start
        self.assertLess(took, 5); self.assertTrue(state['slow'])
        self.assertNotIn('feed', state)   # stopped there, not carried on with no stopwatch at all
        log = open(os.path.join(self.dir.name, 'tasks-problems.log')).read()
        self.assertIn('gave up after 1s', log); self.assertNotIn('ControlSlow', log)

    def test_a_normal_reading_is_untouched_and_leaves_no_alarm_behind(self):
        state = a.control_state_timed()
        self.assertNotIn('slow', state)
        self.assertIn('transcript', state)
        self.assertEqual(a.signal.getsignal(a.signal.SIGALRM), a.signal.SIG_DFL)   # the stopwatch is cleared, always
        self.assertEqual(a.signal.alarm(0), 0)

    def test_it_still_works_off_the_main_thread_where_alarms_do_not_exist(self):
        out = []
        t = a.threading.Thread(target=lambda: out.append(a.control_state_timed())); t.start(); t.join(30)
        self.assertIn('transcript', out[0])

    def test_the_window_runs_the_timed_one(self):
        with mock.patch.object(a, 'control_state_timed', return_value={'ok': 1}) as timed, mock.patch.object(a.sys, 'argv', ['atticus.py', '--control-state']), \
             mock.patch('builtins.print') as out:
            a.main()
        timed.assert_called_once(); out.assert_called_once_with('{"ok": 1}')


class SilentFailureTests(Scratch):
    """A panel that goes blank must always leave a trail: this is how the music failure stayed invisible for hours."""

    def test_a_cached_reading_that_fails_is_written_down(self):
        with mock.patch.object(a, 'spotify_connected', return_value=True), \
             mock.patch.object(a, 'spotify_api', side_effect=a.SpotifyError(401, 'The access token expired')):
            self.assertIsNone(a.control_cached('music', 9, a.control_music))
        log = open(os.path.join(self.dir.name, 'tasks-problems.log')).read()
        self.assertIn('could not read music', log); self.assertIn('The access token expired', log)

    def test_the_last_good_reading_is_still_preferred_over_nothing(self):
        a.private_json(os.path.join(self.dir.name, 'control-music.json'), {'title': 'Bad Habit'})
        os.utime(os.path.join(self.dir.name, 'control-music.json'), (0, 0))   # long stale
        with mock.patch.object(a, 'control_music', side_effect=OSError('offline')):
            self.assertEqual(a.control_cached('music', 9, a.control_music), {'title': 'Bad Habit'})
        self.assertIn('could not read music', open(os.path.join(self.dir.name, 'tasks-problems.log')).read())

    def test_a_good_reading_writes_nothing_to_the_problem_log(self):
        a.control_cached('music', 9, lambda: {'connected': False})
        self.assertFalse(os.path.exists(os.path.join(self.dir.name, 'tasks-problems.log')))
