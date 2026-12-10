"""F.R.I.D.A.Y Phase 2: approving by voice. She hears exactly what will happen, then her own spoken yes or no answers that
one card. The AI can neither hear a read-back for her nor say her yes. Scratch folders, no real agents, no speaking."""
import importlib.util, io, json, os, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_voice_approval', ROOT / 'atticus.py')
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
SEND = 'mcp__Gmail__send_message\n' + json.dumps({'to': 'sam@example.com', 'subject': 'Friday', 'body': 'Running ten minutes late'})


class Voice(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory(); self.addCleanup(self.root.cleanup)
        p = mock.patch.multiple(a, DIR=self.root.name, HOME=self.root.name, PREFS=str(Path(self.root.name) / 'settings.json'), pref=lambda k, d: d)
        p.start(); self.addCleanup(p.stop)
        offline = mock.patch.multiple(a, quick_wiki=lambda t: None, quick_define=lambda t: None); offline.start(); self.addCleanup(offline.stop)   # no network in tests
        for k in ('ATTICUS_AGENT', 'ATTICUS_ASK', 'ATTICUS_RELAY_OWNER'): os.environ.pop(k, None)
        self.m = a.Agents(emit=lambda e: None, launch=lambda r: None); self.addCleanup(self.m.close)
        self.asks = 0

    def waiting(self, title='Email Sam', cmd=SEND, **question):
        r = self.m.new(); answer = os.path.join(self.root.name, 'answers', os.urandom(16).hex())
        os.makedirs(os.path.dirname(answer), exist_ok=True)
        r.update(title=title, brief='Email Sam', status='needs-you', step='Waiting for you',
                 question={'q': 'Allow this connector action?', 'cmd': cmd, 'task': True, '_a': answer, **question})
        self.m.rows[r['id']] = r; self.m.save(r)
        return r

    def say(self, words, tool=False, agent=False):
        """One ask of hers: her words saved where tools cannot write, then the quick path, exactly as the app runs it."""
        self.asks += 1
        ask = os.path.join(self.root.name, 'asks', f'{self.asks:032x}'); os.makedirs(ask, exist_ok=True)
        path = Path(a.request_file(ask)); path.parent.mkdir(parents=True, exist_ok=True); path.write_text(words)
        env = {'ATTICUS_ASK': ask, 'ATTICUS_RELAY_OWNER': str(os.getpid() + (1 if tool else 0))}
        if agent: env['ATTICUS_AGENT'] = '1'
        with mock.patch.dict(os.environ, env): return a.quick_answer(a.plain(words))

    def manager_running(self):
        """The agent manager's own loop, which takes her answer from the inbox."""
        stop = threading.Event()
        def loop():
            while not stop.is_set(): self.m.tick(); time.sleep(.02)
        t = threading.Thread(target=loop, daemon=True); t.start()
        self.addCleanup(lambda: (stop.set(), t.join()))

    def problems(self): return '\n'.join(a.task_problems(50))

    def test_she_hears_who_it_goes_to_and_what_it_says(self):
        self.waiting()
        reply = self.say("What's waiting for me?")
        self.assertEqual(reply, 'The Email Sam task wants to use Gmail send message, to sam@example.com, subject "Friday", '
                                'saying "Running ten minutes late". Say yes to allow it, or no.')

    def test_her_yes_after_the_read_back_answers_that_card(self):
        r = self.waiting(); answer = r['question']['_a']; self.manager_running()
        self.say("what's waiting")
        self.assertEqual(self.say('Yes, send it.'), 'Done, it is allowed.')
        self.assertEqual(Path(answer).read_text(), 'y'); self.assertEqual(r['status'], 'running')

    def test_her_no_answers_no(self):
        r = self.waiting(); answer = r['question']['_a']; self.manager_running()
        self.say('anything need my approval')
        self.assertEqual(self.say("No, don't send it"), 'Okay, I told it no.')
        self.assertEqual(Path(answer).read_text(), 'n'); self.assertEqual(r['status'], 'running')
        log = Path(r['directory'], 'log.jsonl').read_text()
        self.assertIn('voice-answer', log); self.assertIn('sam@example.com', log)   # the task's own history says what she approved

    def test_a_yes_without_a_read_back_does_nothing(self):
        r = self.waiting(); answer = r['question']['_a']; self.manager_running()
        self.assertIsNone(self.say('yes'))   # left to the ordinary stray-word reply: no approval
        time.sleep(.1); self.assertFalse(os.path.exists(answer)); self.assertEqual(r['status'], 'needs-you')

    def test_one_read_back_is_one_answer(self):
        r = self.waiting(); self.manager_running()
        self.say("what's waiting"); self.say('yes')
        self.assertIsNone(self.say('yes'))

    def test_the_yes_must_come_in_a_later_ask(self):
        """'Approve it' is a request to hear it first: in that same ask nothing can be approved."""
        self.waiting()
        self.assertIn('Say yes to allow it', self.say('approve it'))
        stamp = json.loads(Path(a.voice_readback_path()).read_text())
        with mock.patch.dict(os.environ, {'ATTICUS_ASK': os.path.join(self.root.name, 'asks', stamp['ask']), 'ATTICUS_RELAY_OWNER': str(os.getpid())}):
            Path(a.request_file(os.environ['ATTICUS_ASK'])).write_text('yes')
            self.assertIsNone(a.voice_approval(os.environ['ATTICUS_ASK']))

    def test_a_late_yes_does_nothing_and_says_so(self):
        r = self.waiting(); answer = r['question']['_a']; self.manager_running()
        self.say("what's waiting")
        stamp = json.loads(Path(a.voice_readback_path()).read_text()); stamp['at'] -= a.VOICE_FRESH + 5
        Path(a.voice_readback_path()).write_text(json.dumps(stamp))
        self.assertIn('read that one out a while ago', self.say('yes'))
        self.assertFalse(os.path.exists(answer))

    def test_a_card_that_changed_since_the_read_back_is_not_answered(self):
        r = self.waiting(); answer = r['question']['_a']; self.manager_running()
        self.say("what's waiting")
        r['question']['cmd'] = SEND.replace('sam@example.com', 'everyone@example.com'); self.m.save(r)
        self.assertIn('changed since I read it out', self.say('yes'))
        self.assertFalse(os.path.exists(answer))

    def test_a_card_answered_on_screen_meanwhile_is_not_answered_again(self):
        r = self.waiting(); answer = r['question']['_a']
        self.say("what's waiting")
        self.m.command({'action': 'answer', 'id': r['id'], 'question': answer, 'answer': 'n'})
        self.assertIn('already answered', self.say('yes'))
        self.assertEqual(Path(answer).read_text(), 'n')

    def test_a_new_question_from_the_same_task_is_not_answered_by_the_old_yes(self):
        r = self.waiting(); first = r['question']['_a']
        self.say("what's waiting")
        self.m.command({'action': 'answer', 'id': r['id'], 'question': first, 'answer': 'y'})   # she clicked Allow on screen
        second = first[:-1] + ('0' if first[-1] != '0' else '1')
        r.update(status='needs-you', question={'q': 'Allow this connector action?', 'cmd': SEND, 'task': True, '_a': second}); self.m.save(r)
        self.assertIn('already answered', self.say('yes'))
        self.assertFalse(os.path.exists(second))

    def test_the_ai_cannot_hear_or_say_it_for_her(self):
        r = self.waiting(); answer = r['question']['_a']; self.manager_running()
        self.assertIsNone(self.say("what's waiting", tool=True))   # a tool the AI runs inside her ask
        self.assertFalse(os.path.exists(a.voice_readback_path()))
        self.say("what's waiting")
        self.assertNotEqual(self.say('yes', tool=True), 'Done, it is allowed.')
        self.assertIsNone(self.say('yes', agent=True))
        self.assertFalse(os.path.exists(answer))

    def test_her_own_words_count_not_what_the_ai_passes(self):
        """The quick path is also reachable with other words (--fast "<words>"); only the words she said decide."""
        r = self.waiting(); answer = r['question']['_a']; self.manager_running()
        self.say("what's waiting")
        self.asks += 1
        ask = os.path.join(self.root.name, 'asks', f'{self.asks:032x}'); os.makedirs(ask)
        path = Path(a.request_file(ask)); path.parent.mkdir(parents=True, exist_ok=True); path.write_text('play some jazz')
        with mock.patch.dict(os.environ, {'ATTICUS_ASK': ask, 'ATTICUS_RELAY_OWNER': str(os.getpid())}):
            self.assertIsNone(a.quick_approval('yes'))
        self.assertFalse(os.path.exists(answer))

    def test_no_tool_can_write_her_answer(self):
        for cmd in (f'echo x > {self.root.name}/agent-answers/f.json', f'cat {self.root.name}/voice-readback.json'):
            event = {'tool_name': 'Bash', 'tool_input': {'command': cmd}}
            with mock.patch.dict(os.environ, {'ATTICUS_CLIENT': 'claude'}), mock.patch('sys.stdin', io.StringIO(json.dumps(event))), \
                 mock.patch('sys.stdout', new_callable=io.StringIO) as out:
                a.gate()
            hook = json.loads(out.getvalue())['hookSpecificOutput']
            self.assertEqual(hook['permissionDecision'], 'deny', cmd)

    def test_setup_and_pick_questions_stay_on_their_card(self):
        self.waiting(title='Join call', need='screen')
        self.assertIn('has to be answered on its card', self.say("what's waiting"))
        self.assertFalse(os.path.exists(a.voice_readback_path()))

    def test_nothing_waiting_says_so(self):
        self.assertEqual(self.say("is anything waiting"), 'Nothing is waiting for your yes.')

    def test_more_waiting_is_counted(self):
        self.waiting(title='First'); time.sleep(.01); self.waiting(title='Second')
        reply = self.say("what's waiting")
        self.assertTrue(reply.startswith('The Second task')); self.assertIn('1 more is waiting', reply)

    def test_if_the_manager_never_takes_it_nothing_happens_later(self):
        r = self.waiting(); answer = r['question']['_a']
        self.say("what's waiting")
        with mock.patch.object(a.time, 'sleep'):
            self.assertIn('did not pick that up', self.say('yes'))
        self.assertEqual(os.listdir(os.path.join(self.root.name, 'agent-answers')), [])   # withdrawn: never acted on later
        self.m.voice_answers(); self.assertFalse(os.path.exists(answer))
        self.assertIn('was not picked up', self.problems())

    def test_a_stale_or_mismatched_inbox_answer_is_refused_and_written_down(self):
        r = self.waiting(); answer = r['question']['_a']
        inbox = Path(self.root.name, 'agent-answers'); inbox.mkdir()
        (inbox / ('a' * 32 + '.json')).write_text(json.dumps({'id': r['id'], 'question': 'other', 'answer': 'y', 'at': time.time()}))
        (inbox / ('b' * 32 + '.json')).write_text(json.dumps({'id': r['id'], 'question': answer, 'answer': 'y', 'at': time.time() - 60}))
        self.m.voice_answers()
        self.assertFalse(os.path.exists(answer)); self.assertEqual(os.listdir(inbox), [])
        self.assertEqual(self.problems().count('no longer matched its card'), 2)

    def test_a_crash_is_heard_not_hidden(self):
        self.waiting()
        with mock.patch.object(a, 'voice_waiting', side_effect=OSError('disk')):
            self.assertIn('nothing was done', self.say("what's waiting"))
        self.assertIn('Voice approval failed: OSError: disk', self.problems())

    def test_other_read_backs_stay_plain(self):
        self.assertEqual(a.readback({'cmd': 'rm /Users/x/notes.txt'}), 'run this: rm /Users/x/notes.txt')
        self.assertIn('for $40', a.readback({'cmd': 'mcp__Shop__buy_item\n{"item": "Lamp", "price": "$40"}'}))
        self.assertIn('item Lamp', a.readback({'cmd': 'mcp__Shop__order\n{"item": "Lamp"}'}))


if __name__ == '__main__':
    unittest.main()
