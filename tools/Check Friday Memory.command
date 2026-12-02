#!/bin/bash
# Double-click to see how much memory F.R.I.D.A.Y is using right now.
# Read-only: it only looks at what is running and changes nothing in F.R.I.D.A.Y.
# Each run adds one report to Downloads/friday-memory-check.txt so Claude can compare runs.
OUT="$HOME/Downloads/friday-memory-check.txt"
MOMENT=$(osascript -e 'choose from list {"Idle", "Right after an ask", "Right after an agent", "After opening and closing windows"} with title "Check Friday Memory" with prompt "When are you measuring F.R.I.D.A.Y?" default items {"Idle"}' 2>/dev/null)
case "$MOMENT" in ""|false) MOMENT="not chosen" ;; esac
PY=""
for p in /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do [ -x "$p" ] && { PY="$p"; break; }; done
[ -n "$PY" ] || { echo "Could not find Python 3 on this Mac. Tell Claude."; exit 1; }
echo "Measuring ($MOMENT)…"
"$PY" -I - "$OUT" "$MOMENT" <<'FRIDAY_MEMORY_CHECK'
import ctypes, json, os, plistlib, re, subprocess, sys, time

HOME = os.path.expanduser('~')
APP_PATH = os.path.join(HOME, 'Applications/Atticus.app')
DATA = os.path.join(HOME, '.config/atticus')
MB = 1024 * 1024


def run(args):
    try: return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError): return ''


def parse_ps(text):
    """`ps -axww -o pid=,ppid=,rss=,etime=,command=` -> {pid: row}."""
    rows = {}
    for line in text.splitlines():
        parts = line.split(None, 4)
        if len(parts) < 4 or not parts[0].isdigit(): continue
        rows[int(parts[0])] = {'pid': int(parts[0]), 'ppid': int(parts[1]), 'rss': int(parts[2]) * 1024,
                               'age': etime_secs(parts[3]), 'cmd': parts[4] if len(parts) > 4 else ''}
    return rows


def etime_secs(text):
    days, _, clock = text.rpartition('-')
    secs = 0
    for part in clock.split(':'):
        secs = secs * 60 + int(part or 0)
    return secs + int(days or 0) * 86400


def parse_env(text):
    """`ps -axwwE -o pid=,command=` -> {pid: {ATTICUS_* name: value}}. macOS shows the environment of the user's own processes."""
    env = {}
    for line in text.splitlines():
        m = re.match(r'\s*(\d+)\s', line)
        if not m: continue
        found = dict(re.findall(r'(?:^|\s)(ATTICUS_(?:APP|ASK|AGENT))=(\S*)', line))
        if found: env[int(m.group(1))] = found
    return env


def macos_probes():
    """Activity Monitor's "Memory" number (phys_footprint) and the process macOS holds responsible (owner of a WebKit page)."""
    try: lib = ctypes.CDLL('/usr/lib/libSystem.B.dylib')
    except OSError: return None, None
    footprint = responsible = None
    try:
        rusage = lib.proc_pid_rusage
        rusage.argtypes, rusage.restype = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p], ctypes.c_int
        def footprint(pid):
            buf = (ctypes.c_uint64 * 64)()
            if rusage(pid, 2, buf) != 0: return None   # RUSAGE_INFO_V2
            return buf[2 + 7]   # 16-byte uuid, then user, system, idle wakeups, interrupt wakeups, pageins, wired, resident, phys_footprint
    except AttributeError: pass
    try:
        get = lib.responsibility_get_pid_responsible_for_pid
        get.argtypes, get.restype = [ctypes.c_int], ctypes.c_int
        def responsible(pid):
            r = get(pid)
            return r if r > 0 else None
    except AttributeError: pass
    return footprint, responsible


def is_app(cmd): return '/Atticus.app/Contents/MacOS/Atticus' in cmd
def is_helper(cmd): return 'atticus.py' in cmd and ('Atticus.app' in cmd or 'F.R.I.D.A.Y' in cmd)
def is_claude(cmd): return bool(re.search(r'(^|/)claude(\s|$)|@anthropic-ai/claude-code|claude-code/cli', cmd))


def other_app(cmd):
    """A process inside another app's bundle (Claude, Chrome, ...) is that app's memory, even when F.R.I.D.A.Y opened it."""
    m = re.match(r'(/[^ ]*?/)?([^/]+)\.app/', cmd)
    return bool(m) and m.group(2) != 'Atticus' and not cmd.startswith(('/System/', '/usr/', '/Library/Apple/'))


