"""Makes the real recap for every saved meeting that has none yet, on this Mac, and checks it. Run by the installer.
meeting_recap_try.py <the app's Resources folder>. Prints counts only: the report is read by others. Exits 1 when a recap could not be made."""
import os, sys, time


def main():
    for name in ('ATTICUS_ASK', 'ATTICUS_AGENT', 'ATTICUS_COMMIT', 'ATTICUS_LIVE'): os.environ.pop(name, None)
    sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
    import atticus
    if not atticus.pref('meetingSummary', True) or atticus.client() != 'claude': print('  NOT CHECKED recaps: AI meeting summaries are off in Settings'); return 0
    failed, meetings = 0, atticus.meeting_list()
    if not meetings: print('  NOT CHECKED recaps: there is no saved meeting to try'); return 0
    for n, row in enumerate(reversed(meetings), 1):
        start, m = time.monotonic(), atticus.meeting_read(row['id'])
        said, mine = m['revision'][0], sum(bool(r.get('mic')) for r in m['transcript'])
        if m['transcript'] and m['ended']: m = atticus.meeting_finish(row['id'])
        good = m['summary'] and m['summary_source'] != 'local'
        if not m['transcript'] or not m['ended']: print(f'  NOT CHECKED meeting {n}: nothing was said in it, or it is still going'); continue
        failed += not good
        print(f'  {"PASS" if good else "FAIL"}  meeting {n} of {len(meetings)}: {said - len(m["transcript"])} of {said} lines were the call coming back through the microphone, {mine} are yours; ' +
              (f'recap of {len(m["summary"].split())} words with {len(m["action_items"])} tasks, {time.monotonic() - start:.0f} s' if good else 'no recap could be made'), flush=True)
    return 1 if failed else 0


if __name__ == '__main__': sys.exit(main())
