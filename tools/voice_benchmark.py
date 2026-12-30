"""Her own voice, with the hint words the app uses now against the same list with new words of hers in front: she reads, and both show
at once what they heard. Her words and sentences come in a file, never from here: this repo is public. Recordings stay in
~/.config/atticus/benchmark. Exits 0 when the new words are no worse, 1 when they are, 3 when the test could not run."""
import difflib, json, os, re, socket, subprocess, sys, time


def words(text):
    return re.sub(r'[^a-z0-9 ]', '', text.lower()).split()


def right(said, heard):
    return sum(b.size for b in difflib.SequenceMatcher(None, words(said), words(heard), autojunk=False).get_matching_blocks())


def caught(key, heard):
    said = f" {' '.join(words(heard))} "
    return any(f" {' '.join(words(k))} " in said for k in key.split('|'))   # a name split in two is a miss; fine spellings follow a |


def names(swift, playlists, hers=()):
    """The app's hint words in its order (`hints` in Atticus.swift), so a test hears what the app would."""
    fixed = re.search(r'all \+= \[Prefs\.str\("wakeWordName"\), (.*?)\]', swift, re.S).group(1)
    return list(dict.fromkeys([*hers, 'Atticus', *re.findall(r'"([^"]+)"', fixed), *playlists[:40]]))


def hints(swift, playlists, hers=()):
    return ', '.join(names(swift, playlists, hers))[:600]


def verdict(before, after):
    """(words right, key words caught): new words may cost at most two other words overall, and no key word."""
    return after[1] >= before[1] and after[0] >= before[0] - 2


def whisper(port, wav, prompt):
    out = subprocess.run(['curl', '-s', '-m', '60', '-F', f'file=@{wav}', '-F', 'language=en', '-F', 'temperature=0', '-F', 'response_format=json',
                          '--form-string', f'prompt={prompt}', f'http://127.0.0.1:{port}/inference'], capture_output=True, text=True).stdout
    return ' '.join(json.loads(out)['text'].split())


def main(recorder, conf, model, swift, plan):
    """plan: a JSON file, {"words": [new words], "read": [[sentence, key word], ...]}."""
    plan = json.load(open(plan)); source = open(swift).read(); read = plan['read']
    mine = json.load(open(os.path.join(conf, 'settings.json'))).get('dictateWords') or []
    try: lists = [p['name'] for p in json.load(open(os.path.join(conf, 'spotify-playlists.json')))]
    except (OSError, ValueError, KeyError, TypeError): lists = []
    prompts = {'before': hints(source, lists, mine), 'after': hints(source, lists, [*mine, *plan['words']])}
    folder = os.path.join(conf, 'benchmark')
    os.makedirs(folder, mode=0o700, exist_ok=True); os.chmod(folder, 0o700)
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
    server = subprocess.Popen(['whisper-server', '-m', model, '--host', '127.0.0.1', '--port', str(port), '-nt'],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    total, rows = {name: [0, 0] for name in prompts}, []
    try:
        for _ in range(60):
            if subprocess.run(['curl', '-s', '-o', '/dev/null', '-m', '1', f'http://127.0.0.1:{port}/']).returncode == 0: break
            time.sleep(1)
        for i, (said, key) in enumerate(read, 1):
            wav = os.path.join(folder, f'words-{i}.wav')
            print(f'\n{i} of {len(read)}.  Read aloud:   {said}', flush=True)
            time.sleep(1.5)
            for _ in range(3):
                code = subprocess.run([recorder, 'record', wav]).returncode
                if code != 2: break
                print('  once more', flush=True)
            if code: print('  FAIL  nothing was recorded'); return 3
            row = {'said': said}
            for name, prompt in prompts.items():
                row[name] = heard = whisper(port, wav, prompt); got = caught(key, heard)
                total[name] = [total[name][0] + right(said, heard), total[name][1] + got]
                print(f'  {name:7}{"ok   " if got else "WRONG"}  {heard or "(nothing)"}', flush=True)
            rows.append(row)
    except (ValueError, KeyError) as e:
        print(f'  FAIL  Whisper did not answer: {e}'); return 3
    finally:
        server.kill(); server.wait()
    with open(os.path.join(folder, 'words-results.json'), 'w') as f: json.dump(rows, f, indent=1)
    said = sum(len(words(t)) for t, _ in read)
    print('\nScore with your voice')
    for name, (got, keys) in total.items(): print(f'  {name:7}{keys} of {len(read)} key words caught, {100 * got / said:.0f}% of all words')
    return 0 if verdict(total['before'], total['after']) else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
