"""Did she get faster? Asks the installed version and the new one the same harmless questions in turn and times the first words of each answer.
Nothing is said, no screen is read, and her own settings are only copied. Exits 1 when the new one is slower or its brain did not answer."""
import json, os, statistics, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tools.brain_speed import ASKS, first_words

SLOWER = .3   # seconds: less than that is the network, not her


def main(installed, conf):
    took = {installed: [], ROOT: []}
    with tempfile.TemporaryDirectory() as home:
        folders = {root: os.path.join(home, name) for root, name in ((installed, 'before'), (ROOT, 'now'))}
        for folder in folders.values():
            os.mkdir(folder)
            try:
                with open(os.path.join(conf, 'settings.json'), encoding='utf-8') as f: settings = json.load(f)
            except FileNotFoundError: settings = {}
            with open(os.path.join(folder, 'settings.json'), 'w', encoding='utf-8') as f: json.dump({**settings, 'brain': True}, f)
        for question in ASKS:
            for root in took: took[root].append(first_words(question, folders[root], root))
        try:
            with open(os.path.join(folders[ROOT], 'decisions.jsonl'), encoding='utf-8') as f: used = sum(bool(json.loads(line).get('did')) for line in f)
        except FileNotFoundError: used = 0
    before, now = (statistics.median(took[root]) for root in (installed, ROOT))
    print(f'  first words of an answer: before {before:.1f} s, now {now:.1f} s; the brain decided in {used} of {len(ASKS)}')
    return 0 if now - before <= SLOWER and used >= len(ASKS) - 1 else 1


if __name__ == '__main__': sys.exit(main(*sys.argv[1:]))
