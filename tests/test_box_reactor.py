"""The chat panel and the floating reactor (Friday 2.31): the dashboard's own reactor in the small places, what the panel shows in
each state, and the answer cards. Read off the real pages in a browser, put together exactly as Swift's loadPage does it."""
import json, os, re, subprocess, tempfile, unittest
from pathlib import Path

from tests import run_swift
from tests.test_reactor import MODULES, NODE

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / 'Atticus.swift').read_text(); CONTROL = (ROOT / 'ui/control.html').read_text()


def cuts():
    """The three pieces Swift cuts out of control.html, by the marks written in reactorMarkup() itself."""
    body = SWIFT[SWIFT.index('func reactorMarkup()'):SWIFT.index('func loadPage(')]
    marks = [json.loads(f'["{a}","{b}"]') for a, b in re.findall(r'cut\("((?:\\.|[^"\\])*)", "((?:\\.|[^"\\])*)"\)', body)]
    return [CONTROL[CONTROL.index(a):CONTROL.index(b, CONTROL.index(a) + len(a))] for a, b in marks]


def page(name):
    look, moves, shapes = cuts(); text = (ROOT / 'ui' / name).read_text()
    for mark, value in (('/*ORBS*/', (ROOT / 'ui/orbs.js').read_text()), ('/*REACTORJS*/', (ROOT / 'ui/reactor.js').read_text()), ('<!--REACTOR-->', f'<style>{look}{moves}</style>{shapes}')):
        text = text.replace(mark, value)
    return text


