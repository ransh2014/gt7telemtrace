TRACE — GT7 Telemetry Suite (Python source)
=============================================

This is the plain Python source for TRACE — no pip install needed. It offers to
get the libraries it needs the first time you run it.

REQUIREMENTS
------------
Python 3.10 or newer.

SETUP
-----
1. Run TRACE from THIS folder (the one containing requirements.txt,
   launcher.py, and the gt7telem/ folder):

       python launcher.py          (python3 on macOS and Linux)

   The first time, it lists the libraries it needs and asks before it
   downloads them. They go into a "packages" folder in here, not into your own
   Python, and take about 250 MB. After that it just opens. Delete the folder
   and they are gone.

   Would you rather install them yourself?

       pip install -r requirements.txt

   This opens the TRACE menu — pick Live Dashboard, Lap Analyst, or Race
   Analyst. (The Track Map isn't a separate menu entry; it's a live panel
   inside the Live Dashboard.)

WHAT'S INSIDE
-------------
launcher.py       Entry point you actually run — asks to install missing
                  libraries, then opens gt7telem/launcher.py. It's kept at the top level so
                  `python launcher.py` works with no extra setup.

gt7telem/         The TRACE package itself (same source that ships on
                  PyPI as `gt7tracetelem`). Its files use relative
                  imports between each other, which is why launcher.py
                  is a wrapper rather than living inside this folder.

  In the main folder: launcher.py (the menu), car_ids.csv and course_ids.csv (the car and track
  lists) and moved.py (keeps older scripts that say `import gt7telem.udp` working).

  config.py         Settings persistence (IP, laps folder, sample rate,
                    analytics opt-out, update-check, notification, voice-alert and
                    top-lap-ghost switches, Prometheus metrics and web UI opt-ins and their remote-access opt-ins)
  headless.py       gt7telem-serve: the engine and the web dashboard with no window,
                    for a server, Raspberry Pi or Docker
  cli.py            gt7telem-tools: the analysis tools from the command line

  windows/          The windows you see: the Live Dashboard, both analysts and everything they open.
    backup_ui.py      The Backup Laps window opened from the launcher
    dashboard.py      Live telemetry dashboard (includes the Track Map panel
                      and the RECORD_RATE_OPTIONS list, if you want to add
                      your own recording sample rates)
    driver_ui.py      The Driver window on the launcher
    engineer_panel.py The big-text RACE ENGINEER block on the Live Dashboard
    engineer_setup.py ENGINEER SETUP window: high beam flashes, coaching, the voice,
                      your own lines and switches
    extras_ui.py      The Dashboard's MORE window: units, shift beep, sounds, goal
    garage_ui.py      The Garage window on the launcher
    lap_analyst.py    Lap analysis — 21 chart groups, A/B compare, replay,
                      CSV export, micro-sector heatmap, track boundary
                      overlay, leaderboard/ghost/consensus panel
    paddock_ui.py     The Paddock window on the launcher: cheat sheets, challenges, last week,
                      hall of shame, money and colours
    planner_ui.py     STRATEGY PLANNER window: recorded races to the top three strategies
    race_analyst.py   Race analysis — 17 chart groups, race-oriented (incl. per-lap
                      Corners and a Consistency report), race card PNG
    race_screen.py    RACE SCREEN: next stop, fuel, delta and laps left in huge type
    review_ui.py      The review screens, the slow-motion corner view and the
                      Progress window
    setup_lab_ui.py   The Setup Lab window
    video_ui.py       The Tk dialog for the video overlay export

  analysis/         Everything that works something out from your laps: charts, corners, coaching, setups, dyno, reviews, exports.
    analysis_tools.py The ANALYSIS TOOLS buttons' reports in the Lap and Race Analyst (coach,
                      setup advisor, driver DNA, practice plan, validation, dyno compare)
    cheatsheet.py     Track cheat sheet: gear, braking point and slowest speed for each corner
    chassis_events.py Where on a lap the car locked a wheel, spun the rears,
                      bottomed out or hit a kerb (the Timeline chart group)
    coach.py          Corner-by-corner driving coach: one plain-English tip per costly
                      corner vs your reference lap, spoken before those corners on the
                      next lap through voice.py (VOICE ALERTS switch)
    consistency.py    Lap-time spread, trend and 0-100 consistency score (Race
                      Analyst Consistency tab)
    corners.py        Corner detection and per-corner analysis (the Corners chart
                      group in Lap Analyst)
    driver_dna.py     Driver DNA: five style traits, history over weeks, share-code compare
    dyno.py           Dyno & Tune: power/torque curve, gearbox, shift points and tuning
                      hints rebuilt from one lap (Dyno & Tune chart group in Lap Analyst)
    dyno_compare.py   Car-vs-car power overlay and final-drive advice
    engineer.py       Race engineer: pit window, undercut / overcut maths, live "box" calls
                      and a simulated finishing position
    lap_charts.py     The Lap Analyst's lap loading and its 21 chart groups, with no tkinter -- the
                      Tk window and the terminal UI both draw from this one module
    motec.py          MoTeC i2 export: a saved lap as a .ld data file
    planner.py        Practice planner: the corners worth drilling, a target for each,
                      progress between sessions
    race_charts.py    The Race Analyst's race loading and chart code, 17 groups (no tkinter either)
    replay3d.py       3D lap replay as one offline HTML file (speed-coloured line, ghost,
                      synced inputs) plus a GIF export
    reviews.py        Lap, race and progress reviews in plain words: what cost time
                      and one thing to do about it
    shame.py          Hall of shame: spins, crashes, trips to the grass, the cursed corner
    setup_advisor.py  Understeer / oversteer / wheelspin / lock-up / bottoming-out from one
                      lap, with setup fixes to try, and an A/B check of a setup change
    setup_lab.py      Setup Lab: one tuning change at a time, keep it or put it back
    theoretical.py    Theoretical best lap: stitches the fastest micro-sectors of
                      your laps (Theoretical chart group in Lap Analyst)
    validate.py       Lap validation: teleports, shortcuts, impossible data, wall hits
    videosync.py      Video sync: burns a lap's HUD into a gameplay video (needs ffmpeg, optional)

  laps/             Your saved laps: records, stars, deleted laps, backups, the garage, levels and streaks.
    backup.py         Backups of your laps: the folder, the automatic backup and
                      putting one back without overwriting anything
    challenge.py      Challenges: a lap as a small .tracelap file, and the lap you are chasing
    driver_level.py   Driver level and badges, counted from your saved laps
    garage.py         Garage: every car you've driven, and the car finder
    habits.py         Today's goal, days in a row, and what you drove on this day
    lapbook.py        Starred laps, recent laps, and deleted laps, which wait 30
                      days before they are really gone
    lapclean.py       Junk-lap guards (too short / parked / double save) and the
                      duplicate-lap finder (extras move to _duplicates, never deleted)
    money.py          Credits an hour, from the payouts you type in
    records.py        Records table (best lap per car and track from your saved
                      laps) -- the Records link on the launcher menu

    weekly.py         Last week in a few lines

  web/              Pages other devices open: the web dashboard and its passcode, the OBS overlay, the metrics page.
    metrics_server.py Optional Prometheus metrics export (off by default) —
                      exposes speed/rpm/throttle/brake/fuel/lap-time gauges
                      for Grafana or any Prometheus-compatible scraper.
                      Binds to localhost only unless you tick "ALLOW
                      REMOTE (METRICS)" in the Live Dashboard header.
    overlay_page.py   The transparent OBS overlay served at /overlay by the web UI
    qr.py             Tiny built-in QR code encoder for the WEB UI login link
    webui_auth.py     The WEB UI passcode: 6-digit code, one-time QR login link,
                      lockout after wrong tries, remembered devices (devices.json
                      keeps only hashes) and LOG OUT ALL DEVICES
    webui_fonts.py    The website's fonts (Anton, Sora, Manrope, JetBrains Mono;
                      SIL OFL) embedded so the web dashboard works offline
    webui_login.py    The small "enter code" page shown before the passcode
    webui_page.py     The web dashboard's page (HTML/CSS/JS in one string, no CDN)
    webui_server.py   Optional LAN web dashboard (off by default) -- serves a live,
                      read-only gauges page to phones/tablets/PCs on your network
                      (HTTP + WebSocket on one port, default 8080). Localhost only
                      unless you tick "ALLOW REMOTE (WEB UI)" next to WEB UI in the Live
                      Dashboard; other devices then need a 6-digit code (or the
                      Dashboard's QR). Needs the `websockets` package. Nothing
                      leaves your LAN.

  look/             What the windows share: colours, fonts, wording, units, scrolling, pictures to share.
    filedrop.py       Drag lap and race files onto the analysts
    labels.py         Shared UI wording (titles, buttons, preference names) used by
                      every window; the Android app's strings are generated from it.
    poster.py         The race poster: a tall picture of a race
    screenshot.py     The Screenshot button: a clean picture of the Dashboard
    share_card.py     Shared 1200x630 PNG renderer behind the lap card and race card
    theme.py          The website's colours and fonts (Anton, Sora, Manrope,
                      JetBrains Mono) for the desktop windows; the font files
                      themselves (and their SIL OFL licence, OFL.txt) are in gt7telem/look/fonts/
    uiscroll.py       Scrolling for the Lap and Race Analyst windows: side panel,
                      chart area (both ways) and the chart tab row
    units.py          km/h and Celsius, or mph and Fahrenheit, everywhere on screen

  sound/            Spoken alerts, notifications, the shift beep and the cheer.
    notify.py         Desktop toast + sound alerts (new PB, race end); switch it
                      off with NOTIFICATIONS in the Live Dashboard header
    sounds.py         The shift beep and the new best lap sound (off until you
                      switch them on; the cheer is gt7telem/sound/cheer.wav)
    voice.py          Spoken fuel / tyre alerts in the Live Dashboard via the OS
                      voice (Windows SAPI, macOS say, Linux spd-say/espeak);
                      falls back to the notify.py sound. Mute with VOICE ALERTS.

  data/             Car and track lists, and recognising the track.
    add_car.py        CLI tool: add a missing car. Saved to car_ids_local.csv
                      next to settings.json, so it survives upgrades.
                      Run it as:  python -m gt7telem.data.add_car
    add_track.py      CLI tool: add a missing track. Saved to
                      course_ids_local.csv next to settings.json.
                      Run it as:  python -m gt7telem.data.add_track
    cars.py           Car ID -> name lookup (car_ids.csv)
    trackdetect.py    Track auto-detect: learns each layout's start-line position +
                      heading (and lap length) and suggests the track for you to confirm
    trackshape.py     What each layout looks like: tells the layout from a lap's shape,
                      real corner numbers and names, the road's edges
                      (from track_shapes.json.gz)
    tracks.py         Track ID -> name lookup (course_ids.csv), plus track
                      boundary extraction from a lap's GPS trace

  online/           The only parts that go online: leaderboard, ghost, share links, groups, sign-in, usage data, update check.
    analytics.py      Anonymous usage ping (on by default) — see
                      gt7trace.netlify.app/privacy.html for exactly what it
                      sends. Turn off with the SHARE USAGE DATA checkbox
                      in the Live Dashboard.
    auth.py           Optional free account — Supabase anonymous sign-in,
                      display name only, no email or password
    ghost.py          Live gap to the leaderboard's fastest lap in the Live Dashboard
                      (one read-only request per car and track; TOP-LAP GHOST switch)
    groups.py         Friends groups, weekly challenges and sector boards, shared as
                      pasteable codes (no server)
    leaderboard.py    Global lap leaderboard, ghost-lap download, and
                      consensus racing-line client
    sharelink.py      Share lap link: the opt-in upload of one lap behind a link, and deleting it again
    updates.py        Launcher update check (GitHub latest release, cached, silent on error).

  ai/               The optional local AI wording.
    llm.py            Optional local AI wording: rewords the coach's tips, checked so no number or direction changes
    llm_ui.py         The Tk warning and download dialogs for the local AI wording switch

  raceeng/          Race Engineer (2.0.0): strategy planner (data, model,
                    planner, report) and live voice engineer (live, radio,
                    phrases, voice_out, voice_in, inputs, controller,
                    pits: timed pit stops per track, practice: what to drive,
                    extras: high beams, pit box, push mode, delta, corner tips,
                    drive: trainer, qualifying, target, mistakes, tyre life,
                    personality: chill, hype, strict and your own lines,
                    mood: a calm word when the driving gets messy,
                    commentator: calls a GT7 replay out loud)
  core/             UI-free core shared by the Tk windows and the terminal UI: registry.py
                    (the one list of chart groups and tools), charts.py (headless chart
                    rendering), figspec.py (a chart as plain data), actions.py (exports, notes,
                    leaderboard submit...), recorder.py (lap and
                    race recording), demo.py (the menu's demo), timed.py (timed races), samplelog.py (keeps a long race small in memory) and live.py (the per-frame Live logic)
    keepawake.py      Keeps the PC from idle-sleeping/hibernating (Windows, macOS,
                      Linux) while the Dashboard is open (KEEP AWAKE switch), so
                      races don't end up incomplete; lets go when it closes
    lazyimport.py     Loads pandas and matplotlib only when a chart or report needs
                      them, so the menu and the Dashboard use less memory
    udp.py            UDP capture, Salsa20 decrypt, packet parsing
  tui/              The terminal edition of TRACE (Textual): Live, Laps, Race, Records and
                    Settings. Start it with `python launcher.py tui`. It draws the same
                    chart groups and tools as the windows, from the core/ registry.

WHERE YOUR FILES GO
-------------------
Running from this source download (not the standalone .exe/.app):

  Settings:  ~/.gt7telem/settings.json
  Laps:      ~/TRACE/laps

(`~` is your home folder — C:\Users\<you> on Windows, /home/<you> or
/Users/<you> elsewhere.) To move the laps folder, edit LAPS_FOLDER in
settings.json -- there's no in-app control for it. A standalone .exe/binary
unzipped into a folder you can write to is portable instead and keeps both
next to the executable.

PREFER `python -m gt7telem.launcher` INSTEAD?
----------------------------------------------
That still works too, from this same top-level folder — both invocations
end up calling the same gt7telem.launcher.main(). Use whichever you like.

MORE INFO
---------
Site:    https://gt7trace.netlify.app
GitHub:  https://github.com/ransh2014/gt7telemtrace
PyPI:    https://pypi.org/project/gt7tracetelem/

TRACE is free, open source (MIT), and not affiliated with Polyphony
Digital or Sony Interactive Entertainment.

Linux: if Tk is missing, install it first (Debian/Ubuntu: sudo apt install python3-tk).
Linux: for spoken Dashboard alerts install a speech tool (sudo apt install speech-dispatcher
or espeak-ng); without one TRACE plays the alert sound instead. Windows and macOS need nothing.
