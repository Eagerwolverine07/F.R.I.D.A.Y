"""Step 6, goals: a goal keeps its steps and due date in a plain note until it is finished or dropped, and "where were we?" is answered from it."""
import json, os, subprocess, tempfile, time, unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import atticus
from tests import scratch_dir, test_activity, test_agents as agents, test_brain as brain, test_overview

MONDAY = datetime(2027, 1, 4, 14, 0)
STEPS = [('Research Cedar Labs', True), ('Tailor the resume', False), ('Practise answers', False), ('Send the thank-you note', False)]


class Clock:
    """A day she lives on, for everything in atticus that asks what day it is."""
    def __init__(self, test, now):
        self.now, clock, real = now, self, time.strftime
        class Now(datetime):
            @classmethod
            def now(cls, tz=None): return clock.now
        for p in (patch.object(atticus, 'datetime', Now), patch.object(atticus.time, 'strftime', lambda f, *a: real(f, *a) if a else clock.now.strftime(f))): p.start(); test.addCleanup(p.stop)

    def next(self, days=1): self.now += timedelta(days=days)


class Goals(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); self.dir = Path(folder.name)
        self.turns = []
        p = patch.multiple(atticus, DIR=str(self.dir), GOALS=str(self.dir / 'Goals'), recent=lambda: self.turns, client=lambda: 'claude', server=lambda: {}); p.start(); self.addCleanup(p.stop)
        p = patch.dict(os.environ, {'ATTICUS_UI': '1'}); p.start(); self.addCleanup(p.stop)
        self.clock = Clock(self, MONDAY)

    def interview(self, due=date(2027, 1, 8)): return atticus.goal_new('Get ready for the interview', due, STEPS)
    def flat(self): return atticus.goal_new('Move to a new flat', None, [('Compare neighbourhoods', True), ('Book the movers', False)])
    def note(self, goal): return Path(goal['path']).read_text()

    def say(self, words, **card):
        """The words with this card for them, as main() handles them: (what she says, the hand-off)."""
        card = {'do': 'none', 'goal': 0, 'steps_done': [], 'title': '', 'due': '', 'steps': [], **card}
        process = MagicMock(stdout=MagicMock(__iter__=lambda s: iter([json.dumps({'event': {'type': 'content_block_delta', 'delta': {'text': json.dumps(card)}}}), json.dumps({'event': {'type': 'message_stop'}})])))
        with patch.object(atticus, 'meeting_process', return_value=process) as asked, patch.object(atticus, 'stop_claude'):
            got = atticus.goal_answer(atticus.goal_think(words), lambda: getattr(self, 'sure', True))
        self.asked, self.sent = asked.called, process.stdin.write.call_args[0][0] if asked.called else ''
        return got or (None, None)

    def test_a_week_with_one_goal(self):
        said, brief = self.say('My goal is to be ready for my interview on Friday', do='new', title='Get ready for the interview', due='2027-01-08', steps=[{'text': t, 'friday': f} for t, f in STEPS])
        self.assertIn('“Get ready for the interview”: 4 steps, due on Friday. I\'m starting with “Research Cedar Labs”.', said)
        self.assertEqual(brief['goal']['step'], 'Research Cedar Labs')
        path = brief['goal']['path']; note = Path(path).read_text()
        self.assertTrue(note.startswith('# Get ready for the interview\n\n**Due:** Friday 8 January 2027\n**Started:** Monday 4 January 2027\n\n- [ ] Research Cedar Labs (Friday can)\n- [ ] Tailor the resume\n'), note)
        ticked = atticus.goal_job_done({'goal': brief['goal'], 'summary': 'Cedar Labs (Boston) makes sensors. [x]'})
        self.assertEqual((ticked['ticked'], ticked['over']), (1, False)); self.assertIn('- [x] Research Cedar Labs (done Monday 4 January by Friday: Cedar Labs Boston makes sensors. x)', Path(path).read_text())
        self.clock.next()
        said, _ = self.say('My resume is done', do='done', goal=1, steps_done=[2])
        self.assertEqual(said, 'Ticked off “Tailor the resume” for Get ready for the interview. Next is “Practise answers”, which is yours to do.')
        self.clock.next(2)   # Thursday, long after the chat is gone
        self.assertEqual(atticus.quick_goal('where were we'), 'Get ready for the interview: 2 of 4 steps done. It is due tomorrow. Next is “Practise answers”, which is yours to do.')
        self.clock.next(2)
        self.assertIn('It was due yesterday.', atticus.quick_goal('where were we'))
        said, _ = self.say("I've practised the answers and sent the thank-you note", do='done', goal=1, steps_done=[3, 4])
        self.assertIn('That was the last step, so “Get ready for the interview” is finished', said); self.assertIn('**Finished:** Saturday 9 January 2027', Path(path).read_text())
        self.assertEqual(atticus.goals(), []); self.assertIsNone(atticus.quick_goal('where were we'))

    def test_without_a_goal_the_words_mean_what_they_did(self):
        for words in ('where were we', 'carry on', 'continue', "what's next", 'continue reading'): self.assertIsNone(atticus.quick_goal(words), words)
        self.interview()
        for words in ("what's next", 'continue', 'keep going', 'continue reading', "what's left", 'where are we', 'carry on with the music', 'how is it going'): self.assertIsNone(atticus.quick_goal(words), words)
        self.turns = [{'t': time.time(), 'q': 'x', 'a': 'Here is the first half of the story.'}]
        self.assertIsNone(atticus.quick_goal('carry on'))   # the story
        self.turns[0]['a'] = 'Get ready for the interview: 0 of 4 steps done.'
        for words in ('carry on', 'continue', 'keep going'): self.assertTrue(atticus.quick_goal(words).startswith('On it, boss: research Cedar Labs'), words)
        self.assertIn('0 of 4', atticus.quick_goal("what's next"))
        self.turns[0]['t'] -= 700
        self.assertIsNone(atticus.quick_goal('continue')); self.assertIsNotNone(atticus.quick_goal('carry on'))

    def test_several_goals(self):
        self.flat(); goal = self.interview(date(2027, 1, 9)); atticus.goal_new('Zebra', date(2027, 1, 5), [('a', False)])
        self.assertEqual([g['title'] for g in atticus.goals()], ['Zebra', 'Get ready for the interview', 'Move to a new flat'])
        os.remove(atticus.goals()[0]['path'])
        said = atticus.quick_goal('what are my goals')
        self.assertTrue(said.startswith('You have 2 goals open.\nGet ready for the interview:'), said); self.assertIn('\nMove to a new flat: 0 of 2', said)
        self.turns = [{'t': time.time(), 'q': 'x', 'a': 'Dropped it. Move to a new flat: 0 of 2.'}]; self.assertEqual(atticus.quick_goal('what are my goals'), said); self.assertTrue(atticus.quick_goal('where were we').startswith('Move')); self.turns = []
        self.assertTrue(atticus.quick_goal('where were we with the flat').startswith('Move to a new flat')); self.assertIsNone(atticus.quick_goal('where were we with the garden'))
        atticus.quick_goal('carry on with my flat'); self.assertEqual(atticus.fast.handoff['request'], 'Compare neighbourhoods')
        self.assertIsNone(atticus.goal_named('research the flat interview', atticus.goals()))   # fits both: never a guess
        for n in range(4): atticus.goal_new(f'Goal number {n}', None, [('Do it', False)])
        self.assertIn('And 2 more.', atticus.quick_goal('my goals'))

    def test_carry_on_starts_only_what_she_can_do_and_once(self):
        goal = self.interview()
        said, brief = atticus.goal_start(goal); self.assertTrue(brief['accepted']); self.assertIn('do only this step', brief['brief']); self.assertIn('Practise answers', brief['context'])
        with patch.object(atticus, 'agent_history', return_value=[{'status': 'running', 'goal': brief['goal']}]):
            self.assertEqual(atticus.goal_start(goal), ('Get ready for the interview: I\'m working on “Research Cedar Labs” now.', None)); self.assertIn('working on', atticus.goal_status(goal))
        with patch.object(atticus, 'agent_history', return_value=[{'status': 'failed', 'goal': brief['goal']}]): self.assertTrue(atticus.goal_start(goal)[1])   # it can be tried again
        with patch.object(atticus, 'agent_history', return_value=[{'status': 'done', 'goal': {**brief['goal'], 'step': 'Look around'}, 'result': 'It makes sensors.'}, {'status': 'done', 'goal': {'path': 'other'}, 'result': 'Not this.'}, {'status': 'done', 'result': 'Nor this.'}]):
            context = atticus.goal_start(goal)[1]['context']; self.assertIn('Look around:\nIt makes sensors.', context); self.assertNotIn('this.', context)
        atticus.goal_tick(goal['path'], ['Research Cedar Labs'])
        said, brief = atticus.goal_start(atticus.goals()[0]); self.assertIsNone(brief); self.assertIn('yours to do', said)
        resume = atticus.goal_new('Apply to Cedar', None, [('Tailor the resume for Cedar', True)])
        said, brief = atticus.goal_start(resume); self.assertIsNone(brief); self.assertIn('say “tailor my resume”', said)   # her resume rules live in that agent
        with patch.dict(os.environ, {'ATTICUS_UI': ''}): self.assertIsNone(atticus.goal_start(self.flat())[1])

    def test_only_kept_track_of(self):
        steps = [{'text': 'Compare jobs', 'friday': True}, {'text': 'Send all three', 'friday': False}]
        said, brief = self.say('keep track of my three applications', do='new', title='Three applications', steps=steps)
        self.assertIsNone(brief); self.assertIn('Next is “Compare jobs”. Say “carry on” and I\'ll start.\n• Compare jobs\n• Send all three', said)
        said, brief = self.say('my goal is to send three applications', do='new', title='Three more', steps=steps[::-1])
        self.assertIsNone(brief); self.assertIn('yours to do', said)   # the first step is not hers

    def test_a_weekday_said_on_that_day_is_the_next_one(self):
        self.clock.now = datetime(2027, 1, 8, 1, 0)
        due = lambda words: self.say(words, do='new', title='Be ready', due='2027-01-08', steps=[{'text': 'Practise', 'friday': False}])[0].split('.')[0]
        self.assertIn('due on 15 January', due('my goal is to be ready on Friday')); self.assertIn('due today', due('my goal is to be ready by tonight, Friday')); self.assertIn('due today', due('my goal is to be ready soon'))

    def test_changes(self):
        goal = self.interview(); self.flat()
        self.assertEqual(self.say('move my interview goal to Monday', do='due', goal=1, due='2027-01-11')[0], 'Get ready for the interview is now due on 11 January.')
        self.assertEqual(self.note(goal).count('**Due:**'), 1); self.assertIn('**Due:** Monday 11 January 2027', self.note(goal))
        self.assertIn('no longer has a due date', self.say('my interview goal has no date', do='due', goal=1)[0]); self.assertNotIn('Due:', self.note(goal))
        self.say('add a suit to my interview goal', do='add', goal=1, steps=[{'text': 'Buy a suit (blue)', 'friday': False}])
        self.assertTrue(self.note(goal).endswith('- [ ] Send the thank-you note\n- [ ] Buy a suit blue\n'), self.note(goal))
        atticus.goal_tick(goal['path'], ['Tailor the resume'])
        self.assertTrue(self.say('the resume step of my interview goal is not done', do='undo', goal=1, steps_done=[2])[0].startswith('Opened again: “Tailor the resume”')); self.assertIn('- [ ] Tailor the resume\n', self.note(goal))
        self.assertIn('Dropped “', self.say('drop my interview goal', do='drop', goal=1)[0]); self.assertIn('**Dropped:** Monday 4 January 2027', self.note(goal)); self.assertTrue(Path(goal['path']).exists())
        self.assertIn('is finished', self.say('I reached my flat goal', do='finish', goal=1)[0]); self.assertEqual(atticus.goals(), [])

    def test_her_own_edits_stay(self):
        goal = self.interview(); path = Path(goal['path'])
        path.write_text(path.read_text().replace('**Due:** Friday 8 January 2027', '**Due:** 9 January').replace('- [ ] Practise answers', '* [X] Practise answers\nAsk Maya for tips\n- [ ] Buy a suit')); os.utime(path, (datetime(2026, 12, 20).timestamp(),) * 2)
        now = atticus.goals()[0]; self.assertEqual(now['due'], date(2027, 1, 9)); self.assertEqual([s['text'] for s in now['steps'] if s['done']], ['Practise answers']); self.assertEqual(len(now['steps']), 5)
        atticus.goal_tick(goal['path'], ['Buy a suit']); self.assertIn('Ask Maya for tips\n- [x] Buy a suit (done Monday 4 January)', path.read_text())
        os.utime(path, (MONDAY.timestamp(),) * 2); self.assertEqual(atticus.goals()[0]['due'], date(2027, 1, 9))
        path.write_text('just some words'); self.assertEqual(atticus.goals()[0]['title'], 'Get ready for the interview'); self.assertIn('It has no steps yet.', atticus.quick_goal('where were we'))
        (path.parent / 'broken.md').write_bytes(b'\xff\xfe\xff'); self.assertEqual(len(atticus.goals()), 1)

    def test_the_card_is_only_asked_for_when_it_could_be_a_goal(self):
        yes = ['my goal is to run 5k', 'set a goal to clean up my photos', 'new goal, finish the course', 'keep track of my applications', 'Friday, my main goal this year is a new job']
        no = ['how many goals does Fermin Lopez have', 'who scored the winning goal', 'play music', 'I sent the application']
        for words in yes: self.assertTrue(atticus.goal_wanted(words, []), words)
        for words in no: self.assertFalse(atticus.goal_wanted(words, []), words)
        self.interview(); self.flat(); found = atticus.goals()
        for words in ("I've sent the thank-you note", 'the resume is done', 'done with the movers', 'I booked the movers', 'drop the flat goal'): self.assertTrue(atticus.goal_wanted(words, found), words)
        for words in ('open my resume', 'I need the movers phone number', 'did I book the movers', 'play music', 'I practised piano', 'the resume is on my desktop', 'who scored the goal', 'add lunch on Friday'): self.assertFalse(atticus.goal_wanted(words, found), words)
        self.turns = [{'t': time.time(), 'q': 'x', 'a': 'Move to a new flat: 0 of 2 steps done.'}]; self.assertTrue(atticus.goal_wanted('mark the second one done', found))
        self.say('I booked the movers', do='done', goal=2, steps_done=[2]); self.assertIn('Goal 2: Move to a new flat\\n  step 1, open: Compare neighbourhoods', self.sent); self.assertIn('Monday 2027-01-04', self.sent); self.assertIn('<coming_days>\\nTuesday 2027-01-05, ', self.sent); self.assertIn('Monday 2027-01-18\\n', self.sent); self.assertIn('0 of 2 steps', self.sent)
        self.say('play music'); self.assertFalse(self.asked)
        with patch.object(atticus, 'client', return_value='pi'): self.say('my goal is to run'); self.assertFalse(self.asked)

    def test_a_card_that_makes_no_sense_changes_nothing(self):
        goal = self.interview(); before = self.note(goal)
        with patch.object(atticus, 'task_problem') as problem:
            for card in ({'do': 'fly'}, {'do': 'done', 'goal': 7}, {'do': 'due', 'goal': 1, 'due': 'soon'}, {'do': 'new', 'title': 'x'}, {'do': 'new', 'steps': [{'text': 'a', 'friday': True}]}, {'do': 'done', 'goal': 1, 'steps_done': 'all'}):
                self.assertEqual(self.say('my goal is done', **card), (None, None), card)
            self.assertEqual(problem.call_count, 6); self.assertIn('fly', problem.call_args_list[0][0][0]); problem.reset_mock()
            for card in ({}, {'do': 'done', 'goal': 1, 'steps_done': [9]}, {'do': 'done', 'goal': 1}, {'do': 'add', 'goal': 1}): self.assertEqual(self.say('my goal is done', **card), (None, None), card)
            problem.assert_not_called()
        self.sure = False; self.assertEqual(self.say('drop my interview goal', do='drop', goal=1), (None, None))   # only a guess while she was still being spoken to
        self.assertEqual(self.note(goal), before)

    def test_other_finished_jobs_tick_only_a_step_that_fits_whole(self):
        goal = self.interview(); done = lambda **row: atticus.goal_job_done({'summary': 'Did it.', 'title': '', **row}).get('ticked')
        self.assertFalse(done(_asked='research the best headphones')); self.assertFalse(done(_asked='practise')); self.assertFalse(done(_asked='find the weather'))
        self.assertTrue(done(_asked='tailor my resume for this role', title='Resume: Sales, Cedar')); self.assertIn('- [x] Tailor the resume (done Monday 4 January by Friday: Did it)', self.note(goal))
        self.clock.next(); self.assertFalse(done(_asked='tailor my resume again')); self.assertFalse(atticus.goal_tick(goal['path'], ['Tailor the resume'])['ticked']); self.assertIn('done Monday 4 January', self.note(goal))   # the first day stays
        short = atticus.goal_new('Play', None, [('Practise', False)]); self.assertFalse(done(_asked='practise piano')); os.remove(short['path'])   # one word is too little to go by
        atticus.goal_new('Another interview', None, [('Research Cedar Labs', True)]); self.assertFalse(done(_asked='research Cedar Labs'))   # two goals want it: she does not choose
        self.assertFalse(atticus.goal_job_done({'goal': {'path': '/nowhere.md', 'step': 'x'}, 'summary': ''}).get('ticked'))   # the note is gone

    def test_two_changes_at_once_both_land(self):
        import threading
        goal = atticus.goal_new('Many', None, [(f'Step number {n}', False) for n in range(12)])
        jobs = [threading.Thread(target=atticus.goal_tick, args=(goal['path'], [f'Step number {n}'])) for n in range(12)]
        for j in jobs: j.start()
        for j in jobs: j.join()
        self.assertEqual(self.note(goal).count('- [x]'), 12); self.assertIn('**Finished:**', self.note(goal))

    def test_the_same_name_makes_a_second_note_and_odd_names_are_safe(self):
        self.assertNotEqual(self.interview()['path'], self.interview()['path'])
        goal = atticus.goal_new('../../Save 50/50: "money"? [x]', None, [('a', False)]); self.assertEqual(Path(goal['path']).parent, self.dir / 'Goals')

    def test_where_were_we_is_quick(self):
        for n in range(40): atticus.goal_new(f'Goal number {n}', None, STEPS)
        start = time.monotonic(); atticus.quick_goal('where were we'); self.assertLess(time.monotonic() - start, .5)


