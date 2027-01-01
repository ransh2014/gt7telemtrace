# Changelog

All notable changes to TRACE are documented here.
Format loosely follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [2.0.0] - 2027-01-01
**Your own race engineer, and lap reviews you can read in seconds.** Includes 1.7.0, which was finished but never published. PC and Android get the same features.

### Race Engineer
- **Strategy planner.** The top three strategies from your recorded races, with win probability and a lap-time chart. It counts the time lost on cold tyres after a stop, measured from your own out-laps. Also `gt7telem-tools strategy`.
- **Live engineer.** Box calls, fuel saving, pace against the plan, replanning, a target lap time for each stint, chattiness levels and a debrief that prices off-plan stops, fuel saving and mistakes and names one thing to fix. Desktop, terminal, headless, web dashboard and Android.
- **Ask it things** with buttons, keys, a controller or push-to-talk: fuel, laps, last and best lap, position, tyre temperatures, pace, "what if I box now", "can I stretch one / two / three laps", "can I stay out" and "what should I practise".
- **Ask with your high beams.** 2 to 5 flashes, and you choose what each does. Five says you're boxing this lap, and the engineer answers with the fuel to put in. Four says new tyres are on, for when TRACE misses it.
- **Sees new tyres by itself.** A new set is the same temperature on all four, so TRACE knows they went on while you stand in the box, starts their age from zero and learns how long the change takes.
- **It learns your pit stops.** Pit loss, refuel rate, tyre change and limiter speed are timed and remembered per track (switch: LEARN MY PIT STOPS).
- **Pit box helper and push mode.** Says go when the fuel is in, warns about cold tyres, and tells you near the end when there is fuel to spare.
- **Long races.** Hourly updates and a break reminder every two hours.
- **Knows a stop when it sees one.** It notices you in the pit box in about two seconds, also after a short pit lane such as Gilles-Villeneuve, and says how much fuel to put in when you need more. When GT7 puts you back on the track, that counts as a mistake and not as a pit stop. Fuel and tyre alerts end at the flag.

### Coaching while you drive
- Corner trainer, target time and qualifying mode.
- A spoken lap delta, and a tip just before the corner that keeps costing you.
- What spins, lock-ups and going off cost you, and about how many good laps the tyres have left (an estimate from your pace).
- Places gained and lost, and what the pit stops cost you. Races that send only your grid slot need tapping in with PLACE +1 / PLACE -1.
- **Mood engineer.** When mistakes pile up, laps vary wildly or you keep restarting, it says one calm thing and holds its driving tips for two laps, then suggests a break if it carries on.

### Setup Lab
- One tuning change at a time: it finds what the car does wrong, suggests a change, then compares your laps before and after and says keep it or put it back.
- Changes are relative and made by hand, because GT7 doesn't send the car's settings.

### Garage
- A page for every car you've driven, with kilometres, best laps, your own photo and a card to share.
- **Car finder**: your quickest car at each track, and cars worth trying there.

### Reviews
- The Lap and Race Analyst open on a review in plain words: what cost you time, what went well and one thing to do next. All the graphs are still there under FULL DATA.
- Click a corner to watch it in slow motion against your best, have the review read out, or save it as a picture.
- **Real corner numbers and names.** TRACE used to count the corners it found in your lap, so its "turn 11" could be GT7's turn 13. On 94 layouts it now uses the real numbers, in the reviews, the Corners charts, the coach and the race engineer, and says "the hairpin", "Parabolica" or "Bergwerk" where a corner has a name. Esses count as separate corners. Other layouts are counted as before.
- **See the road.** The Replay map and the slow motion corner view draw the track's edges on 119 layouts, and a review tells you when you were wider at the slowest point than on your best lap.
- **Record a GT7 replay** (**MORE** on the Dashboard): play the fastest replay on a time trial board and load it as lap B to see where that driver is quicker. Replays get their own folder and never count as your laps, bests or leaderboard times.
- **REVIEW LAST LAP** on the Dashboard, a **Progress** page on the launcher, and your perfect lap.

### Paddock
A new window on the menu.
- **Track cheat sheets**: one page for each track and car, with the gear, the braking point and the slowest speed for every corner, taken from your own best lap. Save it as a PDF or a picture and print it.
- **Challenges**: save a lap as a small file and send it to a friend. They open it in TRACE and chase it with the live DELTA. Nothing is uploaded.
- **Chase a lap**: race a recorded GT7 replay or a friend's lap live. After each lap TRACE says how far off you were, or that you beat it.
- **Last week**: laps, kilometres and the bests you beat. The menu shows it in one line every Monday.
- **Hall of shame**: spins, crashes and trips to the grass, and your most cursed corner.
- **Money**: type what a race pays once, and see which of your races earns the most an hour. GT7 doesn't send credits, so TRACE only knows what you type.
- **Your own colour**: eight to pick from. Warnings stay red.

And outside the Paddock:
- **Try the demo** on the menu: two real laps played through the Dashboard or opened in the Lap Analyst, with no console. Your own laps and settings aren't touched.
- **Commentator** (**MORE** on the Dashboard): calls a replay out loud like a TV race.
- **Race poster**: a tall picture of a race, from the Race Analyst.

### Make it yours
- **One look everywhere.** Pop-ups, lists, tabs, sliders and drop-downs now match the rest of TRACE, and the windows opened from the menu lost their plain Windows scrollbars.
- **Lighter Dashboard on Windows.** The track map no longer redraws the whole line ten times a second, which made scrolling lag while GT7 was live. In our test the Dashboard went from about half a processor core to about a tenth. The map also no longer draws straight lines across the track after a restart.
- **A cleaner Dashboard.** The race engineer is one slim strip. **ASK / MORE** opens a window with every button, and a tick there puts them all back on the Dashboard.
- **ENGINEER SETUP**: standard, chill, hype and strict personalities, your own lines, a voice picker with speed and volume, a flash tester and a switch for every extra.
- **RACE SCREEN**: next stop, fuel, delta, laps left and the last call in very large type.
- **MORE** on the Dashboard: **mph and °F** (also on the charts and in what the coach says), a **shift beep** at GT7's shift light or at your own rpm for each car, a **new best lap sound** (a cheer or your own file), and a **goal for today** with a progress bar. Nothing makes a noise until you switch it on.
- **Star** a lap, open one of your last 10 **recent laps** with one click, and **delete** a lap with 30 days to change your mind. Deleting your best lap hands the best time and the reference to the next best one.
- **Drop** a lap or race file onto an analyst to open it, keep the race screen **on top** of other windows (both not on Android), and take a clean **Screenshot** without your console's address.
- The menu shows your **days in a row** and what you drove **on this day**.
- **Driver** page on the launcher with levels and 12 badges, counted from your saved laps.

### Optimised
- **Long races take about a tenth of the memory.** Holding an hour's race at 30 samples a second went from about 340 MB in 1.6.2 to 34 MB on Windows. Windows, macOS, Linux and Android. The saved files are the same.
- **Android could lose a long race.** With an hour recorded, the app could run out of memory while saving it. It now writes the file as it goes, and saves on a thread of its own, so the start of the next lap is no longer skipped while the last one is written.
- **TRACE opens faster and lighter.** The menu and the Dashboard load the chart libraries only when something needs them, and a race opened in the Race Analyst holds less than half the memory it did.
- **The source is in folders.** 80 files that sat in one place are now sorted by what they do (`windows`, `analysis`, `laps`, `web`...). Nothing changes when you use TRACE. Your own scripts keep working too: `import gt7telem.udp` still gives you the same module, now at `gt7telem.core.udp`.

### Mac and Linux
- The race engineer's **voice picker, speed and volume** now work with macOS `say` and with `spd-say` or `espeak` on Linux. They only worked on Windows before.
- Its **keys** work on macOS and Linux too, and on Linux so does a **controller** plugged into the computer.
- Still Windows only on a computer: asking by voice (`TALK`). macOS and Linux have no offline speech recogniser TRACE can use. On a Mac, controller buttons aren't read.

### Everything else
- **Timed races.** GT7 doesn't send how long a timed race is, so TRACE asks: 30 minutes, 60 minutes, or your own from 1 minute to 24 hours. Then it starts recording at the start, saves at the flag, and the race engineer plans with the same length. Very long races are recorded with fewer samples a second so all of it fits.
- **Session Summary counts fuel right** after a pit stop or a restart. It used to compare the first and the last reading, so a refuel could show less than zero.
- **Knows the track by itself, sooner.** A whole lap's shape is now enough to tell the layout and its direction, with no internet and nothing learned first. It goes on top of the list when you save a lap with no track picked. While you drive it follows the road you drive and crosses out every layout that doesn't fit, so it fills in the TRACK box by itself, usually within a fifth of a lap, and replaces last race's track when you go somewhere else.
- **The Python source download sets itself up.** `python launcher.py` lists the libraries that are missing and asks before it installs them. They go into a `packages` folder inside the download, so your own Python is not touched. `pip install -r requirements.txt` still works.
- **Backup to your own cloud.** Backup Laps lets you pick the folder (on a PC, OneDrive, Google Drive and Dropbox are found for you; on Android you pick it in the file picker), back up by itself, and put a backup back without overwriting anything. Also `gt7telem-tools backup` / `restore`. TRACE uploads nothing itself.
- **Lap Spread** chart group: median line, 10-90% speed band and the least consistent zones across 3+ laps. Timeline gains a chassis-events strip (lock-ups, wheelspin, bottoming, kerbs).
- **Fuel save advice** (percentage to burn less) on the Dashboard and web dashboard.
- **Voice personas** (`VOICE_PERSONA`) for the spoken alerts, and an **OBS overlay builder** (`/overlay/builder`) with more widgets, zoom and optional spoken coach lines.
- **Packet forwarding** (`FORWARD_TO`), **`gt7telem-serve`** headless mode, Dockerfile and compose file, and an ESP32 example in `docs/esp32-dash/`.
- **Reference lap import** (`gt7telem-tools reference`).

### Android catches up
- Everything above, plus older tools the phone never had: **track auto-detect**, **Export to MoTeC (.ld)**, the chassis-events strip, alert voices, packet forwarding, the OBS overlay builder and *Use as the reference lap*.
- Still PC only: the terminal edition, headless mode, the command line tools and the video overlay export (it needs ffmpeg). The voice picker uses each device's own voices.
- It asks for the microphone, for push-to-talk only.