def friday_pids(rows, env, responsible):
    """F.R.I.D.A.Y's processes -> why each counts: the app, its helpers, anything carrying its environment,
    their children, and pages macOS holds her responsible for. Other apps' processes never count."""
    apps = {p for p, r in rows.items() if is_app(r['cmd'])}
    why = {p: 'her app' for p in apps}
    why.update({p: 'her helper' for p, r in rows.items() if p not in why and is_helper(r['cmd'])})
    why.update({p: 'her settings in its environment' for p in env if p in rows and p not in why})
    if not env:   # environment unreadable: fall back to F.R.I.D.A.Y's words in Claude's command line
        why.update({p: 'her words in its command' for p, r in rows.items() if p not in why and is_claude(r['cmd'])
                    and re.search(r'F\.R\.I\.D\.A\.Y|Atticus|ATTICUS', r['cmd'])})
    if responsible:
        why.update({p: 'macOS says she owns it' for p in rows if p not in why and responsible(p) in apps})
    why = {p: w for p, w in why.items() if not other_app(rows[p]['cmd'])}
    children = {}
    for p, r in rows.items(): children.setdefault(r['ppid'], []).append(p)
    todo = list(why)
    while todo:
        parent = todo.pop()
        for child in children.get(parent, []):
            if child not in why and not other_app(rows[child]['cmd']):
                why[child] = f'started by pid {parent}'; todo.append(child)
    return why


def agent_state(agent_id, data=DATA):
    try:
        with open(os.path.join(data, 'agents', agent_id, 'state.json')) as f: return json.load(f)
    except (OSError, ValueError): return None


def label(pid, rows, env, now, data=DATA):
    """(group, detail) for one F.R.I.D.A.Y process. A Claude process's own children are counted with it."""
    r, seen = rows[pid], set()
    owner = pid
    while owner in rows and owner not in seen:   # nearest Claude ancestor, if any
        seen.add(owner)
        if is_claude(rows[owner]['cmd']): break
        owner = rows[owner]['ppid']
    else: owner = None
    cmd = r['cmd']
    if owner is not None and owner in rows:
        top, extra = rows[owner]['cmd'], '' if owner == pid else ' (its tools)'
        if '--permission-mode dontAsk' in top or (env.get(owner, {}).get('ATTICUS_AGENT')):
            agent = env.get(owner, {}).get('ATTICUS_AGENT')
            state = agent_state(agent, data) if agent else None
            if not agent: return 'Agent Claude', 'agent' + extra
            if not state: return 'Agent Claude: spare (warmed, unused)', agent[:8] + extra
            status = state.get('status', '?')
            if status in ('done', 'failed', 'stopped') or state.get('ended'):
                ago = int((now - (state.get('ended') or now)) / 60)
                return 'Agent Claude: finished', f'{agent[:8]} {status}, ended {ago} min ago' + extra
            return f'Agent Claude: {status}', agent[:8] + extra
        if '--permission-mode bypassPermissions' in top: return 'Ask brain (Claude for asks)', 'ask' + extra
        return 'Claude (one-off helper)', 'claude' + extra
    if is_app(cmd): return ('Hands helper', 'hands') if '--hands' in cmd else ('The app itself (voice, windows)', 'Atticus')
    if 'com.apple.WebKit.WebContent' in cmd: return 'Window pages (WebKit)', 'one per loaded window'
    if 'localspeechrecognition' in cmd: return 'Apple speech (her hearing)', 'localspeechrecognition'
    if 'com.apple.WebKit' in cmd or 'SafariPlatformSupport' in cmd: return 'WebKit shared (graphics, network)', cmd.rsplit('/', 1)[-1].split()[0]
    if is_helper(cmd):
        mode = re.search(r'atticus\.py\S*\s+(--[\w-]+)', cmd)
        return f'Python helper {mode.group(1) if mode else "(main)"}', ''
    return 'Other small helpers', os.path.basename(cmd.split()[0]) if cmd else '?'


def app_name(cmd):
    m = re.search(r'/([^/]+)\.app/', cmd)
    return m.group(1) + '.app' if m else os.path.basename(cmd.split()[0]) if cmd else '?'


def system_lines():
    total = run(['sysctl', '-n', 'hw.memsize']).strip()
    free = re.search(r'(\d+)%', run(['memory_pressure', '-Q']))
    swap = re.search(r'used = ([\d.]+M)', run(['sysctl', '-n', 'vm.swapusage']))
    return {'total_gb': round(int(total) / 1024 ** 3) if total.isdigit() else None,
            'free_pct': int(free.group(1)) if free else None, 'swap_used': swap.group(1) if swap else None}