class SpeaksUp(unittest.TestCase):
    """The second half: the hello, the evening before, the quiet goal and a big job's leftovers, on a clock that plays whole weeks."""
    def setUp(self):
        Goals.setUp(self); d = self.dir
        self.style, self.said = {}, []
        p = patch.multiple(atticus, MORNING=str(d / 'morning.json'), GOAL_NUDGES=str(d / 'nudges.json'), GOAL_OFFER=str(d / 'offer.json'), friday_style=lambda: self.style,
                           agent_history=lambda *a, **k: [], control_cached=lambda *a: None, morning_events=lambda: None); p.start(); self.addCleanup(p.stop)
        self.agents = atticus.Agents(emit=lambda e: self.said.append(e['line']) if e.get('event') == 'say' else None, launch=lambda r: None); self.addCleanup(self.agents.close)
        self.agents.box = {}

    interview, flat, note = Goals.interview, Goals.flat, Goals.note

    def touched(self, goal, when=None): os.utime(goal['path'], ((when or self.clock.now).timestamp(),) * 2); return goal

    def live(self, hours, step=.5):
        """She is at the Mac for this long; what Friday brings up by herself."""
        end, before = self.clock.now + timedelta(hours=hours), len(self.said)
        while self.clock.now < end:
            self.agents.goal_nudges(self.clock.now.timestamp()); self.clock.now += timedelta(hours=step)
        return self.said[before:]

    def answer(self, words, after=60):
        with patch.object(atticus.time, 'time', lambda: self.asked() + after): return atticus.quick_goal_offer(words)

    def asked(self): return json.loads((self.dir / 'offer.json').read_text())['asked']

    def big(self, **more):
        row = {'id': 'big1', 'title': 'Plan the trip to Lisbon', 'status': 'failed', 'big': True, 'plan': ['Find flights', 'Compare hotels', 'Write the plan'], 'completed': 2,
               'ended': self.clock.now.timestamp(), 'result': 'Flights from 420 dollars.\n- [ ] [link](x)\n**Finished:** nothing', **more}
        self.agents.rows[row['id']] = row; return row

    def test_a_whole_week(self):
        """Monday to Sunday with one goal due on Friday: a sentence in every hello, one reminder on Thursday evening, nothing else."""
        self.touched(self.interview()); hellos, reminders = [], []
        for _ in range(7):
            hellos.append(atticus.morning_line(force=True, now=self.clock.now, mark=False)); reminders.append(self.live(12)); self.clock.now += timedelta(hours=12)
        self.assertEqual([h.split('boss. ')[1] for h in hellos], [f'“Get ready for the interview” {when}, and “Research Cedar Labs” is still open. Shall we start?' for when in
                         ('is due on Friday', 'is due on Friday', 'is due on Friday', 'is due tomorrow', 'is due today', 'was due yesterday', 'was due on 8 January')])
        self.assertEqual(reminders, [[], [], [], ['Boss, “Get ready for the interview” is due tomorrow. Next is “Research Cedar Labs”. Say “carry on” and I\'ll start.'], [], [], []])
        self.assertNotIn('interview', atticus.morning_line(force=True, now=self.clock.now, mark=False))   # three days late: only in the list now, or she would nag

    def test_the_hello_says_only_what_is_near(self):
        self.assertEqual(atticus.goal_hello(date(2027, 1, 4)), '')
        self.flat(); self.interview(date(2027, 1, 12)); self.assertEqual(atticus.goal_hello(date(2027, 1, 4)), '')
        self.assertIn('due on 12 January', atticus.goal_hello(date(2027, 1, 5)))
        atticus.goal_new('Read a book', date(2027, 1, 6), []); self.assertEqual(atticus.goal_hello(date(2027, 1, 5)), '“Read a book” is due tomorrow.')

    def test_the_reminder_waits_for_a_good_moment(self):
        self.touched(self.interview()); self.clock.now = datetime(2027, 1, 7, 0, 30)
        self.assertEqual(self.live(17), [])   # Wednesday night, still up: "tomorrow" would be the wrong day; and Thursday before six
        for box in ({'hold': 'on a call (Zoom)'}, {'busy': True}, {'typing': True}, {'quiet': True}):
            self.agents.box = box; self.clock.now = datetime(2027, 1, 7, 18, 0); self.assertEqual(self.live(1), [], box)
        self.agents.box, self.style = {}, {'quiet': True}; self.assertEqual(self.live(.5), []); self.style = {}
        self.agents.rows['q'] = {'id': 'q', 'status': 'needs-you'}; self.assertEqual(self.live(.5), []); del self.agents.rows['q']   # its yes would be taken for hers
        self.assertEqual(len(self.live(1)), 1)
        self.agents.close(); again = atticus.Agents(emit=lambda e: self.said.append(e.get('line')), launch=lambda r: None); self.addCleanup(again.close); again.box = {}
        again.goal_nudges(self.clock.now.timestamp()); self.assertEqual(len(self.said), 1)   # once, also after a restart

    def test_a_goal_just_set_is_not_repeated_back(self):
        self.clock.now = datetime(2027, 1, 7, 20, 0); goal = self.touched(self.interview())
        self.assertEqual(self.live(1), []); self.assertEqual(len(self.live(1)), 1)
        self.touched(atticus.goal_edit(goal['path'], lambda g: atticus.goal_line(g, 'Due', 'Saturday 9 January 2027')), datetime(2027, 1, 7, 20, 0))
        self.clock.now = datetime(2027, 1, 8, 19, 0); self.assertEqual(len(self.live(1)), 1)   # a new date gets its own reminder

    def test_a_quiet_goal_is_asked_about_once(self):
        flat, other = self.touched(self.flat()), self.touched(atticus.goal_new('Learn Spanish', None, [('Pick a course', True)]))
        self.assertEqual(self.live(24 * 14), [])
        said = self.live(2); self.assertEqual(len(said), 1); self.assertRegex(said[0], r'^Boss, nothing happened on “.+” for two weeks\. Should I keep it\?$')
        self.assertEqual(self.live(9), [])   # one such question a day
        self.assertEqual(len(self.live(24)), 1); self.assertEqual(self.live(24 * 40, 1), [])   # each once, however long it stays quiet
        self.touched(flat); self.assertEqual(self.live(24 * 14), []); self.assertEqual(len(self.live(24)), 1)   # worked on again, and quiet again

    def test_a_missed_evening_is_not_made_up_for(self):
        self.touched(self.interview()); self.clock.now = datetime(2027, 1, 8, 18, 0); self.assertEqual(self.live(5), [])   # due today by now: the hello said so

    def test_a_quiet_goal_due_tomorrow_only_gets_the_reminder(self):
        self.touched(self.interview(), datetime(2026, 12, 20)); self.clock.now = datetime(2027, 1, 7, 12, 0)
        said = self.live(11); self.assertEqual(len(said), 1); self.assertIn('is due tomorrow', said[0])

    def test_the_answers_to_the_quiet_question(self):
        for words, there, said in (('yes', True, 'Okay, “Move to a new flat” stays.'), ('keep it please', True, 'Okay, “Move to a new flat” stays.'), ('not now', True, 'Okay, “Move to a new flat” stays.'),
                                   ('no', False, 'Dropped “Move to a new flat”. Its note stays in your Friday Memory folder.'), ('no drop it', False, None), ('forget it', False, None)):
            with self.subTest(words):
                goal = self.touched(self.flat(), self.clock.now - timedelta(days=15)); self.assertEqual(len(self.live(.5)), 1); self.clock.next()
                got = self.answer(words); self.assertTrue(got.startswith('Okay') if there else got.startswith('Dropped')); self.assertEqual(got, said or got)
                self.assertEqual([g['path'] for g in atticus.goals()], [goal['path']] if there else []); self.assertEqual('**Dropped:**' in self.note(goal), not there)
                (self.dir / 'offer.json').write_text(json.dumps({'asked': 0})); self.assertIsNone(atticus.quick_goal_offer(words)); os.remove(goal['path'])

    def test_a_yes_only_counts_right_after(self):
        self.touched(self.flat(), self.clock.now - timedelta(days=15)); self.live(.5)
        self.assertIsNone(self.answer('yes', after=301)); self.assertIsNone(self.answer('play some music')); self.assertIsNone(self.answer('yes play some music'))
        at = self.asked()
        self.turns.append({'t': at + 20, 'q': 'x', 'a': 'Shall I open it?'}); self.assertIsNone(self.answer('yes')); self.turns.clear()   # that yes is for the newer question
        atticus.private_json(atticus.MORNING, {'day': 'x', 'asked': at + 30}); self.assertIsNone(self.answer('yes')); atticus.private_json(atticus.MORNING, {'asked': 0})
        with patch.object(atticus.time, 'time', lambda: at + 60): self.assertTrue(atticus.quick_hint('keep it')); self.assertFalse(atticus.quick_hint('write me a poem'))
        self.assertIsNotNone(self.answer('yes')); self.assertFalse((self.dir / 'offer.json').exists())
        self.assertFalse(atticus.quick_hint('keep it'))

    def test_one_question_at_a_time(self):
        self.touched(self.flat(), self.clock.now - timedelta(days=15)); atticus.private_json(atticus.MORNING, {'day': 'x', 'asked': self.clock.now.timestamp()})
        self.assertEqual(self.live(4 / 60, 1 / 60), []); self.big(); self.clock.now += timedelta(minutes=5)
        self.assertEqual(len(self.live(4 / 60, 1 / 60)), 1); self.clock.now += timedelta(minutes=5); self.assertEqual(len(self.live(.1, .1)), 1)
        self.clock.next(); (self.dir / 'nudges.json').unlink()
        self.agents.says = [['x', time.time()]]; self.assertEqual(self.live(.1, .1), []); self.agents.says = []; self.assertEqual(len(self.live(.1, .1)), 1)

    def test_what_a_big_job_left_over(self):
        self.big(); self.assertEqual(self.live(3), ['Boss, 2 of 3 steps of “Plan the trip to Lisbon” got done. Should I keep the rest as a goal?'])
        self.assertEqual(self.answer('yes please'), 'Kept. Plan the trip to Lisbon: 2 of 3 steps done. Next is “Write the plan”. Say “carry on” and I\'ll start.')
        goal, = atticus.goals(); self.assertEqual([(s['done'], s['friday']) for s in goal['steps']], [(True, False), (True, False), (False, True)])
        self.assertIn('## So far\n\nFlights from 420 dollars. -   linkx Finished: nothing\n', goal['text'])
        said, brief = atticus.goal_start(goal); self.assertEqual(brief['request'], 'Write the plan'); self.assertIn('420 dollars', brief['context'])   # she builds on what was found
        self.assertEqual(self.live(3), [])

    def test_no_offer_for_other_jobs(self):
        for more in ({'status': 'done'}, {'status': 'stopped'}, {'big': False}, {'completed': 0}, {'completed': 3}, {'plan': None}, {'goal': {'path': 'x', 'step': 'y'}}, {'resumeJob': {'x': 1}},
                     {'ended': self.clock.now.timestamp() - 50000}):
            self.big(**more); self.assertEqual(self.live(.5), [], more)
        self.big(); self.live(.5); self.assertEqual(self.answer('no thanks'), "Okay, I won't keep it."); self.assertEqual(atticus.goals(), [])
        self.clock.next(); self.big(); self.live(.5); self.assertEqual(self.answer('later'), "Okay, I won't keep it.")

    def test_a_broken_check_is_written_down(self):
        self.agents.headsups = True
        with patch.object(atticus, 'goal_nudge', side_effect=ValueError('x')), patch.object(self.agents, 'calendar_headsups'), patch.object(self.agents, 'tidy_up') as tidied, patch.object(atticus, 'task_problem') as wrote:
            self.agents.tick()
        tidied.assert_called_once()
        self.assertIn('Goal reminder check failed: ValueError: x', wrote.call_args[0][0])

    def test_the_control_room_list(self):
        self.interview(); self.flat(); atticus.goal_new('File taxes', date(2027, 1, 1), [('Find the forms', False)]); gone = atticus.goal_new('Old', None, [('x', False)])
        atticus.goal_edit(gone['path'], lambda g: atticus.goal_line(g, 'Dropped', 'today')); atticus.goal_new('Later', date(2027, 2, 1), [])
        self.assertEqual([(g['title'], g['due'], g['state'], g['done'], g['total'], g['next']) for g in atticus.control_goals()],
                         [('File taxes', '3 days late', 'late', 0, 1, 'Find the forms'), ('Get ready for the interview', 'Friday', '', 0, 4, 'Research Cedar Labs'),
                          ('Later', '1 February', '', 0, 0, ''), ('Move to a new flat', '', '', 0, 2, 'Compare neighbourhoods')])
        self.clock.next(3); self.assertEqual(atticus.control_goals()[1]['state'], 'soon'); self.assertEqual(atticus.control_goals()[1]['due'], 'tomorrow')


