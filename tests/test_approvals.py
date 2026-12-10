"""F.R.I.D.A.Y Phase 2: approval levels (auto, confirm, restricted), enforced in the helper rather than by the AI. Scratch folders only."""
import importlib.util, io, json, os, stat, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_approvals', ROOT / 'atticus.py')
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)
AGENT = 'ab' * 16


class Scratch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        for p in (mock.patch.object(a, 'DIR', self.dir.name), mock.patch.object(a, 'PREFS', os.path.join(self.dir.name, 'prefs.json')),
                  mock.patch.dict(os.environ, {'ATTICUS_CLIENT': 'claude'})):
            p.start(); self.addCleanup(p.stop)
        for k in ('ATTICUS_AGENT', 'ATTICUS_ASK', 'ATTICUS_COMMIT'): os.environ.pop(k, None)

    def levels(self, levels=None, agents=None):
        Path(self.dir.name, 'approvals.json').write_text(json.dumps({'levels': levels or {}, 'agents': agents or {}}))

    def problems(self):
        return '\n'.join(a.task_problems(50))

    def gate(self, tool, inp, ask=None, agent=None, answer=None):
        env = {}
        if ask: env['ATTICUS_ASK'] = ask
        if agent: env['ATTICUS_AGENT'] = agent
        asked = []
        def fake_ask(j, secs): asked.append(j); return answer
        with mock.patch.dict(os.environ, env), mock.patch.object(a, 'ask_user', side_effect=fake_ask), mock.patch.object(a, 'preview_commands'), \
             mock.patch.object(a, 'connector_annotations', return_value={}), \
             mock.patch('sys.stdin', io.StringIO(json.dumps({'tool_name': tool, 'tool_input': inp}))), mock.patch('sys.stdout', new_callable=io.StringIO) as out:
            a.gate()
        text = out.getvalue()
        hook = json.loads(text)['hookSpecificOutput'] if text else {'permissionDecision': 'allow'}
        return hook['permissionDecision'], hook.get('permissionDecisionReason', ''), asked

    def named_agent(self, name):
        folder = Path(self.dir.name, 'agents', AGENT); folder.mkdir(parents=True)
        (folder / 'state.json').write_text(json.dumps({'id': AGENT, 'named': name}))


class CategoryTests(unittest.TestCase):
    def test_each_gate_question_lands_in_its_category(self):
        cases = {('Send this?', ''): 'send', ('Buy this?', ''): 'buy', ('Delete something?', ''): 'delete',
                 ('Change a file?', ''): 'files', ('Run a system command?', ''): 'programs', ('Run a program?', ''): 'programs',
                 ('Run a script?', ''): 'programs', ('Run outside the safe folder?', ''): 'programs',
                 ('Click this?', 'button "Next"'): 'clicks', ('Press this key?', ''): 'clicks'}
        for (q, d), want in cases.items():
            self.assertEqual(a.approval_category(q, d), want, q)

    def test_a_click_on_send_or_buy_is_judged_as_that(self):
        self.assertEqual(a.approval_category('Click this?', 'button "Send"'), 'send')
        self.assertEqual(a.approval_category('Click this?', 'button "Place order"'), 'buy')
        self.assertEqual(a.approval_category('Click this?', 'button "Move to Trash"'), 'delete')

    def test_connectors_are_judged_by_the_tool_name_only(self):
        self.assertEqual(a.approval_category('Allow this connector action?', tool='mcp__Gmail__send_message'), 'send')
        self.assertEqual(a.approval_category('Allow this connector action?', tool='mcp__Gmail__trash_thread'), 'delete')
        self.assertEqual(a.approval_category('Allow this connector action?', tool='mcp__Google_Calendar__create_event'), 'connectors')
        self.assertEqual(a.approval_category('Allow this connector action?', 'please order lunch', tool='mcp__Gmail__create_draft'), 'connectors')

    def test_an_unknown_risk_is_strict(self):
        self.assertEqual(a.approval_category('Allow this?'), 'programs')
        self.assertIn('programs', a.NEVER_AUTO)