### Not verified
- Recording a replay was tried once on a PS4, with one of our own laps. Someone else's replay from a leaderboard has not been tried yet. The corner numbers and road edges come from other players' surveys and were checked for order and position, not driven.
- On a real console (PS4) so far: connecting, the high beam light, AUTO LAP, saving a lap, and recognising the track. The race engineer has done a 15-lap race with one stop, a 60-minute race with two stops and a short race. The high beam light works; controller buttons and the microphone have not been tried in a real race.
- The Android code compiles and its maths, wording and race calls are checked against the PC version, and an earlier build was opened on an online test phone, but it has not been connected to a console. The Paddock, the demo, the commentator tick and the "Track changed" bar have not been seen on any phone.
- The track finder that follows the road was checked with recorded laps and races, not live. The same goes for the faster pit stop detection and spotting a reset to the track.
- Seeing new tyres was checked with the two stops of one race at Spa (racing tyres, PS4).
- Timed races: the last 48 minutes of a 60-minute race at Spa were recorded on a PS4 and played through this version, which finds the flag and both stops. Starting and ending one by itself has not been seen live.
- The new keys and voice settings on macOS have only been checked against a stand-in, not on a Mac. The Linux ones were run on Linux. The Android memory figures come from running its recorder on a PC.
- The shift beep and the cheer have not been heard with a real console, and dropping a file has been checked in code, not with a real mouse.
- The Docker image, OBS speech output, the headless service against a console and the ESP32 sketch were not run.

## [1.7.0] - never released
Finished on 2026-12-23 and folded into 2.0.0 above.

## [1.6.2] - 2026-12-13
**The new cars and tracks of GT7 update 1.73.** Data only; no code changes.
- **Cars for GT7 1.73.** Added the seven new cars with their car IDs.
- **Tracks for GT7 1.73.** Added the Autumn Ring (Autumn Ring, Mini, East, West and GP, each with its Reverse) and Nurburgring Endurance II to the track list, on PC and Android. Lengths and corner counts follow the official GT7 track list (the Mini length, 1,285 m, is from a press report). Not verified by driving them.

