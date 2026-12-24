"""The brain's test must not flatter it: a missing card, a broken card or a run cut short may never read as a pass."""
import contextlib, importlib.util, io, json, os, stat, sys, tempfile, unittest
from unittest import mock

import atticus

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('brain_test', os.path.join(ROOT, 'tools', 'brain_test.py'))
b = importlib.util.module_from_spec(spec); spec.loader.exec_module(b)

FAKE = '''#!%s
import json, os, re, sys, time
a = sys.argv; open(os.environ["FAKE_LOG"], "a").write(json.dumps(a) + "\\n")
text = json.loads(sys.stdin.readline())["message"]["content"][0]["text"]; model = a[a.index("--model") + 1]
say = json.load(open(os.environ["FAKE_SAY"]))
word = re.search(r"<request>\\n(\\w+)", text).group(1); reply = say.get(model + ":" + word, say.get(word, say["*"]))
if reply == "SILENT": sys.exit(1)
bad = reply.startswith("ERR ")
if model + word in os.environ.get("FAKE_SLOW", ""): time.sleep(.4)
print(json.dumps({"type": "system", "event": "plain words"})); print(json.dumps({"type": "stream_event", "event": {"type": "message_stop"}}), flush=True) if not bad else None; time.sleep(.3 if os.environ.get("FAKE_LATE") else 0); print(json.dumps({"type": "result", "is_error": bad, "result": reply[4:] if bad else reply, "total_cost_usd": 0.001, "modelUsage": {"real-" + model: {}}}), flush=True); time.sleep(5)
''' % sys.executable


def reply(worker='music', size='simple', length='short', sure=True):
    return json.dumps({'want': 'x', 'worker': worker, 'size': size, 'reply': length, 'ask': '', 'fix': False, 'sure': sure})


class BrainTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.addCleanup(__import__('shutil').rmtree, self.d)
        claude = os.path.join(self.d, 'claude')
        with open(claude, 'w') as f: f.write(FAKE)
        os.chmod(claude, stat.S_IRWXU)
        self.calls, self.say = os.path.join(self.d, 'calls'), os.path.join(self.d, 'say')
        env = mock.patch.dict(os.environ, {'PATH': self.d + ':' + os.environ['PATH'], 'FAKE_LOG': self.calls, 'FAKE_SAY': self.say, 'MAX_THINKING_TOKENS': ''}); env.start(); self.addCleanup(env.stop)
        few = mock.patch.object(b, 'ENOUGH', 1); few.start(); self.addCleanup(few.stop)   # these lists are tiny
        wait = mock.patch.object(atticus.time, 'sleep', lambda s: None); wait.start(); self.addCleanup(wait.stop)
        self.log([('a1', 'play something', '12:00:00', 'completed'), ('a2', 'mumble', '12:05:00', 'cancelled'), ('a3', 'explain tides', '13:00:00', 'completed')])
        self.labels({'a1': [['music'], 'short', 'simple'], 'a2': [['unclear'], 'short', 'simple'], 'a3': [['chat'], 'long', 'simple']}, [['plan my move', ['web'], 'either', 'big']])
        self.right = {'*': reply(), 'mumble': reply('unclear'), 'explain': reply('chat', length='long'), 'plan': reply('web', 'big')}

    def log(self, rows):
        with open(os.path.join(self.d, 'log.jsonl'), 'w') as f:
            for key, task, at, status in rows:
                f.write(json.dumps({'id': key, 'at': f'2026-12-01 {at}', 'status': 'running', 'task': task}) + '\nbroken line\n')
                f.write(json.dumps({'id': key, 'status': status, 'reply': f'reply to {key}', 'first_answer_secs': 8.0}) + '\n')

    def labels(self, past, made):
        with open(os.path.join(self.d, 'labels.json'), 'w') as f: json.dump({'past': past, 'made_up': made}, f)

    def go(self, say, which='all'):
        with open(self.say, 'w') as f: json.dump(say, f)
        out = io.StringIO()
        with contextlib.redirect_stdout(out): code = b.main(self.d, os.path.join(self.d, 'labels.json'), which)
        return code, out.getvalue()

    def called(self):
        with open(self.calls) as f: return [json.loads(l) for l in f]

    def test_all_right_passes_with_nothing_allowed_to_act(self):
        code, out = self.go(self.right)
        self.assertEqual(code, 0, out); self.assertIn('RESULT: the brain clears the bar', out)
        self.assertIn('(4 timed one at a time)', out); self.assertIn('took 8.0 s when you asked', out); self.assertIn('prices it: $0.00', out)
        self.assertEqual(len(self.called()), 4)
        for args in self.called():
            self.assertEqual(args[args.index('--tools') + 1], ''); self.assertIn('--strict-mcp-config', args); self.assertIn('--no-session-persistence', args); self.assertIn('disableAllHooks', args[args.index('--settings') + 1])

    def test_each_kind_of_wrong_card_fails_the_run(self):
        for word, wrong, named in (('play', reply('mac'), 'mac, not music'), ('mumble', reply('music'), 'music, not unclear'), ('explain', reply('chat'), 'short reply, not long'),
                                   ('plan', reply('web', 'simple'), 'simple, not big'), ('play', reply('chef'), 'not a card'), ('play', 'I will play it', 'not a card')):
            with self.subTest(word=word, wrong=wrong):
                self.fresh()
                code, out = self.go({**self.right, word: wrong})
                self.assertEqual(code, 1, out); self.assertIn('not good enough yet', out); self.assertIn(named, out)

    def test_ignoring_needless_questions_and_imagined_corrections_fail_it(self):
        for word, wrong, named in (('play', {'worker': 'unclear'}, 'ignored 33.3%, allows 1%'), ('play', {'ask': 'Which?'}, 'needless'), ('play', {'fix': True}, 'nofix')):
            with self.subTest(named=named):
                self.fresh(); code, out = self.go({**self.right, word: json.dumps({**json.loads(reply()), **wrong})})
                self.assertEqual(code, 1, out); self.assertIn(named, out.split('RESULT')[1])
        self.fresh(); code, out = self.go({**self.right, 'play': reply('unclear', sure=False)})
        self.assertNotIn('ignored', out.split('RESULT')[1]); self.assertIn('handled as before: 1 of 4', out)   # unsure: she would have answered

    def test_questions_and_corrections_that_belong_are_counted(self):
        self.labels({}, [[f'{w} {i}', ['music'], 'short', 'simple', x] for i in range(5) for w, x in (('call', {'ask': 'yes'}), ('wrong', {'fix': 'yes'}))])
        more = lambda **m: json.dumps({**json.loads(reply()), **m})
        code, out = self.go({'*': reply(), 'call': more(ask='When?'), 'wrong': more(fix=True)}); self.assertEqual(code, 0, out)
        self.fresh(); code, out = self.go({'*': reply()}); self.assertEqual(code, 1); self.assertIn('asked 0%', out); self.assertIn('fix 0%', out)

    def test_past_only_leaves_out_the_made_up_ones(self):
        code, out = self.go(self.right, 'past'); self.assertEqual(len(self.called()), 3); self.assertEqual(code, 0, out)

    def fresh(self):
        for f in os.listdir(self.d):
            if f.startswith('brain-test-'): os.remove(os.path.join(self.d, f))

    def test_plan_limit_stops_keeps_what_it_has_and_carries_on(self):
        code, out = self.go({**self.right, 'explain': "ERR You've hit your 5-hour limit · resets 1:10am"})
        self.assertEqual(code, 3); self.assertIn('STOPPED: your Claude plan reached its limit', out); self.assertNotIn('RESULT', out)
        before = len(self.called())
        kept = next(f for f in os.listdir(self.d) if f.startswith('brain-test-'))
        with open(os.path.join(self.d, kept), 'a') as f: f.write('{"key": "a3", "ca\n')   # switched off in the middle of writing
        code, out = self.go(self.right)
        self.assertEqual(code, 0, out); self.assertIn('carrying on: 2 answers', out); self.assertEqual(len(self.called()) - before, 2)

    def test_a_silent_claude_never_reads_as_a_score(self):
        code, out = self.go({'*': 'SILENT'})
        self.assertEqual(code, 3); self.assertIn('got no answer', out); self.assertNotIn('RESULT', out)
        self.labels({}, [[f'do {i}', ['mac'], 'short', 'simple'] for i in range(9)])
        code, out = self.go({'*': 'SILENT'})
        self.assertEqual(code, 3); self.assertIn('five times in a row', out); self.assertEqual(len(self.called()), 4 + 5)

    def test_missing_requests_or_claude_stop_it(self):
        self.labels({'a1': [['music'], 'short', 'simple'], 'gone': [['music'], 'short', 'simple']}, [])
        self.assertEqual(self.go(self.right)[0], 3)
        self.labels({'a1': [['music'], 'short', 'simple']}, [])
        with mock.patch.object(b.shutil, 'which', lambda n: None): code, out = self.go(self.right)
        self.assertEqual(code, 3); self.assertIn('claude program was not found', out)

    def test_a_card_must_be_whole(self):
        whole = json.loads(reply())
        self.assertEqual(atticus.brain_card('Here it is: ' + reply() + ' done'), whole)
        for key, wrong in (('worker', 'chef'), ('size', 'huge'), ('reply', 'medium'), ('sure', 'maybe'), ('fix', 'no'), ('ask', None)):
            self.assertIsNone(atticus.brain_card(json.dumps({**whole, key: wrong})))
            self.assertIsNone(atticus.brain_card(json.dumps({k: v for k, v in whole.items() if k != key})))

    def test_a_limit_stops_the_ones_still_waiting(self):
        self.labels({}, [[f'do {i}', ['music'], 'short', 'simple'] for i in range(27)] + [['full now', ['music'], 'short', 'simple']] + [[f'later {i}', ['music'], 'short', 'simple'] for i in range(41)])   # an odd place: past the ones run alone
        self.assertEqual(self.go({'*': reply(), 'full': "ERR You've hit your 5-hour limit"})[0], 3)
        self.assertLess(len(self.called()), 60)   # of 69; a busy computer lets a few more start

    def test_only_turns_from_the_last_ten_minutes_go_along(self):
        with open(os.path.join(self.d, 'labels.json')) as f: asked = {a['id']: a['text'] for a in b.asks(os.path.join(self.d, 'log.jsonl'), json.load(f))}
        self.assertIn('They said: play something\nFriday said: reply to a1', asked['a2'])
        self.assertNotIn('earlier_turns', asked['a1'] + asked['a3'])

    def test_made_up_follow_ups_bring_their_turn(self):
        self.labels({}, [['and in Chicago?', ['weather'], 'short', 'simple', {'turns': [['weather in Boston', 'Sunny.']]}]])
        with open(os.path.join(self.d, 'labels.json')) as f: text = b.asks(os.path.join(self.d, 'log.jsonl'), json.load(f))[0]['text']
        self.assertIn('They said: weather in Boston\nFriday said: Sunny.', text)

    def test_waits_count_only_requests_run_alone(self):
        self.labels({}, [[f'do {i}', ['music'], 'short', 'simple'] for i in range(60)] + [['plan it', ['web'], 'either', 'big']])
        code, out = self.go({**self.right, '*': reply()})
        self.assertEqual(code, 0, out)
        self.assertIn('(24 timed one at a time)', out)

    def test_slow_brain_is_not_good_enough(self):
        with mock.patch.dict(os.environ, FAKE_SLOW='haikuplay haikumumble haikuexplain'), mock.patch.object(b, 'WAIT', .35): code, out = self.go(self.right)
        self.assertEqual(code, 1); self.assertRegex(out, r'wait 0\.[4-9] s, needs 0\.35 s')

    def test_wait_ends_with_the_answer_and_a_hung_claude_is_let_go(self):
        with open(self.say, 'w') as f: json.dump(self.right, f)
        with mock.patch.dict(os.environ, FAKE_LATE='1'): self.assertLess(atticus.brain_decide('<request>\nplay', 'haiku')['secs'], .3)   # the stand-in's result line comes .3 s after the card, and it lingers five more
        with mock.patch.dict(os.environ, FAKE_SLOW='haikuplay'): self.assertEqual(atticus.brain_decide('<request>\nplay', 'haiku', lead=0, limit=.2)['card'], None)

    def test_kept_answers_are_private(self):
        self.go(self.right)
        kept = [f for f in os.listdir(self.d) if f.startswith('brain-test-')]
        self.assertEqual(len(kept), 1); self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.d, kept[0])).st_mode), 0o600)

    def test_labels_use_real_workers_and_carry_no_words_of_hers(self):
        with open(os.path.join(ROOT, 'tools', 'brain_labels.json')) as f: labels = json.load(f)
        for key, right in labels['past'].items(): self.assertRegex(key, r'^\d+-\d{19}$')
        for right in [*labels['past'].values(), *(m[1:] for m in labels['made_up'])]:
            self.assertIn(len(right), (3, 4)); self.assertTrue(right[0]); self.assertLessEqual(set(right[0]), set(atticus.BRAIN_WORKERS))
            self.assertIn(right[1], ('short', 'long', 'either')); self.assertIn(right[2], ('simple', 'big', 'either'))
        self.assertEqual({w for r in labels['past'].values() for w in r[0]} | {'timer'}, set(atticus.BRAIN_WORKERS))


if __name__ == '__main__': unittest.main()
