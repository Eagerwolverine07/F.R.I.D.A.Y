"""The Health panel (Phase 3, step 4, first called the Overview): whether every part of F.R.I.D.A.Y works, at a glance. Also the
heads-up times in Today, and that the Control Room says each thing once.

Every line comes from a file she already keeps (speak-up.json, control-calendar.json, calendar-headsups.json, app.err, the
voice files), so the five-second refresh stays local: no program is started and nothing goes online. CPU, memory and battery,
which needed pmset, ps and vm_stat, moved to a background reading for the same reason. Scratch folders only; the page is
checked in a real browser at her window sizes."""
import hashlib, json, os, re, subprocess, time, unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import atticus
from tests import test_agents as fixture, test_activity

FREE = {'action': 'box', 'busy': False, 'typing': False, 'listening': False, 'quiet': False, 'hold': ''}
CALL = {**FREE, 'hold': 'on a call (Zoom)'}
NOW = float(int(time.time()))


def put(name, value, age=0):
    path = Path(atticus.DIR, name)
    path.write_text(value if isinstance(value, str) else json.dumps(value))
    os.utime(path, (NOW - age, NOW - age)); return path


def stamp(secs_ago):
    return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(NOW - secs_ago)) + '.123 Atticus[901:12345] '


class Scratch(unittest.TestCase):
    def setUp(self):
        for name in ('speak-up.json', 'control-calendar.json', 'calendar-headsups.json', 'app.err', 'deepgram.json', 'kokoro.json',
                     'control-calendar.last', 'prefs.json', 'style.json'):
            Path(atticus.DIR, name).unlink(missing_ok=True)

    def health(self, **state):
        return {h['name']: (h['text'], h['tone']) for h in atticus.control_overview(NOW, state)['health']}


class EachThingOnce(Scratch):
    """Amber, 22 Dec: tasks show in Tasks only, the schedule in Today only. Held lines and heads-up times moved, they did not go."""
    def test_tasks_and_events_are_not_repeated_here(self):
        put('control-calendar.json', [{'title': 'Standup', 'start': NOW + 600}])
        o = atticus.control_overview(NOW, {'tasks': [{'title': 'x', 'step': '', 'status': 'running'}]})
        self.assertEqual(set(o), {'holding', 'health'}); self.assertNotIn('Standup', json.dumps(o))

    def test_held_lines_come_from_speak_up_json(self):
        put('speak-up.json', {'hold': 'on a call (Zoom)', 'waiting': 2, 'line': 'Boss, your build is done.'})
        self.assertEqual(atticus.control_overview(NOW, {})['holding'], {'why': 'on a call (Zoom)', 'count': 2, 'line': 'Boss, your build is done.'})

    def test_a_day_old_report_is_not_trusted(self):
        put('speak-up.json', {'hold': 'on a call (Zoom)', 'waiting': 2, 'line': 'x'}, age=86401)
        self.assertIsNone(atticus.control_overview(NOW, {})['holding'])
        self.assertEqual(self.health()['Speaking up'], ('not reported yet', 'warn'))

    def test_a_broken_report_is_shown_as_missing(self):
        put('speak-up.json', '{not json')
        self.assertIsNone(atticus.control_overview(NOW, {})['holding'])


class HeadsUpInToday(Scratch):
    NOON = datetime(2026, 12, 22, 12, 0).timestamp()   # a fixed noon, so "today" never runs out while the test runs

    def rows(self, *events, now=NOON):
        put('control-calendar.json', [{'title': t, 'start': now + d} for t, d in events])
        with mock.patch.object(atticus, 'briefing_time', return_value=None), mock.patch.object(atticus, 'task_rows', return_value=[]), \
             mock.patch.object(atticus, 'background_refresh_soon'): return atticus.control_today(now)

    def test_only_the_next_event_carries_it(self):
        lunch, call, late = self.rows(('Lunch', -600), ('GKA   Daily Call', 3600), ('Late one', 7200))
        self.assertEqual(call['headsUp'], self.NOON + 3000)
        for row in (lunch, late): self.assertNotIn('headsUp', row); self.assertNotIn('said', row)

    def test_the_next_event_is_found_behind_a_timer(self):
        put('control-calendar.json', [{'title': 'Standup', 'start': self.NOON + 3600}])
        timer = {'t': {'kind': 'timer', 'ends': self.NOON + 60, 'status': 'running', 'title': 'tea'}}
        with mock.patch.object(atticus, 'briefing_time', return_value=(13, 30)), mock.patch.object(atticus, 'task_fold', return_value=timer), \
             mock.patch.object(atticus, 'background_refresh_soon'): rows = atticus.control_today(self.NOON)
        self.assertEqual([(r['title'], 'headsUp' in r) for r in rows], [('tea', False), ('Standup', True), ('Daily briefing', False), ('Daily briefing · tomorrow', False)])

    def test_a_heads_up_already_given_is_marked(self):
        put('calendar-headsups.json', {f'GKA Daily Call|{int(self.NOON + 300)}': self.NOON - 300})
        [row] = self.rows(('GKA  Daily Call', 300)); self.assertTrue(row['said']); self.assertNotIn('headsUp', row)
        # the very key the agent manager writes, so the two can never drift apart
        [(key, _, _)] = atticus.headsups_due([{'title': 'GKA  Daily Call', 'start': self.NOON + 300}], self.NOON, 600, {})
        put('calendar-headsups.json', {key: self.NOON}); self.assertTrue(self.rows(('GKA  Daily Call', 300))[0]['said'])

    def test_inside_the_window_the_heads_up_is_now(self):
        self.assertEqual(self.rows(('Standup', 120))[0]['headsUp'], self.NOON)

    def test_heads_ups_switched_off_show_none(self):
        with mock.patch.object(atticus, 'pref', side_effect=lambda k, d=None: 0 if k == 'headsUpMinutes' else d):
            [row] = self.rows(('Standup', 3600))
        self.assertNotIn('headsUp', row); self.assertNotIn('said', row)

    def test_a_broken_record_still_shows_the_time(self):
        for bad in ('{no', '[1]', 'null'):
            put('calendar-headsups.json', bad); self.assertEqual(self.rows(('Standup', 3600))[0]['headsUp'], self.NOON + 3000)


