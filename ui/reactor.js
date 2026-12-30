// The dashboard's reactor for the small places: the box's header, beside her answers, and the one that rests on screen.
// Its drawing, colours and movement are cut out of control.html by reactorMarkup() in Atticus.swift, so there is one copy of the
// design. It lives in a shadow root because the box has animations of its own with the same names ("in", "pulse").
(() => {
  // Seconds one turn takes: resting, listening and speaking, thinking. The same numbers as control.html (tests/test_box_reactor.py).
  const TURNS = { '.r1l': [70, 40, 7], '.r2l': [48, 24, 4], '.r3l': [12, 12, 3], '.g1': [22, 14, 2.8], '.g2': [17, 10, 2.1], '.g3': [13, 7, 1.5] }
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  window.makeReactor = host => {
    const page = document.getElementById('reactor')?.content
    if (!page?.querySelector('.reactor')) return null
    const root = host.attachShadow({ mode: 'open' }); root.append(page.cloneNode(true))
    const style = root.querySelector('style'); style.textContent = style.textContent.replace(/body\.(\w+)/g, ':host(.$1)') +
      '.reactor{position:absolute;inset:0}:host(:not(.hear,.busy,.talk)) *{animation-play-state:paused!important}' +   // resting: nothing moves, so it costs no battery
      '@media (prefers-reduced-motion:reduce){*{animation:none!important}}'
    const bars = Object.fromEntries(['hear', 'talk'].map(m => [m, [...root.querySelectorAll(`.voice.on-${m} line`)]]))
    let mode = '', target = 0, amp = 0, heard = 0, last = 0, fresh = false, running = false, trail = new Array(49).fill(0)
    const draw = () => (bars[mode] || []).forEach((e, i) => { e.style.strokeDashoffset = (.85 * (1 - trail[Math.min(i, 96 - i)])).toFixed(3) })
    // The voice bars show the real sound and nothing else, as on the dashboard: the newest loudness is at the top and flows down both sides.
    const frame = now => {
      if (!bars[mode]) { running = false; return }
      if (now - last < 33) return requestAnimationFrame(frame)
      last = now
      if (fresh) { fresh = false; heard = now }
      if (now - heard > 300) target = 0   // the sound stopped coming
      amp += (target - amp) * .5; trail.unshift(amp < .01 ? 0 : amp); trail.pop(); draw()
      if (!target && !trail.some(Boolean)) { running = false; return }   // all quiet: no frames either
      requestAnimationFrame(frame)
    }
    return {
      mode(name) {   // hear, busy, talk, or '' to rest
        if (name === mode) return
        mode = name; host.classList.remove('hear', 'busy', 'talk'); if (name) host.classList.add(name)
        target = amp = 0; trail.fill(0); draw()   // your voice never shows as hers, nor hers as yours
        for (const [part, turns] of Object.entries(TURNS))   // a new speed from where it is: a new duration would make the rings jump
          for (const a of root.querySelector(part)?.getAnimations?.() || []) a.playbackRate = turns[0] / turns[name === 'busy' ? 2 : name ? 1 : 0]
      },
      level(v) {   // how loud the real sound is right now, 0 to 1
        if (!(v >= 0) || !bars[mode] || reduced.matches) return
        target = Math.min(1, v); fresh = true
        if (!running) { running = true; requestAnimationFrame(frame) }
      },
    }
  }
})()
