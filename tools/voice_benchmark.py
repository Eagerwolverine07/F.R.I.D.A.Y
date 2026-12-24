"""Her own voice against Apple, Whisper Turbo and base.en: she reads, each one's words and time show at once.
Recordings stay in ~/.config/atticus/benchmark. Nothing about the installed app or its settings changes."""
import difflib, json, os, re, socket, subprocess, sys, time

SENTENCES = [('Open the control room', ['control room']), ('Read the daily brief', ['daily brief']),
             ('Tailor my resume for this role', ['tailor', 'role']), ('Check my Grafana dashboard', ['grafana']),
             ('Connect Deepgram', ['deepgram']), ('Search AlphaSense for this company', ['alphasense']),
             ('Play some music on Spotify', ['spotify']), ('What is the weather going to be tomorrow', ['weather', 'tomorrow']),
             ('Check my calendar for tomorrow', ['calendar', 'tomorrow']), ('Brief me', ['brief me'])]
HINTS = 'F.R.I.D.A.Y, Deepgram, AlphaSense, Grafana, Spotify, resume, role, Control Room, daily brief'


def words(text):
    return re.sub(r"[^a-z0-9 ]", '', text.lower().replace("what's", 'what is')).split()


def score(said, keys, heard):
    """(words right, words said, names right, names asked)"""
    want, got = words(said), words(heard)
    right = sum(b.size for b in difflib.SequenceMatcher(None, want, got, autojunk=False).get_matching_blocks())
    flat = ''.join(got)
    return right, len(want), sum(k.replace(' ', '') in flat for k in keys), len(keys)


def server(model):
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
    proc = subprocess.Popen(['whisper-server', '-m', model, '--host', '127.0.0.1', '--port', str(port), '-nt'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        if subprocess.run(['curl', '-s', '-o', '/dev/null', '-m', '1', f'http://127.0.0.1:{port}/']).returncode == 0: break
        time.sleep(1)
    return proc, port


def whisper(port, wav):
    out = subprocess.run(['curl', '-s', '-m', '60', '-w', '\n%{time_total}', '-F', f'file=@{wav}', '-F', 'language=en', '-F', 'temperature=0',
                          '-F', 'response_format=json', '-F', f'prompt={HINTS}', f'http://127.0.0.1:{port}/inference'],
                         capture_output=True, text=True).stdout
    body, took = out.rsplit('\n', 1)
    return float(took), ' '.join(json.loads(body)['text'].split())


def apple(tool, wav):
    out = subprocess.run([tool, 'apple', wav], capture_output=True, text=True, timeout=120, env={**os.environ, 'HINTS': HINTS})
    if out.returncode: raise RuntimeError(out.stderr.strip()[-300:] or 'Apple hearing failed')
    took, text = out.stdout.rstrip('\n').split('\t', 1)
    return float(took), text


def main(tool, folder, turbo, base):
    os.makedirs(folder, mode=0o700, exist_ok=True); os.chmod(folder, 0o700)
    servers, failed, rows = [], 0, []
    try:
        engines = {'Apple': lambda wav: apple(tool, wav)}
        for name, model in (('Turbo', turbo), ('base.en', base)):
            proc, port = server(model); servers.append(proc)
            engines[name] = lambda wav, port=port: whisper(port, wav)
        total = {name: [0, 0, 0, 0, 0.0, 0] for name in engines}
        for i, (said, keys) in enumerate(SENTENCES, 1):
            wav = os.path.join(folder, f'{i}.wav')
            print(f'\n{i} of {len(SENTENCES)}.  Read aloud:   {said}', flush=True)
            time.sleep(1.5)
            for again in (True, False):
                code = subprocess.run([tool, 'record', wav]).returncode
                if code != 2 or not again: break
                print('  once more', flush=True)
            if code == 3: return 3
            if code:
                print('  FAIL  nothing recorded for this one'); failed += 1; continue
            row = {'said': said}
            for name, hear in engines.items():
                try: took, heard = hear(wav)
                except Exception as e:
                    print(f'  FAIL  {name}: {e}'); failed += 1; continue
                got = score(said, keys, heard); row[name] = [round(took, 2), heard]
                total[name] = [a + b for a, b in zip(total[name], (*got, took, 1))]
                print(f'  {name:8}{took:5.1f} s  {"ok " if got[0] == got[1] else "   "}{heard or "(nothing)"}', flush=True)
            rows.append(row)
    finally:
        for p in servers: p.kill(); p.wait()
    with open(os.path.join(folder, 'results.json'), 'w') as f: json.dump(rows, f, indent=1)
    print('\nScore with your voice')
    for name, (right, said, names, asked, took, n) in total.items():
        if not n: print(f'  {name:8}heard nothing'); failed += 1; continue
        print(f'  {name:8}{100 * right / said:3.0f}% of words, {names} of {asked} names, {took / n:.1f} s each')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
