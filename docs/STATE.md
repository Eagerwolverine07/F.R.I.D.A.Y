# Where F.R.I.D.A.Y stands

Updated by whichever session changes it. Last updated: 2026-12-07.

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

Nothing gets merged without him saying so.

## Known defect

The markets reading takes about 7.5 seconds; the window refreshes every 5. Readings
overlap. This is the best candidate for the midnight freeze on 4 December. Not yet fixed.

## Roadmap

Phase 1 is built: memory diet (he decided no code change was needed), the task list plus
ask-path log, and the Control Room wired to it, which grew into the whole Command Center.

Suggested and not yet decided: compacting the Tasks panel, merging System and Ask Paths
into one Vitals panel, Headlines / Next up / Mode panels, and tinting the Now Playing glow
to match the album art.
