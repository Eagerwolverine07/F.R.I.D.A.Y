"""Before she says "done": code reads the change back, and a big job's answer is held against the request."""
import io, json, os, subprocess, sys, unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import atticus
from tests import scratch_dir, test_agents as agents, test_brain as brain   # modules, not the classes: importing a class would run its tests here too


def at(text): return datetime.fromisoformat(text + '-05:00')


class Words(unittest.TestCase):
    """now is Wednesday 23 December 2026, 2 PM."""
    def doubt(self, words, start, end=None, now='2026-12-23T14:00', title=''): return atticus.calendar_doubt(words, at(start), at(end or start), at(now), title)

    def test_right_ones_are_left_alone(self):
        for words, start in (('lunch with Sam tomorrow at noon', '2026-12-24T12:00'), ('call at half past four', '2026-12-23T16:30'), ('quarter to five meeting', '2026-12-23T16:45'),
                ('coffee at quarter past nine tomorrow', '2026-12-24T09:15'), ('gym at seven tomorrow', '2026-12-24T07:00'), ('meeting from nine thirty to eleven Monday', '2026-12-28T09:30'),
                ('dentist on the 5th at 3', '2027-01-05T15:00'), ('dentist January 5 at 9', '2027-01-05T09:00'), ('train for 1045 on 28th December', '2026-12-28T10:45'),
                ('choir from 520 tomorrow evening', '2026-12-24T17:20'), ('team sync 3 to 4 tomorrow', '2026-12-24T15:00'), ('day after tomorrow at 10', '2026-12-25T10:00'),
                ('dinner tonight at eight', '2026-12-23T20:00'), ('haircut 6 p.m. today, no wait, 640 p.m.', '2026-12-23T18:40'), ('dinner tomorrow at 7 AM, I mean p.m.', '2026-12-24T19:00'),
                ('add a 30 minute call at 3 with 2 people', '2026-12-23T15:00'), ('midnight call today', '2026-12-23T00:00'),
                # the words alone do not give the day or time, so nothing is claimed
                ('remind me 10 minutes before my 3 PM call', '2026-12-23T14:50'), ('push my 3 pm by an hour later', '2026-12-23T16:00'), ('remind me in 20 minutes to be there by 5', '2026-12-23T14:20'),
                ('the day before Friday at 9', '2026-12-24T09:00'), ('add the one on my screen', '2027-02-01T10:00'), ('call him for one thing tomorrow', '2026-12-24T18:00'),
                ('call Friday at 2 pm pacific', '2026-12-25T17:00'), ('add this for 2027', '2027-01-05T10:00'), ('invite Sam to one more call', '2026-12-28T10:00'), ('block two hours tomorrow', '2026-12-24T10:00')):
            self.assertEqual(self.doubt(words, start), '', words)
        self.assertEqual(self.doubt('be done by 6 tomorrow', '2026-12-24T16:15', '2026-12-24T18:00'), '')
        self.assertEqual(self.doubt('send the photos from Friday tomorrow', '2026-12-24T09:00'), '')
        self.assertEqual(self.doubt('send the photos from Friday', '2026-12-28T09:00', title='Friday photos'), '')

    def test_wrong_ones_are_not(self):
        for words, start, why in (('lunch tomorrow at noon', '2026-12-25T12:00', 'day'), ('call at half past four', '2026-12-23T16:00', 'time'), ('gym at seven tomorrow', '2026-12-24T08:00', 'time'),
                ('dentist on the 5th at 3', '2027-01-06T15:00', 'day'), ('dentist January 5 at 9', '2027-02-05T09:00', 'day'), ('call Mom Sunday', '2026-12-28T15:00', 'day'),
                ('call at 4 pm today', '2026-12-23T04:00', 'time'), ('day after tomorrow at 10', '2026-12-24T10:00', 'day'), ('dinner tonight at eight', '2026-12-24T20:00', 'day'),
                ('train at 1045 on 28th December', '2026-12-28T11:45', 'time'), ('quarter to five meeting', '2026-12-23T17:15', 'time'), ('meeting at nine thirty', '2026-12-23T09:00', 'time'),
                ('coffee at quarter past nine', '2026-12-23T09:45', 'time'), ('lunch at noon', '2026-12-23T00:00', 'time'), ('add it today', '2026-12-24T12:00', 'day')):
            self.assertIn(f'not the {why} in their words', self.doubt(words, start), words)

    def test_tomorrow_said_deep_in_the_night_is_asked(self):
        for start in ('2027-01-15T14:00', '2027-01-16T14:00'):
            self.assertIn('Friday, January 15 or Saturday, January 16. Ask', self.doubt('pay the rent tomorrow', start, now='2027-01-15T02:40'))
        self.assertEqual(self.doubt('pay the rent tomorrow, Friday', '2027-01-15T14:00', now='2027-01-15T02:40'), '')
        self.assertEqual(self.doubt('pay the rent tomorrow', '2027-01-16T14:00', now='2027-01-15T05:00'), '')


