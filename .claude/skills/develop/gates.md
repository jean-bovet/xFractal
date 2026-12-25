# /develop gates — build, test, red proof, warnings

The gates every `/develop` step and landing runs, in the worktree. An implementer reads this file only
(not `SKILL.md`). The simulator pool, `buildlock`, parallel-testing and four-minute-wait rules are the
global rules; this file adds what is specific to the gates.

## Two gates, and the full run

Only the tests the work needs run: one test by name for a red proof and between steps; the landing
gate once, on the final code, with only what the change needs; everything only in the full run, before
a build.

**Step gates** run after each plan step and each fix round: the build, then the tests the step added
or touched, plus those the plan names for it, by name, all on that one build (every named class in one
run where the repo's script takes several, § This repo's gates). No warnings check: it runs once, in
the landing gate. Never the whole suite and never the preview gallery: a
step that adds or changes scenarios only checks that they compile, and the look is shown to Jean at the
landing gate. A step or fix round that adds or changes a UI test runs that test by name, on one device,
never whole UI suites or several devices: the landing gate does those. A docs-only step runs no build
and no test (§ Docs-only changes).

The **landing gate** runs **once per plan**, on the final code, on a fresh `<dd>`: the build with its
warnings check, the tests the plan names, and the obvious additions the repo's script derives from the
change itself (the test files the change added or modified, a package's suite when the package changed,
say), on every device or screen size the change affects; plus, before landing, the gallery shown to
Jean when the look changes: only the scenarios of the screens the branch changed (the full gallery runs
in the full run; Jean's decision, 2026-12-08). That `--only` run ends with the gallery's partial check
(`CHECK OK [en] (partial): <n> cards`), which judges only what it rendered and so passes in a fresh
worktree; the full check belongs to the full run. The plan's test plan ends with the
landing command, which names the tests that exercise the changed code and the devices. Where the script
prints its selection (what was named, what it added), quote it in the report. Step gates never replace
it. Independent halves (iOS and macOS, say, each with its own device and build folder) may run in
parallel within the `buildlock` and `simpool` limits, with the unit tests and Release builds alongside.
It may start once the last step is committed, while the implementation review runs. A later tree (a
fix round, the rebase, the squash on `main`) that changed anything outside the docs-only paths reruns
only the suites and devices the change touched, on top of the earlier pass
(`git diff --name-only <the commit the last landing gate passed on>` decides; a script that skips the
stages already green on the identical tree reruns only what the change reaches); a docs-only change
runs the docs-only checks below.

A repo whose gate scripts still have an older quick or step tier (the build and every unit test at each
step or landing) adopts this rule in its own plan; until then its scripts run as they are.

The **full run** (every test suite on every device, coverage, the full gallery) is not part of
`/develop`: it runs only in `/testflight` § Test gate, before every build (in a repo without
`/testflight`, in `/release` § Test gate). Send test builds often, so a red full run spans few plans.

## How the gates run

- **Build folders.** Step gates reuse ONE build folder for the whole plan (`<dd>`, e.g.
  `/private/tmp/<id-slug>-dd`, created once), so every build after the first is incremental. The
  landing gate uses a fresh `<dd>`, which also re-surfaces warnings an incremental build would not
  recompile. Logs go to a new scratch directory for every gate run.
- **Build once, test without building.** Where the platform allows it, a gate builds the tests once
  for a generic destination (`xcodebuild build-for-testing`) and runs them with `test-without-building`
  on the leased simulator, so the tree compiles once and the lease is held only while tests run. Any
  later run on the same tree (another test plan, a rerun) reuses those products. An app-hosted test
  target (a test bundle that runs inside the app, on the Mac too) follows the same rule:
  `build-for-testing` once per step, every rerun and red proof through
  `test-without-building -only-testing:<Target>/<Class>`, never a plain `xcodebuild test`. **A scheme
  with several test plans** names the gate's plan on both commands (`-testPlan <Plan>`): without it
  `build-for-testing` builds every plan, and `test-without-building` can fail with "Failed to create a
  bundle instance" before any test runs.
- **Locks.** Use the repo's scripts or build wrapper when it has them; otherwise every `xcodebuild`
  runs under `buildlock` (the global rules). A `test-without-building` run takes the folder's lock but
  no build slot: `buildlock --folder <dd> --no-slot -- xcodebuild test-without-building …`. An
  app-hosted Mac test run also holds `buildlock --folder ~/Library/Containers/<bundle id> --no-slot`,
  so two worktrees never host the real app (its sandbox container) at once.
- **Simulators.** Lease one from the pool for each gate run (the global rules; or the repo's scripts
  do it) and release it in a trap that also clears the app:
  `trap 'simpool release "$udid" --app <bundle id>' EXIT`, so the next holder doesn't inherit the
  running app. Don't hold a lease across gates. Every simulator test run passes
  `-parallel-testing-enabled NO -collect-test-diagnostics never`: without the second flag every
  failing test, so every red proof, collects a simulator diagnostics report for minutes; the gates
  read the log, never that report. To debug a failure nobody can explain, rerun that one test without it.
- **Keep the Mac awake.** Every long gate run holds a *system* sleep assertion (`caffeinate -s`; `-i`
  alone is not enough, and xcodebuild's own assertion lets a sleeping Mac stall UI tests into
  "Timed out while synthesizing event"). A gate script does it itself, in either form: it re-executes
  itself once under `caffeinate -is` (a guard variable such as `<REPO>_CAFFEINATED` so it happens once;
  `"$@"` and the exit status kept; no re-exec, one notice line, when `caffeinate` is missing), or it
  starts `caffeinate -dims -w $$` in the background for its own lifetime. Where the gate is a list of
  commands rather than a script, or a script that does neither, each long command runs as
  `caffeinate -is <command>` (`caffeinate -is buildlock --folder <dd> -- xcodebuild test …`). A script
  that re-executes itself has script tests for the re-exec, argument boundaries, the missing tool and
  signals.
- **Wait in slices** (the global four-minute rule): a build, a test run, the gallery or a Codex round
  starts in the background with its output in a log, and the subagent waits for it in calls of 230
  seconds at most (an until-loop on the log's last line with that timeout), reading the summary lines
  only. One wait per response, alone: two waits sent together run back to back with no call between
  them, and the cache is gone. The run's own exit notification is not a wait: after five minutes it
  arrives on a cold cache, and so does a `Monitor` or a timeout set longer than 230 seconds.
- **Reading results.** Read the **exit status** and the summary line of every command; an empty grep
  is clean only if the command succeeded. The number of tests run is part of the result: zero is red,
  and a count that shrinks needs an explanation (a conditionally disabled test counts as skipped).
  Swift Testing app tests run through xcodebuild print `Executed 0 tests, with 0 failures`, which means
  nothing: read `Test run with N tests in M suites passed`. Only XCTest bundles print a real
  `Executed N tests`. A gate that refuses to run (Mac UI tests on a locked screen, say) is reported as
  not run, an owed check, never as green. Mac UI tests on a locked screen: when the repo's script has a
  virtual-machine option (`--vm`, through `macvm`), run them again with it rather than leaving them owed;
  the same summary line and exit status count, and exit 3 (`NOT RUN`) is still not run, never green.

## Red proof

Tests first: each step writes its new or changed tests before the code, runs them and records them
failing (the red proof, its summary line in the report), then writes the code and runs them green. No
revert-and-restore cycle after the fact. Only a test that could be written only after the code is
proven red the old way, and the report says why: commit the fix, revert only the fix's lines, run the
test and see it fail, restore with `git checkout -- <file>` (never a hand-written inverse), then confirm
`git status` is clean and grep the tree for any temporary marker.
A red-proof run builds incrementally in the step gates' `<dd>` and runs only the test class concerned,
never the whole suite: the landing gate and the full run cover the rest. Build once applies: an Xcode test
target is rebuilt with `build-for-testing` and run with
`test-without-building -only-testing:<Target>/<Class>`; plain `xcodebuild test -only-testing:…` only
where the platform does not allow building once; a Swift package runs `swift test --filter <Class>`.
Where the repo's script has a single-test command, that command is the red proof.
No version bump during feature work.

## Warnings

The warnings check runs once, in the landing gate, on its fresh `<dd>`; step gates skip it.
Fix every warning the branch touches or reveals, including ones that predate it. Deprecations are
fixed, never silenced (`@available`, `#warning`, suppression flags); if the fix conflicts with a
documented decision, update that decision's comment. A build-only warnings check uses
`xcodebuild -target <target>` with its own `SYMROOT` — never a scheme, so the shared build (or a
running app the scheme drives) stays untouched — and `COMPILER_INDEX_STORE_ENABLE=NO` on the command
line: without a derived-data path Xcode emits an empty `-index-store-path` and clang's hardening flag
turns into a bare warning. Keep that flag off the project files, so Xcode still indexes.

The warnings check compiles **every platform target that compiles the changed sources**, not only the
target whose folder changed: a shared package or framework change also builds the iOS (or other)
target, because a platform-conditional member called outside its `#if` passes every Mac gate and fails
only the CI archive of the other platform.

## Docs-only changes

No code: skip the build gates. `git diff --check`, every link and citation still resolves, and the
working agreement, plans index and README stay consistent.

## String Catalogs

A repo with a String Catalog: `catalog-sync --delete-stale`, then translations with `catalog-translate`
(`catalog-translate <catalog> --missing > "$TMPDIR/todo.json"`, fill each `null`, `catalog-translate
<catalog> < "$TMPDIR/todo.json"`; never edit the catalog's JSON by hand, and no Xcode MCP, which agents
don't have; a key it leaves out, with substitutions or device variations, goes to Jean for Xcode), then
`catalog-sync --skip-build` once and `catalog-sync --check --skip-build`; commit the catalog with the step. This replaces an Xcode GUI build. A repo adopts it only
after `catalog-sync --check` on its main reports "catalog unchanged"; it needs the repo's
`catalog_project`/`catalogs` registered in the repos manifest catalog-sync reads, a scheme named like the target, an iOS Simulator
destination and `SWIFT_EMIT_LOC_STRINGS = YES` on each catalog target (it refuses otherwise). `--check`
still builds, and `--skip-build` reuses a possibly stale build. catalog-sync builds into its own private
folder and takes no `buildlock` slot, but it is still a build: never run it alongside another one. A
right-to-left language (Hebrew, Arabic) also runs through `docs/right-to-left.md`, next to the tools the global
rules name (digits, the minus sign, what must not mirror, the gallery's direction-aware tests).

## This repo's gates

- **Tests first (TDD, `AGENTS.md`):** red → green → refactor. A failing XCTest in `Tests/` (the macOS
  `xFractalTests` target) first, run and seen failing for the right reason, then the smallest change,
  then refactor with the suite green. A bug fix starts with a test that reproduces it. Logic that seems
  untestable (gestures, Metal) is first checked for pure math that can move into `FractalMath.swift`;
  what truly is not testable is named in the plan and verified by hand (an owed check).
- **Project:** a new source file needs no project edit (synchronized folders). A project change is made in
  `xFractal.xcodeproj/project.xcproj` (by hand or in Xcode) and committed with the step.
- **Test gate:** the scheme, project and destination of `AGENTS.md` § Running the tests, built once and run
  without building (that section shows a plain `xcodebuild test`, which re-links and relaunches the host app
  on every run), with `<dd>` as the build folder. A step gate runs only the named test classes, every one on
  that one build: one `-only-testing:xFractalTests/<Class>` per class (the class names are the XCTest
  classes in `Tests/*.swift`). `xFractalTests` is hosted by the sandboxed Mac app, so the run also holds the
  app's container lock (`buildlock --folder ~/Library/Containers/ch.arizonasoftware.xfractal --no-slot`):

  ```sh
  caffeinate -is buildlock --folder <dd> -- \
    xcodebuild build-for-testing -project xFractal.xcodeproj -scheme xFractal-MAS -configuration Debug \
    -destination 'platform=macOS' -derivedDataPath <dd>
  caffeinate -is buildlock --folder ~/Library/Containers/ch.arizonasoftware.xfractal --no-slot -- \
    buildlock --folder <dd> --no-slot -- \
    xcodebuild test-without-building -project xFractal.xcodeproj -scheme xFractal-MAS -configuration Debug \
    -destination 'platform=macOS' -derivedDataPath <dd> \
    -only-testing:xFractalTests/<ClassA> -only-testing:xFractalTests/<ClassB>
  ```

  The build is green on `** TEST BUILD SUCCEEDED **`; the run is green on `** TEST EXECUTE SUCCEEDED **` with
  `Executed N tests`, N the named classes' test count; a `FAILED` line or zero tests is red (a class name
  that ran no test is red). Without `-only-testing` the same run is the whole suite (82 tests today, one of
  them skipped, more with each new test; a lower count is red): the landing gate and the full run only.
  macOS only, no simulator. Without a signing team the app is signed ad hoc; if signing still fails, add
  `CODE_SIGNING_ALLOWED=NO`. Red proof: the same two commands, run with the new tests before the code.
- **Warnings gate** (landing gate only): zero warnings in our own sources (Swift and `Shaders.metal`), both
  platforms, each target built with `-target` (never a scheme):

  ```sh
  caffeinate -is buildlock --folder <dd> -- xcodebuild -project xFractal.xcodeproj -target xFractalTests -configuration Debug SYMROOT=<dd>/build-mac COMPILER_INDEX_STORE_ENABLE=NO build
  caffeinate -is buildlock --folder <dd> -- xcodebuild -project xFractal.xcodeproj -target xFractalGalleryTests -target xFractalLogicTests -sdk iphonesimulator -configuration Debug SYMROOT=<dd>/build-ios COMPILER_INDEX_STORE_ENABLE=NO build
  ```

  (each test target builds its host app: `xFractal-MAS`, `xFractal-iOS`; `Tests/` also builds for iOS as
  `xFractalLogicTests`, so a test that only compiles on the Mac is caught here). Read `grep -E '(warning|error):'`
  of each log, after checking the exit status.
- **Landing gate:** on a fresh `<dd>`, the test gate above without `-only-testing` (the whole Mac suite: it
  is one small app-hosted bundle on one destination, so it stands in for the plan's named tests plus what
  the change adds) and the warnings gate (both lock the same `<dd>`, so they run one after the other); no UI
  suites (xFractal has none, so no device to pick); the gallery when the look changes (below).
- **Full run:** the test gate, the iOS run of the `xFractal-iOS` scheme (`xFractalGalleryTests` and
  `xFractalLogicTests`) with `scripts/coverage.sh`, and the full `scripts/snapshot-gallery.sh --device all`:
  `/testflight` § Test gate only.
- **Running-app check:** `xFractalTests` and `scripts/snapshot-mac.sh` are hosted by the Mac app: the check
  is `pgrep -x xFractal`.
- **Gallery:** `scripts/snapshot-gallery.sh` (the `/preview-gallery` skill), never in a step gate (a step only
  checks that its scenarios compile); when the look changes, the landing gate renders only the scenarios of
  the screens the branch changed (`--only <scenarios>`, which ends with the partial check of those scenarios
  alone, so it passes in a fresh worktree with no earlier gallery) and shows them to Jean before landing; the
  full gallery and its full check run in `/testflight`. A new or changed screen state needs its scenario
  in `GalleryTests/GalleryFixtures.swift` and `GalleryScenarios.swift`. It leases its simulator from the
  pool and runs its builds under `buildlock` (its own DerivedData): never call `xcodebuild` or `simctl`
  around it. It keeps the Mac awake on its own (`caffeinate -dims -w $$`, bound to the script's process), so it
  runs without a `caffeinate` prefix. The landing gate's run must end with `CHECK OK [en] (partial): <n> cards on
  <device>` (`<n>` the scenarios named); a run of one device with no `--only` ends with that device's pass, the same
  line; the full gallery, `--device all`, ends with `CHECK OK [en]: <n> cards on iphone, ipad and duo`. Never add a
  `#Preview`.
- **Script tests:** a change under `scripts/` also runs
  `python3 -m unittest discover -s scripts -p 'test_preview_gallery.py'`,
  `scripts/test_snapshot_gallery.sh` and `scripts/test_snapshot_mac.sh`; a change to `scripts/coverage.sh` also runs `scripts/test_coverage.sh`.
- **Frozen appcast:** `git diff --exit-code main -- docs/appcast.xml` must be clean.
- **String Catalog:** `xFractal/Localizable.xcstrings` (one catalog for both apps); the `catalog-sync`
  commands are in `AGENTS.md` § Languages. The translations are French, German, Italian, Spanish, Brazilian
  Portuguese, Japanese, Turkish, Hebrew and Arabic. `LocalizationTests` (in the landing gate; a step that
  touches the catalog names it in its step gate) fails on a key missing a translation and on a stale key.
