"""Step 7, the daily tidy-up: lines that say the same become one, two that disagree become one question, and nothing is ever lost or worded anew."""
import json, os, tempfile, time, unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import atticus
from tests import test_brain as brain
from tests.test_goals import Clock

ABOUT = '''# About me

## Preferences
- preference: Prefers short answers _(learned, 2026-11-02)_
- preference: Likes answers kept short _(you, 2026-12-04)_
- gym: Tuesdays at 7 _(learned, 2026-10-01)_
- gym: Thursdays at 7 _(learned, 2026-12-11)_
My own words: short answers, please
- bank pin: 1234 _(learned, 2026-12-11)_
## Contact
- email: a@b.example _(contacts, 2026-12-11)_
- phone: 555 0100 _(learned, 2026-12-11)_
## School & work
- school: Birch _(contacts, 2026-12-11)_
'''
CEDAR = '# Cedar Labs\n\n**In short:** Sensors\n\n## Findings\n- Employs 200 people (4 December 2026, https://a.example/)\n- Has 200 people (9 December 2026, https://b.example/)\n- I think they are nice\n'
GYM = {'lines': [3, 4], 'ask': 'Is the gym on Tuesdays or Thursdays now?', 'answers': ['Tuesdays at 7', 'Thursdays at 7']}


