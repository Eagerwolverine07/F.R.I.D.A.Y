"""F.R.I.D.A.Y Deepgram voice: private key entry, voice choice by name, credit left, one engine at a time, app wiring. No network."""
import importlib.util, json, os, stat, sys, tempfile, time, unittest
from unittest import mock

os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
ROOT = os.path.join(os.path.dirname(__file__), '..')
spec = importlib.util.spec_from_file_location('atticus_deepgram', os.path.join(ROOT, 'atticus.py'))
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
SWIFT = open(os.path.join(ROOT, 'Atticus.swift')).read()
KEY = '0123456789abcdef' * 2 + '01234567'   # 40 characters, like a real Deepgram key


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.patches = [mock.patch.object(a, 'DIR', self.dir)] + [
            mock.patch.object(a, name, os.path.join(self.dir, file)) for name, file in (
                ('DEEPGRAM', 'deepgram.json'), ('DEEPGRAM_CURL', 'deepgram.curl'), ('KOKORO', 'kokoro.json'))]
        for p in self.patches: p.start()

    def tearDown(self):
        for p in self.patches: p.stop()

    def read(self, path):
        with open(path, encoding='utf-8') as f: return json.load(f)

    def connect(self, typed=KEY, code='200'):
        calls = []
        def run(cmd, **kw):
            calls.append((cmd, kw))
            if cmd[0] == 'osascript' and 'hidden answer' in cmd[2]: return mock.Mock(stdout=typed + '\n')
            if cmd[0] == '/usr/bin/curl': return mock.Mock(stdout=code)
            return mock.Mock(stdout='')
        with mock.patch.object(a.subprocess, 'run', side_effect=run): a.deepgram_connect()
        return calls


class ConnectTests(Base):
    def test_key_is_private_checked_and_saved(self):
        a.private_json(a.KOKORO, {'on': True, 'voice': 'af_heart'})
        calls = self.connect()
        self.assertIn('with hidden answer', calls[0][0][2])   # typed into a hidden macOS field, never chat
        curl = next(c for c in calls if c[0][0] == '/usr/bin/curl')
        self.assertNotIn(KEY, ' '.join(curl[0])); self.assertIn(f'Authorization: Token {KEY}', curl[1]['input'])   # stdin only
        self.assertIn('https://api.deepgram.com/v1/speak?model=aura-2-pandora-en&encoding=mp3', curl[0])
        self.assertEqual(stat.S_IMODE(os.stat(a.DEEPGRAM_CURL).st_mode), 0o600)
        self.assertEqual(open(a.DEEPGRAM_CURL).read(), f'header = "Authorization: Token {KEY}"\n')
        self.assertEqual(self.read(a.DEEPGRAM), {'on': True, 'voice': 'aura-2-pandora-en', 'name': 'Pandora'})
        self.assertEqual(self.read(a.KOKORO), {'on': False, 'voice': 'af_heart'})   # connecting turns the old voice off, and keeps its choice
        self.assertEqual(a.deepgram_key(), KEY)
        self.assertIn(['say', 'Connected. I now speak with Deepgram, as Pandora.'], [c[0] for c in calls])   # said aloud

    def test_pasted_with_the_word_token(self):
        self.connect(typed='Token ' + KEY)
        self.assertEqual(a.deepgram_key(), KEY)

    def test_bad_cancelled_or_offline_keys_save_nothing(self):
        for typed, code, said in (('', '200', None), ('not a key!', '200', 'doesn’t look like a Deepgram key'), (KEY, '401', 'didn’t accept that key'),
                                  (KEY, '000', 'couldn’t reach Deepgram'), (KEY, '402', 'no credit left'), (KEY, '500', 'error 500')):
            calls = self.connect(typed, code)
            spoken = [c[0][1] for c in calls if c[0][0] == 'say']
            if said: self.assertIn(said, spoken[-1], (typed, code))
            else: self.assertEqual(spoken, [])
        self.assertFalse(os.path.exists(a.DEEPGRAM_CURL)); self.assertFalse(os.path.exists(a.DEEPGRAM))
        self.assertIn('error 500', a.quick_voice('is deepgram connected'))   # the last result is kept for this question


