"""Do the Done notes work with the Claude on this Mac? One tiny made-up job for real, a correction, then a job like it: the second must follow the
correction without being told. Also times looking through 300 notes. Everything happens in a folder of its own. Exits 0 when it worked, 1 otherwise."""
import json, os, sys, tempfile, time

FIRST, CORRECTION, SECOND = 'Write a one-line birthday message for a colleague', 'I wanted it to end with the word Marigold', 'Write a one-line birthday message for a neighbor'
MOST = .25   # seconds the look may add to a request


def main(limit=60):
    with tempfile.TemporaryDirectory() as folder:
        os.environ['ATTICUS_DIR'] = folder
        for name in ('ATTICUS_ASK', 'ATTICUS_AGENT', 'ATTICUS_UI'): os.environ.pop(name, None)
        with open(os.path.join(folder, 'settings.json'), 'w') as f: json.dump({'agentUserTools': False}, f)
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import atticus
        manager, failed = atticus.Agents(emit=lambda event: None), 0
        def told(good, text):
            nonlocal failed; failed += not good; print(f'  {"PASS" if good else "FAIL"}  {text}')
        def wait(row):
            start = time.monotonic()
            while row['status'] in ('offered', 'queued', 'running') and time.monotonic() - start < limit: manager.tick(); time.sleep(.1)
            with manager.lock: return row   # it says done a moment before the note is written
        def job(text):
            row = manager.prepare({'title': text, 'brief': text, 'request': text, 'context': '', 'accepted': True}); manager.start(row['id']); return wait(row)
        try:
            row = job(FIRST); manager.command({'action': 'followup', 'id': row['id'], 'text': CORRECTION}); wait(row)
            notes = os.listdir(atticus.DONE) if os.path.isdir(atticus.DONE) else []
            text = atticus.read_note(os.path.join(atticus.DONE, notes[0])) if notes else ''
            told(len(notes) == 1 and '**Result:**' in text and CORRECTION in text, 'the first job left one note, with the correction in it' if text else f'no note was written ({row["status"]}: {row.get("step")})')
            for other in (atticus.MEMORY, atticus.ME_FILE):   # she may also have saved it as a rule; only the note may help the second one
                if os.path.exists(other): os.remove(other)
            second = job(SECOND); said = second.get('result') or ''
            told(second['status'] == 'done' and 'marigold' in said.lower(), 'the second job followed the correction without being told: ' + ' '.join((said or second.get('step') or '').split())[:120] + ('' if second['status'] == 'done' else f' ({second["status"]}: {second.get("step")})'))
            for n in range(300): atticus.write_note(os.path.join(atticus.DONE, f'Filler {n}.md'), f'# Filler {n}\n\n**You asked:** compare some thing number {n} with another\n\n**Result:** done\n')
            def look(): start = time.monotonic(); atticus.done_context(SECOND); return time.monotonic() - start
            secs = min(look() for _ in range(5))   # the agents above are still closing down
            told(secs <= MOST, f'looking through 300 notes takes {secs:.2f} s, the most allowed is {MOST} s')
            return 1 if failed else 0
        finally: manager.close()


if __name__ == '__main__': sys.exit(main())
