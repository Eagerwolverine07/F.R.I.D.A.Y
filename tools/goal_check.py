"""Do goals work with the Claude on this Mac? One made-up goal from the user's words to its last step, for real, in a folder of its own.
Also times "where were we?" with forty goals. Exits 0 when it all worked, 1 otherwise."""
import json, os, sys, tempfile, time

FAST = .5   # seconds "where were we?" may take


def main(limit=75):
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(ATTICUS_DIR=folder, ATTICUS_UI='1')   # ATTICUS_UI: a step only starts where there is something to run it in
        for name in ('ATTICUS_ASK', 'ATTICUS_AGENT', 'ATTICUS_COMMIT'): os.environ.pop(name, None)
        with open(os.path.join(folder, 'settings.json'), 'w') as f: json.dump({'agentUserTools': False}, f)
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import atticus
        manager, failed = atticus.Agents(emit=lambda event: None), 0
        def told(good, text):
            nonlocal failed; failed += not good; print(f'  {"PASS" if good else "FAIL"}  {" ".join(text.split())[:230]}')
        def say(words):
            start, thinking = time.monotonic(), atticus.goal_think(words)
            said, brief = atticus.goal_answer(thinking) or ('', None)
            why = '' if said or not thinking else ' ' + str(thinking[1].get('why'))
            return said, brief, f'({time.monotonic() - start:.1f} s) {said or "nothing"}{why}'
        try:
            said, brief, how = say('my goal is to pick a present for a neighbor, first compare tea and coffee in one sentence, then I buy the present')
            found = atticus.goals()
            told(len(found) == 1 and len(found[0]['steps']) >= 2 and brief is not None, 'a goal in your words became a note, and she starts the first step: ' + how)
            if brief:
                row = manager.prepare(brief); manager.start(row['id']); start = time.monotonic()
                while row['status'] in ('offered', 'queued', 'running') and time.monotonic() - start < limit: manager.tick(); time.sleep(.1)
                with manager.lock: ended = row['status']   # it says done a moment before the note is written
                now = atticus.goals()
                told(bool(now) and [s['done'] for s in now[0]['steps']][0], f'the first step was done in {time.monotonic() - start:.0f} s and ticked itself: {ended}, {row.get("summary") or row.get("step")}')
            said, _, how = say("I've bought the present")
            now = atticus.goals()
            told('Ticked off' in said and (not now or any(s['done'] and re_buy(s['text']) for s in now[0]['steps'])), 'a step you did yourself is ticked when you say so: ' + how)
            _, _, how = say('how many goals does Messi have'); told(how.endswith('nothing') and len(os.listdir(atticus.GOALS)) == 1, 'a goal in sport is not taken for yours')
            for n in range(40): atticus.goal_new(f'Filler {n}', None, [('One', False), ('Two', False)])
            start = time.monotonic(); said = atticus.quick_goal('where were we'); secs = time.monotonic() - start
            told(bool(said) and secs <= FAST, f'"where were we?" is answered in {secs:.2f} s with 40 goals, the most allowed is {FAST} s')
            return 1 if failed else 0
        finally: manager.close()


def re_buy(text): return 'buy' in text.lower() or 'purchase' in text.lower()


if __name__ == '__main__': sys.exit(main())