SCRIPT = r"""
const { chromium } = require('playwright'), out = {}, errors = []
;(async () => {
  const b = await chromium.launch(), open = async (file, o = {}) => {
    const p = await b.newPage({ viewport: { width: 380, height: 700 }, ...o }); p.on('pageerror', e => errors.push(e.message))
    await p.addInitScript(() => { window.posts = []; window.webkit = { messageHandlers: { c: { postMessage: m => posts.push(m) }, h: { postMessage: h => window.H = h } } } })
    await p.goto('file://' + process.argv[1] + '/' + file); return p }
  // the reactor that rests on screen
  const r = await open('reactor.html', { viewport: { width: 68, height: 68 } })
  const look = () => r.evaluate(() => { const root = document.getElementById('orb').shadowRoot, seen = s => [...root.querySelectorAll(s)].filter(e => getComputedStyle(e).display !== 'none').length
    const all = root.getAnimations()
    return { running: all.filter(a => a.playState === 'running').length, all: all.length, core: getComputedStyle(root.querySelector('.core')).animationName, extra: [seen('.rip'), seen('.voice'), seen('.comet')],
      speed: ['.r1l', '.g3'].map(s => +root.querySelector(s).getAnimations()[0].playbackRate.toFixed(3)) } })
  out.rest = await look()
  for (const m of ['hear', 'busy', 'talk']) { await r.evaluate(m => reactor.mode(m), m); await r.waitForTimeout(40); out[m] = await look() }
  const reach = () => r.evaluate(() => [...document.getElementById('orb').shadowRoot.querySelectorAll('.voice line')].filter(e => e.getClientRects().length).map(e => +(.85 - parseFloat(getComputedStyle(e).strokeDashoffset)).toFixed(2)))
  await r.evaluate(() => { reactor.level(NaN); reactor.level(-1) }); await r.waitForTimeout(150); out.silent = [...new Set(await reach())]
  await r.evaluate(() => { window.t = setInterval(() => reactor.level(1), 30) }); await r.waitForTimeout(400); out.loud = (await reach())[0]
  await r.evaluate(() => { clearInterval(t); reactor.mode('hear') }); out.switched = [...new Set(await reach())]
  await r.evaluate(() => reactor.mode('')); await r.waitForTimeout(40); out.back = (await look()).running
  out.frames = await r.evaluate(async () => { let n = 0; const real = requestAnimationFrame; window.requestAnimationFrame = f => { n++; return real(f) }
    const wait = ms => new Promise(r => setTimeout(r, ms)); reactor.mode('talk'); reactor.level(1); await wait(2600); const before = n; await wait(200); return [before > 5, n - before] })
  const still = await open('reactor.html', { reducedMotion: 'reduce' })
  out.still = await still.evaluate(() => { reactor.mode('talk'); reactor.level(1); const root = document.getElementById('orb').shadowRoot; return [root.getAnimations().length, root.querySelectorAll('.reactor *').length > 50] })

  // the panel
  const p = await open('ui.html'); await p.waitForFunction(() => window.ui)
  const now = () => p.evaluate(() => { const $ = s => document.querySelector(s), on = s => [...document.querySelectorAll('.turn:last-child ' + s)].some(e => e.getClientRects().length)
    return { says: getComputedStyle($('#status span'), '::before').content.replace(/"/g, '').replace('none', '') + $('#status').textContent, mode: $('#orb').className, dots: on('.dots'), me: on('.me'), step: on('.step'), tall: H } })
  const go = async (name, f, ...a) => { await p.evaluate(f, ...a); await p.waitForTimeout(60); out[name] = await now() }
  await go('empty', () => ui.size(360))
  await go('p_listen', () => ui.listen())
  await go('p_words', () => ui.words('What is on my calendar?'))
  await go('p_think', () => ui.think())
  await go('p_step', () => ui.line('▸ Checking your calendar'))
  await go('p_talk', () => { ui.line('✓ Two things.'); ui.talking(true) })
  await go('p_done', () => ui.talking(false))
  await go('p_work', () => { ui.listen(true); ui.words('Look it up'); ui.think(); ui.talking(true); ui.talking(false) })   // a filler over the work: back to thinking
  out.names = await p.evaluate(() => { ui.talking(true); return [getComputedStyle(document.getElementById('orb').shadowRoot.querySelector('.rip')).animationName, getComputedStyle(document.querySelector('.turn')).animationName, document.querySelector('.turn').getAnimations()[0]?.effect.getKeyframes().length] })
  out.meStill = await p.evaluate(() => [...document.querySelectorAll('.me')].map(e => { const all = e.shadowRoot.getAnimations(); return [all.length > 5, all.filter(a => a.playState === 'running').length] }))
  await p.evaluate(() => { ui.talking(false); ui.line('✓ Found it.'); ui.finished() })
  // the typing box
  out.compose = await p.evaluate(() => { const c = document.getElementById('comp'), a = document.getElementById('ask'), sent = () => posts.filter(m => m.send).map(m => m.send); posts.length = 0
    a.value = '  '; document.getElementById('send').click(); const none = sent().length; a.value = ' hello '; document.getElementById('send').click(); a.onkeydown({ key: 'Enter', target: a, preventDefault() {} })
    ui.listen(true); ui.think(); a.value = 'more'; document.getElementById('send').click(); const r = [c.offsetHeight, none, sent(), document.getElementById('status').textContent]
    a.value = ''; ui.line('✓ Ok.'); ui.finished(); ui.listen('dict'); r.push(c.offsetHeight, Array.isArray(H) && H[1], getComputedStyle(document.body, '::before').content); ui.dictate(false); return r })
  // the cards
  const at = (d, h, m = 0) => { const x = new Date(); x.setDate(x.getDate() + d); x.setHours(h, m, 0, 0); return x.toISOString() }
  const card = (events, more = 0) => p.evaluate(([events, more]) => { ui.line('▦ ' + JSON.stringify({ kind: 'calendar', events, more })); return document.querySelector('.turn:last-child .cal')?.innerText.split('\n').filter(Boolean) ?? null }, [events, more])
  await p.evaluate(() => { ui.listen(true); ui.words('Today?'); ui.think(); ui.line('… Two things are on the calendar today'); })
  out.today = await card([{ title: '<img src=x onerror="window.bad=1">Study', start: at(0, 10), end: at(0, 10, 30) }, { title: 'Call', start: at(0, 13), end: at(0, 14, 30) }, { title: 'Rent', start: at(0, 0), end: at(1, 0), allDay: true }])
  out.kept = await p.evaluate(() => document.querySelector('.turn:last-child .a').textContent)   // a card never wipes the answer on its way
  out.week = await card(Array.from({ length: 8 }, (_, i) => ({ title: 'E' + i, start: at(i, 9), end: at(i, 10) })), 3)
  out.gone = await card([])
  await card([{ title: 'A', start: at(0, 9), end: at(0, 10) }])
  out.opened = await p.evaluate(() => { ui.line('✓ Done.'); posts.length = 0; const r = document.querySelector('.cal .chip').getBoundingClientRect(); ui.tap([r.x + 5, r.y + 5]); return posts })
  out.song = await p.evaluate(async () => { const tick = () => new Promise(r => setTimeout(r, 20)), asked = () => posts.filter(m => m.song).pop()?.song, press = l => document.querySelector(`.song [aria-label="${l}"]`).click()
    const song = { title: 'Lover', artist: 'Taylor Swift', playing: true, at: 50000, length: 200000, art: null }, o = {}, shown = () => document.querySelector('.song')?.innerText.split('\n').filter(Boolean) ?? null
    ui.listen(true); ui.words('Play Lover'); ui.think(); ui.line('▦ {"kind":"song","uri":"spotify:track:a"}'); o.first = asked(); o.before = shown()
    ui.song([o.first.id, song]); await tick(); o.shown = shown(); o.bar = document.querySelector('.song .bar i').style.width
    press('Pause'); o.press = asked(); o.busy = document.querySelector('.song').inert; ui.song([o.first.id, { ...song, playing: false }]); o.paused = !!document.querySelector('.song [aria-label=Play]')
    press('Next song'); o.next = asked().ask; ui.song([o.first.id, { why: 'No device.' }]); o.refused = [shown().pop(), document.querySelector('.song').inert]
    ui.line('▦ {"kind":"song","uri":""}'); o.again = asked(); ui.song([o.first.id, song]); o.stale = shown(); ui.song([o.again.id, {}]); o.nothing = shown(); return o })
  out.bad = await p.evaluate(() => window.bad ?? 0); out.errors = errors
  console.log(JSON.stringify(out)); await b.close()
})().catch(e => { console.error(e); process.exit(1) })
"""


