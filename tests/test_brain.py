"""The brain may only change an ask when it is sure and in time; otherwise the ask goes exactly as it did without it."""
import json, os, subprocess, sys, time, unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import atticus
from tests import brain_start, scratch_dir

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def card(**more): return {'want': 'x', 'worker': 'music', 'size': 'simple', 'reply': 'short', 'ask': '', 'fix': False, 'sure': True, **more}


class Moves(unittest.TestCase):
    def move(self, task='do it', turns=(), spoken=True, plain_ask=True, **more): return atticus.brain_move(card(**more), task, turns, spoken, plain_ask)

    def test_length_is_the_usual_move(self):
        self.assertEqual(self.move(), 'short'); self.assertEqual(self.move(reply='long'), 'long')

    def test_unsure_or_missing_changes_nothing(self):
        for more in ({}, {'worker': 'unclear'}, {'ask': 'When?'}, {'worker': 'resume'}): self.assertEqual(self.move('my resume', sure=False, **more), '')
        self.assertEqual(atticus.brain_move(None, 'x'), '')

    def test_quiet_only_for_spoken_words_that_answer_nothing(self):
        self.assertEqual(self.move(worker='unclear'), 'quiet')
        self.assertEqual(self.move(worker='unclear', spoken=False), '')
        self.assertEqual(self.move(worker='unclear', turns=[{'q': 'a call', 'a': 'What time? '}]), '')
        self.assertEqual(self.move(worker='unclear', plain_ask=False), 'short')
        self.assertEqual(self.move(worker='unclear', ask='What?', spoken=False), '')   # typed words are answered, never met with a question

    def test_one_question_never_two(self):
        self.assertEqual(self.move(ask='What time?'), 'ask'); self.assertEqual(self.move(ask='  '), 'short')
        self.assertEqual(self.move(ask='And how long?', turns=[{'q': 'a call', 'a': 'What time?'}]), 'short')
        self.assertEqual(self.move(ask='What time?', turns=[{'q': 'a call', 'a': 'Done.'}]), 'ask')
        self.assertEqual(self.move(ask='What time?', plain_ask=False), 'short')

    def test_resume_starts_only_for_a_new_one(self):
        for task in ('tell him my resume for this role', 'I want to apply to this, get my resume ready', 'do my CV for this company'): self.assertEqual(self.move(task, worker='resume'), 'resume', task)
        for task in ('open the last resume you made', 'can you show me my resume', 'did the resume come out okay', 'where is my resume', 'get me ready for this job'):
            self.assertEqual(self.move(task, worker='resume'), 'short', task)
        for more in ({'size': 'big'}, {'fix': True}, {'plain_ask': False}): self.assertEqual(self.move('do my resume', worker='resume', **more), 'short')


