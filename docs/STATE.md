# Where F.R.I.D.A.Y stands

Updated by whichever session changes it. Last updated: 2026-12-31.

**Now:** on 2026-12-29 Amber asked to merge, so main holds all work up to Friday 2.29 (`claude/project-thread-oxqdg3` 8d376c3 plus notes). Her Mac runs 2.30 (installed 29 Dec, not on main yet).
On the Mac since 30 Dec 18:20 ET: Friday 2.33 (`claude/project-thread-kzf42d`), which holds 2.30 to 2.32. Not on main: Friday 2.31 (`claude/project-thread-nmuc6g`), below, which holds 2.30, and 2.32 (`claude/project-thread-kzf42d`), which holds both. Base new work on 2.32. Main before this merge was 8268df1 (2.28). Still open: the Whisper trial's keep-or-go-back choice on 29 Dec (her hearing setting decides whether it is used).
Never merge the `friday-*` branches of 14 to 22 Nov: they share no history with main.

## Friday 2.34: a ✕ on the floating reactor, and half the size (branch `claude/project-thread-nmuc6g`, on `claude/project-thread-kzf42d` 192df92 = 2.33; not on main)

Amber, 31 Dec: "put a cross to close it while im watching something also make it 50%smaller".
- 48 px across instead of 96 (`FloatingReactor.side` 68 with its disc; ui/reactor.html's insets go with it).
- The ✕ shows while the pointer is over it. Put away, it stays away until Amber types or talks to her, or picks "Show Reactor" in the menu bar; what she says unasked and dictation leave it away. Never saved: a restart shows it.
- `Atticus --control-room panel` tries the ✕ too ("crossed", "again" in panel-check.json).

## Friday 2.33: panel and reactor, delivered on top of the hearing (branch `claude/project-thread-kzf42d`; INSTALLED 30 Dec 2026 18:20 ET on the third run, 0127a2f, all checks passed; not on main)

No new app code: it installs this branch's tip, which holds 2.30, 2.31 and 2.32. It replaces the 2.31 installer, which never installed anything. Rehearsed on a fake home: from 2.32 and from 2.30 it installs; an unknown version, a failing test, a failed build and a silent panel each leave or restore the old version. The rehearsal used stand-ins for the Mac's compiler, app and signing, so the panel's own Mac tests ran for the first time in this installer. On the Mac the app's code type-checked and 18 of 21 test files passed; the three that failed could not build their own small test programs: test_box_reactor needed Cocoa, test_swift_review_fixes copied `away()` along with `close()`, and test_agents_native had been missing `announce` since the 24 Dec memory work (f6e8eb3). Second run 18:04 ET: the first two passed, and test_agents_native turned out to miss `speakUpHoldNow` too (the compiler reports in stages). Every other name its fixture takes from the app was then compared with what it declares. Only those tests changed, not the app. The installer now says NOT CHECKED, and goes on, when the very same tests already fail in the installed version.

## Friday 2.32: hearing (branch `claude/project-thread-kzf42d`, on 2.30 05c2b1e, with 2.31 merged in on top; not on main)

The installer puts on the hearing work alone (29eeaf9) when the Mac runs 2.30, and the branch tip when it runs 2.31. If 2.32 goes on first, 2.31 must be installed from this branch.

Amber, 30 Dec: "we need to fix the hearing its not great". On base.en since 23 Dec; "Open a new Claude chat" came out as "Open a new Glor channel" and "Open Unyue Cloud Chat".
- **Why:** base.en is right on her read-aloud recordings (9 words wrong of 164) but falls apart when the same recordings are half as loud with a little hiss (54 of 164). Turbo was given up for its 3.4 s wait, and half of that was waste: for `verbose_json` whisper-server listens a second time only to name the language. `no_language_probabilities` turns that off when the language is set.
- **Made-up words** (a lone "🔥", a trailing "AlphaSense"): from near silence Whisper reads the hint list back. `Whisper.loudness` stops sound with no voice in it (0.007, the app's own line for a voice), and `Whisper.prompt` leaves out names nobody can say ("#10", emoji).
- "cloud desktop/chat/project/code" is Claude (`DEFAULT_FIXES`): every model writes it so.
- **Which model:** `tools/hearing_check.py` plays her 32 recordings, as they are and with noise, to Apple, base.en, small.en and Turbo on her Mac, and the installer sets the winner. Nobody has to talk. Scores land in `~/.config/atticus/benchmark/hearing-check.json`.
- **Installed 30 Dec 14:52 ET (29eeaf9), all checks passed. She now listens with small.en.** Wrong words of 328, half of them with noise: small.en 25 (0.5 s each), Turbo 44 (1.8 s), base.en 63 (0.2 s), Apple 79 (0.1 s). Several of small.en's are recordings where she started the sentence twice.
- Next: judge real use after a few days from hearing.jsonl beside the loudness in app.err (Amber says she speaks softly).
- Dead end: `audio_ctx` (listening to less than 30 s) is quicker, but both base.en and Turbo then repeat themselves.
- Every pass now logs its loudness in app.err, to tell a faint microphone from a bad model next time.
- To run the Swift tests in the cloud: the toolchain is the big layer of Docker Hub's `swift:6.2-noble`.

## Friday 2.31: the chat panel, answer cards and the floating reactor (branch `claude/project-thread-nmuc6g`, on `claude/floating-reactor` 7eea7db with 2.30 merged in; not on main)

Amber approved the design (boards "SidePanelFinal" and "Motion"). The dashboard's reactor is untouched: `reactorMarkup()` cuts its styles, movement and shapes out of control.html, and `ui/reactor.js` runs them in a shadow root (the box has its own `in` and `pulse`).
- **Panel** (`ui/ui.html`): state in words (Listening, Thinking, Speaking), orange bubbles right, her side beside a small still reactor, typing dots until her first step or word, a typing box that never goes away. Saved sizes of the old box start over once (`boxStyle`).
- **Answer cards**: a line `▦ {json}` that only the tool that ran sends (`card()` in atticus.py). Calendar: what `--calendar` read (eight days at most) or changed, after the read-back check. Song: `--song-card` asks Spotify until the song that was asked for is on; its buttons go through `control_music_action`.
  No reminders card: reminders go through free AppleScript, so there is nothing structured to show. A card needs a `--reminders` tool first.
- **Floating reactor** (`FloatingReactor` in Atticus.swift, `ui/reactor.html`): 96 px, every animation paused at rest, dragged place kept in `reactorX/reactorY`. The panel opens out of it (upwards in the lower half) and shrinks back into it. The dictation pill keeps its corner and look. Hidden while a full-screen Control Room shows.
- `App.doing` is the one answer to "what is she doing" for the dashboard, the panel and the floating reactor.

## Friday 2.30: meeting recordings (branch `claude/project-thread-oxqdg3`, on top of main cf59ca3; 05c2b1e installed 29 Dec 17:24 ET, all checks passed; not on main)

Amber: "first fix the bug with meeting recordings". She did not say which; her seven saved meetings (24 Nov to 22 Dec) showed two.
- **No recap was ever kept.** Claude answers with the JSON in a code block and tasks as objects; `json.loads` refused it and the error was swallowed, so all seven hold only the local excerpt. In five of the seven the
  recap call never even ended: it left no trace in the log, most likely because closing the panel (`discard()`) kills it. Now `meeting_recap()` reads both forms, closing leaves it running, a miss goes to tasks-problems.log, and a meeting that has only the local
  excerpt gets its recap the next time `finish` is asked.
- **The other side saved as "You".** On speakers the microphone hears the call: 748 of 1,462 "You" lines in six calls were echo (1 of 169 in the seventh). ScreenCaptureKit's microphone has no echo cancelling.
  `meeting_unecho()` drops them (a one or two word line only within 2 s) when a meeting is read (list, recap, export, history, live answers), comparing words within 12 s; the journal keeps every line. The live panel still shows them until the recap arrives.
- `tools/meeting_recap_try.py` (installer) makes the missing recaps for the saved meetings; it prints counts only.
Known limits: a sentence she repeats word for word within 12 s goes too; a meeting cut off by quitting the app still gets no recap by itself.

## Friday 2.29: Claude projects and chats by voice (branch `claude/project-thread-oxqdg3`, on top of main 8268df1; 8d376c3 installed 29 Dec 16:52 ET; merged to main 2026-12-29)

Amber, after the research on it: "lets make it then". Section "open my resume project in Claude" above `quick_claude` in atticus.py, and one new hands call, `--hands links app [more]` (Atticus.swift; not a model verb).
- **By name.** `claude_look()` opens Claude's own list by its official link without an id (`claude://claude.ai/project/` or `/chat/`; after 4 s without links `/projects` or `/recents`), reads every link's name and address
  through Accessibility, scrolls on, and opens the match by its official link. `claude_arrived()` checks the page's address: she says so when she could not see it. Several matches: she lists them.
- **Remembered.** Lists seen and their own names ("remember this as my resume project") are in `~/.config/atticus/claude-places.json` (mode 600, only on the Mac). A known name needs no "in Claude"; an unknown one does,
  unless Claude is in front, because "open my budget project" may be a folder.
- **Prompt inside a project.** `/new?project=<id>&q=` is not documented by Anthropic, so it is never sent by itself, even on "...and send it"; "send it" after a look works. A chat, or a new-style project
  (`/code/project/chan_...`, one ongoing conversation), is opened and the prompt copied for Command V.
- `tools/claude_places_try.py` (installer) does it for real in her app, sends nothing and prints only counts: names stay on the Mac.
The try in her app (29 Dec 16:55 ET): links do give their address, the page address does follow, 7 projects and 37 chats were read (about 35 s for a whole list; a known name opens at once), and one of each opened by name.
Still not known: whether `/new?project=` really puts the chat in the project. The picture of the window came back empty, why is not known (she had just switched to Brave), and no project link showed on the new-chat page.
Also open: whether scrolling loads older chats beyond those 37.

## Friday 2.28: "open Claude and prompt..." (branch `claude/project-thread-oxqdg3`, on top of 2.27 b75b2e3; merged to main 2026-12-29; 7da5edd installed 29 Dec 14:31 ET, every check passed)

Amber: "when I say open Claude and prompt it should convert the raw things I speak to a good prompt". No change to Atticus.swift. Section "open Claude and prompt it about" above `def fast(text)`.
- `claude_ask()` finds the command (also "ask Claude...", "new chat in Claude about...", and Claude misheard as clade, clod or cloud) and the words after it. "Open Claude" alone, Claude Code and
  "in this chat" are not it.
- `claude_prompt()`: one small Sonnet call (`CLAUDE_SYSTEM`) words the prompt, 1 to 3 s. It keeps every fact, adds none, and spells out what a useful answer holds. Haiku was tried: it answered two of
  eight requests instead of wording them. When it fails, the user's own words go in and she says so.
- `quick_claude()` opens Claude's official link `claude://claude.ai/new?q=` with `open -b` (prefills, never sends). She presses Return only on "...and send it" or a later "send it" with Claude in front, and only
  when the cursor is in a text field and the prompt is in view (`claude_send()`).
- Mid-sentence, "open Claude" may already have run on its own; `main()` then takes the whole sentence instead of the rest.
- `tools/claude_prompt_check.py` words nine made-up requests for real; `tools/claude_app_try.py` (installer) fills in and sends one test chat, with her hands started by launchd so the app's own permission counts.
First try on the Mac (29 Dec 13:40 ET) did not install: her Claude 2.1.326 uses Sonnet 5.5, which wrote prompts of up to 218 words; the container's Sonnet 5.6 had passed. Fixed by word limits in
`CLAUDE_SYSTEM`. Test wording here with `ANTHROPIC_DEFAULT_SONNET_MODEL=claude-sonnet-5-5`.
Second try (13:44 ET, 87f598a) installed; wording and filling in passed in the real app. "Send it" failed: her hands saw the cursor in the Claude app's AXTextArea but not the text in it (perhaps its many
sidebar controls fill the 70-control map first). `claude_shows()` now also reads a picture of the window, which did show the prompt there. A Return that was not pressed leaves its reason in tasks-problems.log.
Third try (13:51 ET, f273931) installed; the picture found the prompt and 70 controls did fill the map, but Return was refused ("requires the same observed field and window"): the focus identity (path and
place of the box) differed between `see` and `press`, why is not known. `claude_send()` now looks and presses again up to three times, then clicks Claude's own "Send message" button; the installer prints where the box was.
Fourth try (14:29 ET, 7da5edd): every check passed; Return went through on the first press and Claude answered, so the retries and the Send button were not needed. If it is refused again: the check is `cli()` in
Atticus.swift, "Return requires the same observed field".
Known limits: always a new chat; no files, projects or selected text; the Claude app's own model setting is used.

## Friday 2.27: Transcript as a conversation (branch `claude/transcript-bubbles`, on top of 2.26; installed 29 Dec 13:16 ET, b75b2e3, every check passed; merged to main 2026-12-29)

Amber, 29 Dec: "I want to implement Final A" (the Transcript design she approved 27 Dec). Only `ui/control.html` and its tests changed: your words in bubbles on
the right, hers beside a small hexagon, the music code's own song replies as cards, a Send button. The orange check skips `#send`: her design has it orange.

## Friday 2.26: answers start sooner (branch `claude/project-thread-txljh5`, on top of 2.25; merged to main 2026-12-28; installed 28 Dec 00:32 ET, f89b939, every check passed)

Amber: "lets try tests to optimize the speed of the process overall". No change to Atticus.swift.

- **The answer starts beside the brain, not after it.** `ask_ahead` gives the warm Claude the whole request, then `brain_wait` runs as before.
  Nothing Claude says is read, and none of its tools may run, until the card is in: the file `deciding` in the ask folder holds `gate()` (it refuses after 4 s).
  A card that settles the ask itself (question, background talk, resume, big job) stops that Claude as before; it costs one unused Haiku call.
- The card's reply length can no longer be put in that prompt, so `BRAIN_BESIDE` lets the model choose with the same rule, and `CALENDAR_ASK` (words) adds the
  calendar help. A first, shorter wording made explanations too short (2049 to 581 characters); the present one matches the old lengths on 18 made-up asks
  (short 74 to 82, long 1370 to 1505, median). An ask that points at the window (`main_only`) still waits for the card, with the old lines.
- **Instant commands answer before they clean up** (stopping the spare Claude, the front-window read).
- `stage()` writes `stages` in each log.jsonl row (instant, window, asked, brain; seconds after the words). Read these after real use: before 2.14 her simple
  answers took 2.9 to 4.8 s to the first word on the Mac, against 1.5 s in the container, and nothing in the log says where the rest went.
- On the Mac (installer, 5 questions): first words 1.4 to 0.8 s.
- Measured in the container, real Haiku, 5 to 8 simple questions: first words 1.75 to 0.93 s (tools/speed_check.py: 1.5 to 0.8 s).
- Dead end, do not try again: the second between the last word and Claude's result line exists only in our cloud sessions (their environment makes
  Claude write a turn summary). With a clean environment it is 0.01 s, in 2.1.326 and 2.1.358. Unset the CLAUDE* variables before timing anything here.

