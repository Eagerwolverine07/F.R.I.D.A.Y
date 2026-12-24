import unittest
from tools import voice_benchmark as v


class VoiceBenchmark(unittest.TestCase):
    def test_score_counts_words_and_names(self):
        self.assertEqual(v.score('Open the control room', ['control room'], 'Open the Control Room.'), (4, 4, 1, 1))
        self.assertEqual(v.score('Search AlphaSense for this company', ['alphasense'], 'Search Health Desense for this company'), (4, 5, 0, 1))
        self.assertEqual(v.score("What is the weather", ['weather'], "What's the weather?"), (4, 4, 1, 1))
        self.assertEqual(v.score('Brief me', ['brief me'], ''), (0, 2, 0, 1))


if __name__ == '__main__':
    unittest.main()
