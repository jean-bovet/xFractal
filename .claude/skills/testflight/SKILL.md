---
name: testflight
description: "testflight", "TestFlight build", "send to testers": ship xFractal main (iOS and Mac) to TestFlight through Xcode Cloud. An App Store release is `/release`.
argument-hint: "[version, e.g. 2.1 — optional; the rule of §4 decides when omitted]"
allowed-tools: Read, Edit, Write, Bash, AskUserQuestion
---

# /testflight — ship main to TestFlight

Xcode Cloud (product `xFractal-iOS`) builds both App Store apps from this repo and hands them to
the internal TestFlight testers: `xFractal-iOS` (iPhone/iPad) and `xFractal-MAS` (Mac App Store).
Both share the bundle ID of the 2008 App Store app, `ch.arizonasoftware.xfractal`; they are the only
apps this repo ships.
`$ARGUMENTS` is the version to ship, when given (§4).

Facts this skill relies on:

- A push to `main` runs a build-only workflow (Build - iOS, Build - macOS). A push to `testflight`
  runs the archive workflow (Archive - iOS, Archive - macOS) and its "TestFlight Internal Testing"
  actions.
- `xFractal.xcodeproj` is checked in; `ci_scripts/ci_post_clone.sh` writes `Signing.local.xcconfig`
  from `$CI_TEAM_ID` and makes sure the Metal Toolchain runs.
- Xcode Cloud reads tester notes from `TestFlight/WhatToTest.en-US.txt`.
- No git tag: this skill makes none; the App Store release tags `v<version>` (RELEASING.md).

## How a build reaches TestFlight

- Xcode Cloud archives and uploads whatever the `testflight` branch points to, and takes the
  "What to Test" text from the notes files as they are at that commit. Nothing is archived,
  exported or uploaded from this Mac.
- Xcode Cloud numbers the build. `CFBundleVersion` in `xFractal/Info-iOS.plist` and
  `xFractal/Info-MAS.plist` is never bumped (Xcode Cloud replaces it), and a build number is never
  predicted: failed or retried builds consume numbers. Uploads need a build number above every
  earlier upload of this bundle ID (manual uploads reached 204), so Xcode Cloud's next build number
  must be set above that in App Store Connect ▸ Xcode Cloud ▸ Settings.
- **This skill is the only thing that moves `testflight`**, and it only ever fast-forwards it to
  `main`. A request for a TestFlight build is a request for this skill, never a hand push of the
  branch. Never `--force`. A repository's first run creates the branch, the same way (§1).
- It runs in the main conversation: git, a few files, a check or two — no subagent.
- It ends when `testflight` is pushed (§10). Processing, the build report and the expiry reminder
  are Jean's to ask for later (§11); never wait on Xcode Cloud after the push.
- **The `testflight` run is the cloud check.** Never read or wait for a `main` run before the push:
  to save compute hours (the global rules),
  `main` need not build in Xcode Cloud at all. The run the push starts tests and archives the
  commit that goes out; whether it succeeded is the §11 build report.
- Stop on the first failure, say which step failed and why, and leave the rest undone. Never fake
  a check that is Jean's to make.

## 1. Guards

```bash
git rev-parse --abbrev-ref HEAD                      # must be main
git status --porcelain --untracked-files=all         # must be empty
git ls-remote --exit-code --heads origin testflight  # exit 2: no such branch yet, the first run (below)
git fetch origin main testflight --tags              # tags pushed from elsewhere, for §4
git rev-list --count main..origin/main               # must be 0 (main not behind)
git merge-base --is-ancestor origin/testflight main  # must succeed
for t in xcodebuild buildlock simpool caffeinate coverage-gate python3; do command -v "$t" >/dev/null || echo "missing: $t"; done
```

- A tool the full run needs (the six above: everything §5 calls, `coverage-gate` through `scripts/coverage.sh`)
  missing from PATH: stop before any change and tell Jean how to install it (the global rules).
- Changes you did not make (modified or untracked files): never stash, commit, discard or include
  them. Name them and ask Jean what to do.
- **A leftover of this skill's own earlier run** is the one exception: when the only modified files are those
  §4 and §6 write (the version bump, the notes files) and their diff is only that, an earlier run stopped before
  §7, or Jean said no at §6. Put them back (`git restore <those files>`) and start again, so the gate runs on
  today's tree. In doubt, it is a change you did not make.
- `origin/testflight` not an ancestor of `main`: something else was pushed there; Jean sorts it out
  by hand.
