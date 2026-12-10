"""F.R.I.D.A.Y Phase 2: failures get a kind and a plain next step; only passing problems are tried again, later; a stop
cancels a waiting try; a routine failing run after run is written down. Scratch folders, no real agents."""
import importlib.util, json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_retries', ROOT / 'atticus.py')
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)

# What her own Mac logged when the Newsroom routine failed (Nov 2026), word for word where it matters.
SEEN = {'Failed to authenticate: OAuth session expired and could not be refreshed': 'signed-out',
        "I couldn't run the Newsroom agent or fetch today's brief: the shell permission was denied in this session's do": 'permission',
        "I couldn't run the Newsroom agent or get today's brief. Shell commands are blocked in this session": 'permission',
        'API Error: Request timed out.': 'network', 'API Error: 529 overloaded_error': 'network', 'Connection error.': 'network',
        'The agent stopped twice before finishing. Try again.': 'crash',
        'Restricted: F.R.I.D.A.Y is not allowed buying or paying. Nobody was asked': 'restricted',
        'The page had no such button.': 'other'}


class KindTests(unittest.TestCase):
    def test_every_kind_seen_on_her_mac(self):
        for text, kind in SEEN.items(): self.assertEqual(a.failure_kind(text), kind, text)

    def test_the_plain_step_comes_first_then_what_happened(self):
        words = a.failure_words('signed-out', 'Failed to authenticate: OAuth session expired')
        self.assertTrue(words.startswith("Claude's sign-in has expired")); self.assertIn('OAuth session expired', words)
        self.assertEqual(a.failure_words('other', 'The page had no such button.'), 'The page had no such button.')
        self.assertEqual(a.failure_words('other', ''), 'Task not completed')


