"""22 Dec 2026: "read the daily brief" gave one line of summary, not the news. Her own words, against the real helper."""
import importlib.util, json, os, shutil, sys, tempfile, time, unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_brief', os.path.join(os.path.dirname(__file__), '..', 'atticus.py'))
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)

RESULT = '''Boss, today's brief is ready, with some gaps.
Saved to: /Users/x/Desktop/brief.txt

**Top world events**
1. **Kuwait:** [Reuters](https://reuters.com/a) says a base was hit
- Second story https://example.com/x
'''


class ReadBrief(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.root, True)
        self.a = a
        self.news = os.path.join(self.root, 'newsroom')
        for name, value in (('DIR', self.root), ('NEWS_DIR', self.news)):
            p = mock.patch.object(self.a, name, value); p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(self.a.subprocess, 'Popen'); self.popen = p.start(); self.addCleanup(p.stop)

    def agent(self, ident, title='Daily news brief', status='done', result=RESULT, created=None):
        d = os.path.join(self.root, 'agents', ident); os.makedirs(d)
        with open(os.path.join(d, 'state.json'), 'w') as f:
            json.dump({'title': title, 'status': status, 'result': result, 'created': created or time.time()}, f)

    def ran(self):
        return [c.args[0][2] for c in self.popen.call_args_list]

    def test_reads_every_story_her_newsroom_agent_wrote_today(self):
        self.agent('a')
        for phrase in ('read the daily brief', 'read me the daily brief', "read today's news brief", 'read out the brief', 'read me the actual news',
                       'read the daily briefing out', 'tell me the daily brief', 'get the daily brief ready', 'get the daily brief', 'daily brief',
                       'give me the daily brief', 'give me my morning brief', 'play the news brief', 'read the daily briefing', 'what is in the daily brief',
                       'i want you to read the full breifing', 'i want you to read the full briefing', 'read the results from newsroom agent',
                       'read the results from news room', 'read me the news brief aloud'):
            self.popen.reset_mock()
            self.assertEqual(self.a.quick_news(phrase), 'Here it is, boss.', phrase)
            self.assertEqual(self.ran(), ['--newsroom-read'], phrase)
        with open(os.path.join(self.news, 'reading.json')) as f: saved = json.load(f)
        self.assertEqual(saved['script'], 'Top world events.\nKuwait: Reuters says a base was hit.\nSecond story.')
        self.assertEqual(saved['text'], RESULT)

    def test_her_day_turns_at_five_so_a_late_night_keeps_the_brief_and_noon_does_not(self):
        at = lambda day, hour, minute=0: datetime(2026, 12, day, hour, minute).timestamp()
        self.agent('a', created=at(22, 18, 43))   # her real one
        self.assertEqual(self.a.brief_today(at(23, 1, 30))[0], 'ready')
        self.assertEqual(self.a.brief_today(at(23, 4, 59))[0], 'ready')
        self.assertEqual(self.a.brief_today(at(23, 5, 1))[0], 'none')
        self.assertEqual(self.a.brief_today(at(23, 10))[0], 'none')   # 15 hours old, but yesterday's news
        self.agent('b', created=at(23, 2))   # made at 2 AM: still last night's
        self.assertEqual(self.a.brief_today(at(23, 3))[0], 'ready')
        self.assertEqual(self.a.brief_today(at(23, 12))[0], 'none')

    def test_every_everyday_wording_is_read_aloud(self):
        self.agent('a')
        for words in ('Can you make my daily brief ready?', 'Can you read my brief?', 'Make my brief',   # first two are hers, 23 Dec: both got a summary
                      'I want a news brief', 'Can I get a news brief?', 'Give me a quick news brief', 'Do the news brief', 'Show me the news brief',
                      'Brief me on the news', 'Give me the newsbrief', "Let's hear the news brief", 'Put together my morning brief please',
                      'Read me the news', 'Read the news to me', "What's the news?", "What's the latest news?", 'Play the news', 'Latest news'):
            self.popen.reset_mock()
            self.assertEqual(self.a.fast(words), 'Here it is, boss.', words)
            self.assertEqual(self.ran(), ['--newsroom-read'], words)

    def test_asking_again_while_it_is_being_made_does_not_start_a_second(self):
        self.a.task_event('task.created', 'newsroom-1', kind='newsroom', title='News briefing', deadline=time.time() + 900)
        self.a.task_event('task.started', 'newsroom-1', progress='Gathering the news')
        self.assertIn('Still putting it together', self.a.quick_news('read my brief')); self.assertEqual(self.ran(), [])
        self.a.task_event('task.failed', 'newsroom-1', why='x')
        self.assertIn('making one', self.a.quick_news('read my brief')); self.assertEqual(self.ran(), ['--newsroom'])

    def test_a_brief_that_could_not_be_made_is_said_aloud(self):
        with mock.patch.object(self.a, 'newsroom', side_effect=RuntimeError('no')), mock.patch.object(self.a, 'news_in_app', return_value=True) as said:
            with self.assertRaises(RuntimeError): self.a.newsroom_task()
        self.assertIn('could not finish your news brief', said.call_args[0][1])
        with mock.patch.object(self.a, 'newsroom', side_effect=RuntimeError('no')), mock.patch.object(self.a, 'news_in_app', return_value=False), \
             mock.patch.object(self.a, 'news_speak') as speak, mock.patch.object(self.a, 'news_spoken'):
            with self.assertRaises(RuntimeError): self.a.newsroom_task()
        self.assertIn('could not finish', speak.call_args[0][0])

    def test_a_crash_in_an_instant_answer_leaves_a_trace(self):
        """A bug here looked exactly like "not a brief ask", so the AI summed it up and nobody knew why."""
        with mock.patch.object(self.a, 'brief_today', side_effect=NameError('oops')): self.assertIsNone(self.a.quick_answer('read my brief'))
        self.assertIn('Instant answer quick_news crashed (NameError: oops)', ''.join(self.a.task_problems()))
        os.remove(os.path.join(self.root, 'tasks-problems.log'))
        with mock.patch.object(self.a, 'brief_today', side_effect=OSError('offline')): self.assertIsNone(self.a.quick_answer('read my brief'))
        self.assertEqual(self.a.task_problems(), [])

    def test_still_writing_old_or_unrelated(self):
        self.agent('old', created=time.time() - 25 * 3600)
        self.agent('other', title='Resume for Acme')
        self.assertIn('making one', self.a.quick_news('read the daily brief')); self.assertEqual(self.ran(), ['--newsroom'])
        self.popen.reset_mock(); self.agent('now', status='running', result='')
        self.assertIn('still being written', self.a.quick_news('read the daily brief')); self.assertEqual(self.ran(), [])

    def test_the_newest_of_the_two_kinds_of_brief_is_read(self):
        self.agent('a', created=time.time() - 60)
        os.makedirs(self.news, exist_ok=True)
        with open(os.path.join(self.news, 'x.md'), 'w') as f: f.write('# Newsroom\n\nBuilt in story\n\n## Sources\n- no\n')
        state, text = self.a.brief_today()
        self.assertEqual((state, self.a.brief_script(text)), ('ready', 'Newsroom.\nBuilt in story.'))

    def test_other_asks_are_left_alone(self):
        self.agent('a')
        self.assertIn('briefing together', self.a.quick_news('read me my morning briefing'))
        for phrase in ('read the brief from acme about pricing', 'write a brief for the client', 'get the brief ready', 'read my email', 'read the results',
                       'news brief every day at 9 am', 'do not read my news brief', 'i have news for you', 'let me tell you the news', 'read the story', 'open the news'):
            self.assertIsNone(self.a.quick_news(phrase), phrase)

    def test_stop_the_brief(self):
        with mock.patch.object(self.a, 'news_stop') as stop:
            for phrase in ('stop the news brief', 'stop reading the brief', 'stop my daily brief'):
                self.assertEqual(self.a.quick_news(phrase), 'Stopped.', phrase)
        self.assertEqual(stop.call_count, 3)

    def test_her_logged_words_go_through_the_whole_instant_path(self):
        self.agent('a')
        for words in ('Get the Daily Brief ready.', 'Get the daily brief ready.', 'Can you read me the daily brief, please?'):
            self.assertEqual(self.a.fast(words), 'Here it is, boss.', words)
        for words in ('Brief me.', 'brief me', 'Uh, brief me?'):
            self.assertIn('briefing together', self.a.fast(words), words)

    def test_the_done_line_says_how_to_hear_it(self):
        line = self.a.announce_line({'status': 'done', 'title': 'Daily news brief', 'summary': 'Three stories.'})
        self.assertEqual(line, 'Done, boss. Your news brief is ready. Say "read the daily brief" to hear it.')
        self.assertEqual(self.a.announce_line({'status': 'done', 'title': 'Build', 'summary': 'All green.'}), 'Done, boss. All green.')


if __name__ == '__main__':
    unittest.main()
