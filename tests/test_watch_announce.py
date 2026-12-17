"""When a window watch fires ("keep looking at this Claude thread and tell me when it's done"), F.R.I.D.A.Y says it out loud:
"Boss, your <task> is done." The notification on the right stays too.

Evidence, her log.jsonl on 11 Dec 00:20-00:24: the watch on the "Build two background agents" Claude window fired, showed
the notification, then ran "Tell the user Claude has finished and is back on screen." as a whole AI ask whose answer
("Boss, Claude has finished...") was printed into a detached process's /dev/null. Nothing was ever spoken.
Scratch folders, a stand-in window reader and the agent manager only; the Swift side is checked by reading its source."""
import io, json, os, subprocess, sys, time, unittest
from pathlib import Path
from unittest.mock import patch

import atticus
from tests import scratch_dir
from tests import test_agents as fixture   # a module, not the class: importing the class would run all its tests here too

SWIFT = (Path(__file__).resolve().parent.parent / 'Atticus.swift').read_text()
REAL_THEN = 'Tell the user Claude has finished and is back on screen.'   # word for word what her watch asked for


def queued(root):
    folder = Path(root) / 'announcements'
    return [json.loads(p.read_text())['line'] for p in sorted(folder.glob('*.json'), key=lambda p: p.stat().st_mtime_ns)] if folder.is_dir() else []


class WatchSpeaks(unittest.TestCase):
    def setUp(self):
        self.root = scratch_dir(self)
        self.notes = []
        for p in (patch.object(atticus.time, 'sleep'), patch.object(atticus, 'notify', side_effect=self.notes.append)):
            p.start(); self.addCleanup(p.stop)

    def window(self, text, code=0):
        return patch.object(atticus.subprocess, 'run', side_effect=lambda cmd, **kw: subprocess.CompletedProcess(cmd, code, stdout=text))

    def test_a_finished_claude_thread_is_said_aloud_with_its_name(self):
        with self.window('Build two background agents. All done.'):
            atticus.watch('', '', 'Claude', 'Build two background agents', 'gone', 'Running a command', name='resume agent build')
        self.assertEqual(queued(self.root), ['Boss, your resume agent build is done.'])
        self.assertEqual(len(self.notes), 1)   # the notification on the right stays as well
        self.assertIn('Claude: done.', self.notes[0])

    def test_a_your_or_the_in_the_name_is_not_said_twice(self):
        for name in ('your resume agent build', 'The resume agent build.', '  resume   agent build '):
            self.assertEqual(atticus.watch_subject(name, 'Claude', '', ''), 'your resume agent build')

    def test_with_no_name_the_window_title_words_are_used(self):
        with self.window('idle'):
            atticus.watch('', '', 'Claude', 'Build two background agents', 'gone', 'Running a command')
        self.assertEqual(queued(self.root), ['Boss, Build two background agents in Claude is done.'])

    def test_a_shell_test_is_never_read_out(self):
        with patch.object(atticus.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)):
            atticus.watch('test -e /tmp/x.done', '')
        self.assertEqual(queued(self.root), ['Boss, the thing you asked me to watch is done.'])

    def test_a_tell_the_user_follow_up_is_not_run_the_spoken_line_says_it(self):
        runs = []
        def run(cmd, **kw):
            runs.append(cmd); return subprocess.CompletedProcess(cmd, 0, stdout='idle')
        with patch.object(atticus.subprocess, 'run', side_effect=run):
            atticus.watch('', REAL_THEN, 'Claude', 'Build two background agents', 'gone', 'Running a command', name='resume agent build')
        self.assertFalse([c for c in runs if atticus.ME in c], runs)   # no AI ask started for it
        self.assertEqual(queued(self.root), ['Boss, your resume agent build is done.'])
        self.assertNotIn('Now:', self.notes[0])

    def test_real_follow_up_work_still_runs_after_the_line(self):
        runs = []
        def run(cmd, **kw):
            runs.append(cmd); return subprocess.CompletedProcess(cmd, 0, stdout='idle')
        with patch.object(atticus.subprocess, 'run', side_effect=run):
            atticus.watch('', 'open the new download in Preview', 'Safari', '', 'gone', 'downloading', name='download')
        self.assertEqual(runs[-1], [sys.executable, atticus.ME, 'open the new download in Preview'])
        self.assertEqual(queued(self.root), ['Boss, your download is done.'])

    def test_only_telling_requests_count_as_tell_only(self):
        for then in (REAL_THEN, 'tell me', 'Let the user know it finished', 'please notify Amber', 'say it is done', 'Announce that Claude is back'):
            self.assertTrue(atticus.TELL_ONLY.match(then), then)
        for then in ('open Notes', 'telling jokes is fun, play some music', 'summarize the reply', 'tell Sam on Slack it is done', 'reply to the email'):
            self.assertFalse(atticus.TELL_ONLY.match(then), then)

    def test_giving_up_after_three_hours_is_said_too(self):
        clock = iter([0, 0, 1, 2])   # then far past the 3 hours, however often it is read after that
        with self.window('Working (12s - esc to interrupt)'), patch.object(atticus.time, 'time', side_effect=lambda: next(clock, 1e9)):
            atticus.watch('', '', 'Claude', '', 'gone', 'esc to interrupt', name='resume agent build')
        self.assertEqual(queued(self.root), ["Boss, I stopped watching your resume agent build after 3 hours, and it still wasn't done."])

    def test_an_unreadable_window_is_said_too(self):
        with self.window('', 1):
            atticus.watch('', '', 'Claude', '', 'shows', 'done', name='resume agent build')
        self.assertEqual(len(queued(self.root)), 1)
        self.assertIn("Boss, I stopped watching your resume agent build: I can't read the Claude window", queued(self.root)[0])

    def test_a_line_that_cannot_be_queued_is_written_down(self):
        Path(self.root, 'announcements').write_text('a file where the folder should be')
        with self.window('idle'):
            atticus.watch('', '', 'Claude', '', 'gone', 'busy', name='build')
        self.assertIn('Could not queue a spoken line', (self.root / 'tasks-problems.log').read_text())
        self.assertEqual(len(self.notes), 1)   # and the notification still shows


