# Development

## Setup

You need Windows, Python 3.11+ and Node.js 22.

```powershell
git clone https://github.com/clockwiz3/poe2-lantern
cd poe2-lantern
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"

cd launcher
npm install
npm run dev
```

`npm run dev` starts the launcher from source. It runs the overlay with the Python from `.venv`
and keeps `config.yaml`, icons, prices and logs in the repository folder (all git-ignored).

## Overlay without the launcher

```powershell
.venv\Scripts\python -m ritual icons     # item icons, once per league
.venv\Scripts\python -m ritual           # run, with readable output in the console
.venv\Scripts\python -m ritual --replay tests\fixtures\open_with_inventory_1440p.png
```

`--replay` reads a full-size screenshot instead of the screen, so you don't need the game.
Set `RITUAL_REPLAY` to the same path to do it through the launcher.

## Layout

```
ritual/            the overlay (Python)
  capture/         screen capture backends: DXGI, WGC, mss
  detect/          window anchors, item grid, icon and rune recognition
  tracker.py       Ritual: what changed in the Favours window and what to show
  seer.py          Nameless Seer: prices of the uniques on offer
  wealth.py        gold and the currency stash tab for the session page
  expedition.py    Expedition: scrolling, the best reward, what to show
  rumours.py       Expedition: tiers of the island rumours on the world map
  route/           Expedition: reads the big map and plans the explosives
  prices/          poe.ninja client and local cache
  overlay/         transparent click-through window (PySide6)
  config/          config.yaml
  events.py        messages to and from the launcher
launcher/          the launcher (Electron + Vue + TypeScript)
  src/main/        window, tray, overlay process, files, session from the game log
  src/preload/     the bridge: everything the window may call
  src/renderer/    the Vue app; src/design/ holds the design tokens, CSS, fonts and icons
packaging/         PyInstaller spec and the Windows smoke test
assets/logo/       logo
scripts/           benchmarks and demo rendering
tests/fixtures/    real screenshots
```

The launcher starts the overlay with `--json` and reads one JSON object per line from its
stdout. It sends `quit`, `refresh`, `snapshot`, `route_reset` or `route {json}` to stdin. When stdin closes, the overlay quits, so a crashed
launcher never leaves it behind.

## Tests

```powershell
.venv\Scripts\python -m ritual icons     # recognition tests are skipped without icons
.venv\Scripts\python -m pytest
cd launcher
npm test
npm run typecheck
```

In CI the tests fail if the icons are missing, so recognition is never skipped there. The icons are
downloaded in the job and cached, because game art does not belong in the repository. To take a fresh
set, change the `icons-v1` cache key in `ci.yml`.

## Explosives route

`ritual/route/reader.py` finds the walls (thin lilac lines) and the icons on a picture 1440 pixels high. Icons grow
with the zoom of the map, so their size gives the zoom. `ground.py` turns the walls into walkable ground. The map is
drawn at an angle, so heights are divided by 0.804 before anything is measured. The wire may bend around
walls any number of times, only its length counts: 128 pixels at zoom 1, measured on real screenshots. The blast
reaches 40% of that in a straight line. `search.py` goes charge by charge and keeps every set of remnants it can
reach, so the plan is the best one for the grid of spots it looks at.

A second picture of the same map is matched by its walls and only brings the placed explosives. The longest wire
between them becomes the range.

## Latency

```powershell
.venv\Scripts\python scripts\bench_capture.py    # capture backends, with Favours open in game
.venv\Scripts\python scripts\latency_report.py   # p50 / p95 / max from logs\latency.jsonl
```

## Installer

```powershell
.venv\Scripts\python -m pip install -e ".[build]"
.venv\Scripts\pyinstaller --noconfirm packaging\engine.spec
cd launcher
npm run dist        # launcher\dist\Lantern-Setup-<version>.exe
```

CI does the same for every pull request and attaches the installer to the run.

## Release

1. Set the version in `launcher/package.json`, `pyproject.toml` and `ritual/__init__.py`, and add a section
   to [CHANGELOG.md](CHANGELOG.md).
2. In Actions open CI, choose *Run workflow* on `main` and tick *Publish a release*.

CI builds the installer, checks it and creates the tag and the release with all files at once. Do not create
releases by hand: installed launchers update from the latest release, and without `latest.yml` in it their
update check fails.

## Before a release

```powershell
python packaging\clean.py         # lists comments, officialese and authoring notes
python packaging\clean.py --fix   # removes the comments
```

CI runs the check on every change, so a release that fails it is never published. Explanations
belong in this file.

## Why it is done this way

- **Installer id.** `appId` in `electron-builder.yml` still says `ritual-overlay`. The installer finds
  the old version by this id, so changing it would leave two programs installed.
- **Grey comparison.** The game draws items without colour when you cannot afford them. Colour
  matching misses those, so items left after the first pass are compared in grey.
