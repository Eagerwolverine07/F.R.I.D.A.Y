"""Calendar heads-ups (Phase 3, step 3): about 10 minutes before each timed event, "Boss, X starts in 10 minutes."

The calendar is the copy the Control Room already keeps (control-calendar.json); the app's agent manager now starts that
background read itself every few minutes, so heads-ups come with the Control Room closed. Each event is warned about once,
also across restarts; never from a stale copy (a moved or deleted event); never for all-day items; not while she is already
on a call; and a heads-up held back (away, full screen) is dropped once the event begins. Scratch folders and fake clocks only."""
import json, os, time, unittest
from pathlib import Path
from unittest.mock import patch

import atticus
from tests import test_agents as fixture

SOURCE = (Path(__file__).resolve().parent.parent / 'atticus.py').read_text()
FREE = {'action': 'box', 'busy': False, 'typing': False, 'listening': False, 'quiet': False, 'hold': ''}
T0 = float(int(time.time()))   # now: held lines are judged against the real clock


class WhenDue(unittest.TestCase):
    def due(self, events, now=T0, warned=None): return atticus.headsups_due(events, now, 600, warned or {})

    def test_ten_minutes_before_it_is_said_with_the_title(self):
        [(key, line, start)] = self.due([{'title': 'Recruiter Screen with AlphaSense', 'start': T0 + 600}])
        self.assertEqual(line, 'Boss, Recruiter Screen with AlphaSense starts in 10 minutes.')
        self.assertEqual(start, T0 + 600)

    def test_not_yet_too_late_or_all_day(self):
        self.assertEqual(self.due([{'title': 'A', 'start': T0 + 601}, {'title': 'B', 'start': T0}, {'title': 'C', 'start': T0 - 60},
                                   {'title': 'D', 'start': T0 + 300, 'allDay': True}]), [])

    def test_a_minute_reads_as_speech(self):
        self.assertEqual(self.due([{'title': 'GKA Daily Call', 'start': T0 + 50}])[0][1], 'Boss, GKA Daily Call starts in a minute.')

    def test_warned_once_but_a_moved_event_is_new(self):
        [(key, _, _)] = self.due([{'title': 'GKA Daily Call', 'start': T0 + 300}])
        self.assertEqual(self.due([{'title': 'GKA Daily Call', 'start': T0 + 300}], warned={key: T0}), [])
        self.assertEqual(len(self.due([{'title': 'GKA Daily Call', 'start': T0 + 500}], warned={key: T0})), 1)

    def test_broken_entries_are_skipped_not_fatal(self):
        self.assertEqual(self.due([None, 'x', {'title': 'A'}, {'start': 'soon'}]), [])
        self.assertEqual(self.due({'not': 'a list'}), [])
        self.assertEqual(self.due([{'title': '  ', 'start': T0 + 60}])[0][1], 'Boss, Your event starts in a minute.')

    def test_two_events_come_in_time_order(self):
        lines = [d[1] for d in self.due([{'title': 'Later', 'start': T0 + 500}, {'title': 'Sooner', 'start': T0 + 200}])]
        self.assertEqual([l.split()[1] for l in lines], ['Sooner', 'Later'])


