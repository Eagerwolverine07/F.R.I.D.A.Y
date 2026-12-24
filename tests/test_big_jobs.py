"""A big goal goes to one lead agent that plans it and sends look-ups out side by side; everything else goes as it did."""
import json, os, sys, time, unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import atticus
from tests import scratch_dir, test_agents as agents, test_brain as brain   # modules, not the classes: importing a class would run its tests here too

GOAL = 'compare Box and Keepit for sales jobs and pick one'
PLAN = '[agent-plan {"steps":["Look both up","Pick"],"completed":1}]'
RESULT = '[agent-result {"outcome":"done","summary":"Box fits best."}]'


class Choosing(unittest.TestCase):
    def setUp(self):
        for patcher in (patch.dict(os.environ, {'ATTICUS_UI': '1'}), patch.object(atticus, 'client', return_value='claude')): patcher.start(); self.addCleanup(patcher.stop)
        os.environ.pop('ATTICUS_CARET', None)

    def big(self, task=GOAL, did='long', pointing=False, **more): return atticus.brain_big(brain.card(**{'size': 'big', 'worker': 'web', **more}), task, did, pointing)

    def test_only_a_big_goal(self):
        for worker in ('web', 'calendar', 'mac', 'screen', 'chat'): self.assertTrue(self.big(worker=worker), worker)
        self.assertTrue(self.big(did='short')); self.assertFalse(self.big(size='simple'))
        for did in ('ask', 'quiet', 'resume'): self.assertFalse(self.big(did=did), did)
        self.assertFalse(atticus.brain_big(None, GOAL, ''))

    def test_unsure_which_worker_is_fine_unsure_what_is_meant_is_not(self):
        for worker in ('web', 'agents', 'resume'): self.assertTrue(self.big(did='', sure=False, worker=worker), worker)
        self.assertFalse(self.big(did='', sure=False, ask='Which town?')); self.assertTrue(self.big(ask='Which town?'))   # sure, and answering her question already
        self.assertFalse(self.big(did='', sure=False, worker='unclear')); self.assertFalse(self.big(did='', sure=False, size='simple'))

    def test_what_has_its_own_way_stays_there(self):
        for worker in ('resume', 'agents', 'friday', 'music', 'timer', 'weather', 'news', 'unclear'): self.assertFalse(self.big(worker=worker), worker)
        for task in ('find three jobs and tailor my resume to each', 'send my CV to both'): self.assertFalse(self.big(task), task)
        self.assertFalse(self.big(pointing=True))

    def test_words_for_the_text_cursor_stay(self):
        with patch.dict(os.environ, {'ATTICUS_CARET': '1'}): self.assertFalse(self.big(worker='chat')); self.assertTrue(self.big(worker='web'))

    def test_nowhere_to_run_it(self):
        with patch.dict(os.environ, {'ATTICUS_UI': '0'}): self.assertFalse(self.big())
        with patch.object(atticus, 'client', return_value='pi'): self.assertFalse(self.big())


class WholeAsk(unittest.TestCase):
    def ask(self, **more):
        with patch.dict(os.environ, {'ATTICUS_UI': '1'}), patch.object(atticus, 'work_page', return_value={}), patch.object(atticus, 'persist_handoff') as self.saved:
            os.environ.pop('ATTICUS_CARET', None)
            return brain.WholeAsk.ask(self, {'card': brain.card(**{'size': 'big', 'worker': 'web', 'want': 'compare Box and Keepit.', **more.pop('card', {})}), 'why': ''}, GOAL, **more)

    def test_said_at_once_then_handed_over(self):
        out, prompts, rows = self.ask()
        said, move = [l for l in out.splitlines() if l[:1] in '✓⤴' and l]
        self.assertEqual(said, "✓ On it, boss: compare Box and Keepit. I'll tell you when it's done."); self.assertEqual(prompts, [])
        brief = json.loads(move[2:])
        self.assertEqual((brief['title'], brief['request'], brief['big'], brief['accepted']), ('Compare Box and Keepit', GOAL, True, True)); self.assertIn('Front app: Chrome.', brief['context'])
        self.assertEqual(brief['brief'], 'compare Box and Keepit. In their words: ' + GOAL)
        self.assertEqual(self.saved.call_args[0], (brief, os.getpid()))   # saved before the app hears of it, so a quit cannot lose it
        self.assertEqual(rows[0]['did'], 'big'); self.fakes['stop_claude'].assert_called(); self.fakes['remember_turn'].assert_called_once()

    def test_not_before_she_finishes(self):
        out, prompts, rows = self.ask(commit=False)
        self.assertNotIn('✓', out); self.assertNotIn('⤴', out); self.assertEqual((prompts, rows), ([], [])); self.saved.assert_not_called()

    def test_small_unsure_or_about_something_shown_goes_as_before(self):
        for more in ({'card': {'size': 'simple'}}, {'card': {'sure': False, 'ask': 'Which?'}}, {'more': {'agentCard': '{}'}}, {'selection_context': lambda *a: 'Selected text: hi'}):
            out, prompts, _ = self.ask(**more); self.assertIn('✓ Done.', out, more); self.assertNotIn('⤴', out, more); self.assertEqual(len(prompts), 1, more)


