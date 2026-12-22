"""F.R.I.D.A.Y Phase 2: the Activity & logs view. One list of the last day: what she asked, what tasks did, every yes and no,
every send, buy or delete that went ahead, and every problem. Scratch folders; the page runs in a real browser."""
import importlib.util, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_activity', ROOT / 'atticus.py')
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
STAMP = '%Y-%m-%d %H:%M:%S'


class Reading(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        p = mock.patch.object(a, 'DIR', self.dir.name); p.start(); self.addCleanup(p.stop)
        for k in ('ATTICUS_AGENT', 'ATTICUS_ASK'): os.environ.pop(k, None)

    def kinds(self, view): return [(i['kind'], i['text']) for i in view['items']]

    def test_everything_from_the_last_day_in_one_list_newest_first(self):
        now = time.time()
        a.route_write({'at': time.strftime(STAMP, time.localtime(now - 300)), 'ask': 'ask-1', 'route': 'fast', 'outcome': 'done', 'words': 'what time is it'})
        a.task_event('task.created', 'agent-' + 'a' * 32, kind='agent', title='Email Sam')
        a.task_event('task.failed', 'agent-' + 'a' * 32, why='The network or a service was not answering.')
        a.activity('approval', 'Allow this connector action?', answer='y', what='mcp__Gmail__send_message', task='Researcher')
        a.activity('action', 'mcp__Gmail__send_message', category='send', task='Researcher')
        a.task_problem('Restricted buy refused: Buy this?')
        view = a.control_activity()
        kinds = [k for k, _ in self.kinds(view)]
        self.assertEqual(set(kinds), {'ask', 'task', 'approval', 'problem'})
        self.assertEqual(view['counts'], {'ask': 1, 'task': 2, 'approval': 2, 'voice': 0, 'problem': 1})
        times = [i['t'] for i in view['items']]; self.assertEqual(times, sorted(times, reverse=True))
        texts = {i['text']: i for i in view['items']}
        self.assertEqual(texts['what time is it']['sub'], 'FAST · done')
        self.assertEqual(texts['Failed: Email Sam']['tone'], 'bad'); self.assertIn('not answering', texts['Failed: Email Sam']['sub'])
        allowed = texts['Allowed: Allow this connector action?']
        self.assertEqual((allowed['tone'], allowed['sub']), ('ok', 'Researcher · Gmail: send message'))   # a person's words, not tool code
        self.assertIn('Went ahead (send): mcp__Gmail__send_message', texts)
        self.assertEqual(texts['Restricted buy refused: Buy this?']['tone'], 'bad')

    def test_no_and_silence_are_shown_as_not_done(self):
        a.activity('approval', 'Send this?', answer='n'); a.activity('approval', 'Delete something?', answer=None)
        texts = [t for _, t in self.kinds(a.control_activity())]
        self.assertIn('Not allowed: Send this?', texts); self.assertIn('No answer in time, so not done: Delete something?', texts)

    def test_older_than_a_day_is_left_out(self):
        a.activity('approval', 'Send this?', answer='y')
        self.assertEqual(a.control_activity(now=time.time() + 86400 + 120)['items'], [])

    def test_a_long_log_is_read_from_its_end_only(self):
        with mock.patch.object(a, 'ACTIVITY_KEEP_BYTES', 50_000):   # a small limit, so the trim happens within the test
            for n in range(1200): a.activity('approval', f'Card {n}', answer='y')
        lines = Path(self.dir.name, 'activity.jsonl').read_text().splitlines()
        self.assertLess(len(lines), 1100); self.assertIn('"Card 1199"', lines[-1])   # it trims itself, keeping the newest
        view = a.control_activity(limit=5)
        self.assertEqual(view['items'][0]['text'], 'Allowed: Card 1199'); self.assertGreater(view['more'], 0)
        tail = a.activity_tail(os.path.join(self.dir.name, 'activity.jsonl'), size=300)
        self.assertTrue(tail); self.assertEqual([json.loads(l)['kind'] for l in tail], ['approval'] * len(tail))   # a cut first line is dropped, never misread

    def test_a_broken_line_is_skipped_not_fatal(self):
        Path(self.dir.name, 'activity.jsonl').write_text('{"at": 1, "kind"\nnot json\n[1,2]\n')
        a.activity('approval', 'Send this?', answer='y')
        self.assertEqual(len(a.control_activity()['items']), 1)

    def test_a_failed_write_is_written_down(self):
        with mock.patch.object(a, 'locked_append', side_effect=OSError('disk full')):
            a.activity('approval', 'Send this?', answer='y')
        self.assertIn('Could not record activity (approval): OSError: disk full', '\n'.join(a.task_problems(5)))

    def test_it_is_one_part_of_the_control_room_reading(self):
        a.activity('approval', 'Send this?', answer='y')
        with mock.patch.object(a, 'control_cached', return_value=None), mock.patch.object(a, 'control_markets', return_value={}), \
             mock.patch.object(a, 'background_refresh_soon', return_value=False):   # no network in tests
            self.assertEqual(a.control_state()['activity']['items'][0]['text'], 'Allowed: Send this?')

    def test_every_answer_to_an_allow_card_is_recorded(self):
        ask = os.path.join(self.dir.name, 'ask'); os.makedirs(ask)
        def answer(reply):
            card = a.question_path(ask)
            for _ in range(200):
                if os.path.exists(card):
                    try: Path(json.loads(Path(card).read_text())['_a']).write_text(reply); return
                    except (ValueError, KeyError, OSError): pass
                time.sleep(.01)
        for reply in ('y', 'n'):
            t = threading.Thread(target=answer, args=(reply,)); t.start()
            with mock.patch.dict(os.environ, {'ATTICUS_ASK': ask}): a.ask_user({'q': 'Send this?', 'cmd': 'osascript -e "send"\nmore'}, 5)
            t.join(); os.remove(a.question_path(ask))
        with mock.patch.dict(os.environ, {'ATTICUS_ASK': ask}): a.ask_user({'q': 'Delete something?', 'cmd': 'rm x'}, .05)
        texts = [(i['text'], i['sub']) for i in a.control_activity()['items']]
        self.assertIn(('Allowed: Send this?', 'osascript -e "send"'), texts); self.assertIn(('Not allowed: Send this?', 'osascript -e "send"'), texts)
        self.assertIn(('No answer in time, so not done: Delete something?', 'rm x'), texts)

    def test_setup_cards_and_picks_are_not_approvals(self):
        ask = os.path.join(self.dir.name, 'ask'); os.makedirs(ask)
        with mock.patch.dict(os.environ, {'ATTICUS_ASK': ask}):
            a.ask_user({'need': 'screen', 'q': 'Turn on Screen Recording'}, .05); a.ask_user({'pick': 'Which?', 'options': ['a']}, .05)
        self.assertEqual(a.control_activity()['items'], [])

    def test_a_send_that_went_ahead_is_recorded(self):
        with mock.patch.dict(os.environ, {'ATTICUS_ASK': os.path.join(self.dir.name, 'agents', 'c' * 32)}):
            a.remember_action('f' * 64, 'send', 'mcp__Gmail__send_message')
        self.assertEqual(a.control_activity()['items'][0]['text'], 'Went ahead (send): mcp__Gmail__send_message')

    def test_show_my_activity_opens_the_view(self):
        before = a.control_activity()['open']
        with mock.patch.object(a, 'control_send', return_value=True) as send:
            self.assertEqual(a.quick_control('show my activity'), 'Opening your activity.')
            self.assertEqual(a.quick_control('open the activity log'), 'Opening your activity.')
            self.assertIsNone(a.quick_control('show my activity in Safari tomorrow'))
        send.assert_called_with()
        self.assertGreater(a.control_activity()['open'], before)


def has_playwright():
    """Node with Playwright is here in the cloud checks, not on her Mac: there these tests say skipped, never fail to load."""
    if not shutil.which('node'): return False
    try: return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=30,
                               env={**os.environ, 'NODE_PATH': NODE_PATH}).returncode == 0
    except (Exception, unittest.SkipTest): return False   # tests/__init__.py's host guard raises SkipTest for a node it will not run


