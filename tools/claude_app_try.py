"""One real try in the Claude app on this Mac: a made-up request is reworded, filled into a new chat, looked at, and sent. Run by the installer, after the install.
claude_app_try.py <the app's Resources folder>. Exits 1 when something is wrong. What Terminal is not allowed to look at is said as NOT CHECKED, never as passed.
Prints nothing else that is on the screen: the window also shows the user's own chats."""
import json, os, plistlib, re, subprocess, sys, tempfile, time

SAID = "open claude and prompt this is a test from Friday's installer, um, just answer with the names of the four seasons, nothing else"
LABEL = 'com.atticus.claude-try'


def by_launchd(app, args, folder):
    """The app's own hands. Started by macOS itself, so its own Accessibility permission counts and not Terminal's."""
    out, plist, target = os.path.join(folder, 'out'), os.path.join(folder, LABEL + '.plist'), f'gui/{os.getuid()}'
    open(out, 'w').close()
    with open(plist, 'wb') as f:
        plistlib.dump({'Label': LABEL, 'ProgramArguments': [app, *args], 'RunAtLoad': True, 'StandardOutPath': out, 'StandardErrorPath': out,
                       'EnvironmentVariables': {'ATTICUS_HANDS_STATE': os.path.join(folder, 'hands.json')}}, f)
    subprocess.run(['launchctl', 'bootout', f'{target}/{LABEL}'], capture_output=True)
    try:
        r = subprocess.run(['launchctl', 'bootstrap', target, plist], capture_output=True, text=True, timeout=15)
        if r.returncode: return f'macOS did not start it: {r.stderr.strip()[:120]}'
        for _ in range(40):
            time.sleep(.25)
            with open(out) as f: said = f.read()
            if said.strip(): time.sleep(.25); return open(out).read()
        return 'no answer in 10 seconds'
    finally: subprocess.run(['launchctl', 'bootout', f'{target}/{LABEL}'], capture_output=True)


def main():
    resources, failed = sys.argv[1], 0
    def told(state, text):
        nonlocal failed; failed += state == 'FAIL'; print(f'  {state:<11} {" ".join(text.split())[:300]}', flush=True)
    with tempfile.TemporaryDirectory() as folder:
        os.environ['ATTICUS_DIR'] = folder
        for name in ('ATTICUS_ASK', 'ATTICUS_AGENT', 'ATTICUS_COMMIT', 'ATTICUS_LIVE'): os.environ.pop(name, None)
        sys.path.insert(0, resources); sys.dont_write_bytecode = True
        import atticus
        wrong = []; atticus.task_problem = wrong.append; asked = []; word = atticus.claude_prompt
        atticus.claude_prompt = lambda words: asked.append(word(words)) or asked[-1]
        start = time.monotonic(); said = atticus.quick_claude(SAID) or 'nothing'; prompt = asked[0] if asked else ''
        good = bool(prompt) and atticus.CLAUDE_FILLED in said and said.startswith('Your prompt')
        told('PASS' if good else 'FAIL', f'in {time.monotonic() - start:.1f} s she wrote "{prompt}" and said: {said} {" ".join(wrong)}')
        if not good: return 1
        letters = lambda text: re.sub(r'[^a-z]', '', text.lower()); want = letters(prompt)[:25]
        def seen():
            r = subprocess.run([atticus.APP, '--text', 'Claude', ''], capture_output=True, text=True, timeout=30); return letters(r.stdout)
        shown = ''
        for _ in range(8):   # the app may have to start first
            time.sleep(1.5); shown = seen()
            if want in shown: break
        told(*(('PASS', 'the prompt is in the Claude window') if want in shown else ('FAIL', 'the Claude window opened without the prompt in it') if shown
               else ('NOT CHECKED', 'Terminal may not look at the Claude window, so whether the prompt is in it is for your eyes')))
        looked = by_launchd(atticus.APP, ['--hands', 'see', atticus.CLAUDE_APP], folder)
        try:
            with open(os.path.join(folder, 'hands.json')) as f: field = str(json.load(f).get('focusIdentity', '')).split(':')[0]
        except (OSError, ValueError): field = None
        if field is None:
            told('NOT CHECKED', f'sending: her hands could not be tried from here ({looked.strip().splitlines()[0][:120] if looked.strip() else "no answer"}). Say "send it" with the prompt open to try it'); return failed > 0
        if want not in letters(looked) or field not in ('AXTextArea', 'AXTextField'):
            told('FAIL', f'sending: she cannot see the prompt in the text box (cursor in {field or "nothing"}, prompt seen: {want in letters(looked)}), so "send it" will ask you to press Return'); return 1
        pressed = by_launchd(atticus.APP, ['--hands', 'press', 'return'], folder); answer = ''
        for _ in range(12):
            time.sleep(1.5); answer = seen()
            if 'winter' in answer and 'summer' in answer: break
        if 'winter' in answer and 'summer' in answer: told('PASS', 'she pressed Return and Claude answered')
        elif 'Pressed' not in pressed: told('FAIL', f'she could not press Return: {pressed.strip()[:160]}')
        elif not answer: told('NOT CHECKED', 'she pressed Return; whether Claude answered could not be read from here')
        else: told('FAIL', 'she pressed Return but no answer came within 20 seconds')
    return 1 if failed else 0


if __name__ == '__main__': sys.exit(main())