class VoiceCommandTests(Base):
    def test_before_connecting(self):
        self.assertEqual(a.quick_voice('use deepgram'), 'Deepgram isn’t connected yet. Say “connect Deepgram” first.')
        self.assertIsNone(a.quick_voice('use the pandora voice'))   # not connected: not a Deepgram request
        self.assertIsNone(a.quick_deepgram('what voices do you have'))   # Deepgram not connected: not its question
        with mock.patch.object(a.subprocess, 'Popen') as popen:
            for phrase in ('connect deepgram', 'okay set up deep gram please', 'connect to deep graham', 'friday link deepgram'):
                self.assertEqual(a.quick_voice(phrase), 'A box is opening for your Deepgram key. Paste it there, not here.', phrase)
        self.assertIn('--deepgram-connect', popen.call_args[0][0])
        for phrase in ('connect deepgram', 'use the draco voice', 'how much deepgram credit is left', 'is deepgram connected'):
            self.assertTrue(a.QUICK_HINT.search(phrase), phrase)

    def test_switching_voices_and_engines(self):
        self.connect()
        self.assertEqual(a.quick_voice('use the draco voice'), 'Done. This is Draco, a British man’s voice.')
        self.assertEqual(self.read(a.DEEPGRAM)['voice'], 'aura-2-draco-en')
        self.assertEqual(a.quick_voice('switch to the theia voice'), 'Done. This is Theia, an Australian woman’s voice.')
        self.assertEqual(a.quick_voice('try thalia on deepgram'), 'Done. This is Thalia, an American woman’s voice.')
        self.assertIn('no voice called Bob', a.quick_voice('use the deepgram voice bob'))
        listing = a.quick_voice('what voices do you have')
        self.assertIn('British woman: Pandora', listing); self.assertIn('British man: Draco', listing); self.assertIn('and more', listing)
        self.assertEqual(a.quick_voice('is deepgram connected'), 'Yes. Deepgram is connected, speaking as Thalia.')
        self.assertEqual(a.quick_voice('switch to the mac voice'), 'Back to the Mac voice.')
        self.assertFalse(self.read(a.DEEPGRAM)['on'])
        self.assertIn('another voice is on', a.quick_voice('are you using deepgram'))
        self.assertEqual(a.quick_voice('use deepgram'), 'Switched to Deepgram, as Thalia.')
        self.assertTrue(self.read(a.DEEPGRAM)['on'])

    def test_other_engines_take_over(self):
        self.connect()
        os.makedirs(os.path.join(self.dir, 'kokoro', 'venv', 'bin')); open(os.path.join(self.dir, 'kokoro', 'venv', 'bin', 'python'), 'w').close()
        self.assertEqual(a.quick_voice('use kokoro'), 'Switched to my Kokoro voice.')
        self.assertFalse(self.read(a.DEEPGRAM)['on'])
        self.assertEqual(a.quick_voice('use the pandora voice'), 'Done. This is Pandora, a British woman’s voice.')   # not "Kokoro has no voice called Pandora"
        self.assertFalse(self.read(a.KOKORO)['on']); self.assertTrue(self.read(a.DEEPGRAM)['on'])
        self.assertIsNone(a.quick_deepgram('use the voice emma'))   # a Kokoro name is not claimed by Deepgram
        self.assertEqual(a.quick_voice('use the voice emma'), None)   # Deepgram is on, and Emma is not one of its voices
        self.assertTrue(self.read(a.DEEPGRAM)['on'])

    def test_every_switch_leaves_exactly_one_voice_on(self):
        self.connect()
        os.makedirs(os.path.join(self.dir, 'kokoro', 'venv', 'bin')); open(os.path.join(self.dir, 'kokoro', 'venv', 'bin', 'python'), 'w').close()
        on = lambda: [n for n in ('DEEPGRAM', 'KOKORO') if self.read(getattr(a, n)).get('on')]
        for words, engine in (('use kokoro', ['KOKORO']), ('use deepgram', ['DEEPGRAM']), ('use the kokoro voice emma', ['KOKORO']),
                              ('use the luna voice', ['DEEPGRAM']), ('use kokoro', ['KOKORO']), ('back to the mac voice', [])):
            for path, now in ((a.DEEPGRAM, a.deepgram_settings()), (a.KOKORO, a.kokoro_settings())): a.private_json(path, {**now, 'on': True})   # the worst case: both left on
            self.assertTrue(a.quick_voice(words), words); self.assertEqual(on(), engine, words)
        self.assertEqual((self.read(a.DEEPGRAM)['name'], self.read(a.KOKORO)['voice']), ('Luna', 'bf_emma'))   # off, but her choice is kept

    def test_elevenlabs_is_gone(self):
        for words in ('connect elevenlabs', 'use elevenlabs', 'how many elevenlabs credits are left'): self.assertIsNone(a.quick_voice(words), words)
        with open(os.path.join(ROOT, 'atticus.py')) as f: brain = f.read()
        for text in (brain, SWIFT): self.assertNotRegex(text, r'(?i)eleven ?labs|xi-api-key|eleven_')

    def test_credit_left(self):
        self.connect()
        def api(url, **kw):
            self.assertEqual(kw['headers'], {'Authorization': f'Token {KEY}'})
            if url.endswith('/v1/projects'): return {'projects': [{'project_id': 'p1', 'name': 'Mine'}]}
            if url.endswith('/v1/projects/p1/balances'): return {'balances': [{'balance_id': 'b', 'amount': 199.5, 'units': 'usd'}]}
            raise AssertionError(url)
        with mock.patch.object(a, 'http_json', side_effect=api):
            for phrase in ('how much credit is left', 'how many credits left', 'how much deepgram credit do i have'):
                self.assertEqual(a.quick_voice(phrase), '$199.50 of Deepgram credit left. That’s about 123 hours of talking.', phrase)
        with open(os.path.join(self.dir, 'deepgram-usage.json'), 'w') as f: json.dump({'total': 100000}, f)
        with mock.patch.object(a, 'http_json', side_effect=a.SpotifyError(403, 'insufficient permissions')):
            self.assertEqual(a.quick_voice('how much credit is left'),
                             'By my count I’ve used about $3.00 of the free $200, so roughly $197.00 is left. For the exact amount, give the key the Member role in Deepgram.')
        with mock.patch.object(a, 'http_json', side_effect=OSError('offline')):
            self.assertTrue(a.quick_voice('credits left').startswith('I couldn’t reach Deepgram. By my count'))

    def test_unrelated_words_pass_through(self):
        self.connect()
        for phrase in ('play some music', 'what is the weather', 'use the mac app', 'open control room'):
            self.assertIsNone(a.quick_deepgram(phrase), phrase)