try: NODE_PATH = subprocess.run(['npm', 'root', '-g'], capture_output=True, text=True, timeout=30).stdout.strip() if shutil.which('npm') else ''
except (Exception, unittest.SkipTest): NODE_PATH = ''


@unittest.skipUnless(has_playwright(), 'needs node playwright')
class Page(unittest.TestCase):
    """The real page in a real browser at her window size: the list opens, filters, closes, and never needs a scroll."""

    def run_page(self, steps):
        script = r"""
const { chromium } = require('playwright')
;(async () => {
  const [page_path, steps] = [process.argv[1], JSON.parse(process.argv[2])]
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1410, height: 880 } })
  await p.addInitScript(() => { window.posted = []; window.webkit = { messageHandlers: { control: { postMessage: m => window.posted.push(m) } } } })
  await p.goto('file://' + page_path)
  const out = []
  for (const [kind, arg] of steps) {
    if (kind === 'update') await p.evaluate(s => control.update(s), arg)
    else if (kind === 'click') await p.click(arg)
    else if (kind === 'key') await p.keyboard.press(arg)
    else if (kind === 'read') out.push(await p.evaluate(() => ({ hidden: document.getElementById('activity').hidden,
      list: document.getElementById('actList').innerText, filters: document.getElementById('actFilters').innerText,
      html: document.getElementById('actList').innerHTML, posted: window.posted, scroll: document.documentElement.scrollHeight - innerHeight,
      box: (r => [r.top, r.bottom])(document.getElementById('activity').getBoundingClientRect()) })))
  }
  await b.close(); process.stdout.write(JSON.stringify(out))
})().catch(e => { console.error(e); process.exit(1) })
"""
        out = subprocess.run(['node', '-e', script, str(ROOT / 'ui' / 'control.html'), json.dumps(steps)], capture_output=True, text=True, timeout=90,
                             env={**os.environ, 'NODE_PATH': NODE_PATH})
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    STATE = {'needsLook': [{'t': 3, 'at': '16:40', 'kind': 'problem', 'text': 'Restricted buy refused: <b>Buy</b> this?', 'sub': ''}], 'tasks': [], 'activity': {'open': 0, 'more': 0, 'counts': {'ask': 1, 'task': 0, 'approval': 1, 'problem': 1}, 'items': [
        {'t': 3, 'at': '16:40', 'kind': 'problem', 'text': 'Restricted buy refused: <b>Buy</b> this?', 'sub': '', 'tone': 'bad', 'open': True},
        {'t': 2, 'at': '16:35', 'kind': 'approval', 'text': 'Allowed: Allow this connector action?', 'sub': 'Researcher · Gmail: send message', 'tone': 'ok'},
        {'t': 1, 'at': '16:30', 'kind': 'ask', 'text': 'what time is it', 'sub': 'FAST · done', 'tone': ''}]}}

    def test_it_opens_filters_and_closes(self):
        r = self.run_page([['update', self.STATE], ['read', None], ['click', '#actOpen'], ['read', None],
                           ['click', '[data-f=approval]'], ['read', None], ['key', 'Escape'], ['read', None], ['key', 'Escape'], ['read', None]])
        closed, opened, approvals, escaped, window_closed = r
        self.assertTrue(closed['hidden'])
        self.assertFalse(opened['hidden'])
        for piece in ('16:40', 'PROBLEM', 'Allowed: Allow this connector action?', 'Researcher · Gmail: send message', 'what time is it'): self.assertIn(piece, opened['list'])
        self.assertIn('&lt;b&gt;Buy&lt;/b&gt;', opened['html']); self.assertNotIn('<b>Buy</b>', opened['html'])   # words from logs are shown, never run
        self.assertIn('ALL 3', opened['filters']); self.assertIn('PROBLEMS 1', opened['filters'])
        self.assertNotIn('what time is it', approvals['list']); self.assertIn('Allowed', approvals['list'])
        self.assertTrue(escaped['hidden']); self.assertNotIn({'close': True}, escaped['posted'])   # the first Esc only closes the list
        self.assertIn({'close': True}, window_closed['posted'])
        self.assertLessEqual(opened['scroll'], 0); self.assertLessEqual(opened['box'][1], 880)   # fits her window, no scrolling

    def test_the_status_pill_opens_problems_first(self):
        r = self.run_page([['update', self.STATE], ['click', '#status'], ['read', None]])
        self.assertFalse(r[0]['hidden']); self.assertIn('Restricted buy refused', r[0]['list']); self.assertNotIn('what time is it', r[0]['list'])

    def test_the_pill_opens_exactly_what_it_counts(self):
        # the open problem is older than the newest 60 lines, a failed task counts too, and one recovered problem comes last, not in red
        look = [{'t': 9, 'at': '16:50', 'kind': 'task', 'text': 'Failed: Laptop research', 'sub': 'Blocked <i>x</i>'}, {'t': 1, 'at': '09:00', 'kind': 'problem', 'text': 'Still broken', 'sub': ''}]
        items = [{'t': 5, 'at': '12:45', 'kind': 'problem', 'text': 'Old calendar error', 'sub': 'Working again', 'tone': '', 'open': False},
                 {'t': 1, 'at': '09:00', 'kind': 'problem', 'text': 'Still broken', 'sub': '', 'tone': 'bad', 'open': True}]
        [r] = self.run_page([['update', {'needsLook': look, 'activity': {'open': 0, 'more': 0, 'fixed': 1, 'counts': {'problem': 2}, 'items': items}}], ['click', '#status'], ['read', None]])
        self.assertIn('PROBLEMS 3', r['filters']); self.assertEqual(r['html'].count('class="act bad"'), 2); self.assertEqual(r['list'].count('Still broken'), 1)
        self.assertLess(r['list'].index('Failed: Laptop research'), r['list'].index('Still broken')); self.assertLess(r['list'].index('Still broken'), r['list'].index('Old calendar error'))
        self.assertIn('Working again', r['list']); self.assertNotIn('<i>x</i>', r['html'])

    def test_her_voice_opens_it_and_an_old_request_does_not(self):
        old = {**self.STATE, 'activity': {**self.STATE['activity'], 'open': time.time() - 3600}}
        new = {**self.STATE, 'activity': {**self.STATE['activity'], 'open': time.time()}}
        r = self.run_page([['update', old], ['read', None], ['update', old], ['read', None], ['update', new], ['read', None]])
        self.assertTrue(r[0]['hidden']); self.assertTrue(r[1]['hidden']); self.assertFalse(r[2]['hidden'])

    def test_an_older_helper_without_activity_still_draws(self):
        r = self.run_page([['update', {'tasks': []}], ['click', '#actOpen'], ['read', None]])
        self.assertIn('Nothing here in the last 24 hours.', r[0]['list'])


if __name__ == '__main__':
    unittest.main()