- **`main` requires pull requests** (a GitHub rule): see "Protected `main`" after §8; §2 then lists
  with `git log --no-merges`. xFractal's `main` takes direct pushes today.
- **First run: `origin` has no `testflight` branch yet** (`git ls-remote` exits 2). Fetch with
  `git fetch origin main --tags` and skip the ancestor check: there is nothing to be an ancestor
  of. Every other guard holds. What goes out is all of `main` (§2), §8's push creates the branch at
  `main`, and the report says so (§10). Never create the branch any other way: its first push
  starts a build.

## 2. What goes out — new, resumed or nothing

```bash
git log --format='%h %s' origin/testflight..main
```

is exactly what the testers have not received yet. Decide which case this is now, **before any
change**, and keep the answer:

- **Resume** if `HEAD` is this skill's own release commit (§7) and `origin/testflight` is behind
  it: an earlier run committed, then stopped before the build started. Keep its version and notes,
  skip §4–§6, and continue at §7 **after its commit**: the commit already exists, so never run
  `git add` or `git commit` again; push `main` (a no-op if it is already pushed), tag if the repo tags,
  run the companion deploy when the repo has one, then §8. Every §3 check (here the "No CloudKit"
  check) runs again first: a resume never rests on the earlier run's checks.
- **Nothing new** if the range is empty: say "nothing new since the last build (`<sha>`)" and stop,
  unless Jean asks for a §11 step for that build (then do only that). If he
  explicitly wants the same commit rebuilt, make no empty commit: the `xcode-cloud` tool's
  `rebuild <number>` (see §11) starts it again, or "Start Build" in App Store Connect ▸ Xcode Cloud.
- Otherwise it is a **new release** of that range.

**On the first run** (§1) there is no `origin/testflight` and so no range to list: what goes out is
all of `main`. It is a new release, or a resume when `HEAD` is already this skill's release commit;
never "nothing new". §6 then writes the notes from what the app does, not from a commit list.

## 3. Preconditions

**CloudKit Production.** TestFlight builds of an app that syncs through CloudKit run against the
Production schema, which is deployed by hand in the CloudKit Console; such an app verifies it on
every run, resumes included, before anything is committed or pushed. **CloudKit environment of the
Release build:** such an app also checks that the archive signs the Production environment. Neither
applies here.

**No CloudKit is a check, not a statement.** The app has no iCloud entitlement
(`xFractal-MAS.entitlements` holds only the App Sandbox; the iOS target has no entitlements file), so
there is no schema to verify and no Release environment to check, and nothing is asked. But every run,
first runs and resumes included, confirms it on the tree of the commit to ship (not a range: no
`origin/testflight` needed):

```bash
git ls-tree -r --name-only <commit> | grep -i '\.entitlements$'      # exactly xFractal-MAS.entitlements
git grep -h CODE_SIGN_ENTITLEMENTS <commit> -- xFractal.xcodeproj   # only xFractal-MAS.entitlements
git grep -i -E 'icloud|cloudkit|ubiquity' <commit> -- '*.entitlements' xFractal.xcodeproj '*.xcconfig'   # empty
```

Any other entitlements file or entitlements setting, or any hit of the last command: stop and tell
Jean this section must be rewritten for CloudKit (the Production schema check, the Release
environment check and the CloudKit environments standard of the shared process) before a build.

Nothing else is asked here: the version (§4) follows its rule without a question.

## 4. Version

