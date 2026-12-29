""" "Open my resume project in Claude": found by name on Claude's own lists, opened by its official link, remembered under their own names, and filled with a prompt that is never sent by itself."""
import json, os, subprocess, tempfile, unittest, urllib.parse
from pathlib import Path
from unittest.mock import MagicMock, patch

import atticus

A, B, C, D, N = ('/project/019c7b74-b6b6-72f2-91aa-4fc63b99a367', '/project/11111111-b6b6-72f2-91aa-4fc63b99a367', '/chat/22222222-b6b6-72f2-91aa-4fc63b99a367', '/chat/33333333-b6b6-72f2-91aa-4fc63b99a367', '/code/project/chan_0123456789')
TITLES = {A: 'Resume 2026', B: 'Garden plans', C: 'Boston trip ideas', D: 'Boston trip budget', N: 'F.R.I.D.A.Y'}


class ClaudePlaces(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); self.file = os.path.join(folder.name, 'claude-places.json')
        self.opened, self.copied, self.page, self.gone, self.blind, self.scrolls, self.late, self.code, self.wrote = [], [], '', set(), False, 0, set(), 0, MagicMock()
        self.stuck = False
        def run(cmd, **k):
            if cmd == ['pbcopy']: self.copied.append(k['input'])
            else:
                self.opened.append(cmd[-1]); path = cmd[-1].removeprefix('claude://claude.ai')
                if not self.stuck: self.page = 'https://claude.ai' + (('/projects' if path.startswith('/project') or path == N else '/recents') if path in ('/project/', '/chat/', '/projects', '/recents') or path in self.gone else path)
            return subprocess.CompletedProcess(cmd, self.code, '', '')
        def call(args, **_):
            self.assertEqual(args[:2], ['links', atticus.CLAUDE_APP]); self.scrolls += args[2:] == ['more']
            if self.blind: return subprocess.CompletedProcess(args, 1, 'Allow Atticus in System Settings', '')
            listed = [p for p in TITLES if p not in self.gone and (p not in self.late or self.scrolls > 2) and self.page.endswith({'project': '/projects', 'chat': '/recents'}[atticus.claude_kind(p)])]
            links = [{'url': 'https://claude.ai' + p, 'name': TITLES[p] + ' Updated 3 days ago', 'text': TITLES[p], 'x': 300} for p in listed] + [{'url': 'https://claude.ai/settings', 'name': 'Settings', 'text': '', 'x': 0}, {'url': '', 'name': 'x', 'text': ''}]
            return subprocess.CompletedProcess(args, 0, json.dumps({'page': self.page, 'links': links}), '')
        self.small = MagicMock(return_value=('Write a & b.', ''))
        p = patch.multiple(atticus, DIR=folder.name, CLAUDE_PLACES=self.file, ask_small=self.small, task_problem=self.wrote, free_focus=MagicMock(), say=MagicMock(), recent=lambda: [], client=lambda: 'claude',
                           hands_call=call, claude_send=MagicMock(side_effect=AssertionError('sent')), hearing_fixes=lambda: {}); p.start(); self.addCleanup(p.stop)
        for target, new in ((atticus.subprocess, {'run': run}), (atticus.time, {'sleep': lambda s: None})):
            p = patch.multiple(target, **new); p.start(); self.addCleanup(p.stop)
        p = patch.dict(os.environ, {'ATTICUS_FRONT': 'Google Chrome'}); p.start(); self.addCleanup(p.stop); os.environ.pop('ATTICUS_LIVE', None)

    def data(self): return json.loads(Path(self.file).read_text())

    def test_what_counts(self):
        for said, want in (
                ('Open my resume project in Claude.', ('open', 'project', 'resume', '', False)), ('open claude and go to my resume project', ('open', 'project', 'resume', '', False)),
                ('Hey Friday, can you find the Boston trip chat in clade?', ('open', 'chat', 'Boston trip', '', False)), ('open the chat about my Boston trip in Claude', ('open', 'chat', 'my Boston trip', '', False)),
                ('open my Claude resume project', ('open', 'project', 'resume', '', False)), ('In Claude, open the garden project', ('open', 'project', 'garden', '', False)),
                ('In my resume project, ask Claude to write a summary, and send it', ('prompt', 'project', 'resume', 'ask Claude to write a summary', True)),
                ('ask Claude in my resume project to write a summary', ('prompt', 'project', 'resume', 'to write a summary', False)),
                ('open my resume project in Claude and prompt it to write a summary', ('prompt', 'project', 'resume', 'prompt it to write a summary', False)),
                ('open Claude, new chat in my resume project about cover letters', ('prompt', 'project', 'resume', 'about cover letters', False)),
                ('start a new chat in my resume project in Claude', ('new', 'project', 'resume', '', False)),
                ('open my New York trip chat in Claude', ('open', 'chat', 'New York trip', '', False)), ('show my Claude projects', ('list', 'project', '', '', False)), ('open my chats in Claude', ('list', 'chat', '', '', False)),
                ('remember this as my resume project in Claude', ('remember', 'project', 'resume', '', False))):
            self.assertEqual(atticus.claude_place(said), want, said); self.assertTrue(atticus.quick_hint(atticus.plain(said)), said)

    def test_what_does_not(self):
        for said in ('open my resume project', 'open the Boston trip chat', 'in my resume project write a summary', 'remember this as my resume project', 'open the group chat in Claude', 'open this chat in Claude', 'open the last chat in Claude', 'start a new chat in Claude',
                     'open Claude and show me how to plan a project', 'open Claude and prompt a weekend', 'open Claude and ask about my school project', 'open Claude Code and open my resume project', 'ask Claude to plan my garden project',
                     'open Claude, new chat, and write about the garden project in school', 'open the project folder', 'what is a project', 'remember that Claude is a project'):
            self.assertIsNone(atticus.claude_place(said), said)
        with patch.dict(os.environ, {'ATTICUS_FRONT': 'Claude'}):   # with Claude in front the short form is enough
            self.assertEqual(atticus.claude_place('open my resume project')[:3], ('open', 'project', 'resume')); self.assertEqual(atticus.claude_place('remember this as my resume project')[0], 'remember')

    def test_opens_by_name_then_straight_away(self):
        self.assertEqual(atticus.fast('Open my resume project in Claude'), '“Resume 2026” is open in Claude.')
        self.assertEqual(self.opened, ['claude://claude.ai/project/', 'claude://claude.ai' + A]); self.opened.clear()
        self.assertEqual(atticus.fast('open my resume project'), '“Resume 2026” is open in Claude.')   # known now: no list, and no need to say Claude
        self.assertEqual(self.opened, ['claude://claude.ai' + A]); self.assertEqual(os.stat(self.file).st_mode & 0o777, 0o600)
        self.assertEqual(atticus.fast.cmds, [])
        self.assertEqual(atticus.quick_claude('open the friday project in Claude'), '“F.R.I.D.A.Y” is open in Claude.'); self.assertEqual(self.opened[-1], 'claude://claude.ai' + N)

    def test_several_fit(self):
        self.assertEqual(atticus.quick_claude('open my Boston chat in Claude'), 'I found 2 chats for “Boston”: “Boston trip ideas”, “Boston trip budget”. Which one? Say its whole name.')
        self.assertEqual(self.opened, ['claude://claude.ai/chat/']); self.assertEqual(atticus.quick_claude('open the Boston trip budget chat in Claude'), '“Boston trip budget” is open in Claude.')
        self.assertIsNone(atticus.quick_claude('open my Boston chat'))   # unclear, and Claude was not named

    def test_a_name_heard_slightly_wrong(self):
        self.assertEqual(atticus.quick_claude('open the gardin project in Claude'), '“Garden plans” is open in Claude.')
        self.assertEqual([atticus.claude_fits(*p) for p in (('resume', 'My Resume'), ('resume', 'Resume 2026'), ('trip', 'Boston trip'), ('boston work', 'Boston trip'), ('project', 'Resume'), ('in box', 'Inbox'))], [4, 3, 2, 0, 0, 0])

    def test_not_there(self):
        said = atticus.quick_claude('open my tax project in Claude')
        self.assertIn('I could not find a project called “tax”', said); self.assertEqual(self.opened, ['claude://claude.ai/project/']); self.assertGreater(self.scrolls, 2)

    def test_further_down_the_list(self):
        self.late = {B}; self.assertEqual(atticus.quick_claude('open my garden project in Claude'), '“Garden plans” is open in Claude.'); self.assertGreater(self.scrolls, 2)

    def test_the_lists_own_address_is_the_second_way(self):
        real = atticus.claude_open
        def elsewhere(path): ok = real(path); self.page = 'https://claude.ai/new' if path in ('/project/', '/chat/') else self.page; return ok
        with patch.object(atticus, 'claude_open', elsewhere): self.assertEqual(atticus.quick_claude('open my garden project in Claude'), '“Garden plans” is open in Claude.')
        self.assertEqual(self.opened[:2], ['claude://claude.ai/project/', 'claude://claude.ai/projects'])

    def test_only_chats_in_sight_is_not_a_missing_project(self):
        only = lambda more=False: ('https://claude.ai/new', [{'path': C, 'title': TITLES[C], 'also': TITLES[C]}])
        with patch.object(atticus, 'claude_links', only): self.assertIn('I could not read your projects', atticus.quick_claude('open my garden project in Claude'))

    def test_deleted_since(self):
        atticus.quick_claude('open my resume project in Claude'); self.gone = {A}
        self.assertIn('I could not find a project called “resume”', atticus.quick_claude('open my resume project')); self.assertNotIn(A, json.dumps(self.data()))

    def test_unreadable_or_unseen_is_said(self):
        self.blind = True; self.assertIn('I could not read your projects', atticus.quick_claude('open my resume project in Claude')); self.wrote.assert_called_once(); self.assertFalse(os.path.exists(self.file))
        self.blind = False; atticus.quick_claude('open my resume project in Claude'); self.stuck, self.page = True, 'https://claude.ai/new'
        self.assertEqual(atticus.quick_claude('open my resume project'), 'I asked Claude to open “Resume 2026”, but I could not see whether it did.')
        self.code = 1; self.assertEqual(atticus.quick_claude('open my resume project'), 'I could not open the Claude app. Is it installed on this Mac?'); self.assertIn('could not open the Claude app', atticus.quick_claude('show my Claude chats'))

    def test_remember_under_their_own_name(self):
        self.page = 'https://claude.ai' + B + '?tab=files'
        self.assertEqual(atticus.quick_claude('remember this as my yard work project in Claude'), 'Saved. “Open my yard work project” now opens this project.')
        self.assertEqual(atticus.quick_claude('open my yard work project'), '“yard work” is open in Claude.'); self.assertEqual(self.opened, ['claude://claude.ai' + B])
        atticus.claude_store(seen=[{'path': A, 'title': 'Resume 2026'}]); self.page = 'https://claude.ai' + A
        self.assertEqual(atticus.quick_claude('remember this as my yard work project in Claude'), 'Saved. “Open my yard work project” now opens “Resume 2026”.')   # the new one replaces the old

    def test_remember_only_the_right_page(self):
        for page in ('https://claude.ai' + C, 'https://claude.ai/new', 'https://claude.ai/project/', 'https://evil.example/project/019c7b74-b6b6'):
            self.page = page; self.assertIn('so I saved nothing', atticus.quick_claude('remember this as my yard project in Claude'), page)
        self.page = ''; self.assertIn('I could not read which project is open', atticus.quick_claude('remember this as my yard project in Claude')); self.assertFalse(os.path.exists(self.file))

    def test_prompt_inside_a_project_is_never_sent(self):
        for tail, end in (('', 'Press Return or say “send it”.'), (' and send it', 'I did not send it yet: check that it shows the project, then say “send it”.')):
            said = atticus.quick_claude('in my resume project, ask Claude to write a summary' + tail)
            self.assertEqual(said, f'Your prompt is in a new Claude chat for “Resume 2026”. {end}'); self.assertIn(atticus.CLAUDE_FILLED, said)   # so "send it" works next
        self.assertEqual(self.opened[-1], 'claude://claude.ai/new?project=' + A.split('/')[-1] + '&q=Write%20a%20%26%20b.')
        self.assertEqual(atticus.quick_claude('start a new chat in my resume project in Claude'), 'A new Claude chat is open for “Resume 2026”.'); self.assertNotIn('q=', self.opened[-1])

    def test_prompt_in_an_ongoing_chat_is_copied(self):
        said = atticus.quick_claude('in my Boston trip ideas chat, ask Claude to add a museum')
        self.assertEqual(said, '“Boston trip ideas” is open in Claude, and your prompt is copied. Click its text box and press Command V.'); self.assertEqual(self.copied, ['Write a & b.']); self.assertEqual(self.opened[-1], 'claude://claude.ai' + C)
        atticus.quick_claude('in my friday project, ask Claude to list ideas'); self.assertEqual(self.opened[-1], 'claude://claude.ai' + N); self.assertEqual(len(self.copied), 2)   # a new-style project is one ongoing chat
        self.small.return_value = ('', ''); self.assertIn('your own words are copied', atticus.quick_claude('in my Boston trip ideas chat, ask Claude to add a museum'))

    def test_the_best_fit_of_the_right_kind_wins(self):
        p = lambda path, title: {'path': path, 'title': title}
        self.assertEqual(atticus.claude_find('trip', 'project', [p(A, 'Boston trip'), p(C, 'Trip'), p(B, 'Trip')]), [p(B, 'Trip')])   # the weaker fit goes, and a chat is no project
        atticus.claude_store(seen=[p(A, 'Boston trip')]); self.assertIsNone(atticus.claude_known('trip', 'project')); self.assertEqual(atticus.claude_known('Boston', 'project'), p(A, 'Boston trip'))   # a weak fit is looked up in Claude first

    def test_their_own_name_goes_with_a_deleted_place(self):
        atticus.claude_store('project yard', {'path': A, 'title': 'x'}); atticus.claude_store(gone=A); self.assertEqual(atticus.claude_places(), ({}, []))

    def test_no_chat_page_is_no_chat(self):
        self.page = 'https://claude.ai/new'; self.assertIn('so I saved nothing', atticus.quick_claude('remember this as my yard chat in Claude'))

    def test_a_broken_file_is_no_trouble(self):
        for text in ('', '[]', '{"saved": [], "seen": {}}', '{"saved": {"project resume": 1}, "seen": [1, {"path": 2}]}'):
            Path(self.file).write_text(text); self.assertEqual(atticus.claude_places(), ({}, []), text)
        self.assertEqual(atticus.quick_claude('open my resume project in Claude'), '“Resume 2026” is open in Claude.')

    def test_a_pause_after_open_claude(self):
        source = Path(atticus.__file__).read_text(); self.assertIn('if done and (claude_place(task) or claude_ask(task)): remaining, done = None, []', source)


if __name__ == '__main__': unittest.main()
