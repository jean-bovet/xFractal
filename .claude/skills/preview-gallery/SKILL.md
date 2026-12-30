---
name: preview-gallery
description: "show me the screens", "check this branch visually", "regenerate the gallery": render every xFractal screen light and dark with scripts/snapshot-gallery.sh and open the preview gallery.
argument-hint: [--only pattern]
allowed-tools: Read, Glob, Grep, Bash
---

# /preview-gallery: every screen, rendered light and dark, on one page

**The app has no `#Preview`.** Every screen is a named *scenario* in the test target, and one snapshot-test run
renders them all, light and dark, into PNGs that `scripts/preview-gallery.py` assembles into one HTML page
(gitignored, regenerated on demand): one card per scenario, light on the left, dark on the right.

The scenario list is the one source: no `#Preview`, nothing shipped in the app. Spot checks use `--only`, never
Xcode's canvas.

**When it runs.** `/develop`'s step gates never render the gallery: a step that adds or changes scenarios only
checks that they compile. Its landing gate shows Jean the scenarios a change of look touches; `/testflight` renders every scenario. Spot checks outside `/develop` may still use `--only`.

xFractal: `xFractal.xcodeproj` (checked in; the script builds it as it is),
scheme `xFractal-iOS`, hosted unit-test target `xFractalGalleryTests` (`GalleryTests/`). Files: `GalleryFixtures.swift` (every
scenario's seeded state, journal, sheet, scroll and size, defined once), `GalleryScenarios.swift` (the list, built from the
fixtures), `GalleryHarness.swift` (mount, readiness, capture, validation), `SnapshotGalleryTests.swift` (the render test) and
`GalleryScenarioTests.swift` (plain tests of the harness, run with every gallery run). Output: `previews/iphone/en/` (gitignored; one folder per device and language, and one page at the top, `previews/index.html`). Groups:
Board, Controls, iPhone Duo · inner display. Test region: `US` (the default; every pass of the gallery and of the Mac
window uses it in English). There is no approved visual spec: read the cards and judge. The plan and its
outcome (measurements, thresholds, findings) are in `planning/gallery-scenarios-plan.md`. `GalleryTests/` is the iOS test target;
`Tests/` stays the macOS logic tests.

**English only, in every repo**, whatever languages the app ships (`-testLanguage en -testRegion <region>`). The
region is a repo fact: `US` by default; a repo whose users read another region's dates, numbers and currency (`CH`)
names it in its app section, and every pass of its gallery uses it. The gallery
checks layout and appearance; translations are checked by the repo's catalog tests, not by screenshots. Never add
a full language pass to the gallery. Two exceptions share one `--lang` option of the gallery scripts, always with
`--only`, each language into its own folder (`previews/<platform>/fr/`):
- **App Store screenshots**: a repo whose store pages show the app in each store language renders the slides'
  captures per language, used by `/app-store-screenshots`.
