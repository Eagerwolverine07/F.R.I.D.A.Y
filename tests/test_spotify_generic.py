"""F.R.I.D.A.Y: "play some music" resumes or shuffles Liked Songs; it never searches Spotify for the words "recently played"."""
import importlib.util, os, sys, tempfile, unittest
from unittest import mock

os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_spg', os.path.join(os.path.dirname(__file__), '..', 'atticus.py'))
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
MAC = {'id': 'mac', 'type': 'Computer', 'name': 'MacBook'}
SONG = {'name': 'Bad Habit', 'artists': [{'name': 'Steve Lacy'}]}


class Api:
    """A fake Spotify: records calls, answers player state."""
    def __init__(self, playing=False, item=None, resume_ok=True, item_after=SONG):
        self.calls, self.playing, self.item, self.resume_ok, self.item_after = [], playing, item, resume_ok, item_after
    def __call__(self, method, path, data=None, query=None):
        self.calls.append((method, path))
        if path == '/me/player': return {'is_playing': self.playing, 'item': self.item} if self.item else None
        if path == '/me/player/play' and data is None:
            if not self.resume_ok: raise a.SpotifyError(404, 'no context')
            self.item, self.playing = self.item_after, True
        return None


class GenericMusicTests(unittest.TestCase):
    def run_with(self, api):
        with mock.patch.object(a, 'spotify_api', api), mock.patch.object(a, 'spotify_device', return_value=MAC), \
             mock.patch.object(a, 'spotify_find', return_value=('spotify:user:me:collection', 'your Liked Songs')) as find, \
             mock.patch.object(a, 'spotify_play') as play, mock.patch.object(a.time, 'sleep'):
            return a.spotify_resume(), find, play

    def test_phrases(self):
        for words in ('music', 'some music', 'recently played', 'my recently played music', 'something', 'my music',
                      'what i was listening to', 'some good music on spotify'):
            self.assertTrue(a.GENERIC_MUSIC.fullmatch(words), words)
        for words in ('bad habit', 'music by drake', 'lofi music', 'something by taylor swift', 'unc music'):
            self.assertFalse(a.GENERIC_MUSIC.fullmatch(words), words)

    def test_resumes_where_you_left_off(self):
        out, find, play = self.run_with(Api(item=SONG))
        self.assertEqual(out, 'Picking up where you left off: Bad Habit by Steve Lacy.'); find.assert_not_called()

    def test_already_playing(self):
        out, _, _ = self.run_with(Api(playing=True, item=SONG))
        self.assertEqual(out, 'Already playing Bad Habit by Steve Lacy.')

    def test_nothing_to_resume_shuffles_liked_songs(self):
        api = Api(resume_ok=False)
        out, find, play = self.run_with(api)
        self.assertEqual(out, 'Shuffling your Liked Songs.')
        play.assert_called_once_with('spotify:user:me:collection'); self.assertIn(('PUT', '/me/player/shuffle'), api.calls)

    def test_play_never_searches_generic_words(self):
        with mock.patch.object(a, 'spotify_connected', return_value=True), mock.patch.object(a, 'spotify_resume', return_value='ok') as resume, \
             mock.patch.object(a, 'spotify_find') as find:
            self.assertEqual(a.play('recently played'), 'ok'); self.assertEqual(a.play('Some music.'), 'ok')
        find.assert_not_called(); self.assertEqual(resume.call_count, 2)

    def test_a_stray_code_after_play_is_a_yes(self):
        def answer(raw):
            reply = mock.MagicMock(); reply.__enter__.return_value.read.return_value = raw
            return mock.patch.object(a.urllib.request, 'urlopen', return_value=reply)
        with answer(b'AAABm3Zk-not-json'):
            self.assertIsNone(a.http_json('https://x/me/player/play', 'PUT'))
            for method in ('GET', 'POST'):
                with self.assertRaises(ValueError): a.http_json('https://x', method, {})
        with answer(b'{"a": 1}'): self.assertEqual(a.http_json('https://x', 'PUT'), {'a': 1})
        with answer(b''): self.assertIsNone(a.http_json('https://x', 'PUT'))

    def test_a_failed_play_music_is_written_down_and_never_scans_for_a_playlist(self):
        with mock.patch.object(a, 'spotify_connected', return_value=True), mock.patch.object(a, 'spotify_resume', side_effect=ValueError('odd answer')), \
             mock.patch.object(a, 'spotify_item', side_effect=AssertionError('looked for a playlist')) as scan, mock.patch.object(a, 'task_problem') as problem:
            self.assertIsNone(a.play('music', anything=False)); self.assertIsNone(a.play('Some music.'))
            scan.assert_not_called(); self.assertIn('odd answer', problem.call_args.args[0])
            with mock.patch.object(a, 'spotify_find', side_effect=OSError()): scan.side_effect = None; scan.return_value = None; a.play('unc music', anything=False)
            scan.assert_called_once()

    def test_voice_command_is_instant(self):
        with mock.patch.object(a, 'spotify_connected', return_value=True), mock.patch.object(a, 'spotify_resume', return_value='ok'):
            for phrase in ('play some music', 'play music', 'put on some music please', 'can you play something'):
                self.assertEqual(a.spotify_quick(phrase), 'ok', phrase)
            self.assertNotEqual(a.spotify_quick('play unc music'), 'ok')
        self.assertTrue(a.QUICK_HINT.search('play some music'))


