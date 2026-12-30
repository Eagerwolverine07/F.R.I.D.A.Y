"""Which ear hears her best? Plays the recordings she already made (~/.config/atticus/benchmark, what she said is written beside them)
to every speech model on this Mac, once as they are and once quieter with room noise, since that is where they come apart. No talking.
Asks Whisper exactly as the app does. Writes the winner to a file. Exits 0 with a winner, 3 when the test could not run."""
import array, json, os, random, re, socket, subprocess, sys, time, wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from voice_benchmark import names as hint_names, words

SLOWEST = 2.5   # seconds a model may take over one request; more, and she feels broken
CLOSE = 3       # this many words apart is luck: the quicker model wins


def prompt(names):
    """Whisper.prompt in Atticus.swift, again (a test holds the two together)."""
    line = ''
    for hint in names:
        said = ' '.join(''.join(c for c in hint if c.isalpha() or c.isdecimal() or c in " .'’&-").split())
        if '#' in hint or not said or len(said) > 30 or len(line) + len(said) + 2 > 600: continue
        line += (', ' if line else '') + said
    return line


def wrong(said, heard):
    """Words to change, add or take out. She read some sentences twice in one recording, so a whole repeat is no mistake."""
    want, got = words(said.replace('-', '')), words(heard.replace('-', ''))
    for n in (2, 3):
        part = got[:len(got) // n]
        if part and part * n == got: got = part; break
    row = list(range(len(got) + 1))
    for i, w in enumerate(want, 1):
        last, row = row, [i]
        for j, g in enumerate(got, 1): row.append(min(last[j] + 1, row[-1] + 1, last[j - 1] + (w != g)))
    return row[-1]


def recordings(folder):
    out = []
    for name, start in (('results', ''), ('resume-results', 'resume-'), ('words-results', 'words-')):
        try: rows = json.load(open(os.path.join(folder, name + '.json')))
        except (OSError, ValueError): continue
        out += [(wav, r['said']) for i, r in enumerate(rows, 1) if os.path.exists(wav := os.path.join(folder, f'{start}{i}.wav'))]
    return out


def harder(wav, to):
    """The same words from further away: half as loud, with a steady hiss about a quarter of that."""
    with wave.open(wav) as f: kind, sound = f.getparams(), array.array('h', f.readframes(f.getnframes()))
    rng = random.Random(1)   # the same hiss every time, so two runs can be compared
    with wave.open(to, 'w') as f:
        f.setparams(kind); f.writeframes(array.array('h', (max(-32768, min(32767, int(v / 2 + rng.gauss(0, 200)))) for v in sound)).tobytes())


def ask(port, wav, names, once=True):
    began = time.time()
    got = subprocess.run(['curl', '-s', '-m', '60', '-F', f'file=@{wav}', '-F', 'language=en', '-F', 'temperature=0', '-F', 'response_format=verbose_json',
                          *(['-F', 'no_language_probabilities=true'] if once else []), '--form-string', f'prompt={names}', f'http://127.0.0.1:{port}/inference'],
                         capture_output=True, text=True)
    took, said = time.time() - began, json.loads(got.stdout)
    return took, ' '.join(''.join(s['text'] for s in said['segments'] if s.get('no_speech_prob', 0) < 0.6).split())


class Whisper:
    def __init__(self, model):
        s = socket.socket(); s.bind(('127.0.0.1', 0)); self.port = s.getsockname()[1]; s.close()
        self.proc = subprocess.Popen(['whisper-server', '-m', model, '--host', '127.0.0.1', '--port', str(self.port), '-nt'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            if self.proc.poll() is not None: raise RuntimeError('whisper-server stopped at once')
            if subprocess.run(['curl', '-s', '-o', '/dev/null', '-m', '1', f'http://127.0.0.1:{self.port}/']).returncode == 0: return
            time.sleep(1)
        self.close(); raise RuntimeError('whisper-server never answered')

    def close(self): self.proc.kill(); self.proc.wait()


def best(scores, now):
    """scores: {name: (wrong words, seconds each)}. The fewest wrong words among those quick enough; within CLOSE, the quickest."""
    quick = {n: s for n, s in scores.items() if s[1] <= SLOWEST or n == now}
    least = min(s[0] for s in quick.values())
    if now in quick and quick[now][0] <= least + CLOSE: return now   # nothing is clearly better: leave her as she is
    return min((n for n in quick if quick[n][0] <= least + CLOSE), key=lambda n: quick[n][1])


def main(conf, swift, apple, scratch, winner, now, *models):
    """apple: the built apple_hears.swift. models: name=file pairs. now: the one she uses today."""
    clips = recordings(os.path.join(conf, 'benchmark'))
    if len(clips) < 10: print(f'  FAIL  only {len(clips)} recordings of your voice were found'); return 3
    try: lists = [p['name'] for p in json.load(open(os.path.join(conf, 'spotify-playlists.json')))]
    except (OSError, ValueError, KeyError, TypeError): lists = []
    try: more = sorted(json.load(open(os.path.join(conf, 'skills.json'))))
    except (OSError, ValueError, TypeError): more = []
    for apps in ('~/Applications', '/Applications', '/System/Applications', '/System/Applications/Utilities'):
        try: more += [a[:-4] for a in os.listdir(os.path.expanduser(apps)) if a.endswith('.app')]
        except OSError: pass
    names = list(dict.fromkeys([*hint_names(open(swift).read(), lists, json.load(open(os.path.join(conf, 'settings.json'))).get('dictateWords') or []), 'unc', *more]))
    told = prompt(names)
    plays = list(clips)
    for i, (wav, said) in enumerate(clips):
        harder(wav, to := os.path.join(scratch, f'far-{i}.wav')); plays.append((to, said))
    total, scores, rows = sum(len(words(said.replace('-', ''))) for _, said in plays), {}, {}
    print(f'  {len(clips)} recordings of you, each also played quieter with room noise: {total} words\n')

    def count(name, heard):
        if len(heard) != len(plays): raise RuntimeError(f'answered {len(heard)} of {len(plays)}')
        misses = [wrong(said, text) for (_, said), (_, text) in zip(plays, heard)]
        scores[name] = (sum(misses), sum(t for t, _ in heard) / len(heard))
        rows[name] = [{'said': said, 'heard': text, 'wrong': m, 'noisy': i >= len(clips)} for i, ((_, said), (_, text), m) in enumerate(zip(plays, heard, misses))]
        half = sum(misses[:len(clips)])
        print(f'  {name:9} {100 * (1 - sum(misses) / total):3.0f}% of words right   ({half} wrong as recorded, {sum(misses) - half} with noise)   {scores[name][1]:.1f} s each', flush=True)

    def by_apple():
        out = subprocess.run([apple, *(w for w, _ in plays)], capture_output=True, text=True, timeout=600, env={**os.environ, 'HINTS': ', '.join(names)})
        if out.returncode: raise RuntimeError(out.stderr.strip()[-200:] or 'Apple hearing failed')
        return [(float(t), text) for t, _, text in (line.partition('\t') for line in out.stdout.splitlines())]

    def by_whisper(model):
        ear = Whisper(model)
        try:
            ask(ear.port, plays[0][0], told)   # the first one pays for loading
            return [ask(ear.port, wav, told) for wav, _ in plays]
        finally: ear.close()

    for name, hear in [('apple', by_apple), *((n, lambda m=m: by_whisper(m)) for n, _, m in (x.partition('=') for x in models))]:
        try: count(name, hear())
        except (RuntimeError, ValueError, KeyError, OSError, subprocess.TimeoutExpired) as e: print(f'  NOT CHECKED  {name}: {type(e).__name__} {str(e)[:200]}', flush=True)
    with open(os.path.join(conf, 'benchmark', 'hearing-check.json'), 'w') as f: json.dump({'scores': scores, 'rows': rows}, f, indent=1, ensure_ascii=False)
    if now not in scores or len(scores) < 2: print('  FAIL  there was nothing to compare her hearing with'); return 3
    pick = best(scores, now)
    with open(winner, 'w') as f: f.write(pick)
    print(f'\n  Best for you: {pick}' + (' (the one you have)' if pick == now else f', {scores[now][0]} wrong words before, {scores[pick][0]} now'))
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