class Health(Scratch):
    def test_her_voice_by_name(self):
        put('deepgram.json', {'on': True, 'voice': 'aura-2-pandora-en', 'name': 'Pandora'})
        self.assertEqual(self.health()['Voice'], ('Pandora (Deepgram)', 'ok'))

    def test_a_refused_key_in_the_last_hour_says_mac_voice(self):
        put('deepgram.json', {'on': True, 'name': 'Pandora'})
        put('app.err', stamp(1800) + 'Deepgram refused (HTTP 401): Mac voice for an hour\n')
        self.assertEqual(self.health()['Voice'], ('Mac voice for now: Deepgram refused', 'bad'))
        put('app.err', stamp(3700) + 'Deepgram refused (HTTP 401): Mac voice for an hour\n')
        self.assertEqual(self.health()['Voice'], ('Pandora (Deepgram)', 'ok'))   # the hour is over: Deepgram is tried again

    def test_a_recent_failure_is_a_warning_then_clears(self):
        put('deepgram.json', {'on': True, 'name': 'Pandora'})
        put('app.err', stamp(120) + 'Deepgram failed (curl 28, HTTP 000)\n')
        self.assertEqual(self.health()['Voice'], ('Pandora (Deepgram), failed in the last 10 min', 'warn'))
        put('app.err', stamp(700) + 'Deepgram failed (curl 28, HTTP 000)\n')
        self.assertEqual(self.health()['Voice'][1], 'ok')

    def test_no_voice_service_is_the_mac_voice(self):
        put('deepgram.json', {'on': False, 'name': 'Pandora'})
        self.assertEqual(self.health()['Voice'], ('Mac voice', ''))

    def test_hearing_shows_only_while_calling_her_would_not_work(self):
        self.assertEqual(self.health()['Hearing'], ('no word yet since the app started', 'warn'))
        put('app.err', stamp(900) + 'Wake word: waits (mic permission)\n' + stamp(60) + 'Wake word: listening\n')
        self.assertNotIn('Hearing', self.health())   # the reactor already says how to call her
        for why, text, tone in (('mic permission', 'paused: mic permission', 'warn'), ('speech permission', 'paused: speech permission', 'warn'),
                                ('onboarding', 'paused: onboarding', 'warn'), ('meeting', 'paused: meeting', ''), ('paused', 'paused: paused', ''),
                                ('off', '"Friday" is switched off', '')):
            put('app.err', stamp(900) + 'Wake word: listening\n' + stamp(60) + f'Wake word: waits ({why})\n')
            self.assertEqual(self.health()['Hearing'], (text, tone))
        put('app.err', stamp(60) + 'Wake word: mic error gone\n'); self.assertIn('mic error gone', self.health()['Hearing'][0])

    def test_hearing_does_not_blink_with_every_turn(self):
        for why in ('talking', 'busy', 'sound', 'box', 'speaking', 'typing', 'dictating', 'shortcut', 'asleep', 'inactive'):
            put('app.err', stamp(60) + f'Wake word: waits ({why})\n'); self.assertNotIn('Hearing', self.health(), why)
        put('app.err', stamp(60) + 'Wake word: recognizer error No speech detected\n'); self.assertNotIn('Hearing', self.health())

    def test_every_pause_the_app_can_report_is_sorted(self):
        """A new reason in the app must be put on one side or the other here, not land there by accident."""
        swift = (test_activity.ROOT / 'Atticus.swift').read_text(); body = swift[swift.index('let waits: [(String, Bool)] = ['):]; body = body[:body.index('let why =')]
        reasons = set(re.findall(r'\("([a-z ]+)", ', body))
        shown = {'off', 'paused', 'meeting', 'onboarding', 'mic permission', 'speech permission'}
        self.assertEqual({r for r in reasons if f'waits ({r})' not in atticus.HEARING_FINE}, shown)

    def test_a_refusal_followed_by_a_spoken_sentence_is_over(self):
        put('deepgram.json', {'on': True, 'name': 'Pandora'}); put('app.err', stamp(600) + 'Deepgram refused (HTTP 401): Mac voice for an hour\n')
        usage = put('deepgram-usage.json', {'total': 1}, age=700); self.addCleanup(usage.unlink)
        self.assertEqual(self.health()['Voice'][1], 'bad')
        put('deepgram-usage.json', {'total': 2}, age=500); self.assertEqual(self.health()['Voice'], ('Pandora (Deepgram)', 'ok'))

    def test_speaking_up(self):
        put('speak-up.json', {'hold': '', 'waiting': 0, 'line': ''})
        self.assertEqual(self.health()['Speaking up'], ('free to speak up', 'ok'))
        put('speak-up.json', {'hold': 'talking to F.R.I.D.A.Y', 'waiting': 0, 'line': ''})
        self.assertEqual(self.health()['Speaking up'], ('free to speak up', 'ok'))
        put('speak-up.json', {'hold': 'in a meeting', 'waiting': 1, 'line': 'x'})
        self.assertEqual(self.health()['Speaking up'], ('holding 1 line: in a meeting', ''))
        with mock.patch.object(atticus, 'friday_style', return_value={'quiet': True}):
            self.assertEqual(self.health()['Speaking up'], ('quiet mode: only when asked · 1 line waiting', ''))
        for hold, waiting, text, tone in (('in a meeting', 0, 'holding back: in a meeting', ''), ('on a call (Zoom)', 2, 'holding 2 lines: on a call (Zoom)', ''),
                                          ('talking to F.R.I.D.A.Y', 2, 'holding 2 lines: talking to F.R.I.D.A.Y', ''), ('', 3, '3 lines waiting to be said', '')):
            put('speak-up.json', {'hold': hold, 'waiting': waiting, 'line': 'x'}); self.assertEqual(self.health()['Speaking up'], (text, tone))
        put('speak-up.json', {'hold': '', 'waiting': 0, 'line': ''})
        with mock.patch.object(atticus, 'friday_style', return_value={'quiet': True}):
            self.assertEqual(self.health()['Speaking up'], ('quiet mode: only when asked', ''))

    def test_calendar(self):
        self.assertEqual(self.health()['Calendar'], ('not read yet', 'warn'))
        put('control-calendar.json', [], age=180)
        self.assertEqual(self.health()['Calendar'], ('read 3 min ago', 'ok'))
        put('control-calendar.json', [], age=1800)
        self.assertEqual(self.health()['Calendar'], ('read 30 min ago', 'warn'))   # too old for heads-ups to trust
        put('control-calendar.last', {'at': NOW, 'result': 'Failed.'})
        self.assertEqual(self.health()['Calendar'], ('last read failed: Failed.', 'bad'))

    def test_mac_asks_and_problems(self):
        h = self.health(system={'cpu': 12, 'memory': 71, 'battery': 88},
                        paths={'fast': {'count': 5}, 'chat': {'count': 3, 'avg': 4.2}, 'agent': {'count': 1}})
        self.assertEqual(h['Mac'], ('CPU 12% · memory 71% · battery 88%', ''))
        self.assertEqual(h['Asks today'], ('9 · thinking answers take 4.2 s', ''))
        self.assertNotIn('Problems', h)   # the red pill at the top is the one place that counts them
        self.assertEqual(self.health(system={'cpu': 1, 'memory': 93, 'battery': 50})['Mac'][1], 'warn')
        self.assertEqual(self.health(system={'cpu': 1, 'memory': 50, 'battery': 9})['Mac'][1], 'warn')
        self.assertNotIn('Mac', self.health())   # no reading yet: no line rather than zeros

    def test_every_line_is_short(self):
        put('control-calendar.last', {'result': 'x' * 400})
        put('app.err', stamp(60) + 'Wake word: waits (' + 'y' * 400 + ')\n')
        self.assertTrue(all(len(h['text']) <= 70 for h in atticus.control_overview(NOW, {})['health']))


