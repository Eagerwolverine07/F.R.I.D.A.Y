"""Which card shows under an answer comes from the tool that really ran (Friday 2.31): fake calendar and Spotify, no network."""
import contextlib, io, json, os, unittest
from pathlib import Path
from unittest import mock

import atticus as a
from tests import scratch_dir

DAY = {'from': '2026-12-30T00:00:00-05:00', 'to': '2026-12-31T00:00:00-05:00'}
EVENT = {'id': 'e', 'title': 'Study', 'start': '2026-12-30T10:00:00-05:00', 'end': '2026-12-30T10:30:00-05:00', 'allDay': False, 'calendar': 'Home', 'calendarID': 'c', 'writable': True, 'attendees': ['x@example.com']}


class Cards(unittest.TestCase):
    def setUp(self):
        self.ask = scratch_dir(self)
        env = mock.patch.dict(os.environ, {'ATTICUS_ASK': str(self.ask)}, clear=True); env.start(); self.addCleanup(env.stop)
        sleep = mock.patch.object(a.time, 'sleep'); sleep.start(); self.addCleanup(sleep.stop)

    def sent(self):   # what the box would be told, in order
        lines = [line for f in sorted(self.ask.glob('hands-*')) for line in f.read_text().splitlines()]
        return [json.loads(line[2:]) for line in lines if line.startswith('▦ ')]


class Calendar(Cards):
    def run_tool(self, events=(EVENT,), after=None, **data):
        def backend(change, timeout=20):
            if timeout == a.CHECK_SECS: return {'events': [EVENT] if after is None else after}
            return {'events': list(events)} if change['action'] == 'list' else {'saved': True}
        with mock.patch.object(a, 'calendar_backend', side_effect=backend), mock.patch.object(a, 'ask_user', return_value='y'), mock.patch.object(a, 'wait_commit', return_value=True):
            return a.calendar_tool([json.dumps(data)])

    def test_what_was_read_is_the_card(self):
        self.assertIn('Study', self.run_tool(action='list', **DAY))
        self.assertEqual(self.sent(), [{'kind': 'calendar', 'events': [{'title': 'Study', 'start': EVENT['start'], 'end': EVENT['end'], 'allDay': False}], 'more': 0}])   # no guests, no ids

    def test_a_long_search_is_no_card_and_a_long_list_is_cut(self):
        self.run_tool(action='list', **{**DAY, 'to': '2027-03-01T00:00:00-05:00'}); self.assertEqual(self.sent(), [])
        self.run_tool(events=[EVENT] * 33, action='list', **DAY); card = self.sent()[0]
        self.assertEqual((len(card['events']), card['more']), (20, 13))

    def test_a_change_shows_only_once_the_calendar_shows_it(self):
        new = {'action': 'add', 'title': 'Study', 'start': EVENT['start'], 'end': EVENT['end'], 'sure': 'yes'}
        self.assertIn('CHECK FAILED', self.run_tool(after=[], **new)); self.assertEqual(self.sent(), [])
        self.assertIn('Checked', self.run_tool(**new)); self.assertEqual([e['title'] for e in self.sent()[0]['events']], ['Study'])

    def test_a_deleted_event_leaves_no_card(self):
        self.assertIn('Checked', self.run_tool(after=[], action='delete', query='Study', **DAY)); self.assertEqual(self.sent(), [{'kind': 'calendar', 'events': [], 'more': 0}])

    def test_an_error_or_a_background_agent_gets_none(self):
        with mock.patch.object(a, 'calendar_backend', return_value={'error': 'busy'}), mock.patch.object(a, 'wait_commit', return_value=True): a.calendar_tool([json.dumps({'action': 'list', **DAY})])
        with mock.patch.dict(os.environ, {'ATTICUS_AGENT': 'x'}): self.run_tool(action='list', **DAY)
        self.assertEqual(self.sent(), [])


def playing(uri, on=True, at=1000, **more):
    return {'is_playing': on, 'progress_ms': at, 'item': {'uri': uri, 'name': uri.split(':')[-1].title(), 'artists': [{'name': 'Taylor Swift'}], 'duration_ms': 200000, 'album': {}}, **more}