class ReactorPieces(unittest.TestCase):
    def test_swift_cuts_whole_pieces_out_of_the_dashboard(self):
        look, moves, shapes = cuts()
        self.assertEqual((look.count('{'), moves.count('{')), (look.count('}'), moves.count('}')))
        self.assertEqual((shapes.count('<div'), shapes.count('<svg')), (shapes.count('</div>'), shapes.count('</svg>')))
        for name in re.findall(r'animation: ?([a-z0-9]+)', look): self.assertIn('@keyframes ' + name, moves)   # every movement it uses comes along
        for page_name in ('ui.html', 'reactor.html'):
            text = (ROOT / 'ui' / page_name).read_text(); self.assertEqual((text.count('<!--REACTOR-->'), text.count('/*REACTORJS*/')), (1, 1), page_name)
        self.assertIn('html.contains("<!--REACTOR-->") ? reactorMarkup() : ""', SWIFT)

    def test_the_rings_turn_at_the_dashboards_own_speeds(self):
        turns = lambda text: re.search(r'TURNS = \{(.*?)\}', text, re.S)[1].replace(' ', '')
        self.assertEqual(turns((ROOT / 'ui/reactor.js').read_text()), turns(CONTROL))


@unittest.skipUnless(MODULES and os.path.isdir(os.path.join(MODULES, 'playwright')), 'needs a browser')
class PanelAndReactor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as folder:
            for name in ('ui.html', 'reactor.html'): (Path(folder) / name).write_text(page(name))
            done = subprocess.run([NODE, '-e', SCRIPT, folder], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env={**os.environ, 'NODE_PATH': MODULES, 'TZ': 'America/New_York'})
        if done.returncode: raise AssertionError(done.stderr[-2000:])
        cls.o = json.loads(done.stdout)

    def test_nothing_on_the_pages_fails(self): self.assertEqual((self.o['errors'], self.o['bad']), ([], 0))   # bad: an event's title ran as code

    def test_resting_costs_nothing_and_each_state_is_the_dashboards(self):
        self.assertEqual((self.o['rest']['running'], self.o['back']), (0, 0)); self.assertGreater(self.o['rest']['all'], 5)
        for m, core, extra, speed in (('hear', 'breathe', [3, 1, 0], [1.75, 1.857]), ('busy', 'pulse', [0, 0, 1], [10, 8.667]), ('talk', 'beat', [3, 1, 0], [1.75, 1.857])):
            self.assertEqual((self.o[m]['core'], self.o[m]['extra'], self.o[m]['speed']), (core, extra, speed), m); self.assertGreater(self.o[m]['running'], 5, m)
        self.assertEqual(self.o['still'], [0, True])   # Reduce Motion: drawn, never moving

    def test_the_bars_move_on_real_sound_only(self):
        self.assertEqual(self.o['silent'], [0]); self.assertGreater(self.o['loud'], .7); self.assertEqual(self.o['switched'], [0])
        self.assertEqual(self.o['frames'], [True, 0])   # all quiet: nothing is drawn any more

    def test_the_panel_says_and_shows_what_she_is_doing(self):
        want = {'empty': ('F.R.I.D.A.Y', '', False, False), 'p_listen': ('Listening…', 'hear', False, False), 'p_words': ('Listening…', 'hear', False, False), 'p_think': ('Thinking…', 'busy', True, True),
                'p_step': ('Thinking…', 'busy', False, True), 'p_talk': ('Speaking…', 'talk', False, True), 'p_done': ('F.R.I.D.A.Y', '', False, True), 'p_work': ('Thinking…', 'busy', True, True)}
        for name, (says, mode, dots, me) in want.items():
            got = self.o[name]; self.assertEqual((got['says'], got['mode'], got['dots'], got['me']), (says, mode, dots, me), name)
        self.assertTrue(self.o['p_step']['step']); self.assertEqual((self.o['empty']['tall'], self.o['p_listen']['tall']), (127, 426))

    def test_the_panels_own_movements_and_the_reactors_never_mix(self):
        self.assertEqual(self.o['names'][1], 'in'); self.assertNotEqual(self.o['names'][0], 'none'); self.assertEqual(self.o['meStill'], [[True, 0]] * 2)

    def test_the_typing_box_is_always_there_and_the_orange_button_sends(self):
        height, empty, sent, status, dictating, pill, border = self.o['compose']
        self.assertEqual((height, empty, sent), (44, 0, ['hello', 'hello'])); self.assertEqual(status, 'Finish or stop the current answer first')   # never lost while she works
        self.assertEqual((dictating, pill, border), (0, 36, 'none'))   # the dictation pill is as it was

    def test_the_calendar_card(self):
        self.assertEqual(self.o['today'], ['10:00 AM', '<img src=x onerror="window.bad=1">Study', '30 min', '1:00 PM', 'Call', '1.5 hrs', 'All day', 'Rent', 'Open calendar'])
        self.assertTrue(self.o['kept'].startswith('Two things'))
        week = self.o['week']; self.assertEqual([r for r in week if re.fullmatch(r'E\d', r)], ['E0', 'E1', 'E2', 'E3', 'E4', 'E5']); self.assertIn('+5 more', week)
        self.assertEqual(sum(', ' in r for r in week), 6)   # each day is named
        self.assertIsNone(self.o['gone']); self.assertIn({'calendar': True}, self.o['opened'])

    def test_the_song_card(self):
        s = self.o['song']; self.assertEqual((s['first']['ask'], s['before']), ('spotify:track:a', None))
        self.assertEqual(s['shown'], ['♪', 'Lover', 'Taylor Swift · on Spotify']); self.assertRegex(s['bar'], r'^25(\.\d)?%$')
        self.assertEqual((s['press'], s['busy'], s['paused'], s['next']), ({'id': s['first']['id'], 'ask': 'toggle'}, True, True, 'next'))
        self.assertEqual(s['refused'], ['No device.', False])   # it says why, and the buttons work again
        self.assertNotEqual(s['again']['id'], s['first']['id']); self.assertEqual((s['stale'], s['nothing']), (None, None))   # a late answer for the old card changes nothing