class TheRefreshStaysLocal(Scratch):
    def test_no_program_and_nothing_online_and_quick(self):
        put('deepgram.json', {'on': True, 'name': 'Pandora'})
        put('control-calendar.json', [{'title': f'Event {i}', 'start': NOW + 60 * i} for i in range(200)])
        put('app.err', ''.join(stamp(5) + f'Some other line {i}\n' for i in range(3000)) + stamp(1) + 'Wake word: listening\n')
        boom = AssertionError('a program or the network in the five-second refresh')
        with mock.patch.object(atticus.subprocess, 'run', side_effect=boom), mock.patch.object(atticus.subprocess, 'Popen', side_effect=boom), \
             mock.patch.object(atticus.subprocess, 'check_output', side_effect=boom), mock.patch.object(atticus.urllib.request, 'urlopen', side_effect=boom):
            start = time.perf_counter()
            for _ in range(10): atticus.control_overview(NOW, {'tasks': []})
            took = (time.perf_counter() - start) / 10
        self.assertLess(took, 0.1, f'the Overview added {took:.3f} s to each refresh')

    def test_the_state_carries_it_and_the_system_reading_moved_out(self):
        with mock.patch.object(atticus, 'background_refresh_soon'), \
             mock.patch.object(atticus, 'control_system', side_effect=AssertionError('pmset, ps and vm_stat in the refresh')):
            state = atticus.control_state()
        self.assertIn('overview', state); self.assertEqual(state['system'], {})
        self.assertIn('system', atticus.background_spec('system')[0].__name__)


class ReportedByTheManager(unittest.TestCase):
    setUp, until, prepare = fixture.AgentTests.setUp, fixture.AgentTests.until, fixture.AgentTests.prepare

    def report(self): return json.loads(Path(atticus.DIR, 'speak-up.json').read_text())

    def test_a_call_starting_and_ending_shows_with_nothing_waiting(self):
        self.manager.command(CALL); self.manager.tick()
        self.assertEqual(self.report(), {'hold': 'on a call (Zoom)', 'waiting': 0, 'line': ''})
        self.manager.command(FREE); self.manager.tick()
        self.assertEqual(self.report()['hold'], '')   # 22 Dec: without this the panel said "holding back" after the call

    def test_waiting_lines_are_counted(self):
        self.manager.command(CALL)
        atticus.announce_later('Boss, your build is done.'); atticus.announce_later('Boss, your backup is done.'); self.manager.tick()
        report = self.report()
        self.assertEqual(report['waiting'], 2); self.assertEqual(report['hold'], 'on a call (Zoom)')
        self.assertIn(report['line'], ('Boss, your build is done.', 'Boss, your backup is done.'))

    def test_written_only_when_it_changes_or_hourly(self):
        self.manager.command(CALL); self.manager.tick()
        path = Path(atticus.DIR, 'speak-up.json'); os.utime(path, (1, 1))
        for _ in range(5): self.manager.tick()
        self.assertEqual(path.stat().st_mtime, 1)   # unchanged: not rewritten every 0.15 s
        self.manager.speak_up_at -= 3601; self.manager.tick()
        self.assertGreater(path.stat().st_mtime, 1)   # an hour on: rewritten, so the panel does not call it stale


