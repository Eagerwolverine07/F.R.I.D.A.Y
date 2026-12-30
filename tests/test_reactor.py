"""Amber's final reactor design (25 Dec): idle, listening, thinking, speaking, each tied to what F.R.I.D.A.Y is really doing, with voice bars
that move only on real sound. Read off the real page in a browser, and the app's side from its source (Swift compiles only on her Mac)."""
import importlib.util, json, os, shutil, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / 'ui' / 'control.html').read_text(); SWIFT = (ROOT / 'Atticus.swift').read_text()
NODE = shutil.which('node')
MODULES = subprocess.run(['npm', 'root', '-g'], stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout.strip() if NODE and shutil.which('npm') else ''

SCRIPT = r"""
const { chromium } = require('playwright')
;(async () => {
  const b = await chromium.launch(), out = {}, url = process.argv[1]
  const open = async o => { const p = await b.newPage({ viewport: { width: 1410, height: 818 }, ...o }); await p.goto(url); return p }
  const p = await open(), wait = ms => p.waitForTimeout(ms)
  const look = () => p.evaluate(() => ({
    words: document.getElementById('mode').textContent, core: getComputedStyle(document.querySelector('.core')).animationName,
    extra: ['rip', 'voice', 'comet'].flatMap(c => [...document.querySelectorAll('.' + c)].filter(e => getComputedStyle(e).display !== 'none').map(() => c)),
    turn: ['.r1l', '.r2l', '.r3l', '.g1', '.g2', '.g3'].map(s => { const a = document.querySelector(s).getAnimations()[0]; return Math.round(a.effect.getTiming().duration / a.playbackRate / 100) / 10 }) }))
  const reach = () => p.evaluate(() => [...document.querySelectorAll('.voice line')].filter(e => e.getClientRects().length).map(e => Math.round((.85 - parseFloat(getComputedStyle(e).strokeDashoffset)) / .85 * 100) / 100))
  // the page's own frames, stepped by hand 40 ms at a time, so a slow machine sees the same thing
  await p.evaluate(() => { let t = 1e6, due = []; const real = requestAnimationFrame; (window.byHand = on => { window.requestAnimationFrame = on ? f => due.push(f) : real })(true); window.frames40 = (n, v) => { while (n-- > 0) { t += 40; if (v !== null) control.level(v); const now = due; due = []; now.forEach(f => f(t)) } } })
  const say = (v, ms) => p.evaluate(([v, n]) => frames40(n, v), [v, ms / 40]), quiet = ms => say(null, ms)
  const running = () => p.evaluate(() => wave.running)
  for (const m of ['standby', 'hear', 'busy', 'talk']) { await p.evaluate(m => control.mode(m), m); await wait(60); out[m] = await look() }
  out.report = await p.evaluate(() => { control.mode('busy'); return [control.overviewInfo().states, document.body.className] })
  for (const m of ['hear', 'talk']) {
    const o = out[m]; await p.evaluate(m => control.mode(m), m); await quiet(400); o.silent = await reach(); o.silentRunning = await running()
    await say(1, 200); o.start = await reach(); await say(1, 2200); o.loud = await reach(); await say(.3, 2200); o.soft = await reach()
    await quiet(2600); o.after = await reach(); o.afterRunning = await running()
  }
  await p.evaluate(() => { control.mode('talk'); for (const v of [NaN, -1, undefined]) control.level(v) }); await quiet(200); out.nonsense = [await reach(), await running()]
  await p.evaluate(() => control.level(50)); await say(50, 2200); out.capped = Math.max(...await reach())
  await p.evaluate(() => control.mode('hear')); out.switched = await reach()
  for (const m of ['standby', 'busy']) { await p.evaluate(m => control.mode(m), m); await quiet(100); await p.evaluate(() => control.level(1)); out[m].moves = await running() }
  await p.evaluate(() => { control.mode('talk'); control.level(1); control.pause(true) }); await quiet(200); out.hidden = await running()
  await p.evaluate(() => control.pause(false))
  // where a ring stands just before and just after a change of state: it must carry on, not jump
  out.jump = await p.evaluate(() => { const at = () => { const a = document.querySelector('.g1').getAnimations()[0]; return a.effect.getComputedTiming().progress }
    control.mode('standby'); const was = at(); control.mode('busy'); return Math.abs(at() - was) })
  // everything outside her own column, with her widest parts unseen and with them out: the same picture, dot for dot
  for (const m of ['hear', 'talk']) {
    await p.evaluate(m => { control.mode(m); for (const a of document.getAnimations()) if (!a.effect.target.closest('.reactor')) { a.pause(); a.currentTime = 0 } }, m); await say(1, 1800)
    const shot = async v => { await p.evaluate(v => { document.getElementById('clock').parentElement.style.visibility = 'hidden'; for (const e of document.querySelectorAll('.rip *, .voice *, .base *, .r1l *')) e.style.visibility = v
        for (const e of document.querySelectorAll('.rip')) { const a = e.getAnimations()[0]; if (a) { a.pause(); a.currentTime = 1200 } } }, v); await p.evaluate(() => byHand(false)); await wait(60); const s = (await p.screenshot()).toString('base64'); await p.evaluate(() => byHand(true)); return s }
    const two = [await shot('hidden'), await shot('')]
    out[m].spill = await p.evaluate(async two => {
      const q = document.querySelector('.center').getBoundingClientRect(), d = []
      for (const s of two) { const i = new Image(); i.src = 'data:image/png;base64,' + s; await i.decode(); const c = document.createElement('canvas'); c.width = innerWidth; c.height = innerHeight; const g = c.getContext('2d'); g.drawImage(i, 0, 0); d.push(g.getImageData(0, 0, c.width, c.height).data) }
      let outside = 0, inside = 0
      for (let i = 0; i < d[0].length; i += 4) { const x = i / 4 % innerWidth, y = Math.floor(i / 4 / innerWidth); if (Math.abs(d[0][i] - d[1][i]) < 3) continue
        if (x < q.left - 14 || x >= q.right + 14 || y < q.top - 14 || y >= q.bottom) outside++; else inside++ }
      return { outside, inside } }, two)
  }
  const still = await open({ reducedMotion: 'reduce' })
  out.still = await still.evaluate(async () => { control.mode('talk'); control.level(1); await new Promise(r => setTimeout(r, 200)); return [document.querySelectorAll('.reactor *').length > 0, document.getAnimations().length, wave.running] })
  await b.close(); process.stdout.write(JSON.stringify(out))
})().catch(e => { console.error(e); process.exit(1) })
"""


@unittest.skipUnless(MODULES and os.path.isdir(os.path.join(MODULES, 'playwright')), 'needs a browser')
class FourStates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        done = subprocess.run([NODE, '-e', SCRIPT, (ROOT / 'ui' / 'control.html').as_uri()], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env={**os.environ, 'NODE_PATH': MODULES})
        if done.returncode: raise AssertionError(done.stderr[-2000:])
        cls.o = json.loads(done.stdout)

    def test_each_state_is_the_one_in_the_design(self):
        want = {'standby': ('STANDING BY', 'breathe', [], [70, 48, 12, 22, 17, 13]), 'hear': ('LISTENING', 'breathe', ['rip'] * 3 + ['voice'], [40, 24, 12, 14, 10, 7]),
                'busy': ('THINKING', 'pulse', ['comet'], [7, 4, 3, 2.8, 2.1, 1.5]), 'talk': ('SPEAKING', 'beat', ['rip'] * 3 + ['voice'], [40, 24, 12, 14, 10, 7])}
        for m, (words, core, extra, turn) in want.items():
            self.assertEqual([self.o[m][k] for k in ('words', 'core', 'extra', 'turn')], [words, core, extra, turn], m)
            self.assertEqual(self.o['report'][0][m], {'words': words, 'extra': len(extra), 'turn': turn})   # what the installer reads in the real window
        self.assertEqual(self.o['report'][1].split(), ['busy'])   # and looking changes nothing

    def test_the_bars_follow_the_sound_and_only_the_sound(self):
        for m in ('hear', 'talk'):
            o = self.o[m]
            self.assertEqual((set(o['silent']), len(o['silent']), o['silentRunning']), ({0}, 96, False), m)   # quiet: short stubs, no work at all
            self.assertGreater(o['start'][0], .5, m); self.assertEqual(o['start'][48], 0, m)   # a new sound begins at the top...
            self.assertEqual(o['start'][1:48], o['start'][:48:-1], m)   # ...and flows down both sides alike
            self.assertGreater(min(o['loud']), .95, m); self.assertAlmostEqual(max(o['soft']), .3, delta=.02); self.assertAlmostEqual(min(o['soft']), .3, delta=.02)
            self.assertEqual((set(o['after']), o['afterRunning']), ({0}, False), m)

    def test_nothing_moves_the_bars_wrongly(self):
        self.assertEqual((set(self.o['nonsense'][0]), self.o['nonsense'][1]), ({0}, False))
        self.assertLessEqual(self.o['capped'], 1); self.assertGreater(self.o['capped'], .95)   # and one bad number never deadens them
        self.assertEqual(set(self.o['switched']), {0})   # her last words never show as yours
        self.assertFalse(self.o['standby']['moves']); self.assertFalse(self.o['busy']['moves']); self.assertFalse(self.o['hidden'])

    def test_a_change_of_state_never_makes_the_rings_jump(self): self.assertLess(self.o['jump'], .01)

    def test_no_other_panel_is_touched(self):
        for m in ('hear', 'talk'): self.assertEqual(self.o[m]['spill']['outside'], 0, m); self.assertGreater(self.o[m]['spill']['inside'], 5000, m)

    def test_no_movement_when_movement_is_off(self): self.assertEqual(self.o['still'], [True, 0, False])


class RealSound(unittest.TestCase):
    def body(self, start, end): i = SWIFT.index(start); return SWIFT[i:SWIFT.index(end, i)]

    def test_the_state_is_what_she_is_doing(self):
        mirror = self.body('    func mirror() {', '\n    }\n')
        self.assertIn('let mode = app.doing', mirror)
        doing = self.body('    var doing: String {', '\n    }\n')   # one answer for the dashboard, the panel and the floating reactor
        self.assertIn('let talking = voice?.isRunning == true || fillerPlayer.playing || drawing.voice?.isRunning == true', doing)   # every way she speaks
        self.assertIn('talking ? "talk" : engine.isRunning ? "hear" : busy ? "busy" : "standby"', doing)

    def test_the_levels_come_from_the_sound_itself(self):
        player = self.body('    final class StreamPlayer {', '    final class SpeechPiece')
        self.assertEqual(player.count('installTap'), 1); self.assertIn('attached = true\n', player[:player.index('installTap')])   # twice on one player crashes the app
        self.assertIn('if !attached {', player[:player.index('installTap')]); self.assertIn('self?.loud?(v)', player)
        filler = self.body('    final class FillerPlayer', '    lazy var fillerPlayer')
        for piece in ('p.isMeteringEnabled = true', 'guard p.isPlaying else { t.invalidate(); return }', 'p.updateMeters(); self?.loud?(min(1,'): self.assertIn(piece, filler)
        for wired in ('p.loud = { controlRoom.relay("level", $0) }', 'f.loud = { controlRoom.relay("level", $0) }', '{ self?.js("level", v) } else { controlRoom.relay("level", v) }'): self.assertIn(wired, SWIFT)

    def test_the_silent_sound_check_runs_her_own_player(self):
        spec = importlib.util.spec_from_file_location('voice_levels', ROOT / 'tools' / 'voice_levels.py'); t = importlib.util.module_from_spec(spec); spec.loader.exec_module(t)
        source = t.source(SWIFT)
        for piece in ('final class StreamPlayer {', 'installTap', 'outputVolume = 0', '        let engine = AVAudioEngine()'): self.assertIn(piece, source)
        self.assertEqual(source.count('{'), source.count('}')); self.assertLess(source.index('outputVolume = 0'), source.index('p.enqueue(pcm)'))   # muted before the first sound
        good = [1.0] * 12 + [.103] * 12
        self.assertEqual(t.wrong(good), '')
        for bad in ([], [0] * 25, [1.0] * 25, [.103] * 25, good[::-1], good[10:14]): self.assertNotEqual(t.wrong(bad), '', bad)

    def test_a_hidden_window_gets_nothing(self):
        relay = self.body('    func relay(', '\n    }\n')
        self.assertLess(relay.index('guard showing'), relay.index('control.level(')); self.assertIn('if call == "level", let v = arg as? Double', relay)

    def test_no_bar_is_made_up(self):
        script = PAGE[PAGE.index('const wave = '):PAGE.index("document.querySelectorAll('[data-say]')")]
        for fake in ('Math.random', 'Math.sin', 'jitter'): self.assertNotIn(fake, script)


if __name__ == '__main__': unittest.main()
