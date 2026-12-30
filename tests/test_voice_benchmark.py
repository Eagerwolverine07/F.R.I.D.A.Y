import unittest
from pathlib import Path

from tools import voice_benchmark as v

SWIFT = (Path(__file__).resolve().parents[1] / 'Atticus.swift').read_text()


class VoiceBenchmark(unittest.TestCase):
    def test_words_right(self):
        self.assertEqual(v.right('Tailor my resume for this role', 'Tell him I resume for this role.'), 4)
        self.assertEqual(v.right('Tailor my resume', ''), 0)

    def test_only_a_listed_spelling_counts(self):
        self.assertTrue(v.caught('WidgetCo|Widget Co', 'open Widget Co.')); self.assertTrue(v.caught('A-1', 'Find my A-1.'))
        for heard in ('open widget co', 'WidgetCos', ''): self.assertFalse(v.caught('WidgetCo', heard), heard)

    def test_hints_follow_the_app(self):
        got = v.hints(SWIFT, [f'a long playlist name {i}' for i in range(40)], ['Widget Co'])
        self.assertTrue(got.startswith('Widget Co, Atticus, Friday'), got)   # her own words first, as in `hints`
        for word in ('Deepgram', 'tailor my resume', 'Grafana', 'AlphaSense', 'a long playlist name'): self.assertIn(word, got)
        self.assertEqual(len(got), 600)
        order = [SWIFT.index(x, SWIFT.index('var hints: [String]')) for x in ('var all = DictationData.words', 'all.append("Atticus")', 'all += [Prefs.str("wakeWordName")', 'all += lists')]
        self.assertEqual(order, sorted(order))

    def test_new_words_must_not_be_worse(self):
        self.assertTrue(v.verdict((40, 5), (38, 5)))
        for worse in ((37, 6), (50, 4)): self.assertFalse(v.verdict((40, 5), worse), worse)


if __name__ == '__main__':
    unittest.main()
