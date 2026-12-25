# Issue #24: the preview gallery moves to the shared folder layout (one page, one full check)

Revision 2 (after review round 1, codex: a PNG at the top is reported, never deleted by the migration; the Mac windows
and the artwork are judged against the names the store slides use; an English gallery always lists every scenario, so
three partial galleries cannot pass the full check; coverage is `iphone/en` only; the artwork and the Mac pass follow
`PREVIEW_GALLERY_OUT`; the landing command renders French and the Mac before the full check). Revision 3 (after
review round 2, codex: every import writes the scenario list, `scenarios.json`, and the full check holds each English
gallery to it, so a migrated or `--only`-built gallery cannot pass; the first-partial filter is as before;
`snapshot-mac.sh` gets a stub test of its three changes). Revision 4 (after review round 3, codex, no blocker: a
flat manifest moved by the migration drops the destination's `scenarios.json`). Three review rounds ran, the cap.
Revision 1.
Status: implemented (pull request for issue 24). Scope: the six boxes of the issue. Scripts, their tests, one slides
file, skills and docs; no app code, no Swift. The pull request says `Closes #24`.

## Problem

- The `preview-gallery` skill's shared layout allows a repo its own tree but fixes four things
  (`.claude/skills/preview-gallery/SKILL.md:267-272`): only the page at the top of `previews/`; one folder per
  platform; `--check` lists every PNG in every folder and fails on one no scenario expects, wherever it lies; the full
  check follows the last import and covers every platform. Decision of 2026-12-24 (the issue): migrate the scripts,
  keeping the per-language galleries.
- Today's tree breaks all four (`SKILL.md:273-279`, `scripts/preview-gallery.py:122-130`):
  - the iPhone has no folder: its galleries are `previews/<lang>/`, the iPad's `previews/ipad/<lang>/`, the Duo's
    `previews/duo/<lang>/`;
  - every folder has its own `index.html` (`build_page`, `preview-gallery.py:230-344`), and nothing is at the top;
  - `--check` judges one folder (`do_check`, `preview-gallery.py:439-467`: `out.glob("*.png")`), so a PNG anywhere
    else is never seen and no check spans the devices;
  - `snapshot-gallery.sh` renders one device per run and ends with that folder's check
    (`scripts/snapshot-gallery.sh:495-504`); the device's folder reaches the page script through an exported
    `PREVIEW_GALLERY_OUT=…/ipad` (`snapshot-gallery.sh:104-123`), not through `--platform` (the import at line 495
    passes none).
- The App Store screenshot commands read those folders: `--captures previews` for the iPhone and the Mac,
  `previews/ipad`, `previews/duo` (`docs/app-store-screenshots.md:9-22`,
  `.claude/skills/app-store-screenshots/SKILL.md:15-30, 53-55, 66-69`); `AppStore/search-results.json:16` names an
  iPhone capture by its bare slug beside `artwork/mandelbrot-search`.

## Design

### The tree

```
previews/
  index.html                        the only page: every device, every language rendered
  iphone/<lang>/                    <slug>.png, <slug>.dark.png, manifest.json, scenarios.json, calibration.json
                                    (and coverage.json in iphone/en/)
  ipad/<lang>/                      the same
  duo/<lang>/                       the same
  mac/<lang>/<window>.png           the Mac windows (snapshot-mac.sh), PNGs only
  artwork/<name>.png                the store artwork, no language
```

This is the per-platform variant the skill allows (manifest and coverage in each platform folder, an unnamed image
reported where it lies, no `data/`, no `other/`), with xFractal's language folders inside each platform. Only the
iPhone moves (`previews/<lang>/` → `previews/iphone/<lang>/`); `ipad/`, `duo/`, `mac/` and `artwork/` keep their paths
and lose their own pages.

### `scripts/preview-gallery.py`

1. **Folders.** `base_dir()` is `PREVIEW_GALLERY_OUT` or `previews/`, always the top. `gallery_dir(platform, lang)` is
   `base/<platform>/<lang>`. The `PLATFORM` global and the "a `PREVIEW_GALLERY_OUT` that already ends in the device's
   folder" rule (`preview-gallery.py:122-130`) go. `--platform iphone|ipad|duo` has no default: `--import`,
   `--coverage` and `--check --only` read a missing one as `iphone` (as today); `--check` alone is the full check.
2. **Migration**, `migrate(base)`, run first by `--import`, `--check`, `--coverage` and `--page` when `base` exists.
   Each action is one file and safe to repeat, so an interrupted migration is finished by the next command:
   - for each of the ten languages (`en fr de it es pt-BR ja tr ar he`, a constant, the same list as the shell's
     `--lang`), every `*.png`, `manifest.json`, `coverage.json` and `calibration.json` of `base/<lang>/` moves to
     `base/iphone/<lang>/` with `os.replace`. A flat file always replaces one already there: a flat file exists only
     before a migration, in the rest of an interrupted one, or after an older copy of the script ran again, and in all
     three it is the newer one. When the file moved is a `manifest.json`, the `scenarios.json` of the destination is
     deleted: the list recorded for the manifest it replaces says nothing of an old script's one, so that gallery
     fails the full check until it is rendered again (review round 3). The folder's `index.html` is deleted, then the folder removed when empty;
   - `index.html` in every `<iphone|ipad|duo>/<lang>/` is deleted (only the top page remains);
   - `manifest.json` at the top is deleted (the pre-language layout). A `*.png` at the top is **not** deleted: the
     full check reports it as stray. The English import's cleanup of the top (`preview-gallery.py:175-179`) goes.
   It prints one line when it moved or deleted something (`migrated the flat gallery: <n> file(s) moved, <k> old
   page(s) removed`) and nothing otherwise. `mac/` and `artwork/` are not touched.
3. **Import.** `do_import(source, partial, platform, lang)` keeps its logic (`preview-gallery.py:168-227`) on
   `gallery_dir(platform, lang)`: a full import clears that folder's images, manifest and calibration and keeps its
   `coverage.json`; a partial one merges as today, the first-partial filter included. One addition: every import,
   full or partial, writes `scenarios.json` beside the manifest: the slugs of the run's own manifest, which lists
   every scenario whatever `--only` rendered (`GalleryTests/SnapshotGalleryTests.swift:100-134` appends an entry for
   each scenario, selected or not). It is the scenario list the full check holds an English gallery to; a full import
   replaces it. It ends by rebuilding the top page.
4. **One page**, `build_page(base)`, written to `base/index.html` from what is on disk: every
   `<device>/<lang>/manifest.json`, and the PNGs of `mac/<lang>/`. It reuses today's card markup, appearance switch
   and stylesheet (`preview-gallery.py:235-343`), with:
   - a section per device, in the order iPhone, iPad, iPhone Duo, Mac (`id="iphone"`, …), each holding one block per
     language (`<div class="lang" data-lang="fr" lang="fr">`) with today's group sections inside; image links are
     relative (`ipad/fr/<slug>.png`); section and figure ids carry the device and language
     (`ipad-fr-<slug>`), so they stay unique;
   - a language picker (a `<select>` of the languages found in any folder, English first, hidden when English is the
     only one). The choice is `data-lang` on `<html>`, kept in `localStorage` like the appearance; one generated CSS
     rule per language hides the other blocks, so nothing but the picker needs script. A device without a gallery in
     the chosen language shows one line, "Not rendered in French";
   - the Mac section: one figure per window PNG, one image each (the Mac pass renders no dark pair);
   - the navigation: the devices, then the groups of each;
   - the "App coverage" section from `iphone/en/coverage.json` (`coverage_section`, unchanged).
   The page holds no absolute path (public repo; the existing test of that reads the new page). `--page` is a new
   command that migrates and rebuilds the page, for `snapshot-mac.sh`.
5. **The checks.** The body of `do_check` (`preview-gallery.py:439-683`) becomes `check_gallery(out, lang, only,
   measure, check_render_scale)`, which returns its problems, its cards and its skipped entries instead of printing;
   `do_check(platform, lang, measure, check_render_scale=True, only=None)` keeps its name and keyword (the contract
   tests patch it, `test_preview_gallery.py:26-34`) and prints.
   - **Partial check**: `--check --only P [--platform p] [--lang l]`, and `--check --platform p [--lang l]` (one
     device's pass). One folder, judged as today. Line: `CHECK OK [en] (partial): <n> cards on <device>, light and dark
     complete and correctly rendered…` (today's line plus the device; `CHECK FAILED [en] (partial) (<k>):`). A pass
     that selects nothing still fails.
   - **Full check**: `--check` with no `--platform` and no `--only` (`--lang` is refused there, exit 2). In one run:
     - `iphone/en`, `ipad/en` and `duo/en` must each have a manifest: `duo/en: no gallery (scripts/snapshot-gallery.sh
       --device duo)` otherwise;
     - every `<device>/<lang>/` folder that has a manifest, English or not, is judged by `check_gallery` against its
       own manifest (a language folder holds the store captures only, so its manifest is its scenario list);
     - each English folder is complete against its scenario list: without a `scenarios.json` it is `ipad/en: imported
       before the layout change, render it again (scripts/snapshot-gallery.sh --device ipad)` (a migrated gallery,
       which may be a partial one: nothing in an old manifest tells); a slug of `scenarios.json` that the manifest
       lacks is `ipad/en: not rendered: <slug>` (a gallery made of `--only` runs);
     - the three English `scenarios.json` name the same scenarios: `ipad/en: scenario not in this gallery: <slug>` (a
       device whose gallery predates a new scenario);
     - a language folder's slug that its device's English `scenarios.json` does not have is `iphone/fr: no longer a
       scenario: <slug>`;
     - every PNG under `previews/` (`rglob`) lies in a `<device>/<lang>/` folder with a manifest, in `mac/<lang>/` or
       in `artwork/`: anything else (the top, a device folder outside a language, an unknown folder) is `stray image
       (no gallery): <relative path>`;
     - a PNG in `mac/<lang>/` or `artwork/` must be one the store slides name: the `capture` and `backgroundImage`
       values that start with `mac/` or `artwork/` in `AppStore/*.json` (`mac/mac-mandelbrot`,
       `artwork/mandelbrot-header`, …; `PREVIEW_GALLERY_SLIDES`, a folder, replaces `AppStore/` in the contract tests,
       as `PREVIEW_GALLERY_SCENARIOS` does for the scenario files). Another one is `stray image (no slide names it):
       mac/en/x.png`. A named one that is absent is not a failure (the Mac pass and the artwork are optional).
     Problems are printed with their folder (`  ipad/en: missing: x.dark.png`). Line: `CHECK OK [en]: <n> cards on
     iphone, ipad and duo, light and dark complete and correctly rendered` (`<n>` the English cards of the three
     devices, 78 today), then `also checked: iphone/fr (8 cards), …, mac/en (4 windows)` when there is more, then each
     skipped card as `<device>/<lang>/<slug> skipped: <why>`. `CHECK FAILED [en] (<k>):` otherwise.
   - The Mac windows and the artwork get that one rule (no unknown PNG) and none of the image rules: they are store
     captures with no manifest and no light and dark pair (decision below).
6. **Coverage.** `--coverage` writes `iphone/en/coverage.json`, the one file the page reads, and rebuilds the top
   page; with `--platform` other than `iphone` or `--lang` other than `en` it exits 2 (the coverage is the app's, not a
   device's or a language's).

### `scripts/snapshot-gallery.sh`

1. The `ipad` and `duo` blocks stop exporting `PREVIEW_GALLERY_OUT` (`snapshot-gallery.sh:108-110, 120-122`); the
   import and both checks pass `--platform "$DEVICE"` (`:495-503`).
2. A run of one device with no `--only` ends each language with `--check --platform "$DEVICE" --lang "$lang"` (that
   device's pass, the partial line); an `--only` run is unchanged but for the device on its line.
3. **`--device all`**: the three devices one after the other, then the full check. After the lock is taken and the
   holder line written, the script runs itself once per device (`iphone`, `ipad`, `duo`) as a child
   (`XFRACTAL_GALLERY_PASS=1 "$0" --device <d> --no-open` plus the caller's `--only`, `--lang` and `--verbose`), stops
   at the first pass that fails with its status, then, when the run has no `--only`, runs `preview-gallery.py --check`
   and opens the page. The child keeps the parent's lock and `caffeinate` (it inherits `XFRACTAL_GALLERY_LOCKED` and
   `XFRACTAL_GALLERY_CAFFEINATED`) and, with `XFRACTAL_GALLERY_PASS` set, neither writes nor empties the holder line,
   which stays the parent's for the whole run. Each child leases, builds, tests, imports, checks its pass and releases
   as a one-device run does today, so no lease is ever held across two devices. The parent holds no lease: on INT,
   TERM or HUP it sends TERM to the running child, waits for it (the child's own cleanup releases its lease and bounds
   itself; the parent never kills it outright), empties the holder line and exits 130, 143 or 129, with the same 2 s
   rule for a repeated signal as `cleanup_signal` (`:338-344`). `--device all` with `SIMULATOR_UDID` or `--shutdown`
   exits 2 (one simulator is not three; name the device); `--keep-booted` is not passed on (fallback: the next pass
   would wait for the simulator left booted).
4. The page that opens is `${PREVIEW_GALLERY_OUT:-$ROOT/previews}/index.html` (`:507-510`).
5. The artwork goes to `${PREVIEW_GALLERY_OUT:-$ROOT/previews}/artwork` (`:455-456`, today always `$ROOT/previews`),
   so every writer and the page share one top folder.
6. `--device` stays `iphone` by default (decision below). The header comment is rewritten to the new paths.

### `scripts/snapshot-mac.sh`

`previews/mac/<lang>/` is unchanged, under `${PREVIEW_GALLERY_OUT:-$ROOT/previews}` (`snapshot-mac.sh:41`). Before it writes a language's windows the script deletes that folder's `*.png`
(a renamed window leaves no stray), and it ends with `python3 scripts/preview-gallery.py --page`, so the Mac shows on
the page.

### The App Store screenshot commands

`app-store-screenshots` resolves a capture to the language folder beside it (`localizedCapture`: `<dir>/<lang>/<base>`,
English in `en/`), so only the captures folder changes:

- iPhone: `app-store-screenshots --captures previews/iphone` (was the bare command). Without the option the renderer
  stops with "capture … not found", it never falls back silently.
- iPad, Duo: `--captures previews/ipad`, `previews/duo`, unchanged. Mac (`"capture": "mac/mac-…"`) and the header
  (`artwork/…`): the default `previews`, unchanged.
- `AppStore/search-results.json:16`: `"capture": "iphone/board-julia-spiral-chromatic"` (it stays on the default
  `previews`, beside `artwork/mandelbrot-search`).
- The skill's pre-render check maps `AppStore/screenshots.json` to `previews/iphone`
  (`.claude/skills/app-store-screenshots/SKILL.md:53`); the iPhone lines of the skill and of
  `docs/app-store-screenshots.md` name `previews/iphone/<lang>/`.

### Text

- `.claude/skills/preview-gallery/SKILL.md`: the repo's layout paragraph (`:273-279`) and item 7 (`:339-342`) are
  rewritten to the tree above; the paths, check lines and "one device per run" sentences at `:24, 35, 49-53, 60-66,
  92-116, 144-154, 244-248, 346-348, 366-368` follow (the page at the top, `previews/iphone/en`, `--device all`, the
  full check's line and what it covers, the language folders now inside the full check).
- `AGENTS.md:42-64` (the command list and the bullets), `.claude/skills/develop/gates.md:207-216` (a one-device run
  ends with the partial line; `--device all` with `CHECK OK [en]: <n> cards`),
  `.claude/skills/testflight/SKILL.md:188-191` (the full gallery is `scripts/snapshot-gallery.sh --device all
  --no-open`, ending with `CHECK OK [en]:`), `.claude/skills/app-store-screenshots/SKILL.md`,
  `docs/app-store-screenshots.md`.

## Alternatives rejected

- **The default tree** (`data/manifest.json`, `other/`, images in `<platform>/` with no language): one manifest cannot
  hold a per-language gallery, and the decision keeps the language galleries. The skill allows the per-platform
  variant.
- **Keep the iPhone at `previews/<lang>/`**: "one folder per platform" is one of the four fixed rules.
- **`--device all` as the default**: a bare `scripts/snapshot-gallery.sh` would take three simulators and about three
  times as long with no warning, and the 50 lifecycle cases that call it bare would all change meaning. The one-device
  default stays; the full gallery is asked for by name.
- **A loop over devices inside one process** instead of child passes: the lease, the fallback's marker and simulator
  name, the cleanup and the signal rules are all written for one device per process (`snapshot-gallery.sh:104-123,
  346-390`); re-running the script per device reuses them untouched.
- **Prefixing the slides' captures with `iphone/`** so the bare `app-store-screenshots` keeps working: the skill's
  `only()` builds the `--only` list from those names, which must stay bare slugs. One option on the command is smaller.
- **A manifest for the Mac windows and the artwork** so the check can judge them: a new file format for four windows
  and two images. The store slides already name them, so the check reads the names there (review round 1).
- **Deleting a PNG found at the top** (today's English import does): the layout rule wants it reported, and a
  migration that deletes it hides it from the check (review round 1).
- **Leaving the signals of `--device all` to `scripts/gallery-lock.py`** (review round 1): the holder signals its one
  child, the parent run, which must still pass the signal to the pass it started and wait for that pass's lease
  release. The parent reuses the script's own rule for a repeated signal, nothing more.

## Test plan

Each test is written first and seen failing. No by-hand check replaces a test; two real runs follow them because no
stub proves the three scripts and the renderer agree on the paths (see the landing command).

`scripts/test_preview_gallery.py` (step 1). The helper's `en` becomes `previews/iphone/en`, `check()` passes
`--platform iphone` unless the test asks for the full check, and the page is `previews/index.html`; the existing rule
tests (check, import, flags, regions, fold, glass, measure, partial) keep their assertions on the folder's own
messages. New or rewritten:

- `LayoutTests.test_import_lands_in_the_device_and_language_folder`: `--import` → `iphone/en/manifest.json`,
  `--platform ipad --lang fr` → `ipad/fr/`; the only file at the top is `index.html`; no `index.html` below it.
- `LayoutTests.test_platform_comes_from_the_option_not_the_output_path`: with `PREVIEW_GALLERY_OUT=<top>/ipad` the
  import lands in `<top>/ipad/iphone/en` (the old suffix rule is gone); replaces
  `PartialCheckTests.test_platform_names_the_device_gallery`.
- `MigrationTests.test_flat_language_folders_move_under_iphone`: a flat `en/` and `fr/` (PNGs, manifest, coverage,
  calibration, page) → `iphone/en`, `iphone/fr`, pages gone, flat folders gone, `--check --platform iphone` passes.
- `MigrationTests.test_migration_resumes`: half the files already moved by hand → the command moves the rest and
  loses none; a second run prints no migration line.
- `MigrationTests.test_a_flat_file_replaces_the_one_already_moved`: the same name on both sides → the flat bytes win.
- `MigrationTests.test_a_flat_manifest_drops_the_recorded_scenario_list`: `iphone/en` complete with its
  `scenarios.json`, then a flat `en/manifest.json` of one scenario (an old script ran again) → after any command the
  `scenarios.json` is gone and the full check says `iphone/en: imported before the layout change`.
- `MigrationTests.test_device_folders_lose_their_pages_and_keep_their_files`: `ipad/en/index.html` deleted, its PNGs
  and manifest byte-identical; `mac/en/x.png` and `artwork/bg.png` untouched.
- `MigrationTests.test_a_png_at_the_top_is_kept_and_reported`: replaces
  `EnglishFolderTests.test_english_import_removes_the_old_root_layout`: after an import the top `manifest.json` is
  gone, the top `index.html` is the new page, `board-julia.png` at the top is still there and the full check names it
  stray.
- `ImportTests.test_every_import_writes_the_scenario_list`: a full import and a first partial one (one scenario
  rendered of three) both leave a `scenarios.json` with the three slugs; the partial manifest still holds one entry.
- `MigrationTests.test_a_migrated_gallery_fails_the_full_check_until_rendered_again`: three legacy English galleries
  (a flat iPhone one, `ipad/en`, `duo/en`), each a matching manifest of one scenario with its pair and no
  `scenarios.json` → the full check fails with `imported before the layout change` for each device; the partial
  check of that scenario still passes.
- `MigrationTests.test_every_command_migrates`: `--check`, `--coverage`, `--page` each migrate a flat gallery.
- `PageTests.test_one_page_shows_every_device_and_language`: imports on three devices, French on two, a Mac PNG →
  one page with the four device sections, links `ipad/fr/<slug>.png` that exist on disk, the language picker listing
  `en` and `fr`, "Not rendered in French" for the device without it, unique ids, no absolute path.
- `PageTests.test_english_only_gallery_has_no_language_picker`.
- `FullCheckTests.test_three_devices_pass_in_one_run`: `CHECK OK [en]: 9 cards on iphone, ipad and duo`, no
  `(partial)`; replaces `test_full_check_line_has_no_partial_mark` and the `CHECK OK [en]: 3 cards` assertions.
- `FullCheckTests.test_a_missing_device_fails`: iPhone and iPad only → `duo/en: no gallery`, exit 1.
- `FullCheckTests.test_a_problem_names_its_folder`: a missing dark image on the iPad → `ipad/en: missing: …`.
- `FullCheckTests.test_language_folders_are_judged_too`: a French folder missing an image fails the full check; a
  complete one is listed on the `also checked:` line.
- `FullCheckTests.test_devices_must_name_the_same_scenarios` and `test_a_language_slug_that_is_no_longer_a_scenario_fails`.
- `FullCheckTests.test_a_png_outside_the_galleries_is_stray`: at the top, in `ipad/`, in `watch/en/`.
- `FullCheckTests.test_mac_and_artwork_pngs_must_be_named_by_a_slide`: with a scratch slides folder naming
  `mac/mac-hero` and `artwork/bg`, `mac/en/mac-hero.png`, `mac/fr/mac-hero.png` and `artwork/bg.png` pass, `mac/en/x.png`
  and `artwork/y.png` are stray, and the check passes with no Mac or artwork file at all.
- `FullCheckTests.test_three_partial_english_galleries_fail`: `--partial` imports of one scenario on the three devices
  → the full check fails with `not rendered: <slug>` for the two other scenarios of each device (the manifests
  match, the galleries are not complete).
- `FullCheckTests.test_skipped_cards_are_named_with_their_folder`, `test_lang_is_refused_with_the_full_check`.
- `PartialCheckTests`: the lines gain `on iphone` / `on ipad`; `test_a_device_pass_is_a_partial_check`
  (`--check --platform ipad` passes with no iPhone or Duo gallery).
- `CoverageTests`: the section is read from the top page; `test_full_import_keeps_coverage` unchanged in meaning;
  `test_coverage_is_the_iphone_english_file_only` (`--coverage X --platform ipad` and `--lang fr` exit 2 and write
  nothing).

`scripts/test_snapshot_gallery.sh` (step 2). The stub paths move to `previews/iphone/en`, `previews/ipad/en`,
`previews/duo/en`, `previews/iphone/fr`; the page assertions become "the only page is `previews/index.html`" and
`open .*previews/index.html`. Changed and new cases:

- `pool_run`, `pool_only_no_term`: a one-device run with no `--only` ends with `^CHECK OK \[en\] (partial): .* on
  iphone` and no `^CHECK OK \[en\]: ` line.
- `pool_ipad`, `pool_duo`, `pool_ipad_only`, `pool_french`, `pool_regions`: the import and the check are called with
  `--platform <device>` and land in `previews/<device>/<lang>/`; `PREVIEW_GALLERY_OUT` is never rewritten.
- `pool_only_beside_a_gallery`: the earlier manifest is in `previews/iphone/en`; a twin with the manifest in the flat
  `previews/en` proves the run migrates it and still passes.
- `pool_all` (new): `--device all` leases `iphone`, `ipad`, `duo` in that order, releases each before the next
  acquire, ends with one `^CHECK OK \[en\]: ` line after three partial lines, opens the page once.
- `pool_all_only` (new): `--device all --only board` ends each pass with its partial line and runs no full check.
- `pool_all_pass_fails` (new): the iPad pass's test fails → exit 1, the iPad lease released, no Duo acquire, no full
  check.
- `pool_all_full_check_fails` (new): a stray PNG at the top of `previews/` → three passes pass, the PNG is still
  there, exit 1, `CHECK FAILED [en]` naming it.
- `pool_artwork_follows_the_output_root` (new): the test is given `XFRACTAL_ARTWORK_DIR=$T/previews/artwork`.
- `pool_all_signalled_term_test`, `pool_all_signalled_int_build` (new): a signal during the second pass → that pass's
  lease released, no third acquire, exit 143 / 130, the lock free and its holder line empty afterwards.
- `pool_all_holder_line` (new): during the second pass the lock file names the parent's pid, not the child's.
- `pool_all_given_udid`, `pool_all_shutdown` (new): exit 2, nothing leased.
- `all_fallback` (new, no pool): each pass boots and shuts down its own simulator, one at a time.

`scripts/test_snapshot_mac.sh` (new, step 2; `snapshot-mac.sh` had no test). A stub `xcodebuild` first on a PATH of
the stubs and the system directories (no `buildlock`, as in the lifecycle tests) prints two `mac-gallery-png <name>
<base64>` windows; `PREVIEW_GALLERY_OUT` is a temp folder holding a stale `mac/en/old.png`. Cases:
`writes_under_the_output_root` (the two PNGs are in `$T/previews/mac/en/`, nothing is written under the checkout's
`previews/`), `clears_the_language_folder_first` (`old.png` is gone; a `mac/fr/keep.png` of another language stays),
`rebuilds_the_page` (`$T/previews/index.html` links `mac/en/<name>.png` when the script ends), `fails_without_a_png`
(a log with no window: exit 1, as today). It joins the script tests of `gates.md` and `AGENTS.md`.

Step 3 has no test of its own (wording and one slides path); the landing command's real render covers the path.

Landing command, in the worktree (the Mac suite and the warnings gate of `gates.md` run as for every plan; no Swift
changes):

```sh
python3 -m unittest discover -s scripts -p 'test_preview_gallery.py' && scripts/test_snapshot_gallery.sh && scripts/test_snapshot_mac.sh && scripts/snapshot-gallery.sh --only board-julia-spiral-chromatic --lang fr --no-open && scripts/snapshot-mac.sh && scripts/snapshot-gallery.sh --device all --no-open && test -f previews/iphone/fr/board-julia-spiral-chromatic.png && test -f previews/mac/en/mac-mandelbrot.png && grep -q 'mac/en/mac-mandelbrot.png' previews/index.html && app-store-screenshots --captures previews/iphone --locale en-US,fr-FR --no-open && app-store-screenshots --config AppStore/screenshots-mac.json --locale en-US --no-open && app-store-screenshots --config AppStore/search-results.json --no-open
```

The French capture and the Mac windows are rendered first, so the full check of `--device all` is the last check and
follows the last import. It must print `all lifecycle checks passed` and `CHECK OK [en]: 78 cards on iphone, ipad and
duo` with `iphone/fr` and `mac/en (4 windows)` on its `also checked:` line, and the three renders must exit 0. The
French slide takes `iphone/fr/board-julia-spiral-chromatic` because that file exists (the `test -f`) and the renderer
prefers the language folder (`localizedCapture`, tested in the tool); the other French slides fall back to English,
which is expected here. The search artwork needs `previews/artwork/`, which the iPhone pass of the full run writes.
Devices: the pool's `iphone`, `ipad` and `duo`, and this Mac (a Retina display, the Mac app closed: `pgrep -x xFractal`
prints nothing). Before it, once, the migration on a real gallery: copy (read only) the main checkout's flat
`previews/` into the worktree, run `python3 scripts/preview-gallery.py --page`, and read the page in a browser, light
and dark, with the language picker on French and on Arabic: this by-hand look is the only check of the page's
appearance, which no test can judge. Nothing is uploaded.

## Invariants

- Pure logic in `FractalMath.swift` / `FractalState.swift`, platform-agnostic math, numeric precision, the shader:
  not applicable (no Swift, no Metal).
- Product name, bundle ID, scheme names `xFractal-MAS` and `xFractal-iOS`: hold (the scripts' `xcodebuild` lines are
  not edited).
- No `#Preview`; every screen state a scenario: holds (no scenario added or removed).
- The project file: not touched. `docs/appcast.xml`: not touched (`git diff --exit-code main -- docs/appcast.xml`).
- Saved state: not applicable.
- Public repo: at risk in the new page and the migration message; held by the existing "no absolute path" test on
  the new page and by printing relative paths only. PNGs still pass through `strip_metadata`.
- Simulators and builds: every pass still leases from the pool and builds under `buildlock`; `--device all` never
  holds two leases (tested: release before the next acquire).
- Gallery lock: held by the parent for the whole `--device all` run, holder line the parent's (tested).

## Risks and rollout

- **A gate that passed now fails.** The full check judges every language folder and every stray PNG: an old capture
  folder can fail `/testflight`'s gallery. The message names the folder; the cure is to render it again or delete it.
- **`/testflight` takes longer.** Its gallery step becomes three passes (iPhone, iPad, Duo, the Duo needing the
  pool's iOS 27.1 simulator) instead of one.
- **Signals in the parent of `--device all`.** New lifecycle code; held by the new signal and holder-line cases, and
  by reusing the one-device run unchanged for every lease.
- **Existing galleries** (the main checkout's and any worktree's, all gitignored): migrated by the first command run
  there, resumably; an older copy of the script run afterwards writes a flat folder again, which the next new command
  moves (the flat file wins). Nothing to do by hand.
- **Other sessions' worktrees on the old scripts**: unaffected, each `previews/` belongs to its checkout.
- **The store commands**: a forgotten `--captures previews/iphone` stops the render with "capture not found"; it
  cannot ship English captures silently.
- Both platforms, deep zoom, saved state, Xcode Cloud (`ci_scripts/`): not touched.

## Decisions taken

- Manifest, coverage and calibration stay beside the images, in `<device>/<lang>/` (the variant the skill allows):
  each pass imports one device and one language.
- `--device` stays `iphone` by default and the full gallery is `--device all`: no surprise for a bare run. Jean can
  make `all` the default in one line.
- `/testflight`'s gallery gate becomes `--device all`: the full check needs every device, and that gate is where the
  skill puts the full check. Leaving it on the iPhone alone (ending with the partial line) is the alternative.
- The full check requires English on the three simulator devices and judges every other language folder it finds; it
  does not require a language to exist (a review run renders one device in one language).
- The Mac windows and the artwork are not required (the Mac pass needs a Retina display and the Mac app closed); the
  ones present must be named by a store slide. The Mac windows are on the page.
- Each import records the scenario list it saw (`scenarios.json`), and the full check holds an English gallery to it.
  A gallery migrated from the old layout has none and fails the full check until its device is rendered again: an
  old manifest cannot prove it is complete.
- A whole-device pass prints the partial line, as the skill names it ("that platform's partial check"); the device is
  on every partial line.
- The gate line keeps its prefix `CHECK OK [en]: <n> cards`, `<n>` now the English cards of the three devices.
- The store artwork is not shown on the page (two 3840 px backgrounds, reviewed through the store slides).
- The iPhone slides are rendered with `--captures previews/iphone`; only `search-results.json` gets a prefixed name.

## Decision left open for Jean

None.

## Steps

1. **The page script: folders, migration, one page, the full check** — `scripts/preview-gallery.py` and
   `scripts/test_preview_gallery.py` (Design § `preview-gallery.py`, items 1 to 6).
2. **The run scripts: every pass names its device, `--device all`, the Mac on the page** —
   `scripts/snapshot-gallery.sh`, `scripts/snapshot-mac.sh`, `scripts/test_snapshot_gallery.sh`,
   `scripts/test_snapshot_mac.sh` (new).
3. **Store screenshot paths, skills and docs** — `AppStore/search-results.json`, the `preview-gallery`,
   `app-store-screenshots`, `develop` (gates) and `testflight` skills, `AGENTS.md`, `docs/app-store-screenshots.md`;
   then the landing command.
