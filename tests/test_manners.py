"""Manners (Phase 3, step 1): one "may I speak now?" rule for every line F.R.I.D.A.Y says without being asked.

Before this, "Done, boss" and a window watch's "Boss, your X is done." waited only while Amber was talking to F.R.I.D.A.Y
herself: they could speak over a Zoom call, and quiet mode only silenced the morning hello. Now Swift sends why she must
wait (a call, a meeting, sharing, away, a full-screen app) as the box's "hold"; atticus.py holds the line, drops it when it
is too old, and writes every line, said or not, to the Activity view. Scratch folders and a fake worker only; the Swift side
is checked by reading its source (it compiles on the Mac)."""
import json, os, subprocess, time, unittest
from pathlib import Path

import atticus
from tests import test_agents as fixture   # a module, not the class: importing the class would run all its tests here too

SWIFT = (Path(__file__).resolve().parent.parent / 'Atticus.swift').read_text()
FREE = {'action': 'box', 'busy': False, 'typing': False, 'listening': False, 'quiet': False, 'hold': ''}
CALL = {**FREE, 'hold': 'on a call (Zoom)'}


def voice_lines():
    path = Path(atticus.DIR, 'activity.jsonl')
    return [r for r in map(json.loads, path.read_text().splitlines()) if r.get('kind') == 'voice'] if path.exists() else []


class TheRule(unittest.TestCase):
    def test_each_reason_is_given_in_plain_words(self):
        self.assertEqual(atticus.speak_up_hold(FREE), '')
        self.assertEqual(atticus.speak_up_hold(CALL), 'on a call (Zoom)')
        self.assertEqual(atticus.speak_up_hold({**FREE, 'quiet': True}), 'in a meeting or sharing the screen')
        for k in ('busy', 'typing', 'listening'): self.assertEqual(atticus.speak_up_hold({**FREE, k: True}), 'talking to F.R.I.D.A.Y')

    def test_a_hold_stops_the_ping_like_busy_does(self):
        self.assertTrue(atticus.agent_ping_ready(FREE))
        self.assertFalse(atticus.agent_ping_ready(CALL))
        self.assertTrue(atticus.agent_ping_ready({**FREE, 'hold': None}))   # an older app sends no hold at all

    def test_a_strange_hold_value_cannot_flood_the_log(self):
        self.assertEqual(len(atticus.speak_up_hold({**FREE, 'hold': 'x' * 500})), 60)
        self.assertEqual(atticus.speak_up_hold({**FREE, 'hold': '   '}), '')


