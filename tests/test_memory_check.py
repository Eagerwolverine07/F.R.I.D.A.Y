"""The read-only "Check Friday Memory" tool: it finds F.R.I.D.A.Y's processes, labels each kind, and changes nothing."""
import json, os, re, subprocess, tempfile, unittest

ROOT = os.path.join(os.path.dirname(__file__), '..')
TOOL = os.path.join(ROOT, 'tools', 'Check Friday Memory.command')
with open(TOOL, encoding='utf-8') as f: SCRIPT = f.read()
CODE = SCRIPT.split("<<'FRIDAY_MEMORY_CHECK'\n", 1)[1].split('\nFRIDAY_MEMORY_CHECK\n', 1)[0]
M = {'__name__': 'friday_memory_check'}
exec(compile(CODE, TOOL, 'exec'), M)

U = '/Users/boss'
APP = f'{U}/Applications/Atticus.app/Contents/MacOS/Atticus'
PY = f'/opt/homebrew/bin/python3 -c import importlib.util as u {U}/Applications/Atticus.app/Contents/Resources/atticus.py'
ASK = 'claude -p --input-format stream-json --model sonnet --permission-mode bypassPermissions --output-format stream-json'
AGENT = 'claude -p --input-format stream-json --model sonnet --permission-mode dontAsk --output-format stream-json'
PS = f"""\
    1     0   9000  10-00:00:00 /sbin/launchd
  500     1 300000     01:00:00 {APP}
  501   500  40000     59:00 {PY} --service
  510   501 200000     01:30 {ASK}
  520   501 250000     08:00 {AGENT}
  521   520  60000     07:59 node /opt/mcp/server.js
  530   501 240000     09:00 {AGENT}
  540   501 230000     03:00 {AGENT}
  600     1 120000     30:00 /System/Library/Frameworks/WebKit.framework/XPCServices/com.apple.WebKit.WebContent.xpc/Contents/MacOS/com.apple.WebKit.WebContent
  601     1  80000     30:00 /System/Library/Frameworks/WebKit.framework/XPCServices/com.apple.WebKit.WebContent.xpc/Contents/MacOS/com.apple.WebKit.WebContent
  602     1  50000     30:00 /System/Library/Frameworks/WebKit.framework/XPCServices/com.apple.WebKit.GPU.xpc/Contents/MacOS/com.apple.WebKit.GPU
  700     1 150000     30:00 /System/Library/Frameworks/WebKit.framework/XPCServices/com.apple.WebKit.WebContent.xpc/Contents/MacOS/com.apple.WebKit.WebContent
  800     1 640000   1-02:00:00 /Applications/Claude.app/Contents/MacOS/Claude
  801   800 300000     10:00 claude -p --model opus --permission-mode bypassPermissions
  900     1  30000     00:05 {APP} --hands see
  950     1  10000     00:01 say -v Ava hello
"""
ENV = f"""\
  501 {PY} --service ATTICUS_APP={APP} PATH=/usr/bin
  510 {ASK} ATTICUS_APP={APP} ATTICUS_ASK=/tmp/x
  520 {AGENT} ATTICUS_APP={APP} ATTICUS_AGENT=aaaaaaaa1111 ATTICUS_UI=1
  530 {AGENT} ATTICUS_APP={APP} ATTICUS_AGENT=bbbbbbbb2222
  540 {AGENT} ATTICUS_APP={APP} ATTICUS_AGENT=cccccccc3333
  801 claude -p --model opus HOME=/Users/boss
"""
OWNER = {600: 500, 601: 500, 602: 500, 700: 800}   # macOS's responsible process for each WebKit page


