# Where F.R.I.D.A.Y stands

Updated by whichever session changes it. Last updated: 2026-12-08.

## Installed on his Mac

Branch `friday-cover-direct`. Installed and working: Command Center, Indian market
tickers, Now Playing with album art and controls.

## Merged to main

Only `friday-task-list` (commit 4724d4e): the one task list and the ask-path log.

## Branches not merged

`friday-cover-direct` is the tip of one chain and contains all of these:
`friday-control-room-tasks`, `friday-reactor-smaller`, `friday-command-center`,
`friday-command-center-transcript`, `friday-command-center-talk`,
`friday-command-center-india`, `friday-now-playing`, `friday-music-fix`.
Twelve commits ahead of main. One merge would bring the lot.

`friday-memory-check` is separate: the memory-check tool, one more merge.

`friday-markets-background` (above) sits on top of the chain; merging it brings the chain too.

Nothing gets merged without him saying so.

## Markets fix (built, waiting for the test run)

Branch `friday-markets-background`, one commit on top of `friday-cover-direct`. Not installed
until Amber double-clicks `Test F.R.I.D.A.Y Markets Fix.command` in Downloads, which installs it,
tests it and writes `Downloads/friday-markets-fix-test.txt`.

The defect: the markets reading fetched 25 prices inside the 5-second refresh (about 6-8 s).
Amber's `tasks-problems.log` shows the 20 s deadline firing inside it on 5 Dec 17:07 and 6 Dec
00:01, and that deadline was being swallowed by `control_cached`, so the reading ran on with
no stopwatch at all (the 4 Dec test run: a 1 s deadline test took 39 s).

The fix: the panel only reads `control-markets.json`; a stale file starts one detached
`--markets-refresh` (at most every 2 minutes, one at a time, 45 s deadline), whose outcome is
in `control-markets.last`. `control_cached` now re-raises the deadline.

## Roadmap

Phase 1 is built: memory diet (he decided no code change was needed), the task list plus
ask-path log, and the Control Room wired to it, which grew into the whole Command Center.

Suggested and not yet decided: compacting the Tasks panel, merging System and Ask Paths
into one Vitals panel, Headlines / Next up / Mode panels, and tinting the Now Playing glow
to match the album art.
