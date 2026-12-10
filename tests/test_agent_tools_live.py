"""The real `claude` program, started exactly as F.R.I.D.A.Y starts a background task (don't-ask mode, sandbox, her gate),
against a stand-in API on 127.0.0.1. Proves helper look-ups now run, and that a Restricted action is still refused.
Each run uses a scratch home and config folder: her own ~/.claude and ~/.config/atticus are never read or changed.
Skipped where `claude` is missing, unless FRIDAY_REQUIRE_LIVE=1 (the Mac test file), where that is a failure."""
import json, os, shutil, socket, subprocess, sys, tempfile, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HELPER = os.environ.get('FRIDAY_HELPER') or str(ROOT / 'atticus.py')
CLAUDE = os.environ.get('ATTICUS_CLAUDE') or shutil.which('claude') or next(
    (p for p in (os.path.expanduser('~/.local/bin/claude'), '/opt/homebrew/bin/claude', '/usr/local/bin/claude',
                 os.path.expanduser('~/.claude/local/claude')) if os.path.exists(p)), None)

# Runs in its own process so every scenario starts from a clean module and scratch home.
CHILD = r'''
import importlib.util, json, os, sys, time
helper, home = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location('friday_live', helper); a = importlib.util.module_from_spec(spec)
sys.argv = [helper]; spec.loader.exec_module(a)
folder = os.path.join(a.DIR, 'agents', 'ab' * 16); os.makedirs(folder)
p = a.start_claude('haiku', agent={'id': 'ab' * 16, 'directory': folder})
p.stdin.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': 'go'}}) + '\n'); p.stdin.flush()
seen = {'denied': [], 'results': []}
deadline = time.time() + 120
for line in p.stdout:
    try: j = json.loads(line)
    except ValueError: continue
    if j.get('subtype') == 'permission_denied': seen['denied'].append(j.get('decision_reason_type'))
    if j.get('type') == 'user':
        for c in j['message'].get('content', []):
            if isinstance(c, dict) and c.get('type') == 'tool_result': seen['results'].append(str(c.get('content'))[:300])
    if j.get('type') == 'result' or time.time() > deadline: break
p.kill()
print('LIVE-RESULT ' + json.dumps(seen))
'''


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close(); return port


class RealClaudeProgram(unittest.TestCase):
    def setUp(self):
        if not CLAUDE:
            if os.environ.get('FRIDAY_REQUIRE_LIVE') == '1': self.fail('the claude program was not found on this Mac')
            self.skipTest('the claude program is not installed here')

    def run_task(self, command_tail, levels=None):
        home = tempfile.mkdtemp(prefix='friday-live-'); self.addCleanup(shutil.rmtree, home, True)
        conf = os.path.join(home, '.config', 'atticus'); os.makedirs(conf)
        port = free_port()
        Path(conf, 'settings.json').write_text(json.dumps({'apiBase': f'http://127.0.0.1:{port}', 'apiModel': 'claude-haiku-5-5', 'agentUserTools': False}))
        if levels: Path(conf, 'approvals.json').write_text(json.dumps({'levels': levels, 'agents': {}}))
        env = {**os.environ, 'HOME': home, 'ATTICUS_DIR': conf, 'ATTICUS_CLAUDE': CLAUDE, 'ATTICUS_CLIENT': 'claude',
               'MOCK_CMD': f'{HELPER} {command_tail}'}
        for key in ('ATTICUS_AGENT', 'ATTICUS_ASK', 'ATTICUS_COMMIT', 'ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'ANTHROPIC_BASE_URL'): env.pop(key, None)
        api = subprocess.Popen([sys.executable, str(ROOT / 'tests' / 'mock_claude_api.py'), str(port)], env=env)
        self.addCleanup(api.kill)
        for _ in range(50):
            try: socket.create_connection(('127.0.0.1', port), .2).close(); break
            except OSError: time.sleep(.1)
        out = subprocess.run([sys.executable, '-c', CHILD, HELPER, home], env=env, capture_output=True, text=True, timeout=180)
        line = next((l for l in out.stdout.splitlines() if l.startswith('LIVE-RESULT ')), None)
        self.assertIsNotNone(line, out.stdout[-800:] + out.stderr[-800:])
        return json.loads(line[len('LIVE-RESULT '):]), conf

    def test_a_background_task_can_list_routines(self):
        seen, _ = self.run_task('--routine list')
        self.assertEqual(seen['denied'], [], seen)
        self.assertIn('No scheduled routines.', ' '.join(seen['results']), seen)

    def test_a_background_task_can_read_past_asks(self):
        seen, _ = self.run_task('--history newsroom')
        self.assertEqual(seen['denied'], [], seen)
        self.assertIn('Nothing matches', ' '.join(seen['results']), seen)

    def test_a_restricted_action_is_still_refused_with_nobody_asked(self):
        seen, conf = self.run_task('--routine add time 09:00 daily "brief me"', levels={'programs': 'restricted'})
        self.assertTrue(seen['results'], seen)
        self.assertNotIn('Scheduled', ' '.join(seen['results']), seen)
        self.assertFalse(os.path.exists(os.path.join(conf, 'answers')) and any(n.endswith('.q') for n in os.listdir(os.path.join(conf, 'answers'))))
        routines = Path(conf, 'routines.json')
        self.assertTrue(not routines.exists() or json.loads(routines.read_text() or '[]') == [], 'a routine was saved')


if __name__ == '__main__':
    unittest.main()
