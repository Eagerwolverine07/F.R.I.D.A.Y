"""tools/hearing_check.py picks her speech model on her own recordings: it must count mistakes right, ask as the app asks, and never pick on a broken run."""
import json, os, stat, subprocess, sys, tempfile, unittest, wave
from pathlib import Path

from tests import run_swift
from tools import hearing_check as h

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / 'Atticus.swift').read_text()
HINTS = ['Lacy', 'I-9', 'F.R.I.D.A.Y', 'Famous songs 🔥', 'My playlist #10', '🔥', '90’s Kid📼', 'A name far too long for anybody to ever say aloud', 'Beyoncé', 'Unc  music', *(f'name {i}' for i in range(200))]
# stands in for whisper.cpp's server: hears what the model file says it hears, and keeps the form it was sent
SERVER = '''#!%s
import http.server, json, os, sys
a = sys.argv; model = a[a.index('-m') + 1]; told = open(model).read().split('|')
if told[0] == 'broken': sys.exit(1)
seen = {}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *x): pass
    def say(self, body): self.send_response(200); self.send_header('content-length', str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self): self.say(b'')
    def do_POST(self):
        form = self.rfile.read(int(self.headers['content-length'])); open(model + '.form', 'wb').write(form)
        self.say(json.dumps({'segments': [{'text': ' ' + told[0], 'no_speech_prob': 0.1}, {'text': ' made up', 'no_speech_prob': 0.9}]}).encode())
http.server.HTTPServer(('127.0.0.1', int(a[a.index('--port') + 1])), H).serve_forever()
''' % sys.executable


class HearingCheck(unittest.TestCase):
    def test_mistakes_are_counted(self):
        for said, heard, n in (('Open a new Claude chat', 'Open a new claude chat.', 0), ('Open a new Claude chat', 'Open Unyue Cloud Chat', 3), ('Find my I-9', 'find my i9', 0), ('Brief me', '', 2),
                               ('Brief me', 'Brief me. Brief me.', 0), ('Brief me', 'Brief me. Brief me. Brief me', 0), ('Brief me', 'Beef me beef me', 1), ('Brief me', 'Brief me now please', 2)):
            self.assertEqual(h.wrong(said, heard), n, heard)

    def test_the_pick(self):
        self.assertEqual(h.best({'base.en': (60, .2), 'turbo': (10, 1.8), 'small.en': (30, .5)}, 'base.en'), 'turbo')
        self.assertEqual(h.best({'base.en': (60, .2), 'turbo': (10, 1.8), 'small.en': (13, .5)}, 'base.en'), 'small.en')   # as good, and quicker
        self.assertEqual(h.best({'base.en': (60, .2), 'turbo': (10, 2.6), 'small.en': (30, .5)}, 'base.en'), 'small.en')   # too slow to live with
        self.assertEqual(h.best({'base.en': (13, .9), 'turbo': (10, 1.8), 'small.en': (12, .5)}, 'base.en'), 'base.en')   # no clear gain: nothing changes
        self.assertEqual(h.best({'turbo': (10, 3.5), 'base.en': (60, .2)}, 'turbo'), 'turbo')

    def test_whisper_is_told_what_the_app_tells_it(self):
        self.assertTrue(h.prompt(HINTS).startswith('Lacy, I-9, F.R.I.D.A.Y, Famous songs, 90’s Kid, Beyoncé, Unc music, name 0'))
        self.assertLessEqual(len(h.prompt(HINTS)), 600)
        a = SWIFT.index('    static func prompt('); body = SWIFT[a:SWIFT.index('    private func pass(', a)]
        said = run_swift(self, 'import Foundation\nenum W {\n' + body + '}\nprint(W.prompt(' + json.dumps(HINTS, ensure_ascii=False) + '))')
        self.assertEqual(said.strip(), h.prompt(HINTS))

    def scene(self, apple='open the control room', clips=12):
        root = Path(tempfile.mkdtemp(prefix='friday-ear-')); self.addCleanup(__import__('shutil').rmtree, root, True)
        (root / 'bin').mkdir(); (root / 'conf/benchmark').mkdir(parents=True); (root / 'far').mkdir()
        (root / 'bin/whisper-server').write_text(SERVER)
        (root / 'bin/apple').write_text(f'#!/bin/sh\nfor f in "$@"; do printf "0.30\\t{apple}\\n"; done\n')
        for f in (root / 'bin').iterdir(): f.chmod(0o755)
        (root / 'conf/settings.json').write_text(json.dumps({'dictateWords': ['Widget Co']}))
        (root / 'conf/benchmark/results.json').write_text(json.dumps([{'said': 'Open the control room'}] * clips))
        for i in range(1, clips + 1):
            with wave.open(str(root / f'conf/benchmark/{i}.wav'), 'w') as w: w.setparams((1, 2, 16000, 0, 'NONE', '')); w.writeframes(b'\x00\x10' * 800)
        return root

    def run_it(self, root, now, **models):
        for name, hears in models.items(): (root / name).write_text(hears)
        return subprocess.run([sys.executable, str(ROOT / 'tools/hearing_check.py'), str(root / 'conf'), str(ROOT / 'Atticus.swift'), str(root / 'bin/apple'), str(root / 'far'), str(root / 'win'), now,
                               *(f'{n}={root / n}' for n in models)], capture_output=True, text=True, env={**os.environ, 'PATH': f"{root / 'bin'}:{os.environ['PATH']}"}, timeout=100)

    def test_the_better_model_wins_and_is_asked_as_the_app_asks(self):
        root = self.scene(apple='open the patrol room')
        got = self.run_it(root, 'base', base='open the patrol broom', turbo='open the control room')
        self.assertEqual((got.returncode, (root / 'win').read_text()), (0, 'turbo'), got.stdout + got.stderr)
        self.assertIn('48 wrong words before, 0 now', got.stdout)   # 2 wrong words, 12 recordings, each played twice; the made-up segment is dropped
        form = (root / 'turbo.form').read_bytes().decode('utf-8', 'replace')
        for field, value in (('no_language_probabilities', 'true'), ('response_format', 'verbose_json'), ('language', 'en'), ('temperature', '0')):
            self.assertRegex(form, f'name="{field}"\r\n\r\n{value}\r\n')
            self.assertIn(f'field("{field}", ', SWIFT)
        self.assertRegex(form, 'name="prompt"\r\n\r\nWidget Co, Atticus, ')
        with wave.open(str(root / 'far/far-0.wav')) as w: self.assertEqual((w.getnframes(), w.getframerate()), (800, 16000))

    def test_a_broken_model_is_named_and_the_rest_go_on(self):
        root = self.scene()
        got = self.run_it(root, 'base', base='open the patrol broom', small='broken')
        self.assertIn('NOT CHECKED  small', got.stdout)
        self.assertEqual((got.returncode, (root / 'win').read_text()), (0, 'apple'), got.stdout)

    def test_no_winner_without_a_fair_comparison(self):
        root = self.scene()
        for case, got in (('today\'s model did not run', self.run_it(root, 'base', base='broken', turbo='open the control room')), ('no recordings', self.run_it(self.scene(clips=3), 'base', base='x'))):
            self.assertEqual(got.returncode, 3, case); self.assertIn('FAIL', got.stdout, case)
        self.assertFalse((root / 'win').exists())


if __name__ == '__main__':
    unittest.main()