class FromTheManager(unittest.TestCase):
    setUp_agents = fixture.AgentTests.setUp

    def setUp(self):
        self.setUp_agents()
        self.manager.headsups = True
        patcher = patch.object(atticus, 'background_refresh_soon', return_value=True)
        self.refresh = patcher.start(); self.addCleanup(patcher.stop)   # never patch.stopall: it would also undo the suite's own guards

    def says(self): return [e['line'] for e in self.events if e.get('event') == 'say']

    def calendar(self, events, age=0, now=T0):
        path = Path(atticus.DIR, 'control-calendar.json'); path.write_text(json.dumps(events)); os.utime(path, (now - age, now - age))

    def voice(self):
        path = Path(atticus.DIR, 'activity.jsonl')
        return [r for r in map(json.loads, path.read_text().splitlines()) if r.get('kind') == 'voice'] if path.exists() else []

    def test_said_once_the_box_is_free_and_only_once(self):
        self.manager.command(FREE); self.calendar([{'title': 'GKA Daily Call', 'start': T0 + 600}])
        self.manager.calendar_headsups(now=T0)
        self.manager.calendar_headsups(now=T0 + 30)
        self.assertEqual(self.says(), ['Boss, GKA Daily Call starts in 10 minutes.'])

    def test_a_restart_does_not_say_it_again(self):
        self.manager.command(FREE); self.calendar([{'title': 'GKA Daily Call', 'start': T0 + 600}])
        self.manager.calendar_headsups(now=T0)
        again = atticus.Agents(emit=lambda e: self.events.append(e), launch=lambda r: None); self.addCleanup(again.close)
        again.command(FREE); again.calendar_headsups(now=T0 + 60)
        self.assertEqual(len(self.says()), 1)

    def test_a_stale_copy_warns_about_nothing_and_asks_for_a_fresh_one(self):
        self.manager.command(FREE); self.calendar([{'title': 'Deleted call', 'start': T0 + 600}], age=atticus.HEADSUP_STALE_SECS + 1)
        self.manager.calendar_headsups(now=T0)
        self.assertEqual(self.says(), []); self.refresh.assert_called_with('calendar')

    def test_a_fresh_copy_is_not_fetched_again(self):
        self.calendar([], age=60); self.manager.calendar_headsups(now=T0)
        self.refresh.assert_not_called()

    def test_with_no_copy_at_all_it_starts_the_first_read(self):
        self.manager.calendar_headsups(now=T0)
        self.refresh.assert_called_with('calendar')

    def test_already_on_a_call_it_is_written_down_not_said(self):
        self.manager.command({**FREE, 'hold': 'on a call (Zoom)'}); self.calendar([{'title': 'Recruiter Screen', 'start': T0 + 300}])
        self.manager.calendar_headsups(now=T0); self.manager.command(FREE)
        self.assertEqual(self.says(), [])
        [line] = self.voice()
        self.assertEqual((line['text'], line['why']), ('Not said: Boss, Recruiter Screen starts in 5 minutes.', 'already on a call (Zoom)'))

    def test_held_while_away_and_dropped_once_the_event_begins(self):
        self.manager.command({**FREE, 'hold': 'away from the Mac'})
        now = time.time(); self.calendar([{'title': 'Recruiter Screen', 'start': now + 300}], now=now)
        self.manager.calendar_headsups(now=now)
        self.assertEqual(len(self.manager.says), 1)
        with self.manager.lock: self.manager.says[0][2] = time.time() - 1   # the event has begun
        self.manager.command(FREE)
        self.assertEqual(self.says(), [])
        [line] = self.voice()
        self.assertEqual(line['why'], 'the event began while she waited (away from the Mac)')

    def test_back_from_full_screen_in_time_it_is_said(self):
        self.manager.command({**FREE, 'hold': 'in a full-screen app'})
        now = time.time(); self.calendar([{'title': 'Recruiter Screen', 'start': now + 300}], now=now)
        self.manager.calendar_headsups(now=now); self.manager.command(FREE)
        self.assertEqual(self.says(), ['While you were in full screen, boss: Recruiter Screen starts in 5 minutes.'])

    def test_switched_off_reads_nothing(self):
        self.prefs['headsUpMinutes'] = 0
        self.calendar([{'title': 'GKA Daily Call', 'start': T0 + 600}]); self.manager.command(FREE)
        self.manager.calendar_headsups(now=T0)
        self.assertEqual(self.says(), []); self.refresh.assert_not_called()
        os.remove(Path(atticus.DIR, 'control-calendar.json')); self.manager.calendar_headsups(now=T0)
        self.refresh.assert_not_called()   # off means the calendar is not read in the background at all

    def test_a_different_lead_time_is_kept(self):
        self.prefs['headsUpMinutes'] = 5; self.manager.command(FREE)
        self.calendar([{'title': 'GKA Daily Call', 'start': T0 + 400}]); self.manager.calendar_headsups(now=T0)
        self.assertEqual(self.says(), [])
        self.calendar([{'title': 'GKA Daily Call', 'start': T0 + 400}], now=T0 + 100); self.manager.calendar_headsups(now=T0 + 100)
        self.assertEqual(self.says(), ['Boss, GKA Daily Call starts in 5 minutes.'])

    def test_a_broken_record_file_does_not_stop_heads_ups(self):
        Path(atticus.DIR, 'calendar-headsups.json').write_text('{oops')
        self.manager.command(FREE); self.calendar([{'title': 'GKA Daily Call', 'start': T0 + 600}])
        self.manager.calendar_headsups(now=T0)
        self.assertEqual(len(self.says()), 1)

    def test_tick_runs_it_only_in_the_apps_own_manager(self):
        self.calendar([{'title': 'GKA Daily Call', 'start': time.time() + 300}]); self.manager.command(FREE)
        self.manager.headsups = False; self.manager.tick()
        self.assertEqual(self.says(), [])
        self.manager.headsups = True; self.manager.tick()
        self.assertEqual(self.says(), ['Boss, GKA Daily Call starts in 5 minutes.'])
        self.assertTrue('manager = Agents(headsups=True)' in SOURCE, 'agents_service must start heads-ups')   # not assertIn: it would print the whole file

    def test_a_failing_check_is_written_down(self):
        self.manager.command(FREE)
        with patch.object(self.manager, 'calendar_headsups', side_effect=RuntimeError('boom')): self.manager.tick()
        self.assertIn('Calendar heads-up check failed: RuntimeError: boom', Path(atticus.DIR, 'tasks-problems.log').read_text())


class AWholeDayReplayed(unittest.TestCase):
    """A day of events on a fake clock, checked every 30 s like the app: each warned once, 9.5 to 10 minutes before."""
    setUp_agents = fixture.AgentTests.setUp

    def setUp(self):
        self.setUp_agents(); self.manager.headsups = True
        patcher = patch.object(atticus, 'background_refresh_soon', return_value=True); patcher.start(); self.addCleanup(patcher.stop)

    def test_every_event_once_and_on_time(self):
        day = T0 - T0 % 86400
        events = [{'title': f'Event {h:02d}{m:02d}', 'start': day + h * 3600 + m * 60} for h, m in ((1, 15), (9, 0), (13, 30), (13, 40), (22, 5))]
        events.append({'title': 'Birthday', 'start': day + 8 * 3600, 'allDay': True})
        said = {}
        self.manager.command(FREE)
        self.manager.emit = lambda e: said.setdefault(e.get('line'), clock) if e.get('event') == 'say' else None
        for clock in range(int(day), int(day + 86400), 30):
            path = Path(atticus.DIR, 'control-calendar.json'); path.write_text(json.dumps(events)); os.utime(path, (clock, clock))
            with patch.object(atticus.time, 'time', return_value=clock): self.manager.calendar_headsups(now=clock)
        self.assertEqual(len(said), 5, list(said))   # 13:30 and 13:40 are 10 minutes apart: each gets its own line
        for e in events[:5]:
            hit = [at for line, at in said.items() if e['title'] in line]
            self.assertEqual(len(hit), 1, e['title'])
            self.assertTrue(570 <= e['start'] - hit[0] <= 600, (e['title'], e['start'] - hit[0]))
        self.assertFalse(any('Birthday' in l for l in said))
