"""12 Dec: the Control Room filled with "recording problems". Spotify and the weather were fetched inside its 5-second refresh,
so a Wi-Fi drop hung the reading, wrote a problem every 15 s, and a Mac that slept mid-reading counted as a stall too."""
import importlib.util, json, os, sys, tempfile, time, unittest, urllib.error
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_bg', ROOT / 'atticus.py')
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)


class Scratch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        for p in (mock.patch.object(a, 'DIR', self.dir.name), mock.patch.object(a, 'NEWS_DIR', os.path.join(self.dir.name, 'newsroom'))):
            p.start(); self.addCleanup(p.stop)
        self.popen = mock.patch.object(a.subprocess, 'Popen').start(); self.addCleanup(mock.patch.stopall)

    def path(self, name): return os.path.join(self.dir.name, name)

    def age(self, name, secs): os.utime(self.path(name), (time.time() - secs, time.time() - secs))

    def problems(self): return a.task_problems(50)


class RefreshPathTests(Scratch):
    def test_the_refresh_never_goes_online_itself(self):
        with mock.patch.object(a, 'control_system', side_effect=AssertionError('programs in the refresh')) as system, mock.patch.object(a, 'spotify_connected', return_value=True), \
             mock.patch.object(a, 'control_music', side_effect=AssertionError('online in the refresh')) as music, \
             mock.patch.object(a, 'control_weather', side_effect=AssertionError('online in the refresh')) as weather, \
             mock.patch.object(a, 'control_calendar', side_effect=AssertionError('helper in the refresh')) as calendar, \
             mock.patch.object(a, 'control_markets_fetch', side_effect=AssertionError('online in the refresh')):
            start = time.time(); state = a.control_state(); took = time.time() - start
        for fetch in (music, weather, calendar, system): fetch.assert_not_called()   # CPU, memory and battery too (pmset, ps, vm_stat)
        self.assertLess(took, 3)
        self.assertEqual(state['music'], {'connected': True}); self.assertIsNone(state['weather'])
        self.assertEqual(self.problems(), [])
        started = sorted(c.args[0][-1] for c in self.popen.call_args_list)   # each stale reading started its own background fetch instead
        self.assertEqual(started, ['--markets-refresh', 'calendar', 'music', 'system', 'weather'])
        self.assertEqual(self.popen.call_args_list[0].kwargs['start_new_session'], True)

    def test_a_fresh_reading_starts_nothing(self):
        a.private_json(self.path('control-weather.json'), {'temp': 40})
        self.assertEqual(a.control_weather_now(), {'temp': 40}); self.popen.assert_not_called()
        self.age('control-weather.json', 901)
        self.assertEqual(a.control_weather_now(), {'temp': 40}); self.assertEqual(self.popen.call_count, 1)   # stale: kept on screen, fetch started

    def test_starts_are_spaced_and_spaced_further_after_a_failure(self):
        self.assertTrue(a.background_refresh_soon('music')); self.assertFalse(a.background_refresh_soon('music'))
        self.age('control-music.try', a.MUSIC_SECS + 1); self.assertTrue(a.background_refresh_soon('music'))
        a.private_json(self.path('control-music.last'), {'result': 'No answer: kept the last song.'})
        self.age('control-music.try', a.MUSIC_SECS + 1); self.assertFalse(a.background_refresh_soon('music'))   # offline: not every 8 s
        self.age('control-music.try', a.BACKGROUND_FAILED_SECS + 1); self.assertTrue(a.background_refresh_soon('music'))

    def test_a_start_that_fails_is_written_down(self):
        self.popen.side_effect = OSError('no such file')
        self.assertFalse(a.background_refresh_soon('weather'))
        self.assertIn('could not start the weather fetch: OSError: no such file', self.problems()[-1])