READINGS = json.loads((Path(__file__).resolve().parent / 'fixtures' / 'claude_window_readings.json').read_text())   # her Mac, 2026-12-11 17:49-17:54, every ~7 s


class ClaudeThreadTimer(unittest.TestCase):
    """Her 17:05 watch waited for "Contemplating" to go: Claude's word changed within seconds, so it fired early, and nothing
    was watching when the thread really finished. A Claude watch now follows the ticking status timer, whatever word was given."""
    def setUp(self):
        self.root = scratch_dir(self)
        self.notes = []
        for p in (patch.object(atticus.time, 'sleep'), patch.object(atticus, 'notify', side_effect=self.notes.append)):
            p.start(); self.addCleanup(p.stop)

    def replay(self, numbers, phrase='Contemplating', mode='gone'):
        """Feeds her recorded readings in order; returns how many were read before it fired (None: it never fired)."""
        reads = iter(numbers); used = []
        def run(cmd, **kw):
            n = next(reads, None)
            if n is None: raise StopIteration
            used.append(n); return subprocess.CompletedProcess(cmd, 0, stdout=READINGS[n])
        try:
            with patch.object(atticus.subprocess, 'run', side_effect=run):
                atticus.watch('', '', 'Claude', 'Claude', mode, phrase, name='resume agent build')
        except (StopIteration, RuntimeError): return None   # readings ran out: it was still waiting
        return used[-1]

    def test_the_timer_is_found_in_every_working_reading_and_no_finished_one(self):
        working = {'03', '04', '05', '06', '07', '08', '09', '10', '36', '37', '38', '39', '41', '42', '43', '44'}
        for n, text in READINGS.items():
            self.assertEqual(atticus.claude_timer(text) is not None, n in working, (n, text))

    def test_a_changing_status_word_no_longer_fires_it(self):
        # the exact watch from 17:05 (word "Contemplating", mode gone), through a working stretch whose word keeps changing
        self.assertIsNone(self.replay([f'{n:02}' for n in range(3, 11)]))
        self.assertEqual(queued(self.root), [])

    def test_it_fires_about_15_seconds_after_the_timer_goes(self):
        self.assertEqual(self.replay([f'{n:02}' for n in range(3, 20)]), '13')   # 10 was the last timer: 11, 12, 13 without
        self.assertEqual(queued(self.root), ['Boss, your resume agent build is done.'])
        self.assertEqual(len(self.notes), 1)

    def test_one_missed_reading_mid_work_does_not_fire_it(self):
        self.assertIsNone(self.replay([f'{n:02}' for n in range(36, 45)]))   # 40 read no timer while still working
        self.assertEqual(queued(self.root), [])

    def test_unreadable_moments_never_count_toward_finished(self):
        reads = iter([(0, READINGS['05']), (0, READINGS['06']), (1, ''), (1, ''), (0, READINGS['11']), (0, READINGS['12'])])
        def run(cmd, **kw):
            item = next(reads, None)
            if item is None: raise StopIteration
            return subprocess.CompletedProcess(cmd, item[0], stdout=item[1])
        with patch.object(atticus.subprocess, 'run', side_effect=run), self.assertRaises((StopIteration, RuntimeError)):
            atticus.watch('', '', 'Claude', '', 'gone', 'x')
        self.assertEqual(queued(self.root), [])   # two failed reads plus one finished-looking one is not 15 s of finished

    def test_a_thread_already_finished_is_announced_after_a_minute(self):
        self.assertEqual(self.replay([f'{n:02}' for n in range(11, 35)]), '22')   # 12 readings, never working
        self.assertEqual(queued(self.root), ['Boss, your resume agent build is done.'])

    def test_the_same_timer_twice_is_text_on_screen_not_work(self):
        frozen = READINGS['07']
        with patch.object(atticus.subprocess, 'run', side_effect=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout=frozen)):
            atticus.watch('', '', 'Claude', '', 'gone', 'x')
        self.assertEqual(len(queued(self.root)), 1)   # a timer that never moves is not a working thread

    def test_message_text_ending_in_seconds_is_not_a_timer(self):
        long_line = 'The full test suite ran 1,485 tests and finished all of them in about 95s'
        self.assertGreater(len(long_line), 70)
        self.assertIsNone(atticus.claude_timer(long_line + '\nSteer this thread...'))
        for line in (':: Running a command 1m 5s', 'Thinking 2m', 'Doing 1m5s'):
            self.assertEqual(atticus.claude_timer('x\n' + line), line)

    def test_other_apps_keep_their_phrase_watch(self):
        with self.window_text('All set'):
            atticus.watch('', '', 'Orca', '', 'gone', 'esc to interrupt')
        self.assertIn('Orca: done.', self.notes[-1])

    def window_text(self, text):
        return patch.object(atticus.subprocess, 'run', side_effect=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout=text))


