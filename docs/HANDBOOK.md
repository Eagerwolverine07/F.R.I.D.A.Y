# F.R.I.D.A.Y — handbook

For a Claude session picking this project up cold. Architecture, how to test, and the
mistakes already paid for. Current status is not here: it is in `docs/STATE.md`.

## The three files that matter

| File | Size | What it is |
| --- | --- | --- |
| `atticus.py` | ~10,900 lines | Everything she thinks with: asks, agents, timers, Spotify, markets, the Control Room's readings. Run as a helper by the app. |
| `Atticus.swift` | ~9,300 lines | The Mac app: windows, voice, hotkeys, and the Control Room's WKWebView. No Swift compiler in the cloud sandbox, so Swift changes must be small and mirror code already there; the install on his Mac is what proves them. |
| `ui/control.html` | ~330 lines | The Control Room page, one self-contained file: markup, styles and script. |

Supporting: `tests/` (99 files, ~1,250 tests), `build.sh` (builds and installs the app).

## How the Control Room works

The app calls `atticus.py --control-state` every 5 seconds and hands the JSON to the page
as `control.update(json)`. The page also takes `control.mode()`, `control.live(...)` and
`control.pause()`. The page posts back `{ready|send|close|music}`.

**The window waits for that reading to answer.** This is the single most important fact
about the Control Room. A reading that takes longer than 5 seconds means readings overlap;
one that hangs freezes the whole screen for as long as it hangs, while she carries on
answering asks normally, so nothing looks wrong from the outside. Two guards exist now:
each panel is read inside `part()`, so one failure cannot take the others down, and
`control_state_timed()` abandons the whole reading after `CONTROL_DEADLINE` (20s) and hands
over whatever it gathered, marked `slow`.

Readings are cached as `DIR/control-<name>.json` by `control_cached(name, ttl, make)`.
`DIR` is `~/.config/atticus`, or `ATTICUS_DIR`. A missing or stale cache file is the
quickest way to tell whether a reading is actually running.

## Where to look when something is wrong

Everything is under `~/.config/atticus`:

| File | Tells you |
| --- | --- |
| `log.jsonl` | Every ask, its steps and its reply. Last line's timestamp = is she alive at all. |
| `routes.jsonl` | One line per ask: fast, chat or agent, how long, and the outcome. |
| `tasks-problems.log` | Anything she could not record, and any panel reading that failed. |
| `control-*.json` | Timestamps say whether the Control Room is reading. Fresher than ~15s = alive. |
| `spotify.json` | Its modification time is the last successful token refresh. Tokens last an hour. |

A frozen Control Room and a healthy `log.jsonl` at the same time means the refresh loop is
stuck, not that she is down.

## Testing

Five layers, all of which have caught real bugs:

1. **unittest** against a scratch `ATTICUS_DIR`.
2. **A node harness** that runs the whole page script against a stub DOM, so page logic is
   tested without a browser. Its clock is pinned so time-based tests cannot drift.
3. **Playwright** with `/usr/bin/google-chrome` for real renders and measurements at
   1410x880, 1470x919 and 980x620.
4. **Mutation testing.** Break each new behaviour on purpose; every break must fail a test.
   A break nothing catches means the test is decorative.
5. **A fake-home rehearsal** of the `.command` file itself, with stand-in `git` and app, so
   the file he double-clicks is known to work before he ever sees it.

Known environment failures in the cloud sandbox, not real: `test_onboarding_copy` (no zsh),
`test_screen_draw` (runs as root). Both pass on his Mac.

## Lessons already paid for

- **A silent failure is worse than a crash.** `control_cached` swallowed every exception,
  so a dead panel left no trace anywhere for hours. Anything caught gets written down.
- **Nothing slow or networked belongs in the refresh path.** Downloading album art inside
  `control_music` froze the whole screen. Covers now load straight from Spotify's image
  servers, with a Content-Security-Policy on the page allowing those four hosts and nothing
  else.
- **A fallback that needs no device beats a longer wait.** "Play some music" used to poll
  Spotify's device list 16 times and then give up in silence. It now tells the Spotify app
  itself to play, which launches it and needs no registered device.
- **Check the file landed.** Writing to his Downloads folder often reads back as the
  previous version. Read it back; patch in place if it is stale.
- **Rehearse the test file, not just the code.** A cover check once printed FAIL and exited
  0, so the test file passed while reporting a failure.
- **Diagnostics need a hard deadline too.** `faulthandler.dump_traceback_later(n, exit=True)`
  around a hanging call prints exactly which line is stuck; that is how the wedged
  `--control-state` was found.
