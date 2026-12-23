"""The Control Room never loses what you typed and never passes old numbers for current ones (audit findings 8 and 9)."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import unittest
from unittest import mock

import atticus as a
from tests.test_activity import NODE_PATH, ROOT, has_playwright

SWIFT = (ROOT / 'Atticus.swift').read_text()


def body(start):
    at = SWIFT.index(start)
    return SWIFT[at:SWIFT.index('\n    }\n', at)]


@unittest.skipUnless(has_playwright(), 'needs node playwright')
class PageTests(unittest.TestCase):
    def run_page(self, script):
        out = subprocess.run(['node', '-e', r"""
const { chromium } = require('playwright')
;(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1410, height: 880 } })
  await p.addInitScript(() => { window.posted = []; window.webkit = { messageHandlers: { control: { postMessage: m => window.posted.push(m) } } } })
  await p.goto('file://' + process.argv[1])
  const see = () => p.evaluate(() => ({ box: document.getElementById('text').value, note: document.getElementById('wait').textContent,
    pill: document.getElementById('statusText').textContent, tone: document.getElementById('status').className, sent: window.posted.filter(m => m.send).map(m => m.send) }))
  const app = (name, ...args) => p.evaluate(([n, a]) => window.control[n](...a), [name, args])
  const out = []
  """ + script + r"""
  await b.close(); process.stdout.write(JSON.stringify(out))
})().catch(e => { console.error(e); process.exit(1) })
""", str(ROOT / 'ui' / 'control.html')], capture_output=True, text=True, timeout=90, env={**os.environ, 'NODE_PATH': NODE_PATH})
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_typed_words_stay_until_they_are_taken(self):
        sent, refused, typing, again, taken = self.run_page("""
  await p.fill('#text', 'book a table'); await p.press('#text', 'Enter'); out.push(await see())
  await app('sent', false, 'book a table'); out.push(await see())
  await p.type('#text', ' now'); out.push(await see())
  await app('sent', false, 'book a table now'); await app('mode', 'standby'); out.push(await see())
  await p.press('#text', 'Enter'); await app('sent', true, 'book a table now'); out.push(await see())""")
        self.assertEqual((sent['box'], sent['sent']), ('book a table', ['book a table']))   # not emptied before the app answers
        self.assertEqual((refused['box'], refused['note']), ('book a table', 'Still working on the last one'))
        self.assertEqual((typing['box'], typing['note']), ('book a table now', ''))
        self.assertEqual((again['box'], again['note']), ('book a table now', ''))   # she is free again
        self.assertEqual((taken['box'], taken['note'], taken['sent'][-1]), ('', '', 'book a table now'))

    def test_a_button_never_empties_what_you_are_typing(self):
        self.assertEqual(self.run_page("""
  await p.fill('#text', 'half a thought'); await app('sent', true, 'show my briefing'); out.push(await see())""")[0]['box'], 'half a thought')

    def test_a_stopped_reading_shows_and_clears(self):
        fine, stale, never, back = self.run_page("""
  await app('update', { needsLook: [] }); out.push(await see())
  await app('stale', '2:14 PM'); out.push(await see())
  await app('stale', ''); out.push(await see())
  await app('update', { needsLook: [] }); out.push(await see())""")
        self.assertEqual(fine['pill'], 'All systems nominal')
        self.assertEqual((stale['pill'], stale['tone']), ('Not updating since 2:14 PM', 'pill warn'))
        self.assertEqual(never['pill'], 'Not updating')
        self.assertEqual((back['pill'], back['tone']), ('All systems nominal', 'pill ok'))


class WiringTests(unittest.TestCase):
    def test_the_app_says_whether_it_took_the_words(self):
        self.assertIn('guard !busy, !engine.isRunning else { refused(); return }', body('    func typed('))
        got = SWIFT[SWIFT.index('app.typed(words, keep: true, refused: { taken = false })'):]
        self.assertIn('control.sent(', got[:600])

    def test_every_way_a_reading_can_fail_is_noticed(self):
        refresh, stalled = body('    func refresh() {   // one helper'), body('    func stalled() {')
        self.assertLess(refresh.index('missed += 1'), refresh.index('guard !fetching'))   # a reading that never ends counts too
        self.assertIn('p.standardError = err', refresh); self.assertNotIn('nullDevice', refresh)
        self.assertIn('catch { fetching = false; lastWhy = ', refresh)
        self.assertEqual(refresh.count('missed = 0'), 1)   # only a reading the page really drew counts as good
        self.assertLess(refresh.index('if let error {'), refresh.index('missed = 0'))
        self.assertIn('Control Room stopped updating: ', stalled); self.assertIn('/tasks-problems.log', stalled); self.assertIn('> 600', stalled)
        self.assertIn('missed = 0', body('    func wake() {'))

    def test_five_rounds_outlast_the_slowest_honest_reading(self):
        self.assertGreaterEqual(5 * int(re.search(r'if missed > (\d+) \{ stalled\(\) \}', SWIFT)[1]), a.CONTROL_DEADLINE)

    def test_the_problem_closes_once_it_updates_again(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(a, 'DIR', d):
            for ago, still in ((10, True), (300, False)):
                at = time.time() - ago
                Path(d, 'tasks-problems.log').write_text(time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(at)) + ' Control Room stopped updating: exit 1, NameError: x\n')
                self.assertEqual([(r['key'], r['open']) for r in a.problem_rows()], [('updates', still)], ago)


if __name__ == '__main__':
    unittest.main()
