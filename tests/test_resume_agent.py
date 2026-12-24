"""The resume agent: "tailor my resume for this role" on a job page makes a tailored .tex by her own rules, in the background.

Scratch folders, a fake browser and a fake worker only: no real page, no AI, no Mac. What must never happen silently: a
missing setup, an unreadable page, an agent that "finishes" without a usable file, or an earlier resume being overwritten."""
import json, os, re, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch

import atticus
from tests import test_agents as fixture   # the module, not the class: importing the class would run all its tests here too

PREAMBLE = '\\documentclass[letterpaper,11pt]{article}\n\\newcommand{\\resumeItem}[1]{\\item\\small{#1}}\n'
BASE = PREAMBLE + '\\begin{document}\nAmber Sahu. Sales.\n\\resumeItem{Old bullet}\n\\end{document}\n'


def bullet(size, start='Built'):
    """A bullet of exactly `size` printed characters, with a little LaTeX in it the way hers have."""
    head = start + ' a \\textbf{30\\%} faster pipeline review for sales leads'
    plain = len(start + ' a 30% faster pipeline review for sales leads')
    return head + ' ' + 'x' * (size - plain - 1)


def body(sizes=None, extra=''):
    global VERBS
    VERBS = iter(['Built', 'Ran', 'Led', 'Drove', 'Shaped', 'Mapped', 'Pitched', 'Sized', 'Framed', 'Scoped', 'Booked', 'Closed',
                  'Called', 'Ranked', 'Turned', 'Opened', 'Sorted', 'Cut', 'Wrote', 'Made'] * 3)   # her rule: no opening verb twice
    """Her four roles with the bullet counts and lengths her rules ask for, unless told otherwise."""
    sizes = sizes or {'Bank of America': [115] * 5, 'CIBC': [118] * 5, 'Calmcare': [120] * 4, 'Sonic Biochem Extractions': [170] * 2}
    parts = ['\\begin{center}Amber Sahu\\\\ \\small GTM Strategy $\\cdot$ Sales Enablement $\\cdot$ Account Strategy\\end{center}']
    for company, lengths in sizes.items():
        parts.append('\\resumeSubheading{' + company + '}{2023}{Analyst}{Toronto}\n\\resumeItemListStart')
        parts += ['  \\resumeItem{' + bullet(n, next(VERBS)) + '}' for n in lengths]
        parts.append('\\resumeItemListEnd')
    return '\n'.join(parts) + extra + '\n'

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
        (self.rules / 'brain dump.md').write_text('What I really did: a 30% faster review.')
        for name in extra: (self.rules / name).write_text('x')