class Tidy(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); self.dir = d = Path(folder.name); self.prefs = {}; self.wrote = MagicMock()
        p = patch.multiple(atticus, DIR=str(d), NOTES=str(d / 'N'), ME_FILE=str(d / 'N/You/About me.md'), MEMORY=str(d / 'N/You/Rules.md'), KNOWLEDGE=str(d / 'N/Knowledge'), ORIGINALS=str(d / 'N/Originals'),
                           TIDY=str(d / 'tidy.json'), RULES_HERS=str(d / 'hers.txt'), GOAL_OFFER=str(d / 'offer.json'), MORNING=str(d / 'morning.json'), RECENT=str(d / 'recent.jsonl'),
                           client=lambda: 'claude', server=lambda: {}, pref=lambda k, v: self.prefs.get(k, v), task_problem=self.wrote); p.start(); self.addCleanup(p.stop)
        self.clock = Clock(self, datetime(2027, 1, 4, 14, 0)); self.about, self.rules, self.cedar = d / 'N/You/About me.md', d / 'N/You/Rules.md', d / 'N/Knowledge/Cedar Labs.md'

    def write(self, about=ABOUT, cedar=CEDAR):
        atticus.write_note(str(self.about), about)
        if cedar: atticus.write_note(str(self.cedar), cedar)

    def tidy(self, same=(), differ=(), raw=None):
        with patch.object(atticus, 'ask_small', return_value=(json.dumps({'same': list(same), 'differ': list(differ)}) if raw is None else raw, '')) as self.asked: gone = atticus.tidy_notes(self.clock.now)
        self.sent = self.asked.call_args[0][1] if self.asked.called else ''; return gone

    def test_what_is_looked_at(self):
        self.write(); self.assertEqual(atticus.remember_rule('Open links in Chrome'), 'saved'); self.rules.write_text(self.rules.read_text() + '- A rule by hand\n'); self.tidy()
        self.assertEqual(self.sent, '## About the user\n1. preference: Prefers short answers (2026-11-02)\n2. preference: Likes answers kept short (2026-12-04)\n3. gym: Tuesdays at 7 (2026-10-01)\n4. gym: Thursdays at 7 (2026-12-11)\n\n'
                         '## Rules the user gave\n5. Open links in Chrome\n\n## Found online: Cedar Labs\n6. Employs 200 people (2026-12-04)\n7. Has 200 people (2026-12-09)')

    def test_repeats_become_one_and_all_else_stays(self):
        self.write(); self.assertEqual(self.tidy(same=[[1, 2], [5, 6]]), 2)
        self.assertEqual(self.about.read_text(), ABOUT.replace('- preference: Prefers short answers _(learned, 2026-11-02)_\n', ''))
        self.assertEqual(self.cedar.read_text(), CEDAR.replace('- Employs 200 people (4 December 2026, https://a.example/)\n- Has 200 people (9 December 2026, https://b.example/)\n', '- Employs 200 people (9 December 2026, https://a.example/, https://b.example/)\n'))
        day = self.dir / 'N/Originals/2027-01-04'
        self.assertEqual(((day / 'You/About me.md').read_text(), (day / 'Knowledge/Cedar Labs.md').read_text()), (ABOUT, CEDAR))
        with patch.object(self.clock, 'now', datetime(2027, 1, 9, 9, 0)): self.assertIn('• Employs 200 people', atticus.quick_knowledge('what did we find out about cedar labs'))   # two links behind a line read as before
        self.assertEqual(oct(os.stat(day / 'You/About me.md').st_mode)[-3:], '600'); self.wrote.assert_not_called()

    def test_the_fuller_line_stays_with_the_newest_day(self):
        about = '## People\n- sister: Lena lives in Denver _(you, 2026-11-06)_\n- sister: Lena _(learned, 2026-12-06)_\n'
        self.write(about, ''); self.assertEqual(self.tidy(same=[[1, 2]]), 1); self.assertEqual(self.about.read_text(), '## People\n- sister: Lena lives in Denver _(you, 2026-12-06)_\n')

    def test_nothing_goes_when_a_word_would_be_lost(self):
        pairs = (('Opened in Denver', 'Opened in Boston'), ('Has 200 people', 'Has 260 people'), ('Costs $5', 'Costs €5'), ('Tea at 4', 'Tea'), ('Eats meat', 'Never eats meat'), ("Doesn't eat meat", 'Eats meat'), ('Used to like jazz', 'Likes jazz'),
                 ('Likes jazz', 'Hates jazz'), ('Tea with honey', 'Tea with milk'), ('Meets Marcos', 'Meets Marcus'), ('Flies from Rome', 'Flies to Rome'), ('Reads before bed', 'Reads after bed'), ('Knows Interlaken', 'Knows Interlagos'), ('Likes it', 'Keeps it'))
        for a, b in pairs:
            with self.subTest(a=a, b=b): self.assertFalse(atticus.tidy_covers(a, b) and atticus.tidy_covers(b, a))
        for a, b in (('Eats meat', 'Never eats meat'), ('Likes jazz', 'Used to like jazz'), ('Likes it', 'Keeps it')): self.assertFalse(atticus.tidy_covers(b, a), (a, b))
        for a, b in (('Likes answers kept short', 'Prefers short answers'), ('Allergic to peanuts', 'A peanut allergy'), ('On Fridays works from home', 'Works from home on Fridays'), ("Lena's dog is Bo", 'Dog of Lena: Bo'), ('No meat', "Doesn't have meat")):
            self.assertTrue(atticus.tidy_covers(a, b), (a, b))
        self.write('## Notes\n- Tea at four _(you, 2026-11-06)_\n- Tea with milk _(you, 2026-11-07)_\n', ''); before = self.about.read_text()
        self.assertEqual(self.tidy(same=[[1, 2]]), 0); self.assertEqual(self.about.read_text(), before); self.assertFalse((self.dir / 'N/Originals').exists())

    def test_only_the_lines_that_are_covered_go(self):
        self.write('## Notes\n- Green tea _(you, 2026-11-06)_\n- Tea _(you, 2026-11-07)_\n- Tea with milk _(you, 2026-11-05)_\n', '')
        self.assertEqual(self.tidy(same=[[1, 2, 3]]), 1); self.assertEqual(self.about.read_text(), '## Notes\n- Green tea _(you, 2026-11-07)_\n- Tea with milk _(you, 2026-11-05)_\n')

    def test_lines_of_two_notes_never_merge(self):
        self.write(cedar=CEDAR.replace('Has 200 people', 'Prefers short answers')); before = self.cedar.read_text()
        self.assertEqual(self.tidy(same=[[2, 6], [9, 1], [0, 2], ['1', 2], [2, -5]]), 0); self.assertEqual((self.about.read_text(), self.cedar.read_text()), (ABOUT, before)); self.wrote.assert_not_called()

    def test_a_line_changed_meanwhile_is_left_alone(self):
        self.write()
        def said(*_): self.about.write_text(ABOUT.replace('Prefers short', 'Prefers very short')); return json.dumps({'same': [[1, 2]], 'differ': []}), ''
        with patch.object(atticus, 'ask_small', side_effect=said): self.assertEqual(atticus.tidy_notes(self.clock.now), 0)
        self.assertIn('Prefers very short answers', self.about.read_text()); self.assertIn('Likes answers kept short', self.about.read_text())
        self.clock.next(); self.tidy(); self.assertIn('very short', self.sent)   # and looked at again

    def test_once_a_day_and_only_after_a_change(self):
        self.write(); self.tidy(same=[[1, 2]]); self.assertTrue(self.asked.called)
        self.about.write_text(self.about.read_text().replace('## Contact', '- new: Fact _(you, 2027-01-04)_\n## Contact')); self.tidy(); self.assertFalse(self.asked.called)   # the same day
        self.clock.next(); self.tidy(); self.assertIn('new: Fact', self.sent); self.assertNotIn('Cedar', self.sent)
        self.clock.next(); self.tidy(); self.assertFalse(self.asked.called)   # nothing new
        self.cedar.write_text(CEDAR + '- Third (9 December 2026)\n'); self.clock.next(); self.tidy(); self.assertIn('Third', self.sent); self.assertNotIn('gym', self.sent)

    def test_a_change_in_one_of_the_two_brings_both(self):
        self.write(cedar=''); self.tidy(); atticus.remember_rule('Say no'); self.clock.next(); self.tidy(); self.assertIn('gym', self.sent); self.assertIn('Say no', self.sent)

    def test_a_single_line_costs_no_request(self):
        self.write('## Notes\n- Tea _(you, 2026-11-06)_\n', '# T\n\n- One (4 December 2026)\n'); self.tidy(); self.assertFalse(self.asked.called)

    def test_a_very_long_note_sends_the_newest_lines(self):
        self.write('## Notes\n' + ''.join(f'- Fact {i}x _(you, 2026-11-06)_\n' for i in range(260)), ''); self.tidy(); self.assertIn('Fact 259x', self.sent); self.assertNotIn('Fact 9x', self.sent)

    def test_what_the_user_adds_while_she_tidies_is_looked_at_tomorrow(self):
        self.write()
        def said(*_): self.about.write_text(ABOUT.replace('## Contact', '- new: Fact _(you, 2027-01-04)_\n## Contact')); return json.dumps({'same': [[1, 2]], 'differ': []}), ''
        with patch.object(atticus, 'ask_small', side_effect=said): self.assertEqual(atticus.tidy_notes(self.clock.now), 1)
        self.clock.next(); self.tidy(); self.assertIn('new: Fact', self.sent)

    def test_the_kept_line_changed_meanwhile(self):
        self.write(); self.assertIsNone(atticus.tidy_out(str(self.about), ['- gym: Tuesdays at 7 _(learned, 2026-10-01)_'], 'not there', 'x')); self.assertEqual(self.about.read_text(), ABOUT)

    def test_the_whole_answer_goes_before_a_part_of_it(self):
        offer = {'answers': ['Read them out loud', 'Never read them out loud']}
        self.assertEqual([atticus.tidy_pick(t, offer) for t in ('read them out loud', 'never', 'never read them out loud', 'read')], [0, 1, 1, None])

    def test_her_own_change_is_no_reason_to_look_again(self):
        self.write(); self.tidy(same=[[1, 2], [5, 6]]); self.clock.next(); self.tidy(); self.assertFalse(self.asked.called)

    def test_a_failure_is_written_down_and_tried_again_tomorrow(self):
        self.write()
        for raw in ('', 'sorry', '{"same": 3, "differ": []}'): self.wrote.reset_mock(); self.assertEqual(self.tidy(raw=raw), 0); self.wrote.assert_called_once(); self.clock.next()
        self.tidy(); self.assertTrue(self.asked.called)

    def test_off_with_the_switches(self):
        self.write()
        for key in ('learn', 'saveChats'): self.prefs = {key: False}; self.tidy(); self.assertFalse(self.asked.called, key)
        self.prefs = {}
        with patch.object(atticus, 'client', lambda: 'codex'): self.tidy(); self.assertFalse(self.asked.called)

    def test_many_notes_take_more_than_one_day(self):
        self.write('', '')
        for n in range(3): atticus.write_note(str(self.dir / f'N/Knowledge/T{n}.md'), '## Findings\n' + ''.join(f'- Fact {n}x{i} (4 December 2026)\n' for i in range(100)))
        self.tidy(); self.assertIn('Fact 1x99', self.sent); self.assertNotIn('Fact 2x', self.sent); self.clock.next(); self.tidy(); self.assertIn('Fact 2x99', self.sent); self.assertNotIn('Fact 1x', self.sent)

    def test_one_finding_costs_no_request(self):
        self.write('', '# T\n\n## Findings\n- One (4 December 2026)\n'); self.tidy(); self.assertFalse(self.asked.called)

    def test_originals_stay_thirty_days(self):
        self.write(); own = self.dir / 'N/Originals'
        for name in ('2026-12-04', '2026-12-05', 'Mine'): atticus.write_note(str(own / name / 'x.md'), 'x')
        self.tidy(); self.assertEqual(sorted(os.listdir(own)), ['2026-12-05', 'Mine'])

    def test_the_first_original_of_a_day_stays(self):
        self.write(); self.tidy(same=[[1, 2]]); atticus.tidy_out(str(self.about), ['- gym: Tuesdays at 7 _(learned, 2026-10-01)_']); self.assertEqual((self.dir / 'N/Originals/2027-01-04/You/About me.md').read_text(), ABOUT)

    # two lines that disagree
    def nudge(self, record=None): return atticus.tidy_nudge(self.clock.now.timestamp(), record or {})

    def ask(self, ago=5):
        self.write(); self.tidy(differ=[GYM]); got = self.nudge(); atticus.private_json(atticus.GOAL_OFFER, {**got['offer'], 'asked': time.time() - ago}); return got

    def test_one_question_and_the_answer(self):
        for words, stays in (('thursday', 'Thursdays'), ("it's on thursdays now", 'Thursdays'), ('tuesdays at 7', 'Tuesdays'), ('the first one', 'Tuesdays'), ('the second', 'Thursdays'), ('the latter', 'Thursdays')):
            got = self.ask(); self.assertEqual(got['line'], 'Boss, a question about my notes. Is the gym on Tuesdays or Thursdays now?'); self.assertTrue(got['quiet']); self.assertTrue(atticus.quick_hint(words), words)
            self.assertEqual(atticus.quick_answer(words), f'Got it, {stays} at 7. I took the other one out of my notes.', words); text = self.about.read_text()
            self.assertIn(f'- gym: {stays} at 7', text); self.assertEqual(text.count('- gym:'), 1); self.assertEqual(text.count('\n'), ABOUT.count('\n') - 1); self.assertFalse(os.path.exists(atticus.GOAL_OFFER)); self.clock.next()
            self.setUp()

    def test_both_or_no_answer_leaves_both(self):
        for words in ('both', 'both are right', 'no', 'not now', "i don't know"):
            self.ask(); self.assertEqual(atticus.quick_answer(words), 'Okay, both stay.', words); self.assertEqual(self.about.read_text(), ABOUT); self.setUp()
        self.ask(ago=360); self.assertIsNone(atticus.quick_tidy('thursday')); self.assertEqual(self.about.read_text(), ABOUT)

    def test_any_other_answer_goes_to_the_ai_with_the_question(self):
        self.ask()
        for words in ('it moved to friday', 'not thursdays', 'neither', 'at 7', 'yes', 'thursday at 8', 'tuesdays and thursdays', "what's the weather"): self.assertIsNone(atticus.quick_tidy(words), words); self.assertIsNone(atticus.quick_goal_offer(words), words)
        self.assertIn('Is the gym on Tuesdays or Thursdays now?” The lines: - gym: Tuesdays at 7', atticus.tidy_context()); self.assertEqual(self.about.read_text(), ABOUT)
        os.remove(atticus.GOAL_OFFER); self.assertEqual(atticus.tidy_context(), '')

    def answer(self, words, text):
        path = Path(atticus.request_file(str(self.dir / 'ask'))); path.parent.mkdir(exist_ok=True); path.write_text(words)
        with patch.dict(os.environ, ATTICUS_ASK=str(self.dir / 'ask')), patch('builtins.print') as out, patch.object(atticus.sys, 'argv', ['atticus.py', '--tidy-answer', text]): atticus.main()
        return out.call_args[0][0]

    def test_the_ai_puts_both_right_with_one_line(self):
        atticus.private_json(atticus.GOAL_OFFER, {'kind': 'quiet', 'title': 'x', 'asked': time.time() - 5}); self.assertIn('no open question', self.answer('it moved to fridays', 'gym: Fridays')); os.remove(atticus.GOAL_OFFER)
        self.assertIn('no open question', self.answer('it moved to fridays', 'gym: Fridays')); self.ask()
        for text in ('gym: Mondays', 'gym: Fridays at 9', 'gym: not Fridays', 'gym password: Fridays'): self.assertIn('not saved: only', self.answer('it moved to fridays at 8 password', text), text)
        self.assertEqual(self.about.read_text(), ABOUT); self.assertEqual(self.answer('it moved to fridays at 8', '- gym: Fridays at 8 _(learned, 2026-12-11)_'), 'saved'); today = time.strftime('%Y-%m-%d')
        self.assertEqual(self.about.read_text(), ABOUT.replace('- gym: Tuesdays at 7 _(learned, 2026-10-01)_\n- gym: Thursdays at 7 _(learned, 2026-12-11)_', f'- gym: Fridays at 8 _(learned, {today})_')); self.assertFalse(os.path.exists(atticus.GOAL_OFFER))
        self.setUp(); self.ask(); self.assertEqual(self.answer('i quit the gym', ''), 'saved'); self.assertNotIn('gym', self.about.read_text())
        self.setUp(); self.ask(); self.write(''); self.assertIn('already gone', self.answer('i quit the gym', ''))

    def test_the_ai_settles_a_rule_and_a_fact(self):
        self.write(cedar=''); atticus.remember_rule('Give long answers'); self.tidy(differ=[{'lines': [5, 1], 'ask': 'Short or long answers?', 'answers': ['Long', 'Short']}]); got = self.nudge()
        atticus.private_json(atticus.GOAL_OFFER, {**got['offer'], 'asked': time.time()}); self.assertEqual(self.answer('medium answers', 'Give medium answers'), 'saved')
        self.assertEqual(self.rules.read_text(), '- Give medium answers\n'); self.assertNotIn('Prefers short', self.about.read_text()); self.assertIn('Give medium answers', atticus.tidy_hers())

    def test_each_pair_is_asked_once_and_one_a_day(self):
        self.write(); atticus.remember_rule('Read the news out loud'); atticus.remember_rule('Never read the news out loud')
        news = {'lines': [5, 6], 'ask': 'Should I read the news out loud or never?', 'answers': ['Read it out loud', 'Never']}
        self.tidy(differ=[GYM, news]); self.assertIsNone(self.nudge({'quietDay': '2027-01-04'})); self.assertIn('gym', self.nudge()['line']); self.assertIn('news', self.nudge()['line']); self.assertIsNone(self.nudge())
        self.clock.next(); self.about.write_text(self.about.read_text() + '\n'); self.tidy(differ=[GYM, news]); self.assertIsNone(self.nudge())
        os.remove(atticus.TIDY); self.tidy(differ=[GYM, news, news]); self.clock.next(); self.about.write_text(self.about.read_text() + '\n'); self.tidy(differ=[GYM]); self.assertEqual(len(atticus.json_dict(atticus.TIDY)['asks']), 2)   # still waiting: not twice

    def test_no_question_about_a_line_that_is_gone(self):
        self.write(); self.tidy(differ=[GYM]); self.about.write_text(ABOUT.replace('Tuesdays', 'Mondays')); self.assertIsNone(self.nudge())
    def test_not_after_midnight(self):
        self.write(); self.tidy(differ=[GYM]); self.clock.now = datetime(2027, 1, 5, 1, 0); self.assertIsNone(self.nudge()); self.clock.now = datetime(2027, 1, 5, 9, 0); self.assertTrue(self.nudge())

    def test_a_crooked_question_is_not_asked(self):
        for change in ({}, {'answers': ['Thursdays', 'Tuesdays']}, {'answers': ['Tuesdays', '']}, {'answers': ['', 'Thursdays']}, {'answers': ['7', '7']}, {'answers': ['Mondays', 'Thursdays']}, {'ask': 'Tuesday or Thursday'}, {'ask': 'Is it at 8 or 9?'},
                       {'lines': [3]}, {'lines': [3, 4, 1]}, {'lines': [5, 6], 'answers': ['Employs 200', 'people']}, {'lines': [3, 99]}, {'lines': [3, -3]}, {'lines': [3, 3]}, {'lines': [3, '4']}):
            self.write(); self.tidy(differ=[{**GYM, **change}]); self.assertTrue(self.asked.called); self.assertEqual(bool(self.nudge()), not change, change); os.remove(atticus.TIDY)
        self.wrote.assert_not_called()

    def test_lines_in_question_do_not_merge(self):
        self.write('## Notes\n- Tea _(you, 2026-11-06)_\n- Green tea _(you, 2026-11-07)_\n', ''); self.assertEqual(self.tidy(same=[[1, 2]], differ=[{'lines': [1, 2], 'ask': 'Tea or green tea?', 'answers': ['Tea', 'Green tea']}]), 0)

    def test_the_command(self):
        with patch.object(atticus, 'tidy_notes', return_value=3), patch('builtins.print') as out, patch.object(atticus.sys, 'argv', ['atticus.py', '--tidy-notes']): atticus.main()
        out.assert_called_once_with(3)
        with patch.object(atticus, 'tidy_notes', side_effect=ValueError('x')), patch.object(atticus.sys, 'argv', ['atticus.py', '--tidy-notes']): atticus.main()
        self.wrote.assert_called_once()