## [1.6.1] - 2026-12-02
- **Fix: mirrored track maps** ([#1](https://github.com/ransh2014/gt7telemtrace/issues/1)). GT7's world is right-handed with Y up, so seen from above +Z points down the screen; most maps drew it pointing up, which mirrored the track (a clockwise circuit ran anticlockwise). Fixed in the Lap Analyst and Race Analyst replays, every chart map (Maps, Braking, Heat Maps, Sectors, Lap Lines, Surface), the lap/race cards, the video overlay, the 3D replay and its GIF export, the terminal replay and the LAN web dashboard, on the PC and on Android. The live track maps were already right. **Not verified** against a real lap yet; the website's shared-lap page (`lap.html`) is not part of this repo and still needs the same check.

## [1.6.0] - 2026-11-21
**The Android app catches up with the PC tools, plus MoTeC export, video overlays, an optional local AI wording mode and shareable lap links.** Everything optional is off by default, and nothing in this release has been tested on a real PS5, a real phone, inside MoTeC i2 or with a real gameplay video (see "Not verified" below).
- **Android: the 1.2.0 tools.** The phone now has the driving coach (and the live spoken cues), setup advisor, race engineer, Driver DNA, practice plan, lap validation, dyno comparison, the 3D replay export, friends groups and the OBS overlay page (`/overlay` on the phone's web UI). They are Kotlin ports of the desktop code with the same wording (shared in `labels.py`, `strings.xml` is generated from it); the numbers are checked against output of the real Python modules (`golden4.json.gz`).
- **Fixes found while porting.** The setup advisor read a wheel-angle column that saved laps don't have and fell back to nothing; it now uses `wheel_steering_angle_l`/`_r`. Lap validation mislabelled off-track surfaces (the surface letters and the two-wheel rule); both fixed on the desktop and on Android.
- **Export to MoTeC (.ld).** Lap Analyst, the terminal edition and `gt7telem-tools motec` write a lap as a MoTeC log. Desktop only. Written from the public format description and covered by byte-level tests; **not opened in MoTeC i2**.
- **Video sync (optional).** **Export video overlay** burns the lap's HUD (speed, gear, rpm, pedals, steering, timer, delta, map) into your gameplay video with a sync point, a ±5 s fine offset and a preview frame; audio is copied untouched. It needs **ffmpeg**, which is not bundled: without it the button is greyed out with an install hint. Desktop only. Tested with a fake ffmpeg and generated frames, **not with a real video**.
- **Local AI wording (optional, off by default).** On the PC, **LOCAL AI WORDING** has a small model (Llama 3.2 1B Instruct, Q4_K_M) reword the coach's tips after a lap. The rules still decide what to say: a guard discards the AI's sentence unless every number, corner label and direction word is unchanged. It never runs while driving and there is no chat. Turning it on shows your PC's spec check and the download size first; the model and the `llama-server` runtime are fetched from pinned URLs and checked against pinned SHA-256 sums; "Remove AI model" deletes them. `pip install "gt7tracetelem[ai]"` adds the runtime for pip users. **The Microsoft Store build does not offer it**: the Store package neither downloads nor runs extra programs. **Built with Llama**, under the Llama 3.2 Community License.
- **Android: two APKs.** `gt7telem-android.apk` is **TRACE Lite**, the app as before. `gt7telem-android-ai.apk` is **TRACE AI** (a separate app, same signing key, 64-bit phones, about 0.8 GB model bundled) with the same local wording after a lap or session, a first-launch spec warning, and no switch in Lite. The AI build is built by CI only and has **not been run on a phone**.
- **Share lap link (optional, online).** **Share lap link** in Lap Analyst on the PC (Tk and terminal) and Android uploads one lap, after a confirmation, as a compact trace (at most 3,000 points) so anyone with the link can open a read-only page at `gt7trace.netlify.app/lap?id=...`. Copies the link, offers **Delete shared lap**, unlisted links, deleted after 90 days, 20 shares per account per day. The Supabase tables and functions are in `docs/supabase-shared-laps.sql`; **that file must be run by hand and has not been run**, and the new `lap.html` must be deployed before links work. Described on the Privacy page.
- **Tests and docs.** New tests for MoTeC, video sync, the local-AI guard and downloads, the two Android editions, the Android ports and the share link (including Python-versus-Kotlin payload vectors). README, the website (features, setup, privacy, files) and the support bot's docs describe all of the above.
- **Not verified:** nothing here has been run against a real PS5 or a phone; the Kotlin code, the Android AI build and the Android golden tests are compiled and run only by GitHub Actions; MoTeC files have not been opened in i2; video export has not been run with a real ffmpeg and video; the Supabase SQL has not been run.

## [1.5.3] - 2026-11-12
**Fixes the Microsoft Store build not opening.**
- **The Store version hung at startup.** At launch TRACE checks whether its own folder is writable, to decide where to keep settings. In the Store package that folder is read-only, and the check used Python's `tempfile`, which on Windows treats "access denied" as "name taken" and retries up to 10,000 random file names. The app sat at 100% CPU for many minutes before showing its window (or never did). The Store install folder (`WindowsApps`) is now recognised by its path and never probed, and the writability check makes a single attempt (`config._is_writable_dir`). The Store package was the only build affected; the zip, pip, Chocolatey, WinGet and Android builds were not. `tests/test_store_startup.py` covers both.

## [1.5.2] - 2026-11-11
**The Dashboard and the terminal now run on one recorder, completely.** 1.5.1 shared only the lap-recording rules; this finishes the job.
- **Race recording is shared.** Starting and stopping a race recording, adding each sample, the "this recording is large" warning, the hard sample limit that stops and saves, and the pause clock shift are now `race_begin`, `race_end`, `race_step` and `pause_shift` in `core/recorder.py`, called by both the Tk Dashboard and the terminal `Recorder`.
- **Auto lap is shared.** The rules for arming Record Lap while you drive in a non-race session, disarming when you leave it, and staying off after you stop one yourself are now `auto_lap_decide` (with `AutoLapState`), used by both.
- **Tests.** `tests/test_record_parity.py` now feeds the same race, limit, pause and auto-lap sequences through both the Dashboard and the Recorder and fails if the log lines, saves or states differ. The terminal's race-size warning now shows the Dashboard's fuller message.
- What is still Dashboard-only: the Tk dialogs and buttons around recording, the personal-best prompts and the save-to-disk wrappers (they call the same helpers).

## [1.5.1] - 2026-11-11
**Microsoft Store release, one recorder for both front ends, a friendlier terminal.**
- **TRACE is on the Microsoft Store.** Windows users can install it from the [Store](https://apps.microsoft.com/detail/9P0QR11CD0NF) and get automatic updates with no SmartScreen warning. The Store listing and the MSIX use the name "TRACE: Racing Telemetry & Lap Analysis" (`msix/AppxManifest.xml`), and "Build MSIX" now runs on every release tag, like the PyPI, WinGet and Chocolatey workflows, waiting for the Windows zip.
- **The Dashboard and the terminal now record laps with the same code.** The lap-recording state machine (arming on the start line, lap complete, lap-counter reset, partial laps) is now one function, `core.recorder.lap_step`, called by both the Tk Dashboard and the terminal `Recorder`, instead of two copies. `tests/test_record_parity.py` feeds one packet stream through both and fails if the log lines, state changes or saved laps differ. The race-recording and auto-lap code in the Dashboard was still its own copy in 1.5.1 (shared in 1.5.2).
- **Terminal.** The Live screen now tells you what to do while it waits (start GT7, enter the console IP or press Auto-detect, press Connect). On terminals narrower than 90 columns the Live side panel is hidden and the Lap and Race side panels and buttons shrink.
- **Docs.** README, the website setup page and the support bot's docs mention the Store install.

## [1.5.0] - 2026-11-10
**The terminal edition.**
- **Terminal UI works from the Windows `TRACE.exe`.** The exe has no console of its own, so it now attaches to the one it was started from, or opens a console window, and closes it when you quit. For the best look on Windows, run `tui` from Windows Terminal.
- **Terminal edition.** `gt7telem tui` (also `python -m gt7telem.tui`, a "Terminal UI" link on the launcher, and automatically on a machine with no display) opens TRACE in the terminal: Live telemetry with a track map, the Lap Analyst and Race Analyst chart groups, the analysis tools, Records and Settings. It is built into the same install (Textual and textual-plotext are normal dependencies). The chart code moved out of `lap_analyst.py` / `race_analyst.py` into `lap_charts.py` / `race_charts.py` (no tkinter) and a shared `core/` registry, so the windows and the terminal always show the same chart groups and tools; `tests/test_parity.py` fails the build if they ever differ. Lap and race recording, auto lap, delta, the top-lap gap, coach cues, pit calls and track detection now live in `core/recorder.py` and `core/live.py` (no tkinter); the Dashboard imports the shared pieces and the terminal Live screen runs the whole engine. Exports, notes, the community line, leaderboard submit, car weight, backup and duplicate clean-up live in `core/actions.py`, used by both front ends. The test suite now refuses all non-local network access (`tests/conftest.py`).

## [1.2.0] - 2026-11-10
**A driving coach, a setup advisor, a race engineer and more.** Ten new tools built on the corner, ghost, dyno and strategy code TRACE already had.
- Desktop WEB UI: no more `opening handshake failed ... did not receive a valid HTTP request` traceback in the console when a browser opens a spare connection to port 8080 and closes it unused (Chrome does this to load pages faster). It was harmless noise; real web UI errors are still shown.
- **Corner-by-corner coach (`coach.py`).** After every lap with a reference, the log gives up to three tips such as "Brake 14 m later at T4" or "You're lifting 0.3 s early at T7: back on the throttle 11 m sooner", ranked by time lost. On the next lap the Dashboard speaks a short cue just before each of those corners ("Turn 4. Brake later") through the existing voice (the `VOICE ALERTS` switch mutes it). The cue is also shown on the web UI.
- **Setup advisor (`setup_advisor.py`).** Reads one lap for understeer and oversteer (steering angle against yaw, per phase: entry, mid, exit), rear wheelspin, front lock-ups and bottoming-out, and suggests setup changes to try in GT7's own units, e.g. "Front ARB −2", "LSD accel −5". An A/B check compares laps before and after a change. Balance needs the steering-angle and wheelbase fields; without them it says so rather than guessing.
- **Race engineer (`engineer.py`).** Pit window from fuel and the tyre-stint pace loss, undercut and overcut calculators, a simulated finishing position, and live "Pit next lap" / "Box this lap" calls from the Dashboard (in races with a set lap count). Estimates only: GT7 sends no tyre wear and no pit-lane flag.
- **3D lap replay (`replay3d.py`).** One offline HTML file: the racing line coloured by speed, a ghost car, a scrubber and synced throttle / brake / speed traces; drag to rotate. Also exports a GIF.
- **Driver DNA (`driver_dna.py`).** Brake aggression, trail braking, smoothness, throttle modulation and precision, scored 0-100, kept as a history so you can see them change over weeks, and shared as a short code to compare with a friend.
- **Practice planner (`planner.py`).** After a session: the corners worth drilling, what each is worth, a target for each, and how this session compares with the last one on the same car and track.
- **Friends groups and weekly challenges (`groups.py`).** Private boards with sector times, the group's ideal lap and weekly challenges. There is no server: results travel as pasteable `TRC1-...` codes with a checksum (against typos, not cheating).
- **Stream overlay.** The web UI serves a transparent page at `/overlay` for an OBS Browser Source: speed, gear, pedals, delta, lap time and the coach line. Pick widgets with `?w=speed,gear,inputs,delta,lap,fuel,coach` and a corner with `?pos=bl|br|tl|tr`. Same passcode rules as the main page.
- **Lap validation (`validate.py`).** Flags teleports, shortcuts, impossible acceleration, backwards clocks, off-track stretches and wall hits as clean, suspect or invalid.
- **Dyno overlay (`dyno_compare.py`).** Two cars' (or tunes') power curves on one axis, and final-drive advice from a lap's speed trace.
- **`gt7telem-tools` command (`cli.py`).** All of the above on saved lap files: `coach`, `setup`, `ab`, `plan`, `validate`, `replay`, `dna`, `dyno-compare` and `challenge`.
- **In the windows too.** The Lap Analyst sidebar has an ANALYSIS TOOLS section (Coach A vs B, Setup advisor, Driver DNA, Practice plan, Validate lap, Compare dyno, Export 3D replay) and the Race Analyst has Coach (slowest vs best lap), Practice plan, Driver DNA and Validate laps. The Android app does not have them yet.

## [1.1.0] - 2026-11-09
**A passcode for the phone web dashboard, and much smaller downloads.**
- **WEB UI passcode (desktop and Android, identical).** With `ALLOW REMOTE (WEB UI)` on, every page, route and the live `/ws` feed now needs a code; this PC / phone itself (127.0.0.1, ::1) never does, and local-only mode is unchanged. Each time WEB UI is turned on TRACE makes a fresh 6-digit code and a separate one-time QR login token, kept in memory only (never in settings.json or a log). Other devices see a small login page in TRACE's style with a code box and a **Remember this device** tick. Codes are compared in constant time; 5 wrong tries lock that device's IP out for 60 s, doubling each time up to 10 minutes, with the same message for a wrong code and a lockout. The Dashboard shows `WEB UI CODE` in large text, a QR (`SCAN TO OPEN`) for `http://<ip>:8080/?t=<token>` and a `LOG OUT ALL DEVICES` button next to the address, hidden while WEB UI or ALLOW REMOTE is off. The QR token works once or for 5 minutes, then the QR refreshes by itself; opening it sets the login cookie and redirects to the same address without the token. Login cookies are HttpOnly, SameSite=Strict and end with the browser session; Remember this device adds a 30-day cookie, stored only as a SHA-256 hash with its date in `devices.json` next to settings.json, so a remembered phone skips the code even after it changes. Turning WEB UI off logs every device out of that session; LOG OUT ALL DEVICES also forgets remembered devices and closes open live views. Every response now sends `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and `Cache-Control: no-store`. New modules `webui_auth.py`, `webui_login.py` and `qr.py` (a small built-in QR encoder, no new dependency); on Android `WebAuth.kt` and `QrCode.kt` (no ZXing needed), checked against the desktop by unit tests and `test_android_parity.py`.
- **Smaller downloads.** `TRACE.exe` goes from 52.6 MB to 40.1 MB (the Windows zip from 52.0 MB to 39.8 MB) and the Android APK from 6.8 MB to 1.7 MB, with the features unchanged. Windows is now built from `packaging/TRACE-windows.spec`, which leaves out what TRACE never uses (checked against the code): other GUI toolkits and matplotlib backends, test suites and dev tools, numpy/pandas extras, SQLite, named-timezone data, Pillow's AVIF/WebP/colour-management codecs, unused pycryptodome parts, matplotlib's sample data, PDF/PS and maths fonts, and Tcl/Tk time-zone, translation and demo files. It also strips docstrings (`optimize=2`; the test suite passes under `python -OO`). Still a single `TRACE.exe` at the top of the zip (the MSIX build packs it as-is), every TRACE font is kept, and no exe packer is used (`upx=False`). Android release builds now use R8 and resource shrinking (`app/proguard-rules.pro`; the workflow also keeps the R8 mapping file for crash traces), and the launcher icons are lossless WebP (`msix/make_assets.py` reads the WebP and makes identical Store tiles). Still one universal APK with the same signing.
- Desktop: a Microsoft Store (MSIX) install is now detected (`updates.is_store_install()`). There the Launcher never contacts GitHub, shows just the version in green (no update text or release link) and hides the `Ignore update checks` / `CHECK FOR UPDATES` boxes, because the Store handles updates. Direct `.exe`, PyPI and Android behave as before.
- Android: the **Dyno & Tune** Lap Analyst tab is now in the app too (power and torque curve, per-gear thrust and shift points, gearbox table, tuning hints, Lap B overlay, per-car weight prompt), so the app has all 20 lap chart groups like the desktop.

## [1.0.4] - 2026-11-09
**Android now matches the desktop app word for word.**
- **One source of wording.** New `labels.py` holds every shared label; the desktop windows use it and the Android `strings.xml` is generated from it (`tools/gen_android_strings.py`). `tests/test_android_parity.py` fails the build if a desktop label is missing or different on Android, if the chart tabs differ, or if old wording comes back.
- **Headers.** Live Dashboard, Lap Analyst and Race Analyst on Android show the red `GT7 TRACE` over the teal tool title with a `← Menu` button, like the desktop; the recent-apps title follows `TRACE <version> - <Tool>`.
- **Launcher.** Both launchers show the version (`v1.0.3`) with `current` (green) or `update available: vX` (blue, opens the release page), and an `Ignore update checks` box that shares the existing CHECK FOR UPDATES setting. Checks run once in the background, compare versions numerically and skip drafts and pre-releases. The Android launcher's Race Analyst text, footer note and links now match the desktop.
- **Live Dashboard (Android).** Preferences in desktop order, new AUTO LAP, `WEB UI :8080` with `ALLOW REMOTE (WEB UI)` (serves the same page as the desktop over your Wi-Fi, off by default) and `ALLOW REMOTE (METRICS)`.
- **Analysts (Android).** Sidebar and export wording as on the desktop, Replay controls (`Play`, `Speed:`, readouts, Export CSV), `Export Chart HTML`, `Find Duplicate Laps` and the Dyno & Tune chart group with a weight prompt.
- New files: `labels.py`, `updates.py`.

## [1.0.3] - 2026-11-08
**A small design follow-up to 1.0.2. No new features.**
- **Matching window titles.** The Live Dashboard, Lap Analyst and Race Analyst headers show `GT7 TRACE` with the tool name stacked under it in the top-left corner (the Menu button moved to the right). The analysts' tab pages no longer show a pale default border.

## [1.0.2] - 2026-11-08
**More design and housekeeping. No new features** -- TRACE does exactly what it did in 1.0.1; this release finishes the website look and tidies up.
- **Light theme matches the website.** The Launcher, Lap Analyst, Race Analyst and Records windows (and the Android app) now use the website's light palette in light mode instead of the old blue-grey one. Design only; nothing else changed.
- **Shareable PNG cards match the website too.** The lap card and race card (desktop and Android) use the website's palette and JetBrains Mono instead of the old neon colours and a generic monospace font.
- **Font licences.** The bundled fonts now ship with their SIL Open Font License text and copyright lines (`gt7telem/fonts/OFL.txt`), and the README credits them.
- **Housekeeping.** The README's dashboard screenshot shows the current design; the Files page lists every file (46 in the source zip) and a new test keeps it in sync; an unused window-centering helper was removed.
- **Small touches.** Hover tooltips on the Live Dashboard's header controls (what each switch does, including the two `ALLOW REMOTE` boxes). On the website: a scroll progress bar and keyboard shortcuts (press `?`).
- **Release notes.** The GitHub release text is now copied from this changelog by the release workflow (`tools/release_notes.py`), so the release page and this file can't disagree.

## [1.0.1] - 2026-11-08
**A full design overhaul. No new features were added** -- everything TRACE does is unchanged; it just looks and feels like the website now.
- **Same look as the website.** The desktop windows (Launcher, Live Dashboard, Lap Analyst, Race Analyst, Records and the notification toasts) and the Android app use the website's exact palette -- obsidian surfaces, the signature red, petrol teal, racing green and gold -- in place of the old navy/neon colours. New module `theme.py` holds the shared colours and fonts. The light theme is unchanged.
- **Same fonts as the website.** Anton (big speed/gear numerals), Sora (titles), Manrope (launcher text) and JetBrains Mono (data and labels) are bundled with the app (all SIL Open Font License) and loaded for TRACE only on Windows, macOS and Linux -- nothing is installed system-wide. Android gets them too. If a font can't load, TRACE falls back to the system font and works as before.
- **Fits any screen.** Windows now size themselves to the screen (a 1280x920 dashboard no longer hangs off a scaled laptop display), the header rows wrap instead of clipping, and TRACE draws at the screen's real resolution on Windows -- crisp at 125%/150%/175% scaling instead of blurry.
- **Dark everywhere.** Progress bars, tables, scrollbars, drop-downs, the log box and panel borders are dark and match the theme instead of showing up white.
- **Clearer labels.** The two `ALLOW REMOTE` switches are now `ALLOW REMOTE (WEB UI)` and `ALLOW REMOTE (METRICS)`.
- **Back to the menu.** A new `Menu` button in the Dashboard and both Analysts returns to the Launcher so you can pick another tool without restarting. (Navigation only -- the same tools, same data.)

## [1.0.0] - 2026-11-07
- **LAN web dashboard.** New **`WEB UI :8080`** switch in the Live Dashboard console row (off by default) serves a live, read-only dashboard to any phone, tablet or PC on your Wi-Fi/LAN. Five pages (HUD, Inputs & G, Tyres & Fuel, Timing, Full) with speedo, tacho and shift lights, gear, throttle/brake/steering trace, G-force circle, tyre temp and slip, fuel and strategy estimates, lap timing, delta, `VS TOP` and a live track map. Telemetry is pushed over a WebSocket on the same port; km/h or mph, dark or light theme, fullscreen and keep-screen-awake, with auto-reconnect. It uses the same look and fonts as the website, and everything is built into TRACE, so it works with no internet. It listens on this PC only until you tick **`ALLOW REMOTE`** next to it; there is no password, so only do that on a network you trust. Nothing is sent to the internet. New module `webui_server.py` (plus `webui_page.py` and `webui_fonts.py`); new dependency `websockets`.

## [0.9.3] - 2026-10-18
- **Keep awake.** New **KEEP AWAKE** checkbox in the Live Dashboard header (on by default). The PC no longer idle-sleeps or hibernates the whole time the Dashboard is open, even before the console connects, and goes back to normal the moment you close it. It now works on Linux too (through `systemd-inhibit`), as well as Windows and macOS. Untick it to keep the old behaviour of staying awake only while telemetry is flowing.
- **Android: keep awake.** The same KEEP AWAKE switch is in the phone Dashboard's preferences. The screen stays on and a CPU wake lock is held while TRACE is open, so a recording isn't cut short when the phone dozes. Both are released when you close the app or switch it off.
- **Android: low-battery alert.** Matches the desktop Dashboard: if the battery drops below 20% while a lap or race is recording and the phone isn't charging, a red "plug in your charger" bar appears with a notification, and a loud siren repeats until you charge or tap OK. At 10% it asks again once.

## [0.9.2] - 2026-10-18
Bug-fix release.

- Launcher: if a tool failed to start, the error box was followed by a crash instead of returning to the menu.
- Race Analyst: the refuel markers on the Race tab were missed at recording rates of 20 Hz and up. The Race Analyst also keeps a chart once drawn instead of rebuilding it on every tab switch.
- Lap Analyst and Race Analyst: the Ratings steering score no longer changes with the recording rate. Downloading a leaderboard ghost now refreshes the Theoretical tab.
- Linux: the Lap and Race Analyst side panels and chart tab row now scroll with the mouse wheel.
- Console connection: switching to a hostname that doesn't resolve no longer drops the new console's packets.
- Track auto-detect: a lap save at the same moment as a match could rarely crash it.
- Backup Laps: a symlink pointing outside the laps folder no longer makes the whole backup fail.
- Dependencies: pandas 3 and pycryptodome 4 are now allowed (tested).

## [0.9.1] - 2026-10-18
- Lap Analyst, Dyno & Tune tab: new **Set weight** button to enter or change the car's weight any time, so skipping the first-time prompt no longer leaves you on hp/tonne until you restart.

## [0.9.0] - 2026-10-17
- Lap Analyst and Race Analyst: the chart area now scrolls both ways (scrollbars, mouse wheel, Shift+wheel for sideways) when a chart is bigger than the window, instead of being cut off, and the row of chart tabs scrolls sideways instead of squeezing its labels away. Charts keep a readable minimum size and still stretch to fill a big window.
- **Lap Analyst: Dyno & Tune tab.** Rebuilds the engine's power and torque curve from a single lap, plus every gear's ratio, km/h per 1000 rpm, true top speed and the best shift rpm for each gear (against the shifts you actually made). Enter the car's weight once (remembered per car) for real hp and Nm; without it the tab shows hp/tonne. It also reads the lap for tuning hints (entry/mid/exit understeer or oversteer, wheelspin, brake lock-ups, gearing too long or short, unused gears, tyre heat balance) with the direction to try on the tuning sheet, and Lap B overlays a before/after curve. New module `dyno.py`; lap files now also store the tyre radius so the final drive can be shown.

## [0.8.4] - 2026-10-16
- Leaderboard: fixed the Top-10, ghost-lap download and community line showing nothing. The car/track filter was sent double-quoted, which PostgREST doesn't unquote for equality, so it matched no rows. Also fixed on the website's leaderboard page.

## [0.8.3] - 2026-10-16
- Lap Analyst: the lap picker no longer lists race recordings as laps.
- Leaderboard: removed the server-side "beats the record by more than 20%" hold. Only physically-impossible times (rejected) and suspiciously fast first times for a car and track (held for review) are checked now.
- Lap Analyst and Race Analyst: the left side panel now scrolls (scrollbar or mouse wheel) when the window is too short to show it all.

## [0.8.2] - 2026-10-16
Track auto-detect now works in races.

- Track auto-detect (Live Dashboard) now recognises the track during a race too. A race starts on the grid, so TRACE reads the start point at the first start-line crossings (when the lap counter ticks up) instead, and shows the "Looks like X - use it?" bar about one lap in. The save-time "no track" dropdown now also uses those crossings and the measured lap length for a race.

## [0.8.1] - 2026-10-15
Bug-fix release: steadier recordings, the Incidents feature removed, and simpler share cards. Also the first release of TRACE for Android.

New
- **TRACE for Android.** A standalone Kotlin + Jetpack Compose port of the Live Dashboard, Lap Analyst and Race Analyst (same features, layout, colours and fonts, tweaked for a phone). The phone receives the PS5's telemetry itself, so no PC is needed. Includes lap and race recording, all chart groups with chart-to-HTML export, replay with Save Boundary, Lap and Race cards (PNG), the Community Leaderboard, Records, Backup All Laps, spoken alerts, notifications, the top-lap ghost gap, the optional metrics endpoint and the update check. Sideloaded from the release as `gt7telem-android.apk` (built by the new `build-android.yml` workflow, signed with TRACE's own release key). The usage ping reports its OS as `android` (the `app_events` table now accepts it).
- Windows: the SignPath Foundation application was not approved yet (needs more public adoption); the README's Code signing section now says so and explains the SmartScreen prompt.

Fixed and changed
- Keeps the PC awake while telemetry is arriving (Windows/macOS) so idle sleep/hibernate can't cut a race short; new `keepawake.py` (on macOS `caffeinate` is tied to the TRACE process, so a crash can't leave the Mac awake).
- The Dashboard log now warns when packets stop mid-lap or mid-race (the recording will be incomplete).
- Live lap timer no longer ticks in menus, the garage, loading screens, while paused or after a race's final lap.
- Removed the Dashboard's Incidents button and window, and the Incidents column in Session Summary. The background incident and fuel-mixture detection is removed (`get_incidents()` no longer exists).
- Simplified the lap and race cards so they only show values read straight from the recording. Lap card: car (full name), track as typed, date, lap time (or INCOMPLETE), top speed, fuel used in the gauge's own unit, the speed trace and the speed-coloured map (none for ghosts). Race card: car, track, date, best lap to 0.01 s, laps, top speed, every lap time at its real height with the best highlighted, and the best-lap map. Removed from the cards: sector times, average speed, full-throttle share, max lateral G, tyre temperature, driving style, the full-tank estimate, race time, average lap, consistency, race fuel used and the pit-stop panel (the Analysts' own charts and tabs are unchanged). Removed the card-only helpers `race_analyst.pit_stop_laps()` and `lap_fuel_burn()`.
- GT7 1.72 (Spec IV Part 1, 15 Oct) adds SUGO International Racing Course and six cars: Citroën 2 CV 6 Charleston '86, Ferrari F355 Berlinetta '94, Honda Civic Si Group A version '87, Honda Step WGN Spada Premium Line '23, MAZDA RX-VISION GT3 EVO '26 and Xiaomi VGT. The six cars are in `car_ids.csv` with their IDs; SUGO has no published course ID yet, so it is a row in `course_ids.csv` with ID -1 (length, straight, elevation and corner count from the in-game info; altitude 244 m is an estimate) until ddm999's gt7info lists it, and its layout can also be typed into the TRACK box.
- Fixed: a car ID missing from `car_ids.csv` no longer leaves the previous car's name in the Dashboard's CAR box (and on the saved lap/race, cards and Analysts); it now shows and saves "Unknown car (ID N)". A known ID still shows its name, and a name you type for the current car is kept.
- Releases now also carry `gt7telem-source.zip`, built by CI on every tag (new `build-source.yml`, which runs `tools/build_source_zip.py`). The website's download buttons now link straight to the latest GitHub release (Windows, macOS, Linux, Source and Android) instead of hosting copies of the files, so a release can no longer leave the site behind.
- Recording now samples straight from the incoming telemetry packets (on the UDP receive thread) instead of from a Tk timer, so the 60 Hz REC RATE really records about 60 samples a second. On Windows it used to come out at roughly 35-48 Hz, and lower when the UI was busy. 10, 20 and 30 Hz keep their rate, and each sample's `t` is now the packet's own arrival time.
- New optional **AUTO LAP** checkbox in the Dashboard header (off by default, remembered). In time trial, practice and free run it arms Record Lap by itself once you are driving, then saves every lap with no button press; leaving the session discards the unfinished lap. Stopping it by hand keeps it off until you leave the session. Races already auto-start.
- Low-battery warning: while a lap or race is armed/recording on a laptop that is on battery below 20%, a red bar asks you to plug in and the Dashboard beeps; if it is ignored for 30 s a loud siren repeats until you charge or press OK (and again at 10%).
- No-track warnings: starting a recording with no track selected now warns you, and saving one with no track asks "are you sure?" with a dropdown to pick the track you drove on (or save as unknown).
- **Track auto-detect.** GT7 sends no track ID, so TRACE now recognises a track from where a lap starts and which way you leave the line (new `trackdetect.py`). With no track set, a blue bar a few seconds into a lap says "Looks like X - use it as the track?" (Use it / Not this; it never fills the box on its own). Layouts it has not seen yet are shortlisted by lap length from `course_ids.csv`, and the save-time "no track" dropdown lists the best guesses first. After each confirmed, complete lap on a known layout TRACE remembers its start point locally (`track_fingerprints.json`, up to 8 per layout). With SHARE USAGE DATA on, that start point, heading and lap length (no player data) is also shared to a community table so everyone's detection improves; the table is read on launch either way and cached for offline.
- Junk and duplicate laps: now and then a snippet or a second copy of a lap can end up saved (a restarted lap, a parked car, a double save). The Dashboard now refuses laps/races that are too short, never moved, or identical to the lap it just saved, and logs why. Lap Analyst has a new "Find Duplicate Laps" button that moves extra copies into a _duplicates folder (nothing is deleted; reference and personal-best files are never touched).

## [0.8.0] - 2026-10-05
Nine new features across the Dashboard, Lap Analyst, Race Analyst and Launcher.

New
- **Notifications switch.** A `NOTIFICATIONS` checkbox in the same Preferences row turns the new-PB and race-end pop-ups and sounds
  on or off. `NOTIFY_ENABLED` already existed but could only be changed by editing `settings.json`.
- **Update-check switch.** A `CHECK FOR UPDATES` checkbox in the Live Dashboard header, right beside `SHARE USAGE DATA`, turns the
  Launcher's startup update check on or off and saves it to `settings.json` (the setting already existed; it just had no control).
  The header's switches now live on their own Preferences row so the console / track / car row can't be squeezed.
- **Lap card upgrade and new Race card.** Both are 1200x630 PNGs drawn by one shared renderer (new `share_card.py`) with the same
  four blocks: headline stats, a chart (lap card: speed trace cut into sectors with their times; race card: every lap time with the
  best highlighted), a speed-coloured track map, and pit stops + fuel (lap card: fuel used and the fuel curve; race card: stop laps
  and fuel burned per lap). Race Analyst gets an **Export Race Card (PNG)** button.
- **Race Analyst: Corners tab.** Scores every lap of a race corner by corner (a lap x corner heat-map plus the average per corner),
  reusing `corners.py`. A **Corner baseline** button switches between the best lap of the race and your saved PB lap file for that
  car and track (`reference_<car>.json`).
- **Spoken alerts.** Fuel-low and tyre hot/cold alerts on the Dashboard are read out through the OS voice (Windows SAPI via
  PowerShell, macOS `say`, Linux `spd-say` / `espeak-ng` / `espeak`), falling back to the existing alert sound if none is installed.
  A `VOICE ALERTS` checkbox mutes it. The voice runs as a separate process started from a background thread, so the display never
  waits for it. New module `voice.py`.
- **Race Analyst: Consistency tab.** Lap-time spread, trend, a 0-100 consistency score, and the most and least consistent corners
  over a race. Pit laps and spins (more than 7 % off your best) are left out of the numbers. New module `consistency.py`.
- **Records table.** A *Records* link in the Launcher footer opens your best lap for every car and track, built from your saved
  laps. Only the summary at the start of each lap file is read, so a large laps folder opens quickly. New module `records.py`.
- **Lap Analyst: Theoretical tab.** Stitches the fastest micro-sector from each of your laps on a car and track into the lap you could
  drive, and shows which zones hold your best real lap back. New module `theoretical.py`.
- **Time-loss summary.** After each lap the Dashboard log names the three corners that cost the most time against your reference lap;
  the Lap Analyst Corners tab shows the same line.
- **Live gap to the leaderboard's top lap.** The Dashboard fetches the fastest public lap for the current car and track once per car
  and track per run (a single read-only request) and shows the live gap as `VS TOP`. Skipped silently when offline or when nobody has
  set a lap. A `TOP-LAP GHOST` checkbox turns the request off. New module `ghost.py`, plus `leaderboard.get_top_lap_ghost()`.

Changed
- Lap Analyst now has 19 chart groups (added Theoretical) and Race Analyst 17 (added Corners and Consistency); README, the source
  README and the site are updated to match.
- New settings in `settings.json`: `VOICE_ENABLED` and `GHOST_ENABLED` (both default on). `UPDATE_CHECK_ENABLED` and `NOTIFY_ENABLED` are unchanged but now have in-app checkboxes.
- Privacy page: documents the Dashboard's one-off top-lap request, that the update check is now switched off in the app, that a signed-in
  lap submission carries your anonymous account ID, and that an expired login is renewed with your stored refresh token during a submission.
- Docs: the README and the privacy page now cover the optional Prometheus metrics export and the `ALLOW REMOTE` switch (local-only by default; `ALLOW REMOTE` makes it readable by anyone on your LAN, with no password).
- Docs: spoken alerts need `speech-dispatcher` or `espeak-ng` on Linux (Windows and macOS are built in); noted in the READMEs and the setup FAQ.

Tests
- Around 90 new tests covering each feature's logic (consistency maths, corner baselines, card specs and PNG output, voice commands
  and the alert announcer, records scanning, theoretical-best stitching, the ghost clock and its fetch rules). A test that opened a
  real Tk window through pyplot now runs on the Agg backend, which removed an intermittent failure.

## [0.7.1] - 2026-10-04
Bug-fix release. No new features.

Fixed
- **Settings & account:** `settings.json` is written atomically and never overwritten when it can't be read or
  decrypted (a locked file or a bad key no longer wipes your saved account). Corrupt files are kept as
  `settings.json.bad`. Types are validated on load. The encryption key is created race-safely and never silently
  replaced. A refresh-token network blip no longer signs you out. "Account created" is only shown when it was saved.
- **Live Dashboard:** recording runs at the selected rate (timer drift on Windows capped 60 Hz at ~32 Hz); lap/race
  saves happen off the UI thread as compact JSON; a lap-counter reset (restart) re-arms recording instead of merging
  laps; short laps are no longer glued onto the next one; PB and reference laps only come from GT7-timed laps;
  closing the window always completes; worker/UDP threads no longer touch Tk directly; a failed race save is no longer
  reported as saved; stale alerts clear when the connection drops; long sessions no longer keep every lap in memory.
- **Lap Analyst:** sectors and deltas align by track position; bad or partial lap files are handled instead of
  crashing; leaderboard submit/refresh is thread-safe and can't double-submit; replay car arrow points the right
  way and holds heading at standstill; backups run off the UI thread; CSV/HTML exports are atomic with proper errors.
- **Race Analyst:** pit stops are found from 60 Hz refuel ramps; fuel used is the sum of drops; brake-zone, lap
  split and CSV export code vectorised; dt no longer assumes 10 Hz; replay colourbar leak and slider feedback fixed.
- **Network & platform:** UDP receive/heartbeat hardening (stale connection state, duplicate event handlers, log
  flooding, Windows firewall error text, QuickEdit freeze); Prometheus exporter imported lazily and can't take the
  app down; toast notifications no longer create a second Tk root; Scoop installs use the per-user settings folder;
  update check compares versions numerically and keeps its banner across screens.
- **Data files & CI:** car/track CSVs tolerate a BOM and are written atomically; GitHub workflows no longer
  interpolate untrusted input into scripts, pin PyInstaller <7, check the tag matches the version, and run tests
  under a virtual display. Docs now say 18 chart groups (with a test that keeps them in sync).

## [0.7.0] - 2026-10-03
Per-corner analysis in the Lap Analyst.

New
- **Lap Analyst: Corners tab.** Finds each corner on the loaded lap and, with Compare on and your PB loaded as lap B, scores it
  against the same corner on the PB: brake point, minimum speed, throttle-on point and time gained or lost. A one-line
  session label (e.g. late braker, smooth) sits on top. New module `corners.py`; 7 new tests.

## [0.6.0] - 2026-10-03
Live fuel & tyre strategy, shareable lap cards, and cross-platform polish.

New
- **Live Dashboard: STRATEGY (est.) panel.** Fuel per lap is the median of your last clean laps (a refuel or
  restart never skews it), with laps of fuel left, a finish check (spare laps, or how far short) and a suggested
  pit-by lap. The tyre readout shows stint age, pace lost against your best stint lap, the per-lap trend, a
  Fresh / Good / Fading / Worn state and last-lap tyre temperatures. GT7 doesn't send tyre wear, so the tyre
  figures are estimates and say so. A refuel starts a new stint; `[ NEW TYRES ]` does it by hand.
- **Lap Analyst: Export Lap Card (PNG).** One click turns the loaded lap into a 1200x630 image: car, track, lap
  time, thirds, headline stats, a speed-coloured track map (when the lap has GPS data) and the speed / pedal traces.
- **Race Analyst:** the stats table now includes Fuel / Lap and Laps / Tank for a recorded race.

Fixes
- macOS: buttons now show TRACE's colours. Apple's native Tk ignores a button's background, which left light
  text on white buttons; buttons are now drawn as labels there (no change on Windows or Linux).
- The alert sound (new personal best, race end) now plays on macOS (`afplay`) and Linux (freedesktop / ALSA
  players, then the Tk bell). It was Windows-only before; elsewhere it printed a terminal bell that a packaged
  app can't play.

## [0.5.3] - 2026-10-02
Maintenance release.

Improvements
- The Windows, Linux and macOS downloads now include a `README.txt` (how to run, connecting to
  GT7, where data is saved, platform-specific notes) and the `LICENSE`, instead of just the bare binary.
- The README has a new "Option 4 - package managers" install section (winget, Scoop, Chocolatey, Homebrew).

Fixes
- Docs and the website said Lap Analyst has 16 chart groups; it has 17 (Style was added in 0.5.0).
  The README list, setup page, home page and Chocolatey description now agree.
- Setup page no longer says winget lags several versions behind.
- Release housekeeping: stale comments in the winget workflow updated, the Linux release signature
  is regenerated by CI as usual.

## [0.5.2] - 2026-10-01
Cross-platform polish.

Fixes
- Dashboard left-panel mouse-wheel scrolling now works on macOS and with touchpads / smooth-scroll
  mice on Windows (it assumed Windows' 120-per-notch wheel delta, which truncated to zero elsewhere).
- The UI's monospace font is now chosen per OS (Consolas on Windows, Menlo on macOS, the system
  monospace font on Linux) instead of hardcoding Consolas, so number columns line up on every platform.
- The Linux binary is now built on a pinned Ubuntu 22.04 runner (glibc 2.35+), so future releases keep
  running on older distros instead of tracking whatever `ubuntu-latest` becomes.

## [0.5.1] - 2026-10-01
Linux compatibility fix.

Fixes
- Fixed Create Account / leaderboard / update-check failing with "Couldn't reach the server"
  on Linux distros other than Ubuntu (e.g. Fedora). The standalone Linux binary looked for
  CA certificates only at Ubuntu's path, so every HTTPS call failed certificate verification.
  TRACE now finds the system CA bundle or cert directory at startup (Fedora/RHEL, Debian/Ubuntu,
  Arch, openSUSE, NixOS, Alpine, BSD, Termux), and the Linux build bundles certifi as a last resort.
  Certificate verification stays on.

Improvements
- The onboarding screen now says why sign-up failed (missing certificates / server error /
  connection) instead of a generic message.

## [0.5.0] - 2026-09-27
New features.

Lap Analyst
- New "Style" chart tab: driving-style classification (Smooth / Balanced /
  Aggressive, from steering/throttle/brake rate-of-change) and cornering
  balance (understeer- vs oversteer-leaning, from front vs rear tyre slip
  while cornering), with an A/B comparison and a corner-by-corner scatter
  of balance across the lap.
- 3+ lap overlay: a new OVERLAY sidebar section lets you add any number of
  extra saved laps on top of A/B; they're overlaid as dotted lines (speed/
  throttle/brake/steering) on the Inputs tab, each in its own color.
- Search/filter lap picker: Lap A/B/overlay "Browse" now opens a searchable
  list (filter by car, track, or date) built from your saved laps' own
  metadata, instead of a bare native file dialog.
- "Backup All Laps" button (sidebar EXPORT section) zips your whole laps
  folder to `~/TRACE/backups/`.
- (Correction: Lap Notes/journal already existed as of 0.4.x -- no changes
  needed there.)

App-wide
- Desktop notifications (with a sound where supported) on a new personal
  best and when a race recording ends automatically.
- Dark/light theme toggle (Launcher footer, applies on next tool launch;
  Lap Analyst and Race Analyst also honor it).
- In-app update checker: Launcher silently checks GitHub releases on
  startup and shows a small banner when a newer version is available.
- Local lap backup/export: `config.backup_laps()` + a "Backup Laps" link in
  the Launcher footer, zips the laps folder to `~/TRACE/backups/`.

## [0.4.2] - 2026-09-25
Full audit pass -- every module re-read and all three apps driven headless on
synthetic GT7 telemetry; each fix below was reproduced before fixing.

Telemetry
- Live Dashboard now goes OFFLINE ~2 s after GT7 stops sending (game closed,
  console asleep) and back to LIVE on its own. `is_connected()` used to stay
  True forever after the first packet, so the recorders kept appending the
  last frozen frame ~10 times a second.
- Race auto-recording only starts in real race sessions. In time trial /
  practice (total laps 0) two seconds above 80 km/h started a "race" that
  never ended -- recording the whole session and blocking detection of the
  next real race. Quitting or restarting mid-race (a loading screen while a
  race is active) now ends the race too.
- Real steering (packets B/C) now switches on at the first ordinary corner;
  the check that learns its direction was too strict for fast, gentle bends.
- Position: GT7 only sends the starting-grid slot (-1 once the race starts),
  never a live race position. Dashboard shows it as GRID and blanks it once
  racing; Race Analyst shows "Grid Pos" instead of a flat "Position Over
  Race" chart; the session summary shows the grid slot instead of a
  meaningless start->end pair. `grid_position` / `grid_cars` added to the
  parsed packet.

Live Dashboard
- CURRENT lap timer works (it never updated).
- Live DELTA compares against your best lap in the same car on that track
  (`reference_<car>.json`), not whatever car last set the track's
  reference_lap.json.
- Suspension shown in mm (GT7 sends metres -- it read 0.1 under an "mm"
  label); oil pressure labelled bar, not kPa; fuel shown as the percentage
  GT7 actually sends; oil/water temperatures marked as the fixed values GT7
  sends.
- PIT label removed -- GT7 has no pit flag, so it could never light up
  (Race Analyst works pit stops out from refuelling).
- Mouse wheel scrolls only the panel under the pointer; the mini track map
  keeps the circuit's real proportions; header/labels say TRACE / CONSOLE IP.

Lap / Race Analyst
- Race Analyst no longer counts a partial final lap as the best lap or in
  the average ("Laps: 3 (+1 partial)").
- Lap Analyst HTML export declares UTF-8 (the title's dash garbled).
- Extended tab surface legend spelled out (5 = Snow, not "s").
- Lap Notes are saved into the lap file ("Save Notes") and reloaded with it.
- A leaderboard session the server no longer accepts now asks you to create
  a new account instead of failing with "server error" forever; a network
  blip still keeps your session. PSN names are trimmed to 32 characters.

Accounts / leaderboard (server side)
- Log Out now warns that an anonymous account can't be signed back into;
  "Sign In / Create Account" renamed to "Create Free Account" (there is no
  sign-in). The "known Supabase issue" message was wrong -- it now just
  says the display name didn't save.

Release / packaging
- Tag builds and the PyPI publish now run the test suite first and stop if
  it fails.
- Chocolatey marks TRACE.exe as a GUI app (no console window); package
  description updated.
- Website leaderboard reads the live car/track lists, so new GT7 cars show
  up without editing the page.

## [0.4.1] - 2026-09-24

GT7 update 1.71 (20 Aug 2026) overhauled the physics (tyre model, steering
geometry, dampers, torque delivery, aero, TCS/ABS) and Polyphony reset every
official leaderboard. Lap times either side of it aren't comparable, so
TRACE now treats them as separate "physics eras" (`leaderboard.PHYSICS_ERA`).

- Leaderboard: Top-10 (app and website) and ghost downloads only show laps
  submitted since 1.71; laps recorded before it can't be submitted. The
  Supabase consensus line and the anti-cheat "current record" check use the
  same cut-off (applied server-side).
- Leaderboard anti-cheat: the validation trigger only ran on INSERT, but RLS
  let a player UPDATE their own lap -- so a submitted time could be edited
  down afterwards with no checks. It now runs on UPDATE too and only
  `psn_name` may change; `created_at` is set by the server. Also: the
  consensus RPC caps `p_n` at 50 and pins its search_path, and the
  `handle_new_user` trigger function is no longer callable over the API.
- Live Dashboard: a pre-1.71 reference lap no longer drives the DELTA readout
  and is replaced by the first lap driven on the new physics; pre-1.71
  personal bests no longer block a new PB. Lap, race and PB files now carry
  a `physics_era` tag. Lap/Race Analyst labels older recordings `[pre-1.71]`.
- Steering: packets B and C carry the real steering angle, and it's now used
  instead of the heading-rate estimate (Packet A still falls back to the
  estimate). Normalised to -1..1 per car and sign-matched to the old trace;
  each sample records `steering_source`.
- Packet ~/C: filtered (post-TCS/ABS) throttle and brake are now read
  (`throttle_filtered`, `brake_filtered`) and recorded.
- Surface type `s` is snow, not gravel (Dashboard label + comments).
- Live Dashboard: pausing the game no longer counts toward sample `t`, the
  elapsed-time lap fallback, the live delta or `race_duration_s`.
- Live Dashboard: live delta lookup is a binary search instead of a scan of
  every reference sample on each 10 Hz redraw.
- Race Analyst: pit stops are detected from refuelling (GT7 has no pit
  flag, so the count and pit charts were always empty). Lap splits exclude
  the lap-0 grid roll and no longer drop one sample interval per lap.
- `gt7telem-add-car` / `gt7telem-add-track` save to `car_ids_local.csv` /
  `course_ids_local.csv` in the settings folder instead of the installed
  package (not writable under Chocolatey, wiped on upgrade). Useful for the
  Spec IV cars and Sportsland SUGO before a DB refresh ships.
- Website leaderboard: escapes `&`/`"`/`>` in names, not just `<`.

## [0.4.0] - 2026-09-15
- Race Analyst: CSV export button on the Replay tab (distance_m, speed_kmh,
  throttle, brake, rpm, gear, steering), mirroring the one Lap Analyst has
  had since 0.3.x. The sidebar's full-dataframe A/B CSV export was already
  there; this adds the quick single-race export next to Play/Speed/Synced.
- Live Dashboard: personal-best tracking per track+car combo. Each combo's
  fastest complete lap is kept in `personal_bests.json` alongside that
  track's `reference_lap.json` (which stays per-track only, for the live
  delta readout). Beating it marks the lap history row with a gold
  "🏆" badge that stays put for the rest of the session.
- Live Dashboard: closing the window now shows a quick session recap
  (laps completed, best lap, average lap, fuel used) right before it
  actually closes -- after the existing still-recording save prompt (if
  any) is resolved, and skipped entirely if nothing was recorded this
  session.

## [0.3.9] - 2026-09-12
- Live Dashboard: Auto-Detect stopped reconnecting when the console it found
  was already the IP in the box -- a regression from 0.3.8's IP-box fix
  below, caught in a follow-up re-review of that release. Auto-Detect is a
  manual action, so it now always (re)connects, the same as pressing Enter.

## [0.3.8] - 2026-09-12
Final audit pass -- every module read end to end; the race-event and
Salsa20 bugs were reproduced before fixing and are now pinned by tests.

- Race detection: after the chequered flag, a car still above 80 km/h on the
  cool-down lap re-triggered race start + race end every 2 s until the
  results screen, so the Dashboard started and saved a near-empty race each
  time. Neither start condition can fire once `lap_number > total_laps`.
- Live delta: `track_position` now restarts in udp.py whenever GT7's lap
  counter changes. It used to reset only from Record Lap, so without a lap
  recording running the DELTA readout was wrong from lap 2 onward. Race
  recordings' `track_position` now restarts per lap too.
- Leaderboard: incomplete laps (stopped mid-lap, or saved on close) can no
  longer be submitted -- their time only covered part of a lap. New
  `leaderboard.lap_submission_error()`.
- Recording: a failed save (disk full, folder not writable) no longer loses
  the recording or silently stops recording for the rest of the session.
  Saves are logged, written via a temp file, and fall back to
  `~/TRACE/unsaved/`; if even that fails the lap/race stays in memory for
  Export Session. Closing with a recording that couldn't be saved now asks
  before discarding it. The display and recording timers always reschedule
  after an error.
- Standalone builds: settings and laps stay next to the executable only in a
  folder the user owns. Chocolatey/WinGet installs, the macOS `.app`, and
  read-only folders now use `~/.gt7telem` and `~/TRACE/laps` like pip
  installs -- under Chocolatey, settings silently never saved and lap saves
  failed, and a package upgrade replaces that folder. Existing portable
  installs (settings.json already beside the exe) are unchanged.
- Auto-Detect now also finds PS4s (UDP 987, protocol 00020020); it only ever
  sent the PS5 query (9302). Non-console replies are ignored.
- Replay (Lap and Race Analyst): 1x now plays in real time at any recording
  rate, and 0.25x/0.5x actually slow down (they were identical to 1x). A
  quick pause/play no longer doubles playback speed.
- Dashboard IP box: losing focus no longer reconnects when the IP hasn't
  changed (it dropped the live connection and logged "Connection dropped");
  Enter still forces a retry. New `udp.get_ip()`.
- Changing the console IP resets the connection diagnostics, so a wrong new
  IP gets a real explanation instead of "unknown error".
- Onboarding: pressing Enter while an account is being created no longer
  creates extra accounts.
- Session summary: the "Fuel %" column was litres (kWh for EVs); it's now
  "Fuel Used" with the unit. Session JSON key `fuel_used_pct` is now
  `fuel_used` (+ `fuel_unit`).
- udp.py's pure-Python Salsa20 fallback (used only without pycryptodome) was
  wrong -- 40 rounds instead of 20, and only the first 64 bytes decrypted.
- Docs: README's "up to 3" IPs and `get_car_name(snap)` example corrected;
  the source-zip README no longer claims an in-app laps-folder control or a
  Settings screen; data-location notes updated for the standalone change.

## [0.3.7] - 2026-09-10
- Live Dashboard: the remembered-good-IP list (the dropdown next to the
  console IP field) is no longer capped at 3 -- every console you've ever
  successfully connected to stays in it now.
- Live Dashboard: added an "Auto-Detect" button next to the IP field. It
  broadcasts a PS4/PS5 device-discovery query on the local network (UDP
  port 9302, the same protocol Sony's own apps use) and fills in whichever
  console answers first -- entirely optional, manual entry still works
  exactly as before. New `gt7telem.discover_ps_ip()` in the public API.

## [0.3.6] - 2026-09-09
- UDP parser: `gear_ratios[0]` was actually `TransmissionTopSpeed` (offset
  0x100), not gear 1's ratio -- confirmed against Nenkai/PDTools'
  SimulatorPacket.cs, which every other field offset in this parser already
  matches byte-for-byte. Every gear ratio read since was off by one, and the
  true 8th-gear slot (rare, only populated on 8+-gear cars) was silently
  folded into the array under the wrong label. Real gear ratios now come from
  0x104 (8 slots); the top-speed value is exposed separately as
  `transmission_top_speed`. Old saved lap/race JSON keeps its previous
  (off-by-one) `gear_ratios` values as-is -- nothing re-derives them from a
  loaded file.

## [0.3.5] - 2026-09-07
Second audit pass -- everything below came out of reading the GUI/analysis
modules and probing the live backend, neither of which the first pass covered.

- Live Dashboard: added a `WM_DELETE_WINDOW` handler. It was the only one of
  the three windows without one, and an in-progress recording lives purely in
  memory until the lap or race ends -- so closing mid-race silently discarded
  everything. Closing now offers save / discard / cancel, and stops the
  Prometheus exporter (which was only ever stopped from its own toggle).
- Recording: `gear_ratios` is a per-car constant that was being written onto
  every single sample -- 9.9% of a measured race file, and never read back off
  a sample by anything. It is now stored once at file level. Existing
  recordings in the old shape still load unchanged.
- Recording: a race is buffered entirely in memory until it ends, at ~1.6 KB
  per sample -- about 328 MB for an hour at 60 Hz, and json.dump doubles that
  on save. It now warns once at 150k samples and hard-stops (saving) at 400k
  rather than running the machine out of memory.
- `sanitize()`: input that reduced to nothing ("...", "   ") returned "" and
  dumped laps in the laps root instead of a track folder; Windows reserved
  device names (con/nul/prn/aux/com1..lpt9) made `mkdir` raise; and there was
  no length cap, so a very long name could push the path past MAX_PATH. All
  three are handled, and the function finally has tests.
- All file I/O in the GUI modules now passes an explicit `encoding="utf-8"`
  (11 call sites) instead of depending on the platform's locale codepage.
- Race Analyst: exported HTML now declares `<meta charset="utf-8">`. It was
  written as UTF-8 but had no declaration, so a browser opening it over
  file:// fell back to the locale encoding and mangled the em dash.
- Every window title now reads "TRACE <version> - <tool>". The Dashboard
  still said "GT7 Telemetry v2" (a name predating the TRACE rename), the two
  analysts had no TRACE branding, and no window showed the version at all --
  despite bug reports asking for it.
- `dashboard.py` reads `LAPS_FOLDER` from config at use time instead of
  binding it once at import.
- Tests: 19 -> 80. New coverage for `sanitize()`, the at-rest token
  encryption from 0.2.9, `leaderboard._eq`/`_compact_samples`, and the
  metrics server (including a regression guard on the prometheus_client
  >=0.20 requirement).
- Docs: corrected a claim that the laps folder is configurable from the
  Dashboard -- there is no such control; it is a `settings.json` edit.
- Minor: dropped a no-op `np.interp(pa_s, pa_s, ...)` in the Race Analyst's
  telemetry diff, and a dead `.btn-gold` CSS rule on the site.


## [0.3.4] - 2026-09-07
- Removed the duplicate `choco-publish.yml` workflow -- it fired on the same
  version tag as `choco-update.yml` and pushed the same package version, so
  one of the two always failed on Chocolatey's duplicate-version rejection.
  `choco-update.yml` (the one with the corrected checksum step and the
  `choco_version` override) is now the only Chocolatey publisher.
- Raised the `prometheus_client` floor from `>=0.19` to `>=0.20`.
  `metrics_server.start()` unpacks `start_http_server()`'s `(server, thread)`
  return, which only exists from 0.20.0 onward; on 0.19.x it returns `None`
  and the unpack raised a `TypeError` that the surrounding `except OSError`
  didn't catch, taking the Dashboard down when metrics export was enabled.
- `add_car.py` / `add_track.py` no longer print maintainer-only build
  instructions (a `rebuild_all.ps1` that isn't in the repo, and a note about
  asking Claude to rebuild the Linux zip) to end users. They now point at the
  issue tracker and warn that a local CSV edit doesn't survive an upgrade.
- Added `gt7telem-add-car` / `gt7telem-add-track` console scripts, so the two
  CLI helpers are actually reachable from a pip install instead of only by
  locating them inside site-packages.
- Added `tools/build_source_zip.py`, which builds `gt7telem-source.zip` from
  the live package source and refuses to run if `pyproject.toml` and
  `__init__.py` disagree on the version. The source download had been
  assembled by hand and was shipping 0.3.2 after 0.3.3 released.
- Docs: corrected the Lap Analyst chart-group count (16, not 15 -- the
  Consensus tab was never counted), the settings/laps locations for
  pip and from-source installs (`~/.gt7telem/` and `~/TRACE/laps`, not
  "next to the app"), and stale `gt7telem.py` / `gt7udp.py` / `car_db.py` /
  `runtime_config.py` filenames left in module docstrings.
- Credits: added MacManley's gt7-udp and Nenkai's PDTools, which `udp.py`
  cross-references for packet lengths and extended-field offsets but which
  were credited only in source comments, never in the README or on the site.
- Added Python 3.14 to the CI matrix and the PyPI classifiers.
- `udp.py`'s receive socket no longer sets `SO_REUSEADDR`. On UDP that let a
  second copy of TRACE share (Linux/macOS) or steal (Windows) port 33740, so
  two instances silently split the packet stream and the "another copy is
  already running" `EADDRINUSE` message almost never fired. A failed bind is
  now retried every 5s instead of killing the receive path for the life of
  the process, so freeing the port recovers without restarting TRACE.
- `udp.py`'s diagnostics no longer use bare `print()`. The shipped builds are
  PyInstaller `--windowed`, where `sys.stdout` isn't a real stream; the new
  `_log()` can't raise and retains the last 50 lines, exposed as
  `get_log_lines()`.
- `auth.set_display_name()` now asks PostgREST for the updated row
  (`Prefer: return=representation`) instead of treating any 2xx as success --
  a PATCH matching zero rows also returns 204, so the honest "name didn't
  sync" message added in 0.2.2 could report success on a silent no-op.
- `leaderboard.py` quotes `eq.` filter values, so a car or track name
  containing a comma can no longer truncate the query and match the wrong
  rows.
- Removed the README's "account creation and lap submission are currently
  failing server-side" notice -- the upstream Supabase auth issue behind it
  is resolved.

## [0.3.3] - 2026-09-05
Version bump only -- no code changes. Re-tagged to re-trigger the release
build and publish workflows.

## [0.3.2] - 2026-08-31
- Fixed leaderboard lap submissions silently failing once the Supabase
  session's access token expired (~1h). `_submit_leaderboard` now retries
  once with a refreshed access token (via the previously-unused
  `auth.refresh_session`) whenever a submit comes back with a "server"
  (RLS/auth) rejection.

## [0.3.1] - 2026-08-30
- Live Dashboard: new `ALLOW REMOTE` toggle for the Prometheus metrics
  server. The metrics endpoint binds `127.0.0.1` by default; turning this
  on rebinds it to `0.0.0.0` so a Grafana/Prometheus instance elsewhere on
  the LAN can scrape it. Off by default, and the log panel says plainly
  that anyone on the network can then read live telemetry.

  (There is no 0.3.0 -- 0.2.9 was followed directly by 0.3.1.)

## [0.2.9] - 2026-08-30
- Fixed a Unicode crash and tightened incident / pit-flag detection in
  `udp.py`.
- Supabase session tokens (`SUPABASE_ACCESS_TOKEN` / `REFRESH_TOKEN` /
  `USER_ID`) are now encrypted at rest with AES-GCM under a 32-byte key
  kept in a separate `.settings.key` file, so sharing a `settings.json`
  in a bug report or backup no longer hands over a usable session.
- Hardened UDP and metrics-server binding, including a cached
  `_expected_ps4_ip()` so the receive loop drops datagrams from hosts
  other than the configured console without a DNS lookup per packet.
- Pinned all runtime dependencies to compatible ranges (`numpy>=1.26,<3`,
  `pandas>=2.0,<3`, `matplotlib>=3.7,<4`, `pycryptodome>=3.19,<4`,
  `prometheus_client>=0.19,<1`) instead of leaving them unbounded.

## [0.2.8] - 2026-08-29
- Car database refresh from the ddm999/gt7info community database: 4 new
  cars added (Caterham Seven Superlight R500 '08, Hyundai IONIQ 6N '25,
  Toyota Mark II Tourer V '97, Toyota Chaser Tourer V '97), bringing
  `car_ids.csv` to 584 entries.
- Corrected 7 existing car names in the same refresh: restored the accent in
  "Chevelle SS 454 Sport Coupe" and "R8 Coupe V10 plus", added the missing
  space before the year on the four 2023-25 prototypes (M Hybrid V8 '25,
  499P '23, 9X8 '25, 963 '24), and expanded "911 Safety Car" to
  "911 Turbo S Safety Car (992)".

## [0.2.7] - 2026-08-28
- Lap Analyst: CSV export button on the Replay tab (distance_m, speed_kmh,
  throttle, brake, rpm, gear, steering).
- Lap Analyst: micro-sector heatmap toggle on the Replay tab, recolors the
  race-line by 25m-sector time-delta vs. a loaded reference lap.
- Lap Analyst: "Save Boundary" button estimates a track's left/right edge
  from the loaded lap's GPS trace and renders it under the race-line map;
  cached per-track and auto-loaded on future laps for that track.
- Live Dashboard: optional Prometheus metrics export (off by default) --
  exposes speed/rpm/throttle/brake/fuel/lap-time gauges for Grafana or any
  Prometheus-compatible scraper.

## [0.2.6] - 2026-08-27
- Added a Log Out link to the tool menu (launcher.py) for signed-in users
  -- clears the local Supabase session without deleting the account.

## [0.2.5] - 2026-08-27
Docs-only release:

- Added `cacheSeconds=300` to all README shields.io badges (PyPI version,
  Python versions, downloads, license, last commit) so they refresh within
  5 minutes instead of being stuck on stale cached values for up to an hour.

## [0.2.4] - 2026-08-26
Small UX polish (maintenance mode -- no new features):

- `leaderboard.submit_lap()` now distinguishes a genuine network failure
  from a server-side rejection (e.g. the ongoing Supabase auth bug)
  instead of collapsing both into one generic exception handler. The
  Lap Analyst's submit-failure message no longer tells you to "check
  your internet connection" when the real problem is server-side --
  it says so, so you're not chasing the wrong fix.

## [0.2.3] - 2026-08-26
Re-tag of 0.2.2 -- the v0.2.2 tag push never triggered CI/build/publish
for reasons unclear (GitHub Actions just didn't pick it up), so bumping
and re-tagging clean rather than chasing it further. No code changes
beyond the version bump.

## [0.2.2] - 2026-08-26
Bug fix (maintenance mode -- no new features):

- `launcher.py`'s onboarding screen and `lap_analyst.py`'s inline
  "Create a Free Account" dialog both ignored the return value of
  `auth.set_display_name()`, so when the display-name sync to Supabase
  failed silently -- as it currently does for every anonymous account,
  due to an unresolved upstream Supabase JWT/RLS auth bug, not anything
  on our end -- the app still showed the flow as fully successful.
  Both now check the result and tell you honestly when the name didn't
  sync, instead of a false "you're all set." The account/session itself
  still works fine either way; this only affected the display-name field.
- Fixed `__version__` in `gt7telem/__init__.py` being stuck on "0.2.0"
  while `pyproject.toml` had already moved on (cosmetic; `pip show`
  always reported the right version).

## [0.2.1] - 2026-08-25
Optional accounts + leaderboard identity (the last planned feature --
TRACE moves to maintenance mode after this: bug fixes and car/track
database updates only, no further new features):

- **Optional free account** via Supabase anonymous auth (new `auth.py`
  module) -- just a display name, no email or password ever. Submitting
  a lap to the leaderboard now requires a real (possibly anonymous)
  signed-in session instead of trusting a free-typed name; the `laps`
  table's INSERT policy enforces `auth.uid() = user_id` server-side
- New `profiles` table (auto-created on signup via trigger); `laps` and
  `flagged_submissions` both gained a `user_id` column so a submission,
  including one held for anti-cheat review, traces back to a real
  identity -- verified end-to-end
- Closed an abuse hole found in the process: the old anon-key-only INSERT
  policy on `laps` had let something spam six garbage rows into the
  public leaderboard table before this release: the new auth-required
  policy blocks that outright
- `launcher.py` rebuilt: larger resizable centered window, a one-time
  onboarding screen (create account or skip -- skipping still allows
  viewing the leaderboard, ghost downloads, and the consensus line, only
  submitting needs an account), and a restyled tool menu with a
  persistent "Sign In / Create Account" link if you skipped
- `lap_analyst.py`'s Submit-to-Leaderboard flow now prompts inline to
  create an account if you haven't, instead of failing silently
- Fixed `config.py`'s `_base_dir()`: for pip/source installs it used to
  resolve inside site-packages -- not reliably writable, and wiped on
  every `pip install --upgrade`, which would've silently broken
  onboarding persistence specifically. Now uses `~/.gt7telem`, verified
  from a real installed wheel in a clean venv, not just source. Laps
  default to the more visible `~/TRACE/laps` for non-frozen installs
- Fixed a stale `__version__ = "0.1.5"` left in `__init__.py` since
  0.1.6 -- now synced with the package version again
- Added a `pg_cron` job cleaning up `flagged_submissions` older than 30
  days, entirely server-side

## [0.2.0] - 2026-08-24
Supabase-backed community features, Phases 1-4 (the 0.1.5-0.1.10 releases
condensed below into one clean version -- those interim numbers existed
only to work around a PyPI upload snag and are otherwise identical in
substance to what's listed here):

- **Anonymous usage analytics** (Phase 1): a launch ping (`event`, `tool`,
  `version`, `os`, `created_at` -- exactly those 5 fields) sent once per
  tool launch via `analytics.py`. On by default, with a `SHARE USAGE DATA`
  checkbox in the Live Dashboard header to opt out
- **Global lap leaderboard** (Phase 2): a new `leaderboard.py` module
  backs a "Submit to Leaderboard" button and live Top-10 panel in Lap
  Analyst. Identity is a self-reported PSN name, remembered locally.
  Server-side anti-cheat rejects physically-impossible times outright and
  holds times beating the current record by more than 20% for manual
  review -- both verified end-to-end. Full per-sample telemetry is stored
  per leaderboard lap, not just the lap time
- **Crowdsourced car/track submissions**: an unrecognized live `car_id`,
  or a typed TRACK name not in `course_ids.csv`, is submitted to the
  community inbox automatically instead of staying unlabeled
- **Ghost lap download** (Phase 3): a ⬇ button on each Top-10 row
  downloads that lap's stored samples and loads it as Lap B, through the
  same `Replay.load_b()` / A-vs-B compare path as a local file
- **Consensus racing-line comparison** (Phase 4): a "Load Community Line"
  button and new Consensus chart tab overlay your lap against the
  community average speed/throttle/brake, bucketed by 10m track-position
  entirely server-side via a Postgres function
- Fixed `launcher.py` so it runs directly (F5, double-click, `python
  launcher.py`) without a relative-import error
- Switched `pyproject.toml`'s `license` field to the SPDX expression
  format, fixing a PyPI metadata-validation rejection
- Added a `privacy.html` page disclosing what analytics and leaderboard
  submissions collect and how to turn analytics off, linked from every
  page's nav/footer

## [0.1.4] - 2026-08-22
- Added real screenshots (Live Dashboard, Lap Analyst, Race Analyst) to the
  README, replacing the placeholder comment
- Added a real standalone macOS app (`TRACE.app`), built automatically on a
  GitHub-hosted Apple Silicon runner via `build-macos.yml` -- no physical
  Mac needed on this end. Replaces the old "email a Mac user and ask them
  to build one" flow. Attaches to the GitHub Release on every `vX.Y.Z` tag.
- Added a test suite (`tests/`) covering car/track DB lookups, settings
  persistence, and a full Salsa20 decrypt+parse round-trip against a
  synthetic packet
- Added CI (GitHub Actions): tests run on Python 3.10–3.13 on every push/PR,
  plus `ruff` linting
- Added a trusted-publishing workflow (`publish.yml`) that builds and
  uploads to PyPI automatically on a `vX.Y.Z` tag push -- no more manual
  local `twine upload`
- Added type hints to the public API (`cars`, `tracks`, `udp`) and a
  `py.typed` marker so IDEs get proper autocomplete for `import gt7telem`
- Added issue templates, a PR template, and `CODEOWNERS`

## [0.1.3] - 2026-08-21
- Synced `__version__` in `src/gt7telem/__init__.py` with `pyproject.toml`
  (had drifted to 0.1.2 while the package version moved to 0.1.3)
- Added PyPI classifiers, keywords, and author metadata to `pyproject.toml`
- Added `CONTRIBUTING.md` and this changelog

## [0.1.2] - 2026-08-20
- Documented the car database refresh cadence (refreshed every time 10+ new
  cars have been added since the last update)
- Credited Bornhall and ddm999 by name in the README

## [0.1.1] - 2026-08-20
- Added `Repository` link to project URLs in `pyproject.toml`

## [0.1.0] - 2026-08-20
- Initial PyPI release: pip-installable TRACE suite (`gt7tracetelem` on
  PyPI, `gt7telem` module)
- Restructured into a proper package (`src/gt7telem/`) with a unified
  `gt7telem` CLI launcher for Live Dashboard, Lap Analyst, and Race Analyst
- Added `add_car.py` tool
- Fleshed out README with full feature list, install options, quick start,
  public API, and credits