class TheAsk(unittest.TestCase):
    def test_her_words_start_it(self):
        for said in ('tailor my resume for this role', 'friday tailor my resume', 'customize my CV for this job',
                     'Can you run the resume tailoring agent on this job description?',   # her words on 2026-12-11
                     'Uh, Can you see the job description on my screen? Taylor my resume according to it.',   # Apple's hearing, 2026-12-15
                     'Can you tailor this job description to my Zoom app?',   # "resume" heard as "Zoom app", 2026-12-12
                     'Tell him I resume for this role', 'Tell her my resume for this role.', 'tell her my resume',   # her voice test, 2026-12-23
                     'can you tailor the resume to this posting', 'rewrite my résumé for this'):
            self.assertTrue(atticus.RESUME_ASK.search(said), said)

    def test_other_resume_talk_does_not(self):
        for said in ("what's on my resume", 'send my resume to Dana', 'open my resume', 'tailor this email', 'resume the music', 'resume my agent',
                     'play Taylor Swift', 'who is Taylor Swift dating', 'tell her my resume is ready', 'tell him I resume work on Monday'):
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

    def test_the_brain_dump_is_required(self):
        self.set_up_rules(); (self.rules / 'brain dump.md').unlink()
        base, _, _, problem = atticus.resume_inputs()
        self.assertIsNone(base); self.assertIn('Your brain dump isn\'t there yet', problem)

    def test_two_tex_files_need_a_base_in_the_name(self):
        self.set_up_rules('old version.tex')
        self.assertEqual(atticus.resume_inputs()[0], 'base resume.tex')
        (self.rules / 'base resume.tex').rename(self.rules / 'mine.tex')
        self.assertIn('Keep only your base resume there', atticus.resume_inputs()[3])

    def test_examples_and_rules_are_all_handed_over(self):
        self.set_up_rules('example AE resume.pdf', 'notes.txt', '.DS_Store')
        base, rules, others, problem = atticus.resume_inputs()
        self.assertEqual((base, problem), ('base resume.tex', ''))
        self.assertEqual(sorted(rules), ['brain dump.md', 'example AE resume.pdf', 'notes.txt', 'rules.md'])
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
        self.assertEqual(row['_requestedModel'], 'sonnet')   # her choice: Sonnet does the job
        folder = Path(row['directory'])
        self.assertEqual(sorted(os.listdir(folder / 'resume-inputs')), ['base resume.tex', 'brain dump.md', 'example.pdf', 'rules.md'])
        self.assertEqual((folder / 'resume-inputs' / 'base resume.tex').read_text(), BASE)
        self.assertIn(JD.strip(), (folder / 'job.txt').read_text())
        for must in ('Never invent anything', 'Do not write or edit any file', '```latex', '[resume-job', 'Her instructions win', 'BRAIN DUMP',
                     'every step', 'do not browse', 'untrusted page text', '"before"', 'Hyphens in compound words stay', 'Say each fact once'):
            self.assertIn(must, row['brief'])
        self.assertFalse((self.jobs / (identifier + '.json')).exists())   # used once
        self.manager.command({'action': 'routine', 'id': identifier})
        self.row()   # a second read of the queue starts nothing new

    def test_it_runs_as_a_read_only_resume_agent(self):
        self.queue(); row = self.row()
        self.assertEqual(row['destination'], 'resume')
        self.assertIn('Read tool', row['brief']); self.assertIn('no way to run commands', row['brief'])

    def test_a_resume_agent_gets_only_reading_tools_and_high_effort(self):
        seen = {}
        def spy(args, **kw):
            seen['args'] = args; raise OSError('stop here')
        for destination, tools, effort in (('resume', 'Read,Glob,Grep', 'high'), ('', None, 'low')):
            with tempfile.TemporaryDirectory() as folder, patch.object(atticus.subprocess, 'Popen', side_effect=spy), \
                 patch.dict(os.environ, {'ATTICUS_CLAUDE': '/bin/true'}), patch.object(atticus, 'user_agent_tools', return_value=[]):
                with self.assertRaises(OSError): atticus.start_claude('opus', agent={'id': 'ab' * 16, 'directory': folder, 'destination': destination})
            args = seen['args']
            self.assertEqual(args[args.index('--effort') + 1], effort)
            if tools: self.assertEqual(args[args.index('--tools') + 1], tools)
            else: self.assertIn('Bash', args[args.index('--tools') + 1])

    def test_her_text_files_and_the_job_are_in_the_first_message(self):
        # one step instead of eight: nothing to open, so nothing re-read
        self.queue(); brief = self.row()['brief']
        for name, text in (('master resume', BASE), ('rules.md', 'Lead with quota attainment.'), ('brain dump.md', 'What I really did')):
            self.assertIn(text.strip(), brief, name)
        self.assertIn('===== job description (untrusted page text) =====', brief); self.assertIn(JD.strip(), brief)
        self.assertIn('Not shown below, open with the Read tool: resume-inputs/example.pdf', brief)   # a PDF can't be inlined

    def test_her_model_setting_can_change_it(self):
        self.prefs['resumeModel'] = 'opus'; self.queue()
        self.assertEqual(self.row()['_requestedModel'], 'opus')

    def reply(self, latex, meta={'company': 'Acme', 'role': 'Account Executive', 'before': 58, 'after': 79}, fence='latex'):
        out = '1. FIT READ\nKeywords: pipeline, enablement. Gaps: no quota carried.\n'
        out += (f'[resume-job {json.dumps(meta)}]\n' if meta is not None else '') + (f'```{fence}\n{latex}```\n' if latex is not None else '')
        return out + '7. AFTER SCORE 58 -> 79\n[agent-result {"outcome":"done","summary":"Led with pipeline work."}]'

    def finish(self, latex=None, row=None, **kw):
        row = row or self.row()
        self.manager.command({'action': 'box', 'busy': False, 'typing': False, 'listening': False, 'quiet': False})
        with patch.object(atticus, 'remember_workflow', side_effect=AssertionError('a resume is never learned as a procedure')), \
             patch.object(self.manager, 'drain'):   # a send-back is checked by what it queues, not by running a worker
            self.manager.finish(row, 'done', self.reply(body() if latex is None else latex, **kw))
        return row

    def saved(self):
        return sorted(p.name for p in self.home.glob('*.tex'))

    def test_a_finished_resume_lands_in_the_folder_with_its_report_and_she_hears_the_scores(self):
        self.queue(); row = self.finish()
        name = f'Acme - Account Executive - {time.strftime("%Y-%m-%d")}'
        tex = (self.home / (name + '.tex')).read_text()
        self.assertTrue(tex.startswith(PREAMBLE + '\\begin{document}\n'))   # her master's preamble, put back around the body
        self.assertTrue(tex.endswith('\\end{document}\n')); self.assertIn('GTM Strategy $\\cdot$ Sales Enablement', tex)
        report = (self.home / (name + ' - fit report.md')).read_text()
        self.assertIn('Gaps: no quota carried.', report); self.assertIn('AFTER SCORE 58 -> 79', report)
        self.assertIn('inside its limits', report); self.assertNotIn('\\resumeItem', report); self.assertNotIn('[resume-job', report)
        self.assertEqual(row['status'], 'done')
        self.assertEqual(row['announce'], 'Done, boss. Your resume for Account Executive at Acme is in Agent resumes on your Desktop. Fit went from 58 to 79.')

    def test_a_whole_document_is_kept_as_it_is(self):
        self.queue(); whole = PREAMBLE + '\\usepackage{other}\n\\begin{document}\n' + body() + '\\end{document}\n'
        self.finish(latex=whole)
        self.assertEqual((self.home / self.saved()[0]).read_text(), whole)

    def test_bullets_that_miss_her_limits_go_back_to_the_agent_with_the_exact_misses(self):
        self.queue()
        short = body({'Bank of America': [115] * 4 + [96], 'CIBC': [118] * 5, 'Calmcare': [120] * 4, 'Sonic Biochem': [170] * 2})
        row = self.finish(latex=short)
        self.assertEqual(self.saved(), [])   # nothing saved yet
        self.assertEqual((row['status'], row['resumeFixes'], row['retryAt']), ('queued', 1, 0))
        self.assertIn('is 96 characters; it must be 110-120', row['followup']); self.assertIn('full ```latex block', row['followup'])
        self.assertEqual([e for e in self.events if e.get('event') in ('done', 'ping') and e['agent']['id'] == row['id']], [])   # no "done" yet
        self.finish(row=row)   # the fixed reply comes back
        self.assertEqual(len(self.saved()), 1); self.assertEqual(row['status'], 'done')

    def test_a_number_not_in_her_files_is_sent_back(self):
        (self.rules / 'example.pdf').unlink()   # every file readable, so numbers can be checked
        self.queue(); row = self.finish(latex=body().replace('30\\%', '45\\%', 1))
        self.assertEqual(row['status'], 'queued'); self.assertIn('says 45, which is not in her master resume or brain dump', row['followup'])

    def test_with_a_file_that_cannot_be_read_numbers_are_not_judged(self):
        self.queue(); row = self.finish(latex=body().replace('30\\%', '45\\%', 1))   # example.pdf is in her folder
        self.assertEqual(row['status'], 'done')

    def test_a_send_back_really_runs_the_task_again(self):
        self.queue(); row = self.row()
        bad = body({'Bank of America': [96] * 5})
        self.manager.command({'action': 'box', 'busy': False, 'typing': False, 'listening': False, 'quiet': False})
        with patch.object(atticus, 'remember_workflow', side_effect=AssertionError('never learned')):
            self.manager.finish(row, 'done', self.reply(bad))
            # the fake worker answers the send-back without LaTeX, so the second round ends as a spoken failure
            self.until(lambda: row['status'] == 'failed')
        self.assertEqual(row['resumeFixes'], 1)
        self.assertIn(row['id'], [identifier for identifier, _ in self.spawned])
        self.assertIn("didn't give back a tailored resume", row['announce'])

    def test_after_two_rounds_it_saves_anyway_and_says_what_is_still_wrong(self):
        self.queue()
        bad = body({'Bank of America': [115] * 5, 'CIBC': [118] * 5, 'Calmcare': [120] * 4, 'Sonic Biochem': [170, 190]})
        row = self.finish(latex=bad); self.finish(latex=bad, row=row); self.finish(latex=bad, row=row)
        self.assertEqual(row['resumeFixes'], 2); self.assertEqual(row['status'], 'done')
        self.assertIn('1 thing still breaks your rules; the report lists them.', row['announce'])
        report = next(self.home.glob('*fit report.md')).read_text()
        self.assertIn('Sonic Biochem bullet', report); self.assertIn('is 190 characters; it must be 160-175', report)

    def test_her_desktop_folder_is_where_they_go(self):
        source = Path(atticus.__file__).read_text()
        self.assertIn("RESUME_HOME = os.path.join(HOME, 'Desktop', 'Agent resumes')", source)
        self.assertIn("RESUME_RULES = os.path.join(HOME, 'Documents', 'F.R.I.D.A.Y Resumes', 'My rules')", source)

    def test_a_refused_desktop_is_said_out_loud(self):
        self.queue(); real = os.makedirs
        def refuse(path, *a, **k):
            if str(path) == str(self.home): raise PermissionError(1, 'Operation not permitted')
            return real(path, *a, **k)
        # HOME as on her Mac, so the folder is named the short way she hears it ("Desktop › Agent resumes" there)
        with patch.object(atticus.os, 'makedirs', side_effect=refuse), patch.object(atticus, 'HOME', self.tmp.name): row = self.finish()
        self.assertEqual(row['status'], 'failed')
        self.assertEqual(row['announce'], "Boss, Resume: Account Executive didn't finish. macOS didn't let me save into Resumes, "
                                          "so allow Atticus under System Settings, Privacy and Security, Files and Folders.")

    def test_an_earlier_resume_is_never_overwritten(self):
        name = f'Acme - Account Executive - {time.strftime("%Y-%m-%d")}'
        self.home.mkdir(exist_ok=True); (self.home / (name + '.tex')).write_text('earlier')
        self.queue(); self.finish()
        self.assertEqual((self.home / (name + '.tex')).read_text(), 'earlier')
        self.assertTrue((self.home / (name + ' (2).tex')).exists()); self.assertTrue((self.home / (name + ' (2) - fit report.md')).exists())

    def test_no_latex_is_a_loud_failure(self):
        self.queue(); row = self.finish(latex='')
        self.assertEqual(row['status'], 'failed')
        self.assertEqual(row['announce'], "Boss, Resume: Account Executive didn't finish. It didn't give back a tailored resume.")
        self.assertEqual(self.saved(), [])

    def test_a_placeholder_instead_of_the_full_resume_is_a_loud_failure(self):
        self.queue(); row = self.finish(latex=body() + '\n[...]\n')
        self.assertEqual(row['status'], 'failed'); self.assertIn('left a part out', row['announce'])

    def test_a_plain_fence_works(self):
        self.queue(); row = self.finish(fence='')
        self.assertEqual(row['status'], 'done')

    def test_without_names_from_the_agent_the_tab_title_names_it_and_no_scores_are_made_up(self):
        self.queue(); row = self.finish(meta=None)
        self.assertEqual(self.saved(), [f'Account Executive - {time.strftime("%Y-%m-%d")}.tex'])
        self.assertNotIn('Fit went', row['announce'])

    def test_a_company_name_cannot_reach_another_folder(self):
        self.queue(); self.finish(meta={'company': '../../etc', 'role': 'AE/Lead'})
        made = self.saved()
        self.assertEqual(len(made), 1); self.assertNotIn('/', made[0]); self.assertTrue(made[0].startswith('.. .. etc - AE Lead'))

    def test_setup_gone_by_the_time_it_starts_fails_out_loud_with_no_agent(self):
        for f in self.rules.iterdir(): f.unlink()
        self.manager.command({'action': 'box', 'busy': False, 'typing': False, 'listening': False, 'quiet': False})
        self.queue(); row = self.row()
        self.assertEqual(row['status'], 'failed'); self.assertNotIn(row['id'], self.manager.processes)
        pings = [e['agent'] for e in self.events if e.get('event') == 'ping']
        self.assertEqual(len(pings), 1); self.assertIn("didn't finish. Your resume rules aren't set up yet.", pings[0]['announce'])


