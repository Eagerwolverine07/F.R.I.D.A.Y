"""Does Knowledge work with the Claude on this Mac? Files one made-up finding for real, puts it right with a newer one, and asks for it back, in a folder of its own.
Exits 0 when it all worked, 1 otherwise."""
import json, os, sys, tempfile, time

FAST = .5   # seconds "what did we find out about...?" may take


def main():
    with tempfile.TemporaryDirectory() as folder:
        os.environ['ATTICUS_DIR'] = folder
        for name in ('ATTICUS_ASK', 'ATTICUS_AGENT', 'ATTICUS_COMMIT'): os.environ.pop(name, None)
        with open(os.path.join(folder, 'settings.json'), 'w') as f: json.dump({}, f)
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import atticus
        failed, wrong = 0, []
        atticus.task_problem = wrong.append   # shown below, and kept out of her own log
        def told(good, text):
            nonlocal failed; failed += not good; print(f'  {"PASS" if good else "FAIL"}  {" ".join(text.split())[:260]}{"" if good or not wrong else " | " + wrong[-1][:200]}')
        def file(request, answer):
            start = time.monotonic(); paths = atticus.know_file({'request': request, 'answer': answer, 'sources': [['Cedar Labs', 'https://cedar.example/']]})
            return paths, time.monotonic() - start
        paths, secs = file('look into cedar labs for me', 'Cedar Labs makes soil sensors for greenhouses. It has 200 people and is based in Boston. (https://cedar.example/)')
        note = atticus.read_note(paths[0]) if paths else ''
        told([os.path.basename(p) for p in paths] == ['Cedar Labs.md'] and '200' in note and 'https://cedar.example/' in note, f'a finding went into a note of its own in {secs:.1f} s, after the answer: {note[note.find("## "):] or "nothing"}')
        paths, secs = file('how many people work at cedar labs now', 'Cedar Labs has grown to 260 people, up from 200 last year. (https://cedar.example/)')
        note = atticus.read_note(os.path.join(atticus.KNOWLEDGE, 'Cedar Labs.md'))
        told(len(atticus.know_topics()) == 1 and '260' in note, f'a newer finding went into the same note in {secs:.1f} s')
        paths, _ = file("what's the weather in boston", "It's 34 degrees in Boston with light snow this afternoon, heading for a high of 38 and a low of 27 tonight.")
        told(not paths and not wrong, 'the weather gets no note')
        for n in range(300): atticus.write_note(os.path.join(atticus.KNOWLEDGE, f'Filler {n}.md'), f'# Filler {n}\n\n## Findings\n- A fact (4 January 2026)\n')
        start = time.monotonic(); said = atticus.quick_answer('what did we find out about cedar labs'); secs = time.monotonic() - start
        told('260' in (said or '') and secs <= FAST, f'she answers from it in {secs:.2f} s with 300 notes, the most allowed is {FAST} s: {said or "nothing"}')
        start = time.monotonic(); there = '260' in atticus.know_context('who runs cedar labs'); secs = time.monotonic() - start
        told(there and secs <= .1, f'looking through the notes adds {secs:.3f} s to other requests, the most allowed is 0.1 s')
        return 1 if failed else 0


if __name__ == '__main__': sys.exit(main())