class BackgroundFetchTests(Scratch):
    def last(self, name):
        with open(self.path(f'control-{name}.last')) as f: return json.load(f)

    def test_a_good_fetch_lands_in_the_file_the_panel_reads(self):
        with mock.patch.object(a, 'control_weather', return_value={'temp': 33}):
            self.assertEqual(a.background_refresh('weather'), 'ok')
        self.assertEqual(json.load(open(self.path('control-weather.json'))), {'temp': 33})
        self.assertEqual(self.last('weather')['result'], 'ok'); self.assertFalse(os.path.exists(self.path('control-weather.lock')))

    def test_the_wifi_dropping_is_not_a_problem(self):
        """11 Dec 20:59: three "handshake timed out" problems in 30 s while the Wi-Fi was down."""
        for error in (urllib.error.URLError('_ssl.c:1011: The handshake operation timed out'), TimeoutError('timed out'), ConnectionResetError(),
                      a.SpotifyError(503, 'busy')):
            with mock.patch.object(a, 'spotify_connected', return_value=True), mock.patch.object(a, 'spotify_api', side_effect=error):
                self.assertEqual(a.background_refresh('music'), 'No answer: kept the last song.')
            self.assertIn(type(error).__name__, self.last('music')['why'])   # still written down where a log can find it
        self.assertEqual(self.problems(), [])

    def test_a_real_failure_is_written_once_per_outage(self):
        expired = a.SpotifyError(400, 'invalid_grant: Refresh token revoked')
        with mock.patch.object(a, 'spotify_connected', return_value=True), mock.patch.object(a, 'spotify_api', side_effect=expired):
            for _ in range(5): self.assertEqual(a.background_refresh('music'), 'Failed.')
        self.assertEqual(len(self.problems()), 1); self.assertIn('could not read music: SpotifyError: Spotify answered 400', self.problems()[0])
        with mock.patch.object(a, 'control_music', return_value={'connected': True}): a.background_refresh('music')
        with mock.patch.object(a, 'spotify_connected', return_value=True), mock.patch.object(a, 'spotify_api', side_effect=expired):
            a.background_refresh('music')
        self.assertEqual(len(self.problems()), 2)   # a new outage after it worked again is written again

    def test_a_hang_is_cut_off_and_is_a_problem(self):
        with mock.patch.object(a, 'background_spec', return_value=(lambda: time.sleep(30), 8, 8, 1, 'No answer.', False)):
            start = time.time(); self.assertEqual(a.background_refresh('music'), 'Failed.'); took = time.time() - start
        self.assertLess(took, 5); self.assertIn('could not read music: TimeoutError', self.problems()[-1])

    def test_the_calendar_helper_giving_no_answer_is_written_once(self):
        with mock.patch.object(a, 'control_calendar', return_value=None):
            for _ in range(3): a.background_refresh('calendar')
        self.assertEqual(len(self.problems()), 1); self.assertIn('calendar helper gave no answer', self.problems()[0])

    def test_offline_weather_keeps_the_last_reading_quietly(self):
        a.private_json(self.path('control-weather.json'), {'temp': 30})
        with mock.patch.object(a, 'control_weather', return_value=None): self.assertEqual(a.background_refresh('weather'), 'Offline: kept the last weather.')
        self.assertEqual(json.load(open(self.path('control-weather.json'))), {'temp': 30}); self.assertEqual(self.problems(), [])

    def test_the_command_line_runs_only_known_readings(self):
        with mock.patch.object(a, 'background_refresh', return_value='ok') as run, mock.patch.object(a.os, '_exit') as end, \
             mock.patch('builtins.print'), mock.patch.object(a.sys, 'argv', ['atticus.py', '--control-refresh', 'music']):
            a.main()
        run.assert_called_once_with('music'); end.assert_called_once_with(0)
        with mock.patch.object(a, 'background_refresh') as run, mock.patch('builtins.print'), mock.patch.object(a.sys, 'argv', ['atticus.py', '--control-refresh', 'spotify_api']):
            try: a.main()
            except SystemExit: pass
        run.assert_not_called()   # only the named readings, never an arbitrary name


class NowPlayingTests(Scratch):
    def setUp(self):
        super().setUp(); p = mock.patch.object(a, 'spotify_connected', return_value=True); p.start(); self.addCleanup(p.stop)

    def test_the_position_moves_on_by_the_files_age(self):
        a.private_json(self.path('control-music.json'), {'connected': True, 'title': 'Bad Habit', 'playing': True, 'at': 10000, 'length': 200000})
        self.age('control-music.json', 6)
        self.assertAlmostEqual(a.control_music_now()['at'], 16000, delta=600)

    def test_a_song_not_heard_about_for_half_a_minute_is_dropped(self):
        a.private_json(self.path('control-music.json'), {'connected': True, 'title': 'Old song', 'playing': True, 'at': 1, 'length': 2})
        self.age('control-music.json', a.MUSIC_STALE_SECS + 1)
        self.assertEqual(a.control_music_now(), {'connected': True})

    def test_a_disconnect_shows_at_once(self):
        with mock.patch.object(a, 'spotify_connected', return_value=False): self.assertEqual(a.control_music_now(), {'connected': False})
        self.popen.assert_not_called()


