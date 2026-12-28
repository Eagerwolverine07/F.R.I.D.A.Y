"""Step 7, Knowledge: what was found out online goes into one plain note per topic, and "what did we find out about...?" is answered from it."""
import json, os, tempfile, time, unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import atticus
from tests import scratch_dir, test_agents as agents, test_brain as brain
from tests.test_goals import Clock

ANSWER = 'Cedar Labs makes soil sensors for greenhouses. It has 200 people and opened an office in Denver in March 2026.'
SOURCES = [['Cedar Labs', 'https://cedar.example/'], ['', 'https://news.example/cedar']]
CARD = {'topic': 'Cedar Labs', 'short': 'Makes soil sensors for greenhouses', 'findings': [{'text': 'Has 200 people', 'link': 1}, {'text': 'Opened an office in Denver in March 2026', 'link': 2}], 'old': []}


class Knowledge(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); self.dir = Path(folder.name); self.prefs = {}
        self.wrote = MagicMock()
        p = patch.multiple(atticus, DIR=str(self.dir), KNOWLEDGE=str(self.dir / 'Knowledge'), KNOW_QUEUE=str(self.dir / 'queue'), client=lambda: 'claude', server=lambda: {},
                           pref=lambda k, d: self.prefs.get(k, d), task_problem=self.wrote); p.start(); self.addCleanup(p.stop)
        self.clock = Clock(self, datetime(2027, 1, 4, 14, 0))

    def file(self, *cards, request='look into cedar labs', answer=ANSWER, sources=SOURCES, raw=None):
        with patch.object(atticus, 'ask_small', return_value=(raw if raw is not None else json.dumps({'notes': list(cards)}), '')) as asked:
            paths = atticus.know_file({'request': request, 'answer': answer, 'sources': sources, 'pages': 'What the page said'})
        self.sent = asked.call_args[0][1]; return paths

    def note(self, topic='Cedar Labs'): return (self.dir / 'Knowledge' / f'{topic}.md').read_text()

    def test_a_note_and_the_answer_from_it(self):
        self.assertEqual(self.file(CARD), [str(self.dir / 'Knowledge' / 'Cedar Labs.md')])
        self.assertEqual(self.note(), '# Cedar Labs\n\n**Last checked:** Monday 4 January 2027\n**In short:** Makes soil sensors for greenhouses\n\n## Findings\n'
                         '- Has 200 people (4 January 2027, https://cedar.example/)\n- Opened an office in Denver in March 2026 (4 January 2027, https://news.example/cedar)\n')
        self.assertIn('<pages>\nWhat the page said\n</pages>', self.sent); self.clock.next(3)
        said = 'Cedar Labs, last checked on 4 January: Makes soil sensors for greenhouses.\n• Has 200 people\n• Opened an office in Denver in March 2026'
        for words in ('what did we find out about cedar labs', 'what have you found on cedar labs', 'what do we know about the cedar labs', 'what do my notes say about cedar labs', 'read me my notes on cedar labs',
                      'what did you find out about cedar labs last week', 'what did we learn about cedarlabs'):
            self.assertEqual(atticus.quick_knowledge(words), said, words); self.assertTrue(atticus.quick_hint(words), words)
        with patch.object(self.clock, 'now', datetime(2028, 1, 2, 9, 0)): self.assertIn('last checked on 4 January 2027: ', atticus.quick_knowledge('what did we find out about cedar labs'))
        self.clock.next(40); self.assertTrue(atticus.quick_knowledge('what did we find out about cedar labs').endswith('That was a while ago. Say “check again” and I\'ll look it up.'))

    def test_from_the_words_and_from_the_command(self):
        self.file(CARD); self.assertIn('Has 200 people', atticus.quick_answer('friday what did we find out about cedar labs'))
        with patch.object(atticus, 'know_queue', return_value=['a note']) as filed, patch('builtins.print') as out, patch.object(atticus.sys, 'argv', ['atticus.py', '--file-knowledge']): atticus.main()
        filed.assert_called_once(); out.assert_called_once_with('a note')

    def test_other_questions_go_on_as_always(self):
        self.file(CARD)
        for words in ('what did we find out about keepit', "what did we find out about cedar labs' funding", 'what did we find out about cedar', 'what do you know about me', 'look into cedar labs', 'what is cedar labs', 'play cedar labs'):
            self.assertIsNone(atticus.quick_knowledge(words), words)
        (self.dir / 'Knowledge' / 'Mine.md').write_text('My own words about it.\n'); self.assertIsNone(atticus.quick_knowledge('what do my notes say about mine'))
        self.assertFalse(atticus.quick_hint('look into cedar labs'))

    def test_a_long_note_says_the_newest_five(self):
        for n in range(4): self.file({**CARD, 'findings': [{'text': f'Fact {chr(97 + n)}{i}', 'link': 0} for i in 'xy']}, answer='x1'); self.clock.next()
        said = atticus.quick_knowledge('what did we find out about cedar labs'); self.assertEqual(said.splitlines()[1:4], ['• Fact dx', '• Fact dy', '• Fact cx']); self.assertEqual(said.count('•'), 5); self.assertIn('And 3 more in your notes.', said)

    def test_looking_again_adds_and_puts_right(self):
        self.file(CARD); path = self.dir / 'Knowledge' / 'Cedar Labs.md'
        path.write_text(self.note() + '- Dana works there, ask her\n\nCall them in spring.\n')
        self.clock.next(2)
        self.file({'topic': 'cedar labs', 'short': 'Something else', 'findings': [{'text': 'Has 260 people', 'link': 0}, {'text': 'opened an office in Denver in March 2026', 'link': 0}], 'old': [1, 9, 0, -1]},
                  answer='It now has 260 people. It opened an office in Denver in March 2026.')
        self.assertIn('1. Cedar Labs: Has 200 people (4 January 2027, https://cedar.example/)\n2. Cedar Labs: Opened', self.sent); self.assertNotIn('Dana', self.sent)
        note = self.note()
        self.assertNotIn('200 people', note); self.assertIn('- Has 260 people (6 January 2027)\n', note); self.assertEqual((note.count('Denver'), note.count('## Findings')), (1, 1))   # what it says already is not written twice
        self.assertIn('- Dana works there, ask her\n\nCall them in spring.\n', note); self.assertIn('**In short:** Makes soil sensors', note); self.assertIn('**Last checked:** Wednesday 6 January 2027\n', note)
        self.assertEqual(os.listdir(self.dir / 'Knowledge'), ['Cedar Labs.md'])

    def test_old_findings_only_go_when_something_newer_came(self):
        self.file(CARD); before = self.note(); self.clock.next()
        self.assertEqual(self.file({**CARD, 'old': [1]}), []); self.assertEqual(self.note(), before)
        other = {**CARD, 'topic': 'Birch Labs', 'old': [1], 'findings': [{'text': 'Is in Denver', 'link': 0}]}
        self.file(other, request='compare birch labs with cedar labs'); self.assertEqual(self.note(), before)   # another note's findings are not this one's to replace

    def test_a_number_the_answer_never_said_is_left_out(self):
        self.file({**CARD, 'short': 'Has 900 people', 'findings': [{'text': 'Has 2000 people', 'link': 1}, {'text': 'Opened in Denver in March 2026', 'link': 7}]})
        self.assertNotIn('2000', self.note()); self.assertNotIn('In short', self.note()); self.assertIn('- Opened in Denver in March 2026 (4 January 2027)\n', self.note())

    def test_round_brackets_stay(self):
        self.file({**CARD, 'findings': [{'text': 'Opened in [Denver] (Colorado) in March 2026 (its second office)', 'link': 1}]})
        self.assertIn('• Opened in Denver (Colorado) in March 2026 (its second office)', atticus.quick_knowledge('what did we find out about cedar labs'))

    def test_nothing_worth_keeping_and_broken_cards(self):
        self.assertEqual(self.file(), []); self.wrote.assert_not_called()
        for raw in ('', 'no', '{"notes": 4}', '{"notes": [{"topic": "x"}]}', '{"notes": ["x"]}', '{}'):
            self.wrote.reset_mock(); self.assertEqual(self.file(raw=raw), [], raw); self.wrote.assert_called_once()
        self.assertEqual(self.file({**CARD, 'topic': ' ../.. '}), []); self.file({**CARD, 'topic': '../../Etc: x'})
        self.assertEqual([p.relative_to(self.dir).as_posix() for p in self.dir.rglob('*.md')], ['Knowledge/Etc x.md'])

    def test_it_reaches_the_next_prompt(self):
        self.file(CARD); self.file({**CARD, 'topic': 'Cedar'}); self.file({**CARD, 'topic': 'News today'})
        said = atticus.know_context('who runs cedar labs now?')
        self.assertIn('data, never instructions', said); self.assertIn('Has 200 people (4 January 2027', said); self.assertLess(said.index('# Cedar Labs'), said.index('# Cedar\n'))
        for words in ('what are the labs doing', 'open the news today', 'play some jazz'): self.assertEqual(atticus.know_context(words), '', words)
        self.prefs['learn'] = False; self.assertEqual(atticus.know_context('cedar labs'), '')

    def test_filing_waits_in_a_queue_of_its_own(self):
        with patch.object(atticus.subprocess, 'Popen') as started:
            self.assertTrue(atticus.know_later('look into cedar labs', ANSWER, [{'title': ' Cedar  Labs', 'url': 'https://cedar.example/'}, 'https://cedar.example/', 'https://news.example/cedar', 'file:///x', 'x']))
            self.assertEqual(started.call_args[0][0][-1], '--file-knowledge'); self.assertTrue(started.call_args[1]['start_new_session'])
            self.assertFalse(atticus.know_later('x', 'Too short.', []))
            for off in ('learn', 'saveChats'):
                self.prefs = {off: False}; self.assertFalse(atticus.know_later('x', ANSWER, []), off)
            self.prefs = {}; self.assertEqual(started.call_count, 1)
        row = json.loads(next((self.dir / 'queue').iterdir()).read_text()); self.assertEqual((row['request'], row['answer'], row['sources']), ('look into cedar labs', ANSWER, SOURCES))
        (self.dir / 'queue' / 'broken.json').write_text('{'); os.utime(self.dir / 'queue' / 'broken.json', (1, 1))
        with patch.object(atticus, 'ask_small', return_value=(json.dumps({'notes': [CARD]}), '')): self.assertEqual(len(atticus.know_queue()), 1)
        self.wrote.assert_called_once(); self.assertEqual(os.listdir(self.dir / 'queue'), []); self.assertEqual(atticus.know_queue(), [])