class Calendar(unittest.TestCase):
    def setUp(self):
        self.root = scratch_dir(self); ask = self.root / 'ask'; ask.mkdir()
        self.ask = str(ask)
        for p in (patch.dict(os.environ, {'ATTICUS_ASK': self.ask}, clear=True), patch.object(atticus, 'DIR', str(self.root)), patch.object(atticus.time, 'sleep'),
                  patch.object(atticus, 'calendar_backend', side_effect=self.backend), patch.object(atticus, 'ask_user', return_value='y')): p.start(); self.addCleanup(p.stop)
        self.store, self.calls, self.break_, self.looks = [], [], None, 0
        self.row = {'id': 'one', 'title': 'Dentist', 'start': '2026-10-19T15:00:00.000-07:00', 'end': '2026-10-19T16:00:00.000-07:00', 'calendar': 'Home', 'writable': True}

    def backend(self, data, timeout=20):
        self.calls.append(data['action'])
        if timeout == atticus.CHECK_SECS:
            self.looks += 1
            if self.break_ == 'late' and self.looks == 1: return {'events': []}
            if self.break_ == 'check slow': raise subprocess.TimeoutExpired('x', timeout)
        if data['action'] == 'list': return {'events': self.store}
        if self.break_ == 'nothing saved': return {'event': {**self.row, **{k: data[k] for k in ('title', 'start', 'end') if k in data}}}
        if self.break_ == 'refused': return {'error': 'That calendar is read-only.'}
        if data['action'] == 'delete': self.store = []; return {'deleted': data['event']}
        new = {**self.row, **{k: data[k] for k in ('title', 'start', 'end') if k in data}}
        self.store = [{**new, 'id': 'synced', **(self.break_ if isinstance(self.break_, dict) else {})}]
        if self.break_ == 'write slow': raise subprocess.TimeoutExpired('x', timeout)
        return {'event': new}

    def add(self, **more): return atticus.calendar_tool([json.dumps({'action': 'add', 'title': 'Dentist', 'start': '2026-10-19T15:00:00-07:00', 'end': '2026-10-19T16:00:00-07:00', **more})])
    def change(self, action, **more):
        self.store = [self.row]
        return atticus.calendar_tool([json.dumps({'action': action, 'from': '2026-10-19T00:00:00-07:00', 'to': '2026-10-20T00:00:00-07:00', **more})])
    def said(self, reply='Added.', worked=True):
        with patch.object(atticus.run, 'observed', [], create=True): return atticus.check_results(reply, worked)

    def test_confirmed(self):
        self.assertIn('Checked:', self.add()); self.assertEqual(self.calls, ['add', 'list']); self.assertEqual(self.said(), ('Added.', True))
        self.assertIn('Checked:', self.change('move', start='2026-10-19T17:00:00-07:00')); self.assertIn('Checked:', self.change('delete')); self.assertEqual(self.said()[1], True)

    def test_every_way_it_can_be_wrong(self):
        for wrong in ('nothing saved', 'check slow', {'start': '2026-10-20T15:00:00.000-07:00'}, {'end': '2026-10-19T15:30:00.000-07:00'}, {'title': 'Dentist?'}):
            for do in (self.add, lambda: self.change('move', start='2026-10-19T17:00:00-07:00')):
                self.break_ = wrong; out = do()
                self.assertIn('CHECK FAILED', out, wrong); self.assertIn('Never repeat', out); self.assertNotIn('Checked:', out)
                self.assertEqual(self.said(), ('Added. I couldn\'t confirm "Dentist" on your calendar, so please check.', False), wrong)
        self.break_ = 'nothing saved'; self.assertIn('CHECK FAILED', self.change('delete'))

    def test_saved_at_another_time_than_asked(self):   # the calendar agrees with itself, not with the ask
        with patch.object(atticus, 'calendar_backend', side_effect=lambda data, timeout=20: {'event': dict(self.row, start='2026-10-19T14:00:00-07:00')} if data['action'] == 'add'
                          else {'events': [dict(self.row, start='2026-10-19T14:00:00-07:00')]}): self.assertIn('CHECK FAILED', self.add())

        self.break_ = {'start': '2026-10-19T16:30:00-07:00'}   # a move that landed at the wrong time, as its own answer admits
        with patch.object(atticus, 'calendar_backend', side_effect=lambda data, timeout=20: {'events': [self.row] if data['from'].startswith('2026-10-19T00') else [dict(self.row, start='2026-10-19T16:30:00-07:00')]} if data['action'] == 'list'
                          else {'event': dict(self.row, start='2026-10-19T16:30:00-07:00')}): self.assertIn('CHECK FAILED', self.change('move', start='2026-10-19T17:00:00-07:00'))

    def test_deleting_one_of_two_alike(self):
        self.store = [self.row, dict(self.row, id='two')]
        def backend(data, timeout=20):
            if data['action'] == 'delete': self.store = [e for e in self.store if e['id'] != data['event']['id']]; return {'deleted': True}
            return {'events': self.store}
        with patch.object(atticus, 'calendar_backend', side_effect=backend):
            self.assertIn('Checked:', atticus.calendar_tool([json.dumps({'action': 'delete', 'id': 'one', 'from': '2026-10-19T00:00:00-07:00', 'to': '2026-10-20T00:00:00-07:00'})]))

    def test_a_moment_late_and_a_slow_save(self):
        self.break_ = 'late'; self.assertIn('Checked:', self.add()); self.assertEqual(self.looks, 2)
        self.break_ = 'write slow'; self.calls.clear(); self.assertIn('Checked:', self.add()); self.assertEqual(self.calls, ['add', 'list'])   # once, not twice

    def test_a_refusal_is_not_checked(self):
        self.break_ = 'refused'; self.assertEqual(json.loads(self.add())['error'], 'That calendar is read-only.'); self.assertEqual(self.said(), ('Added.', False)); self.assertEqual(self.looks, 0)

    def test_the_last_look_counts(self):
        self.break_ = 'nothing saved'; self.add(); self.break_ = None; self.add(); self.assertEqual(self.said(), ('Added.', True))

    def test_wrong_day_never_reaches_the_calendar(self):
        atticus.save_request(self.ask, 'dentist on the 20th at 3')
        out = self.add(); self.assertIn('Nothing changed yet', out); self.assertIn('not the day', out); self.assertEqual(self.calls, [])
        self.assertIn('Checked:', self.add(sure='yes')); self.calls.clear()
        self.assertIn('Nothing changed yet', self.change('move', start='2026-10-21T15:00:00-07:00')); self.assertEqual(self.calls, [])
        self.assertIn('If it is right after all', self.add())
        with patch.object(atticus, 'calendar_doubt', return_value='Hm. Ask which one.'): out = self.add(); self.assertIn('Never pick for them', out); self.assertNotIn('right after all', out)
        with patch.dict(os.environ, {'ATTICUS_AGENT': '1'}): self.assertIn('Checked:', self.add())   # its request is the whole goal
        atticus.save_request(self.ask, 'follow up on Tuesday'); self.assertIn('Checked:', self.add(title='About Tuesday'))
        atticus.save_request(self.ask, 'dentist on the 19th at 3'); self.assertIn('Checked:', self.add())


