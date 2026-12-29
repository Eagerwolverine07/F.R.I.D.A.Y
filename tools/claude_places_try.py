"""One real look at the Claude app on this Mac: reads the project and chat lists, opens one of each by name, and fills a test prompt into a project without sending it. Run by the installer.
claude_places_try.py <the app's Resources folder>. Exits 1 when something is wrong; what could not be seen is said as NOT CHECKED, never as passed.
The names stay on this Mac (in claude-places.json, where she looks them up later): only counts and address shapes are printed, because the report is read by others."""
import collections, json, os, re, subprocess, sys, tempfile, time

from claude_app_try import by_launchd


def main():
    resources, failed = sys.argv[1], 0
    def told(state, text):
        nonlocal failed; failed += state == 'FAIL'; print(f'  {state:<11} {" ".join(text.split())[:300]}', flush=True)
    def note(text): print(f'  (for Claude: {" ".join(text.split())[:500]})', flush=True)
    with tempfile.TemporaryDirectory() as folder:
        for name in ('ATTICUS_ASK', 'ATTICUS_AGENT', 'ATTICUS_COMMIT', 'ATTICUS_LIVE'): os.environ.pop(name, None)
        sys.path.insert(0, resources); sys.dont_write_bytecode = True
        import atticus
        wrong, raw = [], ['']; atticus.task_problem = wrong.append; atticus.say = lambda *a: None
        def call(args, **_):   # the same hands, started by macOS itself so the app's own permission counts
            raw[0] = by_launchd(atticus.APP, ['--hands', *args], folder); return subprocess.CompletedProcess(args, 0 if raw[0].startswith('{') else 1, raw[0], '')
        atticus.hands_call = call
        def shape(url): return re.sub(r'[0-9a-f]{8}-[0-9a-f-]{27}', '<id>', re.sub(r'(?<=[/_=])(?!<)[\w-]{16,}', '<id>', str(url).split('?')[0]))[:60]
        def looked():
            try: data = json.loads(raw[0])
            except ValueError: return note(f'her hands said {raw[0].strip()[:160] or "nothing"}')
            links = data.get('links', []); kinds = collections.Counter(shape(l.get('url', '')) or 'no address' for l in links)
            note(f'{data.get("looked")} things looked at, {len(links)} links, page {shape(data.get("page")) or "unknown"}; {", ".join(f"{n}x {k}" for k, n in kinds.most_common(10))}')
        def letters(text): return re.sub(r'[\W_]', '', text.lower())
        def picture():
            try: return letters(subprocess.run([atticus.APP, '--text', 'Claude', ''], capture_output=True, text=True, timeout=30).stdout)
            except (OSError, subprocess.TimeoutExpired): return ''
        places = {}
        for kind in ('project', 'chat'):
            start = time.monotonic(); hits = atticus.claude_look('zzqx no such name', kind)   # a name that is never there, so the whole list is read
            places[kind] = [p for p in atticus.claude_places()[1] if atticus.claude_kind(p['path']) == kind]; looked()
            if hits is None or not places[kind]:
                told('NOT CHECKED' if hits is not None or 'Accessibility' in raw[0] else 'FAIL', f'she saw no {kind}s in the Claude app {" ".join(wrong)}'); continue
            told('PASS', f'she read the names of {len(places[kind])} {kind}s in {time.monotonic() - start:.0f} s')
        for kind, found in places.items():
            clear = [p for p in found if atticus.claude_known(p['title'], kind) == p and (atticus.claude_place(f'open the {p["title"]} {kind} in Claude') or [''])[:3] == ('open', kind, p['title'])]   # a name with a comma in it is said without one
            if not found: continue
            if not clear: told('NOT CHECKED', f'opening a {kind}: no {kind} has a name of its own'); continue
            said = atticus.quick_claude(f'open the {clear[0]["title"]} {kind} in Claude') or ''; looked()
            told(*(('PASS', f'she opened a {kind} by its name') if said.endswith('” is open in Claude.') else
                   ('NOT CHECKED', f'she asked Claude to open a {kind}, but could not see whether it did') if 'could not see whether' in said else ('FAIL', f'opening a {kind} by name: {said.replace(clear[0]["title"], "<name>") or "not understood as a request"}')))
        plain = [p for p in places['project'] if p['path'].startswith('/project/')]
        note(f'{len(plain)} ordinary projects, {len(places["project"]) - len(plain)} new-style ones')
        if plain:
            p, title = plain[0], letters(plain[0]['title'])
            atticus.claude_open('/new'); time.sleep(4); before = picture().count(title)
            atticus.claude_open(f'/new?project={p["path"].split("/")[-1]}&q=Test%20from%20the%20installer%2C%20not%20sent'); time.sleep(5)
            page, _ = atticus.claude_links(); looked(); after = picture(); there = [l.get('x', 0) for l in (json.loads(raw[0]) if raw[0].startswith('{') else {}).get('links', []) if p['path'] in l.get('url', '')]
            note(f'project prompt: address holds the project {p["path"].split("/")[-1] in page}, its links sit at {there}, its name is on screen {after.count(title)} times and was {before} times without it, the text is in {"testfromtheinstaller" in after}')
            inside = p['path'].split('/')[-1] in page or any(x > 200 for x in there) or after.count(title) > before
            told(*(('FAIL', 'the test prompt did not appear in Claude') if after and 'testfromtheinstaller' not in after else ('PASS', 'a prompt can be filled in inside a project (it was not sent)') if inside and after else
                   ('NOT CHECKED', 'whether a prompt lands inside the project could not be seen; she never sends one there by herself')))
            atticus.claude_open('/new')
        else: told('NOT CHECKED', 'a prompt inside a project: there is no ordinary project to try it in')
    return 1 if failed else 0


if __name__ == '__main__': sys.exit(main())