class WholeAsk(unittest.TestCase):
    ask = brain.WholeAsk.ask

    def test_the_open_question_is_in_the_prompt(self):
        with patch.object(atticus, 'tidy_context', return_value='THE QUESTION\n'): _, prompts, _ = self.ask({'card': brain.card(), 'why': ''}, 'it moved to friday', [])
        self.assertIn('THE QUESTION', prompts[0])


class Supervisor(unittest.TestCase):
    def setUp(self):
        self.ready, self.rows, self.busy = True, [], 0
        p = patch.multiple(atticus, agent_ping_ready=lambda box: self.ready, recent=lambda: self.rows); p.start(); self.addCleanup(p.stop)
        self.agents = MagicMock(box={}, tidied=None, running=lambda: self.busy)

    def go(self, now=datetime(2027, 1, 4, 14, 0)):
        with patch.object(atticus.subprocess, 'Popen') as started: atticus.Agents.tidy_up(self.agents, now)
        return started.call_args and started.call_args[0][0][2:]

    def test_once_a_day_when_nothing_is_going_on(self):
        now = datetime(2027, 1, 4, 14, 0)
        self.assertIsNone(self.go(now.replace(hour=4))); self.ready = False; self.assertIsNone(self.go()); self.ready = True; self.busy = 1; self.assertIsNone(self.go()); self.busy = 0
        self.rows = [{'t': now.timestamp() - 300}]; self.assertIsNone(self.go()); self.rows = [{'t': now.timestamp() - 700}]
        self.assertEqual(self.go(), ['--tidy-notes']); self.assertIsNone(self.go()); self.assertEqual(self.go(now + timedelta(days=1)), ['--tidy-notes'])

    def test_her_question_is_said_and_can_be_answered(self):
        with tempfile.TemporaryDirectory() as d, patch.multiple(atticus, GOAL_NUDGES=d + '/n', GOAL_OFFER=d + '/o', MORNING=d + '/m', goal_nudge=lambda *_: None, friday_style=lambda: {}, tidy_nudge=lambda now, record: {'key': 'k', 'quiet': True, 'line': 'L', 'offer': {'kind': 'tidy'}}):
            self.agents.says, self.agents.pings, self.agents.rows = [], [], {}; now = time.time(); atticus.Agents.goal_nudges(self.agents, now)
            self.assertEqual(self.agents.says[0][0], 'L'); self.assertEqual(atticus.json_dict(d + '/o'), {'kind': 'tidy', 'asked': now})


if __name__ == '__main__': unittest.main()
