"""F.R.I.D.A.Y's character, Focus and Quiet modes, and the morning hello ("Good morning, boss. … Shall we start?")."""
import importlib.util, json, os, sys, tempfile, time, unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_persona', os.path.join(os.path.dirname(__file__), '..', 'atticus.py'))
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
SWIFT = open(os.path.join(os.path.dirname(__file__), '..', 'Atticus.swift')).read()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.patches = [mock.patch.object(a, 'DIR', self.dir), mock.patch.object(a, 'MORNING', os.path.join(self.dir, 'friday-morning.json'))]
        for p in self.patches: p.start()

    def tearDown(self):
        for p in self.patches: p.stop()


class PersonaTests(Base):
    def test_character_is_in_every_prompt(self):
        prompt = a.system_prompt(a.NEVER)
        for piece in ('You are F.R.I.D.A.Y', '"boss" now and then', 'Never flatter or agree to please', 'only after a task is done',
                      'never with errors, bad news', 'Own mistakes'):
            self.assertIn(piece, prompt)
        self.assertNotIn('Focus mode:', prompt)

    def test_focus_and_quiet_modes(self):
        self.assertEqual(a.quick_style('focus mode'), 'Focus mode on. Short and plain.')
        self.assertIn('Focus mode: plain and brief', a.system_prompt(a.NEVER))
        self.assertEqual(a.quick_style('what mode are you in'), 'Focus mode.')
        self.assertEqual(a.quick_style('okay quiet mode please'), 'Quiet mode. I’ll only speak when you ask.')
        self.assertEqual(a.quick_style('back to normal'), 'Back to normal, boss.')
        self.assertEqual(a.friday_style(), {'focus': False, 'quiet': False})
        self.assertNotIn('Focus mode:', a.system_prompt(a.NEVER))
        for other in ('play some music', 'what is focus', 'normal people'):
            self.assertIsNone(a.quick_style(other), other)