## Friday 2.25: the daily tidy-up (branch `claude/project-thread-txljh5`, on top of 2.24; merged to main 2026-12-28; installed 27 Dec 23:50 ET, 16ff495, every check passed)

Step 7 of 7, second half: the seven-step plan is complete with this. No change to Atticus.swift. Section "Step 7: the daily tidy-up" above `def fast(text)`.
- `Agents.tidy_up()` starts `--tidy-notes` once a day in a process of its own, after 5 AM, with no job running and ten minutes after the last ask. `tidy_notes()` makes at most one Haiku request a day, none when
  no note changed (`tidy.json` keeps a hash per note), at most 250 lines; the rest comes the next day. A failure goes to tasks-problems.log and waits for tomorrow.
- It looks only at lines she wrote herself in About me (stamped you/learned), Rules (`rules-by-friday.txt` lists hers, because a rule has no stamp) and Knowledge. Not at the user's own lines, private facts,
  contact details, goals or Done notes.
- Haiku only points at lines (`TIDY_SYSTEM`, `tidy_card()`). A repeat goes only when another line holds every word that matters in it (`tidy_covers()`), so no line is ever worded anew. The line that stays gets the newest
  date and all links. When neither line holds the other, both stay.
- The note as it was goes to `~/Friday Memory/Originals/<day>/` first and is removed after 30 days.
- Two lines about the user that disagree: one question a day, shared with the quiet-goal question (`tidy_nudge()`), each pair once. A short answer is placed by code (`quick_tidy()`), any other one goes to the AI with the
  question in the prompt, which can only use `--tidy-answer` (words of the request or of the two lines). No answer: both stay.
Measured with real Claude (2.1.326): in 9 runs on a messy set of 25 lines, 5 to 7 of 7 repeats went and nothing was lost; the calm set lost nothing and asked nothing in 9 of 9. It takes 2 to 7 s in the background.
`tools/tidy_check.py` tidies made-up notes for real on her Mac (8 of 8 here).
Known limits: repeats in different words ("is a vegetarian", "eats no meat") stay beside each other. Two notes on one topic under two names are not merged. A stamped line that the user edited by hand counts as hers.

## Friday 2.24: Knowledge notes (branch `claude/project-thread-txljh5`, on top of 2.23; merged to main 2026-12-28; installed 27 Dec 23:36 ET, 6268a3f, every check passed)

Step 7 of 7, first half (second half = 2.25, the daily tidy-up). No change to Atticus.swift. Section "Step 7: Knowledge" above `def fast(text)`.
- One plain note per topic in `~/Friday Memory/Knowledge`: what it is, and findings with the day and link they came from. The file name is the topic. A line that ends in "(day, link)" was written
  by this code; every other line is the user's and is never changed.
- Filing happens after the answer, in a process of its own (`know_later()` leaves a file in `knowledge-queue`, `--file-knowledge` files it), so nobody waits. It runs only when the web was really
  used (`KNOW_WEB` in the box, sources in a background job that ended done; not the news brief or resumes) and off with the Learn or Save chats switch.
- One Haiku call returns a card (`KNOW_SYSTEM`, `know_card()`); code does the rest. Weather, scores, prices, today's news and anything from mail, calendar or files get no note. A finding with a
  number that the answer never had is left out (`know_told()`). An older finding goes only when a newer one in the same card puts it right.
- "What did we find out about Cedar Labs?" is answered by code (`quick_knowledge()`), when the words name exactly one note; "keep it" also finds Keepit. After 30 days she adds that it was a while ago.
- `know_context()` puts at most two notes in the prompt (box and background) when all words of the topic are in the request, with the rule to look up what has likely changed.
- `ask_small()` is the one small Haiku call the goal card and the knowledge card share.
Measured with real Claude (2.1.326): 48 of 51 made-up cases filed right (the 3 misses: a company from a request that also read a mail got no note, the safe side; that wording is now gone); a question about
a company took 9.9 s with a search and 2.1 s from the note; a note from May that said Python 3.13 was looked up again and put right. 1,000 notes add 0.03 s to a request.
`tools/knowledge_check.py` files made-up findings for real on her Mac.
Known limits: the topic must be in the request by its own name ("the Danish backup company" finds nothing). A mixed answer with something private in it gets no note.

## Friday 2.23: goals, second half (branch `claude/project-thread-txljh5`, with 2.20 to 2.22 merged in; merged to main 2026-12-28; installed 27 Dec 23:04 ET, 9a0814c, every check passed)