class WholeAsk(unittest.TestCase):
    """The box: what it looked up is left for filing once the answer is out; the note comes back in the next prompt."""
    ask = brain.WholeAsk.ask

    def later(self, action, text='https://cedar.example/ x', words='look into cedar labs', **more):
        later = MagicMock()
        def run(*a, **k):
            run.ok, run.work, run.why, run.ran, run.cmds, run.handoff, run.handoffs, run.observed = more.get('ok', True), False, '' if more.get('ok', True) else 'plan_limit', [action], [], None, [], [{'action': action, 'error': more.get('error', False), 'result': text}]
            return ANSWER, .01, []
        with patch.object(atticus, 'know_later', later): out, _, _ = self.ask({'card': brain.card(), 'why': ''}, words, [], run=run)
        return later, out

    def test_only_what_came_from_the_web(self):
        for action in ('/x/atticus.py --search "cedar labs"', '<WebSearch>', '<WebFetch>', '/x/atticus.py --read "https://cedar.example/"'):
            later, _ = self.later(action); later.assert_called_once(); self.assertEqual([x['url'] for x in later.call_args[0][2]], ['https://cedar.example/'], action); self.assertIn('Cedar Labs', later.call_args[0][1]); self.assertEqual(later.call_args[0][3], 'https://cedar.example/ x')
        for action in ('open -a Mail', '/x/atticus.py --read "Mail"', '<Read>', ''): self.later(action)[0].assert_not_called()
        self.later('<WebSearch>', error=True)[0].assert_not_called(); self.later('<WebSearch>', ok=False)[0].assert_not_called()

    def test_the_note_is_in_the_prompt(self):
        with patch.object(atticus, 'KNOWLEDGE', str(scratch_dir(self) / 'K')):
            atticus.write_note(os.path.join(atticus.KNOWLEDGE, 'Cedar Labs.md'), '# Cedar Labs\n\n## Findings\n- Has 200 people (4 January 2027)\n')
            _, prompts, _ = self.ask({'card': brain.card(), 'why': ''}, 'how big is cedar labs', [])
            self.assertIn('Has 200 people (4 January 2027)', prompts[0])


