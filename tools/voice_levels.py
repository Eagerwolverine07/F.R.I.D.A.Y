"""Do real loudness readings come out of Friday's own voice player on this Mac? Plays a loud then a soft tone through it, muted, so nothing is heard.
Exits 0 when they do, 3 when there is no sound output to try it on, 1 otherwise."""
import json, os, subprocess, sys, tempfile

TRY = """
let p = App.StreamPlayer()
var seen: [Double] = []
p.loud = { seen.append($0) }
guard p.begin() else { exit(3) }
p.engine.mainMixerNode.outputVolume = 0   // the readings are taken before this, so she stays silent
var pcm = Data()
for i in 0..<24000 {
    let size = i < 12000 ? 8000.0 : 800.0
    var s = Int16(sin(Double(i) * 2 * Double.pi * 220 / 24000) * size).littleEndian
    withUnsafeBytes(of: &s) { pcm.append(contentsOf: $0) }
}
p.enqueue(pcm)
RunLoop.main.run(until: Date().addingTimeInterval(1.8))
p.rest()
print(seen)
"""


def source(app):
    start = app.index('    final class StreamPlayer {'); player = app[start:app.index('    final class SpeechPiece', start)]
    player = player.replace('private let engine = AVAudioEngine()', 'let engine = AVAudioEngine()')
    return 'import Foundation\nimport AVFoundation\nimport CoreGraphics\nfinal class App {\n    static let pcmRate = 24000.0\n' + player + '}\n' + TRY


def wrong(seen):   # '' when the readings are the loud tone and then the soft one
    loud, soft = [i for i, v in enumerate(seen) if v > .9], [i for i, v in enumerate(seen) if .07 < v < .14]
    if len(loud) < 6 or len(soft) < 6: return f'{len(seen)} readings, {len(loud)} loud and {len(soft)} soft'
    return '' if loud[0] < soft[0] and loud[-1] < soft[-1] else 'the loud part did not come first'


def main():
    with tempfile.TemporaryDirectory() as folder:
        path, tried = os.path.join(folder, 'main.swift'), os.path.join(folder, 'try')
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Atticus.swift')) as f: text = source(f.read())
        with open(path, 'w') as f: f.write(text)
        built = subprocess.run(['swiftc', path, '-o', tried], stdin=subprocess.DEVNULL, capture_output=True, text=True)
        if built.returncode: print('it does not build: ' + built.stderr[:1500]); return 1
        ran = subprocess.run([tried], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        if ran.returncode == 3: print('no sound output right now'); return 3
        if ran.returncode: print(f'it stopped (exit {ran.returncode}): ' + ran.stderr[-1500:]); return 1
        why = wrong(json.loads(ran.stdout)); print(why or 'loud and soft both came through'); return 1 if why else 0


if __name__ == '__main__': sys.exit(main())