class Deciding(unittest.TestCase):
    def test_two_turns_window_and_facts_go_along(self):
        text = atticus.brain_ask('now', [{'q': q, 'a': 'ok'} for q in ('one', 'two', 'three')], 'App: Chrome.', 'name: Robin')
        self.assertNotIn('one', text.split('<open_window>')[0]); self.assertIn('They said: two', text); self.assertIn('They said: three', text)
        self.assertIn('<open_window>\nApp: Chrome.', text); self.assertIn('<known_facts>\nname: Robin', text); self.assertTrue(text.endswith('<request>\nnow\n</request>'))
        self.assertEqual(atticus.brain_ask('now'), '<request>\nnow\n</request>')

    def test_missing_claude_is_an_answer_not_a_crash(self):
        with patch.object(atticus, 'meeting_process', side_effect=FileNotFoundError()): got = atticus.brain_decide('x')
        self.assertIsNone(got['card']); self.assertIn('did not start', got['why'])

    def test_starts_without_thinking_and_only_when_on(self):
        prefs = {}
        with patch.object(atticus, 'pref', lambda k, d=None: prefs.get(k, d)), patch.object(atticus, 'client', return_value='claude') as client, patch.object(atticus, 'server', return_value={}) as server, \
                patch.object(atticus.atexit, 'register') as register, patch.object(atticus.subprocess, 'Popen') as popen:
            p = brain_start(); self.assertIs(p, popen.return_value); self.assertEqual(popen.call_args.kwargs['env']['MAX_THINKING_TOKENS'], '0')
            register.assert_called_once_with(atticus.stop_claude, p); self.assertNotEqual(os.environ.get('MAX_THINKING_TOKENS'), '0')
            prefs['brain'] = False; self.assertIsNone(brain_start()); prefs.clear()
            client.return_value = 'devin'; self.assertIsNone(brain_start()); client.return_value = 'claude'
            server.return_value = {'x': 1}; self.assertIsNone(brain_start()); server.return_value = {}
            popen.side_effect = OSError(); self.assertIsNone(brain_start())

    def test_the_card_is_used_the_moment_it_is_whole(self):
        def slow(text, p, ready): ready({'card': card(), 'why': '', 'secs': .1}); time.sleep(.5); return {'card': card(), 'why': '', 'usd': 1}
        with patch.object(atticus, 'brain_decide', slow):
            start = time.monotonic(); got = atticus.brain_wait(atticus.brain_think(MagicMock(), 'x'))
        self.assertLess(time.monotonic() - start, .3); self.assertEqual(got['card'], card())

    def test_a_late_card_is_not_waited_for_nor_used(self):
        with patch.object(atticus, 'BRAIN_WAIT', .1), patch.object(atticus, 'brain_decide', lambda *a, **k: time.sleep(.4) or {'card': card(), 'why': ''}):
            start = time.monotonic(); got = atticus.brain_wait(atticus.brain_think(MagicMock(), 'x'))
            self.assertLess(time.monotonic() - start, .3); time.sleep(.5)
        self.assertEqual(got, {'card': None, 'why': 'late'})

    def test_a_crash_inside_ends_the_wait(self):
        with patch.object(atticus, 'brain_decide', side_effect=RuntimeError('boom')): start = time.monotonic(); got = atticus.brain_wait(atticus.brain_think(MagicMock(), 'x'))
        self.assertLess(time.monotonic() - start, .5)
        self.assertIsNone(got['card']); self.assertIn('boom', got['why']); self.assertEqual(atticus.brain_wait(None), {})


class Written(unittest.TestCase):
    def setUp(self):
        self.dir = scratch_dir(self); env = patch.dict(os.environ); env.start(); self.addCleanup(env.stop); os.environ.pop('ATTICUS_COMMIT', None)
        self.turn = {'id': 'a1', '_brain': {'card': card(), 'why': '', 'did': 'short'}, 'reply': 'Playing.', '_monotonic': time.monotonic()}

    def rows(self): return [json.loads(l) for l in (self.dir / 'decisions.jsonl').read_text().splitlines()] if (self.dir / 'decisions.jsonl').exists() else []

    def test_each_finished_ask_once(self):
        atticus.route_log(self.turn, 'chat', 'completed'); atticus.route_log(self.turn, 'chat', 'completed')
        [row] = self.rows(); self.assertEqual({k: row[k] for k in ('ask', 'route', 'outcome', 'said', 'did')}, {'ask': 'ask-a1', 'route': 'chat', 'outcome': 'completed', 'said': 8, 'did': 'short'})

    def test_not_for_reflexes_nor_words_she_had_not_finished(self):
        atticus.brain_write({'id': 'a1'}, 'fast', 'completed'); os.environ['ATTICUS_COMMIT'] = str(self.dir / 'commit')
        atticus.brain_write(self.turn, 'chat', 'cancelled'); self.assertEqual(self.rows(), [])
        (self.dir / 'commit').touch(); atticus.brain_write(self.turn, 'chat', 'completed'); self.assertEqual(len(self.rows()), 1)

    def test_a_failure_to_write_is_noted_and_goes_no_further(self):
        with patch.object(atticus, 'locked_append', side_effect=OSError('full')), patch.object(atticus, 'task_problem') as problem: atticus.brain_write(self.turn, 'chat', 'completed')
        self.assertIn('could not write down ask-a1', problem.call_args.args[0])

    def test_corrections_by_week(self):
        self.assertIsNone(atticus.corrections()); now = time.mktime((2026, 12, 24, 12, 0, 0, 0, 0, -1))
        at = lambda days: time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now - days * 86400))
        rows = [{'at': at(d), 'card': card(fix=fix)} for d, fix in ((1, True), (6, True), (2, False), (8, True), (15, True))] + [{'at': at(1), 'card': None}]
        (self.dir / 'decisions.jsonl').write_text('broken\n' + ''.join(json.dumps(r) + '\n' for r in rows))
        self.assertEqual(atticus.corrections(now), (2, 1))
        health = {h['name']: h['text'] for h in atticus.control_overview(now, {})['health']}; self.assertEqual(health['Corrections'], '2 this week · 1 the week before')