- **Review runs**, on request only (never part of the gate): a translation can be complete and still not **fit**
  (truncation, overflow), and a right-to-left language (Hebrew, Arabic) must read right to left. The repo lists a
  **review set** (the store captures plus the screens whose words or direction the catalog changes) and renders it
  with `--only "<the review set>" --lang <languages>`; the scripts refuse `--lang` for a language other than English
  without `--only`. Read the result as a contact sheet per language. A string that does not fit: shorten the
  string in the catalog, never the layout.
  A repo without store captures per language may offer the review run as its own option instead (a right-to-left
  review pass, say `--review-lang <lang>`, in that language's region), under the same rules: `--only` required, no
  import, page or check, and its output outside `previews/` (a build folder such as `.build/rtl-review/<lang>/`,
  emptied first, never checked in). xFractal has store captures per language, so its review runs use `--lang`.
The gallery page that counts, its gate and `CHECK OK [en]` stay English.
xFractal: `--lang fr,de,it,es,pt-BR,ja,tr,ar,he` on `scripts/snapshot-gallery.sh` and `scripts/snapshot-mac.sh`
renders into `previews/iphone/<lang>/` (`previews/ipad/<lang>/`, `previews/duo/<lang>/`, `previews/mac/<lang>/`). Its review set
is the store captures (the `--only` list of `/app-store-screenshots`) plus `controls` (every Controls sheet, the screens
with the most words). The one page shows every language (a picker beside the appearance switch), each device's pass
runs the partial check of its own folder, and the full check judges every language folder it finds, each against its
own manifest (the peek check mirrors for `ar` and `he`); only the English result gives the gate's line.

26 scenarios, 52 images. **The iPhone Duo · inner display group** (9 scenarios) are the fixed-size windows of the
iPhone Duo bullet below (the window and the hosting controller carry the regular size class override; 2853 x 2007 px). The Controls there are an inspector **column** beside the board (landscape) or laid over it with the
system's dimming (portrait, 669 pt: judged as a translucent `sheetGlass` with the medium detent's scrim band); a "Folded" card
feeds a stand-in fold rect to `ContentView(foldRegions:)` and the check wants the peek capsule just past its trailing edge.
The real `reservedRegions` source is an owed manual check. The iPad pass
(`scripts/snapshot-gallery.sh --device ipad`, the pool's iPad Pro 13-inch (M5), every scenario, into `previews/ipad/en/`)
shows every Controls scenario as a column (the harness follows the presentation it finds, `PresentationForm`). The Duo pass
(`--device duo`, into `previews/duo/en/`) asserts that the simulator is folded (466 x 678 pt, compact) before rendering and
renders all 26 scenarios: the 17 phone ones are the outer display there. The Mac
pass is `scripts/snapshot-mac.sh` (`Tests/MacWindowSnapshotTests`: the real window off screen through `CARenderer`; the
`CAMetalLayer` it skips is painted with the app's own `encodeFrame`), four windows into `previews/mac/en/` for the Mac App
Store screenshots.

Adopted. xFractal never had `#Preview`s: the gallery is the only way to see the screens without running the app. Never add
a `#Preview` to the app.

The shared rules' done lines, lock holder line and boundary line are in this repo's scripts (issue #10,
`planning/gallery-shared-rules-plan.md`): `CHECK OK` is followed by one `<slug> skipped: <why>` line per skipped card,
and an `--only` run's import line ends `: <r> card(s) rendered, <k> kept from earlier imports`; a lock wait that
times out exits 75 naming the holder (`pid <n> · <checkout> · since <start>`, `<start>` being that pid's
`LC_ALL=C ps -o lstart=`, quoted only while the pid is alive with that start time; otherwise `holder unknown`: an older
copy of the script, a bare `lockf`, a reused pid); the gallery test ends with
`gallery: boundaries isolation=<n> network=<n>` (`GalleryTests/GalleryBoundaries.swift`: `isolation` counts the app's
two saved values changed in the real `UserDefaults.standard`, `network` the requests that reached `URLSession.shared`,
each refused), and the script fails the run before the import unless the line is there exactly once with both counters
at zero. The app has no map view (no `import MapKit`), so the MapKit rule below has nothing to declare here.

The lock is held by a holder process, `scripts/gallery-lock.py` (issue #20): the script takes it first by becoming the
holder (`exec`, same pid) and runs again as its child. The holder keeps the lock until the child's cleanup is over,
passes INT, TERM and HUP on as TERM and exits 130, 143 or 129, frees the lock at once when the child is killed outright,
and empties the holder line when it lets go. The lock is the holder's own descriptor, never passed on (not inheritable),
so no child of the script holds it. The script's cleanup stops the child it tracks with TERM, kills it after
`XFRACTAL_SNAPSHOT_KILL_GRACE` seconds (10 by default) and exits with the first signal's status. Not yet in xFractal's
script (issue #27): the cleanup ignores an INT, TERM or HUP only within 2 s of its start (a Ctrl-C reaches it directly
and through the holder); one that comes later ends the cleanup at once, with that signal's status, and can leave the
lease held (`simpool status` shows it).

## Run: `scripts/snapshot-gallery.sh`

```
scripts/snapshot-gallery.sh                     # every scenario on the iPhone; the simulator goes back to the pool
scripts/snapshot-gallery.sh --device all        # the full gallery: iPhone, iPad and Duo one after the other, then the full check
scripts/snapshot-gallery.sh --only "settings,list" # a subset: comma-separated substrings of names or slugs
scripts/snapshot-gallery.sh --device ipad       # one device (when the repo renders several)
scripts/snapshot-gallery.sh --device duo        # the iPhone Duo: outer display and fixed-size inner poses -> previews/duo/en/
scripts/snapshot-gallery.sh --no-open           # do not open the page (agents, scripted runs)
```

- **Done = `CHECK OK [en]: <n> cards, light and dark complete and correctly lit`**, then each skipped card as
  `<slug> skipped: <why>`, and after a partial import how many cards it rendered and how many were kept from earlier
  imports (xFractal's script prints `CHECK OK [en]: <n> cards on iphone, ipad and duo, light and dark complete and
  correctly rendered (<k> skipped, not rendered on this pass)` after `--device all`, `<n>` counting the English cards
  of the three devices, then `also checked: …` (the other language folders and the Mac windows) and the skipped lines
  (`<device>/<lang>/<slug> skipped: <why>`); the rendered and kept counts are on the `imported …` line above it. A
  one-device run ends with that device's pass and an `--only` run with the partial check of its pattern, both
  `CHECK OK [en] (partial): <n> cards on <device>, …`). Then read the new or changed PNGs in both appearances (see Report). `simpool status` shows nothing
  leased by the run.
- **A partial run checks only what it rendered.** An `--only` run (or one platform's pass) ends with the
  **partial check**: only its scenarios, on the platforms it rendered, are judged, so it passes in a fresh worktree
  with no earlier gallery. A scope that selects nothing (an `--only` that names no scenario, an empty or unknown
  platform) fails: it never passes with zero cards. That is how `/develop`'s landing gate runs, and it prints
  `CHECK OK [en] (partial): <n> cards on <device>`. The **full check** (every scenario on every platform) follows a full
  render: `scripts/snapshot-gallery.sh --device all` (`/testflight`'s full run), or by hand.
- **A run of several platforms checks each pass, then the whole.** After each platform's import the script runs
  that platform's partial check (`--check --platform <p>`), so a stale folder of a platform still due in the run
  never stops an earlier pass; one full check follows the last import. An `--only` run ends each pass with
  `--check --only <pattern> --platform <p>` and no full check. xFractal's `--device all` is that run: the script runs
  itself once per device (iPhone, iPad, Duo), each pass leasing, building, testing, importing and checking its own
  folder (`--check --platform <p>`, the partial line) and giving its simulator back before the next starts, then runs
  the one full check. A bare run, or one `--device`, renders one device and ends with its pass.
- **One gallery run at a time per repo**: a script that can be run from several worktrees takes a lock in the
  shared git directory, so two of them never render at once. It takes the lock **before** leasing a
  simulator (no lease is held while it waits), waits a bounded time (10 min, say), then exits 75 naming the holder,
  and releases it **last**, after the lease and any simulator settings it changed are restored. A small holder
  process owns the lock and the script runs under it: a bare `lockf` dies with the script's process group and
  lets go before the cleanup is over, while a holder keeps the lock until the cleanup ends and frees it within a
  second when the script is killed outright. No child of the script (`xcodebuild`, `buildlock`, `simpool`,
  `simctl`, `open`) inherits a descriptor on the lock file, so an orphaned one never keeps the lock. A Ctrl-C
  reaches the script twice (directly, and passed on by the holder), and an impatient caller signals again: **the
  cleanup always finishes**. Once it has started it ignores every INT, TERM and HUP, so no later signal cuts the
  lease release short; a child that does not stop is killed after a short grace (10 s, say), so the cleanup still
  ends. The first signal decides the exit status, after the cleanup: 130 (INT), 143 (TERM) or 129 (HUP).
  Not yet in xFractal's script (issue #27): a signal more than 2 s after the cleanup's start still ends it (see
  "The lock is held by a holder process" above).
  - **The holder is named**: each holder writes one line, `pid <n> · <checkout> · since <start time>`, into a note
    next to the lock (xFractal: into the lock file itself), and both the waiting and the exit-75 messages quote it,
    but only when that pid is alive and its start time (`LC_ALL=C ps -o lstart= -p <pid>`) matches the note's (a
    reused pid is not the holder); otherwise they say `holder unknown`.
  - **75 means the gallery lock, nothing else.** When the pool or a build slot gives up later in the run (they also
    use 75), the script exits 1, so a caller never mistakes it for a busy gallery.
  - **A caller that passes `SIMULATOR_UDID` never waits**: it holds a lease the script cannot give back, so a held
    lock is exit 75 at once.
- **iPhone Duo** (`--device duo`, pool spec `duo`, iOS 27.1): `simctl` cannot fold or unfold a simulator (Xcode 27.1),
  so it stays folded. The phone-sized scenarios render on the outer display (466 x 678 pt, compact width, the status
  bar on the side); the script asserts that size before labelling the captures. The inner display's poses are
  scenarios at fixed window sizes, 951 x 669 pt (landscape, the hinge vertical at the centre) and 669 x 951 pt
  (portrait), regular size class both ways, captured at 3x. A custom control that steps off the fold takes its fold
  rectangles from a test-only hook (a 40 pt stand-in hinge at the centre); the OS's real reserved regions are a manual
  check in Xcode's Device Hub. A pose the folded simulator cannot render honestly (its system bars land against the
  folded screen, not the window) is skipped, never captured badly (see "A screen needs a scenario"). Model: xFractal.
  Apple's rules and the audit checklist: `docs/iphone-duo.md`, next to the tools the global working agreement names.

`scripts/snapshot-gallery.sh [--only P] [--no-open] [--verbose]` (fallback only: `[--keep-booted] | --shutdown`). Snapshot
test `xFractalGalleryTests/SnapshotGalleryTests`, variables `XFRACTAL_SNAPSHOT_DIR` and `XFRACTAL_SNAPSHOT_ONLY`. Simulator:
a lease from the pool, `simpool acquire --spec iphone --pid $$` (iPhone 17 Pro, iOS 27.0, 402 x 874 pt at 2x), given back
with `simpool release <udid> --app ch.arizonasoftware.xfractal` by the exit trap on success, failure and INT/TERM/HUP; the
script never boots, shuts down, creates or erases one. `SIMULATOR_UDID` names the caller's simulator instead (pool or
fallback: used as it is, never leased, released, booted or shut down). Both `xcodebuild` commands run under `buildlock --folder <DerivedData>`
(the test with `--no-slot`), DerivedData `${XFRACTAL_SNAPSHOT_DD:-~/Library/Developer/Xcode/DerivedData/xFractal-snapshots}`.
The run builds once and runs the whole gallery target, so the plain harness tests gate every render. A run of one device
ends with `preview-gallery.py --check --platform <its device>` (that device's pass); `--device all` ends with
`preview-gallery.py --check`, the full check (not with `SIMULATOR_UDID` or `--shutdown`: one simulator is not three);
an `--only` run with `--check --only "<its pattern>" --platform <its device>`, the partial
check (the pattern's terms read as the test reads them: a pattern with no term is a full run; an `--only artwork` run
renders no card and says so instead). Each pass runs in English with `-testRegion US`. Each device reaches the page
script as `--platform`, never through `PREVIEW_GALLERY_OUT`, which is always the top of `previews/`.

Fallback (public repo: `simpool` or `buildlock` not on PATH): its own **xFractal Agent** simulator (created if missing),
booted and shut down by the script, marker `${TMPDIR}/xfractal-snapshot-gallery.booted`, `xcodebuild` without `buildlock`;
`--keep-booted` and `--shutdown` apply to it only (with the pool they do nothing).

Lifecycle (tested by `scripts/test_snapshot_gallery.sh` with stub `xcrun`, `xcodebuild`, `simpool` and `buildlock`, PATH
limited to the stubs and the system directories): one run at a time (the holder's flock in the shared git directory, 10
minutes (`XFRACTAL_SNAPSHOT_LOCK_WAIT` seconds), then exit 75 naming the holder, or `holder unknown` for a dead pid, a
start time that differs or no line; with `SIMULATOR_UDID`, exit 75 at once; the holding run writes its line into the
lock file and it is emptied when the run ends; the lock stays held through the cleanup after a signal to the whole
process group, and is free within a second of a KILL of the script; a later 75 (the boot, a build slot) exits 1); an
`--only` run ends with the partial check (it
passes beside an earlier gallery that lacks other scenarios, and fails when its pattern names no rendered card), a full
run with the full check; the boundary line required exactly once with both counters at zero before each language's
import; with the pool, the lease is released on success, failure and every signal, an interrupted `simpool acquire` is
stopped, and no `simctl` lifecycle call is made; in the fallback, one simulator at a time (waits at the start, fails if another
one appears right before the boot, the build or the test), an ownership marker (`pending`, then the boot's identity), a failed
`simctl list` fails the run, a failed final shutdown keeps the marker and fails the run; in both, every child tracked and
reaped, INT, TERM and HUP exit 130, 143 and 129 after the cleanup (a repeat within 2 s of the cleanup's start is ignored,
a later one stops it: issue #27). Limits: the gallery lock serialises gallery runs only; in
the fallback another session's `xcodebuild` of xFractal is not serialised with it, and a simulator booted after the last
re-check is noticed by the next run. `xcodebuild` can hang after a failed test: stop the process the script
started, never one it did not.

## A screen needs a scenario

One entry in the scenario list, and nothing in the app:

- **name** (unique, the card title; the slug is derived from it: "Settings · Signed out" → `settings-signed-out`),
  **group** (the page section), **size** (the full phone screen, a short component canvas, or a widget family),
  an optional **settle** wait for a screen that loads or animates, and a builder that returns the view, seeding
  a store first when it needs one.
- **Never force an appearance or a language** (`.preferredColorScheme`, `.environment(\.locale, …)`): the light
  and dark passes and `-testLanguage` set them; `--check` scans the scenario files for both. The one admissible
  exception is a locale forced for its region, not its language (`en_US` to show a 12-hour clock): the line
  carries `// gallery: allowed, <why>` and `--check` lets that line through (xFractal has no such scenario). The marker excuses a `\.locale` line only, never `.preferredColorScheme`,
  and only on the same line; the check reads it before stripping the line's comment. A state that only existed as a "dark" variant is a plain scenario. A subview drawn on its own dark panel may use
  `.environment(\.colorScheme, .dark)` as its palette: that is the view's design, not a forced appearance.
  Dynamic Type variants are fine, as their own scenarios.
- **Hermetic data.** A fresh in-memory store per scenario. The network is a stub that answers from committed
  fixtures (real API responses, their times shifted to now so screens look live) or fails with a given error,
  and counts its calls; the test prints the count (see the boundary line below). No scenario reaches a real API (quotas, rate limits,
  changing data): a request that slips past the stub to the app's real session is refused by the test and
  counted, so a leak fails the run instead of going out. A fixed location and clock-relative data instead of real ones.
- **Shared singletons.** If a view is wired to a shared instance (a `.shared` actor or store), its scenario
  uses that instance through the same stub, resets it first, and is flagged so it renders **after** the
  others: its background work then cannot change another scenario's view through shared notifiers.
- A view that draws nothing (an invisible trigger, an empty state that is `EmptyView`) gets no scenario; name it
  in a comment in the scenario file. Live maps can be left out; say so the same way.
- **Flags for an honest `--check`.** A card that is dark in both appearances by design (a document canvas, a white
  PDF page, full-bleed imagery) sets `documentCanvas: true` on its scenario: `--check` then judges the pair instead
  of each image (the dark image's mean luminance at least 0.05 below the light one's). A screen that draws nothing
  by design sets `drawsNothing: true` (otherwise `--check` fails a blank render). A card a pass cannot render
  honestly is **skipped, never captured badly**: the test prints `gallery: skipped <slug>: <why>`, the manifest
  lists it with a `skipped` reason (the scenario's field `skipped: "<why>"`, per platform when only one pass
  cannot render it), the page shows "not rendered on this pass", and `--check` accepts the missing
  pair for that reason only. Full-bleed imagery under chrome (a satellite map) does not darken in the dark
  appearance at all, so it cannot meet the pair rule either: such a card sets `imagery: true`, which waives the
  luminance rules for that pair, and only those (the byte-identical and blank rules still apply). A scenario
  that shows a live map view on purpose sets `liveMap: true`: that declares the map for the boundary line (What a
  repo needs, 4) and waives nothing else. `imagery` never declares a map: a map that darkens keeps its luminance
  rules, and a screen is not excused whole because it holds one. xFractal has no map view, so no `liveMap` field. xFractal: `documentCanvas`, `drawsNothing`, `imagery` and `skipped` are fields of `GalleryFixture`,
  written to the manifest by `SnapshotGalleryTests`; `skipped` holds for every pass and `skippedOn: [GalleryPass:
  String]` for the passes it names (`iphone`, `ipad`, `duo`), the test writing this pass's reason as the manifest's
  `skipped`. In xFractal `imagery` waives every rule comparing the light render's luminance with the dark one's (the
  `documentCanvas` pair rule, the sheet, glass and peek separations). No scenario sets one today (every scenario renders on every pass;
  the fractal region has its own validation, see the extras below).
- **Dark-only entries.** A platform with no light appearance (a Watch) may mark its entries dark-only: one
  `<slug>.dark.png`, no light slot and no pair rules, but the luminance rule still applies.
- `scripts/preview-gallery.py --coverage-views` lists view types no scenario names (informational: most are parts
  of other screens). `--coverage XCRESULT [--lang en]` reads the xFractal.app target of a result bundle into
  `previews/iphone/en/coverage.json` (the app's, not a device's or a language's: `--platform`/`--lang` other than iphone/en exit 2; least covered file first) and adds an "App coverage" section to the page. The bundle
  comes from the test gate of `AGENTS.md` run with `-enableCodeCoverage YES -resultBundlePath .build/app-coverage.xcresult`
  (`snapshot-gallery.sh` collects none; see the docstring at the top of the script). It validates the bundle
  (`xcrun xccov`) before touching the gallery folder and exits 2 on failure (a bundle without that target too), leaving
  the folder as it was.

## What a repo needs

1. **Scenario list and fixtures** in the app-hosted unit-test target (it has the app's window scene and
   `@testable import` of the app): no `#if DEBUG`, nothing compiled into the app. An app-extension view
   (a widget) cannot be imported by a test: compile its view file into the app target as well, and give it an
   explicit parameter for what WidgetKit normally injects (`widgetFamily` is read-only in the environment).
2. **The snapshot test**, skipped unless the snapshot-directory variable is set, so normal runs and Xcode
   Cloud skip it. It filters by the optional `ONLY` variable, renders each scenario in a `UIHostingController`
   inside a `UIWindow` on the app's scene at a fixed size, once with a light and once with a dark
   `overrideUserInterfaceStyle`, waits for `settle`, draws with `drawHierarchy` at 2x, writes `<slug>.png` and
   `<slug>.dark.png`, releases the window, and writes `manifest.json` (name, group, slug, size, and the window in
   points and the capture scale (`points`, `scale`) of **every** scenario) so the page script never parses Swift.
   A scenario fails when its window's settled size differs from the requested one. It swaps the host app's own shared loader for the stub too.
3. **`scripts/preview-gallery.py`**: `--import DIR [--partial] [--platform P] [--lang L]` (replace the gallery, or only the files of an
   `--only` run; a partial import also removes the images of scenarios the manifest no longer has, so a deleted or
   renamed scenario leaves no stray PNG; every import writes `scenarios.json`, the run's scenario list), `--check` (the full check) and `--check --only <pattern> [--platform iphone|ipad|duo]` (the partial
   check of one run's scenarios; `--check --platform <p>` alone judges one platform's pass; the platform names the
   device's gallery, `previews/<device>/<lang>/`), `--page` (migrate an old tree and rebuild the page), `--coverage-views`, `--coverage XCRESULT` (see above); with
   `scripts/preview-luminance.swift` for the lit check.
   **A public repo** (xFractal is one): the manifest and the page hold no absolute path, and the PNGs are written
   without metadata.
   **Output layout**: only the page at the top of the output folder, everything else in subfolders:
   ```
   previews/
     index.html
     <platform>/<slug>.png, <slug>.dark.png    one folder per platform or device family (iphone/, ipad/, mac/, watch/)
     other/                                    an imported image no scenario names (--check reports it as stray)
     data/manifest.json, data/coverage.json    what the page is built from
   ```
   The folder is the manifest entry's platform field (with a default for entries without one); the page links
   `<platform>/<file>`. The snapshot test still writes one flat directory per run: only the import places the files.
   A full import clears the images of every folder but `data/`, and keeps `data/coverage.json`. `--check` lists
   the PNGs of every folder but `data/` and names files by their relative path (`ipad/x.dark.png`). The
   luminance helper prints `<folder>/<file>`. A repo moving from a flat gallery migrates it in the script (every
   command first moves what is still at the top, resumably, then rebuilds the page), and `snapshot-gallery.sh`
   reads `data/manifest.json` with a fallback to the old path.
   The tree above is the default. A repo that imports one platform at a time may keep a manifest and a coverage file
   in each platform folder instead of `data/`, and report an unnamed image where it lies instead of moving it to
   `other/`. What no layout changes: only the page at the top; one folder per platform; a full import (of the
   whole gallery, or of one platform) clears that scope's images and keeps its coverage; `--check` lists every PNG
   in every folder and fails on one no scenario expects, wherever it lies (the top included); the full check
   follows the last import and covers every platform.
   xFractal's layout is the per-platform variant above (item 7), with a language folder inside each platform:
   ```
   previews/
     index.html                         the only page: every device, every language
     iphone/<lang>/  ipad/<lang>/  duo/<lang>/
                                        <slug>.png, <slug>.dark.png, manifest.json, scenarios.json, calibration.json
                                        (and coverage.json in iphone/en/); no page below the top
     mac/<lang>/<window>.png            the Mac windows (PNGs only)
     artwork/<name>.png                 the store artwork
   ```
   (no `data/`, no `other/`: a stray image is reported where it lies). A full import clears its own folder's images,
   manifest and calibration and keeps `coverage.json`, writes `scenarios.json` (the slugs of the run's own manifest,
   which lists every scenario whatever `--only` rendered) and rebuilds the top page. The full check (`--check` alone, no
   `--lang`) judges every folder in one run: English on the three devices (each with at least one card, an empty gallery being a missing one, and complete against its `scenarios.json`,
   the three naming the same scenarios), every other language folder against its own manifest, and every PNG under
   `previews/`: one outside a gallery is `stray image (no gallery)`; one in `mac/<lang>/` or `artwork/` must be named by a
   store slide (`capture` and `backgroundImage` in `AppStore/*.json`). A tree of the older layout (`previews/<lang>/`
   for the iPhone, a page in every folder, a manifest at the top) is moved by the first command that runs; a PNG at
   the top is never deleted, the full check reports it; a gallery migrated that way has no `scenarios.json` and fails
   the full check until its device is rendered again.
4. **`scripts/snapshot-gallery.sh`**:
   - The simulator and builds per the global rules (`simpool`, `buildlock --folder <DerivedData>`):
     `SIMULATOR_UDID` if the caller passes one (never released), else `simpool acquire --spec iphone --pid $$`
     (then `ipad`, `duo`, one device after the other), and `simpool release` in the exit trap.
   - A repo that may run without the pool (a public repo, a fresh clone): when `simpool` is not on PATH, its
     own agent simulator (created if missing, booted with `simctl boot`, no Simulator.app window) under the
     old rule: `xcrun simctl list devices booted` first, wait (up to 10 min) for another one, never touch one
     it did not boot, a `trap` shuts down the one it booted. A private repo requires the pool.
   - Persistent DerivedData; `-skipPackageUpdates -disableAutomaticPackageResolution` once the packages are
     resolved (otherwise every run resolves remote packages).
   - `build-for-testing` once, then one `test-without-building -only-testing:<snapshot class>
     -parallel-testing-enabled NO -enableCodeCoverage NO -testLanguage en -testRegion <region>` (xFractal: `US`;
     `--lang` repeats that run per language, each with its own region).
   - The variables go in **xcodebuild's environment** as `TEST_RUNNER_<NAME>=… xcodebuild …`; written as
     arguments they become build settings and never reach the test.
   - The exit trap also runs on INT, TERM and HUP, so an interrupted run still releases its lease (a lease granted
     while the script is being signalled too).
   - The `test-without-building` runs under `buildlock --folder <DerivedData> --no-slot`: it compiles nothing, so it
     holds the folder but not a host build slot.
   - Import, `--check`, open the page (`--no-open` skips that: agents, scripted runs), print the timings (boot,
     build, test, total). It keeps the Mac awake for the run (`caffeinate -dims -w $$`, released when the script
     exits). `caffeinate` does not forward signals to a
     command it runs: use `-w $$`, or re-exec the script under it and test the signal path.
   - **Boundary line**: the gallery test prints its isolation and network counters (`gallery: boundaries …`,
     `network: …`); `network` counts the requests that reached the app's real session past the stub. The script
     fails the run, **before anything is imported**, when the line is missing or a counter is not zero, so the
     report's network-call count is a gate, not a note (xFractal: `gallery: boundaries isolation=0 network=0`, see Status).
     The line must appear **exactly once** in each snapshot run's log (each device and each language reads its own
     log): two lines, even two zero ones, fail the run too.
     A map view (MapKit) loads its tiles outside the stub's reach, so a scenario that mounts one without the
     `liveMap` flag counts as a crossing, named in the log; the cards that show a map on purpose are listed on
     their own line (`gallery: declared MapKit tiles: <slugs>`), the one visible exception. A flagged scenario that
     mounts no map fails too (drop the flag), and a canary (a bare map, mounted first) fails the run when the probe
     sees no map view, so a zero count proves there is none rather than that the probe is disconnected.
   - **Lifecycle tests**: `scripts/test_snapshot_gallery.sh` runs the script against stubs of `simpool`,
     `buildlock`, `xcodebuild` and `xcrun`, with PATH limited to the stubs and the system directories (no real
     pool, build slot or simulator), and proves the lease is released on success, on a failed acquire, build,
     test or check, and on a signal at each stage. It also proves each `--check` rule on tiny PNGs and a scratch
     scenario file.
   - Optional, when the hosted app shares state with the real one (a container, iCloud, defaults): build the gallery
     hosts under their own bundle id (a `.gallery` suffix through a bundle-id-suffix build setting the gallery's
     xcodebuilds override, the app's other configurations keeping their own value, such as `.debug` in Debug; no
     iCloud entitlement), so a run never touches the real app's data and the real app may stay open.
     xFractal does not: the iOS gallery runs in a leased simulator, and the Mac pass locks the app's container
     instead (item 5).
5. **A Mac target**: an app-hosted macOS test renders each scenario with no simulator, **off screen**: a real
   `NSWindow` with an `NSHostingController` (so `.toolbar` and `NavigationSplitView` bridge to AppKit) and an
   `NSAppearance`, never ordered on screen, whose whole layer tree `CARenderer` draws into a Metal texture at 2x.
   It works with the screen locked, flashes nothing, and draws sidebars, toolbar glass, `PDFView` and materials as
   on screen; no ScreenCaptureKit, `cacheDisplay` or unlocked-screen check. The recipe, readiness without a visible
   window, sheets, `PDFView` waits and what differs from an on-screen capture (neutral dark mode, inactive
   selection, Retina only): [`mac-offscreen-renderer.md`](mac-offscreen-renderer.md). The Mac test also holds a
   second `buildlock --folder <the host app's container or cache folder> --no-slot`, so two worktrees never run
   the hosted app at once (xFractal's `scripts/snapshot-mac.sh`: `~/Library/Containers/ch.arizonasoftware.xfractal`
   around the DerivedData lock).
6. **Optional passes** when the audience needs them: a largest-Dynamic-Type pass, another device family (one
   simulator after the other). Another language only as the `--lang` runs above (store captures, review runs),
   never a language gallery page that counts.

7. **Repo variants** are repo facts: a repo whose gallery is organised by language rather than platform
   (language folders inside each platform) records that in its own copy. xFractal does: each pass renders into a
   device and language folder (`previews/iphone/en/`, `previews/ipad/en/`, `previews/duo/en/`, `previews/mac/en/`),
   all shown on the one page at the top, with the full check over every folder (see the languages paragraph above);
   only the English result gives the gate's line.

## Looking at a gallery as an agent

A contact sheet per platform folder, per the global rules: `contact-sheet previews/iphone/en -o <scratch>/iphone.png`
(light and dark side by side, labelled; the other passes are `previews/ipad/en`, `previews/duo/en` and
`previews/mac/en`); a single PNG only to check one detail.

## The gate: `--check`

`--check` rebuilds the page from the PNGs on disk and fails on: a scenario of the manifest missing either
image (unless its entry is `skipped` with a reason), a stray PNG no scenario expects (in any folder, in the wrong
platform's folder, or of a skipped scenario), a duplicate slug, a light image that is dark or a dark one that is light
(mean luminance against a threshold; a `documentCanvas` pair by the pair rule, an `imagery` pair by none), a dark
image byte-identical to its light one, a light/dark pair whose images differ in pixel size, a blank image (every pixel one colour; unless `drawsNothing`), an image that
cannot be decoded or is not at the render scale of its scenario's size (2x; 3x for the Duo's inner poses; the
check reads it from the manifest entry's `points` x `scale` and fails an entry without them or whose `points` differ from its `size`), and
`.preferredColorScheme` or `\.locale` anywhere in the scenario files (xFractal's `--check` scans
`GalleryScenarios.swift` and `GalleryFixtures.swift`; a `//` or `/* */` comment is ignored; a line marked
`// gallery: allowed, <why>` on the same line passes for a `\.locale` line only, the marker read before the comment is
stripped). xFractal's harness writes the scale: the Duo's inner poses
(951 x 669 and 669 x 951 pt) at 3x, every other size at 2x. An `--only` run replaces only its own images (and removes those of deleted scenarios) and its partial check
judges those scenarios only, by every rule above (a stray image counts only when it belongs to one of them; every other
stray is the full check's business; the scenario-file and duplicate-slug rules stay whole-gallery rules; a scope that matches nothing fails); the full
check covers every scenario of the manifest. Not yet in xFractal's script (issue #27): the partial check looks for
duplicate slugs among its own scenarios only. In xFractal the full check also judges every `--lang` folder it finds,
each against its own manifest (see the languages paragraph above). A `/develop` landing gate is done when the partial
check of its scenarios passes; a full gallery (`--device all`, and `/testflight`'s full run) only when the full check
[en] passes.

## Converting a repo (from `#Preview`s)

A planned change (`/develop`), in three gated steps:

1. Test, stub, fixtures and both scripts with **three** scenarios (one full screen with a store, one
   component, one widget if any). Gate: a cold and a warm run, timings and memory (`vm_stat`: active + wired +
   compressed, sampled during the run; summed RSS over-counts shared memory) recorded; the normal test run still
   passes with the gallery skipped.
2. Every `#Preview` becomes a scenario; delete every `#Preview` and `PreviewProvider`, and the preview-only data
   and helpers compiled into the app (move what the test needs into the test target; check that fixtures still
   parse with the current parser). Gate: `CHECK OK`, every target builds with 0 warnings, the tests pass, and
   every card read in both appearances.
3. This skill's repo facts and the repo's `AGENTS.md` (replace any "every view needs a `#Preview`" rule with
   "every screen needs a scenario"). Gate: the maintainer reviews the gallery.

Gotchas: xcodebuild can stay alive after a failed test (stop the process it
started, never one it did not); a view hard-wired to a shared singleton cannot use a private store (see Shared
singletons); old fixtures may be in a format the parser no longer reads.

**Metal readiness, not sleeps.** The explicit `draw()` is observed (`FractalRenderer.frameObserver`, nil in the app): one
submitted frame of the expected state, completed without error, scheduled (the iOS SDK has no per-drawable presented handler), then two display-link
ticks; all waits are bounded. Three terms, used everywhere: **submitted/scheduled** (this evidence), **captured content** (checked
by the validation below) and **actual presentation**, which is not proven. A scenario with no board region left (the large
detent) has only the submitted/scheduled evidence. The captured fractal region is validated against a reference render of the expected
state through the same `encodeFrame` (Pearson >= 0.95 over 64 x 64 luminance, or mean difference <= 0.03 for a flat region, and a mean
RGB error <= 0.01 after fitting the sheet's scrim, which must lie in a calibrated band: about 0 everywhere except the medium detent, 0.200 +-0.03
in light and 0.479 +-0.03 in dark; the fit alone would accept any uniform gain); a stale, blank, brighter, darker or tinted
capture fails. The scene phase is forced `.active` in the harness (a test window's is `.background`, which pauses the
`MTKView`). Replay scenarios snap to snapshot A for 15 s: a render ending more than 10 s after `replay()` fails.

**The region check** judges UI regions, never the whole image: `peek` (the capsule is found in the light-dark difference mask,
`PEEK_DELTA` 0.075, coverage >= 0.70, nothing differs around it), `sheet` (an opaque sheet: >= 50 % of its region lit in light,
dark in dark), `sheetGlass` (a translucent sheet at the opening and medium detents and in the regular-width form sheet: **both** the mean
light - dark luminance >= 0.13 **and** >= 50 % of the region's pixels brighter in light than in dark by more than 0.05) and `fractal` (drawn: std >= 0.02, mean between 0.02 and 0.98). `scripts/preview-gallery.py --check
--measure` prints the calibration numbers without enforcing the peek, sheet and glass thresholds; the table is in the plan.

**Known exclusions:** the Julia presets beyond the horizontal scroll's visible width, open picker menus, gestures in progress,
Done and Reset results, landscape, Dynamic Type, real iPad idiom and multitasking sizes, the macOS HUD and panel. The scroll
scenario finds the vertical form structurally (SwiftUI builds no accessibility tree in a test).

**Hazards:** a store seeded through `UserDefaults` is read by `StateStore.load()` like a relaunch, and loading no longer records
or saves (`isHydrating`); the previews and the manifest carry no absolute path and the PNGs no metadata (public repo).

## Report

The card count (per platform), the check line, the timings, the network-call count, and any
scenario that failed with its error's first line. Then the one thing this skill exists for: read at least the
new or changed screens with the Read tool, **in both appearances** and on every platform rendered, compare them
with the approved spec when there is one, and say what looks wrong (copy, hierarchy, truncation, an empty state
that should not be empty, a colour or border that vanishes in dark mode, low contrast). Screenshots nobody looks
at are not a gate. A visual finding is reported, not fixed in passing.
