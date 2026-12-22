"""The Overview panel (Phase 3, step 4): one glance at what F.R.I.D.A.Y is doing, what comes next, and whether every part works.

It replaces the SYSTEM rings and ASK PATHS. Every line comes from a file she already keeps (the task list, speak-up.json,
control-calendar.json, calendar-headsups.json, app.err, the voice files), so the five-second refresh stays local: no program
is started and nothing goes online. CPU, memory and battery, which needed pmset, ps and vm_stat, moved to a background
reading for the same reason. Scratch folders only; the page is checked in a real browser at her window size."""
import json, os, subprocess, time, unittest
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
                     'elevenlabs.json', 'control-calendar.last', 'prefs.json', 'style.json'):
            Path(atticus.DIR, name).unlink(missing_ok=True)

    def health(self, **state):
        return {h['name']: (h['text'], h['tone']) for h in atticus.control_overview(NOW, state)['health']}


class RunningNow(Scratch):
    def test_only_live_tasks_and_at_most_three(self):
        tasks = [{'title': f't{i}', 'step': f'step {i}', 'status': s} for i, s in
                 enumerate(['done', 'running', 'failed', 'needs-you', 'queued', 'waiting-screen', 'cancelled'])]
        run = atticus.control_overview(NOW, {'tasks': tasks})['running']
        self.assertEqual([r['title'] for r in run], ['t1', 't3', 't4'])
        self.assertEqual(run[1], {'title': 't3', 'step': 'step 3', 'status': 'needs-you'})

    def test_a_task_with_no_step_shows_its_status(self):
        [row] = atticus.control_overview(NOW, {'tasks': [{'title': 'x', 'step': '', 'status': 'queued'}]})['running']
        self.assertEqual(row['step'], 'queued')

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