class MorningTests(Base):
    def line(self, hour, events=(('Standup', 10), ('Lunch with Kyle', 12)), weather={'temp': 38, 'sky': 'OVERCAST'}, **kw):
        when = datetime(2026, 11, 27, hour, 5)
        evs = None if events is None else [(t, datetime(2026, 11, 27, h, 0)) for t, h in events]
        with mock.patch.object(a, 'control_cached', return_value=weather), mock.patch.object(a, 'morning_events', return_value=evs):
            return a.morning_line(now=when, **kw)

    def test_hello_wording(self):
        self.assertEqual(self.line(8), 'Good morning, boss. It’s 38 degrees and overcast. First up is Standup at 10 AM, then 1 more. Shall we start?')

    def test_once_a_day_and_only_in_the_morning(self):
        self.assertEqual(self.line(4), ''); self.assertEqual(self.line(17), '')
        self.assertTrue(self.line(8)); self.assertEqual(self.line(9), '')   # already said today
        self.assertTrue(self.line(15, force=True).startswith('Good afternoon, boss.'))   # "good morning" asked for later
        self.assertTrue(self.line(20, force=True).startswith('Hello, boss.'))

    def test_her_late_start_still_gets_a_hello(self):
        # Her first use is usually 11:30 to 2 (her log, Nov-Dec): a noon cutoff silently skipped most days
        for hour in (12, 13, 14, 16):
            os.path.exists(a.MORNING) and os.remove(a.MORNING)
            self.assertTrue(self.line(hour).startswith('Good afternoon, boss.'), hour)

    def test_working_out_the_words_does_not_spend_the_day(self):
        # The app asks with mark=False, and only --morning-said counts it: a hello nobody heard must come back later
        self.assertTrue(self.line(8, mark=False)); self.assertTrue(self.line(9, mark=False))
        self.assertFalse(os.path.exists(a.MORNING))
        a.morning_said(datetime(2026, 11, 27, 9, 6))
        self.assertEqual(self.line(10, mark=False), '')
        with open(a.MORNING) as f: self.assertGreater(json.load(f)['asked'], time.time() - 60)   # a "yes" now answers it

    def test_command_line_morning_does_not_mark_and_said_does(self):
        # the real script, as the app runs it: --morning only answers, --morning-said spends the day
        import subprocess
        script = os.path.join(os.path.dirname(__file__), '..', 'atticus.py')
        env = {**os.environ, 'ATTICUS_DIR': self.dir}
        with mock.patch.object(a, 'morning_line', return_value='Hi') as line, mock.patch.object(sys, 'argv', ['atticus.py', '--morning']), \
                mock.patch('builtins.print'):
            a.main()
        self.assertEqual(line.call_args.kwargs, {'mark': False})
        done = subprocess.run([sys.executable, script, '--morning-said'], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        with open(os.path.join(self.dir, 'friday-morning.json')) as f: data = json.load(f)
        self.assertEqual(data['day'], datetime.now().strftime('%Y-%m-%d')); self.assertGreater(data['asked'], time.time() - 60)

    def test_quiet_mode_and_no_calendar_access(self):
        a.set_style(quiet=True); self.assertEqual(self.line(8), ''); a.set_style(quiet=False)
        line = self.line(8, events=None, weather=None)
        self.assertEqual(line, 'Good morning, boss. Shall we start?')   # never claims a clear calendar it could not read
        os.remove(a.MORNING)
        self.assertIn('Your calendar looks clear.', self.line(8, events=()))

    def test_yes_starts_the_briefing_no_lets_it_go(self):
        self.assertIsNone(a.quick_morning('yes'))   # nothing was asked
        self.line(8)
        self.assertTrue(a.quick_hint('yeah sure'))   # right after the hello, a short reply waits for the instant path
        with mock.patch.object(a.subprocess, 'Popen') as popen:
            self.assertEqual(a.quick_morning("yes let's go"), 'Let’s go. Putting your briefing together.')
        self.assertIn('--newsroom', popen.call_args[0][0])
        self.assertIsNone(a.quick_morning('yes'))   # answered once
        self.assertFalse(a.quick_hint('yeah sure'))
        os.remove(a.MORNING); self.line(8)
        self.assertEqual(a.quick_morning('not now'), 'No problem, boss. I’m here when you need me.')

    def test_late_yes_is_not_an_answer(self):
        self.line(8)
        with open(a.MORNING) as f: data = json.load(f)
        data['asked'] = time.time() - 600
        with open(a.MORNING, 'w') as f: json.dump(data, f)
        self.assertIsNone(a.quick_morning('yes'))

    def test_good_morning_on_demand(self):
        with mock.patch.object(a, 'control_cached', return_value=None), mock.patch.object(a, 'morning_events', return_value=None):
            self.assertTrue(a.quick_morning('good morning friday').endswith('Shall we start?'))

    def test_app_greets_at_a_good_moment(self):
        check = SWIFT[SWIFT.index('func checkMorning()'):SWIFT.index('Timer.scheduledTimer(withTimeInterval: 30, repeats: true) { _ in checkMorning() }')]
        for gate in ('(5..<17).contains(hour)', 'speakUpHold().isEmpty', '< 60', 'py(["--morning"])', '.hidSystemState'):
            self.assertIn(gate, check)
        # calls, meetings, sharing, away and full screen: the one manners rule every unasked line uses (tests/test_manners.py)
        rule = SWIFT[SWIFT.index('func speakUpHold() -> String {'):SWIFT.index('func frontAppFullScreen()')]
        for gate in ('callAppsOnMic()', 'frontAppFullScreen()', 'agentsUI.sharing', 'meeting.running', 'meeting.panel != nil', 'app.someoneThere()'):
            self.assertIn(gate, rule)
        self.assertNotIn('.combinedSessionState', check)   # counts the system's own events in a wake with nobody there
        greet = SWIFT[SWIFT.index('func morning(_ text: String)'):SWIFT.index('func showBriefing()')]
        self.assertIn('speak(text)', greet); self.assertIn('handsFree = true', greet)
        self.assertIn('someoneThere()', greet[:greet.index('show()')])
        self.assertIn('return false', greet[:greet.index('show()')]); self.assertIn('return true', greet[greet.index('speak(text)'):])

    def test_app_counts_the_day_only_once_said(self):
        check = SWIFT[SWIFT.index('func checkMorning()'):SWIFT.index('Timer.scheduledTimer(withTimeInterval: 30, repeats: true) { _ in checkMorning() }')]
        after = check[check.index('terminationHandler'):]
        said = after.index('guard app.morning(text) else')
        self.assertLess(said, after.index('py(["--morning-said"])'))
        # the day is set before the hello only for an empty answer, never on the way to a hello that might not happen
        marks = [i for i in range(len(after)) if after.startswith('UserDefaults.standard.set(day', i)]
        self.assertEqual(len(marks), 2)
        self.assertIn('if text.isEmpty', after[marks[0] - 60:marks[0]])
        self.assertGreater(marks[1], said)
        self.assertIn('terminationStatus', after); self.assertIn('NSLog("Morning hello: atticus.py --morning failed', after)

    def test_someone_there_means_awake_unlocked_and_display_on(self):
        there = SWIFT[SWIFT.index('func someoneThere() -> Bool'):SWIFT.index('func showBriefing()')]
        for piece in ('wakeSleeping', 'wakeInactive', 'CGDisplayIsAsleep(CGMainDisplayID()) != 0', 'com.apple.loginwindow', 'CGSSessionScreenIsLocked'):
            self.assertIn(piece, there)

    def test_voice_never_plays_into_a_sleeping_display(self):
        # 11 Dec 5:17 AM: AVAudioPlayerNode.play() threw "player did not see an IO cycle" and killed the app
        begin = SWIFT[SWIFT.index('func begin() -> Bool'):SWIFT.index('func enqueue(_ pcm: Data)')]
        self.assertLess(begin.index('CGDisplayIsAsleep(CGMainDisplayID()) != 0'), begin.index('node.play()'))
        self.assertIn('return false', begin[begin.index('CGDisplayIsAsleep'):begin.index('node.play()')])
        self.assertIn('app.wakeSleeping = true; app.streamPlayer.sleep()', SWIFT)
        self.assertIn('func sleep() { silence(); if engine.isRunning { engine.stop() } }', SWIFT)


if __name__ == '__main__':
    unittest.main()