The version lives in `CFBundleShortVersionString` of both `xFractal/Info-iOS.plist` and
`xFractal/Info-MAS.plist`, which always carry the same value. A bump is the next minor (e.g. 2.0 → 2.1), unless
`$ARGUMENTS` names the version. On a bump, before §5's full run (which tests the bump,
uncommitted), change both plists and `MARKETING_VERSION` in
`xFractal.xcodeproj/project.xcproj` (the project's `build-settings`, read by the release checks) together, and nothing else (not `CFBundleVersion`). It must stay above the live App Store version (`app-store status --app xFractal-iOS`, both platforms).

State the version in your first message; `git tag -l "v<version>"` must be empty.

The version belongs to the next App Store release, not to one build (this repo has `/release`):
bump only when the current version already has its `v<version>` tag (it shipped; 2.0 shipped untagged and counts
as shipped too); otherwise keep it, so every TestFlight build until `/release` shares that version. Apply the rule
without asking Jean (his decision, 2026-12-24): a version in `$ARGUMENTS` is the only override, and the report
(§10) says which version went out and whether it was kept or bumped. `/release` tags the version, never this skill.

## 5. Test gate

The full run tests the tree that goes out: `HEAD` plus the §4 bump, made before the run and not yet committed. Any
other step that edits shipped sources (a translation audit that fills the catalog, say) also runs before the full
run, never after it. The release commit (§7) then adds only what the full run tested: the bump, such a step's
edits, and the notes files, which no target builds.

Built once, then run without building (`xFractalTests` is hosted by the Mac app: a plain `xcodebuild test`
re-links and relaunches it on every run):

```bash
dd="$PWD/.build/DerivedData"
caffeinate -is buildlock --folder "$dd" -- \
  xcodebuild build-for-testing -project xFractal.xcodeproj -scheme xFractal-MAS -configuration Debug \
  -destination 'platform=macOS' -derivedDataPath "$dd"
caffeinate -is buildlock --folder ~/Library/Containers/ch.arizonasoftware.xfractal --no-slot -- \
  buildlock --folder "$dd" --no-slot -- \
  xcodebuild test-without-building -project xFractal.xcodeproj -scheme xFractal-MAS -configuration Debug \
  -destination 'platform=macOS' -derivedDataPath "$dd"
```

macOS unit tests (82, one skipped), no simulator. The build must end with `** TEST BUILD SUCCEEDED **` and the run
with `** TEST EXECUTE SUCCEEDED **` and the full count. Then the same logic tests on the iOS Simulator, where code coverage works (the Mac run
writes none), and the coverage gate on that run's result bundle:

```bash
caffeinate -is buildlock --folder "$dd" -- \
  xcodebuild build-for-testing -project xFractal.xcodeproj -scheme xFractal-iOS -configuration Debug \
  -destination 'generic/platform=iOS Simulator' -derivedDataPath "$dd" -enableCodeCoverage YES
rm -rf .build/coverage && mkdir -p .build/coverage   # xcodebuild refuses an existing result bundle
(   # a subshell: its exit gives the simulator back before the gallery asks the pool for one
  udid=$(simpool acquire --spec iphone --pid $$) || exit 1
  trap 'simpool release "$udid" --app ch.arizonasoftware.xfractal' EXIT
  caffeinate -is buildlock --folder "$dd" --no-slot -- \
    xcodebuild test-without-building -project xFractal.xcodeproj -scheme xFractal-iOS -configuration Debug \
    -destination "id=$udid" -parallel-testing-enabled NO -collect-test-diagnostics never -derivedDataPath "$dd" \
    -enableCodeCoverage YES -resultBundlePath "$PWD/.build/coverage/tests.xcresult"
)
scripts/coverage.sh > <scratch>/coverage.log 2>&1; echo "exit $?"
```

The run must end with `** TEST EXECUTE SUCCEEDED **` and two `Executed` totals: the gallery bundle (36 tests, 3
skipped) and the logic bundle (`xFractalLogicTests`, 79 tests, the `Tests/` folder minus the Mac-only files); then
`scripts/coverage.sh` exits 0 with its three group lines. Then the full gallery:

```bash
scripts/snapshot-gallery.sh --device all --no-open > <scratch>/gallery.log 2>&1; echo "exit $?"
```

It renders the iPhone, the iPad and the Duo one after the other (about three times as long as one device; the Duo
needs the pool's iOS 27.1 simulator) and must end with `CHECK OK [en]:` (the full check: every device, every language
folder, no stray image); the gallery page is not shown unless Jean asks. xFractal has no UI test suites.

This is the only full run: `/develop` lands each plan on only the tests the change needs (plus the gallery
shown to Jean when the look changes), so this is the first run of everything since the last build. On a red
run, rerun the failing stage or test class by name
(the `test-without-building` command with `-only-testing:xFractalTests/<Class>`, or `scripts/snapshot-gallery.sh --only <scenarios>`); bisect across the
plans landed since the last TestFlight build (`git log <last testflight>..HEAD`, each plan's squash commit) only
when the cause is not obvious. The fix goes through `/develop`, then this gate reruns.

**Coverage gate.** Part of the full run: a logic line no test runs is a result nobody checked.
`scripts/coverage.sh` (no arguments; exit 0 green, anything else is a red gate) measures line coverage of the
repo's logic and hands the export to `coverage-gate check` (on PATH) with `scripts/coverage-thresholds.json`: a
minimum per group of files, and exclusions that each carry a written reason. Every Swift file under `xFractal/` is in
one group or excluded, so a new file cannot slip past (the gate exits 2 until it is placed).

- The app is not tested a third time: the iOS run above has code coverage on (`-enableCodeCoverage YES`) and the
  script reads its `.xcresult` (`.build/coverage/tests.xcresult`). It fails (exit 2) when the bundle is missing or
  older than a Swift file of `xFractal/`, `Tests/` or `GalleryTests/`. `scripts/coverage.sh --measure` prints today's
  numbers without checking; `scripts/test_coverage.sh` tests the script itself.
- Below a minimum: stop, like any red stage. The fix is a test, through `/develop`. Never lower a minimum, add an
  exclusion or move a file out of the measured folder to get a green run: those are Jean's decisions. A minimum
  starts at what the repo measured when the gate was added, rounded down to a whole percent, and only goes up.
- When a group measures a whole percent or more above its minimum, say so in the report (§10), so Jean can raise it;
  do not raise it in the release commit.
- This repo: groups `FractalMath` (minimum 100), `FractalState` (97) and `FractalRenderer` (67), set 2026-12-08 on
  measures of 100.00%, 97.25% and 67.42%. Excluded, each with its reason in the file: `ContentView.swift`,
  `FractalView.swift`, `xFractalApp.swift` (views and glue). Why the iOS run: `xFractalTests` is hosted by the
  sandboxed Mac app and a Mac run with `-enableCodeCoverage YES` writes no profile data (tried 2026-12-02, Xcode
  27.2), so `Tests/` also builds into `xFractalLogicTests`, an iOS target of the `xFractal-iOS` scheme.
  `FractalRenderer.swift`'s lines run because the hosted app draws while the tests run: if its number drops with no
  code change, look there first.

Stop on failure. Never gate on an Xcode Cloud run here (see "How a build reaches TestFlight").

## 6. What to Test

Read the subjects and bodies of the §2 range. Drop what no tester can see: docs, skills, planning,
tests, refactors, tooling, CI scripts, project and scheme churn, String Catalog housekeeping. Write
the rest from the tester's side:

- What they can do or will notice, not what was implemented. No ticket ids, no file names, no
  internal type names, no "fix for #…".
- Plain text, at most 4000 characters per file, no emoji (`•`, `« »` and accented letters pass).
- The What to Test file is **replaced** every build, not appended; its history is its `git log`.
- Email addresses and links follow the global rules: testers see only the public address (What to
  Test, the feedback email), and no link uses a retired domain.
- If nothing in the range is visible to a tester, write one line saying so (e.g. "No visible
  changes: build and stability work.") rather than leaving the file stale or empty.

One file, English: `TestFlight/WhatToTest.en-US.txt`, read by the internal testers on iPhone, iPad
and Mac. Bullets starting with `- `, separated by a blank line (TestFlight shows the text verbatim),
then one `Please verify: ...` sentence naming the two or three behaviors to exercise. Say when an
item concerns only iPhone/iPad or only the Mac. The one-line "no visible changes" file is a bullet
too (e.g. "- No visible changes: build and stability work.").

Show Jean every notes file in full, with the commit list it came from, and ask
(`AskUserQuestion`) for a yes or his edits. Apply edits and show again until approved. **Do not
commit before that.** If he says no (no build, not edits), put the §4 bump and the notes files back
(`git restore <those files>`) and stop.

The question names everything his yes starts, since nothing asks again after it: the push of `main`
and the push of `testflight` (xFractal has no tag here and no companion deploy).

## 7. Commit and push `main`

Stage only the files this skill changed — never `git add -A` — and end the commit message with
the session's attribution trailer. After the commit, `git diff --name-only HEAD~1 HEAD` must list only
those files: anything else was not covered by §5. On a resume (§2) the commit already exists: skip
straight to the push.

```bash
git add TestFlight/WhatToTest.en-US.txt xFractal/Info-iOS.plist xFractal/Info-MAS.plist xFractal.xcodeproj/project.xcproj   # the version files only on a bump
git commit -m "TestFlight <version>: <one-line summary>"
git push origin main
```

No tag: the App Store release tags `v<version>` (RELEASING.md), not this skill.

Push `main` and `testflight` (§8) together, right after the commit, with only the companion deploy
below between them: Jean's approval of the notes
(§6) is the go. Never wait for an Xcode Cloud run — before the commit or after the push — and never
ask again before §8.

**Companion deploy:** none. (A companion deploy is something of the repo's own that must be live
before the build exists; xFractal has none, so nothing runs between the two pushes.)

## 8. Start the build: fast-forward `testflight`

```bash
git push origin main:refs/heads/testflight
git branch -f testflight main 2>/dev/null || true   # local copy; a worktree may have it checked out
```

The push is a fast-forward by construction of §1; on the first run it creates `testflight` at
`main`. A refused push means the branch moved since; that is Jean's to resolve. Never `--force`, never push anything but `main` to `testflight`.

**Protected `main`** (optional, when `main` requires pull requests; not xFractal's case today): §7 commits on a
`testflight-<version>-<yyyymmdd>` branch, pushes it and opens a pull request into `main`, never pushing
`main`; §8 pushes that commit (`HEAD`) to `testflight` (`git push origin HEAD:refs/heads/testflight`,
`git branch -f testflight HEAD`), then `git switch main` so the checkout is not left on the release
branch. Jean merges the pull request with **Create a
merge commit** — never squash or rebase, which leave `testflight` outside `main` and fail §1 next run.
Never merge it yourself unless Jean says so (then `gh pr merge <number> --merge`, never `--squash` or
`--rebase`).

- §1 also lists open `testflight-*` pull requests (`gh pr list --state open --json number,headRefName
  --jq '.[] | select(.headRefName | startswith("testflight-"))'`). When the ancestor check fails, an
  unmerged one is the likely cause: ask Jean to merge it with a merge commit, then start again.
- A resume (§2) runs on the earlier run's `testflight-…` branch, not on `main`: push the branch (a
  no-op if already pushed), open the pull request if it is missing, then §8 (no companion deploy).
- §8: `HEAD` is `main` plus the one release commit, so the push to `testflight` is still a
  fast-forward. Never push anything but this skill's release commit there.

## 9. After the build starts

Jean installs from TestFlight on iPhone or iPad and on the Mac. Nothing more: submitting to the
App Store is a separate step (RELEASING.md, the `app-store` tool), done only when he asks.

## 10. Report — and stop

The skill is **done once `testflight` is pushed**. Do not wait for Xcode Cloud: no polling, no
background watcher, no "still running" check-ins. Report right away:

- the release commit's sha, the range that went out, the version, and whether §4's rule kept or bumped it;
- the §5 test gate's result on that tree: each part's summary line (tests run, warnings);
- the coverage gate's line per group (measured, minimum), naming any group a whole percent above its minimum;
- that pushing `testflight` started the archive, and where to follow it: App Store Connect ▸ the
  app ▸ Xcode Cloud ▸ Builds shows the run and its build number (never predict it); the
  TestFlight group gets the build when processing ends, with the notes as "What to Test";
- with a protected `main`, the pull request's URL, and that it must be merged with **Create a merge commit**
  before the next `/testflight` or `/release`;
- on a first run, that all of `main` went out and that this push created the `testflight` branch;
- that the §3 "No CloudKit" check passed on the commit that went out;
- that the build is checked only once that run finishes: its tests and archive are the check;
- how to ask for §11 later ("report Xcode Cloud build <n>", "remind me about <App>'s expiry").

## 11. Later, only when Jean asks

**Build report** — did the `testflight` branch succeed. Read the finished run — every action, not only the archive — with the
`xcode-cloud` tool (the global rules):

```bash
xcode-cloud builds xFractal-iOS --limit 3        # find the run the push started
xcode-cloud report xFractal-iOS <build number>   # warnings, errors, failed tests per action (also takes a build URL)
```

List its warnings (grouped by file) and any failed test action, even when the run says SUCCEEDED,
and offer to fix them in a follow-up commit. A failed test action on a build that reached the
testers comes first: say so plainly, so Jean can expire the build in App Store Connect.
For a failed action, `report … --logs DIR` downloads
its logs; `ci_post_clone.log` holds the post-clone script's output. Report the iOS and the Mac
archive separately: one can upload while the other fails. A run still in progress: say so and
stop; do not wait for it.

**The 90-day expiry reminder.** A push resets nothing; only a processed build does. Once the build
has processed and reached the testers — every platform's build, when there are several — read each
build's actual expiry date, take the earliest, and ask Jean once whether to create the reminder:

```bash
osascript -e 'tell application "Reminders" to make new reminder with properties {name:"<App> <version or date> (<build>) TestFlight build expires on <earliest expiry> — run /<this skill>", remind me date:date "<earliest expiry − 10 days>"}'
```

Never guess a date from the push.
