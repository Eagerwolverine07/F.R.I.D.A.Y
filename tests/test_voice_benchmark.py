import os
import unittest
from pathlib import Path

from tools import voice_benchmark as v

ROOT = Path(__file__).resolve().parents[1]


class VoiceBenchmark(unittest.TestCase):
    def test_words_right(self):
        self.assertEqual(v.right('Tailor my resume for this role', 'Tell him I resume for this role.'), 4)
        self.assertEqual(v.right('Tailor my resume', ''), 0)

    def test_the_hints_are_the_apps_own_and_the_new_words_survive_her_playlists(self):
        got = v.hints((ROOT / 'Atticus.swift').read_text(), ['a long playlist name'] * 40)
        for word in ('Friday', 'Deepgram', 'tailor my resume', 'Grafana', 'AlphaSense', 'a long playlist name'): self.assertIn(word, got)
        self.assertEqual(len(got), 600)

    def test_the_fix_must_not_be_worse(self):
        self.assertTrue(v.verdict((40, 5, 0), (38, 5, 0)))
        for worse in ((37, 6, 0), (50, 4, 0), (50, 6, 1)): self.assertFalse(v.verdict((40, 5, 0), worse), worse)

    def test_every_sentence_is_labelled_the_way_the_app_takes_it(self):
        for said, start in v.SENTENCES: self.assertEqual(bool(v.resume_ask(ROOT / 'atticus.py').search(said)), start, said)

    def test_loading_a_version_leaves_the_path_alone(self):
        before = os.environ['PATH']; v.resume_ask(ROOT / 'atticus.py'); self.assertEqual(os.environ['PATH'], before)


if __name__ == '__main__':
    unittest.main()