- **Nudges.** On other resolutions the grid lands between pixels, and thin icons such as omens lose
  their match. Items that were close are compared again with the grid moved by 2% of a cell.
- **Two interface sizes.** The interface scales with the height of the picture. On screens narrower
  than 16:9 the game may add black bars, so the 16:9 size is searched too.
- **Game in sight.** The screen is captured where the game window is, so a video opened over it would be read too.
  Nothing is read unless the game is the active window or no other window covers it, checked at 40 points before
  and after each capture. So a browser on a second monitor changes nothing. A small window that always
  stays on top while you play is not noticed.
- **Two still frames.** After a change the tracker waits for two equal frames, or it would read
  items that are still fading in.
- **Outlines and tooltips.** Items under a tooltip are remembered, but not outlined. Small
  neighbourhoods are compared, so the mouse cursor alone does not hide an outline.
- **Item descriptions.** The frame line of a description over an empty dark cell looks like a flask
  picture in grey. Items appear only on a reroll, so until then a weak match is ignored in cells
  that were empty or held another item.
- **Item borders.** Uniques have orange ornaments in the first and last corner. They give the size of
  an item before it is recognised, so small pictures are never searched for inside a large unknown one.
- **New items.** When poe.ninja prices an item that has no icon yet, the overlay downloads it in the
  background. Items that leave the list keep their icons.
- **Own item pictures.** `data/anchors/art` holds pictures for items that poe.ninja shows with
  the wrong one.
- **Hidden overlay.** `WDA_EXCLUDEFROMCAPTURE` keeps the outlines out of our own capture. With
  `show_in_screenshots` the game window alone is captured instead.
- **Updates during play.** The launcher does not download while the game runs, because the
  installer is large and the game is online.
- **stdin.** The overlay quits when its stdin closes, so a crashed launcher never leaves it behind.

## Nameless Seer

The Seer uses the same window as ordinary shops. Prices appear only when more than half of the filled
cells have the orange corners of uniques, so other shops stay clean.

- **Every price is shown**, whatever the threshold, because only one item can be taken. The dearest one is
  outlined, `?` marks a unique that was not recognised.
- **Search.** The window is looked for only when the whole screen is captured, twice a second. Between
  those checks nothing extra is captured.
- **Tooltips.** Either of the two window marks is enough to stay open.
- **Launcher.** The offer is not sent there. The latency log has it as `seer`.

## Keyboard

Tab does nothing in the launcher window, and only text fields and lists show a focus frame. Otherwise Chromium
puts frames around whole panels, because it lets Tab focus anything that scrolls.

## Session

`gameLog.ts` finds `Client.txt` and reads new lines every two seconds, `session.ts` turns them into visits. At the
start only the last 16 MB are read, about a week of play.

- **Areas** come from `Generating level 79 area "MapSump" with seed 1`, names from the `[SCENE] Set Source` line after
  it. The same area with the same seed is the same map, so going back into it continues it.
- **Side areas** entered from a map belong to that map. Entered from the hideout they count as a map of their own.
- **Deaths** are `Name has been slain`. The log does not say which character is yours, but everyone else has a
  `has joined the area` line, so those names are skipped.
- **Language.** Only the English text of deaths is known. A hideout whose name has no "Hideout" in it means another
  language, then deaths are not shown.
- **Sessions** are split when the log is silent for an hour. Time between closing and opening the game is not counted.

## Gold and stash

`detect/stash.py` reads the gold under the inventory and the currency tab, `wealth.py` decides when to send them,
`launcher/src/shared/wealth.ts` keeps the checks of the session and turns them into the history on the overview.

- **Place.** Both panels stick to the sides of the screen and scale with its height, so nothing is searched for.
  The tab counts as open when most of its slots hold the pictures they should. This works with any stash skin.
- **Layout.** `data/stash.json` lists the slots as they are on a 2560×1440 screen. Items in the 14 free slots are
  recognised by their icons.
- **Empty or covered.** An empty slot shows a faint picture of its item. A slot with neither a faint nor a bright
  picture is covered, and its last known count stays.
- **Numbers.** An unclear digit makes the whole number unread, never a guess. Below 1008 pixels of height the
  tab is not read, because digits get lost there. Stacks of 1000 and more have not been seen on a screenshot yet.
- **Two equal reads.** Values are sent only when two checks half a second apart agree.
- **History.** A check is kept only if something changed. Changes less than two minutes apart are one stash visit and
  one row, so an orb taken and put back leaves nothing. A visit where only gold changed makes no row, its gold is
  added to the next one. The totals compare the first and the latest check.
- **Prices.** All rows use current prices, so a price change does not look like profit.
- **Limits.** Two currency tabs, or another league in the same session, are taken for the same tab.

Digits for stacks and gold are in `data/anchors/digits_*.png`, ten equal cells from 0 to 9.

## Rune combinations

