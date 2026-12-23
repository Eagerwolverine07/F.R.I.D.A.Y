"""Background tasks can use F.R.I.D.A.Y's own helper again, and still cannot send, buy or delete without her yes.

The bug (Nov 14 to 25 on her Mac): the gate re-ran a task's helper reads as "/bin/sh <helper> ...", outside the sandbox,
but only "<helper> ..." was on the sandbox's outside list, so Claude Code's don't-ask mode refused all 16 of them.
Plain look-ups like "--routine list" put up an Allow card nobody saw at 9 AM, and the Mac's sleep let that card
outlive Claude's own limit. Scratch folders only."""
import fnmatch, io, json, os, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

from tests.test_approvals import Scratch, a, AGENT

HELPER = a.ME


def outside_sandbox_without_asking(command):
    """Claude Code lets a command leave the sandbox in don't-ask mode only if it matches one of these patterns."""
    return any(fnmatch.fnmatchcase(command, pattern) for pattern in a.SAFE_OUT)


class HelperReadsLeaveTheSandbox(unittest.TestCase):
    def test_every_rewritten_helper_read_is_on_the_outside_list(self):
        reads = ['--history newsroom', '--search "world news today"', '--read "https://example.com/a b"', '--window Safari',
                 '--routine list', '--tasks', '--routes', '--approvals', '--help', '--calendar --help', '--hands see',
                 '--calendar \'{"action":"list","from":"2026-12-10T00:00:00-05:00","to":"2026-12-11T00:00:00-05:00"}\'']
        for tail in reads:
            rewritten = a.agent_read_command(f'{HELPER} {tail}')
            self.assertTrue(rewritten, tail)
            self.assertTrue(outside_sandbox_without_asking(rewritten), f'{rewritten!r} would be refused in don\'t-ask mode')

    def test_the_agent_sandbox_settings_carry_that_list(self):
        seen = {}
        def spy(args, **kw):
            seen['settings'] = json.loads(args[args.index('--settings') + 1]); raise OSError('stop here')
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(a.subprocess, 'Popen', side_effect=spy), \
             mock.patch.dict(os.environ, {'ATTICUS_CLAUDE': '/bin/true'}), mock.patch.object(a, 'pref', side_effect=lambda k, d=None: d), \
             mock.patch.object(a, 'user_agent_tools', return_value=[]):
            with self.assertRaises(OSError): a.start_claude('haiku', agent={'id': AGENT, 'directory': folder})
        self.assertIn(' '.join(a.helper_run()) + ' *', seen['settings']['sandbox']['excludedCommands'])


class LookupsNeverWait(Scratch):
    def test_routine_and_task_lookups_go_straight_through(self):
        with tempfile.TemporaryDirectory() as ask:
            for tail in ('--routine list', '--tasks', '--routes', '--approvals', '--help', '--calendar --help', '--draw --help',
                         '--calendar \'{"action":"list","from":"2026-12-10T00:00:00-05:00","to":"2026-12-11T00:00:00-05:00"}\''):
                decision, _, asked = self.gate('Bash', {'command': f'{HELPER} {tail}'}, ask=ask, agent=AGENT)
                self.assertEqual((decision, asked), ('allow', []), tail)

    def test_anything_that_changes_sends_or_opens_still_asks(self):
        with tempfile.TemporaryDirectory() as ask:
            for tail in ('--routine add time 09:00 daily "brief me"', '--routine remove abc', '--approvals set send auto',
                         '--calendar \'{"action":"add","title":"x","start":"2026-12-10T09:00:00-05:00","end":"2026-12-10T10:00:00-05:00"}\'',
                         '--calendar \'{"action":"delete","from":"2026-12-10T00:00:00-05:00","to":"2026-12-11T00:00:00-05:00"}\'',
                         '--calendar not-json', '--tasks extra', '--hands click Send', '--web click 3', '--show https://example.com',
                         '--play "song"', '--routine list; rm -rf ~', '--agents', '--newsroom'):
                decision, _, asked = self.gate('Bash', {'command': f'{HELPER} {tail}'}, ask=ask, agent=AGENT, answer=None)
                self.assertEqual(len(asked), 1, tail)
                self.assertEqual(decision, 'deny', tail)

    def test_a_send_still_needs_her_yes_and_a_restriction_still_holds(self):
        with tempfile.TemporaryDirectory() as ask:
            decision, _, asked = self.gate('mcp__Gmail__send_message', {'to': 'x'}, ask=ask, agent=AGENT, answer=None)
            self.assertEqual((decision, len(asked)), ('deny', 1))
            self.levels({'programs': 'restricted'})
            decision, _, asked = self.gate('Bash', {'command': f'{HELPER} --routine add time 09:00 daily "x"'}, ask=ask, agent=AGENT, answer='y')
            self.assertEqual((decision, asked), ('deny', []))


class NobodyThere(Scratch):
    def test_silence_is_not_reported_as_her_no(self):
        with tempfile.TemporaryDirectory() as ask:
            decision, why, _ = self.gate('Bash', {'command': 'ls ~/Documents'}, ask=ask, agent=AGENT, answer=None)
            self.assertEqual(decision, 'deny'); self.assertIn('needs-you', why); self.assertNotIn('said no', why)
            decision, why, _ = self.gate('mcp__Gmail__send_message', {'to': 'x'}, ask=ask, agent=AGENT, answer=None)
            self.assertEqual(decision, 'deny'); self.assertIn('needs-you', why)

    def test_her_no_is_still_a_no(self):
        with tempfile.TemporaryDirectory() as ask:
            _, why, _ = self.gate('Bash', {'command': 'ls ~/Documents'}, ask=ask, agent=AGENT, answer='n')
            self.assertIn('said no', why); self.assertNotIn('needs-you', why)


class CardsEndBeforeClaudesLimit(Scratch):
    def test_a_card_left_while_the_mac_sleeps_ends_on_the_wall_clock(self):
        """Monotonic time stands still (the Mac asleep) while the wall clock moves an hour: the card must end at once."""
        with tempfile.TemporaryDirectory() as ask:
            start, mono = time.time(), time.monotonic()
            clock = {'n': 0}
            def wall():
                clock['n'] += 1
                return start + (3600 if clock['n'] > 3 else 0)
            got = []
            with mock.patch.dict(os.environ, {'ATTICUS_ASK': ask, 'ATTICUS_AGENT': AGENT}), \
                 mock.patch.object(a.time, 'time', side_effect=wall), mock.patch.object(a.time, 'monotonic', return_value=mono), \
                 mock.patch.object(a, 'activity'):
                # In a thread so a card that never ends fails this test in seconds instead of hanging the whole run.
                worker = threading.Thread(target=lambda: got.append(a.ask_user({'q': 'Allow this task action?', 'cmd': 'x'}, 600)), daemon=True)
                worker.start(); worker.join(10)
            self.assertFalse(worker.is_alive(), 'the card kept waiting although an hour had passed on the wall clock')
            self.assertEqual(got, [None])

    def test_the_card_is_shorter_than_the_hook_limit(self):
        source = Path(a.ME).read_text()
        self.assertIn("'timeout': 660 if agent else 140", source)
        self.assertIn("'task': bool(kind)}, 600)", source)


if __name__ == '__main__':
    unittest.main()