class MemoryCheckTests(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.mkdtemp()
        for agent, state in (('bbbbbbbb2222', {'status': 'done', 'ended': 1000.0 - 420}), ('cccccccc3333', {'status': 'running'})):
            os.makedirs(os.path.join(self.data, 'agents', agent))
            with open(os.path.join(self.data, 'agents', agent, 'state.json'), 'w') as f: json.dump(state, f)
        self.rows, self.env = M['parse_ps'](PS), M['parse_env'](ENV)

    def labels(self):
        members = M['friday_pids'](self.rows, self.env, OWNER.get)
        return {p: M['label'](p, self.rows, self.env, 1000.0, self.data) for p in members}

    def test_parses_ps_ages_and_sizes(self):
        self.assertEqual(self.rows[1]['age'], 10 * 86400)
        self.assertEqual(self.rows[800]['age'], 26 * 3600)
        self.assertEqual(self.rows[510]['age'], 90)
        self.assertEqual(self.rows[500]['rss'], 300000 * 1024)
        self.assertEqual(self.env[520]['ATTICUS_AGENT'], 'aaaaaaaa1111')
        self.assertNotIn(801, self.env)

    def test_finds_only_fridays_processes(self):
        self.assertEqual(set(self.labels()), {500, 501, 510, 520, 521, 530, 540, 600, 601, 602, 900})
        # the Claude desktop app, its own Claude, another app's web page, launchd and a stray `say` are not hers

    def test_labels_each_kind(self):
        got = {p: g for p, (g, _) in self.labels().items()}
        self.assertEqual(got[500], 'The app itself (voice, windows)')
        self.assertEqual(got[501], 'Python helper --service')
        self.assertEqual(got[510], 'Ask brain (Claude for asks)')
        self.assertEqual(got[520], 'Agent Claude: spare (warmed, unused)')
        self.assertEqual(got[521], 'Agent Claude: spare (warmed, unused)')   # an agent's tools count with that agent
        self.assertEqual(got[530], 'Agent Claude: finished')
        self.assertEqual(got[540], 'Agent Claude: running')
        self.assertEqual(got[600], 'Window pages (WebKit)')
        self.assertEqual(got[602], 'WebKit shared (graphics, network)')
        self.assertEqual(got[900], 'Hands helper')
        self.assertIn('ended 7 min ago', self.labels()[530][1])
        self.assertIn('(its tools)', self.labels()[521][1])

    def test_without_environment_falls_back_to_command_line(self):
        members = M['friday_pids'](self.rows, {}, OWNER.get)
        self.assertTrue({500, 501, 510, 520, 530, 540, 600}.issubset(members))   # children of her helper
        self.assertNotIn(801, members)

    def test_report_totals_and_data_line(self):
        text = M['report'](self.rows, self.env, None, OWNER.get, 'Idle', 1000.0,
                           {'total_gb': 8, 'free_pct': 30, 'swap_used': '2048.00M'}, ('edf58d5', '1.0.0'), self.data)
        data = json.loads(re.search(r'^DATA (.*)$', text, re.M).group(1))
        want = sum(self.rows[p]['rss'] for p in (500, 501, 510, 520, 521, 530, 540, 600, 601, 602, 900)) / M['MB']
        self.assertEqual(data['total_mb'], round(want))
        self.assertEqual(data['groups']['Window pages (WebKit)'], [round(200000 / 1024), 2])
        self.assertEqual(data['moment'], 'Idle'); self.assertEqual(data['commit'], 'edf58d5')
        self.assertIn('F.R.I.D.A.Y total:', text); self.assertIn('Claude.app', text)
        self.assertIn('resident memory (rough)', text)

    def test_footprint_is_preferred_when_available(self):
        text = M['report'](self.rows, self.env, lambda p: 10 * M['MB'], OWNER.get, 'Idle', 1000.0,
                           {'total_gb': 8, 'free_pct': 30, 'swap_used': '0M'}, ('?', '?'), self.data)
        self.assertIn('F.R.I.D.A.Y total: 110 MB in 11 processes', text)
        self.assertIn('Activity Monitor memory', text)

    def test_not_running(self):
        rows = {p: r for p, r in self.rows.items() if p >= 700 and p != 900}
        text = M['report'](rows, {}, None, None, 'Idle', 1000.0, {'total_gb': 8, 'free_pct': 1, 'swap_used': '0M'}, ('?', '?'), self.data)
        self.assertIn('F.R.I.D.A.Y is not running.', text)

    def test_read_only(self):
        # It never kills, signals, deletes, or writes anywhere except its own report.
        self.assertNotRegex(CODE, r'\b(kill|killall|pkill|os\.remove|os\.unlink|shutil|rmtree|launchctl|defaults write)\b')
        self.assertEqual(len(re.findall(r"open\([^)]*'a'\)", CODE)), 1)
        self.assertNotIn('rm ', SCRIPT.split("<<'FRIDAY_MEMORY_CHECK'")[0])

    def test_runs_end_to_end_here(self):
        # Off a Mac the probes are missing; it must still finish and write one report.
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'report.txt')
            subprocess.run(['python3', '-I', '-', out, 'Idle'], input=CODE, text=True, check=True, capture_output=True, timeout=60)
            with open(out) as f: text = f.read()
            self.assertIn('moment: Idle', text); self.assertIn('DATA {', text)


if __name__ == '__main__': unittest.main()