class WiringTests(unittest.TestCase):
    def test_app_speaks_through_deepgram_and_falls_back(self):
        for piece in ('"https://api.deepgram.com/v1/speak?model=\\(deepgramVoice)&encoding=linear16&container=none&sample_rate=24000"',
                      'voiceDir + "/deepgram.curl"', '"--fail"', '"%{stderr}%{http_code}"', '"--no-buffer"',
                      'if deepgramOn { return found(deepgramVoice) }',
                      'var studioOn: Bool { kokoroOn || deepgramOn || Prefs', 'self.deepgramPausedUntil = Date().addingTimeInterval(3600)',
                      'if text.count > 1900 { p.finished = true; return p }', 'if p.ok { self.deepgramCount(p.text.count) }',
                      'if pieceRunning < 6 { deepgramStart(p) } else { pieceWaiting.append(p) }',
                      'if deepgramOn { return deepgramSpeak(words, fallback: fallback) }',
                      'if deepgramOn { deepgramPiece(part) } else { studioClip(part) }', '        deepgramReset()\n',
                      'if !sounded {   // nothing said yet: the Mac voice says it all', 'finish(true); return fallback()', 'guard hold.isRunning else { streamPlayer.silence(); return fallback() }',
                      'final class StreamPlayer {', 'func rest() { silence(); if engine.isRunning { engine.pause() } }',
                      'streamGen += 1; streamTalk = nil; streamPlayer.rest()', 'ended = true; self.streamTalk = nil; self.streamPlayer.rest()', 'MIT License, Copyright (c) 2025 Luke Oliff, github.com/lukeocodes/clarion',
                      'Self.voiceChunks(words)\n', 'Self.voiceChunks(spoken(partial), closedOnly: true)', '"Deepgram", "Pandora"'):
            self.assertIn(piece, SWIFT)
        self.assertNotIn('Authorization: Token', SWIFT)   # the key never appears in the app or its process arguments
        for gone in ('deepgramFetch', 'cloudFetches', 'encoding=mp3"'):
            self.assertNotIn(gone, SWIFT)   # no whole-clip Deepgram path left behind

    def test_trimming_and_holding_back(self):
        start = SWIFT.index('    static func playable(_ p: SpeechPiece) -> Data? {'); body = SWIFT[start:SWIFT.index('\n    }\n', start)]
        for piece in ('Int(0.4 * pcmRate) * 2, keep = Int(0.08 * pcmRate) * 2', 'p.first + Int(0.6 * pcmRate) * 2', 'even - Int(0.8 * pcmRate) * 2',
                      'end = min(even, j + Int(0.15 * pcmRate) * 2)', 'end &= ~1', 'let even = p.data.count & ~1'):
            self.assertIn(piece, body)

    def test_command_line_and_prompt(self):
        src = open(os.path.join(ROOT, 'atticus.py')).read()
        self.assertIn("if args[:1] == ['--deepgram-connect']:", src)
        self.assertIn('only via "connect Deepgram" (private box)', src)


