# xFractal — working notes for coding agents

Mandelbrot and Julia explorer for the Mac and iPhone/iPad, rendered with Metal.

## Layout

- **Pure logic** (math, state transitions, journal coalescing, double-float split, Mandelbrot kernel) →
  `xFractal/FractalMath.swift` or `xFractal/FractalState.swift`. Always testable.
- **Tests** → `Tests/*.swift`. Built into two targets: `xFractalTests` (macOS, hosted by the Mac app) and
  `xFractalLogicTests` (iOS, hosted by the iOS app, in the `xFractal-iOS` scheme, for code coverage). A Mac-only test
  file wraps itself in `#if os(macOS)`.
- **SwiftUI views, gesture wiring, Metal pipeline glue** → not unit-tested. Cover the math the gestures use; verify
  the wiring manually.
- **Two app targets** share the `xFractal/` source tree: `xFractal-MAS` (the Mac app, sandboxed, shipped through the
  Mac App Store) and `xFractal-iOS` (iPhone/iPad). Both are product `xFractal` with bundle ID
  `ch.arizonasoftware.xfractal` (one universal purchase).
- `GalleryTests/` is the **iOS** test target (`xFractalGalleryTests`, hosted by the app): the preview-gallery scenarios
  (`GalleryFixtures.swift`, `GalleryScenarios.swift`) and their harness. `Tests/` holds the logic tests.
- `xFractal.xcodeproj` is checked into git in Xcode 27.2's JSON format (`project.xcproj`), with synchronized folders: a
  new file in `xFractal/`, `Tests/` or `GalleryTests/` joins its target(s) with no project edit.
- `xFractal/Localizable.xcstrings`: one String Catalog for both apps. `AppStore/`: App Store descriptions, keywords,
  names, subtitles and screenshot slides. `scripts/`: gallery and Mac snapshot scripts. `planning/`: plans.

## Build and test

### Running the tests

```sh
buildlock --folder "$PWD/.build/DerivedData" -- \
  xcodebuild test -project xFractal.xcodeproj -scheme xFractal-MAS -configuration Debug \
  -destination 'platform=macOS' -derivedDataPath "$PWD/.build/DerivedData"
```

The `xFractal-MAS` scheme's test action runs `xFractalTests` (82 tests, one of them the skipped Mac window capture;
hosted by the Mac app; no simulator). Tests must pass before any commit. Without a signing team the app is signed ad
hoc and the tests still run; if signing fails anyway, add `CODE_SIGNING_ALLOWED=NO`. Without `buildlock` on `PATH`,
run the `xcodebuild` part alone. The `/develop` skill's gates build once (`build-for-testing`) and run with
`test-without-building`, and add the warnings gate.

### Preview gallery

```sh
scripts/snapshot-gallery.sh --device all    # the full gallery: iPhone, iPad and Duo, 26 scenarios each -> previews/<device>/en/, the one page previews/index.html (gitignored), then CHECK OK [en]: 78 cards on iphone, ipad and duo
scripts/snapshot-gallery.sh                 # the iPhone alone (the default) -> previews/iphone/en/, then its pass: CHECK OK [en] (partial): 26 cards on iphone
scripts/snapshot-gallery.sh --only "julia"  # a subset, then CHECK OK [en] (partial): its cards
scripts/snapshot-gallery.sh --device ipad   # the same scenarios on the iPad Pro 13-inch -> previews/ipad/en/ (Controls are columns there)
scripts/snapshot-gallery.sh --device duo    # all 26 scenarios on the iPhone Duo -> previews/duo/en/
scripts/snapshot-gallery.sh --only "…" --lang fr,de,it,es,pt-BR,ja,tr,ar,he # store captures only (/app-store-screenshots) -> previews/iphone/fr/, …
scripts/snapshot-mac.sh                     # the Mac window (Tests/MacWindowSnapshotTests, off screen, 2x) -> previews/mac/en/
python3 -m unittest discover -s scripts -p 'test_preview_gallery.py'   # page and check contract tests
scripts/test_snapshot_gallery.sh                                      # lifecycle tests with stub simctl, simpool and buildlock
scripts/test_snapshot_mac.sh                                          # the Mac script's three changes, with a stub xcodebuild
```

```
previews/index.html                the only page: every device, every language
previews/<iphone|ipad|duo>/<lang>/ <slug>.png, <slug>.dark.png, manifest.json, scenarios.json, calibration.json
previews/mac/<lang>/               the Mac windows
previews/artwork/                  the store artwork
```

