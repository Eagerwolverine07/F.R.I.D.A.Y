"""When a background task ends, F.R.I.D.A.Y says so out loud: "Done, boss." and what it did, or that it did not finish and why.

Amber's agents work on their own; before this a finish was only a chime and a chip, and a failure was silent unless she
looked. Scratch folders and a fake worker only; the Swift side is checked by reading its source (it compiles on the Mac)."""
import json, re, time, unittest
from pathlib import Path
from unittest.mock import patch

import atticus
from tests import test_agents as fixture   # a module, not the class: importing the class would run all its tests here too

SWIFT = (Path(__file__).resolve().parent.parent / 'Atticus.swift').read_text()


class TheLine(unittest.TestCase):
    def test_done_says_done_boss_and_the_first_sentence_without_links(self):
        line = atticus.announce_line({'status': 'done', 'title': 'Tidy Downloads',
                                      'summary': 'Moved **12 files** into folders, see https://x.example/a. Also emptied 3 duplicates.'})
        self.assertEqual(line, 'Done, boss. Moved 12 files into folders, see.')
        self.assertNotIn('http', line)

    def test_done_with_an_empty_or_bare_summary_names_the_task(self):
        for summary in ('', 'Done', 'Done.', None):
            self.assertEqual(atticus.announce_line({'status': 'done', 'title': 'Tidy Downloads', 'summary': summary}),
                             'Done, boss. Tidy Downloads is finished.')

    def test_a_long_summary_is_cut_on_a_word(self):
        line = atticus.announce_line({'status': 'done', 'title': 't', 'summary': 'word ' * 100})
        self.assertLess(len(line), 190); self.assertTrue(line.endswith('word…'))

    def test_failed_says_it_did_not_finish_and_why(self):
        line = atticus.announce_line({'status': 'failed', 'title': 'Morning briefing', 'step': 'Claude is signed out. Sign in again in Claude.'})
        self.assertEqual(line, "Boss, Morning briefing didn't finish. Claude is signed out.")

    def test_a_long_next_step_is_said_whole(self):
        step = ("macOS didn't let me save into › var › folders › bm › 9vksbth158x8tmnsmpgjbdwm0000gn › T › Resumes, "
                "so allow Atticus under System Settings, Privacy and Security, Files and Folders.")   # as long as it was on her Mac
        self.assertGreater(len(step), 170)
        self.assertTrue(atticus.announce_line({'status': 'failed', 'title': 'Resume: AE', 'step': step}).endswith('Files and Folders.'))

    def test_other_states_say_nothing(self):
        for status in ('running', 'needs-you', 'stopped', 'queued'):
            self.assertEqual(atticus.announce_line({'status': status, 'title': 'x', 'summary': 'y'}), '')


class Announced(unittest.TestCase):
    setUp, until, prepare = fixture.AgentTests.setUp, fixture.AgentTests.until, fixture.AgentTests.prepare
    FREE = {'action': 'box', 'busy': False, 'typing': False, 'listening': False, 'quiet': False}

    def pings(self):
        return [e['agent'] for e in self.events if e.get('event') == 'ping']

    def test_a_finish_carries_done_boss_once_the_box_is_free(self):
        row = self.prepare('DONE fixture'); self.manager.start(row['id']); self.until(lambda: row['status'] == 'done')
        self.assertEqual(self.pings(), [])   # held while she is busy, so it never talks over her
        self.manager.command(self.FREE)
        self.assertEqual([p['announce'] for p in self.pings()], ['Done, boss. Finished the task.'])

    def test_a_failure_is_announced_too(self):
        self.manager.command(self.FREE)
        row = self.prepare('FAIL fixture')
        self.manager.start(row['id']); self.until(lambda: row['status'] == 'failed')
        self.until(lambda: len(self.pings()) == 1)
        said = self.pings()[0]['announce']
        self.assertTrue(said.startswith("Boss, ") and "didn't finish." in said, said)

    def test_switched_off_it_stays_quiet(self):
        self.prefs['announceDone'] = False; self.manager.command(self.FREE)
        row = self.prepare('DONE fixture'); self.manager.start(row['id']); self.until(lambda: len(self.pings()) == 1)
        self.assertEqual(self.pings()[0]['announce'], '')

    def test_old_news_is_not_spoken(self):
        row = self.prepare('DONE fixture'); self.manager.start(row['id']); self.until(lambda: row['status'] == 'done')
        with self.manager.lock: row['ended'] = time.time() - atticus.ANNOUNCE_FRESH - 5
        self.manager.command(self.FREE)
        self.assertEqual([p['announce'] for p in self.pings()], [''])
        self.assertTrue(row['announce'])   # the saved row keeps it; only the spoken copy is emptied

    def test_announced_once_even_after_more_box_messages(self):
        self.manager.command(self.FREE)
        row = self.prepare('DONE fixture'); self.manager.start(row['id']); self.until(lambda: len(self.pings()) == 1)
        self.manager.command(self.FREE); self.manager.command(self.FREE)
        self.assertEqual(len(self.pings()), 1)


class SwiftSpeaksIt(unittest.TestCase):
    def test_the_ping_handler_speaks_the_line_unless_quiet(self):
        handler = SWIFT[SWIFT.index('} else if kind == "ping" {'):]
        handler = handler[:handler.index('} else if kind == "steered"')]
        self.assertIn('row["announce"] as? String', handler)
        self.assertRegex(handler, r'if quiet \{ send\(\["action":"unsaid"')   # in a meeting or share it is written down, not spoken
        self.assertIn('app.announce(line)', handler)

    def test_announce_waits_while_she_is_talking_listening_or_hearing_an_answer(self):
        body = SWIFT[SWIFT.index('func announce(_ line: String'):]
        body = body[:body.index('func linger(')]
        for busy in ('busy', 'engine.isRunning', 'voice?.isRunning', 'studioPending', 'fillerPlayer.playing'):
            self.assertIn(busy, body)
        self.assertRegex(body, r'asyncAfter.*announce\(line')
        self.assertIn('speak(line)', body)


if __name__ == '__main__':
    unittest.main()