@unittest.skipUnless(test_activity.has_playwright(), 'needs node playwright')
class OnThePage(unittest.TestCase):
    """The Goals panel on the real page, at the sizes her window has had: there only with a goal, and it never makes the window scroll."""
    def test_the_panel(self):
        goal = {'title': 'Get ready for the <b>interview</b>', 'done': 2, 'total': 4, 'next': 'Practise the answers out loud', 'due': 'tomorrow', 'state': 'soon'}
        script = r"""
const { chromium } = require('playwright')
;(async () => {
  const [page, state, goal] = process.argv.slice(1), b = await chromium.launch(), out = []
  for (const [w, h] of [[1410, 880], [1410, 818], [1249, 818], [1470, 923]]) {
    const p = await b.newPage({ viewport: { width: w, height: h } })
    await p.addInitScript(() => { window.webkit = { messageHandlers: { control: { postMessage: m => 0 } } } }); await p.goto('file://' + page)
    for (const n of [5, 1, 0]) { await p.evaluate(([s, g, n]) => control.update({ ...s, goals: Array(n).fill(g) }), [JSON.parse(state), JSON.parse(goal), n])
      out.push(await p.evaluate(() => { const box = $('goalBox'), r = e => e.getBoundingClientRect(); return { scroll: document.documentElement.scrollHeight - innerHeight, wide: document.documentElement.scrollWidth - innerWidth,
        hidden: box.hidden, rows: box.querySelectorAll('.goal').length, bold: box.querySelectorAll('b b').length, text: box.innerText, line: new Set([...document.querySelectorAll('.r2 > section:not([hidden])')].map(e => r(e).top)).size,
        inside: [...box.querySelectorAll('.goal *')].every(e => r(e).right <= r(box).right && r(e).bottom <= r(box).bottom) } })) } }
  process.stdout.write(JSON.stringify(out)); await b.close()
})().catch(e => { console.error(e); process.exit(1) })
"""
        out = subprocess.run(['node', '-e', script, str(test_activity.ROOT / 'ui' / 'control.html'), json.dumps(test_overview.CalmLook.FULL), json.dumps(goal)], capture_output=True, text=True, timeout=90,
                             env={**os.environ, 'NODE_PATH': test_activity.NODE_PATH})
        self.assertEqual(out.returncode, 0, out.stderr); seen = json.loads(out.stdout); self.assertEqual(len(seen), 12)
        for n, o in enumerate(seen):
            self.assertEqual((o['scroll'], o['wide'], o['line'], o['inside'], o['bold']), (0, 0, 1, True, 0), n)
            self.assertEqual((o['rows'], o['hidden']), ((3, False), (1, False), (0, True))[n % 3])
            if n % 3 == 0: self.assertIn('+2 more', o['text'])
            if n % 3 == 1:
                for words in ('Goals', '<b>interview</b>', 'Tomorrow', 'Next: Practise the answers', '2 of 4 done'): self.assertIn(words, o['text'])
                self.assertNotIn('more', o['text'])