class LevelTests(Scratch):
    def test_everything_asks_by_default(self):
        for c in a.APPROVAL_CATEGORIES: self.assertEqual(a.approval_level(c, ''), 'confirm', c)

    def test_saved_levels_apply(self):
        self.levels({'buy': 'restricted', 'files': 'auto'})
        self.assertEqual((a.approval_level('buy', ''), a.approval_level('files', ''), a.approval_level('send', '')), ('restricted', 'auto', 'confirm'))

    def test_auto_is_never_allowed_where_something_goes_out_or_is_lost(self):
        self.levels({c: 'auto' for c in a.NEVER_AUTO})
        for c in a.NEVER_AUTO: self.assertEqual(a.approval_level(c, ''), 'confirm', c)
        self.assertIn('never allowed', self.problems())   # the bad value is written down, not quietly ignored

    def test_an_agent_can_only_be_stricter(self):
        self.levels({'files': 'auto', 'send': 'restricted'}, {'Researcher': {'files': 'restricted', 'send': 'confirm'}})
        self.assertEqual(a.approval_level('files', 'Researcher'), 'restricted')
        self.assertEqual(a.approval_level('send', 'Researcher'), 'restricted')   # its own "confirm" cannot loosen the global restriction
        self.assertEqual(a.approval_level('files', 'Other'), 'auto')

    def test_a_broken_file_falls_back_to_asking_and_says_so(self):
        Path(self.dir.name, 'approvals.json').write_text('{not json')
        self.assertEqual(a.approval_level('files', ''), 'confirm')
        self.assertIn('Could not read approvals.json', self.problems())

    def test_bad_values_are_dropped(self):
        self.levels({'buy': 'whatever', 'nonsense': 'restricted', 'send': 'restricted'})
        self.assertEqual(a.approvals_read()['levels'], {'send': 'restricted'})

    def test_the_agent_name_comes_from_its_own_state_file(self):
        self.named_agent('Researcher')
        with mock.patch.dict(os.environ, {'ATTICUS_AGENT': AGENT}): self.assertEqual(a.current_agent_name(), 'Researcher')
        with mock.patch.dict(os.environ, {'ATTICUS_AGENT': '../etc'}): self.assertEqual(a.current_agent_name(), '')

    def test_a_restriction_is_written_down(self):
        self.levels({'buy': 'restricted'})
        level, category, why = a.approval_gate('Buy this?', '')
        self.assertEqual((level, category), ('restricted', 'buy'))
        self.assertIn('Restricted', why); self.assertIn('Restricted buy refused', self.problems())


class SetTests(Scratch):
    def test_stricter_takes_effect_without_a_dialog(self):
        with mock.patch.object(a, 'approvals_dialog') as dialog:
            out = a.approvals_set('buy', 'restricted')
        dialog.assert_not_called()
        self.assertIn('now Restricted', out); self.assertEqual(a.approval_level('buy', ''), 'restricted')
        self.assertEqual(stat.S_IMODE(os.stat(a.approvals_path()).st_mode), 0o600)

    def test_looser_needs_her_click(self):
        self.levels({'buy': 'restricted'})
        with mock.patch.object(a, 'approvals_dialog', return_value='Keep it'):
            self.assertIn('Nothing changed', a.approvals_set('buy', 'confirm'))
        self.assertEqual(a.approval_level('buy', ''), 'restricted')
        with mock.patch.object(a, 'approvals_dialog', return_value=''):   # dialog closed, timed out or osascript failed
            self.assertIn('Nothing changed', a.approvals_set('buy', 'confirm'))
        with mock.patch.object(a, 'approvals_dialog', return_value='Allow') as dialog:
            self.assertIn('now Confirm', a.approvals_set('buy', 'confirm'))
        self.assertIn('Right now it is Restricted', dialog.call_args[0][0])
        self.assertEqual(a.approval_level('buy', ''), 'confirm')

    def test_auto_refused_for_sending_even_with_a_click(self):
        with mock.patch.object(a, 'approvals_dialog', return_value='Allow'):
            self.assertIn('cannot be Auto', a.approvals_set('send', 'auto'))
        self.assertEqual(a.approval_level('send', ''), 'confirm')

    def test_per_agent(self):
        a.approvals_set('send', 'restricted', 'Researcher')
        self.assertEqual((a.approval_level('send', 'Researcher'), a.approval_level('send', '')), ('restricted', 'confirm'))
        self.assertIn('Researcher agent', a.approvals_summary())

    def test_bad_input(self):
        self.assertIn('No such category', a.approvals_set('rockets', 'auto'))
        self.assertIn('must be', a.approvals_set('files', 'sometimes'))

    def test_command_line(self):
        with mock.patch('sys.argv', ['atticus.py', '--approvals', 'set', 'Delete', 'Restricted']), mock.patch('sys.stdout', new_callable=io.StringIO) as out:
            a.main()
        self.assertIn('now Restricted', out.getvalue())
        with mock.patch('sys.argv', ['atticus.py', '--approvals']), mock.patch('sys.stdout', new_callable=io.StringIO) as out:
            a.main()
        self.assertIn('Deleting things: Restricted', out.getvalue())

    def test_the_dialog_defaults_to_no_change(self):
        with mock.patch.object(a, 'osa', return_value='Keep it') as osa:
            a.approvals_dialog('Let it?')
        script = osa.call_args[0][0]
        self.assertIn('default button "Keep it"', script); self.assertIn('cancel button "Keep it"', script)
        self.assertEqual(osa.call_args[0][1], 'Let it?')   # the words go in as an argument, never pasted into the script


