"""Friday's memory as plain notes: moving in, finding, replacing, and never harming what the user wrote by hand."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import atticus

OLD_ME = {'version': 2, 'facts': [
    {'id': 'f0e745fff995', 'category': 'basics', 'kind': 'basic', 'value': 'Robin', 'source': 'you', 'date': '2026-11-14'},
    {'id': '0d12fc189fae', 'category': 'preferences', 'kind': 'playlist alias', 'value': 'when I say unc music I mean this playlist',
     'source': 'learned', 'date': '2026-11-24'}]}
OLD_RULES = '- When the user says newsroom, run it right away.\n- Check the calendar first.\n'


class MemoryNotes(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory(); self.addCleanup(root.cleanup)
        self.root = Path(root.name); self.you = self.root / 'Friday Memory/You'
        self.about, self.rules = self.you / 'About me.md', self.you / 'Rules.md'
        for p in (patch.object(atticus, 'DIR', root.name), patch.object(atticus, 'ME_FILE', str(self.about)),
                  patch.object(atticus, 'MEMORY', str(self.rules)), patch.object(atticus, 'RECENT', str(self.root / 'recent.jsonl'))):
            p.start(); self.addCleanup(p.stop)
        env = patch.dict(os.environ, {}, clear=False); env.start(); self.addCleanup(env.stop)
        os.environ.pop('ATTICUS_ASK', None); os.environ.pop('ATTICUS_AGENT', None)

    def old_files(self):
        (self.root / 'me.json').write_text(json.dumps(OLD_ME)); (self.root / 'memory.md').write_text(OLD_RULES)

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text)

    def run_cli(self, *args, **env):
        """A new process each time: closing Friday and opening her again."""
        out = subprocess.run([atticus.sys.executable, atticus.ME, *args], env={**os.environ, 'ATTICUS_DIR': str(self.root), **env},
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip()

    def problems(self):
        path = self.root / 'tasks-problems.log'
        return path.read_text() if path.exists() else ''

    # moving in
    def test_the_old_files_move_in_once_and_stay_as_backups(self):
        self.old_files()
        facts = atticus.me()['facts']
        self.assertEqual([(f['category'], f['kind'], f['value'], f['source'], f['date']) for f in facts],
                         [('basics', 'name', 'Robin', 'you', '2026-11-14'),
                          ('preferences', 'playlist alias', 'when I say unc music I mean this playlist', 'learned', '2026-11-24')])
        self.assertEqual(atticus.me()['facts'], facts)   # the second time it is read from the note
        self.assertEqual(atticus.memory_rules(), [l[2:] for l in OLD_RULES.splitlines()])
        self.assertEqual(json.loads((self.root / 'me.json.backup').read_text()), OLD_ME)
        self.assertEqual((self.root / 'memory.md.backup').read_text(), OLD_RULES)
        self.assertFalse((self.root / 'me.json').exists() or (self.root / 'memory.md').exists())
        self.about.unlink(); self.rules.unlink()   # she deleted the notes: the backups must not bring them back
        self.assertEqual((atticus.me()['facts'], atticus.memory_rules()), ([], []))

    def test_notes_that_exist_win_over_old_files(self):
        self.old_files(); self.write(self.about, '## Basics\n- name: Newer\n')
        self.assertEqual([f['value'] for f in atticus.me()['facts']], ['Newer'])
        self.assertTrue((self.root / 'me.json').exists())

    def test_a_folder_that_cannot_be_made_loses_nothing(self):
        self.old_files(); (self.root / 'Friday Memory').write_text('a file in the way')
        self.assertEqual(atticus.profile_name(), 'Robin')
        self.assertEqual(len(atticus.memory_rules()), 2)
        self.assertTrue((self.root / 'me.json').exists() and (self.root / 'memory.md').exists())
        self.assertIn('could not move me.json', self.problems())

    def test_notes_and_folder_are_private_and_hold_no_lock_files(self):
        atticus.profile_add('notes', 'Likes tea'); atticus.remember_rule('Be brief')
        self.assertEqual(sorted(p.name for p in self.you.iterdir()), ['About me.md', 'Rules.md'])
        self.assertEqual({p.stat().st_mode & 0o777 for p in self.you.iterdir()}, {0o600})
        self.assertEqual(self.you.stat().st_mode & 0o777, 0o700)

    # finding
    def test_the_two_faults(self):
        self.old_files()
        for ask in ('play unc music', 'put on something for uncle', 'what is my name'):
            sent = atticus.profile_context(ask)
            self.assertIn('unc music I mean this playlist', sent, ask)
            self.assertIn('Name: Robin.', sent, ask)

    def test_contact_details_and_imports_are_named_but_not_sent_until_they_matter(self):
        atticus.profile_add('contact', 'robin@example.test', 'email'); atticus.profile_add('places', '1 Main St', 'home address')
        atticus.profile_add('people', 'Pat Example', 'manager', 'contacts')
        sent = atticus.profile_context('explain photosynthesis')
        for private in ('robin@example.test', '1 Main St', 'Pat Example'): self.assertNotIn(private, sent)
        self.assertIn('Also saved, read with --me <category>: contact (email); places (home address); people (manager)', sent)
        self.assertIn('robin@example.test', atticus.profile_context('fill in my email'))

    def test_a_long_profile_goes_back_to_matching_labels(self):
        for i in range(30): atticus.profile_add('notes', f'{i} ' + 'x' * 200, f'thing{i}')
        atticus.profile_add('preferences', 'jazz', 'music')
        sent = atticus.profile_context('explain photosynthesis')
        self.assertLess(len(sent), 600); self.assertIn('preferences (music)', sent)
        self.assertIn('music: jazz', atticus.profile_context('play some music'))

    def test_private_details_are_never_sent_even_as_a_label(self):
        atticus.profile_add('notes', '1234', 'door pin')
        self.write(self.about, self.about.read_text() + '- my password: hunter2\n')
        sent = atticus.profile_context('what is my door pin and password')
        self.assertEqual(sent, '')
        self.assertNotIn('hunter2', atticus.memory_find('password') + atticus.profile_category('notes'))
        masked = next(f for f in atticus.me()['facts'] if f['kind'] == 'door pin')
        self.assertTrue(masked['sensitive'])

    def test_a_masked_value_stays_private_when_its_label_gives_no_hint(self):
        self.write(self.about, '## Notes\n- code: •••• 1234 _(you, 2026-12-01)_\n')
        self.assertTrue(atticus.me()['facts'][0]['sensitive'])

    def test_what_the_old_profile_marked_private_stays_private(self):
        (self.root / 'me.json').write_text(json.dumps({'version': 2, 'facts': [{'category': 'notes', 'kind': 'colour', 'value': 'blue', 'source': 'you', 'sensitive': True}]}))
        atticus.me()
        self.assertTrue(atticus.me()['facts'][0]['sensitive']); self.assertNotIn('- colour: blue', self.about.read_text())

    # surviving a restart
    def test_told_today_known_tomorrow(self):
        self.assertEqual(self.run_cli('--me', 'add', 'school_work', 'interview', 'Keepit on Friday'), 'saved')
        self.assertEqual(self.run_cli('--remember', 'Lead with numbers'), 'saved')
        self.assertIn('Keepit on Friday', self.run_cli('--me', 'find', 'interview'))
        stats = json.loads(self.run_cli('--state'))
        self.assertEqual([f['value'] for f in stats['me']['facts']], ['Keepit on Friday'])
        self.assertEqual(stats['rules'], ['Lead with numbers'])

    # replacing
    def test_a_new_value_replaces_the_old_where_there_can_be_only_one(self):
        for value in ('Cleveland', 'Chicago'): self.assertEqual(atticus.profile_add('basics', value, 'City'), 'saved')
        for value in ('Long answers', 'Short answers'): self.assertEqual(atticus.profile_add('preferences', value, 'answers'), 'saved')
        self.assertEqual([f['value'] for f in atticus.me()['facts']], ['Chicago', 'Short answers'])
        self.assertIn('Answer preference: Short answers.', atticus.profile_context('hi'))

    def test_every_answer_preference_counts(self):
        atticus.profile_add('preferences', 'Short', 'answers'); atticus.profile_add('preferences', 'No emoji', 'writing style')
        self.assertIn('Answer preference: Short; No emoji.', atticus.me_line())

    def test_things_that_can_both_be_true_are_kept_and_shown_to_the_ai(self):
        atticus.profile_add('people', 'Al', 'friend')
        said = atticus.profile_add('people', 'Bo', 'friend')
        self.assertEqual([f['value'] for f in atticus.me()['facts']], ['Al', 'Bo'])
        first = atticus.me()['facts'][0]['id']
        self.assertTrue(said.startswith('saved beside: [' + first + '] friend: Al')); self.assertIn('--me drop', said)
        self.assertEqual(atticus.profile_add('people', 'Bo', 'friend'), 'saved')
        self.assertEqual(len(atticus.me()['facts']), 2)

    def test_facts_without_a_label_are_never_taken_for_each_other(self):
        for text in ('Likes tea', 'Likes walks'): self.assertEqual(atticus.profile_add('preferences', text), 'saved')
        self.assertEqual(len(atticus.me()['facts']), 2)

    def test_a_contacts_import_is_not_replaced_by_what_she_is_told(self):
        atticus.profile_add('basics', 'Robin Card', 'name', 'contacts'); atticus.profile_add('basics', 'Robin', 'name')
        self.assertEqual({f['source'] for f in atticus.me()['facts']}, {'contacts', 'you'})
        self.assertEqual(atticus.profile_name(), 'Robin')

    def test_a_near_duplicate_rule_is_pointed_out_never_dropped(self):
        atticus.remember_rule('save every agent task output to the Agent resumes folder on the Desktop')
        said = atticus.remember_rule('save resume agent task output to the Agent resumes folder on the Desktop')
        self.assertIn('beside: save every agent task output', said); self.assertIn('--forget', said)
        self.assertEqual(len(atticus.memory_rules()), 2)
        self.assertEqual(atticus.remember_rule('Open links in Chrome'), 'saved')

    def test_a_bare_name_is_filed_as_a_name_and_other_basics_are_not(self):
        for text in ('Speaks three languages', 'Lives In A Small Town', '2 Cats'): atticus.profile_add('basics', text)
        self.assertEqual(atticus.profile_name(), '')
        atticus.profile_add('basics', 'Robin Lee')
        self.assertEqual(atticus.profile_name(), 'Robin Lee')
        atticus.profile_add('basics', 'Vegetarian')   # there is a name already, so this is not another
        self.assertEqual([f['kind'] for f in atticus.me()['facts']], ['basic'] * 3 + ['name', 'basic'])

    # her own edits
    HAND = ('---\ntags: [me]\n---\n# About me\n\nI like long walks: mostly at night.\n\n## Preferences\n\n* tea, not coffee\n- meeting at 5:30 is too late\n'
            '- favourite: ' + 'z' * 400 + '\n\n## My own section\n- Something: else\n')

    def test_what_she_wrote_is_read_and_left_exactly_as_it_was(self):
        self.write(self.about, self.HAND)
        facts = atticus.me()['facts']
        self.assertEqual([(f['category'], f['kind']) for f in facts],
                         [('notes', 'I like long walks'), ('preferences', 'note'), ('preferences', 'note'), ('preferences', 'favourite'), ('notes', 'Something')])
        self.assertEqual(facts[2]['value'], 'meeting at 5:30 is too late')
        self.assertIn('tea, not coffee', atticus.profile_context('hi'))
        atticus.profile_add('preferences', 'jazz', 'music')
        after = self.about.read_text()
        added = [l for l in after.splitlines() if 'jazz' in l]
        self.assertEqual(len(added), 1)
        self.assertEqual(after.replace(added[0] + '\n', ''), self.HAND)
        self.assertLess(after.index('favourite'), after.index('jazz')); self.assertLess(after.index('jazz'), after.index('## My own'))

    def test_an_edit_and_a_delete_touch_only_their_line(self):
        self.write(self.about, self.HAND); before = self.HAND.splitlines()
        tea = next(f for f in atticus.me()['facts'] if 'tea' in f['value'])
        self.assertEqual(atticus.profile_set(tea['id'], 'drinks: coffee now'), 'saved')
        after = self.about.read_text().splitlines()
        self.assertEqual([i for i, (a, b) in enumerate(zip(before, after)) if a != b], [before.index('* tea, not coffee')])
        now = next(f for f in atticus.me()['facts'] if f['value'] == 'coffee now')
        self.assertEqual(atticus.profile_drop(now['id']), 'forgotten')
        self.assertEqual(self.about.read_text().splitlines(), [l for l in before if 'tea' not in l])

    def test_rules_keep_headings_and_order(self):
        text = '# Rules\n\n## Music\n- Play it quietly\n\n## Work\n* Lead with numbers\n'
        self.write(self.rules, text)
        self.assertEqual(atticus.memory_rules(), ['Play it quietly', 'Lead with numbers'])
        atticus.edit_rule('Play it quietly', 'Play it loud'); atticus.remember_rule('# Be brief')
        self.assertEqual(self.rules.read_text(), text.replace('quietly', 'loud') + '- Be brief\n')
        self.assertEqual(atticus.forget_rules('Lead with numbers'), 1)
        self.assertEqual(self.rules.read_text(), '# Rules\n\n## Music\n- Play it loud\n\n## Work\n- Be brief\n')

    def test_a_new_note_goes_under_notes_not_under_her_own_section(self):
        self.write(self.about, self.HAND); atticus.profile_add('notes', 'Tuesdays', 'gym: day')
        self.assertTrue(self.about.read_text().startswith(self.HAND)); self.assertIn('\n## Notes\n- gym day: Tuesdays', self.about.read_text())
        self.assertEqual([(f['kind'], f['value']) for f in atticus.me()['facts']][-1], ('gym day', 'Tuesdays'))   # a colon in a label would split it wrongly

    def test_a_comment_in_the_properties_block_is_not_a_heading(self):
        self.write(self.about, '---\n# People\n---\nPlain text\n')
        self.assertEqual([(f['category'], f['value']) for f in atticus.me()['facts']], [('notes', 'Plain text')])

    # trouble
    def test_an_unreadable_note_is_reported_and_never_saved_over(self):
        for path, save in ((self.about, lambda: atticus.profile_add('notes', 'x')), (self.rules, lambda: atticus.remember_rule('x'))):
            path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b'- caf\xe9\n')
            with self.assertRaises((OSError, ValueError)): save()
            self.assertEqual(path.read_bytes(), b'- caf\xe9\n')
        self.assertIn('could not read the note About me', self.problems()); self.assertIn('could not read the note Rules', self.problems())

    def test_a_damaged_old_profile_is_kept(self):
        (self.root / 'me.json').write_text('{"version": 2, "facts": [{"cat')
        with self.assertRaises(ValueError): atticus.profile_add('notes', 'x')
        self.assertIn('"facts": [{"cat', self.about.read_text())

    def test_the_real_folder_is_in_the_home_folder_and_the_app_reads_the_same_note(self):
        env = {k: v for k, v in os.environ.items() if k != 'ATTICUS_DIR'}
        out = subprocess.run([atticus.sys.executable, '-c', 'import atticus; print(atticus.ME_FILE); print(atticus.MEMORY)'], cwd=os.path.dirname(atticus.ME),
                             env={**env, 'HOME': str(self.root)}, capture_output=True, text=True, timeout=30)
        self.assertEqual(out.stdout.split('\n')[:2], [str(self.about), str(self.rules)], out.stderr)
        swift = (Path(atticus.ME).parent / 'Atticus.swift').read_text()
        self.assertIn('"/Friday Memory/You/About me.md"', swift); self.assertNotIn('/me.json', swift)


if __name__ == '__main__':
    unittest.main()