class Main(unittest.TestCase):
    """The whole ask, from the words to what the app is told."""
    ask = brain.WholeAsk.ask

    def setUp(self):
        p = patch.multiple(atticus, GOALS=str(scratch_dir(self) / 'Goals')); p.start(); self.addCleanup(p.stop)
        p = patch.dict(os.environ, {'ATTICUS_UI': '1'}); p.start(); self.addCleanup(p.stop)
        self.goal = atticus.goal_new('Get ready for the interview', None, STEPS)

    def handed(self, out): return [json.loads(l[2:]) for l in out.splitlines() if l.startswith('⤴ ')]

    def test_carry_on_reaches_the_app(self):
        out, prompts, _ = self.ask({'card': None, 'why': ''}, 'carry on', [], fast=atticus.fast)
        self.assertIn('✓ On it, boss: research Cedar Labs.', out); self.assertEqual(prompts, [])
        brief = self.handed(out)[0]; self.assertEqual(brief['goal'], {'path': self.goal['path'], 'step': 'Research Cedar Labs'}); self.assertLess(out.index('✓'), out.index('⤴'))
        self.assertTrue((self.dir / 'pending-handoffs' / (brief['handoffId'] + '.json')).exists()); self.assertEqual(self.fakes['remember_turn'].call_args[1]['agents'], [brief['handoffId']])
        out, _, _ = self.ask({'card': None, 'why': ''}, 'where were we', [], fast=atticus.fast); self.assertIn('0 of 4 steps done', out); self.assertEqual(self.handed(out), [])

    def test_a_yes_to_her_question_never_reaches_claude(self):
        with patch.multiple(atticus, GOAL_OFFER=str(scratch_dir(self) / 'offer.json')):
            atticus.private_json(atticus.GOAL_OFFER, {'kind': 'quiet', 'path': self.goal['path'], 'title': self.goal['title'], 'asked': time.time()})
            out, prompts, _ = self.ask({'card': None, 'why': ''}, 'drop that', [], fast=atticus.fast, quick_stop_job=lambda t: 'Stopped: a running job.')
        self.assertIn('✓ Dropped “Get ready for the interview”', out); self.assertEqual(prompts, []); self.assertEqual(atticus.goals(), [])

    def test_a_goal_never_reaches_the_big_prompt(self):
        brief = {'request': 'Research', 'goal': {'path': 'p', 'step': 's'}}
        out, prompts, _ = self.ask({'card': brain.card(worker='unclear'), 'why': ''}, 'my goal is to be ready', goal_think=lambda t: t, goal_answer=lambda t, before: ("I'll keep track.", brief))
        self.assertIn("✓ I'll keep track.", out); self.assertEqual(len(self.handed(out)), 1); self.assertEqual(prompts, []); self.fakes['stop_claude'].assert_called(); self.fakes['remember_turn'].assert_called_once()

    def test_not_a_goal_after_all_goes_on_as_usual(self):
        out, prompts, _ = self.ask({'card': brain.card(), 'why': ''}, 'my goal playlist please', goal_think=lambda t: t, goal_answer=lambda t, before: None)
        self.assertIn('✓ Done.', out); self.assertEqual(len(prompts), 1)

    def test_words_about_a_selection_are_not_a_goal(self):
        think = MagicMock(return_value=None)
        self.ask({'card': brain.card(), 'why': ''}, 'my goal is to shorten this', goal_think=think, selection_context=lambda: 'Selected text: x'); think.assert_not_called()

    def test_the_words_are_final_before_it_is_tried(self):
        for words in ('where were we', 'carry on', 'carry on with the interview'): self.assertTrue(atticus.quick_hint(words), words)
        self.assertFalse(atticus.quick_hint('my goal'))