class Songs(Cards):
    def card(self, ask, *readings, action='ok'):
        left = list(readings)
        api = lambda method, path, *rest, **k: left.pop(0) if len(left) > 1 else left[0]
        with mock.patch.object(a, 'spotify_connected', return_value=True), mock.patch.object(a, 'spotify_api', side_effect=api) as calls, mock.patch.object(a, 'control_music_action', return_value=action) as press:
            return a.song_card(ask), calls.call_count, [c.args[0] for c in press.call_args_list]

    def test_playing_a_song_marks_it_for_a_card(self):
        with mock.patch.object(a, 'spotify_connected', return_value=True), mock.patch.object(a, 'spotify_find', return_value=('spotify:track:lover', 'Lover')), mock.patch.object(a, 'spotify_play', return_value={'type': 'Computer'}):
            self.assertIn('Playing Lover', a.play('Lover'))
        self.assertEqual(self.sent(), [{'kind': 'song', 'uri': 'spotify:track:lover'}])

    def test_so_does_the_quick_way(self):
        done = a.subprocess.CompletedProcess([], 0, 'playing', '')
        for connected, cards in ((True, [{'kind': 'song', 'uri': 'spotify:track:lover'}]), (False, [])):   # without Spotify's own sign-in there is nothing to show
            for f in self.ask.glob('hands-*'): f.unlink()
            with mock.patch.object(a, 'spotify_connected', return_value=connected), mock.patch.object(a, 'spotify_item', return_value=('spotify:track:lover', 'Lover')), mock.patch.object(a, 'osa', return_value='Finder'), \
                    mock.patch.object(a.subprocess, 'run', return_value=done), mock.patch.object(a, 'preview_app'): a.play('Lover', False)
            self.assertEqual(self.sent(), cards)

    def test_it_waits_for_the_song_that_was_asked_for(self):
        old, new = playing('spotify:track:old'), playing('spotify:track:lover')
        card, looks, _ = self.card('spotify:track:lover', old, old, new); self.assertEqual((card['title'], looks), ('Lover', 3))
        self.assertEqual(self.card('spotify:track:lover', old)[:2], ({}, 8))   # never the song before it
        self.assertEqual(self.card('spotify:playlist:mix', playing('spotify:track:x', context={'uri': 'spotify:playlist:mix'}))[0]['title'], 'X')
        self.assertEqual(self.card('', old)[0]['title'], 'Old')

    def test_the_buttons_show_what_changed(self):
        old, new = playing('spotify:track:old', at=90000), playing('spotify:track:lover')
        card, _, pressed = self.card('next', old, old, new); self.assertEqual((card['title'], pressed), ('Lover', ['next']))
        card, looks, _ = self.card('previous', old, old, playing('spotify:track:old', at=10)); self.assertEqual((card['at'], looks), (10, 3))   # back to its start counts
        self.assertFalse(self.card('toggle', old, old, playing('spotify:track:old', on=False))[0]['playing'])
        self.assertEqual(self.card('next', old, action='Spotify did not do it: 403')[0], {'why': 'Spotify did not do it: 403'})

    def test_only_a_spotify_address_or_a_button_is_taken(self):
        for ask in ('rm -rf', 'https://x', 'seek', '--x', 'spotify:a b:c'): self.assertEqual(self.card(ask, playing('spotify:track:x'))[:2], ({}, 0), ask)
        with mock.patch.object(a, 'spotify_connected', return_value=True), mock.patch.object(a, 'spotify_api', side_effect=a.SpotifyError(500, 'down')): self.assertIn('did not answer', a.song_card('')['why'])
        with mock.patch.object(a, 'spotify_connected', return_value=False): self.assertEqual(a.song_card(''), {})


class Wire(Cards):
    def test_the_relay_passes_a_card_on(self):
        a.card({'kind': 'song', 'uri': ''})
        out, ended = io.StringIO(), mock.Mock(ask=str(self.ask), answered=False); ended.poll.return_value = 0   # her process has ended: what it left behind still goes out
        with contextlib.redirect_stdout(out): a.relay(ended)
        self.assertEqual(out.getvalue().strip(), '▦ {"kind": "song", "uri": ""}')

    def test_a_command_run_by_hand_prints_no_card(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(out): a.card({'kind': 'song'})
        self.assertEqual(out.getvalue(), '')
        with mock.patch.dict(os.environ, {'ATTICUS_LIVE': '1'}, clear=True), contextlib.redirect_stdout(out): a.card({'kind': 'song'})   # said while still talking: the app reads it from here
        self.assertEqual(out.getvalue(), '▦ {"kind": "song"}\n')


if __name__ == '__main__':
    unittest.main()