class TheNameReachesTheWatcher(unittest.TestCase):
    def setUp(self):
        self.root = scratch_dir(self)
        p = patch.object(atticus, 'WATCHING', str(self.root / 'watching')); p.start(); self.addCleanup(p.stop)

    def test_watch_passes_the_name_on_to_the_detached_watcher(self):
        argv = ['atticus.py', '--watch', 'Claude', 'Build two background agents', 'gone', 'Running a command', REAL_THEN, '--name', 'resume agent build']
        with patch.object(atticus.subprocess, 'Popen', return_value=unittest.mock.Mock(pid=123)) as popen, \
             patch.object(sys, 'argv', argv), patch('sys.stdout', new_callable=io.StringIO) as out:
            atticus.main()
        self.assertIn('watching Claude', out.getvalue())
        self.assertEqual(popen.call_args.args[0][2:], ['--watching', 'Claude', 'Build two background agents', 'gone', 'Running a command', REAL_THEN,
                                                       '--name', 'resume agent build'])

    def test_name_can_come_first_and_cmd_watches_take_it_too(self):
        for argv in (['--watch', '--name', 'backup', 'cmd', 'test -e x'], ['--watch', 'cmd', 'test -e x', 'open Notes', '--name', 'backup']):
            with patch.object(atticus.subprocess, 'Popen', return_value=unittest.mock.Mock(pid=7)) as popen, \
                 patch.object(sys, 'argv', ['atticus.py', *argv]), patch('sys.stdout', new_callable=io.StringIO) as out:
                atticus.main()
            self.assertIn('watching cmd', out.getvalue())
            self.assertEqual(popen.call_args.args[0][-2:], ['--name', 'backup'])

    def test_the_watcher_hands_the_name_to_watch(self):
        with patch.object(atticus, 'watch') as watch, patch.object(sys, 'argv', ['atticus.py', '--watching', 'Claude', 'T', 'gone', 'busy', '--name', 'build']):
            atticus.main()
        self.assertEqual(watch.call_args.kwargs.get('name'), 'build')
        self.assertEqual(watch.call_args.args, ('', '', 'Claude', 'T', 'gone', 'busy'))

    def test_without_a_name_nothing_changes(self):
        with patch.object(atticus.subprocess, 'Popen', return_value=unittest.mock.Mock(pid=9)) as popen, \
             patch.object(sys, 'argv', ['atticus.py', '--watch', 'Orca', '', 'gone', 'busy']), patch('sys.stdout', new_callable=io.StringIO):
            atticus.main()
        self.assertNotIn('--name', popen.call_args.args[0])

    def test_the_ai_is_told_to_name_the_task(self):
        self.assertIn('--name "<2-5 word task>"', atticus.SYSTEM)
        self.assertIn('request: real work only', atticus.SYSTEM)


