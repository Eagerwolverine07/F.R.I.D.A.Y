"""Her own voice, hearing as installed against hearing with the fix: she reads, and both show at once what they heard and whether
it would start the resume agent. Hints and matching come from the two real versions. Recordings stay in ~/.config/atticus/benchmark.
Exits 0 when the fix is no worse, 1 when it is worse, 3 when the test could not run."""
import difflib, importlib.util, json, os, re, socket, subprocess, sys, time

# (what she reads, whether it must start the resume agent)
SENTENCES = [('Tailor my resume for this role', True), ('Can you tailor my resume to this job', True), ('Tailor my resume', True),
             ('Tailor my resume according to this job description', True), ('Can you tailor my resume for the role on my screen', True),
             ('Tailor my resume for this role', True), ('Open my resume', False), ('Tell her my resume is ready', False),
             ('Check my Grafana dashboard', False), ('Search AlphaSense for this company', False)]


def words(text):
    return re.sub(r'[^a-z0-9 ]', '', text.lower()).split()


def right(said, heard):
    return sum(b.size for b in difflib.SequenceMatcher(None, words(said), words(heard), autojunk=False).get_matching_blocks())


def hints(swift, playlists):
    """The words the app hands Whisper, read out of its own source, so the test hears what the app would."""
    fixed = re.search(r'all \+= \[Prefs\.str\("wakeWordName"\), (.*?)\]', swift, re.S).group(1)
    return ', '.join(['Atticus', *re.findall(r'"([^"]+)"', fixed), *playlists[:40]])[:600]


def resume_ask(path):
    spec = importlib.util.spec_from_file_location('version_' + str(abs(hash(path))), path)
    path_before = os.environ['PATH']
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    os.environ['PATH'] = path_before   # atticus.py sets its own while loading; the test must keep finding whisper-server
    return m.RESUME_ASK


def verdict(before, after):
    """(words right, resume asks caught, wrong starts): the fix may lose at most two words overall and nothing else."""
    return after[1] >= before[1] and after[2] <= before[2] and after[0] >= before[0] - 2


def whisper(port, wav, prompt):
    out = subprocess.run(['curl', '-s', '-m', '60', '-F', f'file=@{wav}', '-F', 'language=en', '-F', 'temperature=0', '-F', 'response_format=json',
                          '--form-string', f'prompt={prompt}', f'http://127.0.0.1:{port}/inference'], capture_output=True, text=True).stdout
    return ' '.join(json.loads(out)['text'].split())


def main(recorder, folder, model, old, new):
    """old and new are folders that each hold one version's Atticus.swift and atticus.py."""
    try: lists = [p['name'] for p in json.load(open(os.path.join(os.path.dirname(folder), 'spotify-playlists.json')))]
    except (OSError, ValueError, KeyError, TypeError): lists = []
    versions = {name: (hints(open(os.path.join(d, 'Atticus.swift')).read(), lists), resume_ask(os.path.join(d, 'atticus.py')))
                for name, d in (('before', old), ('after', new))}
    os.makedirs(folder, mode=0o700, exist_ok=True); os.chmod(folder, 0o700)
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
    server = subprocess.Popen(['whisper-server', '-m', model, '--host', '127.0.0.1', '--port', str(port), '-nt'],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    total, rows = {name: [0, 0, 0] for name in versions}, []
    try:
        for _ in range(60):
            if subprocess.run(['curl', '-s', '-o', '/dev/null', '-m', '1', f'http://127.0.0.1:{port}/']).returncode == 0: break
            time.sleep(1)
        for i, (said, start) in enumerate(SENTENCES, 1):
            wav = os.path.join(folder, f'resume-{i}.wav')
            print(f'\n{i} of {len(SENTENCES)}.  Read aloud:   {said}', flush=True)
            time.sleep(1.5)
            for _ in range(3):
                code = subprocess.run([recorder, 'record', wav]).returncode
                if code != 2: break
                print('  once more', flush=True)
            if code: print('  FAIL  nothing was recorded'); return 3
            row = {'said': said}
            for name, (prompt, ask) in versions.items():
                heard = whisper(port, wav, prompt); starts = bool(ask.search(heard)); row[name] = heard
                total[name] = [a + b for a, b in zip(total[name], (right(said, heard), start and starts, starts and not start))]
                print(f'  {name:7}{"ok   " if starts == start else "WRONG"}  {heard or "(nothing)"}', flush=True)
            rows.append(row)
    except (ValueError, KeyError) as e:
        print(f'  FAIL  Whisper did not answer: {e}'); return 3
    finally:
        server.kill(); server.wait()
    with open(os.path.join(folder, 'resume-results.json'), 'w') as f: json.dump(rows, f, indent=1)
    asks, said = sum(s for _, s in SENTENCES), sum(len(words(t)) for t, _ in SENTENCES)
    print('\nScore with your voice')
    for name, (got, caught, wrong) in total.items():
        print(f'  {name:7}{caught} of {asks} resume asks caught, {wrong} wrong starts, {100 * got / said:.0f}% of words')
    return 0 if verdict(total['before'], total['after']) else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