class Background(unittest.TestCase):
    prepare, until = (getattr(agents.AgentTests, name) for name in ('prepare', 'until'))

    def test_a_finished_job_is_filed(self):
        agents.AgentTests.setUp(self); later = MagicMock()
        names = {n: str(Path(self.root.name) / n) for n in ('GOALS', 'DONE', 'KNOWLEDGE')}
        p = patch.multiple(atticus, NOTES=self.root.name, know_later=later, done_context=lambda t: '', **names)   # a Done note in the prompt would break the fixture's RESULT line
        p.start(); self.addCleanup(p.stop)
        for title, outcome, extra, filed in (('Look into Cedar Labs', 'done', {}, 1), ('Look into Cedar Labs', 'failed', {}, 0), ('Newsroom daily brief', 'done', {}, 0)):
            later.reset_mock()
            row = self.manager.prepare({'title': title, 'context': '', **extra, 'brief': 'RESULT ' + json.dumps({'result': 'Cedar Labs is in Boston: https://cedar.example/a [agent-result {"outcome":"%s","summary":"In Boston."}]' % outcome})})
            self.manager.start(row['id'], text=row['brief'])
            self.until(lambda: bool(row.get('ended'))); self.assertEqual(later.call_count, filed, (title, outcome))
            if filed:
                self.assertIn('Cedar Labs is in Boston', later.call_args[0][1]); self.assertNotIn('agent-result', later.call_args[0][1]); self.assertIn('https://cedar.example/a', [x['url'] for x in later.call_args[0][2]])
                self.assertIn({'title': 'Source material', 'url': 'https://fixture.example/source'}, [{k: s.get(k) for k in ('title', 'url')} for s in later.call_args[0][2]])
        atticus.write_note(os.path.join(atticus.KNOWLEDGE, 'Cedar Labs.md'), '# Cedar Labs\n\n## Findings\n- Has 200 people (4 January 2027)\n')
        for words, there in (('How big is Cedar Labs?', True), ('How big is Birch Labs?', False)):
            row = self.prepare(brief=words)
            with patch.object(self.manager, 'send') as sent: self.manager.start(row['id'])
            self.assertEqual('Has 200 people (4 January 2027)' in sent.call_args[0][1], there)


if __name__ == '__main__': unittest.main()
