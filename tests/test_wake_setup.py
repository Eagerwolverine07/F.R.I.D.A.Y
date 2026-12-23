"""Voice wake-up and the setup window (11 Dec: setup opened by itself at launch, sat behind her windows, and kept the
wake word off for hours). Source checks run anywhere; the native checks build the real Swift on a Mac."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / 'Atticus.swift').read_text()


def onboarding_class():
    return SWIFT.split('final class Onboarding:', 1)[1].split('\nfinal class ', 1)[0]


def launch_check():
    start = SWIFT.index('func checkSignInAtLaunch(again: Bool) {')
    end = SWIFT.index('\n}\n', start) + 3
    return SWIFT[start:end]


class WakeWordSetupTests(unittest.TestCase):
    def test_wake_word_waits_for_setup_only_while_its_window_is_in_front(self):
        waits = SWIFT.split('func wakeTick() {', 1)[1].split('let why =', 1)[0]
        self.assertIn('("onboarding", onboarding.holdsListening)', waits)
        self.assertNotIn('onboarding.win != nil', waits)   # an open but forgotten window must not hold the wake word
        self.assertRegex(onboarding_class(), r'var holdsListening: Bool \{ win\?\.isKeyWindow == true \}')

    def test_a_setup_window_that_opened_by_itself_closes_once_the_check_passes(self):
        cls = onboarding_class()
        check = cls.split('func checkPlan() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertRegex(check, r'if self\?\.automatic == true, c\["ok"\] as\? Bool == true \{')
        closing = check.split('c["ok"] as? Bool == true {', 1)[1].split('}', 1)[0]
        self.assertIn('self?.win?.close(); return', closing)
        self.assertLess(check.index('self?.win?.close()'), check.index('self?.call("ob.plan", c)'))

    def test_only_a_window_that_opened_by_itself_is_closed_by_itself(self):
        cls = onboarding_class()
        opening = cls.split('func open(automatic: Bool = false) {', 1)[1].split('screenInitiallyGranted', 1)[0]
        # asking for setup herself takes it over, even when an automatic one is already open
        self.assertIn('if !automatic { self.automatic = false }', opening)
        self.assertLess(opening.index('if !automatic { self.automatic = false }'), opening.index('guard win == nil'))
        self.assertLess(opening.index('guard win == nil'), opening.index('self.automatic = automatic'))
        self.assertIn('web = nil; win = nil; automatic = false', cls.split('func windowWillClose(_ n: Notification) {', 1)[1])
        self.assertEqual(SWIFT.count('self.automatic = automatic'), 1)

    def test_launch_asks_twice_before_opening_setup_and_logs_each_failure(self):
        self.assertIn('else { checkSignInAtLaunch(again: true) }', SWIFT)
        body = launch_check()
        self.assertIn('guard c["ok"] as? Bool != true else { return }', body)
        self.assertIn('NSLog("Setup check failed at launch: need=%@ text=%@"', body)
        self.assertRegex(body, r'if again \{ DispatchQueue\.main\.asyncAfter\(deadline: \.now\(\) \+ 30\) \{ checkSignInAtLaunch\(again: false\) \} \}')
        self.assertIn('else { onboarding.open(automatic: true) }', body)
        self.assertLess(body.index('NSLog('), body.index('if again'))
        self.assertEqual(SWIFT.count('onboarding.open(automatic: true) } } }'), 0)   # the old one-shot launch check is gone


@unittest.skipUnless(sys.platform == 'darwin', 'builds Swift; macOS only')
class WakeWordSetupNativeTests(unittest.TestCase):
    """The real lines from Atticus.swift, compiled with stand-ins for the rest of the app."""

    def run_swift(self, code):
        with tempfile.TemporaryDirectory() as root:
            path, binary = Path(root) / 'wake.swift', Path(root) / 'wake'
            path.write_text(code)
            built = subprocess.run(['swiftc', str(path), '-o', str(binary)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=60, env={**os.environ, 'ATTICUS_DIR': root})
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
            return ran.stdout + ran.stderr

    def test_a_window_behind_others_does_not_hold_the_wake_word(self):
        line = re.search(r'    var holdsListening: Bool \{[^\n]*\}', onboarding_class()).group(0)
        out = self.run_swift('import Cocoa\n_ = NSApplication.shared\nfinal class Setup {\n    var win: NSWindow?\n' + line + '\n}\n' + '''
let s = Setup()
precondition(!s.holdsListening, "no window must not hold the wake word")
let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 200, height: 200), styleMask: [.titled], backing: .buffered, defer: false)
w.isReleasedWhenClosed = false
s.win = w; w.orderBack(nil)
precondition(!w.isKeyWindow && !s.holdsListening, "a window behind others must not hold the wake word")
print("behind: listening")
''')
        self.assertIn('behind: listening', out)

    def test_launch_check_retries_once_then_opens_setup(self):
        body = launch_check().replace('.now() + 30', '.now() + 0.05')   # same logic, no 30 s wait in a test
        stub = '''import Foundation
var answers: [[String: Any]] = []
var asked = 0, opened: [Bool] = []
enum Onboarding { static func plan(_ done: @escaping ([String: Any]) -> Void) {
    let c = answers[min(asked, answers.count - 1)]; asked += 1; DispatchQueue.main.async { done(c) } } }
final class Setup { func open(automatic: Bool = false) { opened.append(automatic) } }
let onboarding = Setup()
''' + body + '''
func trial(_ a: [[String: Any]]) -> (Int, [Bool]) {
    answers = a; asked = 0; opened = []
    checkSignInAtLaunch(again: true)
    RunLoop.main.run(until: Date().addingTimeInterval(0.5))
    return (asked, opened)
}
let bad: [String: Any] = ["ok": false, "need": "login", "text": "Could not read your Claude sign-in."], good: [String: Any] = ["ok": true]
let (a1, o1) = trial([good]); precondition(a1 == 1 && o1.isEmpty, "a passing check must ask once and open nothing")
let (a2, o2) = trial([bad, good]); precondition(a2 == 2 && o2.isEmpty, "a slow first check that passes the second time must not open setup")
let (a3, o3) = trial([bad, bad]); precondition(a3 == 2 && o3 == [true], "two failed checks must open setup by itself once: \\(a3) \\(o3)")
print("launch check ok")
'''
        out = self.run_swift(stub)
        self.assertIn('launch check ok', out)
        self.assertIn('Setup check failed at launch: need=login text=Could not read your Claude sign-in.', out)


if __name__ == '__main__':
    unittest.main()
