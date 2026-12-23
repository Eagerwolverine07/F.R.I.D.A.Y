"""22 Dec 2026: "read the daily brief" gave one line of summary, not the news. Her own words, against the real helper."""
import importlib.util, json, os, shutil, sys, tempfile, time, unittest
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

    def test_last_night_s_brief_is_still_there_after_midnight(self):
        self.agent('a', created=time.time() - 17 * 3600)
        self.assertEqual(self.a.brief_today()[0], 'ready')

    def test_still_writing_old_or_unrelated(self):
        self.agent('old', created=time.time() - 19 * 3600)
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
        for phrase in ('read the brief from acme about pricing', 'write a brief for the client', 'get the brief ready', 'read my email', 'read the results'):
            self.assertIsNone(self.a.quick_news(phrase), phrase)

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
