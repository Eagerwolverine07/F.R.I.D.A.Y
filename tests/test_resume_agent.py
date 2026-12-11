"""The resume agent: "tailor my resume for this role" on a job page makes a tailored .tex by her own rules, in the background.

Scratch folders, a fake browser and a fake worker only: no real page, no AI, no Mac. What must never happen silently: a
missing setup, an unreadable page, an agent that "finishes" without a usable file, or an earlier resume being overwritten."""
import json, os, re, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch

import atticus
from tests import test_agents as fixture   # the module, not the class: importing the class would run all its tests here too

BASE = '\\documentclass{article}\n\\begin{document}\nAmber Sahu. Sales.\n\\end{document}\n'
JD = 'Account Executive at Acme. You will own a quota, run discovery calls and close new business. ' * 10


class Folders(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        home = Path(self.tmp.name, 'Resumes'); self.rules = home / 'My rules'; self.jobs = Path(self.tmp.name, 'jobs')
        p = patch.multiple(atticus, RESUME_HOME=str(home), RESUME_RULES=str(self.rules), RESUME_JOBS=str(self.jobs), DIR=self.tmp.name)
        p.start(); self.addCleanup(p.stop)
        self.home = home

    def set_up_rules(self, *extra):
        self.rules.mkdir(parents=True, exist_ok=True)
        (self.rules / 'base resume.tex').write_text(BASE); (self.rules / 'rules.md').write_text('Lead with quota attainment.')
        for name in extra: (self.rules / name).write_text('x')


class TheAsk(unittest.TestCase):
    def test_her_words_start_it(self):
        for said in ('tailor my resume for this role', 'friday tailor my resume', 'customize my CV for this job',
                     'can you tailor the resume to this posting', 'rewrite my résumé for this'):
            self.assertTrue(atticus.RESUME_ASK.search(said), said)

    def test_other_resume_talk_does_not(self):
        for said in ("what's on my resume", 'send my resume to Dana', 'open my resume', 'tailor this email'):
            self.assertFalse(atticus.RESUME_ASK.search(said), said)

    def test_it_is_checked_before_the_ai(self):
        order = re.search(r'for answer in \(([^)]*)\)', Path(atticus.__file__).read_text())[1]
        self.assertIn('quick_resume', order)


class Setup(Folders):
    def test_nothing_set_up_says_what_and_where_and_makes_the_folder(self):
        base, _, _, problem = atticus.resume_inputs()
        self.assertIsNone(base)
        self.assertIn('your rules and your base resume as a .tex file', problem); self.assertIn('My rules', problem)
        with patch.object(atticus, 'routine_queue') as queue:
            self.assertEqual(atticus.quick_resume('tailor my resume for this role'), problem)
        self.assertTrue(self.rules.is_dir()); queue.assert_not_called()

    def test_only_the_missing_piece_is_named(self):
        self.rules.mkdir(parents=True); (self.rules / 'rules.md').write_text('r')
        self.assertIn('Put your base resume as a .tex file in', atticus.resume_inputs()[3])

    def test_a_resume_without_rules_is_not_enough(self):
        self.rules.mkdir(parents=True); (self.rules / 'base.tex').write_text(BASE)
        base, _, _, problem = atticus.resume_inputs()
        self.assertIsNone(base); self.assertIn('Put your rules in', problem)

    def test_two_tex_files_need_a_base_in_the_name(self):
        self.set_up_rules('old version.tex')
        self.assertEqual(atticus.resume_inputs()[0], 'base resume.tex')
        (self.rules / 'base resume.tex').rename(self.rules / 'mine.tex')
        self.assertIn('Keep only your base resume there', atticus.resume_inputs()[3])

    def test_examples_and_rules_are_all_handed_over(self):
        self.set_up_rules('example AE resume.pdf', 'notes.txt', '.DS_Store')
        base, rules, others, problem = atticus.resume_inputs()
        self.assertEqual((base, problem), ('base resume.tex', ''))
        self.assertEqual(sorted(rules), ['example AE resume.pdf', 'notes.txt', 'rules.md'])
        self.assertNotIn('.DS_Store', others)


class ReadingThePage(Folders):
    def ask(self, title='Account Executive | Acme Careers', url='https://jobs.acme.example/ae', text=JD):
        with patch.dict(os.environ, {'ATTICUS_FRONT': 'Google Chrome'}), patch.object(atticus, 'browser_tab', return_value=(title, url)), \
             patch.object(atticus, 'page_text', return_value=text), patch.object(atticus, 'routine_wake') as wake:
            reply = atticus.quick_resume('tailor my resume for this role')
        return reply, wake

    def test_a_job_page_queues_one_job_and_answers_at_once(self):
        self.set_up_rules()
        reply, wake = self.ask()
        self.assertEqual(reply, "On it, boss. Tailoring your resume for Account Executive. I'll tell you when it's done.")
        queued = [json.loads(l)['id'] for l in Path(self.tmp.name, 'routine-queue.jsonl').read_text().splitlines()]
        self.assertEqual(len(queued), 1); self.assertRegex(queued[0], r'^resume-[a-f0-9]{12}$'); wake.assert_called_once()
        job = json.loads((self.jobs / (queued[0] + '.json')).read_text())
        self.assertEqual((job['title'], job['url'], job['text']), ('Account Executive | Acme Careers', 'https://jobs.acme.example/ae', JD))
        self.assertEqual(oct(os.stat(self.jobs / (queued[0] + '.json')).st_mode & 0o777), '0o600')

    def test_not_a_browser_says_so(self):
        self.set_up_rules()
        reply, wake = self.ask(title='', url='')
        self.assertEqual(reply, 'Open the job posting in your browser first, then ask me again.'); wake.assert_not_called()

    def test_a_sign_in_wall_is_not_sent_as_a_job(self):
        self.set_up_rules()
        reply, wake = self.ask(text='Sign in to see this job')
        self.assertIn("couldn't read a job description", reply); wake.assert_not_called()
        self.assertFalse(self.jobs.exists() and any(self.jobs.iterdir()))

    def test_a_long_page_is_read_to_the_end(self):
        pages = {0: 'A' * 8000 + '\n[Read 0-8000 of 9000 chars; 1000 cached chars remain; x --offset 8000]',
                 8000: 'B' * 1000 + '\n[Read 8000-9000 of 9000 chars; end]'}
        with patch.object(atticus, 'window_text', side_effect=lambda app, offset=0: pages[offset]):
            text = atticus.page_text('Safari')
        self.assertEqual(text, 'A' * 8000 + 'B' * 1000)

    def test_an_unreadable_window_gives_no_text(self):
        with patch.object(atticus, 'window_text', return_value='No readable text in Safari windows (any screen, covered or not).'):
            self.assertEqual(atticus.page_text('Safari'), '')


class TheAgent(Folders):
    def setUp(self):
        fixture.AgentTests.setUp(self)   # its own scratch DIR; ours below wins for the resume folders
        Folders.setUp(self)
        self.set_up_rules('example.pdf')

    until, prepare = fixture.AgentTests.until, fixture.AgentTests.prepare

    def queue(self, title='Account Executive | Acme Careers'):
        identifier = 'resume-' + 'a1' * 6
        self.jobs.mkdir(parents=True, exist_ok=True)
        atticus.private_json(str(self.jobs / (identifier + '.json')), {'title': title, 'url': 'https://jobs.acme.example/ae', 'text': JD, 'at': 1})
        self.manager.command({'action': 'routine', 'id': identifier})
        return identifier

    def row(self):
        rows = [r for r in self.manager.rows.values() if r.get('title', '').startswith('Resume:')]
        self.assertEqual(len(rows), 1); return rows[0]

    def test_the_agent_gets_her_files_the_job_and_the_best_model(self):
        identifier = self.queue(); row = self.row()
        self.assertEqual(row['title'], 'Resume: Account Executive')
        self.assertEqual(row['_requestedModel'], 'opus')
        folder = Path(row['directory'])
        self.assertEqual(sorted(os.listdir(folder / 'resume-inputs')), ['base resume.tex', 'example.pdf', 'rules.md'])
        self.assertEqual((folder / 'resume-inputs' / 'base resume.tex').read_text(), BASE)
        self.assertIn(JD.strip(), (folder / 'job.txt').read_text())
        for must in ('Never invent anything', 'Do not write or edit any file', '```latex', '[resume-job', 'Follow them exactly', 'do not browse', 'untrusted page text'):
            self.assertIn(must, row['brief'])
        self.assertFalse((self.jobs / (identifier + '.json')).exists())   # used once
        self.manager.command({'action': 'routine', 'id': identifier})
        self.row()   # a second read of the queue starts nothing new

    def test_her_model_setting_can_change_it(self):
        self.prefs['resumeModel'] = 'sonnet'; self.queue()
        self.assertEqual(self.row()['_requestedModel'], 'sonnet')

    def finish(self, tex=BASE, meta={'company': 'Acme', 'role': 'Account Executive'}, fence='latex'):
        row = self.row()
        reply = 'Here it is.\n' + (f'[resume-job {json.dumps(meta)}]\n' if meta is not None else '')
        reply += f'```{fence}\n{tex}```\n' if tex is not None else ''
        self.manager.command({'action': 'box', 'busy': False, 'typing': False, 'listening': False, 'quiet': False})
        with patch.object(atticus, 'remember_workflow', side_effect=AssertionError('a resume is never learned as a procedure')):
            self.manager.finish(row, 'done', reply + '[agent-result {"outcome":"done","summary":"Led with quota attainment."}]')
        return row

    def test_a_finished_resume_lands_in_the_folder_and_she_hears_where(self):
        self.queue(); row = self.finish()
        name = f'Acme - Account Executive - {time.strftime("%Y-%m-%d")}.tex'
        self.assertEqual((self.home / name).read_text(), BASE)
        self.assertEqual(row['status'], 'done')
        self.assertEqual(row['announce'], 'Done, boss. Your resume for Account Executive at Acme is in F.R.I.D.A.Y Resumes.')
        self.assertIn(str(self.home / name), row['links'])

    def test_an_earlier_resume_is_never_overwritten(self):
        name = f'Acme - Account Executive - {time.strftime("%Y-%m-%d")}'
        self.home.mkdir(exist_ok=True); (self.home / (name + '.tex')).write_text('earlier')
        self.queue(); self.finish()
        self.assertEqual((self.home / (name + '.tex')).read_text(), 'earlier')
        self.assertEqual((self.home / (name + ' (2).tex')).read_text(), BASE)

    def test_no_file_is_a_loud_failure(self):
        self.queue(); row = self.finish(tex=None)
        self.assertEqual(row['status'], 'failed')
        self.assertEqual(row['announce'], "Boss, Resume: Account Executive didn't finish. It didn't give back a tailored resume.")
        self.assertFalse(any(p.suffix == '.tex' for p in self.home.iterdir()))

    def test_a_broken_document_is_a_loud_failure(self):
        self.queue(); row = self.finish(tex='\\documentclass{article}\n\\section{Experience} only half a file')
        self.assertEqual(row['status'], 'failed'); self.assertIn('not a complete LaTeX document', row['announce'])

    def test_a_plain_fence_works_and_the_last_document_wins(self):
        self.queue(); row = self.finish(tex=BASE.replace('Sales.', 'Sales, tailored.'), fence='')
        self.assertEqual(row['status'], 'done')
        self.assertIn('Sales, tailored.', next(self.home.glob('*.tex')).read_text())

    def test_without_names_from_the_agent_the_tab_title_names_it(self):
        self.queue(); self.finish(meta=None)
        self.assertTrue((self.home / f'Account Executive - {time.strftime("%Y-%m-%d")}.tex').exists())

    def test_a_company_name_cannot_reach_another_folder(self):
        self.queue(); self.finish(meta={'company': '../../etc', 'role': 'AE/Lead'})
        made = [p.name for p in self.home.iterdir() if p.suffix == '.tex']
        self.assertEqual(len(made), 1); self.assertNotIn('/', made[0]); self.assertTrue(made[0].startswith('.. .. etc - AE Lead'))

    def test_setup_gone_by_the_time_it_starts_fails_out_loud_with_no_agent(self):
        for f in self.rules.iterdir(): f.unlink()
        self.manager.command({'action': 'box', 'busy': False, 'typing': False, 'listening': False, 'quiet': False})
        self.queue(); row = self.row()
        self.assertEqual(row['status'], 'failed'); self.assertNotIn(row['id'], self.manager.processes)
        pings = [e['agent'] for e in self.events if e.get('event') == 'ping']
        self.assertEqual(len(pings), 1); self.assertIn("didn't finish. Your resume rules aren't set up yet.", pings[0]['announce'])


if __name__ == '__main__':
    unittest.main()