class WholeAsk(unittest.TestCase):
    """main() itself, as the app runs it, with only the two Claudes replaced."""
    def ask(self, got, task='play her songs', turns=None, spoken=True, more=None, commit=True, resume='On it.', **others):
        self.dir = scratch_dir(self); turns = [{'t': time.time() - 900, 'q': 'an old one', 'a': 'Yes.'}, {'t': time.time(), 'q': 'who is she', 'a': 'A singer.'}] if turns is None else turns
        prompts, sent = [], []
        def run(prompt, *a, **k): prompts.append(prompt); return 'Done.', 0, []
        run.ok, run.work, run.ran, run.cmds, run.why, run.handoff, run.handoffs, run.observed = True, False, [], [], '', None, [], []
        def decide(text, p, ready):
            sent.append(text)
            if isinstance(got, Exception): raise got
            return got
        warm = self.warm = MagicMock(ask=str(self.dir / 'asked')); (self.dir / 'asked').mkdir()
        fakes = dict(run=run, fast=MagicMock(return_value=None, failed=None), osa=MagicMock(return_value=''), ping=MagicMock(), front=lambda: ('', ''), recent=lambda: turns, licensed=lambda: True,
                     screens=lambda *a: [], describe=lambda *a: '', start_ai=lambda *a: warm, stop_claude=MagicMock(), tool_help=lambda *a, **k: '', relay=lambda *a: None,
                     window_summary=lambda *a: {'app': 'Chrome', 'window': 'Box careers', 'text': 'x'}, pref=lambda k, d=None: d, brain_start=lambda: MagicMock(), brain_decide=decide,
                     remember_turn=MagicMock(return_value=None), quick_resume=MagicMock(return_value=resume)); fakes.update(others)
        os.environ['ATTICUS_COMMIT'] = str(self.dir / 'commit'); self.addCleanup(os.environ.pop, 'ATTICUS_COMMIT', None)
        if commit: (self.dir / 'commit').touch()
        line = json.dumps({'front': 'Chrome', 'task': task, 'spoken': spoken, **(more or {})}) + '\n'
        with patch.object(sys, 'argv', ['atticus.py', '--wait']), patch.object(sys, 'stdin', StringIO(line)), redirect_stdout(StringIO()) as out, patch.multiple(atticus, **fakes), \
                patch.object(atticus, 'wait_commit', return_value=commit), patch.object(atticus.os, 'setpgrp'), patch.object(atticus.signal, 'signal'):   # else a test run in a Terminal window leaves its foreground and freezes for good
            atticus.main()
        self.sent, self.fakes = sent, fakes
        rows = [json.loads(l) for l in (self.dir / 'decisions.jsonl').read_text().splitlines()] if (self.dir / 'decisions.jsonl').exists() else []
        return out.getvalue(), prompts, rows

    def test_reply_length_reaches_the_answer(self):
        for length in ('short', 'long'):
            out, prompts, rows = self.ask({'card': card(reply=length), 'why': ''}, main_delivery_required=lambda: True)   # only an ask that waits for the card can be told
            self.assertIn('✓ Done.', out); self.assertIn(atticus.BRAIN_LENGTH[length], prompts[0]); self.assertEqual([r['did'] for r in rows], [length])
        self.assertIn('They said: who is she', self.sent[0]); self.assertNotIn('an old one', self.sent[0]); self.assertIn('App: Chrome.', self.sent[0]); self.assertIn('play her songs', self.sent[0])

    def test_simple_is_answered_directly_and_a_big_one_keeps_its_thinking_time(self):
        waits = dict(main_delivery_required=lambda: True)
        _, prompts, _ = self.ask({'card': card(), 'why': ''}, **waits); self.assertIn(atticus.BRAIN_DIRECT, prompts[0]); self.assertNotIn('Calendar help', prompts[0])
        _, prompts, _ = self.ask({'card': card(size='big', worker='calendar'), 'why': ''}, **waits); self.assertNotIn(atticus.BRAIN_DIRECT, prompts[0])
        self.assertIn(atticus.CALENDAR_HELP, prompts[0])   # looked up in a round of its own before every calendar job until now
        for got in ({'card': None, 'why': 'late'}, {'card': card(sure=False), 'why': ''}): self.assertNotIn(atticus.BRAIN_DIRECT, self.ask(got, **waits)[1][0])

    def test_slow_looks_at_the_mac_do_not_wait_for_each_other(self):
        at = {}
        def slow(name, value):
            def look(*a, **k): at.setdefault(name, time.monotonic()); time.sleep(.3); at.setdefault(name + ' end', time.monotonic()); return value
            return look
        _, prompts, _ = self.ask({'card': card(), 'why': ''}, osa=slow('window', 'Inbox, 10, 20'), system_ui_context=slow('dialogs', ' DIALOG'), fast=MagicMock(side_effect=slow('instant', None), failed=None))
        for name in ('window', 'dialogs'): self.assertLess(at[name], at['instant end'], name)
        self.assertIn('Front app: Chrome. Front window: Inbox.', prompts[0]); self.assertIn(' DIALOG', prompts[0])

    def test_a_shortcut_that_failed_halfway_has_the_window_read_again(self):
        titles = iter(['Before, 1, 2', 'After, 1, 2'])
        def replay(*a, **k): time.sleep(.1)   # it runs after the first look
        _, prompts, _ = self.ask({'card': card(), 'why': ''}, osa=lambda *a, **k: next(titles, 'After, 1, 2'), fast=MagicMock(side_effect=replay, failed={'key': 'x'}))
        self.assertIn('Front window: After.', prompts[0])

    def test_no_card_means_the_ask_as_it_always_was(self):
        for got in ({'card': None, 'why': 'late'}, {'card': card(sure=False, worker='unclear'), 'why': ''}, RuntimeError('boom')):
            out, prompts, rows = self.ask(got)
            self.assertIn('✓ Done.', out); self.assertFalse([l for l in atticus.BRAIN_LENGTH.values() if l in prompts[0]]); self.assertEqual(rows[0]['did'], '')

    def test_the_answer_starts_beside_the_brain_and_its_tools_wait(self):
        at, held = {}, lambda: os.path.exists(atticus.deciding(self.warm.ask))
        def decide(text, p, ready=lambda card: None): time.sleep(.3); at['decided'] = time.monotonic(); at['held'] = held(); return {'card': card(), 'why': ''}
        real = atticus.ask_ahead
        def ahead(*a): at['asked'] = time.monotonic(); return real(*a)
        def run(prompt, *a, **k): at['prompt'], at['sent'], at['free'] = prompt, k['sent'], not held(); atticus.run.ok = True; return 'Done.', 0, []
        run.ok, run.ran, run.cmds, run.observed, run.work, run.handoff = True, [], [], [], False, None
        out, _, _ = self.ask({}, 'move my meeting to four', brain_decide=decide, ask_ahead=ahead, run=run)
        self.assertIn('✓ Done.', out); self.assertLess(at['asked'], at['decided'])
        self.assertEqual([at[k] for k in ('held', 'sent', 'free')], [True, True, True])
        written = json.loads(self.warm.stdin.write.call_args.args[0])['message']['content']
        self.assertIn(atticus.BRAIN_BESIDE.strip(), json.dumps(written, ensure_ascii=False).replace('\\n', '\n').replace('\\"', '"')); self.assertIn('Calendar help', at['prompt'])
        log = [json.loads(l) for l in (self.dir / 'log.jsonl').read_text().splitlines()]
        self.assertEqual([list(r['stages']) for r in log if 'stages' in r][-1], ['instant', 'window', 'asked', 'brain'])

    def test_calendar_help_only_goes_along_when_the_words_are_about_that(self):
        self.assertNotIn('Calendar help', self.ask({'card': card(), 'why': ''}, 'who wrote Hamlet')[1][0])

    def test_what_the_card_settles_itself_never_frees_the_tools(self):
        self.ask({'card': card(ask='When?'), 'why': ''}); self.assertTrue(os.path.exists(atticus.deciding(self.warm.ask))); self.fakes['stop_claude'].assert_called_with(self.warm)

    def test_claude_gone_before_the_ask_means_the_ordinary_way(self):
        p = MagicMock(ask=str(scratch_dir(self))); p.stdin.write.side_effect = BrokenPipeError()
        self.assertFalse(atticus.ask_ahead(p, 'x', (), 'x')); self.assertFalse(os.path.exists(atticus.deciding(p.ask)))

    def test_an_instant_answer_waits_for_nothing_it_does_not_use(self):
        order = []
        def look(*a): time.sleep(.3); order.append('window read'); return {}
        self.ask({'card': None, 'why': ''}, fast=MagicMock(return_value='Playing.', failed=None, shortcut=None, handoff=None, cmds=[]), window_summary=look,
                 stop_claude=lambda *a: order.append('claude stopped'), say=lambda tag, text: order.append(tag))
        self.assertEqual(order, ['✓', 'claude stopped', 'window read'])

    def test_question_is_asked_and_remembered_without_the_big_prompt(self):
        out, prompts, rows = self.ask({'card': card(ask='What time works?'), 'why': ''}, 'schedule a call with Dylan')
        self.assertIn('✓ What time works?', out); self.assertEqual(prompts, []); self.assertEqual(rows[0]['did'], 'ask')
        self.fakes['remember_turn'].assert_called_once_with('schedule a call with Dylan', 'What time works?'); self.fakes['stop_claude'].assert_called()

    def test_background_talk_is_shown_not_said_and_not_remembered(self):
        out, prompts, rows = self.ask({'card': card(worker='unclear'), 'why': ''}, 'and then he goes')
        self.assertIn('∅ ' + atticus.BRAIN_QUIET, out); self.assertNotIn('✓', out); self.assertEqual(prompts, []); self.fakes['remember_turn'].assert_not_called()
        out, prompts, _ = self.ask({'card': card(worker='unclear'), 'why': ''}, 'and then he goes', spoken=False); self.assertIn('✓ Done.', out)

    def test_misheard_resume_starts_the_resume_agent(self):
        out, prompts, rows = self.ask({'card': card(worker='resume'), 'why': ''}, 'tell him my resume for this role')
        self.assertIn('✓ On it.', out); self.assertEqual(prompts, []); self.fakes['quick_resume'].assert_called_once_with('tell him my resume for this role', True)

    def test_nothing_happens_before_she_finishes(self):
        for more in ({'ask': 'When?'}, {'worker': 'unclear'}, {'worker': 'resume'}):
            out, prompts, rows = self.ask({'card': card(**more), 'why': ''}, 'my resume', commit=False)
            self.assertNotIn('✓', out); self.assertNotIn('∅', out); self.assertEqual((prompts, rows), ([], [])); self.fakes['quick_resume'].assert_not_called()

    def test_pointing_at_something_the_card_never_saw(self):
        out, prompts, _ = self.ask({'card': card(worker='unclear'), 'why': ''}, 'this one', more={'agentCard': '{}'})
        self.assertIn('✓ Done.', out)