class FilesAndReminders(unittest.TestCase):
    def setUp(self):
        self.home = scratch_dir(self); p = patch.dict(os.environ, {'HOME': str(self.home), 'ATTICUS_ASK': str(self.home)}); p.start(); self.addCleanup(p.stop)
        (self.home / 'list.csv').write_text('a'); (self.home / 'my plan.md').write_text(''); (self.home / 'Folder.app').mkdir()

    def test_files(self):
        self.assertEqual(atticus.lost_files('Saved it as ~/list.csv and opened ~/Folder.app.'), [])
        self.assertEqual(atticus.lost_files('Saved to ~/gone.csv.'), ['~/gone.csv']); self.assertEqual(atticus.lost_files('It is in "~/my plan.md".'), ['~/my plan.md'])   # there, but empty
        for line in ('I deleted ~/gone.csv.', "~/gone.csv doesn't exist.", 'Renamed ~/gone.csv to ~/list.csv.', 'See https://x.com/a/gone.csv'): self.assertEqual(atticus.lost_files(line), [], line)

    def results(self, observed, reply='Done.', worked=True, count='1', **more):
        with patch.object(atticus.run, 'observed', observed, create=True), patch.object(atticus, 'osa', return_value=count) as self.osa: return atticus.check_results(reply, worked, **more)

    def test_reminder(self):
        made = {'action': '''osascript -e 'tell application "Reminders" to make new reminder with properties {name:"Call Sam"}' ''', 'result': 'reminder id x-apple-reminder://AB-12 of application "Reminders"', 'error': False}
        self.assertEqual(self.results([made]), ('Done.', True)); self.assertIn('id is "x-apple-reminder://AB-12"', self.osa.call_args.args[0]); self.assertEqual(self.osa.call_args.kwargs['timeout'], atticus.CHECK_SECS)
        self.assertEqual(self.results([{**made, 'result': ''}]), ('Done.', True)); self.assertIn('name is "Call Sam"', self.osa.call_args.args[0])
        for count in ('0', ''): self.assertEqual(self.results([made], count=count), ('Done. I couldn\'t confirm the reminder "Call Sam", so please check.', False))
        self.assertEqual(self.results([{**made, 'error': True}]), ('Done.', False)); self.osa.assert_not_called()

    def test_nothing_changed_nothing_checked(self):
        self.assertEqual(self.results([{'action': 'date', 'result': 'x', 'error': False}]), ('Done.', False)); self.osa.assert_not_called()
        self.assertEqual(self.results([], 'It is in ~/gone.csv.', worked=False), ('It is in ~/gone.csv.', False))
        self.assertEqual(self.results([], 'Saved to ~/gone.csv.'), ("Saved to ~/gone.csv. I couldn't confirm the file ~/gone.csv, so please check.", False))


