"""One real try in the Claude app on this Mac: a made-up request is reworded, filled into a new chat, looked at, and sent. Run by the installer, after the install.
claude_app_try.py <the app's Resources folder>. Exits 1 when something is wrong. What Terminal is not allowed to look at is said as NOT CHECKED, never as passed.
Prints nothing else that is on the screen: the window also shows the user's own chats."""
import json, os, plistlib, re, subprocess, sys, tempfile, time

SAID = "open claude and prompt this is a test from Friday's installer, um, just answer with the names of the four seasons, nothing else"
LABEL = 'com.atticus.claude-try'


def by_launchd(app, args, folder, receipt=None):
    """The app's own hands. Started by macOS itself, so its own Accessibility permission counts and not Terminal's."""
    out, plist, target = os.path.join(folder, 'out'), os.path.join(folder, LABEL + '.plist'), f'gui/{os.getuid()}'
    open(out, 'w').close()
    with open(plist, 'wb') as f:
        given = os.path.join(folder, 'in')
        with open(given, 'w') as g: g.write(json.dumps(receipt) if receipt else '')
        plistlib.dump({'Label': LABEL, 'ProgramArguments': [app, *args], 'RunAtLoad': True, 'StandardOutPath': out, 'StandardErrorPath': out, 'StandardInPath': given,
                       'EnvironmentVariables': {'ATTICUS_HANDS_STATE': os.path.join(folder, 'hands.json'), 'ATTICUS_HANDS_RECEIPT': '1' if receipt else '0'}}, f)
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
        looked, maps, looks, way = '', [], [], []
        def see(app):   # claude_send() itself is what gets tried; only the way to her hands differs
            nonlocal looked; looked = by_launchd(atticus.APP, ['--hands', 'see', app], folder)
            try:
                with open(os.path.join(folder, 'hands.json')) as f: maps.append({**json.load(f), 'description': looked}); return maps[-1]
            except (OSError, ValueError): return None
        if not see(atticus.CLAUDE_APP):
            told('NOT CHECKED', f'sending: her hands could not be tried from here ({looked.strip().splitlines()[0][:120] if looked.strip() else "no answer"}). Say "send it" with the prompt open to try it'); return failed > 0
        m = maps[-1]; fields = [n for n in m.get('nodes', []) if n.get('role') in ('AXTextArea', 'AXTextField')]
        print(f'  (for Claude: {len(m.get("nodes", []))} controls, {len(fields)} text boxes, {sum(bool(n.get("value")) for n in fields)} with text, cursor in {str(m.get("focusIdentity")).split(":")[0]} '
              f'named "{str(m.get("focused"))[:40]}")')   # counts and the box's own label only
        def act(args, authorize):
            first = by_launchd(atticus.APP, ['--hands', 'label', *args], folder)
            if args[0] == 'press': looks.append(f'{str(maps[-1].get("focusIdentity"))[:200]} in window {maps[-1].get("windowID")}')
            try: check = json.loads(first)
            except ValueError: return None, subprocess.CompletedProcess(args, 1, first, '')
            if not authorize(check): return check, subprocess.CompletedProcess(args, 1, 'not allowed', '')
            did = by_launchd(atticus.APP, ['--hands', *args], folder, check if args[0] == 'click' else None)   # a Send button needs the yes that claude_send() just gave
            way.append(args[0]); return check, subprocess.CompletedProcess(args, 0 if did.startswith(('Pressed', 'Clicked')) else 1, did, '')
        atticus.hands_map, atticus.hands_action = see, act; wrong.clear()
        sent = atticus.claude_send(prompt)
        if len(looks) > 1 or not sent: print('  (for Claude: tried ' + ', '.join(way) + '; the text box was at ' + ' | '.join(looks) + ')')
        if not sent: told('FAIL', f'"send it": {" ".join(wrong)}'); return 1
        answer = ''
        for _ in range(12):
            time.sleep(1.5); answer = seen()
            if 'winter' in answer and 'summer' in answer: break
        told(*(('PASS', f'she sent it ({way[-1]}) and Claude answered') if 'winter' in answer and 'summer' in answer else ('FAIL', 'she pressed Return but no answer came within 20 seconds') if answer
               else ('NOT CHECKED', 'she pressed Return; whether Claude answered could not be read from here')))
    return 1 if failed else 0


if __name__ == '__main__': sys.exit(main())
