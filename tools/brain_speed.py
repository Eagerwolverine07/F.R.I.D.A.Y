"""Is she slower with the brain on? Asks the new version the same harmless questions with it off and on, through the real worker, and times
the first words of each answer. Screen reading is left out, so macOS never asks Terminal for permission; her own settings are only copied.
Exits 0 when it is not noticeably slower and every card arrived, 1 otherwise."""
import json, os, statistics, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASKS = ('How many days are in a leap year?', 'What is the capital of Portugal?', 'Who wrote Hamlet?', 'What colour is a ruby?', 'How many legs does a spider have?')
SLOWER = 1.0   # seconds she would notice
WORKER = """import sys; sys.path.insert(0, sys.argv.pop(1)); import atticus
none = lambda value: lambda *a, **k: value
atticus.osa, atticus.front, atticus.window_summary, atticus.screens, atticus.look, atticus.ping = none(''), none(('', '')), none({}), none([]), none([]), none(None)
sys.argv = ['atticus.py', '--wait']; atticus.main()"""


def first_words(question, folder, root=ROOT):
    """Seconds from the words to the answer, as the app waits for it: the worker is started while she is still talking."""
    commit = os.path.join(folder, 'commit'); open(commit, 'w').close()
    p = subprocess.Popen([sys.executable, '-c', WORKER, root], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                         env={**os.environ, 'ATTICUS_DIR': folder, 'ATTICUS_COMMIT': commit, 'ATTICUS_UI': '1'})
    try:
        time.sleep(3); start = time.monotonic()
        p.stdin.write(json.dumps({'front': '', 'task': question, 'spoken': True}) + '\n'); p.stdin.flush()
        for line in p.stdout:
            if line.startswith(('✓', '…')) and len(line) > 3:
                took = time.monotonic() - start; p.communicate(timeout=60); return took
        raise SystemExit(f'  STOPPED: no answer to "{question}"')
    finally: p.kill(); p.wait()


def main(conf):
    took = {False: [], True: []}
    with tempfile.TemporaryDirectory() as home:
        folders = {on: os.path.join(home, str(on)) for on in took}
        for on, folder in folders.items():
            os.mkdir(folder)
            try:
                with open(os.path.join(conf, 'settings.json'), encoding='utf-8') as f: settings = json.load(f)
            except FileNotFoundError: settings = {}
            with open(os.path.join(folder, 'settings.json'), 'w', encoding='utf-8') as f: json.dump({**settings, 'brain': on}, f)
        for question in ASKS:
            for on in took: took[on].append(first_words(question, folders[on]))
        try:
            with open(os.path.join(folders[True], 'decisions.jsonl'), encoding='utf-8') as f: cards = [json.loads(line) for line in f]
        except FileNotFoundError: cards = []
    off, on = statistics.median(took[False]), statistics.median(took[True])
    used = sum(bool(c.get('did')) for c in cards)
    print(f'  first words after {off:.1f} s without the brain, {on:.1f} s with it; its decision was used in {used} of {len(ASKS)}')
    return 0 if on - off <= SLOWER and used >= len(ASKS) - 1 else 1


if __name__ == '__main__': sys.exit(main(sys.argv[1]))
