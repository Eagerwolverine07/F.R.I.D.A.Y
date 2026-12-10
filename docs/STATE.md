# Where F.R.I.D.A.Y stands

Updated by whichever session changes it. Last updated: 2026-12-10.

## Installed on his Mac

Branch `friday-cover-direct`. Installed and working: Command Center, Indian market
tickers, Now Playing with album art and controls. Main is now ahead of what is installed:
the markets fix, the memory check tool and Deepgram hearing are on main but not on the Mac.

## Merged to main

On 2026-12-10 Amber asked for everything unmerged to go to main. Main now holds:
`friday-task-list`, the whole Command Center chain (`friday-control-room-tasks`,
`friday-reactor-smaller`, `friday-command-center`, `-transcript`, `-talk`, `-india`,
`friday-now-playing`, `friday-music-fix`, `friday-cover-direct`), `friday-markets-background`,
`friday-memory-check`, `friday-hearing` + `friday-hearing-faster` (Deepgram listening, never
recorded here before), and `friday-project-docs` (this file and the handbook).
All merged cleanly with no conflicts; the Python suite passed (1274 tests, only the two known
sandbox failures). The Swift side can only be compiled on his Mac.

Every other branch on GitHub is already in main: the Nov 14-17 branches (`friday-access-check`
through `friday-timer-followups`) are an older copy of history whose content main already has,
and the rest are ancestors of main.

## Not yet tested on the Mac

- Markets fix (`friday-markets-background`): Amber has not yet run
  `Test F.R.I.D.A.Y Markets Fix.command`. The defect: the markets reading fetched 25 prices
  inside the 5-second refresh (about 6-8 s), and `control_cached` swallowed the 20 s deadline.
  The fix: the panel only reads `control-markets.json`; a stale file starts one detached
  `--markets-refresh` (at most every 2 minutes, one at a time, 45 s deadline), whose outcome is
  in `control-markets.last`. `control_cached` now re-raises the deadline.
- Deepgram hearing (`friday-hearing-faster`): Amber said on 10 Dec she does not want Deepgram for
  hearing. Branch `friday-apple-hearing` takes it back out (Apple speech is the only listener;
  Deepgram can still be her voice) and adds `tests/test_apple_hearing.py` so it cannot creep back.
  Not merged yet: until it is, main still has Deepgram hearing. Do not install main without it.

## Roadmap

Phase 1 is built: memory diet (he decided no code change was needed), the task list plus
ask-path log, and the Control Room wired to it, which grew into the whole Command Center.

Suggested and not yet decided: compacting the Tasks panel, merging System and Ask Paths
into one Vitals panel, Headlines / Next up / Mode panels, and tinting the Now Playing glow
to match the album art.