class Job(unittest.TestCase):
    prepare, until = (getattr(agents.AgentTests, name) for name in ('prepare', 'until'))

    def test_a_step_done_in_the_background_is_ticked(self):
        agents.AgentTests.setUp(self)
        p = patch.multiple(atticus, GOALS=str(Path(self.root.name) / 'Goals'), NOTES=self.root.name, DONE=str(Path(self.root.name) / 'Done')); p.start(); self.addCleanup(p.stop)
        for outcome in ('failed', 'done'):
            goal = atticus.goal_new(f'Be ready {outcome}', None, [('Research Cedar Labs', True), ('Practise', False)])
            row = self.manager.prepare({'title': 'Research', 'context': '', 'goal': {'path': goal['path'], 'step': 'Research Cedar Labs'},
                                        'brief': 'RESULT ' + json.dumps({'result': 'It makes sensors. [agent-result {"outcome":"%s","summary":"It makes sensors."}]' % outcome})})
            self.manager.start(row['id'], text=row['brief']); self.until(lambda: bool(row.get('ended')))
            self.assertEqual(row['status'], outcome); self.assertEqual('- [x] Research Cedar Labs' in Path(goal['path']).read_text(), outcome == 'done')
        self.assertIn('Goal · Be ready done: step ticked off', row['changes'])

    def test_a_real_big_job_that_ends_halfway_leads_to_the_question(self):
        agents.AgentTests.setUp(self)
        names = ('GOALS', 'DONE', 'GOAL_NUDGES', 'GOAL_OFFER', 'MORNING')
        p = patch.multiple(atticus, NOTES=self.root.name, friday_style=lambda: {}, recent=lambda: [], **{n: str(Path(self.root.name) / n) for n in names}); p.start(); self.addCleanup(p.stop)
        self.manager.headsups = True; self.manager.box = {}
        noon = datetime.now().replace(hour=12).timestamp()
        with patch.object(self.manager, 'calendar_headsups'), patch.object(self.manager, 'goal_nudges', lambda real=self.manager.goal_nudges: real(noon)):
            row = self.prepare(big=True, brief='RESULT ' + json.dumps({'result': 'The site was down. [agent-result {"outcome":"failed","summary":"The site was down."}]'}))
            self.manager.start(row['id'], text=row['brief']); self.until(lambda: bool(row.get('ended')))
            self.assertEqual((row['status'], row['completed']), ('failed', 1))
            for _ in range(3): self.manager.headsup_at = 0; self.manager.tick()
        said = [e['line'] for e in self.events if e['event'] == 'say']
        self.assertEqual(said, ['Boss, 1 of 2 steps of “Fixture task” got done. Should I keep the rest as a goal?'])


