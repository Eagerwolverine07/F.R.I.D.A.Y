"""Talking to her while a job runs: the job goes on in the background and the box is hers. The app's own methods run natively on the Mac; the wiring is checked everywhere."""
from pathlib import Path
import shutil, subprocess, tempfile, unittest

SOURCE = (Path(__file__).resolve().parents[1] / 'Atticus.swift').read_text(encoding='utf-8')
cut = lambda start, end, after=0: SOURCE[SOURCE.index(start, after):SOURCE.index(end, SOURCE.index(start, after))]


class TalkOver(unittest.TestCase):
    def test_every_way_of_talking_sets_the_job_aside_before_it_would_cancel(self):
        self.assertIn('if busy && !replying && !setAside() { return cancel() }', cut('    func start(dictate: Bool, quiet', '    func heard('))
        press = cut('    func shortcut(_ pressed', '    func prepareForInactiveSession')
        self.assertIn('&& agentMoveFile.isEmpty { return cancel() }', press); self.assertIn('if shush() && agentMoveFile.isEmpty {', press)
        typed = cut('    func typed(', '    func finish()')
        self.assertLess(typed.index('if askFile.isEmpty { _ = setAside() }'), typed.index('guard !busy, !engine.isRunning'))
        self.assertIn('else if busy {\n            cancel()', cut('    func escape()', '    func hush()'))   # Esc still stops the job

    def test_the_old_job_cannot_touch_the_new_ask(self):
        spawn = cut('    func spawn()', '    func unwarm()')
        self.assertLess(spawn.index('if self.proc !== p { self.aside(p, line); continue }'), spawn.index('if line == "! setup"'))
        self.assertLess(spawn.index('self.asides.removeValue(forKey: ObjectIdentifier(p)) == false { self.announce('), spawn.index('a cancelled run ending late must not touch the next one'))
        accept = cut('    func accept(_ id', '    func launch()', SOURCE.index('final class AgentPanels'))
        self.assertIn('let elsewhere = app.busy || app.engine.isRunning', accept); self.assertIn('if !elsewhere { app.js("agentStarted",row) }', accept)

    def test_stop_that_reaches_the_supervisor(self):
        self.assertIn('if line.hasPrefix("■ ") { agentsUI.send(["action": "stop", "id": String(line.dropFirst(2))]); continue }', cut('    func spawn()', '    func unwarm()'))

    @unittest.skipUnless(shutil.which('swiftc'), 'needs the Mac compiler')
    def test_the_apps_own_methods(self):
        swift = '''import Foundation
final class Panels { var briefs: [[String: Any]] = []; func prepare(_ brief: [String: Any]) { briefs.append(brief) } }
let agentsUI = Panels()
final class Harness {
    var busy = true, proc: Process? = Process(), agentMoveFile = "", askFile = "card", retryOffer = true, calls: [String] = [], said: [String] = [], hushed = 0
''' + cut('    var asides:', '\n') + '''
    func js(_ name: String, _ value: Any? = nil) { calls.append(name) }
    func announce(_ line: String) { said.append(line) }
    func fillerHush() { hushed += 1 }
''' + cut('    func moveToAgent()', '    func gone()') + cut('    func setAside()', '    func clearPointContext()') + '''}
let file = NSTemporaryDirectory() + "talk-over-" + UUID().uuidString
let early = Harness()
precondition(!early.setAside() && early.busy && early.proc != nil && early.asides.isEmpty, "A job that cannot move was set aside")
let h = Harness(), p = h.proc!; h.agentMoveFile = file
precondition(h.setAside(), "The job did not move")
precondition((try? String(contentsOfFile: file, encoding: .utf8)) == "go", "The worker was not told")
precondition(!h.busy && h.proc == nil && h.askFile.isEmpty && !h.retryOffer && h.hushed == 1, "The box is not free")
precondition(h.asides[ObjectIdentifier(p)] == false, "The old job is not remembered")
h.aside(p, "▸ Reading a page"); h.aside(p, "… half an answer")
precondition(h.said.isEmpty && h.asides[ObjectIdentifier(p)] == false, "Progress of the old job came through")
h.aside(p, "⤴ {\\"title\\":\\"Jobs\\"}")
precondition(agentsUI.briefs.count == 1 && h.asides[ObjectIdentifier(p)] == true && h.said.isEmpty, "The hand-off was lost")
let quick = Harness(), q = quick.proc!; quick.agentMoveFile = file; _ = quick.setAside(); quick.aside(q, "✓ Paris.")
precondition(quick.said == ["Paris."] && quick.asides[ObjectIdentifier(q)] == true, "An answer that came first was lost")
let stuck = Harness(); stuck.agentMoveFile = "/no/such/folder/file"
precondition(!stuck.setAside() && stuck.busy && stuck.proc != nil, "A job that was never told to move was set aside")
try? FileManager.default.removeItem(atPath: file)
print("talk over checks ok")
'''
        with tempfile.TemporaryDirectory() as tmp:
            file, binary = Path(tmp) / 'main.swift', Path(tmp) / 'talk'
            file.write_text(swift, encoding='utf-8')
            built = subprocess.run(['swiftc', str(file), '-o', str(binary)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertIn('talk over checks ok', ran.stdout, ran.stderr)


if __name__ == '__main__': unittest.main()