class NetworkBlipTests(unittest.TestCase):
    """21 Dec: a slow network timed out every Deepgram sentence (curl 28, HTTP 000) and she heard the Mac voice, with only app.err
    knowing why. A blip now gets one more try, and when the Mac voice does take over it says so where she looks."""
    def done_block(self):
        start = SWIFT.index('    func deepgramStart(_ p: SpeechPiece) {'); return SWIFT[start:SWIFT.index('\n    func deepgramReset() {', start)]

    def test_a_blip_is_tried_once_more_before_the_mac_voice(self):
        body = self.done_block()
        retry = body.index('if blip, p.tries == 0, p.fed == 0, self.pieces[p.text] === p {')
        self.assertLess(retry, body.index('p.ok = status == 0 && p.data.count > 2000; p.finished = true'))   # before the sentence is given up
        self.assertIn('code == "000" || code.hasPrefix("5")', body)   # no reply at all, or Deepgram's own error; never a refused key
        self.assertIn('[6, 7, 28, 35, 52, 56, 22].contains(Int(status))', body)
        self.assertIn('p.tries = 1; p.data = Data(); p.trimmed = false; p.first = 0; p.proc = nil', body)
        self.assertIn('self.deepgramStart(p); return', body)
        self.assertIn('let connectWait = p.tries > 0 ? "5" : "3"', body)
        self.assertIn('"--connect-timeout", connectWait,', body)
        self.assertNotIn('"--connect-timeout", "3"', SWIFT)

    def test_the_mac_voice_taking_over_is_written_down(self):
        start = SWIFT.index('    func deepgramSpeak('); body = SWIFT[start:SWIFT.index('\n    }\n', start)]
        first = body.index('self.voiceProblem("Voice: Deepgram \\(p.why.isEmpty ? "gave no sound" : p.why), so the Mac voice spoke instead.")')
        self.assertLess(first, body.index('finish(true); return fallback()'))
        self.assertIn('partway through, so the rest of that answer went unsaid.")', body)
        self.assertIn('if !p.ok { p.why = Self.deepgramWhy(Int(status), code) }', self.done_block())
        refused = self.done_block().index('self.deepgramPausedUntil = Date().addingTimeInterval(3600)')
        self.assertIn('self.voiceProblem("Voice: Deepgram refused the key', self.done_block()[refused:refused + 400])
        self.assertIn('to fix it.", force: true)', self.done_block()[refused:refused + 400])

    def test_problem_lines_land_where_the_control_room_reads_them(self):
        start = SWIFT.index('    func voiceProblem('); body = SWIFT[start:SWIFT.index('\n    }\n', start)]
        self.assertIn('let path = voiceDir + "/tasks-problems.log"', body)
        self.assertIn('f.dateFormat = "yyyy-MM-dd HH:mm:ss"', body)
        self.assertIn('guard force || Date().timeIntervalSince(voiceProblemAt) > 600 else { return }', body)   # once per 10 minutes
        self.assertIn('h.seekToEndOfFile()', body)   # added to, never overwritten
        self.assertIn('.posixPermissions: 0o600', body)
        # a line in exactly that shape is what the Control Room's red pill opens
        line = 'Voice: Deepgram timed out (slow or no internet), so the Mac voice spoke instead.'
        d = tempfile.mkdtemp()
        with mock.patch.object(a, 'DIR', d):
            with open(os.path.join(d, 'tasks-problems.log'), 'w') as f: f.write(time.strftime('%Y-%m-%d %H:%M:%S') + ' ' + line + '\n')
            self.assertEqual([r['text'] for r in a.control_needs_look()], [line])

    def test_plain_words_for_each_failure(self):
        start = SWIFT.index('    static func deepgramWhy('); body = SWIFT[start:SWIFT.index('\n    }\n', start)]
        for piece in ('if status == 28 { return "timed out (slow or no internet)" }',
                      'if status == 6 || status == 7 { return "could not be reached (no internet?)" }',
                      'if code != "000" && !code.isEmpty { return "answered HTTP \\(code)" }'):
            self.assertIn(piece, body)