class ManagerSaysIt(unittest.TestCase):
    setUp, until = fixture.AgentTests.setUp, fixture.AgentTests.until
    FREE = {'action': 'box', 'busy': False, 'typing': False, 'listening': False, 'quiet': False}

    def says(self):
        return [e['line'] for e in self.events if e.get('event') == 'say']

    def test_a_queued_line_is_said_once_the_box_is_free_and_only_once(self):
        self.assertTrue(atticus.announce_later('Boss, your resume agent build is done.'))
        self.manager.tick()
        self.assertEqual(self.says(), [])   # held while she is busy, so it never talks over her
        self.manager.command(self.FREE)
        self.assertEqual(self.says(), ['Boss, your resume agent build is done.'])
        self.manager.tick(); self.manager.command(self.FREE)
        self.assertEqual(len(self.says()), 1)
        self.assertEqual(os.listdir(atticus.announcements_dir()), [])   # taken, not left to be said again after a restart

    def test_with_the_box_free_it_is_said_on_the_next_tick(self):
        self.manager.command(self.FREE)
        atticus.announce_later('Boss, your download is done.'); atticus.announce_later('Boss, your backup is done.')
        self.until(lambda: (self.manager.tick(), len(self.says()) >= 1)[1])   # agents_service ticks every 0.15 s on her Mac
        self.until(lambda: (self.manager.tick(), ' '.join(self.says()).count('done') == 2)[1])   # one line each, or both in one bundle
        for part in ('Your download is done.', 'Your backup is done.'): self.assertIn(part.lower(), ' '.join(self.says()).lower())

    def test_two_lines_are_said_in_the_order_they_were_queued(self):
        os.makedirs(atticus.announcements_dir(), exist_ok=True)
        now = time.time()
        for name, line, at in (('0' * 32, 'Boss, your second is done.', now), ('f' * 32, 'Boss, your first is done.', now - 5),
                               ('8' * 32, 'Boss, your third is done.', now + 1)):
            Path(atticus.announcements_dir(), name + '.json').write_text(json.dumps({'line': line, 'at': at}))
        self.manager.tick(); self.manager.command(self.FREE)
        self.assertEqual(self.says(), ['Boss, 3 updates: Your first is done. Your second is done. Your third is done.'])   # one breath, in order

    def test_old_news_is_not_said_but_written_down(self):
        atticus.announce_later('Boss, your build is done.')
        path = next(Path(atticus.announcements_dir()).glob('*.json'))
        path.write_text(json.dumps({'line': 'Boss, your build is done.', 'at': time.time() - atticus.ANNOUNCE_FRESH - 5}))
        self.manager.tick(); self.manager.command(self.FREE)
        self.assertEqual(self.says(), [])
        self.assertIn('Not said aloud, too old', Path(atticus.DIR, 'tasks-problems.log').read_text())

    def test_a_broken_line_file_is_written_down_not_lost_silently(self):
        os.makedirs(atticus.announcements_dir(), exist_ok=True)
        Path(atticus.announcements_dir(), 'a' * 32 + '.json').write_text('{not json')
        self.manager.command(self.FREE); self.manager.tick()
        self.assertEqual(self.says(), [])
        self.assertIn('could not be read', Path(atticus.DIR, 'tasks-problems.log').read_text())
        self.assertEqual(os.listdir(atticus.announcements_dir()), [])

    def test_a_real_detached_watcher_reaches_the_manager(self):
        """The whole path as on her Mac: a separate atticus.py --watching process, then the running manager."""
        self.manager.command(self.FREE)
        shims = Path(atticus.DIR, 'bin'); shims.mkdir()
        (shims / 'osascript').write_text('#!/bin/sh\nexit 0\n'); (shims / 'osascript').chmod(0o755)   # the notification, off a Mac
        env = {**os.environ, 'ATTICUS_DIR': atticus.DIR, 'PATH': f'{shims}{os.pathsep}{os.environ["PATH"]}'}
        result = subprocess.run([sys.executable, atticus.ME, '--watching', 'cmd', 'true', '--name', 'resume agent build'],
                                env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.until(lambda: (self.manager.tick(), self.says() == ['Boss, your resume agent build is done.'])[1])


class SwiftSpeaksIt(unittest.TestCase):
    def test_a_say_event_is_spoken_unless_in_a_meeting_or_share(self):
        handler = SWIFT[SWIFT.index('} else if kind == "say" {'):]
        handler = handler[:handler.index('} else if kind == "chats"')]
        self.assertIn('event["line"] as? String', handler)
        self.assertRegex(handler, r'if quiet \{ send\(\["action":"unsaid"')
        self.assertIn('app.announce(line)', handler)   # the same wait-until-she-is-free speaker as "Done, boss"

    def test_the_say_branch_sits_in_the_event_chain_not_inside_the_agent_row_branch(self):
        receive = SWIFT[SWIFT.index('func receive(_ event:[String:Any])'):]
        self.assertLess(receive.index('kind == "say"'), receive.index('if let row = event["agent"]'))


if __name__ == '__main__':
    unittest.main()