if __name__ == '__main__':
    unittest.main()


class NoDeviceTests(unittest.TestCase):
    """What used to happen: 18 seconds of looking for a Spotify device, then silence. Now she drives the app itself and says so."""

    def setUp(self):
        self.runs = []
        p = mock.patch.object(a, 'spotify_connected', return_value=True); p.start(); self.addCleanup(p.stop)

    def osascript(self, out='', code=0, err=''):
        def run(cmd, **kw):
            self.runs.append(cmd)
            if cmd[0] == 'osascript': return __import__('subprocess').CompletedProcess(cmd, code, out, err)
            return __import__('subprocess').CompletedProcess(cmd, 0, '', '')
        return mock.patch.object(a.subprocess, 'run', side_effect=run)

    def test_it_gives_up_looking_for_a_device_in_about_five_seconds(self):
        clock = iter([0, 1, 2, 3, 4, 5, 6, 7, 8])
        with mock.patch.object(a, 'spotify_api', return_value={'devices': []}), mock.patch.object(a.time, 'sleep'), \
             mock.patch.object(a.subprocess, 'Popen'), mock.patch.object(a.time, 'monotonic', side_effect=lambda: next(clock)):
            with self.assertRaises(a.SpotifyError) as caught: a.spotify_device()
        self.assertEqual(caught.exception.status, 404)

    def test_it_starts_spotify_once_not_on_every_turn_of_the_loop(self):
        clock = iter([0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
        with mock.patch.object(a, 'spotify_api', return_value={'devices': []}), mock.patch.object(a.time, 'sleep'), \
             mock.patch.object(a.subprocess, 'Popen') as popen, mock.patch.object(a.time, 'monotonic', side_effect=lambda: next(clock)):
            with self.assertRaises(a.SpotifyError): a.spotify_device()
        self.assertEqual(popen.call_count, 1)
        self.assertEqual(popen.call_args[0][0], ['open', '-g', '-a', 'Spotify'])   # in the background: it must not steal the screen

    def test_the_spotify_app_plays_when_no_device_answers(self):
        with mock.patch.object(a, 'spotify_device', side_effect=a.SpotifyError(404, 'no Spotify device is open')), \
             self.osascript(out='Bad Habit by Steve Lacy\n'):
            self.assertEqual(a.spotify_resume(), 'Playing Bad Habit by Steve Lacy.')
        self.assertEqual(self.runs[0][0], 'osascript'); self.assertIn('tell application "Spotify"', self.runs[0][2])

    def test_if_the_app_had_nothing_queued_it_waits_for_the_device_it_just_woke(self):
        with mock.patch.object(a, 'spotify_device', side_effect=[a.SpotifyError(404, 'x'), MAC]) as device, \
             self.osascript(out=''), mock.patch.object(a, 'spotify_api', Api(item=SONG)), mock.patch.object(a.time, 'sleep'):
            self.assertEqual(a.spotify_resume(), 'Picking up where you left off: Bad Habit by Steve Lacy.')
        self.assertEqual(device.call_args_list[-1], mock.call(budget=12))   # Spotify is awake now, so wait longer this time

    def test_she_says_so_instead_of_going_quiet(self):
        with mock.patch.object(a, 'spotify_resume', side_effect=a.SpotifyError(404, 'no Spotify device is open')):
            said = a.spotify_quick('play some music')
        self.assertEqual(said, 'Spotify would not start. Open Spotify, play anything once, then ask me again.')

    def test_a_mac_that_blocks_automation_is_explained(self):
        with mock.patch.object(a, 'spotify_device', side_effect=a.SpotifyError(404, 'x')), \
             self.osascript(code=1, err='execution error: Not authorized to send Apple events (-1743)'):
            said = a.spotify_quick('play some music')
        self.assertIn('System Settings > Privacy & Security > Automation', said); self.assertTrue(said.endswith('then ask me again.'))

    def test_a_dictation_that_stops_short_still_plays(self):
        for words in ('some music on', 'music on', 'my usual on', 'some music on spotify'):
            self.assertTrue(a.GENERIC_MUSIC.fullmatch(words), words)
        for words in ('the news on', 'bad habit on', 'the radio on'):
            self.assertFalse(a.GENERIC_MUSIC.fullmatch(words), words)

    def test_a_broken_osascript_never_takes_the_ask_down(self):
        for problem in (OSError('no osascript'), __import__('subprocess').TimeoutExpired('osascript', 25)):
            with mock.patch.object(a.subprocess, 'run', side_effect=problem):
                self.assertEqual(a.spotify_app_play(), '')
