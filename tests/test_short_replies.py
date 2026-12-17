"""Short spoken replies to short tasks: in voice mode, a task that worked is confirmed in one sentence, not 40-55 words.
The examples are her own replies from log.jsonl (Nov 16 to Dec 11), with her address swapped for an example one."""
import io, json, os, sys, unittest
from unittest.mock import Mock, patch

import atticus

MAIL = 'someone@example.com'
# (what she heard, what she should hear)
HER_LOG = [
    ('Added "Follow up with Sean Merkel" to your calendar for next Wednesday, December 9, at 11:00 AM, and it\'s confirmed in your Google calendar. '
     'I set it to one hour since you didn\'t give a length, so tell me if you want it shorter.',
     'Added "Follow up with Sean Merkel" to your calendar for next Wednesday, December 9, at 11:00 AM.'),
    (f'I added "Avengers Doomsday" to your calendar for Sunday, December 20, 2026, at 11:35 AM, and it\'s saved in {MAIL}. '
     'I set it to last one hour since you didn\'t give an end time, so tell me if you want it longer or shorter.',
     'I added "Avengers Doomsday" to your calendar for Sunday, December 20, 2026, at 11:35 AM.'),
    (f'I\'ve added "Call with Dylan Risley Optra" to today\'s calendar at 3:30 PM Eastern, on your {MAIL} calendar. '
     'I set it to 30 minutes since you didn\'t give an end time, so tell me if you want it longer.',
     'I\'ve added "Call with Dylan Risley Optra" to today\'s calendar at 3:30 PM Eastern.'),
    ('Done, boss. "School event" is on your calendar tomorrow, December 1, from 4:15 to 6:00 PM. I read the times as Eastern, so tell me if you meant a different zone.',
     'Done, boss. "School event" is on your calendar tomorrow, December 1, from 4:15 to 6:00 PM.'),
    ('Done, boss. "Call with Jacob at Grifana Labs" is on your calendar for tomorrow, Thursday December 10, from 2:00 to 3:00 PM Eastern. '
     'I set a one-hour length because you didn\'t give an end time.',
     'Done, boss. "Call with Jacob at Grifana Labs" is on your calendar for tomorrow, Thursday December 10, from 2:00 to 3:00 PM Eastern.'),
    # a real warning (two events overlap) is news, not housekeeping: it stays, and so does its paragraph break
    ('Added "Call with Patrick Lass (Dscout)" to your Gmail calendar for tomorrow, Saturday, December 12, 2:00 to 2:30 PM Eastern. '
     'I set the 30-minute length myself because the chat didn\'t give one.\n\n'
     'Heads up: your Málaga vs FC Barcelona event runs 12:30 to 2:30 PM Eastern the same day, so it overlaps the call.',
     'Added "Call with Patrick Lass (Dscout)" to your Gmail calendar for tomorrow, Saturday, December 12, 2:00 to 2:30 PM Eastern.\n\n'
     'Heads up: your Málaga vs FC Barcelona event runs 12:30 to 2:30 PM Eastern the same day, so it overlaps the call.'),
]
# already short, or every sentence carries something she needs: left exactly as written
UNTOUCHED = [
    'Playing your Unc music playlist on Spotify now, boss.',
    'Done, boss. The Patrick Lass call is now Friday, December 11, 2:00 to 2:30 PM Eastern, moved from Saturday.',
    'I\'ve opened a map of the United States in Apple Maps, boss. I didn\'t check the window itself, so it may still be loading.',
    'Boss, I\'ve paused the music, and Spotify now reports it as paused. I didn\'t start anything new, so tell me if you want a song to play next.',
    'Added it for Friday. Your appointment with Aspa is Tuesday, November 24, so tell me if you meant a different Friday.',
    'All 12 roles have a link. Here they are:\n\n1. SDR - Starrez: https://example.com/a\n2. BDR - Blackduck: https://example.com/b',
    'The "good" is an older English sense of "holy" or "pious."',
]


def words(text): return len(text.split())


class ForTheEarTests(unittest.TestCase):
    def test_her_calendar_confirmations_come_down_to_the_result(self):
        for heard, expected in HER_LOG:
            with self.subTest(heard=heard[:50]):
                self.assertEqual(atticus.for_the_ear(heard), expected)
                self.assertNotIn('@', atticus.for_the_ear(heard))   # an email address is never read aloud
        # across her log these went from 41 words on average to 22
        before, after = sum(words(h) for h, _ in HER_LOG), sum(words(atticus.for_the_ear(h)) for h, _ in HER_LOG)
        self.assertLessEqual(after, before * 0.6, (before, after))

    def test_replies_with_nothing_extra_are_left_exactly_as_written(self):
        for reply in UNTOUCHED:
            with self.subTest(reply=reply[:50]):
                self.assertEqual(atticus.for_the_ear(reply), reply)

    def test_the_first_sentence_is_never_dropped_and_the_reply_is_never_empty(self):
        self.assertEqual(atticus.for_the_ear('I set it to one hour since you didn\'t give a length.'), 'I set it to one hour since you didn\'t give a length.')
        self.assertEqual(atticus.for_the_ear('Tell me if you want it longer.'), 'Tell me if you want it longer.')
        lead = 'I set the call to 30 minutes because you didn\'t give an end time. It\'s on your calendar at 3 PM.'
        self.assertEqual(atticus.for_the_ear(lead), lead)   # here the "housekeeping" is the result itself
        self.assertEqual(atticus.for_the_ear(''), '')