This finishes step 6 of 7. No change to Atticus.swift. In the section "Step 6: goals" of atticus.py, from `goal_hello()` on.
- The day's hello has one sentence about the goal due soonest, from a week before until two days after its date. Later it only stands in the list.
- `Agents.goal_nudges()` looks every 30 seconds, beside the calendar heads-ups, and brings up at most one thing: a goal due tomorrow (from 6 PM, not within an hour of a change to it),
  what a big job left over (it ended failed with some of its plan's steps done), or a goal untouched for 14 days (one such question a day). Each is said once (`goal-nudges.json`, also across restarts).
  It is only written down and said when she may speak right then (no call, not away, not in quiet mode, nothing waiting for a yes, no hello or other question in the last 5 minutes), so
  it never comes late. Nothing before 5 AM: Amber is often up past midnight, when "tomorrow" would be the wrong day.
- The two questions wait 5 minutes for a short answer (`goal-offer.json`, `quick_goal_offer()`, no AI). Anything said in between, or the hello, ends that: a later "yes" is for something newer.
  "No" to a quiet goal drops it (the note stays); no answer keeps it. A kept rest becomes a goal with the done steps ticked and the job's words under "So far", so "carry on" builds on them.
- Control Room: a Goals panel beside Today, only there while a goal is open. Three rows, because a fourth makes the window scroll at 818 px high; "+N more" says the rest. `control_goals()` only reads the notes.
Known limit: a big job that ends "done" but names a missing part makes no offer; nothing tells reliably what would be left.

## Friday 2.22: no glow behind the reactor (branch `claude/no-reactor-glow`, on top of 2.21; merged to main 2026-12-28; installed 25 Dec 02:25 ET, every check passed)

The wide orange light in the page's background behind the reactor is gone, at Amber's request (25 Dec). The reactor itself and the soft corner colours are unchanged.

## Friday 2.21: "open control room" always opens it (branch `claude/open-control-room`, on top of 2.20; merged to main 2026-12-28; installed 25 Dec 02:15 ET, every check passed)

One file for all three: it contains 2.19 and 2.20, which were not run on their own.
- Her log: the bare words always worked; any extra word handed the ask to the AI, which knows no such app and went to macOS Control Center ("Open Control Room on my extended decision", 23 Dec).
- Now any ask that opens with "open/show/bring up... control room" (or is only its name) opens it at once, whatever follows. "Full screen" and "on my extended display" after it count
  (new `--control-room display`: the screen that is not the laptop's own). "and play music" opens it and leaves the rest to the AI, which is now told what the Control Room is.
- "Dashboard", "HUD" and "command center" stay strict, since those can be somebody else's. "Control center" stays macOS's.

## Friday 2.20: Amber's final reactor (branch `claude/reactor-final`, on top of 2.19; merged to main 2026-12-28; installed inside 2.21)

Amber's own design ("FINAL: idle, listening, thinking, speaking", artifact Qxw8SLPzJVExP8EJW3bUs8, project/Motion.dc.html, approved 25 Dec) replaces the old reactor. Every other panel is dot for dot the same.
- `ui/control.html`: the drawing is the design's own code, copied by script. The twelve layers all four states share are there once; `.on-hear`, `.on-busy`, `.on-talk` are the
  extra ones. Speeds are in `TURNS`: idle is plain CSS, the others change the playback rate, so a ring never jumps when the state changes.
- State = what she is doing (`ControlRoom.mirror()`): speaking now also counts the short "On it, boss." lines and the spoken steps of a screen drawing.
- Voice bars = real loudness, `control.level(0...1)`: the microphone while she listens; her own player's sound (`StreamPlayer.loud`, a tap) or the short line's meter while she speaks.
  The newest reading is at the top and flows down both sides. No sound, no movement, no frames. **The backup Mac voice (`say`) is another program and gives no loudness: the bars rest then.**
- `tools/voice_levels.py` runs her real player on the Mac, muted, before installing. `control.overviewInfo().states` is what the installer reads in the real window.
- The reactor's code is pinned by a hash in tests/test_overview.py: a change needs a new yes from Amber.

## Friday 2.19: goals (branch `claude/project-thread-txljh5`, on top of 2.18; merged to main 2026-12-28; installed inside 2.21)

Step 6 of 7, first half (second half = 2.23: the list in the Control Room, due dates in the morning hello, a reminder the day before, asking after two quiet weeks, and offering
to keep what is left of a big job as a goal). No change to Atticus.swift. In the section "Step 6: goals" above `def fast(text)`.
- One plain note per goal in `~/Friday Memory/Goals`: title, due date, steps as checkboxes. "(Friday can)" after a step means she can do it; without it the step is the user's.
  A line **Finished:** or **Dropped:** closes it. Hand edits count; only this code writes, under the same lock as the profile (box and background job both change it).
- "Where were we?", "what are my goals" and "carry on" are answered by code (`quick_goal()`). With no goal open they go where they always went. "Continue", "what's next" and the
  like only count right after a goal was talked about, because they also mean a song, a page or a story.
- Setting or changing one ("my goal is", "keep track of", "I sent the application", "drop my flat goal") takes one Haiku call that returns a card (`GOAL_SYSTEM`,
  `goal_card()`); code does the rest. `goal_wanted()` decides from the words whether to ask at all: 0 of 343 test requests, with or without open goals, so nothing else gets slower.
  A card that says "none" or makes no sense lets the ask go on as usual.
- The next fourteen days go along with their dates: without them "next Thursday" was now and then left out; with them 64 of 64 spoken dates were right.
- "My goal is" starts the first step at once when it is hers; "keep track of" starts nothing. Steps run as ordinary background agents with `goal: {path, step}` in the row;
  `finish()` ticks it only when done. Other finished jobs tick a step only when all its words (two or more) are in the request and one open step fits. Steps about the
  resume are never started: the resume agent works from the open job page.
Measured with real Claude (her version): a goal is set in 1.5 to 2.7 s, a step ticked in 1.2 to 1.7 s, "where were we?" in under 0.01 s with 40 goals. 29 of 30 made-up sentences
right; the miss (a thing to do right now, called "my goal") led to one more line in the prompt. `tools/goal_check.py` follows one made-up goal to its end on her Mac.
Known limit: "on Friday" said on a Friday is taken as a week later unless "today", "tonight" or "this" is said.

## Friday 2.18: Done notes (branch `claude/project-thread-txljh5`, on top of 2.17; merged to main 2026-12-28, installed 25 Dec 00:51, 6d49a21, all checks passed)

Step 5 of 7, second part, which finishes step 5. No change to Atticus.swift. One plain Markdown note per kind of job in `~/Friday Memory/Done`; hers to read, edit or delete.
- Code writes it (`done_save()`), so nothing depends on the model remembering to. `Agents.finish()` calls it for every background job that ended done or not done by its own word.
  Not for resume jobs (they have their own report), meeting preparation, or a job that broke off (network, sign-in). `agent-result` has two new fields, `worked` and `didnt`.
- What she says to that agent afterwards goes in word for word as "You then said"; also when the agent then stops to ask something.
- A small job that simply worked gets no note. One she put right does (`putright` in `main()`): the brain says it is a correction and is sure, or the words start with
  "no", "wrong", "I meant"; only calendar, Mac and screen work. The turn keeps the note's path, so a second correction lands in the same note.
- The same request again updates its note; her own lines and earlier corrections stay. Names, places or numbers that differ make a new note.
- Reading: `done_find()` compares the words that say what the job is about (`COMMON` holds the ones that do not), no AI. At most two notes go in the prompt, with the last five corrections each.
- Off with the Learn or the Save chats switch. Notes hold text that came from the web, so the prompt calls them data and control tags are cut out.
Measured with real Claude: a file job and a research job run twice with a correction between. With the note the second followed it 3 of 3; with notes and rules both taken away 0 of 3.
Without notes she often saved such a correction as a general rule already, which also helps: the note adds what the rule leaves out. Small calendar asks: a 90-minute gym class carried over 4 of 4,
a corrected date was not carried to another day 4 of 4, and the time did not change (about 5.3 s). Looking through 300 notes takes 0.07 s.
The first try did not install: the second tiny job gave the right answer but was not counted as done. Cause: the answer came without its closing
`agent-result` line. Her saved jobs show the same: 10 of 35 results lacked it, and such a job always counted as failed. Now `Agents.read()` keeps the answer and asks once for the line (`_tagRetry`).
Seen here with her Claude version (2.1.326), 13 of 16 short texts lacked it; one sentence in AGENT_SYSTEM brought that to 0 of 16, and saves the second round (about 1 s).
"[draft]", a word meant for the main box, no longer shows in an agent's answer.
`tools/done_note_check.py` does one tiny job, a correction and a similar job for real on her Mac.

## Friday 2.17: she checks before saying "done" (branch `claude/project-thread-txljh5`, on top of 2.16; merged to main 2026-12-28, installed 24 Dec 17:20, 914f2f5, all checks passed)

Step 5 of 7, first part (2.18 = Done notes). No change to Atticus.swift. In the section "Step 5" of atticus.py, right above `calendar_backend()`:
- Before a calendar add or move, `calendar_doubt()` compares the start with the day and clock time in her own words. A mismatch means nothing is changed: the tool
  tells the model what does not fit, and `"sure":"yes"` overrules it. "Tomorrow" said between midnight and 5 AM is asked, never picked (it was once put a day too late).
  Not for agents: their request is the whole goal. It is deliberately quiet: "before", "every", time zones and days named in the title are left alone.
- After an add, move or delete, `calendar_check()` reads the calendar back in the same tool call (3 s limit, one second look after 0.4 s) and compares title, start and end.
  Not by id: syncing can give a new event another one. A save that timed out is looked up too, instead of being tried twice.
- Each check leaves a line in the ask's `checks.jsonl`. `check_results()` in `main()` adds "I couldn't confirm ..., so please check." whatever the model wrote, also for a
  reminder made with AppleScript (looked up in Reminders) and for a file named in the answer that is not there or is empty. All confirmed: the log's outcome is `done`, no longer `unverified`.
- Big jobs: `Agents.check_big()` holds the answer against the request with one Haiku call (`big_missing()`, 2 to 3 s, in the background). A gap goes back to the agent
  once; one that stays is the first sentence she says. Words added to a running job are not checked: they are only a piece of the request.
Measured with real Claude: a calendar add took 5.1 s before and after. Her 16 logged calendar asks replayed: the one wrong day caught, no false alarm. Answers with
something cut out: 38 of 38 caught; good answers sent back: 0 of 38 (a fifth answer did leave out the word "quiet" and was sent back for it, 6 of 6).
A first wording that asked for "what is missing" sent back half of the good ones: keep the list of points in `CHECK_SYSTEM`.
`tools/check_speed.py` measures the calendar read on her Mac (at most 1 s) and tries both checks; it never changes the calendar.
Known limits: an event wrongly placed for a reason not in her words (such as on the screen) is not caught; "December 28 to 30" as separate days costs one extra step.

## Friday 2.16: big jobs are planned and split (branch `claude/project-thread-txljh5`, on top of 2.15; merged to main 2026-12-28, installed 24 Dec 16:53, 751df3b, all checks passed)

Step 4 of 7, second part. When the brain's card says "big", `brain_big()` sends the ask to one background "lead" agent (Sonnet) instead of the Haiku main ask:
`big_handoff()` says "On it, boss: <goal>", saves the hand-off and frees the box. Small asks do not change.
- The lead (`big: True` in the agent's row) gets `BIG_SYSTEM`: plan of 2 to 6 steps first, up to three `helper` sub-agents at once (`BIG_HELPERS`: search and read
  only, `gate()` refuses any other kind), everything that changes something done by itself one at a time, one answer that names a missing part in its first sentence.
- After `BIG_UPDATE_SECS` (60) she says once that she is still on it, only at a moment she may speak, so it can never come out after the answer.
- Size is what counts, not `sure`: unsure on a big goal is nearly always about which one worker fits. Unsure with a question to ask, or `unclear`, still goes the old way.
- Not sent to the lead: work on selected, marked or drawn text, words for the text cursor, and anything naming her resume (her rules live in the resume agent). So
  "find three jobs and tailor my resume to each" still only starts the resume agent. Not solved yet.
- Two older bugs found on the way: an answer written after its [agent-plan] or [agent-result] tag was cut off everywhere it is shown (`agent_tags()` cuts only the
  tag), and a claude output line with plain words under "event" ended the brain for that ask.
Measured here with real Claude: comparing three companies took 60 s with three helpers (first try 102 s and 88 searches; the helpers' limit fixed that) against 48 s for
one agent doing it alone; a trip plan 23 s against 33 s. The lead decides whether splitting is worth it. $0.12 to $0.80 of plan use a job. Wording change to `DECIDE_SYSTEM`
retested on all 269 made-up requests: 95% right worker, big goals 21 of 22, 1 of 247 small ones taken for big. `tools/big_job_check.py` runs one small job for real.
Not done: trimming the brain's 0.8 s.

## Friday 2.15: talking no longer cancels (branch `claude/project-thread-txljh5`, on top of 2.14; merged to main 2026-12-28, installed 24 Dec 16:22, a633270, all checks passed)

Step 4 of 7, first part. Pressing the key (or typing) while she worked was a cancel button. Now `setAside()` in Atticus.swift moves the job to a background agent
through the existing `MainMove` file and frees the box; the old worker is kept in `asides` only until its hand-off (or answer, if it finished first) arrives, and
everything else it prints is dropped. If it ends with neither, she says so. `accept()` leaves the box alone while the user is already asking something else.
- A job started with a text cursor in the front app can now move too, but only by hand (`by_hand`), never by itself after 15 s. Most asks have a cursor.
- Still cancelled by the key: a request whose words are not confirmed yet, and work on selected, marked or drawn text. An open Allow card moves with the job when
  she is spoken to; typing is refused until the card is answered.
- Esc and the box's stop still cancel. "Stop that" / "cancel that job" (`quick_stop_job`) stops the newest live background job. While one runs, "forget that" also
  means the job, not a memory.
- A moved job starts again as an agent with its results so far, so it takes a little longer than it would have.
- No Swift compiler in the cloud: `tests/test_talk_over.py` runs the app's own methods on the Mac, inside the installer, before it installs.

## Friday 2.14: thinking answers start sooner (branch `claude/project-thread-txljh5`, on top of 2.13; merged to main 2026-12-28, installed 24 Dec 15:56, 0491784, all checks passed: first words 1.5 s with the brain, 0.7 s without)

Her log (58 asks since 9 Dec) showed about 9 s for an answer that needs a tool: 1 to 2.6 s of reading the Mac before the model started, about 2 s per model
turn, half a second waiting for claude to close, and 11 asks held up by a "which one?" card. Changes:
- `ahead()` reads the front window and open dialogs beside everything else instead of one after the other. A shortcut that failed halfway has the window read again.
- `run()` returns once a good result is in (`p.answered`); it still waits for claude's exit code when there is no answer or an error.
- `ASK_ME` asks only when a wrong guess would cost something; otherwise she takes the likeliest and says which. Approvals are unchanged.
- `BRAIN_DIRECT` (simple, sure cards only) tells the model not to weigh alternatives. Haiku's thinking cannot be switched off; only wording shortens it.
- A calendar card brings `CALENDAR_HELP` along, which she looked up in a round of its own before every calendar job. `Now:` carries the UTC offset for the same reason.
Measured here, real Haiku: 50 made-up asks, first turn 1.98 to 1.71 s, needless choice cards 4 to 0. Whole worker with stand-in Mac delays: first words 2.8 to 2.2 s.
Not addressed: "Reading the window" on the Mac takes 4 to 5.5 s (AX, then OCR). The installer runs the tests before installing.

## Friday 2.13: the brain is switched on (branch `claude/project-thread-txljh5`, with the reactor move merged in; merged to main 2026-12-28; installed 24 Dec 14:49, 01b9d28)

On the Mac: worker 247 of 256, needless questions 1, first words 1.8 s with the brain and 2.0 s without. Its last step (automated tests) froze: `main()` moves
itself out of Terminal's foreground, and the new tests ran it inside the test program, which macOS then paused. Only the tests were wrong; fixed after the install.

Step 3 of 7, second part. `brain_start` starts a second Claude (Haiku, no tools) at key-down beside the usual one; `brain_think` gives it the words,
two earlier turns, the front window and known facts; `brain_wait` takes the card, at most `BRAIN_WAIT` seconds after her words; `brain_move` turns it into
one change: `short`/`long` (a line added to the prompt), `ask` (one question, never twice in a row), `quiet` (spoken background talk: shown, not said: the `∅ ` line),
`resume` (a misheard resume ask) or nothing. Unsure, late, broken or switched off (Settings, Memory, Brain) means nothing changes.
- Instant commands (`fast()`) answer first and are neither decided nor counted. The card's worker is otherwise only written down; steps 4 on use it.
- `decisions.jsonl` has one line per finished ask: card, `did`, route, outcome. `corrections()` counts `fix` by week for the Control Room's Health list.
- Measured here on real Haiku, 24 Dec: her 256 past requests: worker 95%, reply length 206 of 207, needless questions 1 of 236, real requests ignored 0 of 196,
  background talk noticed 14 of 21 (the other 7 were unsure, so they get today's answer), corrections 8 of 10. 269 made-up: worker 94%, needless 6 of 251, ignored 0 of 254.
  First words: 0.6 s later than without the brain (tools/brain_speed.py).
- The installer runs both tests on the Mac against the download and installs only if they pass.
- Also in it: "play music" took 10 s to answer though the song started at once (24 Dec 13:15, ask-71621). Spotify can answer play with a stray code instead
  of JSON; `http_json` took that for a failure, and `play()` then read Spotify's whole cache for a playlist called "music" (playlists.json was rewritten that
  second). Now a stray answer to a PUT counts as done, and generic music never scans. Not seen directly in a log: reproduced with a fake Spotify.
- Known cost: one more idle Claude, about 118 MB, while she listens.

## The reactor moved to the top of its column (branch `claude/project-thread-8wgzxn`, on top of txljh5 aa4d05b; merged to main 2026-12-28, installed inside 2.13)

Amber, 24 Dec: "move the heart of friday up, leave the space below, we will figure out later". Only `.center` changed: same size, look and
movement, now level with the panels beside it. The warm glow behind it moved up 5% too, or the small hint line was too faint to read against it. The space under it is kept free on purpose. Installer: `Friday 2.12 Reactor Up.command`.

## Friday 2.11: the brain practises (same branch `claude/project-thread-txljh5`; merged to main 2026-12-28; installed 24 Dec 12:22, aa4d05b, all checks passed)

Step 3 of 7, first part. After every ask that needed Claude, `brain_practice` (called by `route_log`) starts `--decide` as its own process, which
writes the brain's card to `~/.config/atticus/decisions.jsonl` beside the ask id, route and outcome (words and reply: same id in log.jsonl).
Nothing reads the card yet, so Friday acts exactly as before. Off switch: Settings, Memory, "Brain practice" (`brain`).
- The deciding step (`BRAIN_WORKERS`, `DECIDE_SYSTEM`, `brain_decide`) lives in atticus.py; `tools/brain_test.py` tests that same code.
- No Sonnet for unsure cards: Haiku was unsure on 96 of 276, and Sonnet on 60 of them raised the right worker only from 96% to 97% for 1.5 s each.
- The practice brain does not see her facts and rules, only the ask and the two turns before.
- `tests/__init__.py` switches practice off for every other test, or each would start a real Claude.
- 24 Dec, after the install (in the branch, not on her Mac): Amber asked for a bigger test, so `brain_labels.json` has 199 made-up requests across
  all workers. The new ones scored lower than her real ones: 89% right worker. Instructions were changed on one half (`BRAIN_WORKERS`: agents never
  do a job; screen, mac, unclear sharper), then checked once on the held-back half: 89 to 93 of 100. Of the 81 it was sure of, 79 right.
  So: when unsure, act as today. "This" asks fail for lack of context: give the brain the front app and window title when it is switched on.
  Not yet re-run on her past requests with the new wording: do that before switching on.
Next: after about 30 asks, compare decisions.jsonl with what happened, then let the card decide reply length and worker, and count corrections.

## Friday 2.10: would the brain decide right? (same branch `claude/project-thread-txljh5`; installs nothing; run 24 Dec 01:38, cleared the bar)

Step 2 of 7. `tools/brain_test.py` holds the worker list and the deciding prompt (step 3 moves them into atticus.py) and replays 256 different past
requests from her log.jsonl, plus 20 made-up ones for big goals and workers she rarely uses. Haiku first, Sonnet only for cards marked unsure.
No tools, so nothing is carried out. `tools/brain_labels.json` holds the right answers by log id: the repo is public, so never her words.
- The bar was set before the first run (`BAR`). A run cut short by the plan's limit keeps its answers in `~/.config/atticus/brain-test-*.jsonl`.
- Finding: Haiku's card is whole about 0.6 s after asking (measured here, not on the Mac), but `claude` prints its result line 1.4 s later.
  Step 3 must act on the stream's `message_stop`, not on the result.
- Result on her Mac, Haiku with Sonnet for unsure cards: right worker 97% (269 of 276), reply length 98%, noise left alone 20 of 21, no real request
  taken for noise, big goals 12 of 12. Adds 0.7 s usually, 1.8 s at worst; Sonnet adds 1.5 s more. $0.25 at list price for the whole run.
- Reflex asks are left out: they never reach the brain. The right answers were marked by Claude, several allowed where more than one is fair.
`tests/test_brain_test.py`, 36 of 37 mutations caught; the one left is a flush that only matters if the Mac loses power.

## Friday 2.9: her memory works, as plain notes (branch `claude/project-thread-txljh5`, on top of ynvsj6 b2d3c7b; merged to main 2026-12-28; installed 24 Dec 00:54, f6e8eb3, all checks passed)

24 Dec: step 1 of 7 of Friday's brain (project files, brain-map/build-plan.html). Facts and rules moved from `me.json` and `memory.md` to notes
in `~/Friday Memory/You/`: `About me.md` and `Rules.md` (`ME_FILE`, `MEMORY`; under ATTICUS_DIR in tests). The old files move in at the first
read and stay as `*.backup`. The notes are the only copy; the app (`profileName`, `aboutMe` in Atticus.swift) reads the same one.
- Finding: `profile_context` sends everything she was told while it is under 4000 characters. Matching labels missed "play unc music" for the note
  "playlist alias". Contact details, places and Mac imports are only named until a label matches. Passwords and the like are never sent.
- Name: "Amber" was filed as "basic", so nothing found it. `_label_name` files a bare name in Basics as the name.
- Replacing: labels with one true value (`ONE_VALUE`, answer preferences) keep only the newest. For the rest, `--me add` and `--remember` show the AI
  the older look-alikes, since code cannot tell a change from an addition.
- Hand edits: saving changes only the lines that changed. A note that cannot be read is logged and never saved over.
`tests/test_memory_notes.py`, 47 of 47 mutations caught. Next: step 2, testing the deciding brain on her 356 past asks.

## Friday 2.8: her own words (run 23 Dec 23:46, saved)
Words found misheard in past requests go into the Dictation dictionary (`dictateWords` in settings.json), which the app already puts first in
its hint words. No app change, so 5d01080 stays installed; the words stay on the Mac, out of this public repo. tools/voice_benchmark.py now
compares the hint list with and without new words, from a plan file that the .command carries. Saved only if no worse.
Result with her voice: key words 5 of 12 before, 10 of 12 after; all words 81% before, 88% after.

## Friday 2.7: the "tailor" fix, benchmarked (installed 23 Dec 23:26, 5d01080)
2.6 ran on her Mac with her voice, 10 sentences: Apple 89% of words and 10 of 13 names, 0.4 s; Turbo 98%, 13 of 13, 1.7 s; base.en 91%,
12 of 13, 0.2 s. Hearing stays base.en. It heard "tailor my resume" as "tell him I resume", so "tailor my resume", Grafana and AlphaSense
joined the hint words and RESUME_ASK accepts that mishearing when "for this role" or the like follows. 2.7 (tools/voice_benchmark.*) has
her read 10 sentences, scores the installed version against the fix on the same recordings, and installs the fix only if it is no worse.
Result with her voice: resume asks caught 4 of 6 before, 6 of 6 after; words 77% before, 98% after; no wrong starts. All checks passed.

## Friday 2.5: try Whisper base.en (installed 23 Dec 22:54, passed)
Turbo took 3.4 to 3.7 s for every pass on her M2 whatever the audio length, and live words from 0.4 s of audio invented text. 2.5 (on
branch ynvsj6, on top of 8wgzxn 2d000cd; needs 2.4 run first) adds base.en, holds live words until 1 s of audio, compares base.en
with Turbo on made-up sentences and switches only if it is quick and about as accurate.

## Audit findings 7 to 10, and ElevenLabs removed (branch `claude/project-thread-8wgzxn`, on top of e5k1iw 3a9cc14; merged to main 2026-12-28; installed 23 Dec 22:48)

23 Dec, Amber: "fix 6 -10 and remove eleven labs". 6 was already done on e5k1iw.
7. Nothing is sent to Atticus's maker: `POSTHOG_KEY` is empty, so neither usage counts nor failure reports leave the Mac whatever her saved
   settings say. Both switches and the setup page about it are gone. Feedback and Source code open Eagerwolverine07/F.R.I.D.A.Y. That
   repo has Issues turned off (GitHub's default for a fork), so the feedback page needs Issues switched on there to work.
8. `typed(..., refused:)` reports when she cannot take the words; the page empties its box only on `control.sent(true, words)`, and
   otherwise shows "Still working on the last one".
9. `ControlRoom.refresh()` counts rounds without a reading the page really drew (crash, hang, bad output or a page error). After five
   (25 s, longer than CONTROL_DEADLINE) the pill says "Not updating since 2:14 PM" and tasks-problems.log gets the reason, once per 10 minutes.
10. `use_voice(engine)` in atticus.py is the only place that switches voices; it turns the other engine off and keeps its settings.
ElevenLabs is out of atticus.py, Atticus.swift and the tests; `elevenDir` became `voiceDir`. The installer deletes its files, including the saved key.
Friday 2.4 ran on the Mac 23 Dec 22:48: all passed but one error in the tests' own tidying up. A timer test removed its scratch folder while the
timer's shell was still writing there. Both timer test classes now wait for the shell to end; the app needed no change.
`tests/test_control_honest.py`, 26 of 26 mutations caught. Installer: `Friday 2.4 Audit 7 to 10.command` (project files, audit-7-10/); it also does
2.3's work (code and Kokoro's files).

## Audit must-fixes and Kokoro's files (branch `claude/project-thread-e5k1iw`, on top of main 51db70e; merged to main 2026-12-28; installed on the Mac 23 Dec 15:43, all checks passed)

23 Dec: Amber asked for a whole-code audit (Claude Doc "F.R.I.D.A.Y code audit", 18 findings), then "do the must fixed one and remove the
kokoro voice". Findings 1 to 6 are done here; 7 to 10 are on 8wgzxn (above); 11 to 18 are not started.
1. Alarms: "in 20 minutes", "tomorrow morning", "half past seven", "seven thirty" now give the right time (`spoken_clock`, `alarm_time`). Anything
   with more than one plain time, a weekday or "every day" goes to the AI. Before 5 AM, "tomorrow" means after this sleep.
2. A timer waits for the clock, not for seconds, so sleep no longer delays it; `caffeinate -i` keeps an open Mac awake until it rings. A closed
   lid still sleeps, and the reply says so. `restore_timers()` runs when the app opens: it restarts what a reboot killed and says what was missed.
3. "Cancel my daily briefing" turns the daily one off. "Stop" and "end" do too, unless one is being read, then only that stops.
4. `agents_watch()`: an error in the agents' loop is logged (once per 10 minutes each) and the loop goes on.
5. Safe mode asks before scripts (python, node, sh...), `xargs rm`, `sed -i`, cp, git reset --hard, crontab, launchctl and redirects after pbpaste/mdfind.
6. README, GUIDE, install.sh and flake.nix point at this repo. The README's line works once this is merged to main.
Kokoro: the installer deletes its files (about 1.2 GB) and the switch file. The code stays, so `Install Kokoro Voice.command` can bring it back.
`tests/test_audit_fixes.py`, 42 of 42 mutations caught. Installer: `Friday 2.3 Audit Fixes.command` (project files, audit-fixes/).

## One-week Whisper trial (branch `claude/project-thread-ynvsj6`, merged to main 2026-12-23; running on the Mac since 22 Dec)

Amber, 22 Dec: "let try whisper for a week". `ynvsj6` holds all of `8wgzxn` (both looks) as of f9eb5e6, so its file installs on top of the
glass look she has and removes nothing. Whisper (Turbo, English) is
whisper.cpp through Settings' existing engine. New: Apple listens whenever Whisper isn't set up or fails (10 minute rest, one line in
tasks-problems.log), and every utterance adds a line to `~/.config/atticus/hearing.jsonl` (engine, seconds, wait, words; dictated words
left out). Wake word and Meeting Copilot stay Apple. Files: `whisper-trial/Start F.R.I.D.A.Y Whisper Week.command` and `Go Back To Apple
Hearing.command` in the project files. Review on 29 Dec: compare hearing.jsonl with routes.jsonl from 3 to 22 Dec (about 20 of 80 asks
had a wrong word), then she decides: keep or go back.

First run 22 Dec 18:39 (23b6685): all passed but one stale Mac-only test harness (no `streamPlayer`); Whisper timed at 1.7 s. 18:42, first
real ask: "Couldn't confirm your words" (hearing.jsonl: 12.6 s of audio, gave up after 6.5 s, words right). Fixed: the wait is now 10 to
20 s, giving up counts as a Whisper failure, and app.err logs each pass's time. Same .command file installs it.

Also in this file (22 Dec evening): "read the daily brief" reads the stories aloud. Her Newsroom agent only saved them and said one
summary line, and "brief" (not "briefing") matched no command. It now reads the newest brief of the last 18 hours (agent's or built-in),
and the agent's done line says how to hear it. `tests/test_read_brief.py`, 12 of 12 mutations caught.
Amber then said all wordings should do this: "get/give me/play the daily brief (ready)", "read the full briefing", "read the results from
newsroom" are now caught by the instant path too, so they no longer start her Newsroom agent ("run newsroom" and "brief me" unchanged).

## News brief read aloud, any wording (branch `claude/project-thread-kup3vc`, on top of `ynvsj6`; merged to main 2026-12-23, installed 23 Dec 13:58)

23 Dec: "make my daily brief ready" and "read my brief" got a summary. Cause, from log.jsonl: only "Brief me" (and "... briefing") ever
reached the code that reads aloud; other wordings went to the AI. "Brief Me" still worked at 13:41 the same day. The 22 Dec fix on
`ynvsj6` was never installed (the Mac ran 23b6685) and listed whole phrases, so "make my daily brief ready" would still have missed.
Now `wants_brief` / `wants_news` go by the words used, not by phrases. A brief counts as today's from 5 AM. Asking again while one is
being made no longer starts a second. A brief that fails is said aloud. A crash inside any instant answer now goes to
tasks-problems.log (before, it silently went to the AI). `tests/test_read_brief.py`, 18 of 18 mutations caught.
Installer: `Friday 2.1 News Brief.command` (project files, news-brief/). From 23 Dec Amber wants installers named "Friday 2.N <what>", counting up. It leaves the Whisper trial setting alone.

## Control Room declutter (branch `claude/project-thread-8wgzxn`, merged to main 2026-12-23; all four fixes and the glass look installed 2026-12-22 18:33, all checks passed)

Amber's list of 22 Dec: repeated information, visual clutter, things that look broken. Each fix is agreed with Amber before it is made.

Fix 1, problems (agreed 22 Dec: "clear once it works again"): the pill said "3 THINGS" for three readings (music, markets, calendar)
that had recovered, because every tasks-problems.log line of the last 24 h counted. `problem_rows()` now marks each line open or
fixed: background readings by control-<name>.last, parts read on every refresh and repeating checks by their lines stopping,
the Deepgram voice by deepgram-usage.json (written only when a sentence came back). What leaves no sign of recovery stays open for
the day. `control_needs_look()` is the one list behind the pill (open problems, failed tasks, red health lines, one row each);
pressing the pill opens exactly those rows, then the fixed ones as "Working again". If the list is missing the pill says
"COULDN'T CHECK ITSELF". Gone: the Live Feed problem card, the Overview's "1 ISSUE" and its Problems line.
Test file: `Test F.R.I.D.A.Y Red Pill.command` (project files, declutter/). 35 of 35 mutations caught.

Fix 2, conversation (agreed 22 Dec): (a) a reply showed twice because "open the Control Room" opens the window halfway through, so
the page got the answer but not the question, and the live copy only ended when the question matched. `liveDone()` now goes by
time: transcript rows carry `at`. (b) `plain()` in ui/control.html strips Markdown marks from replies in the Transcript, but not
inside backticks. (c) `quick_which_voice()` answers "which voice are you using" from the voice files via `voice_now()`, which the
Overview's Voice line shares; quick_answer has turned "one" into "1" by then, and quick_voice trims a last "now".
Test file: `Test F.R.I.D.A.Y Conversation Fixes.command` (project files, declutter/), covers fix 1 as well. 33 of 33 mutations caught.

Fix 3, each thing once (agreed 22 Dec, "Wide Health panel"): the OVERVIEW is now HEALTH, two columns wide, health lines only, and a long
line wraps instead of ending in "…". Gone: RUNNING NOW (Tasks has it), COMING NEXT (Today has it), the now-playing chip, the "● LIVE"
badge, the date in Today, "say Friday" in the text box. Moved: the next event's heads-up time sits under it in Today (`headsup_note()`), and
held lines are counted in Speaking up. Hearing shows only while calling her would not work: `HEARING_FINE` lists the pauses that are
normal (a test makes every new pause reason in Atticus.swift pick a side). `overviewInfo()` keeps its name, since the app calls it, and now
reports the whole window's words. Test file: `Test F.R.I.D.A.Y Each Thing Once.command` (project files, declutter/), covers fixes 1 to 3. The two
earlier test files now fail on this branch, because they count six health lines. 36 of 36 mutations caught. Also fixed: a test in
test_fix_flow that failed about one run in four because its thread started before its setting was in place.

Fix 4, the calmer look (agreed 22 Dec: "keep every panel but do not change anything with reactor"): orange is only for the reactor, the
next event and a health warning; red still means a problem. No panel borders or lines under titles, no words under 12 px outside the
reactor. An empty panel says so beside its title and takes one line
(`feedN`, `running`, `waitingN`, `todayN`), and the lower rows are only as tall as what they hold. MARKETS wraps into rows and turns to the next
every 8 s (`tapeTurn()`), so a price is whole or not there; it waits while hidden or pointed at. Gone too: the progress bars in Today and
the TALK word. With every panel full nothing scrolls at 1249x818, 1410x818 or 1410x880. The reactor's code is pinned by a hash in
`test_the_reactor_is_untouched`: changing it needs Amber's yes. Test file: `Test F.R.I.D.A.Y Calm Look.command`, covers fixes 1 to 4.
31 of 31 mutations caught. That was the last item on Amber's list.

Glass look (Amber, 22 Dec: "glassy apple style", with "its own warm glow" behind it, reactor unchanged). `ui/control.html`: see-through
panels with a 20 px corner and a bright rim over one still, soft glow (`body::before`). There is no `backdrop-filter`: the glow is already
soft, so the panels look frosted without costing her 8 GB Mac a blur on every frame. The Activity panel is solid because it opens over
others. The system font, and words in normal capitals; the reactor's words keep their capitals and monospace. `control.solid(true)`, sent
by Swift with every refresh, makes panels solid when Reduce transparency is on. `CalmLook` measures every word against the brightest dot
behind it (4.5 to 1 at least) at three window sizes. The window's picture now reports `glass` and `solid`. 31 of 31 mutations caught.
Its file, "Test F.R.I.D.A.Y Glass Look.command", replaces "Calm Look" (never run). Installed as a7c2c3b on 22 Dec, all checks passed at 1470x923. The app used 24% of one core with the
window open against 15% before; one 8-second reading each, window size of the first unknown.
Market bar (Amber, 23 Dec: "sliding and not like before", then chose "Run sideways, as before"): fix 4's rows that slid up every 8
seconds are gone. The prices are one line again, running left at 40 px a second with soft fades at both ends (`tapeFill` in
`ui/control.html`). New since the old bar: a changed price never makes the line jump, a few prices stand still, and pointing at the bar
holds it wherever you point (the reactor's unseen corners used to cover its middle). 18 of 18 mutations caught. File: "Friday 2.2 Market
Bar.command". Installed as fe2defe on 23 Dec 14:15, all checks passed.
The one-week Whisper trial (`claude/project-thread-ynvsj6`, 5abf7d5) is merged in, so this branch holds both; it was merged after that install, so her Mac does not have the trial from here.


## Phase 3, step 4: Overview panel, since reduced to Health by declutter fix 3 above (same branch `claude/project-thread-l1uj6i`, merged to main 2026-12-23, installed 2026-12-22 13:32)

The Control Room's SYSTEM rings and ASK PATHS are replaced by one OVERVIEW section spanning two columns of the bottom row:
RUNNING NOW (up to 3 live tasks, plus "Holding N lines, why"), COMING NEXT (the next timed event and when its heads-up is due,
or "heads-up given") and HEALTH (Voice, Hearing, Speaking up, Calendar, Mac, Asks today, Problems, each with a dot: green ok,
gold look, rose broken). `control_overview()` builds it from local files only: the task list, `speak-up.json` (written by the
agent manager's `show_speak_up()` when the hold or the waiting lines change, and hourly), control-calendar.json,
calendar-headsups.json, the voice files, and the tail of app.err ("Wake word:", "Deepgram refused/failed"). Found on the way:
`control_system()` ran pmset, ps, vm_stat and sysctl inside the 5-second refresh, against the rule; it is now the background
reading `system` (every 30 s while the Control Room is open), like the weather. The app can picture its own panel
(`Atticus --control-room picture`: WKWebView snapshot to control-overview.png, the panel's words line by line to
control-overview.json), so the test file needs no Screen Recording permission. Tests: `tests/test_overview.py` (incl. a real
browser at 1410x880 and the refresh timed under 0.1 s; 28 of 28 mutations caught). Test file: `Test F.R.I.D.A.Y Overview.command`
(project files, overview/): installs, proves the reading starts no program and goes nowhere online, opens the real Control Room,
takes the picture (Downloads/friday-overview.png) and checks every line against her logs, worked out separately.

## Voice fix: retry a timed-out sentence, log the Mac voice taking over (`claude/project-thread-aq308r`, merged into `claude/project-thread-l1uj6i` on 22 Dec; merged to main 2026-12-23, installed 2026-12-22 13:32)

21 Dec 1:11 PM local: every Deepgram sentence of one answer failed with curl 28, HTTP 000 (timed out, no reply; the key was not
refused, no 401), so she heard Apple's voice. Only app.err knew why. Deepgram stayed switched on; the next answer would try it
again. Same thing once before, 11 Dec 17:43. Fix (Atticus.swift only): a sentence that fails with no reply or a 5xx, before any of it
played, is tried once more with a 5 s connect wait (3 s the first time). When the Mac voice does take over, or an answer is cut off
partway, or the key is refused (Mac voice for an hour), a line goes to tasks-problems.log (at most one per 10 min, a refused key
always), which the Control Room shows as its newest problem. Tests: `NetworkBlipTests` in `tests/test_deepgram.py` (12 of 12
mutations caught). Test file: `Fix F.R.I.D.A.Y Voice.command` (project files, voice-fix/): first sends one real sentence to
Deepgram with her saved key and says whether the key, the network or nothing is wrong, then installs and checks.

## Phase 3, step 3: Calendar heads-ups (same branch `claude/project-thread-l1uj6i`, merged to main 2026-12-23, installed 2026-12-22 and passed)

About 10 minutes before each timed event (pref `headsUpMinutes`, default 10, 0 = off) she says "Boss, <title> starts in N
minutes." The app's own agent manager (`Agents(headsups=True)` in `agents_service` only; tests and one-off managers never
fetch) checks every 30 s (`calendar_headsups`), reading control-calendar.json, the Control Room's copy; it starts the background
calendar read itself when the copy is 4+ min old, so heads-ups come with the Control Room closed, and says nothing from a copy
older than 7 min (a moved or deleted event). `headsups_due()` skips all-day items and started events; each title+start is
warned once (`calendar-headsups.json`, kept a day, survives restarts; a moved event is new). Already on a call or in a meeting:
written to the Activity view, not said. Otherwise it goes through manners and bundling, with the event start as its expiry
(says entries may be [line, at, until]); held past the start, it is dropped ("the event began while she waited").
Tests: `tests/test_headsups.py` (incl. a whole day replayed every 30 s on a fake clock; 13 of 13 mutations caught). Test file:
`Test F.R.I.D.A.Y Calendar Heads-ups.command` (project files, headsups/): replays her real calendar for today, and puts one
pretend event in the calendar COPY (never her calendar) so she says one real heads-up, then puts the old copy back.
Installed 2026-12-22 12:42 local (9a1318d): every check passed (366 tests; her two real events each get one heads-up 10 min
before; the real heads-up was said). Rereading the calendar from Terminal failed (Terminal has no calendar permission) and logged
one problem line at 12:45:57; the test file now restores the old copy and lets the app reread it instead.

## Phase 3, step 2: Bundled updates (same branch `claude/project-thread-l1uj6i`, merged to main 2026-12-23, installed 2026-12-17 and passed)

When `pump_ping` lets lines out, two or more lines, or one held back by a call, meeting, sharing, away or full screen (not merely
"talking to F.R.I.D.A.Y"), become one `say` line from `bundle_line()`: "While you were on your call, boss: <parts>" or
"Boss, 2 updates: <parts>". Each part keeps its words exactly (only its "Done, boss." / "Boss," opening goes); at most 3 are read
(`BUNDLE_MOST`), the rest are "And N more in your Activity view." The finished tasks' chips still come up, silently (ping with an
empty announce). A single line with nothing held is unchanged. Quiet mode still wins. No Swift change. Tests in
`tests/test_manners.py` (9 of 9 mutations caught). Test file: `Test F.R.I.D.A.Y Bundled Updates.command` (project files,
bundled/): it also bundles her real past "Done, boss" lines from `agents/*/state.json` and checks every word survives, and says
one two-part test line out loud.
Installed 2026-12-17 17:30 local (f75de36): every check passed (346 tests on the Mac; all 8 of her past lines kept word for word;
the two test lines said as one).

## Phase 3, step 1: Manners (branch `claude/project-thread-l1uj6i`, merged to main 2026-12-23, installed 2026-12-17 and passed)

On 2026-12-17 Amber started roadmap v2 Phase 3, "She speaks up" (brief: Claude Doc "Phase 3 brief: She speaks up"; order:
manners, bundled report-backs, calendar heads-ups, Overview panel, faster first words, talk over her). Built on
`claude/project-thread-v44xg3` (short spoken replies), which her Mac ran at 20:39 UTC that day (atticus.py checksum), so this
branch holds every earlier update too.
Evidence: "Done, boss" and window-watch lines waited only while she was talking to F.R.I.D.A.Y (`announce` in Swift,
`agent_ping_ready` in Python), so they could speak over a Zoom call; quiet mode only silenced the morning hello; a line Swift
could not say within 2 minutes was dropped with no trace.
Now: Swift's `speakUpHold()` (meeting, sharing, call app on the mic, away via `someoneThere()`, someone else's full-screen app;
her own Control Room full screen does not count) is read every 2 s into `speakUpHoldNow`, logged to app.err on each change
("Manners: ..."), and sent as the box's `hold` (now sent even with no task chips). atticus.py holds pings and watch lines while
held; a held watch line older than 30 min (`ANNOUNCE_FRESH`) is dropped during the hold, not said when the call ends; quiet mode
keeps the voice silent (the chip still shows). Swift reports `said` / `unsaid`; every unasked line lands in `activity.jsonl` as
kind `voice` ("Said:"/"Not said:" + why, e.g. "waited 12 min (on a call (Zoom))"), shown under a new SPOKEN filter in the
Activity view. The morning hello uses the same rule. Tests: `tests/test_manners.py` (13 of 13 mutations caught).
Test file: `Test F.R.I.D.A.Y Manners.command` (project files, manners/); it says one test line out loud.
Installed 2026-12-17 16:37 local (0fd1ad0): every check passed (336 tests on the Mac, the real test line said and recorded under
SPOKEN, Control Room reading 0.17 s). app.err then showed "Manners: holding unasked lines (in a full-screen app)" at 16:52.

## Combined update (branch `claude/project-thread-bxrleg`, merged to main 2026-12-23, installed 2026-12-17)

On 2026-12-17 Amber asked which updates she had not installed. Every unmerged branch had its own test file, and each file installs
its own branch, so running them one by one undid the one before. Evidence: the Mac runs d20df4a (atticus.py checksum, installed 2026-12-15 18:35
local). On 2026-12-15 she ran `Test F.R.I.D.A.Y Resume Agent.command`, which installs `claude/project-thread-7r2omq` (d20df4a, "Taylor my
resume"); that branch lacks the watch announcement and its timer follow-up (qcrog1), the wake-up fix (ysgs2o), the Control Room
problems fix (rv9vje) and the day hello (ji0754). This branch merges rv9vje (which holds qcrog1 and ysgs2o), ji0754 and 7r2omq;
only STATE.md conflicted. 0giin0 and fbj0fd add nothing but STATE notes. Python suite: 1525 tests, only the 2 known sandbox
failures. Test file: `Install F.R.I.D.A.Y Updates.command` (project files, all-updates/). From now on, base new work on this
branch (or main once merged), never on one of the older branches, or the install drops the rest.
Installed 2026-12-17 14:36 local (4c257ec): sections 1-4 of the report all passed (354 tests on the Mac; wake word
"listening" 24 s after launch). The window was closed during section 5, so the report stops there, but control-*.last show
calendar, weather, markets and music all read "ok" in the background at 14:38-14:39 and tasks-problems.log got no new line.

## Shorter spoken replies to short tasks (branch `claude/project-thread-v44xg3`, on top of bxrleg, merged to main 2026-12-23, installed)

Amber (2026-12-17): "it speaks longer for even short tasks". Evidence from log.jsonl: answers that went through the AI (median 9 s,
vs 1.7 s for instant ones) confirmed calendar adds in 35-55 words, mostly housekeeping read aloud: the length the AI picked
("I set it to one hour since you didn't give a length"), her email address, "I read the times as Eastern", "tell me if you want it
shorter". Instant replies were already short. Fix: the voice-mode prompt now asks for one sentence after a done task (same length
as before, so the prompt budget holds), and `for_the_ear()` drops those housekeeping sentences from a voice-mode task that ran and
worked, before it is said, logged and remembered. Failures, plain answers and typed asks are untouched. On her six logged calendar
confirmations: 41 words on average down to 21. Tests: tests/test_short_replies.py. Test file: `Test F.R.I.D.A.Y Short Replies.command`
(project files, short-replies/), which installs this branch, so it also keeps everything in the combined update.

## Installed on his Mac

Main (identical to branch `claude/project-thread-xf0sio`; all of Phase 2 merged 2026-12-10 at Amber's request, merge 4fc3f8c). The Mac runs f4ede38, which has the same code as that merge. Before that, main ( failure kinds and retries merged 2026-12-10; installed by
`Test F.R.I.D.A.Y Retries.command`, all checks passed; before that approval levels + inbox), installed by
`Test F.R.I.D.A.Y Approval Levels.command` on 2026-12-10; every check passed, including the Swift build.
Because it sits on main, the Mac also has the markets fix. Amber does not want Deepgram hearing, so on 2026-12-10
she chose to merge `friday-apple-hearing` into this branch (Apple speech is the only hearing); main still has
Deepgram hearing. Reinstalled at 1694ff4 on 2026-12-10; all 23 checks passed, Deepgram listening confirmed gone.
At Amber's request the whole branch was then merged to main (e1f7b41), so main and the Mac now match: main no
longer has Deepgram hearing.

## Control Room problems fix (branch `claude/project-thread-rv9vje`, merged to main 2026-12-23, installed)

Evidence (12 Dec): the panel said "5 recording problems today". tasks-problems.log held three Spotify "handshake timed out"
lines in 30 s and a 20 s give-up while the Wi-Fi was down (Deepgram curl 28 in app.err at the same minute), and a give-up
9 s after the Mac woke from sleep (app.err "waits (asleep)" 02:02, "listening" 02:09). Spotify and the weather were still
fetched inside the 5-second refresh, and the calendar helper too (it gave no answer silently, so Today showed yesterday's
events). Now weather, music and calendar are fetched like markets: a detached `--control-refresh <name>` per stale reading,
outcome in `control-<name>.last`. A passing network error is kept there, not in the problems log; a real failure is written
once per outage; a sleep mid-reading is not a stall; Today only shows today's events; the panel names the newest problem.
Test file: `Test F.R.I.D.A.Y Control Room Problems.command`.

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
  Merged to main on 2026-12-10 (with Phase 2) and installed; the Mac test confirmed Deepgram listening is gone.

## Phase 2: Safe autonomy (complete, merged to main 2026-12-10)

On 2026-12-10 Amber confirmed "next phase" means her roadmap v2 (the picture in the project files):
Phase 2 is Safe autonomy, not the Control Room panel ideas below. Its gate: no silent failures,
nothing sends without a yes.

- **Merged to main and installed (2026-12-10):** approval levels, branch `claude/project-thread-xf0sio`.
  Every risky action falls in one of seven kinds (send, buy, delete, programs, files, clicks, connectors),
  each Auto, Confirm or Restricted, saved in `approvals.json`. Default is Confirm everywhere, so nothing
  changes until she sets a level. Restricted is refused with no card, even with Safe mode off, and written to
  `tasks-problems.log`. Send, buy, delete, programs and connectors can never be Auto. A named agent's own level
  can only be stricter. Stricter can be set by voice at once; looser needs her click in a private dialog.
  Enforced in the tool gate, `--web click`, `--hands` and shortcut replay. Not covered: Atticus.swift's own
  raw clicks (Swift cannot be compiled here). Test file: `Test F.R.I.D.A.Y Approval Levels.command`.
- **Merged to main and installed (2026-12-10):** the approvals inbox, same branch. `control_approvals()` lists every
  background task waiting for her yes (read from `agents/<id>/state.json`, local files only, inside the 5-second
  refresh), plus what is Restricted and today's refusals (from `tasks-problems.log`). A new APPROVALS panel sits in the
  middle row; plain Allow cards get NO / ALLOW buttons that post `{approve, question, answer}`, which Atticus.swift's
  ControlRoom hands to the agent manager exactly like the task's own card (setup and pick questions only OPEN the task).
  The Tasks panel became compact rows (3 shown, "+N more") to make room. The same test file covers both.
- **Merged to main and installed (2026-12-10):** failure kinds, retries and clean cancel, branch
  `claude/project-thread-xf0sio` (restarted from main after the merge). Evidence: the Newsroom routine failed 8 mornings
  in a row (Nov 15-25) on a refused permission (routine agents run in don't-ask mode and could not call the helper) and an
  expired Claude sign-in, each shown only as "did not return a valid task outcome". Now every failure gets a kind
  (restricted, signed-out, permission, network, crash, other) and a plain next step first; a failed answer keeps the
  agent's own reason; only a backend network/service error is retried, twice, 30 s then 120 s later (`retryAt`, drained
  by `tick()`, so it survives a restart); a stop drops a waiting retry; a routine failing 3 runs in a row writes to
  `tasks-problems.log`. Test file: `Test F.R.I.D.A.Y Retries.command`. Not fixed: why routine agents cannot call the helper
  in don't-ask mode (the routine has since been removed).
- **Merged to main and installed (2026-12-10):** picking up after a restart and never the same action twice,
  branch `claude/project-thread-xf0sio` (installed 8a90d95; `Test F.R.I.D.A.Y Resume.command` passed every check on the Mac). Evidence: `Agents.__init__` already resumed every
  unfinished task after a restart with no age or count limit, and repeats were prevented only by the AI's instructions;
  no agent log on the Mac shows a restart-resume yet. Now: a task last active 6 h or more ago (`RESUME_MAX_HOURS`, from
  its log.jsonl time) or already resumed twice (`RESUME_MAX`) is not resumed; it fails with `errorKind: restart`, a plain
  reason and a `tasks-problems.log` line. A task that was running gets `uncertain-write`, so the gate makes it look before
  any write. In agent tasks, every send, buy or delete the gate lets through is recorded in
  `agent-gates/<id>/done-actions.jsonl` (fingerprint of tool + input, sandbox/timing fields ignored); the identical action
  again asks "This task already did this exact send at hh:mm. Do it again?" even with Safe mode off or allowed-for-task.
  An unreadable record asks too. Not covered: `--hands`/`--web` clicks (one button label can be a different email each time)
  and main asks. Test file: `Test F.R.I.D.A.Y Resume.command`.
- **Merged to main and installed (2026-12-10):** approving by voice, same branch (installed bf5d2d8; `Test F.R.I.D.A.Y Voice Approvals.command` passed every check on the Mac). Before this a new
  question only played a Ping. Now `quick_approval` (first in `quick_answer`, no AI): "what's waiting" / "approve it"
  reads back the newest plain Allow card ("The X task wants to use Gmail send message, to ..., subject ..., saying ...")
  and stamps `voice-readback.json`; a bare yes/no in a later ask within 2 minutes (`VOICE_FRESH`) answers that one card
  through `agent-answers/<uuid>.json`, which `Agents.voice_answers()` (in `tick()`) checks against the card and hands to
  the normal answer action, logging a `voice-answer` event. Her words are read from `request_file` (not the AI's), only in
  the ask process itself (`ATTICUS_RELAY_OWNER` == pid), never in agents; the gate denies any tool touching those files.
  Changed card, already answered, late, or not picked up in 3 s: nothing happens and she hears why. Setup and pick cards
  stay on screen. Test file: `Test F.R.I.D.A.Y Voice Approvals.command`.
- **Merged to main and installed (2026-12-10):** the Activity & logs view, same branch (installed f4ede38; `Test F.R.I.D.A.Y Activity.command` passed every check on the Mac, reading her real last day in 0.00 s). `control_activity()`
  (a `control_state` part, local files only, logs read from their ends) merges the last 24 h of `routes.jsonl` asks, task-list
  starts/ends/waits, the new `activity.jsonl` (every Allow card's answer from `ask_user`, and every send/buy/delete from
  `remember_action`; trimmed to 1000 lines past 200 KB) and `tasks-problems.log`. The page shows it as an overlay over the
  panels with ALL/ASKS/TASKS/APPROVALS/PROBLEMS filters; opened by the ACTIVITY & LOGS button under the live feed, the
  status pill (problems first) or "show my activity" (touches `control-activity`; the page opens when its time changes).
  Esc closes the list first, then the window. Test file: `Test F.R.I.D.A.Y Activity.command`.
- **Phase 2 is fully built.** Everything above is on `claude/project-thread-xf0sio`; the restart/repeat rules and voice
  approvals and the Activity view are installed and passed on the Mac; all of it was merged to main on 2026-12-10 (4fc3f8c). Next is roadmap v2 Phase 3, She speaks up.

## Background tasks can use her helper (branch `claude/project-thread-fbj0fd`, merged to main 2026-12-23, installed)

Done before Phase 3 at Amber's request. Evidence (her `agents/*/log.jsonl`, Nov 14-25): every helper read a background task
made (`--read`, `--search`, `--history`; 16 of 16) was refused by Claude Code in 0 s "because it is running in don't ask mode",
although the gate said yes. Reproduced here with the real `claude` 2.1.326 against a local stand-in API: the gate rewrites
the read to `/bin/sh <helper> ...` and asks to leave the sandbox, but only `<helper> *` was on the sandbox's
`excludedCommands`, and don't-ask mode refuses any unlisted command leaving the sandbox even after a hook's yes.
Separately, plain look-ups (`--routine list`, `--help`) put up an Allow card at 9 AM; the Mac slept, the card's monotonic
600 s outlived Claude's 660 s hook limit, and the task was refused with that same misleading reason. That is the whole
Newsroom routine failure (8 of 10 runs; the other 2 were an expired sign-in).
Fix: `helper_run()` is used for both the rewrite and `SAFE_OUT`; pure look-ups (`HELPER_LOOKUPS`: routine list, tasks,
routes, approvals, help text, calendar `list`) count as reads for agents; `ask_user` ends on the wall clock too; a background
task's unanswered card says "nobody answered... finish as needs-you" instead of "the user said no". Anything that changes,
sends, opens or clicks still asks; approval levels unchanged. Still not covered: a non-helper command she approves to run
outside the sandbox ("Run outside the safe folder?") is still refused by don't-ask mode after her yes (no evidence she hit it).
Tests: `tests/test_agent_tools.py`, live `tests/test_agent_tools_live.py` (real `claude` + `tests/mock_claude_api.py`).
Test file: `Test F.R.I.D.A.Y Agent Tools.command` (project files, agent-tools/).

## Roadmap

Phase 1 is built: memory diet (he decided no code change was needed), the task list plus
ask-path log, and the Control Room wired to it, which grew into the whole Command Center.

Control Room extras, suggested and not yet decided (not Phase 2): compacting the Tasks panel, merging System and Ask Paths
into one Vitals panel, Headlines / Next up / Mode panels, and tinting the Now Playing glow
to match the album art.

## Resume agent and "Done, boss" (branch `claude/project-thread-7r2omq`, merged to main 2026-12-23, installed)

On 2026-12-11 the permissions fix (`claude/project-thread-0giin0`) was merged into this branch, so installing it keeps her
permissions; `Test F.R.I.D.A.Y Resume Agent.command` fails loudly if the install is not signed with the Atticus certificate.
Her Mac ran the first version of that test file (0d951d9) on 2026-12-11 04:00 UTC: all passed, Swift build included, and 21 of 21
refused November helper reads would now run (the tool fix is confirmed). The rules-update commits after it are not installed yet.

Built on top of `claude/project-thread-fbj0fd` (the tool fix above), so installing this installs both. Amber asked on
2026-12-11 for two background agents that "just do stuff" and then F.R.I.D.A.Y says "done, boss" (an early piece of Phase 3).
Agent 1 is the resume agent; agent 2 is not named yet.

- **"Done, boss"**: when any background task ends, `finish()` stores `announce_line(row)` ("Done, boss." + first sentence of
  its summary, or "Boss, X didn't finish." + why) and pings; failed tasks now ping too, only to be spoken. `pump_ping` still
  waits for a free box and empties the line after 30 min (`ANNOUNCE_FRESH`). Swift's ping handler calls `app.announce`, which
  waits (up to 2 min) while she is talking, listening or hearing an answer, never in a meeting/share. Pref `announceDone`.
- **Resume agent**: "tailor my resume for this role" (`quick_resume`, before the AI) reads the front browser tab's job
  description (`page_text`, all pages), saves it to `resume-jobs/<id>.json` and queues `resume-<id>` on the routine queue.
  The supervisor (`start_resume`) copies `~/Documents/F.R.I.D.A.Y Resumes/My rules/` (her rules word for word + base `.tex`
  + any examples) and `job.txt` into a new agent's folder, on `opus` (pref `resumeModel`). The agent only reads and returns
  the LaTeX in its reply, so no approval card can stop it; `resume_deliver` saves "Company - Role - date.tex" into
  `F.R.I.D.A.Y Resumes`, never overwriting. No file or a broken document is a spoken failure. Setup missing: she is told
  what to put where. Agreed with Amber: one side-by-side test against her Claude project before relying on it.
- Her rules (pasted 2026-12-11, saved as `My rules/rules.md`) need a master .tex AND a "brain dump" file (required by name),
  run a 7-step workflow, and output only the inside of the document: `resume_latex` puts the master's preamble back.
  `resume_check` measures every bullet as printed for her four roles (Bank of America 5, CIBC 5, Calmcare 4 at 110-120
  characters; Sonic Biochem 2 at 160-175, our reading of "175": her own master's Sonic bullets measure 164-171, and all 14 of
  her other master bullets measure 110-120 with this counter), plus no semicolons or dashes; misses go back to the agent as a
  queued follow-up (like a retry) up to `RESUME_FIXES` = 2 times, then it saves anyway and says what still breaks. Steps 1, 2
  and 7 are saved as "<name> - fit report.md"; the spoken line includes "Fit went from A to B".
- Her side-by-side test (2026-12-11, her Claude project vs the agent): the agent told the better story; the project was cleaner on
  mechanics. So `resume_check` also sends back: dropped hyphens in compounds her files hyphenate, an opening verb used twice,
  and any number not in her master or brain dump (skipped if a Word/PDF input can't be read). Only semicolons and em dashes
  are banned now (the agent had been dropping hyphens). Her resume, rules and brain dump never go in this public repo.
- No asks (2026-12-11, her logs): the quick-path run asked 3 times (Bash `cat` of its inputs, python to count characters); her
  "run the resume tailoring agent on this job description" missed `RESUME_ASK`, so a general agent ran it and asked 10 times.
  Now resume agents run with `destination: 'resume'`: tools Read,Glob,Grep only (no Bash, so nothing can ask) at effort high,
  and `RESUME_ASK` also matches "resume tailoring". Live test proves the real `claude` is never offered Bash.
- One step, Sonnet (2026-12-11, her choice): her text files (.tex/.md/.txt) and the job description go into the agent's first
  message whole (`resume_brief(..., files)`), so it answers in one step instead of opening files (her Opus run: 8 steps, about
  $0.55 API-equivalent on her plan). Word/PDF inputs are still opened with Read. Model default `sonnet` (pref `resumeModel`).
- Hearing (2026-12-15, routes.jsonl): Apple speech wrote "Taylor my resume", so the ask missed `RESUME_ASK` and a general agent
  did it (no scores, no checks, reused an old Box resume). `RESUME_ASK` now takes "taylor/tailer" and "tailor ... job
  description/posting/this role" (Dec 12: "resume" was heard as "Zoom app"). Her Mac was on df9c652, before the Sonnet/one-step commit.
- Output folder: `~/Desktop/Agent resumes` (her choice, 2026-12-11); inputs stay in `~/Documents/F.R.I.D.A.Y Resumes/My rules`.
  macOS asks once before Atticus may write on the Desktop; a refusal is a spoken failure naming Files and Folders.
- Tests: `tests/test_announce.py`, `tests/test_resume_agent.py`, live case in `tests/test_agent_tools_live.py`.
  Test file: `Test F.R.I.D.A.Y Resume Agent.command` (project files, resume-agent/).

## Permissions that survive reinstalls (branch `claude/project-thread-0giin0`, merged to main 2026-12-23, installed)

Built on `claude/project-thread-7r2omq` (so it carries the resume agent and the tool fix). Evidence (2026-12-11): Amber
switched Screen Recording on for Atticus but she still could not see the screen; app.err showed "could not create image
from display" from the running app (started 20:34 local, after a reinstall) and "Wake word: waits (mic permission)" after
each reinstall. The installed binary was signed ad hoc (code directory flags 0x2, empty requirements, no certificate):
build.sh's "Atticus Local Signing" setup had failed silently (`|| true`, `2>/dev/null`), so every build since 14 Nov got a
new signature and macOS voided every permission on each reinstall while System Settings still showed the switch on.
Fix: `tools/sign-app.sh` (called by build.sh) keeps the certificate in its own keychain
(`~/Library/Keychains/atticus-signing.keychain-db`, password in the script), puts it on the search list only while signing,
prints which step failed, and exits 3 on the ad hoc fallback. `Atticus --perms <file>`, started with `open`, writes the
build's own permissions (screen, a real ScreenCaptureKit read, mic, speech, accessibility).
**Any branch without this fix still signs ad hoc and voids her permissions when installed**, so new branches should
start from this one (or from main once it is merged). Tests: `tests/test_signing.py`.
Test file: `Fix F.R.I.D.A.Y Screen Permission.command` (project files, screen-permission/): installs, clears the stale
grants (`tccutil reset All com.atticus.app`), reopens setup for her clicks, then reinstalls once more to prove the grant survives.

## Window watches say "Boss, your <task> is done." (branch `claude/project-thread-qcrog1`, merged to main 2026-12-23; 5946a16 installed and passed 2026-12-11)
Built on `claude/project-thread-7r2omq` (so it carries the resume agent, "Done, boss", the tool fix and the permissions fix).
Evidence (her log.jsonl, 2026-12-11 00:20-00:24 UTC): "let me know when Claude finishes" started
`--watch "Claude" "Build two background agents" gone "Running a command" "Tell the user Claude has finished..."`. It fired at
00:24:46 and showed the notification; the follow-up then ran as a whole AI ask (12 s) whose reply ("Boss, Claude has finished...")
went to the detached watcher's /dev/null. Nothing was ever spoken.
Fix: `watch()` queues its ending as a spoken line with `announce_later()` (`announcements/<hex>.json`); `Agents.tick()` picks it up
(`spoken_lines`, taken by rename) and `pump_ping` emits `{"event":"say"}` only once the box is free; Swift's AgentPanels hands it to
the same `app.announce` as "Done, boss" (waits while she talks, listens or hears an answer; not in a meeting/share, where the
notification is enough). Lines older than 30 min (`ANNOUNCE_FRESH`) and unreadable or unwritable lines go to `tasks-problems.log`.
New `--name "<task>"` on `--watch` (the AI is told to add 2-5 words) gives "Boss, your resume agent build is done."; without it,
"Boss, <title words> in <app> is done." Giving up (3 hours, unreadable window) is said too. A follow-up that only tells her
(`TELL_ONLY`: tell/notify/let ... know/say/announce) is no longer run. The Watch line of the system prompt was rewritten 2 characters
shorter, because the prompt is at its 11,200 budget. Tests: `tests/test_watch_announce.py`.
Test file: `Test F.R.I.D.A.Y Watch Announce.command` (project files, watch-announce/).
- **Claude-thread watches follow the ticking timer (same branch, 6d05bf3, not yet installed).** After installing, Amber found it
  "said too early and then too late". Evidence: her 17:05 watch was `--watch "Claude" "Claude" gone "Contemplating"`; Claude's
  status word changes every few seconds, so it fired at once, and nothing was watching when the thread really ended. A 6-minute
  recording of her Claude window (`Record Claude Window.command`, OCR via `Atticus --text`) showed a short status line ending in a
  ticking timer ("Running a command on your computer 31s", "Tinkering 3s") in every working reading but one, and in none of the 25
  readings after. (`--hands see` from a double-click file is refused Accessibility, so the Stop/Send icons could not be read.)
  Now any watch whose app name contains "claude" ignores the phrase: working = a line of 70 characters or fewer ending in
  `Ns`/`Nm Ns`/`Nm` whose value changed since the last reading; done = 3 readings in a row (about 15 s) with none, after it was seen
  working, or 12 readings (1 minute) if it never was. Her readings are the test fixture (`tests/fixtures/claude_window_readings.json`).
  Limit: it reads whichever thread the Claude window is showing.

## Voice wake-up stayed off behind a setup window (branch `claude/project-thread-ysgs2o`, merged to main 2026-12-23, installed)

Reported 2026-12-11 about 8:50 PM local: "suddenly voice wakeup is not working". Evidence in app.err: at every launch since
10 Dec the launch-time Claude check (`atticus.py --check`) failed and the setup window opened by itself; she usually closed it
within seconds. After the 16:41 install it stayed open, and `wakeTick` waited on `onboarding.win != nil`, so the log reads
"Wake word: waits (onboarding)" from 16:41:25 on with no "listening" after it. Not a microphone permission loss (that reason
never appears) and not a crash (same app process all evening).

Fix: setup holds the wake word only while its window is in front (`holdsListening`, key window); a setup window that opened by
itself closes once the check passes; the launch check asks twice, 30 s apart, before opening setup, and writes each failure to
app.err ("Setup check failed at launch: need=... text=..."). Why the check fails at launch is not known yet: the next app.err
lines and section 3 of the test file will show it. Test file: `Test F.R.I.D.A.Y Wake Word.command`
(report `friday-wake-word-test.txt`); `tests/test_wake_setup.py` (native checks build Swift on the Mac).

## Morning hello comes on her real mornings (branch `claude/project-thread-ji0754`, merged to main 2026-12-23, installed)

Built on `claude/project-thread-qcrog1` (so it carries everything above, signing fix included).
Evidence (2026-12-11, her logs): her first use of the day in log.jsonl/routes.jsonl was before noon on only 5 of 22 days
(usually 11:30 to 2 PM), so the 5-to-noon window skipped most days without a trace. On 11 Dec the hello fired at 5:17 AM in a
wake with the screen locked (she had left at 3:16 AM); speaking it threw "player did not see an IO cycle" in
`StreamPlayer.begin` and crashed the app (app.err), and the day was already spent because atticus.py marked it the moment the
words were worked out. Dec 10 worked (11:31 AM, app.err shows it speaking).
Fix: window is now 5 AM to 5 PM ("Good afternoon, boss." after noon; `MORNING_UNTIL`). `--morning` no longer marks the day;
the app calls `--morning-said` only after `app.morning()` really speaks (it returns false when busy or nobody is there, and
the 30 s timer tries again). `someoneThere()`: not asleep, session active, display awake, screen not locked. The activity
check uses real key/mouse input (`.hidSystemState`). The voice player refuses to start with the display asleep (Mac voice
instead) and stops its engine before sleep, so the 11 Dec crash cannot recur. A failing `--morning` is logged in app.err.
Test file: `Test F.R.I.D.A.Y Morning Hello.command`.
