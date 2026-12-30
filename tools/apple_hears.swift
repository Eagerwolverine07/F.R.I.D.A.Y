// What Apple's hearing makes of recordings, on the Mac only: apple_hears <file.wav>... prints "seconds<TAB>words" for each, in order.
import AVFoundation
import Speech

let hints = (ProcessInfo.processInfo.environment["HINTS"] ?? "").components(separatedBy: ", ")
for path in CommandLine.arguments.dropFirst() {
    // the same module the app listens with
    let transcriber = SpeechTranscriber(locale: Locale(identifier: "en-US"), transcriptionOptions: [], reportingOptions: [], attributeOptions: [])
    if let need = try await AssetInventory.assetInstallationRequest(supporting: [transcriber]) { try await need.downloadAndInstall() }
    let began = Date(), analyzer = SpeechAnalyzer(modules: [transcriber]), context = AnalysisContext()
    context.contextualStrings[.general] = hints
    try await analyzer.setContext(context)
    async let heard = transcriber.results.reduce(into: "") { all, part in if part.isFinal { all += String(part.text.characters) } }
    if let last = try await analyzer.analyzeSequence(from: AVAudioFile(forReading: URL(fileURLWithPath: path))) { try await analyzer.finalizeAndFinish(through: last) }
    else { await analyzer.cancelAndFinishNow() }
    let text = try await heard
    print(String(format: "%.2f", Date().timeIntervalSince(began)) + "\t" + text.split(whereSeparator: \.isWhitespace).joined(separator: " "))
    fflush(stdout)
}