@unittest.skipUnless(test_activity.has_playwright(), 'needs node playwright')
class OnHerScreen(unittest.TestCase):
    """The real page at her window size, with a full Health panel: it spans two columns, nothing spills, nothing is cut, nothing scrolls."""
    STATE = {'transcript': [{'you': 'hi', 'friday': 'Set to **Aura 2**.', 'at': 1}],
             'tasks': [{'kind': 'agent', 'title': 'tailor my resume for the Acme SDR role', 'status': 'running', 'step': 'Writing the summary'}],
             'today': [{'title': 'Amber Sahu - Jr SDR Interview', 'at': NOW + 1800, 'kind': 'calendar', 'state': 'next', 'headsUp': NOW + 1200},
                       {'title': 'Standup', 'at': NOW + 2400, 'kind': 'calendar', 'state': 'later', 'said': True},
                       {'title': 'Tea timer', 'at': NOW + 3000, 'kind': 'timer', 'state': 'later'}],
             'overview': {'holding': {'why': 'on a call (Zoom)', 'count': 2, 'line': 'x'},
                          'health': [{'name': n, 'text': t, 'tone': c} for n, t, c in (
                              ('Voice', 'Pandora (Deepgram)', 'ok'), ('Hearing', 'paused: mic permission', 'warn'),
                              ('Speaking up', 'holding 2 lines: on a call (WhatsApp)', ''), ('Calendar', 'read 2 min ago', 'ok'),
                              ('Mac', 'CPU 12% · memory 71% · battery 88%', ''),
                              ('Odd', '<b>not markup</b> ' + 'y' * 60, 'bad'))]},
             'needsLook': [{'t': NOW, 'at': '12:00', 'kind': 'problem', 'text': 'x', 'sub': ''}]}
    SHOT = os.environ.get('OVERVIEW_SHOT', '')

    def page(self, width, height, state):
        """What the page looks like before any reading, and with this one."""
        script = r"""
const { chromium } = require('playwright')
;(async () => {
  const [page, state, w, h, shot] = process.argv.slice(1)
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: +w, height: +h } })
  await p.addInitScript(() => { window.webkit = { messageHandlers: { control: { postMessage: m => 0 } } } })
  await p.goto('file://' + page); const before = await p.evaluate(() => { control.update({}); return control.overviewInfo() })
  await p.evaluate(s => control.update(s), JSON.parse(state))
  const after = await p.evaluate(() => {
    const wide = q => document.querySelector(q).getBoundingClientRect().width
    return { ...control.overviewInfo(), text: document.querySelector('section.ov').innerText, np: wide('section.np'), scroll: document.documentElement.scrollHeight - innerHeight,
             bold: document.querySelectorAll('#ovHealth b').length, ellipsis: [...document.querySelectorAll('#ovHealth span')].filter(e => getComputedStyle(e).textOverflow === 'ellipsis').length,
             inside: [...document.querySelectorAll('#ovHealth i, #today small')].every(e => { const a = e.getBoundingClientRect(), r = e.closest('section').getBoundingClientRect(); return a.width && a.left > r.left && a.bottom < r.bottom && (e.tagName !== 'I' || a.left >= e.parentElement.previousElementSibling.getBoundingClientRect().right) }) } })
  if (shot) await p.screenshot({ path: shot })
  process.stdout.write(JSON.stringify([before, after])); await b.close()
})().catch(e => { console.error(e); process.exit(1) })
"""
        out = subprocess.run(['node', '-e', script, str(test_activity.ROOT / 'ui' / 'control.html'), json.dumps(state), str(width), str(height), self.SHOT],
                             capture_output=True, text=True, timeout=90, env={**os.environ, 'NODE_PATH': test_activity.NODE_PATH})
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_fits_and_reads(self):
        for width, height in ((1410, 880), (1249, 818)):   # full size, and the size her window really was on 22 Dec
            _, o = self.page(width, height, self.STATE)
            for words in ('Health', 'Pandora (Deepgram)', 'paused: mic permission', 'holding 2 lines: on a call (WhatsApp)', '<b>not markup</b>'):
                self.assertIn(words, o['text'])
            self.assertGreater(o['width'], o['np'] * 1.8)   # two of the row's columns, next to Now Playing's one
            self.assertEqual((o['ellipsis'], [h['name'] for h in o['health'] if h['cut']]), (0, []))   # every line in full: the Mac line used to end in "…" at her size
            self.assertEqual(o['bold'], 0)   # words from the logs are shown as words, never as page markup
            self.assertEqual(o['spills'], 0); self.assertLessEqual(o['scroll'], 0); self.assertTrue(o['inside'])

    def test_each_thing_is_said_once(self):
        """Amber's list of 22 Dec, read off the real page in the calmest state, when every repeat used to show."""
        empty, _ = self.page(1249, 818, {})
        page = empty['page'].lower()
        for words in ('nothing playing', 'nothing running', 'nothing scheduled', '“friday”', 'live', str(datetime.now().year)):
            self.assertEqual(page.count(words), 1, words)
        for gone in ('overview', 'running now', 'coming next', '● live', 'nothing else today'): self.assertNotIn(gone, page)
        self.assertEqual(empty['box'], 'Type a message…')
        _, full = self.page(1249, 818, {**self.STATE, 'music': {'title': 'Bad Habit', 'artist': 'Steve Lacy', 'playing': True}})
        for words in ('Bad Habit', 'Tailor my resume', 'Jr SDR Interview'): self.assertEqual(full['page'].count(words), 1, words)

    def test_what_the_picture_reads(self):
        before, after = self.page(1410, 880, self.STATE)
        self.assertIsNone(before['updated'])   # an empty page is never pictured as if it were her data
        self.assertEqual(before['today'], []); self.assertIn('Today · Nothing scheduled. · ', before['page'])   # 22 Dec on her Mac: Safari's blank lines once added stray dots here
        self.assertGreater(after['updated'], NOW - 60); self.assertEqual(after['window'], [1410, 880])
        interview, standup, tea = after['today']
        self.assertRegex(interview, r'Amber Sahu - Jr SDR Interview · Heads-up at \d+:\d\d [AP]M · In (29|30) min$')
        self.assertIn('Standup · Heads-up given · In', standup); self.assertNotIn('eads-up', tea)
        self.assertEqual(after['health'][0], {'name': 'Voice', 'text': 'Pandora (Deepgram)', 'tone': 'ok', 'cut': False})
        self.assertEqual(len(after['health']), 6); self.assertEqual(after['pill'], '1 thing needs a look')
        self.assertEqual(after['talk'], ['You › hi', '» Set to Aura 2.'])   # the transcript as she sees it, for the Mac test file
        self.assertGreater(after['width'], 600); self.assertGreater(after['height'], 100)