def installed_commit():
    try:
        with open(os.path.join(APP_PATH, 'Contents/Info.plist'), 'rb') as f: info = plistlib.load(f)
        return (info.get('AtticusCommit') or '?')[:7], info.get('CFBundleShortVersionString', '?')
    except (OSError, ValueError, plistlib.InvalidFileException): return '?', '?'


def recent_agents(env, members, now, data=DATA, hours=24):
    """Status and times of her agents from the last day (no titles or content), and whether each still has a process."""
    alive = {env[p].get('ATTICUS_AGENT') for p in members if p in env}
    found = []
    try: names = os.listdir(os.path.join(data, 'agents'))
    except OSError: return ['  (no agent records found)']
    for name in names:
        state = agent_state(name, data)
        if not state or now - (state.get('created') or 0) > hours * 3600: continue
        clock = lambda t: time.strftime('%H:%M:%S', time.localtime(t)) if t else '-'
        found.append((state.get('created') or 0, f"  {name[:8]}  started {clock(state.get('created'))}  ended {clock(state.get('ended'))}"
                      f"  {state.get('status', '?'):<9} process now: {'yes' if name in alive else 'no'}"))
    return [line for _, line in sorted(found)[-8:]] or ['  (none in the last 24 hours)']


def fmt_age(secs):
    return f'{secs // 3600}h{secs % 3600 // 60:02d}m' if secs >= 3600 else f'{secs // 60}m{secs % 60:02d}s'


def report(rows, env, footprint, responsible, moment, now, system, commit, data=DATA):
    me = os.getpid()
    rows = {p: r for p, r in rows.items() if p != me}
    size = lambda p: (footprint(p) if footprint else None) or rows[p]['rss']
    members = friday_pids(rows, env, responsible)
    groups, lines = {}, []
    for p in sorted(members, key=lambda p: -size(p)):
        group, detail = label(p, rows, env, now, data)
        g = groups.setdefault(group, {'mb': 0, 'n': 0})
        g['mb'] += size(p) / MB; g['n'] += 1
        lines.append(f'  {size(p) / MB:7.0f}  {fmt_age(rows[p]["age"]):>7}  {group}: {detail}  [pid {p}, {members[p]}]')
    total = sum(g['mb'] for g in groups.values())
    others = {}
    for p, r in rows.items():
        if p not in members: others[app_name(r['cmd'])] = others.get(app_name(r['cmd']), 0) + size(p) / MB
    out = [f'=== Memory check, {time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))} | moment: {moment} ===',
           f'Installed F.R.I.D.A.Y: commit {commit[0]}, version {commit[1]}',
           f'Mac: {system["total_gb"]} GB total, {system["free_pct"]}% free, swap used {system["swap_used"]}',
           f'Measure: {"Activity Monitor memory (footprint)" if footprint else "resident memory (rough)"}'
           + ('' if responsible else '; window pages could not be traced to F.R.I.D.A.Y'), '']
    if not members: out += ['F.R.I.D.A.Y is not running.', '']
    else:
        out += [f'F.R.I.D.A.Y total: {total:.0f} MB in {len(members)} processes', '', 'By kind (MB, count):']
        out += [f'  {g["mb"]:7.0f}  x{g["n"]:<3} {name}' for name, g in sorted(groups.items(), key=lambda kv: -kv[1]['mb'])]
        out += ['', 'Each process (MB, running for, what):'] + lines + ['']
    out += ['Her agents in the last 24 hours:'] + recent_agents(env, members, now, data) + ['']
    out += ['Biggest other apps (MB):'] + [f'  {mb:7.0f}  {name}' for name, mb in sorted(others.items(), key=lambda kv: -kv[1])[:8]]
    out += ['DATA ' + json.dumps({'moment': moment, 'at': int(now), 'commit': commit[0], 'total_mb': round(total), **system,
                                  'groups': {k: [round(v['mb']), v['n']] for k, v in groups.items()}}), '', '']
    return '\n'.join(out)


def main():
    out_path, moment = sys.argv[1], sys.argv[2]
    rows = parse_ps(run(['ps', '-axww', '-o', 'pid=,ppid=,rss=,etime=,command=']))
    env = parse_env(run(['ps', '-axwwE', '-o', 'pid=,command=']))
    footprint, responsible = macos_probes()
    text = report(rows, env, footprint, responsible, moment, time.time(), system_lines(), installed_commit())
    print(text)
    with open(out_path, 'a') as f: f.write(text)


if __name__ == '__main__': main()
FRIDAY_MEMORY_CHECK
echo "Saved to Downloads/friday-memory-check.txt. Tell Claude. You can close this window."
