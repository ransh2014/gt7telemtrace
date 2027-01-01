# TRACE — GT7 Telemetry Suite

**T**elemetry **R**acing **A**nalytics & **C**omparative **E**ngine

[![CI](https://github.com/ransh2014/gt7telemtrace/actions/workflows/ci.yml/badge.svg)](https://github.com/ransh2014/gt7telemtrace/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/gt7tracetelem?color=00e5ff&label=PyPI&cacheSeconds=300)](https://pypi.org/project/gt7tracetelem/)
[![Python versions](https://img.shields.io/pypi/pyversions/gt7tracetelem?color=7c5cff&cacheSeconds=300)](https://pypi.org/project/gt7tracetelem/)
[![Downloads](https://img.shields.io/pypi/dm/gt7tracetelem?color=ff5c8a&cacheSeconds=300)](https://pypi.org/project/gt7tracetelem/)
[![License: MIT](https://img.shields.io/github/license/ransh2014/gt7telemtrace?cacheSeconds=300)](https://github.com/ransh2014/gt7telemtrace/blob/main/LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/ransh2014/gt7telemtrace?cacheSeconds=300)](https://github.com/ransh2014/gt7telemtrace/commits/main)

A live telemetry dashboard, lap analyst, and race analyst for **Gran Turismo 7** — reads the UDP telemetry stream straight off your PS4/PS5 over your local network. No mods, no jailbreak, just the game's own broadcast data, wrapped in three desktop tools you can install with one `pip install`.

Also published on PyPI as [`gt7tracetelem`](https://pypi.org/project/gt7tracetelem/) · Site: **[gt7trace.netlify.app](https://gt7trace.netlify.app)**

![TRACE demo](https://raw.githubusercontent.com/ransh2014/gt7telemtrace/main/docs/demo.gif)

**New in 2.0.0:** a [race engineer](#race-engineer) that talks you through the race, [lap reviews](#lap-and-race-reviews) in plain words, a [Setup Lab](#setup-lab), a [Garage](#garage), and [up to 10× less memory](#optimised-in-200) in long races. [See everything new](#new-in-200)

> Community tool — not affiliated with, endorsed by, or connected to Polyphony Digital or Sony Interactive Entertainment.

> **Project status:** actively maintained. Regular releases with bug fixes, car/track database refreshes (as [ddm999's gt7info](https://github.com/ddm999/gt7info) updates) and the occasional new feature.

---

## Table of contents

- [Screenshots](#screenshots)
- [What's in the box](#whats-in-the-box)
  - [New in 2.0.0](#new-in-200)
  - [Optimised in 2.0.0](#optimised-in-200)
- [Install](#install)
- [Code signing](#code-signing)
- [Quick start](#quick-start)
- [Race Engineer](#race-engineer)
- [Lap and race reviews](#lap-and-race-reviews)
- [Setup Lab](#setup-lab)
- [Garage](#garage)
- [How it works](#how-it-works)
- [Public data API](#public-data-api)
- [Privacy & analytics](#privacy--analytics)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Credits](#credits)
- [License](#license)
- [Support](#support)

---

## Screenshots

![Live Dashboard](https://raw.githubusercontent.com/ransh2014/gt7telemtrace/main/docs/screenshot-dashboard.png)

![Lap Analyst — Tyres](https://raw.githubusercontent.com/ransh2014/gt7telemtrace/main/docs/screenshot-lapanalyst.png)

![Race Analyst — Inputs](https://raw.githubusercontent.com/ransh2014/gt7telemtrace/main/docs/screenshot-raceanalyst.png)

---

## What's in the box

### New in 2.0.0
- **[Race Engineer](#race-engineer)**: plans your stops, then talks you through the race. Ask it things by voice, button, key or by flashing your high beams
- **[Lap and race reviews](#lap-and-race-reviews)**: what cost you time and one thing to fix, in plain words, before any graphs
- **Real corners**: GT7's own corner numbers, names like Parabolica and Bergwerk, and the road's edges on the map
- **Learn from the fastest**: record a time trial replay and compare your lap with it
- **Coaching while you drive**: corner trainer, qualifying mode, target time, live lap delta and a tip before the corner that keeps costing you
- **[Setup Lab](#setup-lab)**: one tuning change at a time, and the stopwatch says whether to keep it
- **[Garage](#garage)**: a page for every car you've driven, and which one is quickest at each track
- **A cleaner Dashboard**: the engineer is one slim strip, with every button in its own window
- **Make it yours**: four engineer personalities, your own lines, a voice picker, a big-text race screen, driver levels and badges
- **Little extras**: a shift beep, a cheer for a new best, mph and °F, starred and recent laps, 30 days to undo a delete, drag and drop, a goal for today, days in a row and a clean screenshot
- **Paddock**: a printable cheat sheet for each track and car, laps sent to friends as a challenge, last week, a hall of shame, credits an hour and your own colour
- **Try the demo**: see TRACE working without a console, from the menu
- **Backup to your own cloud folder**, plus Lap Spread, headless mode, packet forwarding and an OBS overlay builder

PC and Android have nearly all of it. Only headless mode, the terminal edition, the command line tools, the video overlay export, drag and drop and keeping the race screen on top need a PC. On a computer, asking the engineer by voice needs Windows; the keys and high beams work everywhere.

### Optimised in 2.0.0

| | 1.6.2 | 2.0.0 |
|---|---|---|
| Memory to hold a one hour race | 346 MB | **34 MB** |
| Loading the launcher | 1.0 s | **0.45 s** |

Measured on Windows with an i3 laptop, recording at 30 samples a second.

- **Same files, same smoothness.** Saved races are identical, and old ones still open
- **Long races on Android** are written to storage bit by bit, so they no longer run the phone out of memory
- **No gap between laps on Android**: a lap saves in the background while the next one is already recording
- **Lighter Race Analyst**: an opened race holds less than half the memory it used to
- **Loads only what you use**: the menu opens without the chart libraries, and they load when something needs them
- **Tidier source**: 80 files that sat in one place are now in folders sorted by what they do

### Live Dashboard
- Real-time speed, RPM, gear, throttle/brake, tyre temps & slip
- Mini track map with live position
- Configurable recording sample rate (10/20/30/60 Hz)
- Live delta vs. your best lap in the same car on the same track (`reference_<car>.json`)
- **Track auto-detect** — GT7 doesn't report the track, so TRACE recognises it from where a lap starts and which way you leave the line, and offers "Looks like X — use it?" (never fills it silently; in a race it appears about one lap in, once you cross the line). On a track you have never driven it knows some layouts from their start line, and the rest once you finish a lap, from its shape. The save-time "no track" dropdown lists the best guesses first
- Connection diagnostics — heartbeats, packet loss, decrypt/parse failures, actionable error messages
- Remembers every PS4/PS5 IP you've connected to (most recent first), plus an Auto-Detect button that finds the console on your network
- Automatic race recording — starts on a detected race start (race sessions only, not time trial/practice), stops at the flag or when you quit
- **Fuel & tyre strategy (estimates)** — median fuel burn per lap, laps of fuel left, a finish check and a suggested pit-by lap, plus a tyre-stint readout (pace loss, trend, last-lap temperatures). GT7 sends no tyre wear, so the tyre figures are estimates and are labelled that way
- **Spoken alerts** — fuel-low and tyre hot/cold warnings are read out through your system's voice (Windows speech and macOS `say` are built in; on Linux install `speech-dispatcher` for `spd-say`, or `espeak-ng`/`espeak`), falling back to the alert sound if no voice is available. Each alert is spoken when it turns on; fuel and hot-tyre warnings repeat every minute while they last. Untick **`VOICE ALERTS`** in the header's Preferences row to mute. It never blocks the display
- **Live gap to the leaderboard's top lap** — the `VS TOP` readout shows how far ahead or behind the fastest public lap for your car and track you are, at the same spot on the track. It makes one read-only request per car and track per run (once they've stayed put for a few seconds, so typing a name by hand doesn't send a request per letter), and stays silent if you're offline or nobody has set a lap yet. Untick **`TOP-LAP GHOST`** to turn the request off (see [Privacy & analytics](#privacy--analytics))
- **Time-loss summary** — after each lap, the log names the three corners that cost the most time against your reference lap (once you have one), e.g. `Time lost: T4 +0.21s, T9 +0.12s, T2 +0.08s`
- **Preferences row** — `SHARE USAGE DATA`, **`CHECK FOR UPDATES`**, `TOP-LAP GHOST`, **`NOTIFICATIONS`**, `VOICE ALERTS` and `DEBUG LOG` checkboxes, `AUTO LAP` and `KEEP AWAKE`, saved to `settings.json`. The `WEB UI`, `METRICS` and both `ALLOW REMOTE (…)` switches (below) sit in the console row above it
- **Prometheus metrics export (off by default)** — tick **`METRICS :9109`** to serve live gauges (speed, RPM, throttle, brake, fuel, current lap time and a connected flag) at `http://127.0.0.1:9109/metrics` for Grafana or any Prometheus scraper. It listens on this PC only. **`ALLOW REMOTE`** widens it to your whole local network (`0.0.0.0`) so a Grafana/Prometheus box elsewhere can scrape it — the endpoint has no password, so anyone on the same Wi-Fi/LAN could then read your live telemetry. Leave it off unless you need it and trust the network. Nothing is sent to the internet either way
- **LAN web dashboard (off by default)** — tick **`WEB UI :8080`** and any phone, tablet or PC on the same Wi-Fi/LAN can open `http://<your PC's IP>:8080` in a browser (the Dashboard shows the exact address, click it to copy) for a live, read-only dash in the same look as the website: speedo, tacho with shift lights, gear, throttle/brake/steering trace, G-force circle, tyre temps and slip, fuel and strategy estimates, lap timing, delta, `VS TOP` and a live track map, split over five pages (HUD, Inputs & G, Tyres & Fuel, Timing, Full). Swipe or use the 1-5 and arrow keys to switch pages; km/h or mph, dark or light theme, fullscreen and keep-screen-awake buttons, auto-reconnect. Telemetry is pushed over a WebSocket on the same port, so nothing needs the internet — all the page's code and fonts are built in. It listens on this PC only until you tick **`ALLOW REMOTE (WEB UI)`** next to it; other devices then need the **6-digit code** the Dashboard shows (new each time WEB UI is turned on) or its **QR code**, with an optional **Remember this device** for 30 days and a **`LOG OUT ALL DEVICES`** button. Five wrong codes lock that device out for a minute, longer each time. Needs the `websockets` package (installed automatically by `pip`)
- **MORE** — a small window for the extras. Every noise is off until you switch it on:
  - **mph and °F** on the Dashboard, the charts and in what the coach says. Your recordings stay the same
  - **Shift beep** at GT7's own shift light, or at the rpm you type for that car
  - **New best lap** sound: a crowd cheer, or a sound file of your own
  - **Today's goal**: how many laps you want to drive today, with a bar that fills up. It can count only laps that stayed on the road
  - Keep the race screen **on top** of every other window (not on Android)
- **Screenshot** — saves a clean picture of the Dashboard to `Pictures/TRACE`, without your console's address or the log
- Lap history table with alerts

### Lap Analyst
- **21 chart groups**: Inputs, Engine, Tyres, Dynamics, Maps, G-Force, Fuel, Braking, Sectors, Traction, Tele Diff, Ratings, Heat Maps, Timeline, Extended, Consensus, Style, Corners, Theoretical, Lap Spread, Dyno & Tune
- A/B lap comparison across every chart group
- **Theoretical tab** — stitches the fastest ~25 m micro-sector from each lap you've driven in this car on this track (Lap A, Lap B, any overlays, and your other saved laps) into the lap you *could* drive, and shows the zones where your best real lap is held back, and by whom. It's an optimistic ceiling: a faster exit carries into the next sector, so the real gain from fixing a weak zone is usually smaller
- **Lap Spread tab** — your median lap and how much your laps differ from each other along the track: median speed with a 10th–90th percentile band (Lap A drawn on top), speed variance and brake-pressure variance, and the three least consistent ~100 m zones. Uses the same pool of laps as the Theoretical tab (Lap A, Lap B, overlays and your other saved laps for this car and track) and needs at least three
- **Dyno & Tune tab** — drive one lap and it rebuilds what GT7 never shows: the engine's power and torque curve (real hp and Nm once you enter the car's weight, hp/tonne otherwise), every gear's ratio, km/h per 1000 rpm and true top speed, and the best shift rpm for each gear against the one you actually use. It then reads the lap for tuning hints: understeer or oversteer on entry, mid-corner and exit, wheelspin, brake lock-ups, gearing that is too long or too short, unused gears and rear-vs-front tyre heat, each with the direction to try on the tuning sheet. Load a second lap as Lap B after changing a part or a setting to overlay the before/after curves. The curve shape and shift points are solid; absolute power is an estimate (about ±10%)
- **Corners tab** — finds every corner on the lap and, with your PB loaded as lap B, scores each one against the same corner on the PB: brake point, minimum speed, throttle-on point and time gained or lost, and a line naming the three corners that cost the most time
- **Style tab** — classifies the lap as Smooth / Balanced / Aggressive and reads cornering balance (understeer- vs oversteer-leaning) from front vs rear tyre slip
- **3+ lap overlay** — add any number of extra saved laps on top of A/B as dotted lines on the Inputs tab
- **Searchable lap picker** — filter your saved laps by car, track or date
- **Stars and recent laps** — star a lap here or in the picker and show only the starred ones. The last 10 laps you opened are one click away in the side panel
- **Delete, with 30 days to undo** — delete a lap in the picker. It waits in **Deleted laps** for 30 days, and you can put it back any time before that. If it was your best, the best time and the reference lap move to the next best one
- **Drop a file** — drag a lap onto the window to open it as Lap A, onto the LAP B box for Lap B, or drop two at once. The Race Analyst takes races the same way (not on Android)
- **Backup All Laps** — zips your laps folder to your backup folder (`~/TRACE/backups/` unless you pick another on the launcher)
- Dual replay — synced and realtime
- Driver ratings radar
- Track-map heatmaps across 9 metrics (speed, throttle, brake, lateral/longitudinal/total G, tyre temp, RPM, steering)
- CSV and HTML chart export
- **Lap card** — one click turns a lap into a shareable 1200x630 PNG showing only values read straight from the recording: car, track (as you typed it), date, lap time (or INCOMPLETE), top speed, fuel used, the speed trace round the lap and a speed-coloured track map (no map for a downloaded ghost)

### Race Analyst
- Same chart-group depth as Lap Analyst (17 groups, race-oriented: Race overview + Laps in place of Sectors + Extended, plus Corners and Consistency)
- Race timeline, minimap heatmap, replay with speed control up to 32×
- Per-lap splits (a partial final lap is shown but never counts as best/average), starting grid slot (and finishing place when the race sends it), and pit stops worked out from refuelling, since GT7 sends no pit flag
- Fuel per lap and laps per full tank, measured from the clean laps of the recording
- **Corners tab** — scores *every* lap of the race corner by corner (time gained or lost per corner, as a lap × corner heat-map plus the average per corner). Switch the baseline with the **Corner baseline** button: the best lap of the race, or your saved PB lap for that car and track (`reference_<car>.json`, the file the Dashboard keeps)
- **Consistency tab** — lap-time spread, trend (speeding up or slowing down per lap), a 0–100 consistency score, and the most and least consistent corners over the race. Laps more than 7 % slower than your best (pit laps, spins) are left out of the numbers and shown dimmed. The score is 100 minus the standard deviation of your clean laps as a share of the average lap, scaled so a 2 % standard deviation scores 0
- **Race card** — a shareable 1200x630 PNG built the same way as the lap card: car, track, date, best lap (to 0.01 s), laps completed, top speed, every lap time at its real height with the best highlighted, and a speed-coloured map of the best lap

### All tools
- **Records** — the *Records* link in the Launcher footer opens a table of your best lap for every car and track, built from your saved laps (incomplete laps and laps from before GT7 update 1.71 are left out unless you tick the box). It reads only the summary at the start of each lap file, so even a big laps folder opens quickly
- Desktop notifications (with a sound where the system supports one) on a new personal best and when a race recording ends automatically. Switch them off with the **`NOTIFICATIONS`** checkbox in the Live Dashboard header
- **Keep awake** — the **`KEEP AWAKE`** checkbox in the Live Dashboard header (on by default) stops Windows, macOS and Linux from idle-sleeping or hibernating the whole time the Dashboard is open, and lets the PC sleep again the moment you close it. Untick it to stay awake only while telemetry is flowing. The Android app does the same (it holds the phone awake while open), and both warn you with a red bar and a siren if the battery drops below 20% while a lap or race is recording on battery power
- **Days in a row** — the Launcher shows how many days running you've driven, and what you drove on this day a year ago (or 6, 3 or 1 months ago while you don't have a year yet)
- Dark / light theme toggle in the Launcher footer (applies the next time you open a tool)
- Update check — the Launcher shows its version (e.g. `v2.0.0`) and, after one quiet background look at the latest GitHub release, either `current` (green) or `update available: vX` (blue, click to open the release page). Drafts and pre-releases are ignored and nothing is shown offline. Tick **`Ignore update checks`** on the Launcher (or untick **`CHECK FOR UPDATES`** in the Live Dashboard header — the same setting) to stop it (see [Privacy & analytics](#privacy--analytics))
- **Ask TRACE (website chat)** — the [website](https://gt7trace.netlify.app) has an AI support chat for setup and how-to questions. It only sends something when you type a question, it never runs in the desktop app, and nothing is stored. Answers are AI-generated and can be wrong; open an issue if it can't help. Details on the [Privacy](https://gt7trace.netlify.app/privacy.html) page

### Coaching and analysis tools
- **Driving coach** — after every lap with a reference, up to three ranked tips ("Brake 14 m later at T4"), spoken as a short cue before each corner on the next lap (the `VOICE ALERTS` switch mutes it)
- **Setup advisor** — reads understeer, oversteer, wheelspin, front lock-ups and bottoming-out from one lap and suggests changes in GT7's own units; an A/B check compares laps before and after a change
- **Race engineer** — pit window, undercut and overcut, a simulated finishing position and live "Pit next lap" / "Box this lap" calls. Estimates only: GT7 sends no tyre wear and no pit-lane flag
- **3D lap replay**, **Driver DNA**, **practice planner**, **friends groups and weekly challenges** (pasteable codes, no server), **lap validation**, **dyno overlay**, and an OBS **stream overlay** at `/overlay` on the web UI
- `gt7telem-tools` runs the same tools on saved lap files from a terminal: `coach`, `setup`, `ab`, `plan`, `validate`, `replay`, `dna`, `dyno-compare`, `challenge`, `motec`, `video`

### Local AI wording (optional, off by default)

Switch on **LOCAL AI WORDING** (Dashboard header, or Settings in the terminal edition) and a small language model on
your own PC rewords the coach's tips after each lap in friendlier language. Nothing is sent anywhere. It is limited on
purpose:

- It only **rewords** the rule-based tips. The rules decide what to say; a check throws the AI's sentence away unless
  every number, corner label (T4) and direction word (earlier / later / sooner) is unchanged, and then you simply get the
  rules text. The log says "AI wording" only for tips that passed.
- It never runs while you drive (the spoken cues stay rules-based and instant) and there is no chat or Q&A.
- Turning it on shows a warning first (your PC's spec check, the one-time download size, the free disk space needed) and
  downloads nothing until you say yes. "Remove AI model" in Settings deletes it again.

| | CPU | RAM | Replies |
|---|---|---|---|
| Minimum | 4 cores, no GPU | 6 GB | several seconds |
| Recommended | 4+ cores (any recent i5 / Ryzen 5) | 8 GB | 1-3 s, no GPU needed |
| Best | 6+ cores, optional NVIDIA GPU with 2 GB+ VRAM | 16 GB | fastest |

It needs about 1.5 GB of free disk space. Install the runtime with `pip install "gt7tracetelem[ai]"`; the downloadable
Windows `TRACE.exe` fetches a pinned official `llama-server` build instead (the Microsoft Store build does not download
or run extra programs, so it does not offer this). The model and runtime are checked against pinned SHA-256 sums.

**Built with Llama.** The model is Llama 3.2 1B Instruct (Q4_K_M), used under the
[Llama 3.2 Community License](https://www.llama.com/llama3_2/license/). Llama 3.2 is copyright (c) Meta Platforms, Inc.
All rights reserved.

### Export to MoTeC (.ld)
**Export to MoTeC (.ld)** in Lap Analyst (also in the terminal edition and as `gt7telem-tools motec LAP.json OUT.ld`)
writes the open lap as a MoTeC log file with speed, throttle, brake, steering, gear, rpm, tyre, suspension, g-force and
position channels, plus the car, track and lap time in the header. It is desktop and terminal only, not on Android. The
file layout was written from the public description of the format and is checked by byte-level tests (an optional extra
test reads it back with the third-party `ldparser` package when that is installed); **it has not been opened in MoTeC i2
itself**, so if i2 refuses a file, please open an issue.

### Video sync (optional, needs ffmpeg)
**Export video overlay** in Lap Analyst (also in the terminal edition and as `gt7telem-tools video LAP.json VIDEO OUT.mp4
--sync S`) burns the lap's HUD (speed, gear, rpm, pedals, steering, lap timer, delta against Lap B if loaded, and a track
map) into your own gameplay video. You pick the second of the video where the lap starts, fine-tune it by up to 5 s and
check a preview frame first. The audio is copied untouched and the original video is never modified. It needs
[ffmpeg](https://ffmpeg.org/download.html) on your PATH (or set `FFMPEG_PATH` in settings); without it the button is
greyed out with an install hint and everything else works as before. Not on Android. It has not been run against many
real recordings: keep the original video until you have checked the result.

### Share lap link (optional, online)
**Share lap link** in Lap Analyst (PC and Android) uploads one lap so anyone you send the link to can open a read-only
page (`gt7trace.netlify.app/lap?id=...`) with its traces and track map. It always asks first ("This uploads this lap's
telemetry so anyone with the link can view it. It is deleted after 90 days or when you delete it.") and sends nothing
until you confirm. Links are unlisted, deleted after 90 days, and **Delete shared lap** removes one straight away from
the device that shared it. It uses the same free anonymous account as the leaderboard and is limited to 20 shares a day.
The upload is a compact trace of at most 3,000 points (time, position, speed, throttle, brake), not the whole lap file.
The server side is `docs/supabase-shared-laps.sql`; see [Privacy & analytics](#privacy--analytics).

### Terminal edition
- `gt7telem tui` (or `python -m gt7telem.tui`, or the **Terminal UI** link in the Launcher footer) runs TRACE inside a terminal on Windows, macOS and Linux (not Android). It is part of the normal install; Textual and textual-plotext come with it. With no display (for example over SSH) plain `gt7telem` opens it automatically
- **On Windows, use [Windows Terminal](https://aka.ms/terminal)** (the default terminal on Windows 11; free from the Microsoft Store on Windows 10): run `TRACE.exe tui` or `gt7telem tui` from a Windows Terminal tab for full colour, crisp charts and mouse support. The Launcher's "Terminal UI" link opens the older plain console window, which works but looks rougher
- Five screens, keys `1`-`5`, `?` for help: **Live** (telemetry, track map, lap and race recording, auto lap, delta, top-lap gap, coach cues, pit calls, track detection), **Lap Analyst**, **Race Analyst**, **Records** and **Settings**
- It is built from the same code as the windows, not a copy: the chart drawing, the chart groups, the analysis tools, the exports (CSV, chart HTML, lap and race cards), notes, replay, leaderboard submit, car weight, backup and duplicate clean-up are shared, and `tests/test_parity.py` fails the build if the two ever differ. Charts in the terminal are drawn from the same matplotlib draw functions, rendered as braille plots

### Android app (sideload)
- A standalone phone version of all three tools — Live Dashboard, Lap Analyst and Race Analyst — with the same features, layout, colours and fonts, tweaked for a touch screen. The phone receives your PS5's telemetry itself over Wi-Fi, so no PC is needed
- Everything the desktop apps do, with the same wording, layout and chart tabs (a test, `tests/test_android_parity.py`, fails the build if a desktop label differs from Android's), including `AUTO LAP`, the `WEB UI :8080` dashboard served from the phone, **Dyno & Tune**, **Export Chart HTML**, **Find Duplicate Laps** and, since 2.0.0, everything new: the race engineer with all its settings, reviews, Setup Lab, Garage, Driver, Progress, race screen, track auto-detect and backups to a folder you pick. Another test, `tests/test_android_same_app.py`, fails the build when a feature is added on one side only. It covers: live dashboard with strategy and the top-lap ghost gap, lap and race recording, all chart groups with chart-to-HTML export, replay with the saved track boundary, Lap and Race share cards (PNG), the Community Leaderboard (Top-10, ghost download, submit, consensus line), the Records table, spoken alerts (Android text-to-speech), notifications, the optional metrics endpoint, and **Backup All Laps** to a zip
- The 1.2.0 analysis tools are on the phone too, with the desktop's wording: the driving coach (and its spoken cues), setup advisor, race engineer, Driver DNA, practice plan, lap validation, dyno comparison, 3D replay export, friends groups, the OBS overlay page at `/overlay` on the phone's web UI, and **Share lap link**. MoTeC export is there too since 2.0.0. The video overlay is desktop-only because it needs ffmpeg
- **Two APKs.** **TRACE Lite** (`gt7telem-android.apk`) is the app that has always shipped. **TRACE AI** (`gt7telem-android-ai.apk`) is the same app plus the local AI wording: after a lap or session a small language model on the phone rewords the coach's tips. It is a separate app with the same signing key, bigger (it carries a 0.8 GB model, 64-bit phones only) and there is no switch inside Lite to turn it on. Same rules as on the PC: the rules decide what to say, a check discards any sentence whose numbers, corner labels or direction words changed, it never runs while you drive, and there is no chat. It shows a spec warning on first launch. Minimum: a mid-range phone from about 2022 (Snapdragon 7-series class) with 6 GB of RAM. Recommended: a Snapdragon 8-series class phone with 8 GB or more (replies in 1-3 s). Under 5 GB of RAM, use Lite
- Free and sideloaded: download `gt7telem-android.apk` (or `gt7telem-android-ai.apk`) from the [latest release](https://github.com/ransh2014/gt7telemtrace/releases/latest) (see [Install](#option-5--android-apk)). Not on the Play Store

### Newer additions (all optional)
- **Lap Spread tab**: needs 3+ laps of the same car and layout. Shows your median speed line, the 10-90% band and where you are least consistent (speed and braking spread by ~100 m zone). The Timeline tab now also has a lock-up / wheelspin / bottoming-out / kerb strip for Lap A.
- **Fuel save advice**: when you won't make the distance, the Dashboard and web dashboard show "BURN x% LESS". It is a percentage, not a fuel-map number, because GT7 doesn't send which fuel map is selected.
- **Voice personas**: set `"VOICE_PERSONA"` in `settings.json` to `standard`, `engineer`, `coach` or `terse` to change how the spoken alerts are worded (on Android: **ALERT VOICE** under Preferences).
- **OBS overlay builder**: open `/overlay/builder` on the web dashboard, tick the widgets you want (speed, gear, RPM bar, tyres, lap times, top speed, best lap, fuel save, pit info), position and scale them, and copy the URL into an OBS Browser Source. Add `voice=1` to the URL to have the coach lines spoken (needs speech support in your OBS build; untested).
- **Packet forwarding**: set `"FORWARD_TO": ["host:port", ...]` in `settings.json` and TRACE passes every telemetry packet on, unchanged and still encrypted, to those addresses, so a second program (SimHub, a hardware dash, a Raspberry Pi) can receive it although only one program can listen on the console's port. On Android fill in **FORWARD TO** under Preferences. `docs/esp32-dash/` has an ESP32 example (not run on a board).
- **Headless / Docker**: `gt7telem-serve --ip <console-ip>` runs the engine and the web dashboard with no window (Raspberry Pi, home server). A `Dockerfile` and `docker-compose.yml` are included; they have not been built or run. The login code is printed when you start it.
- **Reference lap import**: `gt7telem-tools reference LAP.json [--track T --car C]` makes any saved lap (a friend's, a coach's) the reference for its car and track, so the live delta, coach and corner baseline compare against it. On Android open the lap in the Lap Analyst and press **Use as the reference lap**. TRACE ships no pro laps; it replaces the reference again when you drive a faster lap.
- **Backup to your own cloud**: **Backup Laps** on the launcher picks where backups go (OneDrive, Google Drive and Dropbox folders are found for you), can make one by itself daily, weekly or monthly when TRACE opens, and puts a backup back. Putting one back only adds laps you no longer have; it never overwrites. TRACE uploads nothing: your own sync app does. Also `gt7telem-tools backup` and `gt7telem-tools restore BACKUP.zip`. On Android you pick the folder in the file picker; which cloud apps offer one depends on the app.

### Tooling
- `gt7telem-add-car` / `gt7telem-add-track` — add a missing car/track ID to the local database from the terminal (also runnable as `python -m gt7telem.data.add_car` / `python -m gt7telem.data.add_track`). Additions are saved beside `settings.json` (`car_ids_local.csv` / `course_ids_local.csv`), so they survive upgrades
- Ships with **590+ cars** and **130+ tracks** pre-resolved out of the box; the car database is refreshed every time 10 or more new cars have been added since the last update

### Community Leaderboard (Lap Analyst)
- Submit any recorded lap to a public per-car, per-track leaderboard with one click; live Top-10 panel in the sidebar
- Server-side anti-cheat — physically-impossible times are rejected outright; suspiciously fast first times for a car/track are held for manual review
- Ghost lap download — pull any Top-10 lap straight into the A/B compare view as Lap B
- Consensus racing line — overlay a community-average speed/throttle/brake line, bucketed from the current top 10 laps for your car and track
- Optional free account (display name only, no email or password) so a submission ties to something real; entirely skippable — viewing the leaderboard, ghost downloads, and the consensus line all work without one

---

## Install

> **Windows: TRACE is now on the [Microsoft Store](https://apps.microsoft.com/detail/9P0QR11CD0NF).** Install it from there for automatic updates and no SmartScreen warning. The options below still work on every platform.

### Option 1 — pip
```bash
pip install gt7tracetelem
```

Or with [uv](https://docs.astral.sh/uv/):
```bash
uv tool install gt7tracetelem   # then run: gt7telem
uvx --from gt7tracetelem gt7telem   # one-off, no install
```
The importable module is **`gt7telem`** (not `gt7tracetelem`) — the PyPI distribution name and the import name are different:
```python
import gt7telem
gt7telem.get_snapshot()
```
Or just run `gt7telem` from a terminal to launch the GUI menu. Run `gt7telem tui` for the terminal edition.

> If you already have an unrelated package that installs a top-level `gt7telem` module, the two will conflict. Check first with `pip show gt7telem`.

### Option 2 — from source
Works on Windows, macOS, or Linux with Python 3.10+. On Debian/Ubuntu you may also need Tk: `sudo apt install python3-tk`.
```bash
git clone https://github.com/ransh2014/gt7telemtrace.git
cd gt7telemtrace
pip install -e .
gt7telem
```

### Option 3 — standalone binaries
No Python required — grab a prebuilt Windows `.exe`, Linux binary, or macOS `.app` from **[gt7trace.netlify.app/setup.html](https://gt7trace.netlify.app/setup.html)**. The macOS build is produced automatically on a GitHub-hosted Apple Silicon runner (see [`build-macos.yml`](https://github.com/ransh2014/gt7telemtrace/blob/main/.github/workflows/build-macos.yml)) — on an older Intel Mac, use Option 1 or 2 instead.

### Option 4 — package managers
On Windows:
```powershell
winget install ransh2014.TRACE

# or Scoop
scoop bucket add gt7telem https://github.com/ransh2014/scoop-gt7telem
scoop install gt7telem/gt7telem

# or Chocolatey
choco install gt7telem
```
On macOS (Apple Silicon):
```bash
brew tap ransh2014/gt7telem
brew install --cask gt7telem
```
Package-manager releases go through a review step, so a new version can take a little while to appear there. The binaries above are always the latest build.

### Option 5 — Android APK
Download `gt7telem-android.apk` from the [latest release](https://github.com/ransh2014/gt7telemtrace/releases/latest) on your phone, open it and allow *Install unknown apps* for your browser or file manager when Android asks. It needs Android 8.0 or newer and the phone on the same Wi-Fi as your PS5 (enter the PS5's IP, or use **Auto-Detect**). Laps are saved in the app's own folder; use **Backup Laps** on the launcher to zip them out. Updating: install the newer APK over the old one — it keeps your laps and settings. Want the local AI wording? Install `gt7telem-android-ai.apk` instead (a separate app called TRACE AI; check the phone spec in [Android app](#android-app-sideload) first). Lite and AI can be installed side by side.

---

## Code signing

TRACE's binaries are unsigned on Windows today. If your browser or Windows SmartScreen flags the `.exe` as untrusted, that's expected for now — see the status below for each platform:

- **Windows** — Not signed. TRACE applied to **[SignPath Foundation](https://signpath.org/)**, a free code-signing program for open-source projects, but wasn't approved yet — they look for more public adoption (stars, forks, external mentions) first, and TRACE will reapply once it has them. Until then SmartScreen shows "Windows protected your PC": click **More info → Run anyway**.
- **Android** — `gt7telem-android.apk` is signed with TRACE's own release key (not a Play Store signature), so Android shows its usual "unknown source" prompt on install. Updates install over an older APK as long as they are signed with the same key.
- **macOS** — `TRACE.app` is **ad-hoc signed** (a local signature with no Apple-issued certificate). This satisfies macOS's baseline "must be signed" check and avoids "app is damaged" errors, but you'll still see an "unidentified developer" warning on first launch — right-click the app and choose **Open** to bypass it. Full notarization requires a paid Apple Developer account, which isn't in place yet.
- **Linux** — The binary is built on Ubuntu 22.04, so it needs glibc 2.35 or newer (Ubuntu 22.04+, Fedora 36+, Debian 12+ and equivalents). The release zip is signed with a dedicated GPG key so you can verify it wasn't tampered with after being built. Import the public key and verify with:
  ```bash
  gpg --import trace-public-key.asc
  gpg --verify gt7telem-linux.zip.asc gt7telem-linux.zip
  ```
  The public key is available in the repo at [`gpg-signing-key/trace-public-key.asc`](https://github.com/ransh2014/gt7telemtrace/blob/main/gpg-signing-key/trace-public-key.asc).

---

## Quick start

1. In GT7, make sure telemetry broadcasting is available (it's on by default while a session/menu is active — no separate settings toggle needed).
2. Launch `gt7telem` (or run the source/binary).
3. Pick **Live Dashboard**, **Lap Analyst**, or **Race Analyst** from the menu.
4. Enter your console's IP in the Dashboard field and hit Enter — it's remembered for next time.
5. Recorded laps save to `~/TRACE/laps`. The one exception is a standalone .exe/binary unzipped into a folder you can write to — that stays portable and keeps a `laps/` folder next to the executable. (Chocolatey/WinGet installs and the macOS `.app` always use `~/TRACE/laps`, so a package upgrade can't take your laps with it.) To move it, edit `LAPS_FOLDER` in `settings.json` — there's no in-app control for it.

Find your console's IP: **Settings → Network → View Connection Status** on your PS4/PS5. Your PC and console need to be on the same local network.

---

## How it works

TRACE talks directly to the console for all core telemetry — no server, no browser, no cloud involved in reading your live data:

- A UDP **heartbeat** (`"C"`) is sent to `<console IP>:33739` roughly once a second, requesting GT7's fullest telemetry packet (the "extended" B + ~ + C fields — motion data, filtered inputs, and energy recovery all in one).
- GT7 streams packets back to your PC on port `33740`.
- Each packet is decrypted with Salsa20 and unpacked into a `Telemetry` snapshot — the protocol details this library relies on were reverse-engineered by [Bornhall](https://github.com/Bornhall/gt7telemetry) (see [Credits](#credits)).
- Because TRACE always requests the extended packet, you get motion/sway/heave/surge and filtered-input data automatically — there's no separate "heartbeat type" setting to configure.
- Settings (last-used IP, sample rate, known-good IPs, and the analytics, update-check, notification, voice-alert and top-lap-ghost switches) persist to a `settings.json`, so there's nothing to reconfigure between sessions. It lives in `~/.gt7telem/`, which survives `pip install --upgrade` and package-manager upgrades — except for a standalone .exe/binary unzipped into a folder you can write to, which keeps it next to the executable so it stays portable.

The exceptions are the optional leaderboard and the Dashboard's top-lap ghost (the optional Prometheus metrics endpoint is separate again: it is a local server, not something TRACE sends anywhere): submitting, browsing the Top-10, downloading a ghost lap, or loading the consensus line talks to a Supabase backend over HTTPS, and so does the Dashboard's one-off top-lap fetch (see below). Two more things talk to the network, both only when you ask: **Share lap link** (below) and, if you turn on the optional local AI wording on a PC, the one-time download of the model and runtime from their official hosts. Nothing about your live session is ever sent unless you press "Submit to Leaderboard" or "Share lap link."

---

## Race Engineer

A voice in your ear for the whole race. Before the start it plans your stops from races you've recorded. During the race it calls them, watches fuel and pace, and changes the plan when things change. Afterwards it says what cost you time and one thing to fix.

It has only been run on made-up races so far, **never on a real console**. If a call sounds wrong, please [open an issue](https://github.com/ransh2014/gt7telemtrace/issues), with the race recording if you can.

### Your first race with it

1. Make sure `VOICE ALERTS` is ticked in the Dashboard header so it can speak. It uses a voice already on your computer or phone and downloads nothing.
2. Just race, and it works from what it sees. It asks whether tyre wear is on (`WEAR: YES` or `WEAR: NO`), and after lap 1 it knows whether fuel is being used.
3. Mandatory stops, required compounds or a timed race? GT7 doesn't send those. Press **ASK / MORE** on the Dashboard's engineer strip, open **STRATEGY PLANNER**, fill them in (the Dashboard asks for a timed race's length by itself; here it is laps `0` and the minutes) and press **PLAN THE RACE**. The live engineer picks them up within a few seconds, even during a race. **USE TIMED PIT STOPS** fills in the pit numbers from your own stops at that track.
4. To see the best three strategies before you start, press **ADD RECORDED RACE** first and pick one in this car at this track. Type the compound of each stint, press **SET**, then **PLAN THE RACE**.

It takes it that you start on mediums. If not, set `"ENGINEER_COMPOUND"` in `settings.json`.

`gt7telem-tools strategy` does the planning from a terminal, and on Android it is the same page.

### Asking it things

| How | What |
|---|---|
| **High beams** | 2 flashes "what if I box now", 3 "when do I box", 4 "new tyres are on" (TRACE normally sees that itself), 5 "I'm boxing this lap" (5 again takes it back). Change them in **ENGINEER SETUP**, which also shows how many flashes TRACE saw |
| **Voice** | Press `TALK`, then say "last lap", "what position am I", "tyre temps", "how is my pace", "what if I box now", "can I stretch two laps", "can I stay out" or "what should I practise". On a PC this needs Windows |
| **Keys** | `F2` fuel, `F3` laps, `F4` box, `F7` mute, `F8` talk, `F9` repeat. They work while another window has focus. On a Mac keyboard hold `fn`; on Linux with Wayland a TRACE window needs focus |
| **Controller** | Plugged into the PC (Windows or Linux): button 1 talk, 2 repeat, 3 mute. Paired to the phone: A talk, B repeat, X mute |
| **Buttons** | **ASK / MORE** on the Dashboard's engineer strip opens a window with everything above and more. Tick *All buttons on the Dashboard* there if you'd rather have them on the main screen |

### What it tells you

- **Pit stops.** When to box, how much fuel and which tyres. It also counts the fuel in, says go when there's enough and warns you about cold tyres.
- **Fuel.** When to save and by how much, and near the end, when you have some to spare.
- **Your driving**. "Two tenths up" against your best lap (in a race only when chatty), a tip just before a corner that cost you time on two of the last three laps, and what a spin, a lock-up or going off cost.
- **Tyres**. About how many good laps are left. This is always an estimate, from your lap times.
- **Long races**. An update every hour and a break reminder every two hours.
- **When it gets messy**. If mistakes pile up, your laps go all over the place or you keep restarting, it says one calm thing and then holds back its driving tips for two laps. If it carries on, it suggests a break. It only looks at your driving: it can't know how you feel. Ask **HOW AM I DOING?** any time.
- **After the race.** A debrief with the stops, fuel saving and mistakes priced, and one thing to fix.

It learns your pit stops: every real one is timed (pit loss, refuel rate, tyre change, limiter speed), remembered per track in `pit_stops.json` and used from then on. Untick **LEARN MY PIT STOPS** if a race has different pit rules. A stop is recognised by the pit limiter (80 km/h, or the speed learned at that track) followed by standing still, or by fuel going in.

### ENGINEER SETUP

Open it from **ASK / MORE**.

| Tab | What's in it |
|---|---|
| **FLASHES** | What 2 to 5 high beam flashes do, with a live tester |
| **COACHING** | *Corner trainer*: pick a turn and hear every lap whether you took it better or worse. *Target time*: how far off you are and which corner has the time. *Qualifying mode*: your time at the line, whether to go again and when fuel is running out |
| **VOICE** | Personality (standard, chill, hype or strict), which voice, its speed and volume, and a test button |
| **LINES** | Rewrite what it says in any situation. A line that can't be used falls back to the original |
| **SWITCHES** | Turn each extra on or off |

**RACE SCREEN**, also under **ASK / MORE**, shows the next stop, fuel, delta, laps left and the last call in very large type. **Driver** on the launcher has your level and badges, counted from your saved laps.

How much it talks is `"ENGINEER_CHATTINESS"` in `settings.json`: `quiet`, `normal` or `chatty`.

### What it can't know

GT7 sends no tyre wear, tyre compound, gaps to rivals or weather. So tyre life is estimated, the tyres you start on come from your settings, and it never guesses about other cars or rain. Two more things to know:

- **Places.** Some races send your live position, others only your grid slot. If your position doesn't change by itself, tap **PLACE +1** or **PLACE -1**, or set a flash to do it.
- **Qualifying.** GT7 doesn't say when you're qualifying, so you switch qualifying mode on and off yourself.

## Lap and race reviews

Load a lap in the Lap Analyst (or press **REVIEW LAST LAP** on the Dashboard) and you get the answer first: how far off your best you were, up to three places that cost it, what went well and one thing to do next lap. Every graph is still there under **FULL DATA**. It compares with your fastest other saved lap in that car at that track, or with Lap B if you load one.

- **Watch it**: click a corner to see you against your best through it in slow motion, with speed and pedals.
- **Real corners**: on 94 layouts the corners have GT7's own numbers, and the famous ones their names. The road's edges are drawn on 119, so you can see how wide you were.
- **Against a faster driver**: tick **I'm watching a replay** under **MORE** on the Dashboard, play a replay in GT7 (the fastest one on a time trial board, say), then load that lap as **lap B** from the track's `replays` folder. It never counts as one of yours.
- **Races**: the Race Analyst opens the same way, with your mistakes, the corner that cost you most, what the stops cost, your best stint and one thing to fix.
- **Your perfect lap**: your best corners put together (the Theoretical tab's own maths) and which corner to nail first.
- **Read it out**: two spoken lines after each saved practice lap, or on demand. Switch it off in **ENGINEER SETUP**.
- **Progress** (launcher): how much quicker you are than your first day at each track, corners fixed since then and what to work on.
- **Save picture**: the review as a PNG to send to someone.

## Setup Lab

Tuning without guessing: one change, a few laps, keep it or put it back. Open it from **ASK / MORE** on the Dashboard.

1. Tick **AUTO LAP** on the Dashboard so every lap is saved. Use a time trial, or a race with tyre wear and fuel off, so only the setup changes. Warm up first.
2. Pick the car and track, check the driven wheels and untick anything the car can't adjust, then press **START** and drive three normal laps.
3. It works out what the car does wrong (pushing wide, the rear stepping out, wheelspin, locking the fronts, hitting the ground) and gives you one change to make in GT7. Make it, press **I'VE CHANGED IT** and drive three more laps.
4. It compares the two sets of laps and says keep it or put it back. If it's too close to call it asks for two more laps.

Laps with a big mistake are left out, and you can close the window and carry on later. **GT7 doesn't send the car's settings**, so every change is relative ("1 softer than now") and you make it yourself. What to try comes from community tuning guides, which don't always agree, so the lap times decide. A few laps can still mislead: treat "it's close" as exactly that.

## Garage

**Garage** on the launcher has a page for every car you've driven: kilometres, laps, races, best lap at each track and a short story about you and the car. Add your own photo and save the page as a picture to share. Photos stay on your PC or phone.

**CAR FINDER** ranks your cars at each track by best lap and says when a car has only done a few laps there. If you've driven the same cars at several tracks, it can also suggest one you haven't tried at this track yet, with an estimated time.

---

## Privacy & analytics

TRACE sends a small anonymous usage ping (which tool launched, TRACE version, OS, a timestamp — five fields, nothing else) each time you open Live Dashboard, Lap Analyst, or Race Analyst (the Android app sends the same five fields, with the OS reported as `android`). It's **on by default** and helps decide where to spend limited development time; it never includes telemetry content, lap data, PSN name, or IP.

Turn it off any time: **Live Dashboard → `SHARE USAGE DATA` checkbox** (in the header's Preferences row) — the setting applies to all three tools since they share the same `settings.json`.

The Launcher also checks GitHub's public releases API for a newer version on startup, so it can show `current` or `update available` next to the version. That request goes to GitHub, not to this project's database, and carries no version, ID or usage data (just a fixed `TRACE-updater` label) — though GitHub can see your IP, as with any web request. It's **on by default**; untick **Live Dashboard → `CHECK FOR UPDATES`** (right beside `SHARE USAGE DATA`) to turn it off from then on — no need to edit `settings.json`. Tick **`Ignore update checks`** on the Launcher to switch it off. The Android app does the same check, with the same checkbox.

The Live Dashboard's **top-lap ghost** makes one read-only request to the leaderboard database once your car and track have both been known and unchanged for a few seconds in a run (and once more for each new car/track you switch to): it asks for the single fastest public lap for that exact car and track so it can show your live gap. The request carries only the car and track names — no account, PSN name, lap or telemetry data — and stays silent if you're offline or no lap exists. Untick **`TOP-LAP GHOST`** and the Dashboard makes no leaderboard requests at all.

**Track auto-detect** reads a shared list of known start points (layout name, start position and heading) once on launch, and keeps what it learns on your PC or phone in `track_fingerprints.json`. With **`SHARE USAGE DATA`** on, a newly learned start point (layout name, start position and heading in game-world coordinates, and lap length) is also shared to that list; nothing about you, your car or your lap time is sent. Untick it and nothing is shared.

The optional **web dashboard** (off by default) sends nothing anywhere either: it serves a page and live gauges from a small web server on your own PC (port 8080, `127.0.0.1` until you tick **`ALLOW REMOTE (WEB UI)`**, then reachable by other devices on your local network that enter the 6-digit code shown in the Dashboard or scan its QR; the code is kept in memory only, and a remembered device is stored only as a hash in `devices.json`). Everything it shows comes from the telemetry already on your PC, it is read-only, and it makes no request to the internet.

The optional **metrics export** (off by default) isn't data sent anywhere: it only serves live gauges from a small web server on your own PC (`127.0.0.1`, port 9109). Ticking **`ALLOW REMOTE (METRICS)`** makes that server reachable by other devices on your local network, with no password, so only do it on a network you trust.

Submitting a lap to the leaderboard is a separate, always-explicit opt-in (a button you press). A signed-in submission also carries your anonymous account ID (the database needs it to attach the lap to an account; it isn't shown publicly). The optional free account only ever stores a display name and that anonymous ID — no email, no password. If a submission is rejected because your login has expired, TRACE sends your stored refresh token to the same database to renew it and retries once — only during a submission you started, never in the background.

**Share lap link** is a third explicit opt-in. It shows a confirmation first and uploads nothing until you say yes. It sends the car, track and lap time plus a compact trace of that one lap (at most 3,000 points of time, position, speed, throttle and brake) and your anonymous account ID, which is never shown on the page. The lap is deleted after 90 days or when you press **Delete shared lap**; the link is unlisted and the page is not indexed by search engines.

The race engineer's **TALK** button listens for a few seconds, only when you press it. On Windows the built-in recogniser runs on your PC. On Android TRACE asks for the microphone and uses the phone's on-device recogniser where there is one; on older phones it asks the phone's speech service to work offline, which that service decides. TRACE stores and sends no audio.

**Setup Lab, Garage, reviews, driver level, your own engineer lines and learned pit stops** never leave your PC. They are worked out from your saved laps and kept in small files next to `settings.json`, and garage photos are copied to a `garage` folder there. A review, card or photo goes nowhere unless you save the picture and send it yourself. **Backups** go only to the folder you pick; if that folder belongs to OneDrive, Google Drive or Dropbox, their app uploads it, not TRACE.

The local AI wording (PC or TRACE AI on Android) never sends your laps anywhere: the model runs on your own device and answers over a loopback connection to `127.0.0.1`.

Full disclosure of exactly what's sent for all of these: **[gt7trace.netlify.app/privacy.html](https://gt7trace.netlify.app/privacy.html)**

---

## Public data API

```python
import gt7telem

gt7telem.set_ip("192.168.1.X")
gt7telem.wait_for_connection()

snap = gt7telem.get_snapshot()
print(gt7telem.get_car_name(snap.get("car_id")))
print(gt7telem.get_diagnostics())   # dict of heartbeat / packet / decrypt counters
print(gt7telem.get_last_error())    # one-line explanation when not connected, else None
```

See `gt7telem.__all__` for the full list of exported functions (`get_snapshot`, `set_car`, `set_track`, `get_diagnostics`, `get_car_name`, `get_track_name`, `all_track_names`, settings persistence, and more). The GUI apps (`dashboard`, `lap_analyst`, `race_analyst`) are available as submodules for anyone building on top of TRACE directly:

```python
from gt7telem import dashboard
dashboard.App().mainloop()
```

---

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| "Can't send heartbeat to `<ip>`:33739" | Wrong console IP, or PC/console aren't on the same network |
| Heartbeats sending but nothing comes back | Firewall is blocking inbound UDP on port `33740` — allow it for Python/the TRACE executable |
| Packets arriving but not decrypting | Something else is bound to port 33740, an unexpected console/game version, or a mid-stream corrupt packet (usually self-resolves) |
| The race engineer is silent | Check `VOICE ALERTS` is ticked and that it isn't muted (`F7`), and press **TEST THE VOICE** in ENGINEER SETUP. In a race it stays quiet while you brake and corner |
| High beam flashes do nothing | Open ENGINEER SETUP and flash: it shows how many it saw. Flash quickly, at least twice, in a car whose lights work |
| `TALK` doesn't hear you | On a PC it needs Windows with an English speech recogniser and a microphone. The keys, buttons and high beams do the same job |
| The engineer plans a timed race wrongly | Set laps `0` and the race minutes in **STRATEGY PLANNER**, then press **PLAN THE RACE** |
| A module named `gt7telem` already exists | You (or another package) installed an unrelated `gt7telem`; run `pip show gt7telem` to check before installing |
| Car/track shows as a blank name | The ID isn't in the local database yet — run `gt7telem-add-car` / `gt7telem-add-track`, or wait for the next scheduled DB refresh |
| Race or lap saved as incomplete / recording stops partway | The PC went to sleep or hibernated, which stops packets. The Dashboard's **KEEP AWAKE** switch (on by default) keeps Windows, macOS and Linux awake the whole time it's open and lets go when you close it, and the Android app holds the phone awake the same way. That can't stop a closed lid or a manual Sleep/Hibernate, so don't close the lid mid-race |
| Web UI: the phone can't open the address | Tick **`ALLOW REMOTE (WEB UI)`** next to `WEB UI` (without it the page is reachable from this PC only), and make sure the phone is on the same Wi-Fi as the PC (not a guest network with client isolation). The first time, Windows asks whether to let TRACE/Python through the firewall: allow it on **Private networks**. If you missed the prompt, allow the app (or TCP port 8080) in Windows Defender Firewall. Use the address shown in the Dashboard (a `192.168.x.x` style IP), not `localhost` |
| Web UI: `failed to start` in the log | Port 8080 is busy (another app, or the website dev server) or the `websockets` package is missing. Close whatever uses the port, or set `WEBUI_PORT` in `settings.json`; for a missing package run `pip install websockets` |
| Endurance / timed race wasn't recorded or saved | GT7 doesn't send how long a timed race is, so answer the bar on top of the Dashboard: **30 MIN**, **60 MIN** or your own, from 1 minute to 24 hours. TRACE then records from the start and saves when you cross the line after time is up. No bar, or you missed it? Press **Record Race** yourself. Keep the Dashboard open for the whole race: the recording stays in memory until it stops |

Live connection diagnostics (heartbeat count, packet loss, last error) are always visible in the Dashboard, and available programmatically via `gt7telem.get_diagnostics()`.

---

## Contributing

Issues and PRs are welcome — see [CONTRIBUTING.md](https://github.com/ransh2014/gt7telemtrace/blob/main/CONTRIBUTING.md) for the quick version (dev setup, where the GUI code lives, and how the car/track databases get refreshed).

---

## Credits

TRACE stands on the shoulders of people who did the hard, unglamorous work this project depends on:

- **[Bornhall](https://github.com/Bornhall/gt7telemetry)** — reverse-engineered GT7's UDP telemetry protocol, including the Salsa20 decryption key and full packet byte structure. Every telemetry value TRACE reads comes from this work.
- **[ddm999](https://github.com/ddm999/gt7info)** — maintains [gt7info](https://ddm999.github.io/gt7info/), the community car and track database that resolves every car/track ID to a real name shown anywhere in TRACE.
- **[GT7 Datalogger](https://github.com/jbhoorasingh/gt7-datalogger-track-data)** — the surveyed track edges and corner positions behind the real corner numbers and the road on the map (CC0). Where nobody has surveyed a layout, its shape comes from [gt-telemetry](https://github.com/zetetos/gt-telemetry)'s recorded laps (MIT).
- **[Meta](https://www.llama.com/llama3_2/license/)** — Llama 3.2 1B Instruct, the model behind the optional local AI wording (see [Local AI wording](#local-ai-wording-optional-off-by-default)). **Built with Llama.** Llama 3.2 is licensed under the Llama 3.2 Community License and is copyright (c) Meta Platforms, Inc. All rights reserved. The model is downloaded from its official host (PC) or bundled in the TRACE AI APK; it is not part of this repository's MIT licence.
- **[llama.cpp](https://github.com/ggml-org/llama.cpp)** — the MIT-licensed `llama-server` that runs the model.
- **[MacManley](https://github.com/MacManley/gt7-udp)** and **[Nenkai](https://github.com/Nenkai/PDTools)** — the community packet documentation `udp.py` cross-references for the per-version packet lengths (A/B/~/C) and the extended-field byte offsets.

Full writeup and credits: **[gt7trace.netlify.app/about.html](https://gt7trace.netlify.app/about.html)**.

## License

MIT — see [LICENSE](https://github.com/ransh2014/gt7telemtrace/blob/main/LICENSE).

The fonts bundled with TRACE (Anton, Sora, Manrope and JetBrains Mono, the same ones the website uses) are licensed under the [SIL Open Font License 1.1](https://github.com/ransh2014/gt7telemtrace/blob/main/src/gt7telem/look/fonts/OFL.txt); they are loaded for TRACE only and never installed on your system.

## Support

TRACE is free and always will be. If it's improved your GT7 sessions, a coffee is appreciated: **[ko-fi.com/ransh](https://ko-fi.com/ransh)**.

## Status

Won't be around much for the next few months, so replies and updates may be slow. TRACE will still be here when I'm back.