class WhichVoiceTests(unittest.TestCase):
    """22 Dec: "No, I meant which one are you using for your voice?" went to the AI, which said it didn't know."""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.dir = d.name
        for name, value in (('DIR', self.dir), ('DEEPGRAM', self.dir + '/deepgram.json'), ('KOKORO', self.dir + '/kokoro.json')):
            p = mock.patch.object(a, name, value); p.start(); self.addCleanup(p.stop)
        self.put('deepgram.json', {'on': True, 'voice': 'aura-2-pandora-en', 'name': 'Pandora'})

    def put(self, name, value):
        with open(os.path.join(self.dir, name), 'w') as f: f.write(value if isinstance(value, str) else json.dumps(value))

    def ask(self, words):   # the same road her words take: cleaned, then every instant answer in order
        t = a.plain(words)
        return a.quick_answer(t) if a.quick_hint(t) else None

    def test_her_own_words(self):
        self.assertEqual(self.ask('No, I meant which one are you using for your voice?'), "I'm using Pandora, from Deepgram, boss.")
        for q in ('What deep gram model are we using?', 'Which text-to-speech model are you using?'):
            self.assertEqual(self.ask(q), "I'm using Deepgram's Aura 2 model, with the Pandora voice, boss.")

    def test_other_ways_to_ask(self):
        for q in ('Which voice are you using?', 'What voice are you using right now?', 'What’s your voice called?', 'What voice do you use?', 'Whose voice is this?',
                  'What are you using for your voice?', 'What is your voice?', 'Friday, what voice do you have?'):
            self.assertEqual(self.ask(q), "I'm using Pandora, from Deepgram, boss.", q)

    def test_other_questions_are_left_alone(self):
        for q in ('which model are you using', 'what are you using', 'which one are you using', 'what voices do you have', 'use the luna voice',
                  'what voice is best for a podcast', 'how do I use my voice to dictate', 'what are you'):
            self.assertIsNone(a.quick_which_voice(q), q)

    def test_it_follows_the_voice_that_is_on(self):
        self.put('kokoro.json', {'on': True, 'voice': 'bf_emma'}); self.assertEqual(self.ask('which voice are you using'), "I'm using Emma, from Kokoro, boss.")
        self.put('kokoro.json', {'on': False}); self.put('deepgram.json', {'on': False, 'name': 'Pandora'})
        self.put('kokoro.json', '{broken'); self.assertEqual(self.ask('which voice are you using'), "I'm using the Mac's own voice, boss.")

    def test_a_refused_key_is_said(self):
        self.put('app.err', time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(time.time() - 600)) + '.1 Atticus[1:1] Deepgram refused (HTTP 401): Mac voice for an hour\n')
        self.assertIn('this is the Mac voice for now', self.ask('which voice are you using'))
        self.put('deepgram-usage.json', {'total': 1}); self.assertEqual(self.ask('which voice are you using'), "I'm using Pandora, from Deepgram, boss.")


if __name__ == '__main__':
    unittest.main()
