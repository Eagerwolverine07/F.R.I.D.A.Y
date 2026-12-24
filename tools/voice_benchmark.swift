// The voice test's Mac-only half: records one sentence and stops by itself when she does.
import AVFoundation

func die(_ why: String, _ code: Int32 = 1) -> Never { FileHandle.standardError.write(Data((why + "\n").utf8)); exit(code) }
let args = Array(CommandLine.arguments.dropFirst())
guard args.count == 2, args[0] == "record" else { die("usage: record <file.wav>") }
let url = URL(fileURLWithPath: args[1])

guard await AVCaptureDevice.requestAccess(for: .audio) else { die("Terminal may not use the microphone. Allow it in System Settings, Privacy & Security, Microphone.", 3) }
let rec = try AVAudioRecorder(url: url, settings: [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: 16000, AVNumberOfChannelsKey: 1, AVLinearPCMBitDepthKey: 16, AVLinearPCMIsFloatKey: false])
rec.isMeteringEnabled = true
guard rec.record() else { die("The microphone did not start.", 3) }
func level() -> Float { Thread.sleep(forTimeInterval: 0.1); rec.updateMeters(); return rec.averagePower(forChannel: 0) }
let room = (0..<6).map { _ in level() }.sorted()[2]   // how loud the room is before she speaks
let voice = min(max(room + 12, -45), -20)
print("  >>> read it now"); fflush(stdout)
var spoke = false, quiet = 0.0, waited = 0.0
while waited < 15, !(spoke && quiet >= 1.2) {
    if level() > voice { spoke = true; quiet = 0 } else { quiet += 0.1 }
    waited += 0.1
}
rec.stop()
if !spoke { die("I heard nothing.", 2) }
