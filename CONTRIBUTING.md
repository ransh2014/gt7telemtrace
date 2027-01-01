# Contributing to TRACE

Thanks for taking a look — bug reports, small fixes, and car/track database
updates are all welcome.

## Dev setup

```bash
git clone https://github.com/ransh2014/gt7telemtrace.git
cd gt7telemtrace
pip install -e ".[dev]"
gt7telem
```

Run the test suite and linter before opening a PR (CI runs both on every push):

```bash
pytest tests/
ruff check .
```

The tests cover car/track DB lookups, settings persistence, a Salsa20
decrypt+parse round-trip, and the pure logic behind the analysis features
(corners, consistency, share cards, records, theoretical best, ghost, voice) — they don't need a live GT7 session. For anything
touching the GUI apps themselves, the fastest check is still running the
affected tool (`dashboard`, `lap_analyst`, or `race_analyst`) against a live
session or a previously recorded lap.

## Where things live

The package is in folders by what the files do. A new file goes in one of them, never loose in `src/gt7telem/`
(a test checks):

| Folder | What's in it |
|---|---|
| `windows/` | The windows you see: the Live Dashboard, both analysts and everything they open. |
| `analysis/` | Everything that works something out from your laps: charts, corners, coaching, setups, dyno, reviews, exports. |
| `laps/` | Your saved laps: records, stars, deleted laps, backups, the garage, levels and streaks. |
| `web/` | Pages other devices open: the web dashboard and its passcode, the OBS overlay, the metrics page. |
| `look/` | What the windows share: colours, fonts, wording, units, scrolling, pictures to share. |
| `sound/` | Spoken alerts, notifications, the shift beep and the cheer. |
| `data/` | Car and track lists, and recognising the track. |
| `online/` | The only parts that go online: leaderboard, ghost, share links, groups, sign-in, usage data, update check. |
| `ai/` | The optional local AI wording. |
| `core/` | The parts with no window: the GT7 connection, recording, live logic, the list of chart groups and tools |
| `raceeng/` | The race engineer |
| `tui/` | The terminal edition |

`launcher.py`, `cli.py`, `headless.py` and `config.py` stay in the main folder, and so do the two CSV lists, because the
website reads those from GitHub at that address. `moved.py` keeps the old names (`import gt7telem.udp`) working.

- `src/gt7telem/core/udp.py` — heartbeat, packet receive/decrypt, the public
  `get_snapshot()` / `get_diagnostics()` API. Protocol changes belong here.
