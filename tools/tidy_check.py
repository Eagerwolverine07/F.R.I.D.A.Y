"""Does the daily tidy-up work with the Claude on this Mac? Tidies a messy set of made-up notes for real, in a folder of its own, and checks that they got shorter and lost nothing.
Exits 0 when it all worked, 1 otherwise."""
import json, os, re, sys, tempfile, time

ABOUT = '''# About me

## Preferences
- preference: Prefers short answers _(learned, 2026-11-02)_
- preference: Likes answers kept short _(learned, 2026-12-04)_
- gym: Tuesdays at 7 _(learned, 2026-10-01)_
- gym: Thursdays at 7 _(learned, 2026-12-11)_
- tea: Likes green tea _(learned, 2026-12-01)_
- tea: Likes green tea with honey _(learned, 2026-12-05)_
- My own line: short answers, please

## People
- friend: Priya _(learned, 2026-11-05)_
- friend: Marco _(learned, 2026-11-06)_

## Notes
- Works from home on Fridays _(learned, 2026-12-01)_
- On Fridays works from home _(learned, 2026-12-09)_
'''
CEDAR = '''# Cedar Labs

## Findings
- Has 200 people (4 December 2026, https://a.example/)
- Employs 200 people (9 December 2026, https://b.example/)
- Opened an office in Denver in March 2026 (4 December 2026, https://a.example/)
- Sells mostly to large growers (4 December 2026)
'''
FACTS = ['short', 'Tuesdays at 7', 'Thursdays at 7', 'green tea with honey', 'My own line: short answers, please', 'Priya', 'Marco', 'Fridays', '200 people', 'https://a.example/', 'https://b.example/', 'Denver', 'March 2026', 'large growers']


def main():
    with tempfile.TemporaryDirectory() as folder:
        os.environ['ATTICUS_DIR'] = folder
        for name in ('ATTICUS_ASK', 'ATTICUS_AGENT', 'ATTICUS_COMMIT'): os.environ.pop(name, None)
        with open(os.path.join(folder, 'settings.json'), 'w') as f: json.dump({}, f)
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import atticus
        failed, wrong, sent = 0, [], []
        atticus.task_problem = wrong.append   # shown below, and kept out of her own log
        real = atticus.ask_small; atticus.ask_small = lambda *a: sent.append(1) or real(*a)
        def told(good, text):
            nonlocal failed; failed += not good; print(f'  {"PASS" if good else "FAIL"}  {" ".join(text.split())[:260]}{"" if good or not wrong else " | " + wrong[-1][:200]}')
        cedar = os.path.join(atticus.KNOWLEDGE, 'Cedar Labs.md'); atticus.write_note(atticus.ME_FILE, ABOUT); atticus.write_note(cedar, CEDAR)
        start = time.monotonic(); gone = atticus.tidy_notes(); secs = time.monotonic() - start
        about, both = atticus.read_note(atticus.ME_FILE), atticus.read_note(atticus.ME_FILE) + atticus.read_note(cedar)
        told(gone >= 2, f'{gone} repeated lines of 4 became one with another, in {secs:.1f} s in the background')
        lost = [fact for fact in FACTS if fact not in both]
        told(not lost, f'every name, number, date and link is still there{": lost " + ", ".join(lost) if lost else ""}')
        kept = [os.path.join(where, name) for where, _, names in os.walk(atticus.ORIGINALS) for name in names]
        told(any(atticus.read_note(path) == ABOUT for path in kept), 'the notes as they were are kept')
        now = time.mktime(time.strptime(time.strftime('%Y-%m-%d') + ' 14', '%Y-%m-%d %H'))
        ask = atticus.tidy_nudge(now, {}); told(bool(ask) and 'gym' in ask['line'].lower(), f'she has one question: {ask["line"] if ask else "none"}')
        if ask: atticus.private_json(atticus.GOAL_OFFER, {**ask['offer'], 'asked': time.time()})
        said = atticus.quick_answer('thursdays'); about = atticus.read_note(atticus.ME_FILE)
        told('gym: Thursdays' in about and 'gym: Tuesdays' not in about, f'“Thursdays” settles it: {said or "nothing"}')
        record = atticus.json_dict(atticus.TIDY); record['day'] = ''; record['seen'][atticus.ME_FILE] = atticus.hashlib.sha256(about.encode()).hexdigest()[:16]; atticus.private_json(atticus.TIDY, record)
        before = len(sent); atticus.tidy_notes(); told(len(sent) == before == 1, 'on a day without changes nothing is asked of Claude')
        return 1 if failed else 0


if __name__ == '__main__': sys.exit(main())