class ComingNext(Scratch):
    def test_the_next_timed_event_and_its_heads_up(self):
        put('control-calendar.json', [{'title': 'Lunch', 'start': NOW - 600}, {'title': 'Holiday', 'start': NOW + 60, 'allDay': True},
                                      {'title': 'GKA   Daily Call', 'start': NOW + 3600}, {'title': 'Late one', 'start': NOW + 7200}])
        nxt = atticus.control_overview(NOW, {})['next']
        self.assertEqual(nxt, {'title': 'GKA Daily Call', 'start': NOW + 3600, 'headsUp': NOW + 3000, 'said': False})

    def test_a_heads_up_already_given_is_marked(self):
        put('control-calendar.json', [{'title': 'GKA Daily Call', 'start': NOW + 300}])
        put('calendar-headsups.json', {f'GKA Daily Call|{int(NOW + 300)}': NOW - 300})
        nxt = atticus.control_overview(NOW, {})['next']
        self.assertTrue(nxt['said']); self.assertIsNone(nxt['headsUp'])

    def test_inside_the_window_the_heads_up_is_now(self):
        put('control-calendar.json', [{'title': 'Standup', 'start': NOW + 120}])
        self.assertEqual(atticus.control_overview(NOW, {})['next']['headsUp'], NOW)

    def test_heads_ups_switched_off_show_none(self):
        with mock.patch.object(atticus, 'pref', side_effect=lambda k, d=None: 0 if k == 'headsUpMinutes' else d):
            put('control-calendar.json', [{'title': 'Standup', 'start': NOW + 3600}])
            nxt = atticus.control_overview(NOW, {})['next']
        self.assertIsNone(nxt['headsUp']); self.assertFalse(nxt['said'])

    def test_nothing_left_today(self):
        put('control-calendar.json', [{'title': 'Lunch', 'start': NOW - 600}])
        self.assertIsNone(atticus.control_overview(NOW, {})['next'])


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

    def test_hearing_reads_the_newest_wake_word_line(self):
        self.assertEqual(self.health()['Hearing'], ('no word yet since the app started', 'warn'))
        put('app.err', stamp(900) + 'Wake word: waits (asleep)\n' + stamp(60) + 'Wake word: listening\n')
        self.assertEqual(self.health()['Hearing'], ('listening for "Friday"', 'ok'))
        put('app.err', stamp(900) + 'Wake word: listening\n' + stamp(60) + 'Wake word: waits (mic permission)\n')
        self.assertEqual(self.health()['Hearing'], ('paused: mic permission', 'warn'))
        put('app.err', stamp(60) + 'Wake word: waits (asleep)\n')
        self.assertEqual(self.health()['Hearing'], ('paused: asleep', ''))   # asleep is normal, not a fault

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
        self.assertEqual(self.health()['Speaking up'], ('holding back: in a meeting', ''))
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
    """The real page at her window size, with a full Overview: it spans two columns, nothing spills, nothing scrolls."""
    STATE = {'transcript': [{'you': 'hi', 'friday': 'Set to **Aura 2**.', 'at': 1}],
             'tasks': [{'kind': 'agent', 'title': 'tailor my resume for the Acme SDR role', 'status': 'running', 'step': 'Writing the summary'}],
             'overview': {'running': [{'title': 'tailor my resume for the Acme SDR role', 'step': 'Writing the summary', 'status': 'running'},
                                      {'title': 'reply to Kyle', 'step': 'Ready for your yes', 'status': 'needs-you'}],
                          'holding': {'why': 'on a call (Zoom)', 'count': 2, 'line': 'x'},
                          'next': {'title': 'Amber Sahu - Jr SDR Interview', 'start': NOW + 1800, 'headsUp': NOW + 1200, 'said': False},
                          'health': [{'name': n, 'text': t, 'tone': c} for n, t, c in (
                              ('Voice', 'Pandora (Deepgram)', 'ok'), ('Hearing', 'listening for "Friday"', 'ok'),
                              ('Speaking up', 'holding back: on a call (Zoom)', ''), ('Calendar', 'read 2 min ago', 'ok'),
                              ('Mac', 'CPU 12% · memory 71% · battery 88%', ''), ('Asks today', '14 · thinking answers take 6.2 s', ''),
                              ('Odd', '<b>not markup</b>', ''))]},
             'needsLook': [{'t': NOW, 'at': '12:00', 'kind': 'problem', 'text': 'x', 'sub': ''}]}
    SHOT = os.environ.get('OVERVIEW_SHOT', '')

    def test_fits_and_reads(self):
        script = r"""
const { chromium } = require('playwright')
;(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1410, height: 880 } })
  await p.addInitScript(() => { window.webkit = { messageHandlers: { control: { postMessage: m => 0 } } } })
  await p.goto('file://' + process.argv[1]); await p.evaluate(s => control.update(s), JSON.parse(process.argv[2]))
  const out = await p.evaluate(() => {
    const ov = document.querySelector('section.ov'), r = ov.getBoundingClientRect(), row = ov.parentElement.getBoundingClientRect()
    const spill = [...ov.querySelectorAll('*')].filter(e => { const q = e.getBoundingClientRect(); return q.width && (q.right > r.right + 1 || q.bottom > r.bottom + 1) }).length
    const cut = [...ov.querySelectorAll('.ov-item b, .ov-health span')].filter(e => { const c = getComputedStyle(e); return c.overflow === 'hidden' && c.textOverflow === 'ellipsis' }).length
    const np = document.querySelector('section.np').getBoundingClientRect().width
    const bold = ov.querySelectorAll('#ovHealth b').length
    return { text: ov.innerText, width: r.width, np, cut, lines: ov.querySelectorAll('.ov-item b, .ov-health span').length, bold, spill, scroll: document.documentElement.scrollHeight - innerHeight,
             gone: ['cpuN', 'paths', 'asks'].filter(id => document.getElementById(id)).length }
  })
  if (process.argv[3]) await p.locator('section.ov').screenshot({ path: process.argv[3] })
  process.stdout.write(JSON.stringify(out)); await b.close()
})().catch(e => { console.error(e); process.exit(1) })
"""
        out = subprocess.run(['node', '-e', script, str(test_activity.ROOT / 'ui' / 'control.html'), json.dumps(self.STATE), self.SHOT],
                             capture_output=True, text=True, timeout=90, env={**os.environ, 'NODE_PATH': test_activity.NODE_PATH})
        self.assertEqual(out.returncode, 0, out.stderr)
        o = json.loads(out.stdout)
        for words in ('OVERVIEW', 'RUNNING NOW', 'Writing the summary', 'Needs you', 'Holding 2 lines', 'COMING NEXT',
                      'Amber Sahu - Jr SDR Interview', 'heads-up at', 'HEALTH', 'Pandora (Deepgram)', 'listening for "Friday"', '<b>not markup</b>'):
            self.assertIn(words, o['text'])
        self.assertGreater(o['width'], o['np'] * 1.8)   # two of the row's columns, next to Now Playing's one
        self.assertEqual(o['cut'], o['lines'])   # a long line ends in "…" inside its column instead of running into the next
        self.assertEqual(o['bold'], 0)   # words from the logs are shown as words, never as page markup
        self.assertEqual(o['spill'], 0); self.assertLessEqual(o['scroll'], 0); self.assertEqual(o['gone'], 0)

    def test_what_the_picture_reads(self):
        script = r"""
const { chromium } = require('playwright')
;(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1410, height: 880 } })
  await p.addInitScript(() => { window.webkit = { messageHandlers: { control: { postMessage: m => 0 } } } })
  await p.goto('file://' + process.argv[1]); const before = await p.evaluate(() => { control.update({}); return control.overviewInfo() })
  await p.evaluate(s => control.update(s), JSON.parse(process.argv[2]))
  process.stdout.write(JSON.stringify([before, await p.evaluate(() => control.overviewInfo())])); await b.close()
})().catch(e => { console.error(e); process.exit(1) })
"""
        out = subprocess.run(['node', '-e', script, str(test_activity.ROOT / 'ui' / 'control.html'), json.dumps(self.STATE)],
                             capture_output=True, text=True, timeout=90, env={**os.environ, 'NODE_PATH': test_activity.NODE_PATH})
        self.assertEqual(out.returncode, 0, out.stderr)
        before, after = json.loads(out.stdout)
        self.assertIsNone(before['updated'])   # an empty page is never pictured as if it were her data
        self.assertEqual(before['next'], 'Nothing else today.')   # 22 Dec on her Mac: Safari's blank lines read as "Nothing else today. ·  · "
        self.assertEqual(before['running'], ['Nothing running.'])
        self.assertGreater(after['updated'], NOW - 60); self.assertEqual(after['window'], [1410, 880]); self.assertEqual(after['spills'], 0)
        self.assertEqual(after['running'], ['Tailor my resume for the Acme SDR role · Writing the summary', 'Reply to Kyle · Needs you',
                                            'Holding 2 lines · Why: on a call (Zoom)'])
        self.assertTrue(after['next'].startswith('Amber Sahu - Jr SDR Interview · At '))
        self.assertEqual(after['health'][0], {'name': 'VOICE', 'text': 'Pandora (Deepgram)', 'tone': 'ok', 'cut': False})
        self.assertEqual(len(after['health']), 7); self.assertEqual(after['pill'], '1 THING NEEDS A LOOK')
        self.assertEqual(after['talk'], ['YOU › hi', '» Set to Aura 2.'])   # the transcript as she sees it, for the Mac test file
        self.assertGreater(after['width'], 600); self.assertGreater(after['height'], 100)


class TheAppTakesThePicture(unittest.TestCase):
    """Swift compiles only on her Mac: its source is read. The window pictures itself, so no Screen Recording is needed."""
    SWIFT = (test_activity.ROOT / 'Atticus.swift').read_text()

    def test_the_word_reaches_the_window(self):
        self.assertIn('["full", "exit", "close", "picture"].contains(CommandLine.arguments[2])', self.SWIFT)
        self.assertIn('case "picture": open()', self.SWIFT)

    def test_it_waits_for_a_reading_then_saves_both_files(self):
        body = self.SWIFT[self.SWIFT.index('func picture(tries: Int) {'):]; body = body[:body.index('\n    }\n}')]
        for piece in ('control.overviewInfo()', 'info["updated"] is NSNull', 'picture(tries: tries - 1)', 'web.takeSnapshot(with: config)',
                      '"/control-overview.png"', '"/control-overview.json"', 'NSLog("Control Room picture: saved")',
                      'NSLog("Control Room picture failed', 'NSLog("Control Room picture: the Overview never got a reading")'):
            self.assertIn(piece, body)


if __name__ == '__main__': unittest.main()