`data/recipes.json` lists `[runes, reward, count]` for one patch. After a new patch compare it with
the [sources](#sources). The same runes may appear twice with different rewards, then the overlay
shows a range of prices.

Rune pictures are in `data/anchors/runes`, 36×36 pixels cut from a 1440p screenshot. The file name is
the name of the rune. To add one, crop the middle of its tile: the first tile starts at x = 82, the
next ones follow every 54 pixels.

Momentum and Wisdom are not cut from a screenshot. They are drawn from the rune icons of The Hidden Gaming
Lair, scaled to 90% and laid over the tile background. Drawn the same way, the other 31 runes
match their real pictures. Replace the two pictures when a real screenshot turns up.

- **One unknown rune.** If exactly one combination fits the runes that were read, it is used.
- **Tile frames.** `rune_frame_*.png` tell a rune without a picture from the end of the row, so a longer
  combination is never taken for a shorter one.
- **Scrolling.** Rows seen before and now give the distance the list has moved. If no row is shared, it
  is treated as another list, but only after three such reads in a row.
- **Tooltips.** One of the two window marks is enough to stay open. It is also enough to open the list if
  runes are readable next to it. The list closes after three checks with neither mark.
- **Time in the log.** For Expedition it runs from the last look at the screen without the list to the
  first drawn price, so waiting and drawing are included.

## Island rumours

`data/rumours/rumours.json` lists the 20 rumours in English and Russian, their island and tier. `rated` keeps what
each of the `sources` says, in the same order. `tier` is their median, except for the three F ones, which were set by
hand. `boss` is shown after the letter. With `name_only` the boss is shown without a tier: people go to Uhtred for one drop
only, the Depleted Mana Rune for Runeseeker's Call.

- **Finding the panel.** It can be anywhere on the world map, so both ends of its title bar are searched for on the
  whole screen: 30 times a second while the gilded World banner is visible at the top, otherwise twice a second.
  While the panel is open, only the area around it is checked.
- **Reading.** The handwritten font of the game is not available, so each line is compared with the same rumour
  written in similar free fonts, word by word. `python scripts/build_rumours.py` rebuilds these samples in
  `shapes.npz` and prints how well a font it has not seen is read. Run it after changing a text.
- **Not sure.** A line gets `?` when no rumour fits clearly better than the others.
- **Tested on.** Five English rumours from real screenshots. No Russian screenshot yet.

## Threads

`ritual/__init__.py` limits OpenBLAS to one thread. The matrices are small, and with several threads the
overlay waited for a free core while the game used them all.

## Licenses

The code is MIT, so libraries that ship with the app must allow that. GPL ones, such as PyQt6, do not fit.
`packaging/licenses.py` collects the license texts of everything the overlay depends on for the installer.
PySide6 is LGPL: keep its files separate, do not build the overlay with PyInstaller's `--onefile`.

## How it works

```mermaid
flowchart LR
  A[Favours window<br>closed: check a small<br>area, 10 times a second] -->|found| B[Capture only<br>the window]
  B -->|items changed| C[Match icons<br>on the grid]
  C --> D[Look up prices<br>in the local cache]
  D --> E[Draw outlines]
  E --> B
```

The overlay is a Python program (OpenCV, PySide6). The launcher is an Electron + Vue app that
runs it as a child process. The target from reroll to highlight is under 150 ms; every update is
logged, so you can [measure it](#latency).

## config.yaml

Everything on the settings screen is stored in `config.yaml`. A few options live only in the file.

| Key | Meaning |
| --- | --- |
| `thresholds.highlight` | Outline items worth at least this: `10 chaos`, `50 ex`, `0.5 div` |
| `show_currency` | `auto`, `div`, `ex` or `chaos` |
| `watch`, `ignore` | Items to highlight always, or never |
| `league` | `auto` is the current league |
| `refresh_minutes` | How often to update prices, at least 5 |
| `min_listings` | Prices of uniques with fewer listings get a `~` |
| `price_source`, `snapshot_url` | `ninja`, or `snapshot` to read prices from your own JSON address |
| `capture_backend` | `auto`, `dxgi`, `winrt`, `mss` or `window` |
| `show_deferred` | Show prices on deferred items, without an outline and at any price |
| `expedition.enabled`, `expedition.show_currency` | The Expedition module: on or off, and the currency of its prices |
| `expedition.rumours` | Tiers of the island rumours on the world map |
| `show_in_screenshots` | Make the outlines visible to screenshots and recordings. Needs `capture_backend` `auto` or `window` |
| `poll_hz` | How often to look at the screen while the window is closed and open |

## Sources

Prices: [poe.ninja](https://poe.ninja). Rune combinations (patch 1.0.0):
[The Hidden Gaming Lair](https://pathofexile2.th.gl/guides/all-runeshape-combinations) and
[ExileDB](https://exiledb.com/tools/expedition).

## Ground rules

Changes that read game memory, send input to the game or contact game servers are not accepted.
