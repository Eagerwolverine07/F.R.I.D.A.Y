"""The week of Whisper (22 Dec 2026): Apple listens whenever Whisper can't, the reason is written where she looks,
and everything heard leaves one line in hearing.jsonl to judge the week by. Runs the real Swift, cut out of Atticus.swift."""
import json, os, shutil, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

from tests import run_swift

SOURCE = (Path(__file__).resolve().parents[1] / 'Atticus.swift').read_text()


def cut(start, end):
    a = SOURCE.index(start)
    return SOURCE[a:SOURCE.index(end, a)]


def engine():
    return '''import Foundation
#if os(Linux)   // that Foundation lacks withLock; macOS has it
extension NSLock { func withLock<T>(_ body: () throws -> T) rethrows -> T { lock(); defer { unlock() }; return try body() } }
#endif
enum Prefs { static var path = ProcessInfo.processInfo.environment["ATTICUS_DIR"]! + "/settings.json"; static var model = "whisper"
    static func str(_ k: String) -> String { k == "speechModel" ? model : "turbo" } }
final class Whisper {
    var server: String?, have: Set<String> = [], failNext: Error?
    let lock = NSLock()
    struct Model { let id: String }
    static func model(_ id: String) -> Model { Model(id: id) }
    func refresh() {}
    func pass(_ pcm: [Float], prompt: String) async throws -> String { if let e = failNext { throw e }; return "heard" }
''' + cut('    // While Whisper is on trial', '    private struct Download {') \
    + cut('    var ready: Bool {', '    func status()') \
    + cut('    func transcribe(_ pcm: [Float]', '    private func pass(') + '''}
func problems() -> [String] { ((try? String(contentsOfFile: Whisper.folder + "/tasks-problems.log", encoding: .utf8)) ?? "").split(separator: "\\n").map(String.init) }
'''