class TodayTests(Scratch):
    def test_yesterdays_calendar_file_never_fills_today(self):
        now = datetime(2026, 12, 12, 0, 42).timestamp()
        a.private_json(self.path('control-calendar.json'), [{'title': 'GKA Daily Call', 'start': now - 3600 * 9}, {'title': 'Tonight', 'start': now + 3600}])
        self.assertEqual([e['title'] for e in a.control_calendar_today(now)], ['Tonight'])


class SleepTests(Scratch):
    def test_a_mac_that_slept_mid_reading_is_not_a_problem(self):
        """11 Dec 02:09: the Mac slept at 02:02 and the stopwatch ran out 9 s after it woke."""
        real = time.time
        def slow(): time.sleep(30)
        clock = iter([real(), real() + 400])   # the wall clock jumps over the sleep; the monotonic one does not
        with mock.patch.object(a, 'CONTROL_DEADLINE', 1), mock.patch.object(a, 'control_state', side_effect=lambda: slow()), \
             mock.patch.object(a.time, 'time', side_effect=lambda: next(clock, real() + 400)):
            state = a.control_state_timed()
        self.assertTrue(state['slow']); self.assertEqual(self.problems(), [])

    def test_a_real_stall_still_is(self):
        with mock.patch.object(a, 'CONTROL_DEADLINE', 1), mock.patch.object(a, 'control_state', side_effect=lambda: time.sleep(30)):
            state = a.control_state_timed()
        self.assertTrue(state['slow']); self.assertIn('gave up after 1s', self.problems()[-1])