class Gate(unittest.TestCase):
    def test_tools_wait_until_it_is_decided(self):
        ask = scratch_dir(self); Path(atticus.deciding(str(ask))).touch()
        def gate(sleep):
            with patch.dict(os.environ, {'ATTICUS_ASK': str(ask), 'ATTICUS_CLIENT': ''}), patch.object(atticus, 'wait_commit', return_value=True), patch.object(atticus.time, 'sleep', sleep), \
                    patch.object(sys, 'stdin', StringIO(json.dumps({'tool_name': 'Read', 'tool_input': {'file_path': '/x'}}))), redirect_stdout(StringIO()) as out: atticus.gate()
            return json.loads(out.getvalue())['hookSpecificOutput'] if out.getvalue().strip() else {}
        naps = []
        got = gate(naps.append); self.assertEqual(got['permissionDecision'], 'deny'); self.assertIn('not settled', got['permissionDecisionReason']); self.assertGreaterEqual(sum(naps), atticus.BRAIN_WAIT + 1)
        def third(s): naps.append(s); len(naps) == 3 and os.remove(atticus.deciding(str(ask)))
        naps.clear(); self.assertNotIn('not settled', json.dumps(gate(third))); self.assertEqual(len(naps), 3)


class Speed(unittest.TestCase):
    def go(self, slower, cards=5):
        from tools import brain_speed
        def first_words(question, folder):
            settings = json.loads(Path(folder, 'settings.json').read_text()); self.assertEqual(settings['voice'], 'x')
            if settings['brain'] and cards > brain_speed.ASKS.index(question):
                with open(os.path.join(folder, 'decisions.jsonl'), 'a') as f: f.write('{"did": "short"}\n')
            return 2 + slower * settings['brain']
        conf = scratch_dir(self); (conf / 'settings.json').write_text('{"voice": "x", "brain": true}')
        with patch.object(brain_speed, 'first_words', first_words), redirect_stdout(StringIO()): return brain_speed.main(str(conf))

    def test_noticeably_slower_or_missing_cards_fail(self):
        self.assertEqual([self.go(.6), self.go(1.1), self.go(.6, cards=3), self.go(.6, cards=0)], [0, 1, 1, 1])


