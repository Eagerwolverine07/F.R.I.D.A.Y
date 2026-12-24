"""The six must-fix findings of the 23 Dec 2026 audit: alarms, sleep and restarts, the daily briefing, the agents' loop, Safe mode, install links."""
import datetime as dt, importlib.util, json, os, signal, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('ATTICUS_DIR', tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location('atticus_audit', ROOT / 'atticus.py')
a = importlib.util.module_from_spec(spec); sys.argv = ['atticus.py']; spec.loader.exec_module(a)


class Scratch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        for name, value in (('DIR', self.dir.name), ('NEWS_DIR', self.dir.name + '/newsroom')):
            p = mock.patch.object(a, name, value); p.start(); self.addCleanup(p.stop)
        os.makedirs(a.NEWS_DIR)

    def patch(self, target, name, value):
        p = mock.patch.object(target, name, value); p.start(); self.addCleanup(p.stop); return value


class AlarmWords(Scratch):
    def ask(self, words, now='2026-12-23 17:00'):
        """What she says, through the same steps as a real ask -> the moment it rings, or None when it is not an instant alarm."""
        moment = dt.datetime.strptime(now, '%Y-%m-%d %H:%M'); set_for = []
        class Clock(dt.datetime):
            @classmethod
            def now(cls, tz=None): return moment
        with mock.patch.object(a, 'datetime', Clock), mock.patch.object(a, 'start_timer', lambda seconds, label, done: set_for.append(seconds)):
            t = a.spoken_numbers(a.spoken_clock(a.plain(words)))
            self.reply = a.quick_timer(t)
        return (moment + dt.timedelta(seconds=set_for[0])).strftime('%d %H:%M') if set_for else None

    def test_the_right_moment(self):
        for words, when in {
                'set an alarm in 20 minutes': '23 17:20', 'set an alarm for twenty minutes': '23 17:20', 'wake me up in 2 hours': '23 19:00',
                'wake me up in two and a half hours': '23 19:30', 'wake me in half an hour': '23 17:30', 'wake me up in an hour': '23 18:00',
                'set an alarm for 7:30 tomorrow morning': '24 07:30', 'set an alarm for 6:30 in the morning': '24 06:30',
                'set an alarm for tomorrow at 7': '24 07:00', 'set an alarm for tomorrow at 12': '24 12:00', 'set an alarm for tomorrow at 9 pm': '24 21:00', 'alarm for 8 tomorrow night': '24 20:00',
                'wake me up at half past seven': '23 19:30', 'wake me up at seven thirty': '23 19:30', 'wake me up at seven thirty am': '24 07:30',
                'set an alarm for six fifteen': '23 18:15', 'set an alarm for six oh five': '23 18:05', 'set an alarm for ten forty five': '23 22:45',
                'wake me at quarter to eight in the morning': '24 07:45', 'wake me at a quarter past six am': '24 06:15', 'alarm for quarter to one am': '24 00:45',
                'set an alarm for 7 am': '24 07:00', 'wake me up at 7': '23 19:00', 'wake me up at 7 a.m.': '24 07:00', 'set my alarm to 7': '23 19:00',
                "set an alarm for 6 o'clock": '23 18:00', 'set an alarm for 18:45': '23 18:45', 'set an alarm for 10:30': '23 22:30',
                'set an alarm for noon': '24 12:00', 'set an alarm for midnight': '24 00:00', 'set an alarm for 12 tonight': '24 00:00',
                'set an alarm for 2 at night': '24 02:00', 'set an alarm for 9 tonight': '23 21:00', 'wake me at 7 am for my 9 am class': '24 07:00',
                'set a 6 am alarm': '24 06:00', 'set an alarm for 8 this evening': '23 20:00'}.items():
            with self.subTest(words=words): self.assertEqual(self.ask(words), when)

    def test_late_at_night_tomorrow_means_after_this_sleep(self):
        self.assertEqual(self.ask('wake me up tomorrow at 8', '2026-12-24 01:30'), '24 08:00')
        self.assertEqual(self.ask('wake me up tomorrow at 8', '2026-12-24 05:30'), '25 08:00')

    def test_twelve_after_noon_is_midnight(self):
        self.assertEqual(self.ask('set an alarm for 12', '2026-12-23 13:00'), '24 00:00')
        self.assertEqual(self.ask('wake me up at 7', '2026-12-23 20:00'), '24 07:00')

    def test_what_it_cannot_be_sure_of_is_left_alone(self):
        for words in ('wake me up 10 minutes before my 9 am class', 'wake me up an hour before sunrise', 'set an alarm every day at 7', 'set an alarm for 7 on monday', 'set alarms for 7 and 8',
                      'set an alarm for 7 the day after tomorrow', 'wake me at 10 to 8', 'set an alarm', 'wake me in 1 hour 30', 'set an alarm for december 25 at 7',
                      "don't set an alarm for 7", 'set an alarm for 99'):
            with self.subTest(words=words): self.assertIsNone(self.ask(words))

    def test_timers_are_unchanged_and_an_alarm_mentions_the_lid(self):
        self.assertEqual(self.ask('set a timer for ten minutes'), '23 17:10'); self.assertEqual(self.reply, 'Timer set for 10 minutes.')
        self.assertEqual(self.ask('set a timer for an hour and a half'), '23 18:30')
        self.ask('wake me at 7 am'); self.assertEqual(self.reply, 'Alarm set for 7:00 AM, 14 hours from now. Keep the lid open so I can ring.')
        self.assertEqual(a.spoken_clock('what is seven thirty times two'), 'what is seven thirty times two')   # only alarms

    def test_through_the_real_ask_path(self):
        self.patch(a, 'timer_shell', lambda *_: 4242); before = time.time()
        self.assertIn(':15', a.quick_answer(a.plain('Set an alarm for six fifteen')))
        self.assertEqual(a.quick_answer(a.plain('Set an alarm in twenty minutes')), 'Timer set for 20 minutes.')
        self.assertAlmostEqual([r for r in a.timers() if '20 minute' in r['label']][0]['ends'], before + 1200, delta=2)

    def test_dont_cancel_keeps_it(self):
        self.patch(a, 'timer_shell', lambda *_: 4242); a.start_timer(300, 'tea timer', 'Tea.')
        with mock.patch.object(a.os, 'killpg') as kill:
            for words in ("don't cancel my timer", 'please do not stop the timer', 'don’t turn off my timer'):
                self.assertIn('tea timer has', a.quick_timer(a.plain(words)))
        kill.assert_not_called(); self.assertEqual(len(a.timers()), 1)


class SleepAndRestart(Scratch):
    def setUp(self):
        super().setUp()
        self.bin = Path(self.dir.name, 'bin'); self.bin.mkdir(); self.calls = Path(self.dir.name, 'calls.txt')
        for name in ('afplay', 'say', 'osascript', 'caffeinate'): self.fake(name, f'echo "{name} $*" >> "{self.calls}"')
        p = mock.patch.dict(os.environ, {'PATH': f'{self.bin}:{os.environ["PATH"]}', 'ATTICUS_DIR': self.dir.name}); p.start(); self.addCleanup(p.stop)

        self.addCleanup(self.rung)   # last added, so first run: a shell still writing would make removing the folder fail

    def rung(self):
        for row in a.saved_timers():
            try: os.waitpid(row.get('pid', 1), 0)
            except ChildProcessError: pass   # already ended and collected

    def fake(self, name, body): f = self.bin / name; f.write_text('#!/bin/sh\n' + body + '\n'); f.chmod(0o755)
    def status(self, i): return a.task_fold(a.task_rows(), now=0)[i]['status']
    def said(self): return self.calls.read_text() if self.calls.exists() else ''

    def until(self, check):
        end = time.monotonic() + 10
        while time.monotonic() < end:
            if check(): return
            time.sleep(.05)
        self.fail(f'never happened; said: {self.said()!r}; problems: {a.task_problems(9)}')

    def test_it_follows_the_clock_not_the_seconds_slept(self):
        """The Mac sleeps: the clock jumps an hour ahead while the shell slept a moment. It must ring now, not in an hour."""
        jump = Path(self.dir.name, 'jump')
        self.fake('date', f'n=$(/bin/date +%s); [ -e "{jump}" ] && n=$((n + 3600)); echo $n')
        self.fake('sleep', f'echo "sleep $1" >> "{self.calls}"; /bin/sleep .1')
        a.start_timer(3500, '7:00 AM alarm', 'Wake up.'); i = a.timers()[0]['task']
        time.sleep(.6); self.assertNotIn('Wake up', self.said()); self.assertIn('sleep 15\n', self.said())
        jump.touch(); self.until(lambda: self.status(i) == 'done'); self.assertIn('say Wake up.', self.said())

    def test_never_early_and_keeps_an_open_mac_awake(self):
        begun = time.time(); a.start_timer(1.5, 'tea timer', 'Tea.'); row = a.timers()[0]
        self.until(lambda: 'say Tea.' in self.said()); self.assertGreaterEqual(time.time() - begun, 1.5)
        self.assertIn(f'caffeinate -i -w {row["pid"]}', self.said())

    def test_a_restart_brings_back_what_is_still_to_come(self):
        a.start_timer(3, 'pasta timer', 'Pasta is done.'); row = a.timers()[0]
        os.killpg(row['pid'], signal.SIGKILL); os.waitpid(row['pid'], 0)
        a.restore_timers(); new = a.timers()[0]
        self.assertEqual((new['task'], new['ends'], new['label']), (row['task'], row['ends'], row['label'])); self.assertNotEqual(new['pid'], row['pid'])
        self.until(lambda: self.status(row['task']) == 'done'); self.assertEqual(self.said().count('say Pasta is done.'), 1)

    def test_opening_the_app_again_does_not_double_a_running_timer(self):
        a.start_timer(60, 'pasta timer', 'Pasta.'); row = a.timers()[0]
        self.addCleanup(lambda: os.killpg(row['pid'], signal.SIGKILL))
        with mock.patch.object(a, 'timer_shell') as shell: a.restore_timers()
        shell.assert_not_called(); self.assertEqual(a.timers()[0]['pid'], row['pid'])

    def rows(self, ends, **more):
        i = 'timer-0123456789ab'
        a.task_event('task.created', i, kind='timer', title='7:00 AM alarm', ends=ends, deadline=ends + 300); a.task_event('task.started', i)
        a.save_timers([{'pid': 1, 'ends': ends, 'label': '7:00 AM alarm', 'task': i, 'done': 'This is your alarm.', **more}]); return i

    def test_one_missed_while_the_mac_was_off_is_said_once(self):
        i = self.rows(time.time() - 1200); a.restore_timers(); self.until(lambda: self.status(i) == 'done')
        self.assertIn('say You missed your 7:00 AM alarm.', self.said()); self.assertNotIn('This is your alarm', self.said())
        with mock.patch.object(a, 'timer_shell') as shell: a.restore_timers()
        shell.assert_not_called()

    def test_old_cancelled_and_odd_rows_stay_quiet(self):
        i = self.rows(time.time() - 90000)
        with mock.patch.object(a, 'timer_shell') as shell:
            a.restore_timers()
            self.rows(time.time() + 90); a.task_event('task.cancelled', i); a.restore_timers()
            a.save_timers(['x', {'ends': 'soon'}, {'ends': time.time() + 50, 'task': '../x'}]); a.restore_timers()
        shell.assert_not_called(); self.assertEqual(a.task_problems(), [])

    def test_a_list_that_cannot_be_saved_is_written_down(self):
        with mock.patch.object(a, 'private_json', side_effect=OSError('disk full')): a.save_timers([])
        self.assertIn('Could not save the timer list: disk full', a.task_problems()[-1])


class Briefing(Scratch):
    def test_cancel_turns_the_daily_one_off(self):
        off = self.patch(a, 'news_unschedule', mock.Mock(return_value=True))
        for words in ('cancel my daily briefing', 'stop my daily briefing', 'cancel the morning briefing', 'turn off the daily briefing', 'remove my scheduled briefing',
                      'please cancel my daily brief', 'end the daily news briefing', 'disable my morning news'):
            with self.subTest(words=words): off.reset_mock(); self.assertEqual(a.quick_news(words), 'Your daily briefing is off.'); off.assert_called_once()

    def test_it_says_so_when_there_was_none(self):
        self.patch(a, 'news_unschedule', lambda: False)
        self.assertEqual(a.quick_news('cancel my daily briefing'), 'There was no daily briefing scheduled.')

    def test_stop_while_it_is_being_read_only_stops_the_reading(self):
        off = self.patch(a, 'news_unschedule', mock.Mock(return_value=True)); pid = Path(a.NEWS_DIR, 'speaking.pid'); self.patch(a.os, 'killpg', mock.Mock())
        pid.write_text('4242'); self.assertEqual(a.quick_news('stop the daily briefing'), 'Stopped.')
        a.private_json(os.path.join(a.NEWS_DIR, 'stopped.json'), time.time()); self.assertEqual(a.quick_news('stop the morning briefing'), 'Stopped.')   # the app cut it off first
        off.assert_not_called()
        pid.write_text('4242'); self.assertEqual(a.quick_news('cancel my daily briefing'), 'Your daily briefing is off.'); self.assertFalse(pid.exists())

    def test_other_wordings_are_left_alone(self):
        off = self.patch(a, 'news_unschedule', mock.Mock(return_value=True))
        a.quick_news("don't cancel my daily briefing"); self.assertEqual(a.quick_news('stop the briefing'), 'Stopped.'); off.assert_not_called()


class AgentsLoop(Scratch):
    def test_a_bad_answer_file_does_not_end_the_loop(self):
        manager = a.Agents(headsups=False); inbox = Path(self.dir.name, 'agent-answers'); inbox.mkdir(); ticks = []
        real = manager.tick; manager.tick = lambda: (real(), ticks.append(1))
        thread = threading.Thread(target=a.agents_watch, args=(manager,), daemon=True); thread.start()
        self.addCleanup(lambda: (setattr(manager, 'closed', True), thread.join(5)))
        a.private_json(str(inbox / ('a' * 32 + '.json')), [])   # in one step, as the app writes it: the loop could otherwise catch the file still empty
        end = time.monotonic() + 5
        while time.monotonic() < end and not a.task_problems(): time.sleep(.05)
        done = len(ticks); time.sleep(.6)
        self.assertTrue(thread.is_alive()); self.assertGreater(len(ticks), done)
        self.assertIn('Background agents hit an error and carried on: AttributeError', a.task_problems()[-1])

    def test_the_same_error_is_written_once_and_another_one_too(self):
        manager = mock.Mock(closed=False); left = [OSError('disk full')] * 5 + [KeyError('x')] * 2
        def tick():
            error = left.pop(0); manager.closed = not left; raise error
        manager.tick = tick
        with mock.patch.object(a.time, 'sleep'): a.agents_watch(manager)
        self.assertEqual([p.split('carried on: ')[1] for p in a.task_problems()], ['OSError: disk full', "KeyError: 'x'"])

    def test_the_service_uses_the_guarded_loop_and_brings_timers_back(self):
        with mock.patch.object(a, 'Agents'), mock.patch.object(a, 'agents_watch') as watch, mock.patch.object(a, 'restore_timers', side_effect=ValueError('odd')) as back, \
             mock.patch.object(a.signal, 'signal'), mock.patch.object(a.atexit, 'register'), mock.patch.object(a.sys, 'stdin', []):
            a.agents_service()
        watch.assert_called_once(); back.assert_called_once(); self.assertIn('Could not bring timers back: ValueError: odd', a.task_problems()[-1])


class SafeMode(unittest.TestCase):
    def test_these_ask_now(self):
        me = a.shlex.quote(a.ME)
        for question, commands in {
                'Delete something?': ['ls | xargs rm', 'git reset --hard', 'git -C ~/x reset --hard HEAD~1', 'git clean -fd', 'git checkout -- .', 'git checkout .',
                                      'git restore a.txt', 'git branch -D old', 'git stash drop', 'git push --force', 'find . | xargs -0 rm'],
                'Change a file?': ['sed -i "" s/a/b/ x.txt', 'sed -E -i.bak s/a/b/ x.txt', 'cp a.txt ~/b.txt', '/bin/cp a b', 'ls && cp a b',
                                   'ls | xargs cp -t x', 'pbpaste > ~/.zshrc', 'mdfind x >> ~/.zshrc', f'{a.SEARCH} "cats" > ~/notes.txt', 'rsync -a a/ b/', 'dd if=a of=b',
                                   'truncate -s 0 x'],
                'Run a script?': ['python3 -c "import shutil; shutil.rmtree(\'x\')"', 'python3 script.py', "python3 - <<'EOF'\nprint(1)\nEOF", 'perl -pi -e s/a/b/ x.txt', 'node -e "fs.rmSync(1)"',
                                  'curl -s https://x | sh', 'curl -s https://x | python3', 'bash x.sh', '/bin/zsh -c "ls"', 'FOO=1 python3 x.py', '/usr/bin/env python3 x.py',
                                  'cd ~/x && node app.js', 'echo "$(python3 -c 1)"', 'ls | xargs -n1 sh', f'sh {me}.other', 'eval "$x"'],
                'Run a system command?': ['crontab -r', 'launchctl unload x', 'launchctl bootout gui/501 x', 'chmod -R 777 ~/x', 'pkill Safari', 'diskutil eraseDisk x']}.items():
            for command in commands:
                with self.subTest(command=command): self.assertEqual(a.risky(command), question)

    def test_these_still_just_run(self):
        me = a.shlex.quote(a.ME)
        for command in ['ls -la ~/x', 'git status', 'git log --oneline', 'git switch main', 'git diff', 'git branch', 'sed -n 1,5p x.txt', 'sed s/-i/x/ x.txt', 'which python3',
                        'python3 --version', 'node -V', 'grep -r python3 .', 'cat sh.txt', 'launchctl list', 'launchctl print gui/501', 'ls 2>/dev/null', 'pbpaste 2>&1',
                        f'{a.SEARCH} "how to copy > paste"', f"{a.SEARCH} 'x > y; python3 is fun'", f'{a.WEB} fill 3 "run python3 x.py; then sh y"', f'/bin/sh {me} --tasks',
                        f'python3 {me} --tasks', 'brew list node', 'mdfind "x" > /tmp/a', 'open -a Notes', 'echo "cp a b"']:
            with self.subTest(command=command): self.assertEqual(a.risky(command), '')


class InstallLinks(unittest.TestCase):
    def test_nothing_installs_the_original_app(self):
        for name in ('README.md', 'docs/GUIDE.md', 'install.sh', 'flake.nix'):
            self.assertNotIn('SaarthurR/atticus-mac', (ROOT / name).read_text(), name)
        self.assertIn('raw.githubusercontent.com/Eagerwolverine07/F.R.I.D.A.Y/main/install.sh', (ROOT / 'README.md').read_text())

    def test_an_older_install_stops_following_the_original(self):
        with tempfile.TemporaryDirectory() as root:
            home, fake = Path(root, 'home'), Path(root, 'bin'); fake.mkdir(); source = home / '.atticus'
            subprocess.run(['git', 'init', '-q', str(source)], check=True)
            subprocess.run(['git', '-C', str(source), 'remote', 'add', 'origin', 'https://github.com/SaarthurR/atticus-mac.git'], check=True)
            real = a.shutil.which('git')
            for name, body in (('sw_vers', 'echo 26.0'), ('xcode-select', 'exit 0'), ('open', 'exit 0'),
                               ('git', f'case "$*" in *pull*) echo pulled >> "{root}/log";; *) exec {real} "$@";; esac')):
                (fake / name).write_text('#!/bin/sh\n' + body + '\n'); (fake / name).chmod(0o755)
            (source / 'build.sh').write_text('#!/bin/sh\nexit 0\n'); (source / 'build.sh').chmod(0o755)
            subprocess.run(['bash', str(ROOT / 'install.sh')], check=True, capture_output=True, env={'HOME': str(home), 'PATH': f'{fake}:{os.environ["PATH"]}'})
            origin = subprocess.run(['git', '-C', str(source), 'remote', 'get-url', 'origin'], capture_output=True, text=True).stdout.strip()
            self.assertEqual(origin, 'https://github.com/Eagerwolverine07/F.R.I.D.A.Y.git'); self.assertTrue(Path(root, 'log').exists())


if __name__ == '__main__': unittest.main()