class VoiceTests(Scratch):
    def say(self, words, on):
        with mock.patch('sys.stdout', new_callable=io.StringIO) as out, mock.patch.object(a, 'approvals_dialog', return_value='Allow'), \
             mock.patch.object(a.subprocess, 'run') as run:   # the ordinary settings fallback opens the app: here it must never be reached

            a.set_switch(words, on)
        run.assert_not_called()
        return out.getvalue()

    def test_loose_words_find_the_kind(self):
        self.assertIn('now Restricted', self.say('approve buying', 'never'))
        self.assertEqual(a.approval_level('buy', ''), 'restricted')
        self.say('approve emails', 'restricted'); self.assertEqual(a.approval_level('send', ''), 'restricted')
        self.say('approve deleting files', 'restricted'); self.assertEqual(a.approval_level('delete', ''), 'restricted')
        self.say('approve changing files', 'auto'); self.assertEqual(a.approval_level('files', ''), 'auto')
        self.say('approve clicks', 'restricted'); self.assertEqual(a.approval_level('clicks', ''), 'restricted')

    def test_for_an_agent(self):
        with mock.patch.object(a, 'named_agents', return_value=[{'name': 'Researcher', 'brief': 'x'}]):
            self.say('approve sending for the researcher agent', 'restricted')
        self.assertEqual((a.approval_level('send', 'Researcher'), a.approval_level('send', '')), ('restricted', 'confirm'))

    def test_list_and_unknown(self):
        self.assertIn('Buying or paying: Confirm', self.say('approvals', 'list'))
        self.assertIn('Which kind?', self.say('approve rockets', 'restricted'))

    def test_never_reaches_the_ordinary_settings(self):
        with mock.patch.object(a, 'save_pref') as save: self.say('approve buying', 'never')
        save.assert_not_called()