class Tags(unittest.TestCase):
    def test_only_the_tags_are_cut(self):
        for text, seen in ((PLAN + '\n\nBox. ' + RESULT, 'Box.'), (PLAN + RESULT + '\n\n**Box** [a](b)', '**Box** [a](b)'), ('Box [agent-plan {"st', 'Box'),
                           ('Box ' + RESULT[:-9], 'Box'), ('[agent-tools]', ''), ('Look up [this]', 'Look up [this]')):
            self.assertEqual(atticus.agent_visible_text(text), seen, text)
        self.assertEqual(atticus.agent_tags(PLAN + ' then ' + PLAN.replace('1}', '2}'))[1]['completed'], 2)


class TheLead(unittest.TestCase):
    setUp, prepare, until, gate = (getattr(agents.AgentTests, name) for name in ('setUp', 'prepare', 'until', 'gate'))

    def started(self, **more):
        folder = Path(self.root.name) / 'lead'; folder.mkdir(exist_ok=True)
        with patch.object(atticus.subprocess, 'Popen') as popen, patch.object(atticus.shutil, 'which', return_value='/bin/claude'):
            atticus.start_claude('sonnet', {'id': 'ab' * 16, 'directory': str(folder), **more}).errors.close()
        args = popen.call_args.args[0]
        return args, args[args.index('--tools') + 1].split(','), args[args.index('--system-prompt') + 1], popen.call_args.kwargs['env'], folder

    def test_only_a_big_job_gets_helpers_and_they_only_look(self):
        args, tools, system, env, folder = self.started(big=True)
        self.assertIn('Agent', tools); self.assertIn('plan it first', system); self.assertNotIn('No nested agents', system)
        self.assertEqual(env['CLAUDE_CODE_DISABLE_BACKGROUND_TASKS'], '1'); self.assertTrue((folder / 'searched').exists())
        helpers = json.loads(args[args.index('--agents') + 1])
        self.assertEqual(list(helpers), ['helper']); self.assertFalse(set(helpers['helper']['tools']) & {'Bash', 'Write', 'Edit', 'Agent', 'ToolSearch'})
        args, tools, system, env, _ = self.started()
        self.assertNotIn('Agent', tools); self.assertNotIn('--agents', args); self.assertIn('No nested agents', system); self.assertNotIn('plan it first', system)

    def test_no_other_kind_of_helper(self):
        for kind, allowed in (('helper', 'allow'), ('general-purpose', 'deny'), (None, 'deny')):
            told, _ = self.gate('Agent', {'subagent_type': kind, 'prompt': 'x'}, ATTICUS_AGENT='1')
            self.assertEqual(told['permissionDecision'], allowed, kind)

    def test_a_ready_helper_process_without_the_tools_is_not_used(self):
        self.manager.idle = idle = self.manager.new(); idle['_model'] = atticus.agent_model(); idle['_userTools'] = False
        self.assertNotEqual(self.prepare(big=True)['id'], idle['id']); self.assertTrue(self.manager.rows[self.prepare(big=True)['id']]['big'])
        self.assertEqual(self.prepare()['id'], idle['id'])

    def test_plan_and_answer_in_one_message_are_both_kept(self):
        row = self.prepare(big=True); self.manager.start(row['id'])
        self.manager.finish(row, 'done', PLAN + '\n' + RESULT + '\n\n**Box**, for its training.')
        self.assertEqual((row['status'], row['result'], row['summary']), ('done', '**Box**, for its training.', 'Box fits best.'))
        stuck = self.prepare(big=True); self.manager.start(stuck['id'])
        self.manager.finish(stuck, 'done', PLAN + '\n' + RESULT.replace('done', 'failed') + '\nBoth sites were down.')
        self.assertEqual((stuck['status'], stuck['result']), ('failed', 'Both sites were down.'))   # the pages show this as it is

    def test_one_word_after_a_minute_and_only_when_she_may_speak(self):
        row = self.prepare(big=True); small = self.prepare()
        for r in (row, small): self.manager.start(r['id'])
        self.until(lambda: row.get('sources') and small.get('sources'))   # the stand-in agent has sent all it will: its own plan must not land on top of this one
        row.update(plan=['a', 'b'], completed=1); said = lambda: [e['line'] for e in self.events if e['event'] == 'say']
        self.manager.box = {}; self.manager.tick(); self.assertEqual(said(), [])
        for r in (row, small): r['started'] -= 61
        self.manager.box = {'busy': True}; self.manager.tick(); self.assertEqual((said(), self.manager.says), ([], []))   # not queued either: it could come out after the answer
        self.manager.box = {}
        for _ in range(3): self.manager.tick()
        self.assertEqual(said(), ['Still on it, boss: Fixture task. 1 of 2 steps done.'])
        row['started'] -= 1; row['completed'] = 0; self.manager.tick()   # asked for more: a new run gets its own update, and no "0 of 2"
        self.assertEqual(said()[1:], ['Still on it, boss: Fixture task.'])


class ThePlanIsRead(unittest.TestCase):
    prepare, until = (getattr(agents.AgentTests, name) for name in ('prepare', 'until'))

    def test_a_plan_with_words_after_it_shows_the_steps(self):
        together = agents.WORKER.replace('"completed":1}]', '"completed":1}]\\n\\nChecking both')
        self.assertNotEqual(together, agents.WORKER)
        with patch.object(agents, 'WORKER', together): agents.AgentTests.setUp(self)
        row = self.prepare(big=True); self.manager.start(row['id'])
        self.until(lambda: row.get('steps'))
        self.assertEqual((row.get('plan'), row.get('completed')), (['Read the brief', 'Verify the result'], 1))
        self.assertIn({'text': 'Checking both'}, row['timeline'])


if __name__ == '__main__': unittest.main()