class BigJobs(unittest.TestCase):
    prepare, until = (getattr(agents.AgentTests, name) for name in ('prepare', 'until'))

    def setUp(self):
        says = agents.WORKER.replace("  if text.startswith('WAIT'): continue\n", "  if 'BIG ' in text or 'leaves out' in text:\n   print(json.dumps({'type':'result','is_error':False,'total_cost_usd':.001,"
                                     "'result':'Box pays more. [agent-result {\"outcome\":\"'+('failed' if 'BIG failed' in text else 'done')+'\",\"summary\":\"Box it is.\"}]'}),flush=True);continue\n  if text.startswith('WAIT'): continue\n")
        self.assertNotEqual(says, agents.WORKER)
        with patch.object(agents, 'WORKER', says): agents.AgentTests.setUp(self)
        self.sent, send = [], self.manager.send
        self.manager.send = lambda row, text: (self.sent.append(text), send(row, text))

    def job(self, found, brief='BIG job', start={}, big=True, **more):
        self.asked = []
        def missing(request, answer): self.asked.append((request, answer)); return found.pop(0)
        with patch.object(atticus, 'big_missing', missing):
            row = self.prepare(brief, request='pay and training at Box', big=big, **more); self.manager.start(row['id'], **start); self.until(lambda: row['status'] not in ('queued', 'running'))
        return row

    def test_whole_answer_goes_straight_out(self):
        row = self.job([[]]); self.assertEqual((row['status'], row['summary'], row['result']), ('done', 'Box it is.', 'Box pays more.'))
        self.assertEqual(self.asked[0][0], 'pay and training at Box'); self.assertIn('Box pays more.', self.asked[0][1]); self.assertIn('Summary: Box it is.', self.asked[0][1]); self.assertNotIn('[agent-result', self.asked[0][1])

    def test_a_gap_goes_back_once(self):
        row = self.job([['the training'], []]); self.assertEqual((row['status'], len(self.asked), len(self.sent)), ('done', 2, 2)); self.assertNotIn('Still missing', row['result'])
        self.assertIn('["the training"]', self.sent[1]); self.assertIn('never repeat a change', self.sent[1])

    def test_a_gap_that_stays_is_named_first(self):
        row = self.job([['the training'], ['the training']]); self.assertEqual(len(self.asked), 2)
        self.assertEqual(row['summary'], 'Still missing: the training. Box it is.'); self.assertTrue(row['result'].endswith('Still missing: the training.')); self.assertIn('Still missing: the training.', atticus.announce_line(row))

    def test_a_check_that_did_not_work_is_said(self):
        self.assertTrue(self.job([None])['summary'].startswith("I couldn't check this against everything you asked."))

    def test_not_checked(self):
        self.assertEqual(self.job([], 'BIG failed')['status'], 'failed'); self.assertEqual(self.asked, [])
        self.assertEqual((self.job([], big=False)['status'], self.asked), ('done', []))
        row = self.job([], start={'text': 'BIG job', 'evidence': 'and the bonus'}); self.assertEqual((row['status'], self.asked), ('done', []))   # words added later: not the whole request

    def test_stopped_while_checking(self):
        import threading
        go, out = threading.Event(), threading.Event()
        def missing(*_): out.set(); go.wait(3); return []
        with patch.object(atticus, 'big_missing', missing):
            row = self.prepare('BIG job', big=True); self.manager.start(row['id']); self.assertTrue(out.wait(3))
            self.manager.command({'action': 'stop', 'id': row['id']}); was = row['status']; go.set(); atticus.time.sleep(.1)
        self.assertEqual(row['status'], was); self.assertNotEqual(was, 'running'); self.assertNotIn('Still missing', str(row.get('summary')))

    def test_a_file_that_is_not_there(self):
        row = self.prepare(); self.manager.start(row['id'])
        self.manager.finish(row, 'done', 'Saved to ~/no-such-folder/x.csv. [agent-result {"outcome":"done","summary":"The list is ready."}]')
        self.assertEqual(row['summary'], "I couldn't find the file ~/no-such-folder/x.csv. The list is ready.")