class Faster(unittest.TestCase):
    def go(self, new, cards=5):
        from tools import brain_speed, speed_check
        def first_words(question, folder, root):
            with open(os.path.join(folder, 'decisions.jsonl'), 'a') as f: f.write('{"did": "%s"}\n' % ('short' if brain_speed.ASKS.index(question) < cards else ''))
            return 2 if root == '/old' else new
        with patch.object(speed_check, 'first_words', first_words), redirect_stdout(StringIO()) as out: code = speed_check.main('/old', str(scratch_dir(self)))
        return code, out.getvalue()

    def test_slower_than_before_or_missing_cards_fail(self):
        code, out = self.go(1.2); self.assertEqual(code, 0); self.assertIn('before 2.0 s, now 1.2 s', out)
        self.assertEqual([self.go(2.2)[0], self.go(2.6)[0], self.go(1.2, cards=3)[0]], [0, 1, 1])


class Ahead(unittest.TestCase):
    def test_value_error_and_a_thread_that_never_ran(self):
        self.assertEqual(atticus.ahead(lambda: 7)(), 7)
        with self.assertRaises(OSError): atticus.ahead(MagicMock(side_effect=OSError()))()
        with patch.object(atticus.threading, 'Thread'): self.assertEqual(atticus.ahead(lambda: 7)(), 7)

    def test_the_answer_does_not_wait_for_claude_to_close(self):
        folder = scratch_dir(self); claude = folder / 'claude'
        claude.write_text(f'#!{sys.executable}\nimport sys,json,time\nsys.stdin.readline()\nprint(json.dumps({{"type":"result","result":"Paris.","is_error":False,"total_cost_usd":0}}),flush=True)\ntime.sleep(2)\n'); claude.chmod(0o755)
        ask = folder / 'ask'; ask.mkdir()
        with patch.dict(os.environ, {'ATTICUS_CLAUDE': str(claude), 'ATTICUS_ASK': str(ask)}), patch.object(atticus, 'client', return_value='claude'):
            real = subprocess.Popen   # the tests' own guard refuses programs in the temp folder
            with patch.object(atticus.subprocess, 'Popen', lambda args, **k: real([sys.executable, *args], **k)): p = atticus.start_claude()
            self.addCleanup(atticus.stop_claude, p); self.addCleanup(p.stdout.close); start = time.monotonic(); reply, _, _ = atticus.run('capital of France', p)
        self.assertEqual((reply, atticus.run.ok), ('Paris.', True)); self.assertLess(time.monotonic() - start, 1.2)

    def test_what_was_already_asked_is_not_asked_twice(self):
        p = MagicMock(ask=str(scratch_dir(self)), stdout=iter(['{"type":"result","result":"Paris.","total_cost_usd":0}\n'])); p.poll.return_value = 0
        with patch.object(atticus, 'client', return_value='claude'), patch.object(atticus, 'relay'): reply, _, _ = atticus.run('capital of France', p, sent=True)
        self.assertEqual(reply, 'Paris.'); p.stdin.write.assert_not_called()


class Wiring(unittest.TestCase):
    def test_the_app_and_settings_know_it(self):
        read = lambda *p: Path(ROOT, *p).read_text(encoding='utf-8')
        self.assertIn('data-k="brain"', read('ui', 'settings.html')); swift = read('Atticus.swift')
        for part in ('"brain": true', '"spoken":spoken', 'speculative: true, spoken: true', ': text, spoken: true', 'line.hasPrefix("∅ ")'): self.assertIn(part, swift)
        self.assertNotIn('run(t, spoken', swift)   # the typing box: what she types is always meant for Friday

    def test_sure_skips_only_the_wording_check(self):
        with patch.object(atticus, 'resume_inputs', return_value=(None, None, None, 'no resume yet')), patch.object(atticus, 'RESUME_RULES', str(scratch_dir(self) / 'rules')):
            self.assertIsNone(atticus.quick_resume('tell the my resin')); self.assertEqual(atticus.quick_resume('tell the my resin', True), 'no resume yet')


if __name__ == '__main__': unittest.main()