- `src/gt7telem/windows/dashboard.py`, `lap_analyst.py`, `race_analyst.py` — the
  three Tkinter GUI apps. Each is a single self-contained module by design
  (no shared UI framework) to keep the whole project pip-installable with
  zero extra runtime dependencies. Logic that has no UI lives in small
  tkinter-free modules in the other folders so it can be tested headlessly:
  `corners.py`, `consistency.py`, `theoretical.py`, `dyno.py`, `ghost.py`, `records.py`,
  `voice.py`, `keepawake.py`, `lapclean.py`, `trackdetect.py`, `uiscroll.py`, `theme.py` (the website's colours/fonts; TTFs in `look/fonts/`) and `share_card.py` (the lap/race PNG renderer). Every file in
  `src/gt7telem/` must be listed in `tools/source_readme.txt` (a test checks)
  and on the website's `totalfiles.html`.
- `src/gt7telem/data/cars.py` and `src/gt7telem/data/tracks.py` with `src/gt7telem/car_ids.csv` and
  `course_ids.csv` — ID → name lookups, sourced from
  [ddm999/gt7info](https://ddm999.github.io/gt7info/).
- `add_car.py` / `add_track.py` — CLI helpers for adding a missing ID
  without hand-editing the CSVs. They write `car_ids_local.csv` /
  `course_ids_local.csv` in the per-user settings folder (layered over the
  shipped CSVs), never the installed package. Installed as the
  `gt7telem-add-car` / `gt7telem-add-track` console scripts.
- `leaderboard.py` also owns `PHYSICS_ERA` / `PHYSICS_EPOCH` (currently GT7
  1.71). When a GT7 update changes physics again, bump them there, in
  the website's `leaderboard.html`, and in the `validate_lap_submission` /
  `get_consensus_line` SQL functions.
- `src/gt7telem/look/labels.py` — every piece of UI wording the desktop and Android apps share (window titles, headers, buttons, preference names, card text). Change a label **here**, run `python tools/gen_android_strings.py` (writes `android/app/src/main/res/values/strings.xml`) and use `R.string.<name>` in the Kotlin screen; `tests/test_android_parity.py` fails CI until the two agree. `tools/gen_android_webui.py` likewise copies the desktop web-UI page into the Android assets.
- `android/` — the standalone Android app (Kotlin + Jetpack Compose, built with
  Gradle: `gradlew assembleRelease`). Its packet decoding is checked against golden
  packets made by `android/tools/make_fixtures*.py` from the Python code (the 1.2.0
  tools, the local-AI guard and the share-link payload are checked the same way against
  `golden4.json.gz`: after changing `coach.py`, `setup_advisor.py`, `llm.py`, `sharelink.py`
  and the like, run `python android/tools/make_fixtures4.py`; a test fails if it is stale).
  The app has two product flavours: `lite` (TRACE Lite) and `ai` (TRACE AI, which bundles
  the model; its assets come from `tools/fetch_ai_assets.py`). `ruff` skips this folder. It has its own `car_ids.csv` / `course_ids.csv` copies in
  `android/app/src/main/assets/`, so update those whenever the ones in `src/gt7telem/`
  change. CI builds and signs both APKs (`.github/workflows/build-android.yml`) on every
  `v*` tag. Nothing in this repository is compiled locally for Android.
- `docs/supabase-shared-laps.sql` — the Supabase side of Share lap link. It is run by hand
  in the SQL editor (nothing here applies it); keep it in step with `sharelink.py` and the
  website's `lap.html`.
- `tools/build_source_zip.py` — builds `gt7telem-source.zip`, the "Python
  Source" download. CI runs it on every version tag
  (`.github/workflows/build-source.yml`) and attaches the zip to the GitHub
  Release, like the binaries; the website's download buttons link to the
  latest release, so nothing is copied to the site by hand. To try it locally:
  `python tools/build_source_zip.py -o gt7telem-source.zip`.

## Reporting a bug

Please include:
- What you were doing (Dashboard / Lap Analyst / Race Analyst, and which
  action)
- The output of `gt7telem.get_diagnostics()` if it's a connection issue
- Your OS and how you installed TRACE (pip, from source, or the standalone
  binary)

## Updating the car/track database

If a car or track shows up with a blank name, it's likely missing from
`car_ids.csv` / `course_ids.csv`. Run `add_car.py` / `add_track.py` locally
to add it (saved to your settings folder, so it survives upgrades), or open an issue with the ID and the in-game name so it can be
added to the next scheduled refresh.

## Pull requests

Keep PRs focused — one fix or one feature per PR is easier to review than a
batch of unrelated changes.

Release checklist (all four, every time — items 2 and 3 have both been
missed before, leaving released versions undocumented and the source
download a release behind):

1. Bump `version` in `pyproject.toml` **and** `__version__` in
   `src/gt7telem/__init__.py` together — the two have drifted apart twice.
2. Add a `## [X.Y.Z] - YYYY-MM-DD` section to `CHANGELOG.md`, even for a
   version-only bump (say so explicitly). `pyproject.toml`'s `Changelog`
   URL points here, so a missing entry means PyPI links to a file that
   never mentions the version being served.
3. CI builds the binaries, the APK and the source zip on the tag and
   attaches them to the GitHub Release; the website links to the latest
   release, so no files are copied to the site. Check the release has all of
   `gt7telem-windows.zip`, `gt7telem-macos.zip`, `gt7telem-linux.zip` (+ `.asc`),
   `gt7telem-source.zip` and `gt7telem-android.apk` — the same names every
   time, since the site links to them by name.
4. Check the package managers picked the release up: the Chocolatey and
   WinGet workflows in `.github/workflows/` run on the tag push (WinGet
   skips itself until its first manifest is merged upstream), and the
   Homebrew and Scoop taps — which live outside this repo — poll every 6h
   and will fail loudly rather than committing a bad hash.

CI runs `pytest` and `ruff check .` on every PR — make sure both pass
locally first. Pushing a `vX.Y.Z` tag on `main` (after merging a version
bump) triggers an automatic build + PyPI publish via GitHub Actions.