class Asking(unittest.TestCase):
    def missing(self, *lines, **more):
        p = MagicMock(); p.communicate.return_value = ('\n'.join(line if isinstance(line, str) else json.dumps(line) for line in lines), ''); p.communicate.side_effect = more.get('error')
        with patch.object(atticus, 'meeting_process', return_value=p), patch.object(atticus, 'stop_claude') as stop:
            found = atticus.big_missing('ask', 'answer'); stop.assert_called_once_with(p); return found

    def test_reading_the_verdict(self):
        said = lambda *there: {'type': 'result', 'result': 'Here: ' + json.dumps({'points': [{'asked': f'part {i}', 'where': '', 'there': t} for i, t in enumerate(there)]})}
        self.assertEqual(self.missing('noise', '3', said('yes', 'told')), []); self.assertEqual(self.missing(said('yes', 'no', 'told', 'no')), ['part 1', 'part 3'])
        for bad in ({'type': 'result', 'result': 'sorry'}, {'type': 'result', 'result': '{"points":[]}'}, {**said('yes'), 'is_error': True}, {'type': 'x'}): self.assertIsNone(self.missing(bad), bad)
        self.assertIsNone(self.missing(error=subprocess.TimeoutExpired('claude', 1)))


class WholeAsk(unittest.TestCase):
    def ask(self, checks, reply='Moved.', ok=True):
        """The real main(), with a calendar change that was, or was not, confirmed."""
        def run(prompt, *a, **k):
            run.ok, run.work, run.ran, run.cmds, run.why, run.handoff, run.handoffs, run.observed = ok, True, ['x --calendar y'], ['x --calendar y'], '', None, [], []
            with patch.dict(os.environ, {'ATTICUS_ASK': str(self.dir)}): [atticus.check_note(*c) for c in checks]
            return reply, 0, []
        real = atticus.check_results
        def results(*a):
            with patch.dict(os.environ, {'ATTICUS_ASK': str(self.dir)}): return real(*a)
        out, _, _ = brain.WholeAsk.ask(self, {'card': brain.card(), 'why': ''}, 'move my dentist', run=run, check_results=results, report=MagicMock())
        rows = [json.loads(l) for l in (self.dir / 'log.jsonl').read_text().splitlines()]
        return [l for l in out.splitlines() if l[:1] in '✓!' and l], {k: v for row in rows for k, v in row.items()}

    def test_the_answer_and_the_log_agree(self):
        for checks, said, outcome in (([(True, 'x')], '✓ Moved.', 'done'), ([(False, '"Dentist" on your calendar')], '✓ Moved. I couldn\'t confirm "Dentist" on your calendar, so please check.', 'unverified'), ([], '✓ Moved.', 'unverified')):
            out, row = self.ask(checks); self.assertEqual((out, row['outcome'], row['reply']), ([said], outcome, said[2:]))
            self.assertEqual(self.fakes['remember_turn'].call_args.args[1], said[2:])

    def test_a_failure_keeps_its_own_words(self):
        out, row = self.ask([(False, 'x')], "I couldn't move it."); self.assertNotIn('please check', out[0]); self.assertNotEqual(row['outcome'], 'done')


if __name__ == '__main__': unittest.main()
