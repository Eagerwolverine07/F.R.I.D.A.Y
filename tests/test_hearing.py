"""F.R.I.D.A.Y hearing: Deepgram listens with Apple as the backup. Voice commands, the credit estimate, and the app wiring."""
import importlib.util, json, os, sys, tempfile, unittest
from unittest import mock

os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
ROOT = os.path.join(os.path.dirname(__file__), '..')
spec = importlib.util.spec_from_file_location('atticus_hearing', os.path.join(ROOT, 'atticus.py'))
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
with open(os.path.join(ROOT, 'Atticus.swift'), encoding='utf-8') as f: SWIFT = f.read()
KEY = '0123456789abcdef' * 2 + '01234567'


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.patches = [mock.patch.object(a, 'DIR', self.dir), mock.patch.object(a, 'DEEPGRAM', os.path.join(self.dir, 'deepgram.json')),
                        mock.patch.object(a, 'DEEPGRAM_CURL', os.path.join(self.dir, 'deepgram.curl'))]
        for p in self.patches: p.start()

    def tearDown(self):
        for p in self.patches: p.stop()

    def connect(self):
        with open(a.DEEPGRAM_CURL, 'w') as f: f.write(f'header = "Authorization: Token {KEY}"\n')
        a.private_json(a.DEEPGRAM, {'on': True, 'voice': 'aura-2-pandora-en', 'name': 'Pandora'})

    def ears(self):
        with open(a.DEEPGRAM) as f: return json.load(f).get('ears')

    def test_without_deepgram(self):
        self.assertEqual(a.quick_voice('use deepgram for hearing'), 'Deepgram isn’t connected yet. Say “connect Deepgram” first.')
        self.assertEqual(a.quick_voice('which hearing are you using'), 'I listen with Apple’s speech recognition.')
        self.assertEqual(a.quick_voice('use apple for hearing'), 'Done. I’ll listen with Apple’s speech recognition.')
        self.assertFalse(os.path.exists(a.DEEPGRAM))   # nothing to switch off

    def test_switching(self):
        self.connect()
        self.assertEqual(a.quick_voice('which hearing are you using'), 'I listen with Deepgram, with Apple’s speech recognition as the backup.')
        for phrase in ('use apple for hearing', 'switch hearing to apple', 'listen with apple speech', 'switch my speech recognition to mac'):
            self.assertEqual(a.quick_voice(phrase), 'Done. I’ll listen with Apple’s speech recognition.', phrase)
            self.assertIs(self.ears(), False)
            with open(a.DEEPGRAM) as f: self.assertTrue(json.load(f)['on'])   # her voice is untouched
        self.assertIn('Say “use Deepgram for hearing” to switch.', a.quick_voice('how are you hearing me'))
        for phrase in ('use deep gram for hearing', 'switch listening to deepgram', 'listen using deepgram'):
            self.assertEqual(a.quick_voice(phrase), 'Done. I’ll listen with Deepgram, with Apple as the backup.', phrase)
            self.assertIs(self.ears(), True)
        for phrase in ('use deepgram for hearing', 'which hearing are you using'):
            self.assertTrue(a.QUICK_HINT.search(phrase), phrase)

    def test_listening_counts_in_the_credit_estimate(self):
        self.connect()
        with open(os.path.join(self.dir, 'deepgram-usage.json'), 'w') as f: json.dump({'total': 100000, 'listen_seconds': 600.0}, f)
        with mock.patch.object(a, 'http_json', side_effect=a.SpotifyError(403, 'insufficient permissions')):
            self.assertTrue(a.quick_voice('how much credit is left').startswith('By my count I’ve used about $3.08 of the free $200, so roughly $196.92 is left.'))

    def test_unrelated_words_pass_through(self):
        for phrase in ('listen to this song', 'play some music', 'use the pandora voice'):
            self.assertIsNone(a.quick_hearing(phrase), phrase)


class WiringTests(unittest.TestCase):
    def test_deepgram_listens_alongside_apple(self):
        for piece in ('final class DeepgramEar: NSObject, URLSessionWebSocketDelegate {', '"wss://api.deepgram.com/v1/listen"',
                      'URLQueryItem(name: "model", value: "nova-3")', 'URLQueryItem(name: "keyterm", value: $0)',
                      'request.setValue("Token " + key, forHTTPHeaderField: "Authorization")',
                      'task?.send(.string("{\\"type\\":\\"CloseStream\\"}")) { _ in }',
                      'if !whisper && !dictate, let key = earKey, let e = DeepgramEar(key: key, rate: want.sampleRate, terms: earTerms) {',
                      'self?.speechInputs?.yield(AnalyzerInput(buffer: out)); earNow?.send(out)',
                      'self?.speechInputs?.yield(AnalyzerInput(buffer: buf)); earNow?.send(buf)',
                      'if activeSpeechSegment == segment && ear == nil { heard(stitchTranscript(part.base, part.done + part.live)) }',
                      'self.engine.stop { inputs?.finishAll(); whisperFlush?(); earFlush?() }',
                      'heard(final); Task { await an?.cancelAndFinishNow() }; once(true); return',
                      'ear = nil; earPausedUntil = Date().addingTimeInterval(300)',
                      'guard deepgram["ears"] as? Bool != false, Date() > earPausedUntil,',
                      'out.count < 60', 'used["listen_seconds"]'):
            self.assertIn(piece, SWIFT)
        self.assertEqual(SWIFT.count('earDrop()'), 4)   # defined once; used by a new listen, hush and a card reply's stop
        self.assertNotIn('Authorization: Token', SWIFT)   # the key is read from its file, never written into the app

    def test_she_stops_waiting_once_you_have_finished(self):
        for piece in ('URLQueryItem(name: "utterance_end_ms", value: "1000")',
                      'if j["speech_final"] as? Bool == true { settled = !finals.isEmpty }',
                      'guard w != sent || settled && !wasSettled else { return }',   # the same words again do not restart the clock
                      'if settled { let w = words; drop(); return done(w) }',          # all confirmed: no flush wait
                      'let early = ear?.settled == true && Self.soundsFinished(now)',
                      'if early && Date().timeIntervalSince(voiceAt) < 0.4 {',
                      'DispatchQueue.main.asyncAfter(deadline: .now() + (early ? endSettled : endPause), execute: q)',
                      'var endSettled: Double { conversing ? 0.8 : 0.5 }', 'var endPause: Double { conversing ? 2.0 : 1.3 }'):
            self.assertIn(piece, SWIFT)
        # the trailing-word list, mirrored: these keep the full pause
        body = SWIFT[SWIFT.index('static func soundsFinished'):]
        body = body[:body.index('.contains(w)')]
        for w in ('"and"', '"um"', '"the"', '"because"', '"with"'):
            self.assertIn(w, body)
        for w in ('"tomorrow"', '"please"', '"friday"'):
            self.assertNotIn(w, body)

    def test_names_stay_clear_of_test_slices(self):
        block = SWIFT[SWIFT.index('    // F.R.I.D.A.Y hearing'):SWIFT.index('    // Characters sent this month')]
        for name in ('    func start(', '    func stop()', '    func say', '    func play(', '    func hush'):
            self.assertNotIn(name, block)


if __name__ == '__main__':
    unittest.main()