- The plain gallery tests run with every gallery run.
- The simulator is leased from the machine-wide pool (`simpool acquire --spec iphone`: iPhone 17 Pro, iOS 27.0) and given
  back with `simpool release` when the script ends, on success, failure or interrupt; both `xcodebuild` commands run under
  `buildlock`. The script never boots or shuts down a simulator itself. Without `simpool`/`buildlock` on PATH (a
  contributor's Mac) it falls back to its own **xFractal Agent** simulator, which it creates, boots and shuts down.
- An `--only` run ends with the partial check of its own scenarios (`CHECK OK [en] (partial): <n> cards on <device>`),
  so it passes in a fresh checkout; a one-device run with no `--only` ends with that device's pass, the same partial
  line. The full check, `CHECK OK [en]: <n> cards on iphone, ipad and duo`, comes with `--device all` (or
  `scripts/preview-gallery.py --check`): English on the three devices complete against the scenario list each import
  recorded (`scenarios.json`), every language folder found, and no PNG outside a gallery, a Mac window or the artwork a
  store slide names. A gallery migrated from the old layout (`previews/<lang>/` for the iPhone) is moved by the first
  command that runs, but fails the full check until it is rendered again. `--device all` takes three simulators from
  the pool, one after the other, and about three times as long as one device.
- The gallery is English only; `--lang fr,de,it,es,pt-BR,ja,tr,ar,he` exists for the App Store screenshots alone, which
  render just the slides' captures (`--only`: the script refuses another language without it) into `previews/iphone/fr/`, …
  iPhone by default; `--device ipad` renders every scenario on the pool's iPad Pro 13-inch (M5) into its own folder
  (`previews/ipad/en/`, its own simulator without the pool). The "iPhone Duo · inner display" group (9 scenarios) and the
  `--device duo` pass (`previews/duo/en/`, all 26 scenarios, folded outer display) are explained in the
  `/preview-gallery` skill.
- The Mac app has no simulator: `scripts/snapshot-mac.sh` runs `MacWindowSnapshotTests` (skipped in normal runs), which
  mounts the real `ContentView` in a window never put on screen and draws it with `CARenderer` at 2x (title bar, HUD,
  panel). The fractal is a `CAMetalLayer`, which `CARenderer` skips, so it is painted with the app's own `encodeFrame`.
  The sandboxed host's container is closed to other processes: the PNGs come back as base64 on stdout. Needs a Retina
  display.
- The plan and its outcome (measurements, thresholds, findings): `planning/gallery-scenarios-plan.md`.

### Coverage

`scripts/coverage.sh` is the `/testflight` coverage gate: it reads the iOS test run's result bundle
(`.build/coverage/tests.xcresult`, the run in `/testflight` §5; the Mac run writes no coverage) and checks
`scripts/coverage-thresholds.json`. `scripts/coverage.sh --measure` prints today's numbers; `scripts/test_coverage.sh`
tests the script with a stub `coverage-gate`.

### String Catalog

```sh
catalog-sync              # builds both apps, adds new keys, marks unused ones stale
catalog-sync --delete-stale
catalog-sync --check --skip-build   # "catalog unchanged" before committing
```

## Conventions

- **TDD by default.** For any change that touches non-trivial logic, red → green → refactor:
  1. **Red.** Write a failing test in `Tests/` that captures the desired behavior. Run the test target and confirm it
     fails for the right reason.
  2. **Green.** Write the smallest production-code change that makes the new test pass. Don't generalize ahead of the test.
  3. **Refactor.** Once green, clean up — extract helpers, simplify, dedupe — keeping the suite green between each step.

  When fixing a bug, the failing test must reproduce the bug *before* the fix is applied. When a behavior is hard to
  express as a test (UI gestures, Metal rendering), say so explicitly and fall back to manual verification — but check
  first that the underlying logic isn't actually pure math that *could* be lifted into `FractalMath.swift` and tested.
- **The project file.** Change `xFractal.xcodeproj/project.xcproj` by hand, or in Xcode (27.2 or later), and commit it.
  Build settings Xcode recommends are kept as Xcode writes them.
- **Platforms.** Xcode Cloud workflows use the scheme names `xFractal-MAS` and `xFractal-iOS`: never rename them. Use
  `#if os(macOS)` / `#if os(iOS)` for platform-specific UI; keep math platform-agnostic.
- **Languages.** English (source), French, German and Italian (the Swiss four), plus Spanish (`es`), Brazilian
  Portuguese (`pt-BR`), Japanese (`ja`), Turkish (`tr`), Arabic (`ar`) and Hebrew (`he`). Every user-facing string goes
  in `xFractal/Localizable.xcstrings` with all nine translations; `LocalizationTests` fails on a key that misses one,
  and on a stale key. Math notation and bare numbers use `Text(verbatim:)` so they stay out of the catalog. After
  adding or changing strings, sync the catalog headless (`catalog-sync`, above) and translate the new keys.
- **App Store page languages.** Eleven: en-US, fr-FR, de-DE, it, es-ES, es-MX, pt-BR, ja, tr, ar-SA and he (both
  Spanish pages share the `es` text and captures). Descriptions, keywords, names and subtitles are in `AppStore/` (the
  `/release` skill loads them).
- **Preview gallery, no `#Preview`.** The iOS app has no `#Preview`: every screen state is a scenario in
  `GalleryTests/GalleryFixtures.swift` and `GalleryScenarios.swift`, rendered light and dark by one hosted snapshot test
  (`SnapshotGalleryTests`, skipped unless `XFRACTAL_SNAPSHOT_DIR` is set, so normal runs and Xcode Cloud skip it).
  Never add a `#Preview`. A new or changed screen needs a scenario; the `/preview-gallery` skill has the rules, the
  limits and the calibrated checks.

## Release

`RELEASING.md`: `/testflight` sends both apps to TestFlight, `/release` publishes to the App Store. There is no Sparkle
and no DMG any more. App Store screenshots, header and search-results artwork (`app-store-screenshots`,
`/app-store-screenshots`): [docs/app-store-screenshots.md](docs/app-store-screenshots.md).

## Don't touch

- `docs/appcast.xml` is frozen for the installed 1.0 DMG copies: never edit it (see `RELEASING.md`).
- The scheme names `xFractal-MAS` and `xFractal-iOS` (Xcode Cloud uses them).