class Manager(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory(); self.addCleanup(self.root.cleanup)
        p = mock.patch.multiple(a, DIR=self.root.name, HOME=self.root.name, PREFS=str(Path(self.root.name) / 'settings.json'), pref=lambda k, d: d)
        p.start(); self.addCleanup(p.stop)
        self.m = a.Agents(emit=lambda e: None, launch=lambda r: None); self.addCleanup(self.m.close)
        self.started = []
        s = mock.patch.object(self.m, 'start', side_effect=lambda i, text=None, evidence=None: self.started.append((i, text))); s.start(); self.addCleanup(s.stop)

    def row(self, **extra):
        r = self.m.new(); r.update({'title': 'Fixture', 'brief': 'Do it', 'status': 'running', **extra})
        self.m.rows[r['id']] = r; self.m.save(r); return r

    def test_a_passing_failure_waits_then_tries_again(self):
        r = self.row()
        before = time.time()
        self.m.finish(r, 'failed', 'API Error: Request timed out.')
        self.assertEqual((r['status'], r['autoRetries']), ('queued', 1))
        self.assertGreaterEqual(r['retryAt'], before + a.RETRY_DELAYS[0]); self.assertIn('Trying again in 30 s (2 of 3)', r['step'])
        self.assertNotIn('ended', r)
        self.m.drain(); self.assertEqual(self.started, [])   # not before its time
        r['retryAt'] = time.time() - 1; self.m.drain()
        self.assertEqual(len(self.started), 1); self.assertIn('Request timed out', self.started[0][1]); self.assertIn('never repeat a verified change', self.started[0][1])
        self.assertNotIn('retryAt', r)

    def test_it_gives_up_after_two_more_tries_and_says_why(self):
        r = self.row()
        for delay in a.RETRY_DELAYS:
            self.m.finish(r, 'failed', 'Connection error.'); self.assertEqual(r['status'], 'queued')
            self.assertAlmostEqual(r['retryAt'] - time.time(), delay, delta=2)
            r['status'] = 'running'
        self.m.finish(r, 'failed', 'Connection error.')
        self.assertEqual((r['status'], r['errorKind']), ('failed', 'network'))
        self.assertTrue(r['step'].startswith('The network or a service was not answering.'))
        self.assertNotIn('retryAt', r)

    def test_a_sign_in_or_permission_problem_is_never_retried(self):
        for text, kind in (('Failed to authenticate: OAuth session expired and could not be refreshed', 'signed-out'), ('Permission denied.', 'permission')):
            r = self.row()
            self.m.finish(r, 'failed', text)
            self.assertEqual((r['status'], r['errorKind']), ('failed', kind)); self.assertNotIn('autoRetries', r)
            self.assertTrue(r['step'].startswith(a.FAILURE_FIX[kind][:20]))

    def test_the_agents_own_failed_answer_is_not_retried(self):
        r = self.row()
        self.m.finish(r, 'done', 'The search kept timing out. [agent-result {"outcome":"failed","summary":"The search kept timing out."}]')
        self.assertEqual((r['status'], r['errorKind']), ('failed', 'network')); self.assertNotIn('autoRetries', r)   # it already tried its ways

    def test_an_answer_without_an_outcome_keeps_its_real_reason(self):
        r = self.row()   # word for word what the Newsroom routine answered on Nov 24, with no outcome tag
        self.m.finish(r, 'done', "I couldn't run the Newsroom agent or fetch today's brief: the shell permission was denied in this session's don't-ask mode.")
        self.assertEqual((r['status'], r['errorKind']), ('failed', 'permission'))
        self.assertIn('shell permission was denied', r['step']); self.assertNotIn('valid task outcome', r['step'])

    def test_a_stop_cancels_a_waiting_try(self):
        r = self.row()
        self.m.finish(r, 'failed', 'API Error: Request timed out.')
        self.m.command({'action': 'stop', 'id': r['id']})
        self.assertEqual((r['status'], r['step']), ('stopped', 'Stopped by you'))
        self.assertNotIn('retryAt', r); self.assertNotIn('followup', r)
        r['retryAt'] = 0; self.m.drain(); self.assertEqual(self.started, [])

    def test_a_waiting_try_survives_a_restart(self):
        r = self.row()
        self.m.finish(r, 'failed', 'API Error: Request timed out.')
        restored = a.Agents(emit=lambda e: None, launch=lambda r: None); self.addCleanup(restored.close)
        self.assertEqual(restored.rows[r['id']]['status'], 'queued'); self.assertIn('retryAt', restored.rows[r['id']])

    def test_success_clears_the_error(self):
        r = self.row(errorKind='network')
        self.m.finish(r, 'done', 'Done. [agent-result {"outcome":"done","summary":"Done."}]')
        self.assertNotIn('errorKind', r)

    def test_a_routine_failing_run_after_run_is_written_down(self):
        def run(n):
            r = self.row(routine='rt-1', title='Newsroom daily brief'); r['created'] = n
            self.m.finish(r, 'failed', 'Failed to authenticate: OAuth session expired'); r['ended'] = 1000 + n
            return r
        run(1); run(2)
        self.assertFalse(any('runs in a row' in l for l in a.task_problems(20)))
        run(3)
        self.assertIn('Routine "Newsroom daily brief" has failed 3 runs in a row (signed-out)', '\n'.join(a.task_problems(20)))

    def test_a_success_breaks_the_streak(self):
        for n, (text, outcome) in enumerate([('x', 'failed'), ('ok', 'done'), ('x', 'failed'), ('x', 'failed')]):
            r = self.row(routine='rt-2', title='Daily'); r['created'] = n
            if outcome == 'done': self.m.finish(r, 'done', 'ok [agent-result {"outcome":"done","summary":"ok"}]')
            else: self.m.finish(r, 'failed', 'Permission denied.')
            r['ended'] = 2000 + n
        self.assertFalse(any('runs in a row' in l for l in a.task_problems(20)))

    def test_the_task_list_leads_with_the_plain_step(self):
        r = self.row()
        self.m.finish(r, 'failed', 'Failed to authenticate: OAuth session expired')
        seen = {}
        a.agent_task_update({**r, 'status': 'running'}, seen); out = a.agent_task_update(r, seen)
        self.assertTrue(out[-1]['why'].startswith("Claude's sign-in has expired"))


if __name__ == '__main__':
    unittest.main()