class HeldNotLost(unittest.TestCase):
    setUp, until, prepare = fixture.AgentTests.setUp, fixture.AgentTests.until, fixture.AgentTests.prepare

    def pings(self): return [e['agent'] for e in self.events if e.get('event') == 'ping']
    def says(self): return [e['line'] for e in self.events if e.get('event') == 'say']

    def test_done_boss_waits_for_the_call_to_end_then_is_said(self):
        self.manager.command(CALL)
        row = self.prepare('DONE fixture'); self.manager.start(row['id']); self.until(lambda: row['status'] == 'done')
        self.manager.tick()
        self.assertEqual(self.pings(), [])   # nothing during the call: not even the chip pops up
        self.manager.command(FREE)
        self.assertEqual([p['announce'] for p in self.pings()], ['Done, boss. Finished the task.'])
        self.manager.command({'action': 'said', 'line': 'Done, boss. Finished the task.'})
        [line] = voice_lines()
        self.assertEqual(line['text'], 'Said: Done, boss. Finished the task.')
        self.assertIn('on a call (Zoom)', line['why'])   # the view says why it came late

    def test_a_watch_line_waits_for_the_call_too(self):
        self.manager.command(CALL)
        atticus.announce_later('Boss, your build is done.')
        for _ in range(3): self.manager.tick()
        self.assertEqual(self.says(), [])
        self.manager.command(FREE)
        self.assertEqual(self.says(), ['Boss, your build is done.'])

    def test_a_call_that_starts_again_holds_again(self):
        self.manager.command(FREE); self.manager.command(CALL)
        atticus.announce_later('Boss, your build is done.'); self.manager.tick()
        self.assertEqual(self.says(), [])

    def test_a_line_held_through_a_long_call_is_dropped_and_written_down_during_the_call(self):
        self.manager.command(CALL)
        atticus.announce_later('Boss, your build is done.'); self.manager.tick()
        with self.manager.lock: self.manager.says[0][1] -= atticus.ANNOUNCE_FRESH + 5   # the call ran 30 minutes past it
        self.manager.tick()
        self.assertEqual(self.manager.says, [])   # gone while still on the call, not said the moment it ends
        self.manager.command(FREE)
        self.assertEqual(self.says(), [])
        [line] = voice_lines()
        self.assertEqual((line['text'], line['said']), ('Not said: Boss, your build is done.', False))
        self.assertIn('on a call (Zoom)', line['why'])
        self.assertIn('Not said aloud, too old', Path(atticus.DIR, 'tasks-problems.log').read_text())

    def test_quiet_mode_keeps_her_silent_but_the_chip_still_comes(self):
        atticus.set_style(quiet=True)
        self.manager.command(FREE)
        row = self.prepare('DONE fixture'); self.manager.start(row['id']); self.until(lambda: len(self.pings()) == 1)
        self.assertEqual(self.pings()[0]['announce'], '')
        atticus.announce_later('Boss, your build is done.'); self.manager.tick()
        self.assertEqual(self.says(), [])
        texts = [(l['text'], l['why']) for l in voice_lines()]
        self.assertIn(('Not said: Done, boss. Finished the task.', 'quiet mode is on'), texts)
        self.assertIn(('Not said: Boss, your build is done.', 'quiet mode is on'), texts)

    def test_back_to_normal_speaks_again(self):
        atticus.set_style(quiet=True); atticus.set_style(quiet=False)
        self.manager.command(FREE); atticus.announce_later('Boss, your build is done.'); self.manager.tick()
        self.assertEqual(self.says(), ['Boss, your build is done.'])

    def test_a_line_swift_could_not_say_is_written_down_with_why(self):
        self.manager.command({'action': 'unsaid', 'line': 'Boss, your build is done.', 'why': 'in a meeting or sharing the screen'})
        [line] = voice_lines()
        self.assertEqual((line['text'], line['why'], line['said']), ('Not said: Boss, your build is done.', 'in a meeting or sharing the screen', False))

    def test_empty_or_broken_reports_write_nothing(self):
        for bad in ({'action': 'said'}, {'action': 'said', 'line': '  '}, {'action': 'unsaid', 'line': 5}):
            self.manager.command(bad)
        self.assertEqual(voice_lines(), [])

    def test_the_box_keeps_the_hold(self):
        self.manager.command(CALL)
        self.assertEqual(self.manager.box['hold'], 'on a call (Zoom)')


class ActivityShowsIt(unittest.TestCase):
    setUp = fixture.AgentTests.setUp

    def test_said_and_not_said_lines_show_under_spoken(self):
        atticus.spoken_activity(True, 'Done, boss. Saved your resume.', 'waited 12 min (on a call (Zoom))')
        atticus.spoken_activity(False, 'Boss, your build is done.', 'quiet mode is on')
        view = atticus.control_activity()
        spoken = [i for i in view['items'] if i['kind'] == 'voice']
        self.assertEqual(view['counts']['voice'], 2)
        self.assertEqual({(i['text'], i['sub'], i['tone']) for i in spoken},
                         {('Said: Done, boss. Saved your resume.', 'waited 12 min (on a call (Zoom))', ''),
                          ('Not said: Boss, your build is done.', 'quiet mode is on', 'warn')})

    def test_the_page_has_a_spoken_filter(self):
        page = (Path(__file__).resolve().parent.parent / 'ui' / 'control.html').read_text()
        self.assertIn("voice: 'SPOKEN'", page)
        self.assertIn("['voice', 'SPOKEN', c.voice]", page)


from tests import test_activity