class NeedsALook(Scratch):
    """The red pill: only what is broken now. 22 Dec: three readings that had recovered hours before still showed as 3 problems."""
    def setUp(self):
        super().setUp(); self.now = float(int(time.time()))
        spotify = mock.patch.object(a, 'spotify_connected', return_value=True); self.spotify = spotify.start(); self.addCleanup(spotify.stop)

    def log(self, *rows):
        with open(self.path('tasks-problems.log'), 'w') as f:
            for secs, text in rows: f.write(time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(self.now - secs)) + ' ' + text + '\n')

    def last(self, name, secs, result='ok', **more):
        with open(self.path(f'control-{name}.last'), 'w') as f: json.dump({'at': self.now - secs, 'result': result, **more}, f)

    def look(self, **state): return [r['text'] for r in a.control_needs_look(self.now, state)]

    def test_her_22_december_log_is_all_well(self):
        self.log((61000, 'Control Room could not read music: TimeoutError: took longer than 15s'),
                 (60960, 'Control Room could not read markets: TimeoutError: took longer than 45s'),
                 (3000, 'Control Room could not read calendar: The calendar helper gave no answer: kept the last events.'))
        for name in ('music', 'markets', 'calendar'): self.last(name, 60)
        self.assertEqual(self.look(), [])
        d = a.control_activity(self.now)
        self.assertEqual([(i['sub'], i['tone'], i['open']) for i in d['items']], [('Working again', '', False)] * 3)   # still on the record
        self.assertEqual((d['fixed'], d['counts']['problem']), (3, 3))

    def test_a_reading_still_failing_stays(self):
        line = 'Control Room could not read calendar: no answer'
        self.log((600, line)); self.last('calendar', 10, 'The calendar helper gave no answer: kept the last events.')
        self.assertEqual(self.look(), [line])
        self.last('calendar', 700)   # the last success was before the failure
        self.assertEqual(self.look(), [line])
        self.last('calendar', 599.5)   # the same second: cannot be told apart, so not called fixed
        self.assertEqual(self.look(), [line])
        os.remove(self.path('control-calendar.last'))
        self.assertEqual(self.look(), [line])
        d = a.control_activity(self.now)
        self.assertEqual((d['items'][0]['tone'], d['items'][0]['open'], d['fixed']), ('bad', True, 0))

    def test_failing_again_after_a_recovery_counts_once(self):
        self.log((900, 'Control Room could not read markets: one'), (100, 'Control Room could not read markets: two')); self.last('markets', 100, 'Failed.')
        self.assertEqual(self.look(), ['Control Room could not read markets: two'])

    def test_a_fetch_that_could_not_start(self):
        self.log((100, 'Control Room could not start the weather fetch: OSError: x'))
        self.assertEqual(len(self.look()), 1); self.last('weather', 50); self.assertEqual(self.look(), [])

    def test_an_outage_longer_than_the_days_log(self):
        self.log((90000, 'Control Room could not read markets: boom')); self.last('markets', 30, 'Failed.', why='boom')
        self.assertEqual(self.look(), ['Control Room could not read markets: boom'])
        self.last('markets', 30, 'Offline: kept the last prices.'); self.assertEqual(self.look(), [])   # offline is not a fault

    def test_a_disconnected_spotify_is_not_a_fault(self):
        self.log((100, 'Control Room could not read music: boom')); self.last('music', 100, 'Failed.')
        self.assertEqual(len(self.look()), 1)
        self.spotify.return_value = False; self.assertEqual(self.look(), [])

    def test_parts_read_on_every_refresh(self):
        self.log((40, 'Control Room could not read tasks: boom')); self.assertEqual(self.look(), [])
        self.log(*[(s, 'Control Room could not read tasks: boom') for s in (20, 15, 10, 5)]); self.assertEqual(len(self.look()), 1)

    def test_checks_that_repeat(self):
        for text, broken, fine in (('Control Room reading gave up after 20s; showed what it had: []', 50, 70), ('Calendar heads-up check failed: x', 110, 130)):
            self.log((broken, text)); self.assertEqual(self.look(), [text])
            self.log((fine, text)); self.assertEqual(self.look(), [])

    def test_the_voice_is_fixed_once_deepgram_speaks_again(self):
        line = 'Voice: Deepgram timed out (slow or no internet), so the Mac voice spoke instead.'
        self.log((600, line)); self.assertEqual(self.look(), [line])
        with open(self.path('deepgram-usage.json'), 'w') as f: f.write('{}')
        os.utime(self.path('deepgram-usage.json'), (self.now - 700,) * 2); self.assertEqual(self.look(), [line])
        os.utime(self.path('deepgram-usage.json'), (self.now - 500,) * 2); self.assertEqual(self.look(), [])

    def test_what_cannot_be_rechecked_stays_for_the_day(self):
        self.log((90000, 'old one'), (80000, 'Not said aloud, too old by the time she was free: x'), (70000, 'Restricted buy refused: y'))
        self.assertEqual(self.look(), ['Restricted buy refused: y', 'Not said aloud, too old by the time she was free: x'])   # newest first

    def test_failed_tasks_and_red_health_lines_count_too(self):
        state = {'tasks': [{'title': 'Laptop research', 'status': 'failed', 'why': 'Blocked.', 'at': self.now - 5}, {'title': 'fine', 'status': 'done', 'at': self.now}],
                 'overview': {'health': [{'name': 'Voice', 'text': 'Mac voice for now: Deepgram refused', 'tone': 'bad'}, {'name': 'Mac', 'text': 'x', 'tone': 'warn'}]}}
        rows = a.control_needs_look(self.now, state)
        self.assertEqual([(r['kind'], r['text'], r['sub']) for r in rows], [('problem', 'Voice: Mac voice for now: Deepgram refused', ''), ('task', 'Failed: Laptop research', 'Blocked.')])
        self.log((60, 'Voice: Deepgram refused the key (HTTP 401)'))
        self.assertEqual(self.look(**state), ['Failed: Laptop research', 'Voice: Deepgram refused the key (HTTP 401)'])   # one fault, one row

    def test_the_window_gets_it(self):
        a.task_problem('Control Room could not read calendar: no answer')
        with mock.patch.object(a, 'control_system', return_value={}), mock.patch.object(a, 'control_feed', side_effect=RuntimeError('boom')):
            state = a.control_state()
        self.assertEqual({r['text'] for r in state['needsLook']}, {'Control Room could not read calendar: no answer', 'Control Room could not read feed: RuntimeError: boom'})
        self.assertNotIn('problems', state)


if __name__ == '__main__':
    unittest.main()