class GateTests(Scratch):
    def test_restricted_command_is_refused_without_asking(self):
        self.levels({'delete': 'restricted'})
        with tempfile.TemporaryDirectory() as ask:
            decision, why, asked = self.gate('Bash', {'command': 'rm notes.txt'}, ask=ask, answer='y')
        self.assertEqual((decision, asked), ('deny', [])); self.assertIn('Restricted', why)

    def test_restricted_holds_with_safe_mode_off(self):
        a.save_pref('safe', False); self.levels({'send': 'restricted'})
        with tempfile.TemporaryDirectory() as ask:
            decision, why, _ = self.gate('Bash', {'command': 'curl -X POST https://example.com'}, ask=ask)
        self.assertEqual(decision, 'deny')

    def test_confirm_still_asks(self):
        with tempfile.TemporaryDirectory() as ask:
            decision, _, asked = self.gate('Bash', {'command': 'rm notes.txt'}, ask=ask, answer='y')
        self.assertEqual((decision, [j['q'] for j in asked]), ('allow', ['Delete something?']))
        with tempfile.TemporaryDirectory() as ask:
            decision, _, asked = self.gate('Bash', {'command': 'rm notes.txt'}, ask=ask, answer='n')
        self.assertEqual(decision, 'deny')

    def test_auto_files_skips_the_card(self):
        self.levels({'files': 'auto'})
        with tempfile.TemporaryDirectory() as ask:
            decision, _, asked = self.gate('Bash', {'command': 'echo hi > ~/notes.txt'}, ask=ask)
        self.assertEqual((decision, asked), ('allow', []))

    def test_auto_files_does_not_cover_deleting(self):
        self.levels({'files': 'auto'})
        with tempfile.TemporaryDirectory() as ask:
            _, _, asked = self.gate('Bash', {'command': 'rm ~/notes.txt'}, ask=ask, answer='y')
        self.assertEqual([j['q'] for j in asked], ['Delete something?'])

    def test_harmless_commands_are_untouched_by_a_restriction(self):
        self.levels({c: 'restricted' for c in a.APPROVAL_CATEGORIES})
        with tempfile.TemporaryDirectory() as ask:
            decision, _, asked = self.gate('Bash', {'command': 'echo hi'}, ask=ask)
        self.assertEqual((decision, asked), ('allow', []))

    def test_connector_send_restricted_but_drafting_still_asks(self):
        self.levels({'send': 'restricted'})
        with tempfile.TemporaryDirectory() as ask:
            decision, why, asked = self.gate('mcp__Gmail__send_message', {'to': 'x'}, ask=ask, answer='y')
            self.assertEqual((decision, asked), ('deny', []))
            decision, _, asked = self.gate('mcp__Gmail__create_draft', {'to': 'x'}, ask=ask, answer='y')
            self.assertEqual((decision, len(asked)), ('allow', 1))

    def test_restricted_for_one_agent_only(self):
        self.named_agent('Researcher'); self.levels(agents={'Researcher': {'files': 'restricted'}})
        with tempfile.TemporaryDirectory() as ask:
            decision, why, asked = self.gate('Write', {'file_path': '/tmp/x.txt', 'content': 'x'}, ask=ask, agent=AGENT, answer='y')
        self.assertEqual((decision, asked), ('deny', [])); self.assertIn('Researcher agent', why)

    def test_agent_file_write_auto(self):
        self.levels({'files': 'auto'})
        with tempfile.TemporaryDirectory() as ask:
            decision, _, asked = self.gate('Write', {'file_path': '/tmp/x.txt', 'content': 'x'}, ask=ask, agent=AGENT)
        self.assertEqual((decision, asked), ('allow', []))

    def test_agent_plain_command_never_auto(self):
        self.levels({'files': 'auto', 'clicks': 'auto'})
        with tempfile.TemporaryDirectory() as ask:
            _, _, asked = self.gate('Bash', {'command': 'ls ~/Documents/secret'}, ask=ask, agent=AGENT, answer='y')
        self.assertEqual(len(asked), 1)

    def test_the_approvals_file_cannot_be_touched_by_a_tool(self):
        with tempfile.TemporaryDirectory() as ask:
            decision, why, asked = self.gate('Bash', {'command': f'echo {{}} > {self.dir.name}/approvals.json'}, ask=ask, answer='y')
            self.assertEqual((decision, asked), ('deny', []))
            decision, _, _ = self.gate('Write', {'file_path': f'{self.dir.name}/approvals.json', 'content': '{}'}, ask=ask, agent=AGENT, answer='y')
            self.assertEqual(decision, 'deny')


class HelperTests(Scratch):
    def test_replay_never_runs_a_restricted_step_even_with_safe_mode_off(self):
        a.save_pref('safe', False); self.levels({'delete': 'restricted'})
        with mock.patch.object(a, 'skills', return_value={'tidy': {'cmds': ['rm ~/old.txt'], 'asked': 'tidy'}}), \
             mock.patch.object(a, 'shortcut_commands', side_effect=lambda asked, cmds, app='': cmds), mock.patch.object(a.subprocess, 'run') as run:
            self.assertIsNone(a.replay('tidy'))
        run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