@unittest.skipUnless(test_activity.has_playwright(), 'needs node playwright')
class SpokenFilterOnHerScreen(unittest.TestCase):
    """The real page at her window size: the new SPOKEN filter shows its lines and the filter row stays on one line."""
    STATE = {**test_activity.Page.STATE, 'activity': {**test_activity.Page.STATE['activity'],
             'counts': {'ask': 1, 'task': 0, 'approval': 1, 'voice': 1, 'problem': 1},
             'items': test_activity.Page.STATE['activity']['items'] + [
                 {'t': 4, 'at': '16:45', 'kind': 'voice', 'text': 'Not said: Boss, your build is done.', 'sub': 'quiet mode is on', 'tone': 'warn'}]}}

    def test_spoken_lines_filter_and_fit(self):
        r = test_activity.Page.run_page(self, [['update', self.STATE], ['click', '#actOpen'], ['click', '[data-f=voice]'], ['read', None]])
        [spoken] = r
        self.assertIn('SPOKEN 1', spoken['filters']); self.assertIn('ALL 4', spoken['filters'])
        self.assertIn('Not said: Boss, your build is done.', spoken['list']); self.assertIn('quiet mode is on', spoken['list'])
        self.assertNotIn('what time is it', spoken['list'])
        self.assertLessEqual(spoken['scroll'], 0)

    def test_the_filter_buttons_stay_on_one_row(self):
        script = r"""
const { chromium } = require('playwright')
;(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1410, height: 880 } })
  await p.addInitScript(() => { window.webkit = { messageHandlers: { control: { postMessage: m => 0 } } } })
  await p.goto('file://' + process.argv[1]); await p.evaluate(s => control.update(s), JSON.parse(process.argv[2])); await p.click('#actOpen')
  process.stdout.write(JSON.stringify(await p.evaluate(() => [...document.querySelectorAll('#actFilters button')].map(b => Math.round(b.getBoundingClientRect().top)))))
  await b.close()
})().catch(e => { console.error(e); process.exit(1) })
"""
        out = subprocess.run(['node', '-e', script, str(test_activity.ROOT / 'ui' / 'control.html'), json.dumps(self.STATE)],
                             capture_output=True, text=True, timeout=90, env={**os.environ, 'NODE_PATH': test_activity.NODE_PATH})
        self.assertEqual(out.returncode, 0, out.stderr)
        tops = json.loads(out.stdout)
        self.assertEqual(len(tops), 7); self.assertEqual(len(set(tops)), 1, tops)   # a wrapped row would push the list down


class SwiftHasOneRule(unittest.TestCase):
    def body(self, start, end):
        text = SWIFT[SWIFT.index(start):]; return text[:text.index(end)]

    def test_the_rule_checks_every_reason(self):
        rule = self.body('func speakUpHold() -> String {', '\n}\n')
        for check, words in (('meeting.running', 'in a meeting'), ('agentsUI.sharing', 'sharing the screen'),
                             ('callAppsOnMic()', 'on a call'), ('app.someoneThere()', 'away from the Mac'),
                             ('frontAppFullScreen()', 'in a full-screen app')):
            self.assertIn(check, rule); self.assertIn(f'"{words}', rule)

    def test_her_own_control_room_in_full_screen_does_not_count(self):
        self.assertIn('front.processIdentifier != getpid()', self.body('func frontAppFullScreen() -> Bool {', '\n}\n'))

    def test_it_is_read_every_two_seconds_not_on_every_tick(self):
        self.assertRegex(SWIFT, r'Timer\.scheduledTimer\(withTimeInterval: 2, repeats: true\) \{ _ in\n    speakUpHoldNow = speakUpHold\(\)')

    def test_each_change_is_written_to_the_app_log(self):
        self.assertIn('NSLog("Manners: %@", speakUpHoldNow.isEmpty ? "may speak up" : "holding unasked lines', SWIFT)

    def test_the_box_carries_the_hold_even_with_no_task_chips(self):
        tick = self.body('    func tick() {\n        // sent even with no task chips', 'if let shelf {')
        self.assertIn('"hold":speakUpHoldNow', tick)
        self.assertLess(tick.index('send(box)'), tick.index('guard !rows.isEmpty'))   # a watch line needs the box with no chips

    def test_announce_checks_again_and_reports_what_happened(self):
        body = self.body('func announce(_ line: String', 'func linger(')
        self.assertIn('speakUpHoldNow', body)
        self.assertIn('"action":"unsaid"', body)
        self.assertRegex(body, r'speak\(line\); agentsUI\.send\(\["action":"said","line":line\]\)')

    def test_the_morning_hello_uses_the_same_rule(self):
        morning = self.body('func checkMorning() {', 'morningChecking = true')
        self.assertIn('speakUpHold().isEmpty', morning)
        self.assertNotIn('callAppsOnMic', morning)   # one rule, not a second copy that can drift
        self.assertNotIn('CGWindowListCopyWindowInfo', morning)


if __name__ == '__main__':
    unittest.main()
