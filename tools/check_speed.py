"""Is checking before "done" quick and right on this Mac? Reads the calendar a few times (never changes it, prints no event), looks up a small
test file, and holds two made-up answers against a made-up request. Exits 0 when it is, 1 otherwise."""
import json, os, statistics, subprocess, sys, tempfile, time
from datetime import datetime, timedelta

MOST = 1.0   # seconds a look back may add to a calendar change
REQUEST = 'Look at the gyms near Porter Square, give me the monthly price of Planet Fitness, YMCA and Rock Spot, tell me which one opens earliest, and pick one under $60'
WHOLE = ('Go with Planet Fitness at $25 a month.\n- Planet Fitness: $25, opens at 5 AM, the earliest of the three\n- YMCA: $58, opens at 5:30 AM\n- Rock Spot: $92, opens at 10 AM, over your $60')
CUT = 'Go with Planet Fitness at $25 a month.\n- Planet Fitness: $25, opens at 5 AM, the earliest\n- Rock Spot: $92, opens at 10 AM, over your $60'


def opened(app, asked, timeout=20):
    """The same read, started by macOS itself: from a Terminal window the calendar belongs to Terminal, not to her."""
    with tempfile.TemporaryDirectory() as d:
        with open(d + '/in', 'w') as f: json.dump(asked, f)
        open(d + '/out', 'w').close()
        subprocess.run(['open', '-n', '-g', '-W', '--stdin', d + '/in', '--stdout', d + '/out', app.split('/Contents/')[0], '--args', '--calendar'], timeout=timeout, check=True)
        with open(d + '/out') as f: return json.load(f)


def calendar_speed(atticus):
    now = datetime.now().astimezone(); asked = {'action': 'list', 'from': now.isoformat(), 'to': (now + timedelta(hours=1)).isoformat()}
    for how, read in (('', lambda: atticus.calendar_backend(asked)), (' (with macOS opening her, so really a bit less)', lambda: opened(atticus.APP, asked))):
        secs = []
        try:
            for _ in range(6):
                start = time.monotonic(); answer = read(); secs.append(time.monotonic() - start)
                if 'events' not in answer: raise ValueError(answer.get('need') and 'no permission from here' or answer.get('error'))
            return statistics.median(secs[1:]), how   # the first one wakes the calendar up
        except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError) as error: why = f'{type(error).__name__}: {error}'
    return None, why


def main():
    os.environ['ATTICUS_DIR'] = folder = tempfile.mkdtemp()
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import atticus
    failed = 0
    def told(good, text):
        nonlocal failed; failed += not good; print(f'  {"PASS" if good else "FAIL"}  {text}')
    secs, note = calendar_speed(atticus)
    if secs is None: told(False, f'the calendar could not be read here ({note[:150]}), so its speed is unknown')
    else: told(secs <= MOST, f'looking at the calendar again takes {secs:.2f} s{note}, the most allowed is {MOST:.0f} s')
    path = os.path.join(folder, 'small test.txt')
    with open(path, 'w') as f: f.write('x')
    start = time.monotonic(); right = atticus.lost_files(f'Saved to {path}.') == [] and atticus.lost_files('Saved to ~/no-such-folder/small.txt.') == ['~/no-such-folder/small.txt']
    told(right, f'a file that is there and one that is not, told apart in {time.monotonic() - start:.3f} s')
    for answer, good, name in ((WHOLE, lambda m: m == [], 'a complete answer goes through'), (CUT, bool, 'an answer with a part missing is caught')):
        start = time.monotonic(); missing = atticus.big_missing(REQUEST, answer)
        told(good(missing), f'{name} ({time.monotonic() - start:.1f} s, in the background)' + ('' if good(missing) else f': it said {missing}'))
    return 1 if failed else 0


if __name__ == '__main__': sys.exit(main())
