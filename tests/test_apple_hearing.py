"""Amber chose Apple speech recognition as her only hearing (10 Dec 2026). Deepgram may still be her voice,
but it must never be the thing that listens, even with a Deepgram key connected."""
import os, re, unittest

ROOT = os.path.join(os.path.dirname(__file__), '..')
def read(name):
    with open(os.path.join(ROOT, name), encoding='utf-8') as f: return f.read()


class AppleOnlyHearing(unittest.TestCase):
    def test_the_app_never_opens_a_deepgram_listening_socket(self):
        # Deepgram's speech-to-text lives at /v1/listen; its voice is /v1/speak, which stays allowed.
        self.assertNotIn('deepgram.com/v1/listen', read('Atticus.swift'))

    def test_there_is_no_switch_to_turn_deepgram_hearing_on(self):
        py = read('atticus.py')
        self.assertIsNone(re.search(r'^def quick_hearing\(', py, re.M), 'the "use Deepgram for hearing" switch is back')
        self.assertNotIn("'ears'", py, 'a saved Deepgram hearing setting is back')


if __name__ == '__main__':
    unittest.main()