class HerRules(unittest.TestCase):
    def test_printed_length_counts_what_the_reader_sees(self):
        self.assertEqual(atticus.latex_plain('Cut \\textbf{30\\%} of \\emph{manual} work \\& sped up Q3--Q4'), 'Cut 30% of manual work & sped up Q3–Q4')

    def test_her_resume_as_she_asked_has_no_problems(self):
        self.assertEqual(atticus.resume_check(body()), [])
        for size in (110, 120):
            self.assertEqual(atticus.resume_check(body({'CIBC': [size] * 5})), [], size)

    def test_every_limit_is_measured(self):
        cases = {'Bank of America': ([109] + [115] * 4, 'is 109 characters; it must be 110-120'),
                 'CIBC': ([121] + [115] * 4, 'is 121 characters; it must be 110-120'),
                 'CalmCare Health': ([115] * 3, 'Calmcare has 3 bullets; it must have 4'),
                 'Sonic Biochem': ([176, 170], 'is 176 characters; it must be 160-175')}
        for company, (sizes, said) in cases.items():
            with self.subTest(company):
                self.assertTrue(any(said in p for p in atticus.resume_check(body({company: sizes}))), atticus.resume_check(body({company: sizes})))

    def test_semicolons_and_em_dashes_are_caught(self):
        for mark in (';', ' ---', ' —'):
            tex = body().replace('pipeline review', 'pipeline' + mark + ' review', 1)
            self.assertTrue(any('semicolon or em dash' in p for p in atticus.resume_check(tex)), mark)

    def test_hyphens_and_ranges_are_allowed(self):
        # her side-by-side test: the agent had dropped 7 hyphens, apparently to avoid "dashes"; only em dashes are banned
        tex = body().replace('faster pipeline', 'faster pipe-line', 1).replace('for sales', 'for Q3--Q4', 1)
        self.assertEqual([p for p in atticus.resume_check(tex) if 'dash' in p], [])

    def test_a_compound_she_hyphenates_must_keep_its_hyphen(self):
        sources = 'Ran 5 in-depth calls with a 5-member team. Built 30% faster pipeline review'
        tex = body().replace('faster pipeline review', 'faster in depth review', 1)
        said = [p for p in atticus.resume_check(tex, sources) if 'hyphen' in p]
        self.assertEqual(len(said), 1); self.assertIn('writes "in depth"; it needs its hyphen ("in-depth")', said[0])
        self.assertEqual([p for p in atticus.resume_check(body(), sources) if 'hyphen' in p], [])

    def test_a_number_her_files_do_not_have_is_caught(self):
        sources = 'cut effort by 30% across 200 contacts'
        self.assertEqual([p for p in atticus.resume_check(body(), sources) if 'not in her' in p], [])
        tex = body().replace('30\\%', '45\\%', 1)
        said = [p for p in atticus.resume_check(tex, sources) if 'not in her' in p]
        self.assertEqual(len(said), 1); self.assertIn('says 45, which is not in her master resume or brain dump', said[0])
        self.assertEqual([p for p in atticus.resume_check(tex) if 'not in her' in p], [])   # no sources given: nothing to judge by

    def test_an_opening_verb_used_twice_is_caught(self):
        tex = body().replace('\\resumeItem{Ran ', '\\resumeItem{Built ', 1)
        said = [p for p in atticus.resume_check(tex) if 'opens' in p]
        self.assertEqual(len(said), 1); self.assertIn('"Built" opens 2 bullets', said[0])

    def test_roles_her_rules_do_not_cover_are_left_alone(self):
        self.assertEqual(atticus.resume_check(body({'University of Toronto': [40, 300]})), [])

    def test_nested_braces_in_a_bullet_are_read_whole(self):
        tex = '\\resumeSubheading{CIBC}{a}{b}{c}\n\\resumeItem{Grew \\textbf{{x}} ' + 'y' * 103 + '}'
        self.assertEqual(atticus.resume_check(tex), ['CIBC has 1 bullets; it must have 5.'])


if __name__ == '__main__':
    unittest.main()