class VoiceReplyTests(unittest.TestCase):
    LONG, SHORT = HER_LOG[0]

    def reply(self, prefs, did_action=True, worked=True):
        with patch.object(atticus, 'pref', side_effect=lambda k, d: prefs.get(k, d)):
            return atticus.voice_reply(self.LONG, did_action, worked)

    def test_only_a_spoken_task_that_worked_is_shortened(self):
        self.assertEqual(self.reply({}), self.SHORT)   # her settings: voice mode on, voice input
        self.assertEqual(self.reply({'voiceMode': True, 'input': 'voice'}), self.SHORT)
        self.assertEqual(self.reply({'input': 'type'}), self.LONG)   # typed asks are read, not heard: full text
        self.assertEqual(self.reply({'voiceMode': False}), self.LONG)
        self.assertEqual(self.reply({}, did_action=False), self.LONG)   # a plain answer to a question is not a task
        self.assertEqual(self.reply({}, worked=False), self.LONG)   # a failure keeps every word of what went wrong

    def test_the_voice_prompt_asks_for_one_sentence_after_a_done_task(self):
        self.assertIn('A done task: one short sentence of what changed', atticus.VOICE_MODE)
        self.assertIn('skip defaults you picked, accounts, time zones and how you checked', atticus.VOICE_MODE)
        with patch.object(atticus, 'pref', side_effect=lambda k, d: d):
            self.assertIn(atticus.VOICE_MODE, atticus.system_prompt(atticus.ASK_FIRST))


class WholeAskTests(unittest.TestCase):
    """The real main(): what she hears (the ✓ line), the log and the chat memory all get the short version."""
    def ask(self, reply, work=True, ok=True):
        brain = Mock(return_value=(reply, 0, []))
        brain.ok, brain.work, brain.cmds, brain.ran, brain.observed = ok, work, [], ['calendar add'], []
        brain.handoff, brain.handoffs, brain.why = None, [], ''
        remembered = Mock(return_value=None)
        with patch.multiple(atticus, licensed=lambda: True, ping=lambda: None, fast=lambda _: None,
                            front=lambda: ('Fixture', 'Scratch'), osa=lambda *a: '', screens=lambda: [],
                            selection_context=lambda: '', relevant_rules=lambda _: '', recent=lambda: [],
                            workflows=lambda *a: '', screen_for=lambda *a: None, wait_commit=lambda: True,
                            run=brain, start_ai=lambda *a: None, remember_turn=remembered, report=lambda *a, **k: None,
                            report_worker_failure=lambda *a, **k: None, restore_focus=lambda *a: None, learn=lambda *a, **k: None,
                            ask_user=lambda *a, **k: None), \
             patch.object(atticus, 'pref', side_effect=lambda k, d: {'learn': False}.get(k, d)), \
             patch.object(atticus, 'log_turn') as log, patch.object(atticus.threading, 'Thread'), \
             patch.dict(os.environ, {'ATTICUS_UI': '1', 'ATTICUS_ASK': atticus.DIR}), \
             patch('sys.argv', ['atticus.py', 'Add a follow up with Sean on Wednesday at 11']), patch('sys.stdout', io.StringIO()) as out:
            atticus.main()
        said = [line[2:] for line in out.getvalue().splitlines() if line[:1] in ('✓', '!')]
        return said[-1], log.call_args.args[1], remembered.call_args.args[1]

    def test_a_calendar_add_is_heard_logged_and_remembered_in_one_sentence(self):
        long, short = HER_LOG[0]
        self.assertEqual(self.ask(long), (short, short, short))

    def test_a_failed_task_and_a_plain_answer_keep_every_word(self):
        failed = 'I couldn\'t add it: the calendar said no. I set nothing since you didn\'t give a date, so tell me if you want it tomorrow.'
        self.assertEqual(self.ask(failed)[0], failed)
        answer = 'Habeas corpus is a legal order to bring a detained person before a court. I assumed you meant "habeas", so tell me if you meant something else.'
        self.assertEqual(self.ask(answer, work=False)[0], answer)


if __name__ == '__main__':
    unittest.main()
