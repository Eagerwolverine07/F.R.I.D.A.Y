""" "Open Claude and prompt...": the spoken words become a proper prompt in a new chat of the Claude app, and it is sent only when they say so."""
import json, os, subprocess, tempfile, time, unittest, urllib.parse
from pathlib import Path
from unittest.mock import MagicMock, patch

import atticus

PROMPT = 'Plan a weekend in Portland, Maine & keep it under $600.\n\nGive me a day-by-day plan.'


class ClaudeApp(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.opened, self.code, self.turns, self.wrote, self.picture = [], 0, [], MagicMock(), ''
        def run(cmd, **_):
            if cmd[1:] == ['--text', 'Claude', '']: return subprocess.CompletedProcess(cmd, 0, self.picture, '')
            self.opened.append(cmd); return subprocess.CompletedProcess(cmd, self.code, '', '')
        self.small = MagicMock(return_value=(PROMPT + '\n', '')); self.press = MagicMock(side_effect=self.pressing); self.map = {'pid': 7, 'focusIdentity': 'AXTextArea:x', 'description': 'Focused: ' + PROMPT}
        p = patch.multiple(atticus, DIR=folder.name, ask_small=self.small, task_problem=self.wrote, free_focus=MagicMock(), say=MagicMock(), recent=lambda: self.turns, client=lambda: 'claude',
                           hands_map=MagicMock(side_effect=lambda app: self.map), hands_action=self.press, hearing_fixes=lambda: {}); p.start(); self.addCleanup(p.stop)
        for target, new in ((atticus.subprocess, {'run': run}), (atticus.time, {'sleep': lambda s: None})):
            p = patch.multiple(target, **new); p.start(); self.addCleanup(p.stop)
        p = patch.dict(os.environ, {'ATTICUS_FRONT': 'Google Chrome'}); p.start(); self.addCleanup(p.stop); os.environ.pop('ATTICUS_LIVE', None)
        self.checked, self.did, self.refuse = {'pid': 7}, [], []

    def pressing(self, args, authorize):
        self.did.append(args[0]); ok = authorize(self.checked); said = self.refuse.pop(0) if self.refuse else '' if ok else 'Action cancelled.'
        return self.checked, subprocess.CompletedProcess(args, 1 if said else 0, said, '')

    def link(self): return urllib.parse.parse_qs(urllib.parse.urlsplit(self.opened[-1][-1]).query).get('q', [''])[0]

    def test_what_counts(self):
        for said, words, send in (
                ('Open Claude and prompt. So I want to plan a weekend in Boston, no, Portland.', 'prompt. So I want to plan a weekend in Boston, no, Portland.', False),
                ('open clade and prompt it to write a toast and send it', 'prompt it to write a toast', True),
                ('Hey Friday, can you open Claude, new chat, and ask about my lunch menu', 'ask about my lunch menu', False),
                ('open cloud and type how do I cook rice, but don’t send it'.replace('’', "'"), 'type how do I cook rice', False),
                ('Open the Claude app and give it a good prompt about sleep, then hit enter.', 'give it a good prompt about sleep', True),
                ('Open Claude, start a new chat about taxes.', 'about taxes.', False), ('start a new Claude chat about taxes', 'about taxes', False), ('open a new chat in Claude about taxes', 'about taxes', False),
                ('ask Claude how to fix a chair', 'ask Claude how to fix a chair', False), ('ask claude to write an email and send it to Bob', 'ask claude to write an email and send it to Bob', False),
                ('Open Claude. New chat.', '', False), ('open Claude and prompt', '', False), ('open Claude and prompt, send it', '', False)):
            self.assertEqual(atticus.claude_ask(said), (words, send), said); self.assertTrue(atticus.quick_hint(atticus.plain(said)), said)

    def test_what_does_not(self):
        for said in ('open Claude', 'open Claude Code and prompt it to fix the bug', 'ask Claude Code to fix the bug', "open Claude and tell me when it's done", 'open Claude and type hello in this chat', 'open iCloud and write a note',
                     'let me know when Claude is done', 'ask Claude in the background to tidy up', 'what is Claude', 'open the cloud settings', 'open Notes and write milk', 'I asked Claude about it', 'open Claudette and ask about shoes'):
            self.assertIsNone(atticus.claude_ask(said), said)
            self.assertIsNone(atticus.quick_claude(said), said)
        self.assertEqual(self.opened, []); self.assertFalse(atticus.quick_hint('send mom a message'))

    def test_filled_in_and_not_sent(self):
        said = atticus.fast('Open Claude and prompt, um, a weekend in Portland under 600')
        self.assertEqual(said, 'Your prompt is in a new Claude chat. Press Return or say “send it”.')
        self.assertEqual(self.opened[-1][:3], ['open', '-b', 'com.anthropic.claudefordesktop']); self.assertTrue(self.opened[-1][3].startswith('claude://claude.ai/new?q='))
        self.assertEqual(self.link(), PROMPT)   # the & and the line breaks arrive whole
        self.assertNotIn('+', self.opened[-1][3]); self.assertIn('um, a weekend in Portland under 600', self.small.call_args[0][1]); self.assertEqual(self.small.call_args[0][3], 'sonnet')
        self.press.assert_not_called(); self.assertEqual(atticus.fast.cmds, [])   # never learned as a shortcut that would replay an old prompt

    def test_a_menu_in_the_prompt_is_not_the_menu_bar(self):
        with patch.object(atticus, 'menu_bar_click') as bar: self.assertIn('new Claude chat', atticus.fast('open Claude and ask about my lunch menu'))
        bar.assert_not_called()

    def test_waits_for_the_whole_sentence(self):
        with patch.dict(os.environ, {'ATTICUS_LIVE': '1'}), patch.object(atticus, 'app_named', return_value=None), patch.object(atticus, 'app_heard', return_value=None):
            self.assertIsNone(atticus.fast('open Claude and prompt a weekend'))
        self.assertEqual(self.opened, []); self.small.assert_not_called()

    def test_sent_when_they_say_so(self):
        self.assertEqual(atticus.quick_claude('open Claude and prompt a weekend in Portland and send it'), 'Sent to Claude.')
        self.press.assert_called_once(); self.assertEqual(self.press.call_args[0][0], ['press', 'return'])

    def test_never_pressed_blind(self):
        ask = 'open Claude and prompt a weekend in Portland and send it'; left = 'Your prompt is in a new Claude chat, but I could not send it. Press Return there.'
        good = self.map
        for bad in (None, {**good, 'focusIdentity': 'AXButton:x'}, {**good, 'focusIdentity': ''}, {**good, 'description': 'Some older chat'}):
            self.map = bad; self.assertEqual(atticus.quick_claude(ask), left, bad); self.press.assert_not_called()
            self.assertIn('Return was not pressed in Claude: ', self.wrote.call_args[0][0])
        self.map = good; self.checked = {'pid': 8}   # another app took over between looking and pressing
        self.assertEqual(atticus.quick_claude(ask), left)
        self.press.side_effect = subprocess.TimeoutExpired('x', 1); self.assertEqual(atticus.quick_claude(ask), left)

    def test_the_prompt_is_read_from_the_picture(self):
        """Her Mac, 29 Dec: the cursor was in the text box, but the controls did not hold its text."""
        self.map = {**self.map, 'description': 'TextArea "Write your prompt"'}
        ask = 'open Claude and prompt a weekend in Portland and send it'
        self.picture = 'Recents\nPlan a week-\nend in Portland, Maine & keep it'; self.assertEqual(atticus.quick_claude(ask), 'Sent to Claude.')
        self.press.reset_mock(); self.picture = 'Recents\nHow can I help you?'; self.assertIn('could not send it', atticus.quick_claude(ask)); self.press.assert_not_called()

    def test_a_page_that_still_moves_gets_another_try(self):
        """Her Mac, 29 Dec 13:52: the page moved between the look and the key, so the key was refused."""
        ask, moved = 'open Claude and prompt a weekend in Portland and send it', 'not_done: Return requires the same observed field and window. Run see again.'
        for refuse, did, sent in (([moved], ['press'] * 2, True), ([moved] * 3, ['press'] * 3 + ['click'], True), ([moved] * 3 + ['No visible control named "Send message".'], ['press'] * 3 + ['click'], False),
                                  (['Pressed, but the app closed'], ['press'], False)):   # the last one may have been sent: never twice
            self.did.clear(); self.refuse = refuse; self.assertEqual(atticus.quick_claude(ask) == 'Sent to Claude.', sent, refuse); self.assertEqual(self.did, did)
        self.did.clear(); self.press.side_effect = subprocess.TimeoutExpired('x', 1); self.press.reset_mock(); self.assertIn('could not send it', atticus.quick_claude(ask)); self.press.assert_called_once()

    def test_send_it_afterwards(self):
        filled = {'t': time.time(), 'q': 'open claude and prompt x', 'a': atticus.quick_claude('open Claude and prompt x')}
        self.assertIsNone(atticus.quick_claude('send it'))   # nothing was filled in
        self.turns = [filled]; self.assertIsNone(atticus.quick_claude('send it'))   # they are in Chrome now
        with patch.dict(os.environ, {'ATTICUS_FRONT': 'Claude'}):
            self.assertEqual(atticus.fast('Send it.'), 'Sent to Claude.'); self.press.assert_called_once()
            self.map = None; self.assertIn('could not press Return', atticus.quick_claude('send it'))
            self.turns = [filled, {'t': time.time(), 'q': 'draft a mail', 'a': 'Here is your mail.'}]; self.assertIsNone(atticus.quick_claude('send it'))
            self.turns = [{**filled, 't': time.time() - 700}]; self.assertIsNone(atticus.quick_claude('send it'))
        self.assertTrue(atticus.quick_hint('send it'))

    def test_their_own_words_when_claude_cannot_word_it(self):
        self.small.return_value = ('', '')
        self.assertEqual(atticus.quick_claude('open Claude and ask about rice'), 'I could not reword it, so your own words are in a new Claude chat. Press Return or say “send it”.')
        self.assertEqual(self.link(), 'ask about rice'); self.wrote.assert_called_once()

    def test_only_a_new_chat(self):
        self.assertEqual(atticus.quick_claude('Open Claude. New chat.'), 'A new Claude chat is open. Say “ask Claude” and what you want.')
        self.assertEqual(self.opened[-1][-1], 'claude://claude.ai/new'); self.small.assert_not_called()

    def test_no_app_is_said(self):
        self.code = 1; self.assertEqual(atticus.quick_claude('open Claude and ask about rice'), 'I could not open the Claude app. Is it installed on this Mac?'); self.press.assert_not_called()

    def test_very_long_words_fit_the_link(self):
        self.small.return_value = ('é' * 20000, ''); atticus.quick_claude('ask Claude about it'); self.assertEqual(len(self.link()), 14000)

    def test_a_pause_after_open_claude(self):
        """The live half already opened the app; main() must still see the whole sentence."""
        seen = []
        class Stop(Exception): pass
        def fast(text): seen.append(text); raise Stop
        request = {'front': 'Finder', 'task': 'Open Claude and prompt a weekend', 'remaining': 'and prompt a weekend', 'done': ['Opened Claude.'], 'spoken': True}
        other = {**request, 'task': 'Open Notes and play jazz', 'remaining': 'and play jazz', 'done': ['Opened Notes.']}
        for ask in (request, other):
            with patch.multiple(atticus, fast=fast, start_ai=lambda: None, licensed=lambda: True, ping=lambda: None, relay=lambda *a: None, window_summary=lambda *a: {}, screens=lambda: [], system_ui_context=lambda: '',
                                look=lambda *a, **k: [], front=lambda: ('Finder', ''), osa=lambda *a, **k: '', selection_context=lambda: 'x', goal_think=lambda t: None, memory_items=lambda: [], allow_focus=lambda t: None), \
                    patch.object(atticus.sys, 'argv', ['atticus.py', '--wait']), patch.object(atticus.sys, 'stdin', MagicMock(readline=lambda: json.dumps(ask))), patch.object(atticus.atexit, 'register'), patch.dict(os.environ):
                os.environ.pop('ATTICUS_COMMIT', None)
                with self.assertRaises(Stop): atticus.main()
        self.assertEqual(seen, [request['task'], other['remaining']])


if __name__ == '__main__': unittest.main()