class HearingTrial(unittest.TestCase):
    def scratch(self):
        root = tempfile.mkdtemp(prefix='friday-hearing-'); self.addCleanup(shutil.rmtree, root, True)
        p = patch.dict(os.environ, {'ATTICUS_DIR': root}); p.start(); self.addCleanup(p.stop)
        return Path(root)

    def test_apple_takes_over_when_whisper_is_not_set_up_or_fails(self):
        self.scratch()
        run_swift(self, engine() + '''
let w = Whisper()
precondition(!w.ready)                                   // nothing installed: Apple listens
precondition(problems().count == 1 && problems()[0].hasSuffix("Hearing: Whisper isn't set up, so Apple listened instead."))
precondition(!w.ready && problems().count == 1)          // said once, not at every key press
w.server = "/bin/whisper-server"; w.have = ["turbo"]
precondition(w.ready)
Whisper.saidAt = .distantPast
struct Broke: LocalizedError { var errorDescription: String? { "server fell over" } }
let done = DispatchSemaphore(value: 0)
Task {
    let fine = try await w.transcribe([], prompt: "")
    precondition(fine == "heard" && w.ready)
    w.failNext = CancellationError()
    _ = try? await w.transcribe([], prompt: "")
    precondition(w.ready)                                // a cancelled pass is not a failure
    w.failNext = Broke()
    do { _ = try await w.transcribe([], prompt: ""); fatalError("the failure was swallowed") } catch {}
    precondition(!w.ready)
    precondition(problems().count == 2 && problems()[1].contains("Whisper failed (server fell over)"), problems().joined())
    Whisper.failedAt = Date().addingTimeInterval(-601)
    precondition(w.ready)                                // tried again after ten minutes
    done.signal()
}
done.wait()
''')

    def test_each_thing_heard_leaves_one_line(self):
        root = self.scratch()
        run_swift(self, engine() + '''
let keep = Whisper.keepRecord()
func say(_ engine: String, _ words: String) { NotificationCenter.default.post(name: Notification.Name("FridayHeard"), object: nil, userInfo: ["engine": engine, "seconds": 2.5, "wait": 0.75, "ok": true, "words": words]) }
say("whisper", "tailor my resume\\nfor this role"); Prefs.model = "speech"; say("apple", "open NordVPN")
''')
        rows = [json.loads(line) for line in (root / 'hearing.jsonl').read_text().splitlines()]
        self.assertEqual([(r['engine'], r['chosen'], r['wait'], r['seconds'], r['ok']) for r in rows], [('whisper', 'whisper', 0.75, 2.5, True), ('apple', 'speech', 0.75, 2.5, True)])
        self.assertEqual(rows[0]['words'], 'tailor my resume\nfor this role')
        self.assertEqual((root / 'hearing.jsonl').stat().st_mode & 0o777, 0o600)

    def test_giving_up_on_whisper_counts_as_a_failure_but_other_misses_do_not(self):
        self.scratch()
        run_swift(self, engine() + '''
let keep = Whisper.keepRecord()
func say(_ engine: String, _ ok: Bool, _ wait: Double) { NotificationCenter.default.post(name: Notification.Name("FridayHeard"), object: nil, userInfo: ["engine": engine, "seconds": 2.0, "wait": wait, "ok": ok, "words": ""]) }
say("apple", false, 12); say("whisper", true, 12); say("whisper", false, 2)
precondition(problems().isEmpty && Whisper.failedAt == .distantPast)
say("whisper", false, 11.9)
precondition(problems().count == 1 && problems()[0].contains("took too long") && Date().timeIntervalSince(Whisper.failedAt) < 5)
''')

    def test_the_app_is_wired_to_them(self):
        start = cut('    func start(dictate: Bool, quiet: Bool = false)', '    func heard(')
        self.assertIn('let whisper = Prefs.str("speechModel") == "whisper" && Whisper.shared.ready', start)
        self.assertNotIn('Whisper isn’t set up yet', SOURCE)
        self.assertIn('hearingRecord = Whisper.keepRecord()', SOURCE)
        stop = SOURCE[SOURCE.index('    func stop()', SOURCE.index('final class App')):SOURCE.index('    func applyReplacement(')]
        self.assertEqual(stop.count('Notification.Name("FridayHeard")'), 1)
        self.assertIn('"engine": whisperListen ? "whisper" : "apple"', stop)
        self.assertIn('"words": dictating ? "" : text]', stop)
        self.assertLess(stop.index('let released = Date()'), stop.index('let once'))

    def test_base_en_is_offered_and_live_words_wait_for_a_second_of_sound(self):
        self.assertIn('Model(id: "base.en", name: "Base (English)", file: "ggml-base.en.bin", sha256: "a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002"', SOURCE)
        guard = cut('        guard secs >= 1,', ' else { return }').replace('        guard ', '')
        run_swift(self, '''import Foundation
func live(_ secs: Double) -> Bool {
    let whisperSent = 0.0, whisperAsked = Date.distantPast, quiet = 0.0, whisperVoice = Date.distantPast
    guard ''' + guard + ''' else { return false }
    return true
}
precondition(!live(0.5) && !live(0.99) && live(1.0) && live(4))
print("ok")
''')

    def test_near_silence_never_reaches_whisper(self):
        run_swift(self, 'import Foundation\nenum W {\n' + cut('    static func loudness', '    // What Whisper is told') + '''}
func tone(_ level: Float, _ secs: Double) -> [Float] { (0..<Int(secs * 16000)).map { sin(Float($0) * 0.2) * level * 1.4142 } }
precondition(abs(W.loudness(tone(0.05, 2)) - 0.05) < 0.002)
precondition(W.loudness(tone(0.05, 0.4) + tone(0.001, 5)) > 0.04)        // one short word in a long quiet hold
precondition(W.loudness(tone(0.5, 0.15) + tone(0.001, 5)) < 0.007)       // a knock is no voice
precondition(W.loudness(tone(0.004, 5)) < 0.007 && W.loudness([]) == 0 && W.loudness([0.5]) == 0)
''')
        self.assertIn('let loud = Self.loudness(pcm)\n        guard pcm.count > 16000 * 3 / 10, loud >= 0.007 else { return "" }', SOURCE)
        self.assertIn('* 14))', SOURCE); self.assertIn('if whisper && v > 0.1', SOURCE)   # 0.1 / 14: the same line between voice and room

    def test_whisper_is_only_told_names_somebody_could_say(self):
        run_swift(self, 'import Foundation\nenum W {\n' + cut('    static func prompt(', '    private func pass(') + '''}
let got = W.prompt(["Lacy", "I-9", "F.R.I.D.A.Y", "Famous songs 🔥", "My playlist #10", "🔥", "90’s Kid📼", "A name far too long for anybody to ever say aloud", "Beyoncé", "Unc  music"])
precondition(got == "Lacy, I-9, F.R.I.D.A.Y, Famous songs, 90’s Kid, Beyoncé, Unc music", got)
let many = W.prompt((0..<200).map { "name \\($0)" })
precondition(many.count <= 600 && many.count > 580 && many.hasSuffix(many.components(separatedBy: ", ").last!) && many.components(separatedBy: ", ").allSatisfy { $0.hasPrefix("name ") && $0.count > 5 })
precondition(W.prompt([]) == "")
''')
        self.assertIn('whisperPrompt = Whisper.prompt(hints)', SOURCE)
        self.assertIn('"AlphaSense", "new Claude chat"]', SOURCE)

    def test_the_server_is_not_asked_to_listen_twice(self):
        ask = cut('    private func pass(', '    static func wav(')
        self.assertIn('if !auto { field("no_language_probabilities", "true") }', ask)
        self.assertLess(ask.index('no_language_probabilities'), ask.index('upload(for: r'))
        self.assertIn('if auto, pcm.count >= 32000, let top = (json["language_probabilities"]', ask)   # the one reader of the answer it costs

    def test_a_smaller_english_model_is_on_offer(self):
        self.assertIn('Model(id: "small.en", name: "Small (English)", file: "ggml-small.en-q5_1.bin", sha256: "bfdff4894dcb76bbf647d56263ea2a96645423f1669176f4844a1bf8e478ad30", bytes: 190098681)', SOURCE)
        page = (Path(__file__).resolve().parents[1] / 'ui/settings.html').read_text()
        for known in __import__('re').findall(r'Model\(id: "([^"]+)", name:', SOURCE): self.assertIn(f'<option value="{known}">', page)

    def test_cloud_next_to_a_claude_thing_is_claude(self):
        import atticus
        with patch.object(atticus, 'HEARING_FIXES', '/nonexistent'):
            for said, meant in (('Open Cloud Desktop', 'Open Claude desktop'), ('open a new cloud chat', 'open a new Claude chat'), ('Open my cloud project F.R.I.D.A.Y', 'Open my Claude project F.R.I.D.A.Y'),
                                ('is there a cloud over Strongsville', None), ('open iCloud chat', None), ('back up to the cloud', None), ('play unk music', 'play unc music')):
                self.assertEqual(atticus.fix_hearing(said), meant or said)

if __name__ == '__main__':
    unittest.main()