@unittest.skipUnless(test_activity.has_playwright(), 'needs node playwright')
class CalmLook(unittest.TestCase):
    """Amber's list of 22 Dec, visual clutter: orange everywhere, prices cut off at both ends, small dim labels, a border and a line on
    every panel, big empty boxes. Every panel stays, and the reactor stays exactly as it was. Read off the real page."""
    MARKETS = {'at': NOW, 'groups': [{'label': 'EXCHANGES', 'items': [{'name': n, 'price': 7012.4, 'pct': .42} for n in ('S&P 500', 'NASDAQ', 'DOW', 'RUSSELL')]},
                                     {'label': 'STOCKS', 'items': [{'name': f'TICK{i}', 'price': 284.1 + i, 'pct': -1.2} for i in range(14)]},
                                     {'label': 'CURRENCIES', 'items': [{'name': 'EUR/USD', 'price': 1.1642, 'pct': None}]}]}
    FULL = {**OnHerScreen.STATE, 'markets': MARKETS, 'music': {'title': 'Bad Habit', 'artist': 'Steve Lacy', 'playing': True, 'at': 102000, 'length': 232000},
            'tasks': [{'kind': 'agent', 'title': f'job {i}', 'status': 'running', 'step': 'Writing'} for i in range(6)],
            'feed': [{'kind': 'agent', 'status': 'done', 'title': f'Job {i}', 'sub': 'Saved', 'at': NOW - 600} for i in range(4)],
            'today': [{'title': f'Event {i}', 'at': NOW + 600 * i, 'kind': 'calendar', 'state': 'later'} for i in range(2, 6)] + OnHerScreen.STATE['today'][:1],
            'approvals': {'waiting': [{'id': 'a' * 32, 'title': 'reply', 'kind': 'allow', 'q': 'Allow this?', 'detail': 'Gmail', 'question': '/x/1', 'at': NOW, 'category': 'sending'}] * 3,
                          'more': 0, 'restricted': ['buying'], 'auto': [], 'refused': []}}
    FULL['overview'] = {'health': [{'name': n, 'text': 'listening and well', 'tone': t} for n, t in
                                   (('Voice', 'ok'), ('Hearing', 'warn'), ('Speaking up', 'ok'), ('Calendar', 'ok'), ('Mac', ''), ('Asks today', ''))]}

    @classmethod
    def setUpClass(cls):
        script = r"""
const { chromium } = require('playwright')
;(async () => {
  const [page, states] = process.argv.slice(1), out = {}
  const b = await chromium.launch()
  // every word against the worst dot of what is really behind it: the words are hidden, the page photographed, and the photo read back
  const faint = async p => {
    const hide = await p.addStyleTag({ content: '*,*::placeholder{color:transparent!important}' }), shot = (await p.screenshot()).toString('base64')
    await hide.evaluate(e => e.remove())
    return p.evaluate(async shot => {
      const img = new Image(); img.src = 'data:image/png;base64,' + shot; await img.decode()
      const c = document.createElement('canvas'); c.width = innerWidth; c.height = innerHeight; const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0)
      const light = p => { const f = p.map(v => (v /= 255) <= .04 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2] }
      const out = [], walk = document.createTreeWalker(document.querySelector('main').parentElement, NodeFilter.SHOW_TEXT)
      while (walk.nextNode()) {
        const n = walk.currentNode; if (!n.textContent.trim() || n.parentElement.closest('script, style')) continue
        const range = document.createRange(); range.selectNodeContents(n); const q = range.getBoundingClientRect(), ink = getComputedStyle(n.parentElement).color.match(/[\d.]+/g).map(Number)
        const box = n.parentElement.getBoundingClientRect(), x = Math.max(0, q.left, box.left), y = Math.max(0, q.top), w = Math.min(innerWidth, q.right, box.right) - x, h = Math.min(innerHeight, q.bottom) - y; if (w < 1 || h < 1) continue
        const at = document.elementFromPoint(x + w / 2, y + h / 2); if (!at || !(at.contains(n.parentElement) || n.parentElement.contains(at))) continue   // covered, or turned out of sight
        const d = g.getImageData(x, y, w, h).data, a = ink[3] ?? 1; let worst = 99
        for (let i = 0; i < d.length; i += 4) { const back = [d[i], d[i + 1], d[i + 2]], [lo, hi] = [light(back), light(back.map((v, j) => ink[j] * a + v * (1 - a)))].sort((m, k) => m - k); worst = Math.min(worst, (hi + .05) / (lo + .05)) }
        out.push([n.textContent.trim().slice(0, 40), Math.round(worst * 100) / 100])
      }
      return out }, shot) }
  const glass = () => {
    const alpha = c => +(c.match(/[\d.]+/g)[3] ?? 1), panels = [...document.querySelectorAll('main section:not(.actv)')]
    return { panels: panels.length, clear: panels.filter(e => alpha(getComputedStyle(e).backgroundColor) < 1).length, round: panels.filter(e => parseFloat(getComputedStyle(e).borderRadius) >= 16).length,
      rim: panels.filter(e => getComputedStyle(e, '::before').backgroundImage.includes('linear-gradient')).length, glow: getComputedStyle(document.body, '::before').backgroundImage.includes('radial-gradient'),
      activity: alpha(getComputedStyle(document.querySelector('.actv')).backgroundColor), blurs: [...document.querySelectorAll('*')].filter(e => [getComputedStyle(e), getComputedStyle(e, '::before')].some(c => c.backdropFilter && c.backdropFilter !== 'none')).length,
      moving: getComputedStyle(document.body, '::before').animationName } }
  const look = () => {
    const win = document.querySelector('.tape-win').getBoundingClientRect(), all = [...document.querySelectorAll('main *')].filter(e => !e.closest('.center') && !e.closest('.brand svg') && e.getClientRects().length)
    const orange = /rgb\(255, 180, 84\)|rgb\(255, 138, 61\)|rgb\(138, 74, 34\)/
    const words = all.filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))
    return { ...control.overviewInfo(),
      orange: all.filter(e => e.id !== 'send').filter(e => { const c = getComputedStyle(e); return orange.test(c.backgroundColor) || orange.test(c.fill) || orange.test(c.stroke) && e.tagName === 'svg' || parseFloat(c.borderTopWidth) && orange.test(c.borderTopColor) || words.includes(e) && orange.test(c.color) })
        .map(e => (e.closest('.when') ? 'next event' : e.closest('.ov-health') ? 'health warning' : e.outerHTML.slice(0, 80))),
      small: words.filter(e => parseFloat(getComputedStyle(e).fontSize) < 12).map(e => e.textContent.slice(0, 30)), spaced: words.filter(e => parseFloat(getComputedStyle(e).letterSpacing) > 1.5 && !e.closest('.brand, #clock')).map(e => e.textContent.slice(0, 30)),
      borders: [...document.querySelectorAll('main section, main h2')].filter(e => { const c = getComputedStyle(e); return parseFloat(c.borderTopWidth) + parseFloat(c.borderBottomWidth) > 0 }).length,
      heights: Object.fromEntries([...document.querySelectorAll('h2')].map(h => [h.firstChild.textContent.trim(), h.parentElement.getBoundingClientRect().height])),
      dot: getComputedStyle(document.querySelector('.pill i')).backgroundColor, words: ['mode', 'hint'].map(i => { const c = getComputedStyle(document.getElementById(i)); return [c.color, c.fontSize, c.letterSpacing, c.fontFamily.split(',')[0]] }), core: document.querySelector('.reactor').getBoundingClientRect().width } }
  for (const [w, h] of [[1410, 880], [1410, 818], [1249, 818]]) for (const [name, state] of Object.entries(JSON.parse(states))) {
    const p = await b.newPage({ viewport: { width: w, height: h }, reducedMotion: 'reduce' }); await p.clock.install()
    await p.addInitScript(() => { window.webkit = { messageHandlers: { control: { postMessage: m => 0 } } } })
    await p.goto('file://' + page); await p.evaluate(s => control.update(s), state)
    const o = out[name + w + 'x' + h] = await p.evaluate(look); o.faint = await faint(p); const seen = await p.evaluate(() => { const i = control.overviewInfo(); return [i.solid, i.glass] }); o.glass = await p.evaluate(glass)
    await p.evaluate(() => control.solid(true)); o.solid = await p.evaluate(glass); o.picture = [seen, await p.evaluate(() => { const i = control.overviewInfo(); return [i.solid, i.glass] })]; o.solidFaint = await faint(p); await p.evaluate(() => control.solid(false)); o.back = await p.evaluate(glass)
    await p.close()
  }
  // the market bar, with movement on: her Mac's window sizes, and enough prices to run past the edge
  for (const w of [1249, 1410, 1470]) {
    const p = await b.newPage({ viewport: { width: w, height: 818 } }), full = JSON.parse(states).full, o = out['bar' + w] = {}
    await p.addInitScript(() => { window.webkit = { messageHandlers: { control: { postMessage: m => 0 } } } })
    await p.goto('file://' + page); await p.evaluate(s => control.update(s), full)
    const at = () => p.evaluate(() => new Promise(done => requestAnimationFrame(() => { const r = $('tape').getBoundingClientRect(); done({ x: r.x, y: r.y, t: document.timeline.currentTime }) })))   // place and time from one drawn frame, or a busy computer pulls them apart
    const stopped = () => p.waitForFunction(() => getComputedStyle($('tape')).animationPlayState === 'paused', null, { timeout: 3000 }).then(() => p.waitForTimeout(100)).catch(() => 0)   // a moment for the browser to notice
    const run = async () => { await p.waitForFunction(() => $('tape').getAnimations()[0]?.startTime, null, { timeout: 3000 }).catch(() => 0)   // a bar set going stands still until the browser gives it a start
      const a = await at(); await p.waitForTimeout(400); const z = await at(); return [(z.x - a.x) / (z.t - a.t) * 1000, z.y - a.y] }
    o.pace = await run()
    // well into its fourth round, every price grows a digit or two: the line must carry on from the same place
    const was = await p.evaluate(() => { const a = $('tape').getAnimations()[0]; a.currentTime = 3.3 * a.effect.getTiming().duration; return a.effect.getComputedTiming().progress })
    await p.evaluate(s => control.update(s), { ...full, markets: { ...full.markets, groups: full.markets.groups.map(g => ({ ...g, items: g.items.map(q => ({ ...q, price: q.price * 300 })) })) } })
    o.jump = await p.evaluate(() => $('tape').getAnimations()[0].effect.getComputedTiming().progress) - was; await p.evaluate(s => control.update(s), full)
    // the end of one round and the start of the next must look the same
    o.seam = await p.evaluate(() => { const [a, b] = $('tape').children, r = $('tape').getBoundingClientRect(); return [b.getBoundingClientRect().x - a.getBoundingClientRect().x - r.width / 2, a.innerHTML === b.innerHTML] })
    o.names = await p.evaluate(() => [...$('tape').firstElementChild.querySelectorAll('s')].map(e => e.textContent)); o.info = await p.evaluate(() => control.overviewInfo())
    o.fade = await p.evaluate(() => getComputedStyle(document.querySelector('.tape-win')).webkitMaskImage)
    await p.evaluate(() => control.pause(true)); await stopped(); o.paused = await run(); await p.evaluate(() => control.pause(false))
    await p.hover('.tape-win'); await stopped(); o.hovered = await run(); await p.mouse.move(5, 5)
    await p.evaluate(s => control.update({ ...s, markets: { at: 1, groups: [{ label: 'A', items: [{ name: 'ONE', price: 1, pct: 1 }] }] } }), full)
    o.few = [await run(), await p.evaluate(() => $('tape').querySelectorAll('.q').length), await p.evaluate(() => getComputedStyle(document.querySelector('.tape-win')).webkitMaskImage), await p.evaluate(() => $('tape').getBoundingClientRect().x - document.querySelector('.tape-win').getBoundingClientRect().x)]
    await p.evaluate(s => control.update(s), full); o.again = await run()
    await p.close()
  }
  process.stdout.write(JSON.stringify(out)); await b.close()
})().catch(e => { console.error(e); process.exit(1) })
"""
        out = subprocess.run(['node', '-e', script, str(test_activity.ROOT / 'ui' / 'control.html'), json.dumps({'full': cls.FULL, 'calm': {'needsLook': [], 'markets': cls.MARKETS}})],
                             capture_output=True, text=True, timeout=90, env={**os.environ, 'NODE_PATH': test_activity.NODE_PATH})
        if out.returncode: raise AssertionError(out.stderr)
        cls.pages = json.loads(out.stdout); cls.bars = {k: cls.pages.pop(k) for k in list(cls.pages) if k.startswith('bar')}

    def test_orange_is_only_for_what_needs_her_eye(self):
        for name, o in self.pages.items(): self.assertEqual(sorted(o['orange']), ['health warning', 'next event'] if 'full' in name else [], name)   # one of each: a later event is not orange

    def test_the_pill_is_green_when_all_is_well_and_red_when_not(self):
        for name, o in self.pages.items(): self.assertEqual(o['dot'], 'rgb(255, 122, 146)' if 'full' in name else 'rgb(48, 209, 88)', name)

    def test_words_are_big_enough_and_panels_have_no_lines(self):
        for name, o in self.pages.items(): self.assertEqual((o['small'], o['spaced'], o['borders']), ([], [], 0), name)

    def test_nothing_glows_behind_the_reactor(self):
        """Amber, 25 Dec: "remove the orange glow from behind the arc reactor". The corners keep theirs: the glass panels need something to show."""
        page = (test_activity.ROOT / 'ui' / 'control.html').read_text(); back = page[page.index('body::before{'):]; back = back[:back.index('}')]
        spots = [int(x) for x in re.findall(r'radial-gradient\([^,]* at (\d+)% ', back)]
        self.assertEqual(len(spots), 3); self.assertTrue(all(x < 10 or x > 90 for x in spots), spots)

    def test_every_panel_is_glass_over_the_glow(self):
        """Amber, 22 Dec: "its own warm glow". Live blur would cost her 8 GB Mac on every frame, so there is none, and the glow never moves."""
        for name, o in self.pages.items():
            g = o['glass']; self.assertGreaterEqual(g['panels'], 7, name)
            self.assertEqual((g['clear'], g['round'], g['rim']), (g['panels'],) * 3, name)
            self.assertEqual((g['glow'], g['blurs'], g['moving']), (True, 0, 'none'), name)
            self.assertEqual(o['picture'], [[False, [True] * g['panels']], [True, [False] * g['panels']]], name)   # and the picture her Mac takes says so
            self.assertEqual(g['activity'], 1, name)   # it opens over other panels: words over words would not read

    def test_reduce_transparency_makes_the_panels_solid(self):
        for name, o in self.pages.items():
            self.assertEqual((o['solid']['clear'], o['solid']['glow']), (0, False), name); self.assertEqual(o['back'], o['glass'], name)
        self.assertIn('control.solid(\\(NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency))', (test_activity.ROOT / 'Atticus.swift').read_text())

    def test_every_word_reads_against_what_is_behind_it(self):
        for name, o in self.pages.items():
            for kind in ('faint', 'solidFaint'):
                self.assertGreater(len(o[kind]), 40, name)
                self.assertEqual([w for w in o[kind] if w[1] < 4.5], [], (name, kind))

    def test_words_are_in_normal_capitals(self):
        """Only the reactor's own words, her name, and names that are written in capitals shout."""
        for name, o in self.pages.items():
            words = [w for w in o['page'].split(' · ') if len(re.sub('[^A-Za-z]', '', w)) > 3 and w == w.upper() and not w.startswith(('F.R.I.D.A.Y', 'STANDING BY', 'SAY “FRIDAY”', 'TICK', 'EUR/USD', 'NASDAQ', 'RUSSELL'))]
            self.assertEqual(words, [], name)

    def test_everything_fits_even_when_every_panel_is_full(self):
        for name, o in self.pages.items(): self.assertLessEqual(o['scroll'], 0, name); self.assertEqual(o['spills'], 0, name)

    def test_an_empty_panel_is_one_line(self):
        for name, o in self.pages.items():
            if 'calm' not in name: continue
            for panel in ('Tasks · Nothing running.', 'Approvals · Nothing waiting for your yes.', 'Today · Nothing scheduled.', 'Live Feed · Nothing yet today.'): self.assertIn(panel, o['page'])
            self.assertLess(o['heights']['Tasks'], 80); self.assertGreater(o['heights']['Transcript'], 400)   # the room goes to the conversation

    def test_the_market_bar_runs_sideways(self):
        """Amber, 23 Dec: "Run sideways, as before", with soft ends in place of the hard cut."""
        names = [q['name'] for g in self.MARKETS['groups'] for q in g['items']]; self.assertEqual(len(self.bars), 3)
        for name, o in self.bars.items():
            for pace, drop in (o['pace'], o['again']): self.assertAlmostEqual(pace, -40, delta=6, msg=name); self.assertEqual(drop, 0, name)   # to the left, at reading pace, never up or down
            self.assertEqual(o['names'], names, name); self.assertEqual(o['info']['prices'], len(names), name)
            self.assertAlmostEqual(o['seam'][0], 0, delta=.5, msg=name); self.assertTrue(o['seam'][1], name)   # it comes round without a gap or a jump
            self.assertIn('linear-gradient', o['fade'], name)
            self.assertEqual((o['info']['tape']['copies'], o['info']['tape']['state']), (2, 'tape running'), name)   # what her Mac's picture reports

    def test_new_prices_never_make_the_bar_jump(self):
        for name, o in self.bars.items(): self.assertAlmostEqual(o['jump'], 0, delta=.02, msg=name)

    def test_the_bar_waits_when_hidden_or_pointed_at(self):
        for name, o in self.bars.items(): self.assertEqual((o['paused'], o['hovered']), ([0, 0], [0, 0]), name)

    def test_a_few_prices_stand_still(self):
        for name, o in self.bars.items(): self.assertEqual(o['few'], [[0, 0], 1, 'none', 0], name)   # nothing to run for, nothing shown twice, nothing faded

    def test_no_bar_moves_when_movement_is_off(self):
        for name, o in self.pages.items(): self.assertEqual(o['tape']['state'], 'none running', name)

    def test_the_reactor_is_untouched(self):
        """Amber's own final design, put in at Amber's yes of 25 Dec (test_reactor). A change here needs a new yes."""
        page = (test_activity.ROOT / 'ui' / 'control.html').read_text(); core = page[page.index('<div class="reactor gyro"'):page.index('<section class="fbox">')]
        core += page[page.index('.reactor{position'):page.index('/* the reactor and its words')]   # its size, layers and movement
        self.assertEqual(hashlib.sha256(core.encode()).hexdigest()[:16], '9b80757d761de251')
        for name, o in self.pages.items():
            self.assertEqual(o['words'], [['rgb(255, 180, 84)', '16px', '10px', '"SF Mono"'], ['rgb(168, 116, 84)', '10px', '2px', '"SF Mono"']], name)
            self.assertAlmostEqual(o['core'], .34 * o['window'][1], delta=1)

    def test_the_reactor_sits_at_the_top(self):
        """Amber, 24 Dec: "move the heart of friday up, leave the space below, we will figure out later"."""
        for name, o in self.pages.items(): self.assertAlmostEqual(o['reactor'], 0, delta=1, msg=name)   # level with the panels beside it


class TheAppTakesThePicture(unittest.TestCase):
    """Swift compiles only on her Mac: its source is read. The window pictures itself, so no Screen Recording is needed."""
    SWIFT = (test_activity.ROOT / 'Atticus.swift').read_text()

    def test_the_word_reaches_the_window(self):
        self.assertIn('["full", "exit", "close", "picture", "display", "panel"].contains(CommandLine.arguments[2])', self.SWIFT)
        self.assertIn('case "picture": open()', self.SWIFT)

    def test_it_waits_for_a_reading_then_saves_both_files(self):
        body = self.SWIFT[self.SWIFT.index('func picture(tries: Int) {'):]; body = body[:body.index('\n    }\n}')]
        for piece in ('control.overviewInfo()', 'info["updated"] is NSNull', 'picture(tries: tries - 1)', 'web.takeSnapshot(with: config)',
                      '"/control-overview.png"', '"/control-overview.json"', 'NSLog("Control Room picture: saved")',
                      'NSLog("Control Room picture failed', 'NSLog("Control Room picture: the Overview never got a reading")'):
            self.assertIn(piece, body)


if __name__ == '__main__': unittest.main()