class FloatingReactorNative(unittest.TestCase):
    def test_it_stays_whole_on_a_screen_wherever_it_was_left(self):
        cut = lambda a, b: SWIFT[SWIFT.index(a):SWIFT.index(b, SWIFT.index(a))]
        run_swift(self, 'import Cocoa\nenum MeetingFrame {\n' + cut('    static func clamp(', '    // The same frame on another') + '}\nenum FloatingReactor {\n    static let side: CGFloat = 68\n' +
                  cut('    static func spot(', '    func place(save') + r'''}
let one = NSRect(x: 0, y: 40, width: 1470, height: 880), two = NSRect(x: 1470, y: 0, width: 1920, height: 1040), now = NSRect(x: 0, y: 0, width: 68, height: 68)
func at(_ p: NSPoint?, _ s: [NSRect]) -> NSPoint { FloatingReactor.spot(p, now, s) }
precondition(at(nil, [one, two]) == NSPoint(x: 1394, y: 48), "first time: the main screen's bottom right corner")
precondition(at(NSPoint(x: 300, y: 300), [one]) == NSPoint(x: 300, y: 300), "it stays where it was put")
precondition(at(NSPoint(x: -60, y: 900), [one]) == NSPoint(x: 0, y: 852), "never half off the screen")
precondition(at(NSPoint(x: 3000, y: 500), [one, two]) == NSPoint(x: 3000, y: 500), "nor pulled off the other screen")
precondition(one.contains(at(NSPoint(x: 3000, y: 500), [one])), "that screen was unplugged: it comes back")
precondition(at(NSPoint(x: CGFloat.nan, y: 5), [one]) == NSPoint(x: 1394, y: 48), "a broken setting is no place")
print("ok")
''')

    def test_the_cross_closes_and_the_rest_opens_or_drags(self):
        button = SWIFT[SWIFT.index('final class ReactorButton'):SWIFT.index('let app = App()')]
        run_swift(self, 'import Cocoa\n' + button + r'''
let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 68, height: 68), styleMask: [.borderless], backing: .buffered, defer: true)   // never shown
let b = ReactorButton(frame: NSRect(x: 0, y: 0, width: 68, height: 68)); window.contentView?.addSubview(b)
var did = ""
b.click = { did += "open " }; b.close = { did += "close " }; b.dropped = { did += "drop " }
func press(_ x: CGFloat, _ y: CGFloat, drag: Bool = false) -> String {
    did = ""
    func event(_ t: NSEvent.EventType) -> NSEvent { NSEvent.mouseEvent(with: t, location: NSPoint(x: x, y: y), modifierFlags: [], timestamp: 0, windowNumber: window.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1)! }
    guard b.hitTest(NSPoint(x: x, y: y)) != nil else { return "through" }
    b.mouseDown(with: event(.leftMouseDown)); if drag { b.moved = true }; b.mouseUp(with: event(.leftMouseUp)); return did
}
precondition(press(34, 34) == "open ", "a click opens her")
precondition(press(62, 62) == "through", "no cross yet: the corner belongs to what is under it")
precondition(press(52, 52) == "open ", "nor does a cross that is not shown close anything")
b.hovering = true
precondition(press(57, 57) == "close ", "the cross puts it away")
precondition(press(62, 62) == "close ", "all of the cross, also past the disc")
precondition(press(34, 34) == "open ", "the rest still opens her")
precondition(press(57, 57, drag: true) == "drop ", "a drag that began on the cross only moves it")
precondition(press(4, 4) == "through", "the other corners stay free")
print("ok")
''')

    def test_put_away_it_stays_away_until_she_is_used(self):
        tick = SWIFT[SWIFT.index('    func tick() {', SWIFT.index('final class FloatingReactor')):]; tick = tick[:tick.index('\n    }\n')]
        self.assertLess(tick.index('if app.composing || now == "hear" && !app.dictating { closed = false }'), tick.index('!controlRoom.hidesBox && !closed'))   # typing or talking to her brings it back; dictating into a page, or what she says unasked, does not
        self.assertIn('button.hovering = false; panel.orderOut(nil)', tick)   # no cross waiting on it when it comes back
        self.assertIn('button.close = { [weak self] in self?.closed = true; self?.tick() }', SWIFT)
        self.assertIn('if floatingReactor.closed { add(m, "Show Reactor", #selector(showReactor)', SWIFT); self.assertIn('func showReactor() { floatingReactor.closed = false; floatingReactor.tick() }', SWIFT)

    def test_the_page_is_drawn_for_the_size_of_its_window(self):   # 48 px, half of what 2.33 had
        side = int(re.search(r'static let side: CGFloat = (\d+)', SWIFT)[1]); inset = int(re.search(r'#orb \{ position: absolute; inset: (\d+)px', (ROOT / 'ui/reactor.html').read_text())[1])
        self.assertEqual((side, side - 2 * inset), (68, 48))

    def test_the_dictation_pill_and_closing(self):
        show = SWIFT[SWIFT.index('    func show() {', SWIFT.index('final class App:')):]; show = show[:show.index('    func hide(')]
        self.assertIn('if pillOn {\n            f.origin = NSPoint(x: Prefs.str("corner") == "top-right" ? vf.maxX - f.width - 14 : vf.minX + 14, y: vf.maxY - f.height - 10)', show)   # its own corner, as before
        away = SWIFT[SWIFT.index('    func away('):SWIFT.index('    func openFromReactor')]
        self.assertIn('let shrinks = !pillOn &&', away); self.assertIn('accessibilityDisplayShouldReduceMotion', away)
        self.assertEqual(SWIFT.count('away(0.'), 2)   # ✕ and the timed close
        gone = SWIFT[SWIFT.index('    func gone() {', SWIFT.index('final class App:')):SWIFT.index('    var pillOn = false')]
        self.assertLess(gone.index('panel.setFrame(full'), gone.index('pill(false)'))   # its own size is back before anything measures it
        self.assertIn('guard let h = size.last, h > 0, folding == nil else { return }', SWIFT)   # the shrinking page's heights are not a wish

    def test_the_sound_reaches_whichever_reactor_is_in_view(self):
        relay = SWIFT[SWIFT.index('    func relay('):]; relay = relay[:relay.index('\n    }\n')]
        self.assertLess(relay.index('floatingReactor.level(v)'), relay.index('guard showing'))


    def test_what_only_the_mac_can_run_is_wired(self):
        self.assertIn('said.filter { $0.hasPrefix("▦ ") }.forEach { self.js("line", $0) }', SWIFT)   # cards of the quick answers
        self.assertIn('webViewWebContentProcessDidTerminate(_ webView: WKWebView) { loadPage(web, "reactor.html") }', SWIFT)   # never an empty hole on screen
        check = SWIFT[SWIFT.index('    func check() {', SWIFT.index('final class FloatingReactor')):SWIFT.index('    func level(_ v: Double) {   // the real')]
        self.assertLess(check.index('return write(["busy": true])'), check.index('app.openFromReactor()'))   # the installer's look never cuts into her work
        self.assertIn('guard pillOn, panel.isVisible, !dragging', SWIFT)   # the panel does not run after the mouse
        self.assertIn('content.addSubview(web); content.addSubview(button)', SWIFT)   # clicks land on the button, over the page


if __name__ == '__main__':
    unittest.main()
