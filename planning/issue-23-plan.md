# Issue #23: the iPad App Store screenshots are rendered at 2064 x 2752

Revision 3 (after review round 2, codex: the landing command checks the expected file names, counts exactly 55
matching widths and heights, and accepts only "no match" from the old-size search). Revision 2 (after review round 1, codex: the output folder is created first; the landing command fails on a wrong
size and covers the two doc lines; headline sizes compared per locale and slide; the vertical claim corrected; all
eleven locales on the contact sheets). Status: planned, not implemented. Scope: the first three boxes of the issue. The fourth box (uploading the
new iPad set) is Jean's, at the next screenshot update: this plan uploads nothing and writes nothing to App Store
Connect, and its pull request says `Refs #23`, never `Closes #23`.

## Problem

- Decision of 2026-12-24: every app's iPad App Store set is 2064 x 2752, the current 13-inch iPad Pro size (the App
  Store's 13-inch slot accepts both sizes). xFractal's iPad set is still rendered at 2048 x 2732:
  `AppStore/screenshots-ipad.json:3-4` (`"width": 2048`, `"height": 2732`).
- Two lines still name the old size: `.claude/skills/app-store-screenshots/SKILL.md:67` and
  `docs/app-store-screenshots.md:18`. One line of the skill already names the new one (`SKILL.md:147`, commit
  `caf0184`, `Refs #23`), so the skill contradicts itself today.
- The captures are already the 13-inch iPad Pro's: `scripts/snapshot-gallery.sh --device ipad` renders on
  "iPad Pro 13-inch (M5)" (`scripts/snapshot-gallery.sh:105`), whose screen is 2064 x 2752 px, and the shared
  renderer's iPad frame is drawn for exactly that screen (`.phone.ipad`: 2168 x 2856 with 52 px of padding, so a
  2064 x 2752 screen; `tools/app-store-screenshots/render.mjs` of the shared command). Step 1 proves the capture size
  with `sips` instead of taking this on trust.

What the size change does to a slide, from the renderer (canvas `W` x `H` from the config; phones placed with
absolute `left`/`top` in px; headline box `left: 110px`, `width: W - 220`, `top: 190px`; a pair is one page `2 * W`
wide cut at `x = W`):

- The canvas grows by 16 px to the right and 20 px at the bottom (0.8 % and 0.7 %). Nothing is scaled: frames,
  captures and headline type keep their pixel sizes.
- Headlines get 16 px more room, so no headline can shrink that did not shrink before.
- The seam of the deep-zoom pair moves from x = 2048 to x = 2064. Its iPad sits at `left:964px`, so its centre
  (964 + 2168 / 2 = 2048) is exactly on the old seam: left alone, the iPad would sit 16 px off the seam.
- A phone centred on the slide (`families`, the Julia iPad: `left:-60px`, centre 1024 = 2048 / 2) would sit 8 px
  left of the new centre (1032).

## Design

The smallest change that keeps every slide as it looks today:

1. `AppStore/screenshots-ipad.json`: `"width": 2064`, `"height": 2752`. `"displayType"` stays
   `APP_IPAD_PRO_3GEN_129` (the 13-inch slot; the shared `app-store` tool and `SKILL.md:147` name it for this size).
2. In the same file, move each iPad horizontally by the amount the slide's reference line moved, so "bezel placed as
   before" holds by construction; `top`, the transforms and the scales are untouched:

   | slide | capture | `left` today | `left` after | why |
   |---|---|---|---|---|
   | hero | board-mandelbrot-first-launch | -30px | -22px | +8: same offset from the slide's centre |
   | deep-zoom (pair) | board-mandelbrot-deep-zoom-chromatic | 964px | 980px | +16: centre back on the seam (980 + 1084 = 2064) |
   | families | board-newton | -470px | -462px | +8 |
   | families | board-multibrot | 330px | 338px | +8 |
   | families | board-julia | -60px | -52px | +8: centre 1032 = 2064 / 2 |
   | controls | controls-julia-large.dark | -30px | -22px | +8 |

   Vertically nothing moves: headlines and iPads are placed from the top, so the 20 extra pixels land at the bottom
   edge. An iPad that runs past the bottom shows 20 px more of itself; one that ends above it (the centred Julia
   iPad ends near y = 2540) gets 20 px more background below, 212 px instead of 192. The contact sheet (test plan)
   is where this is judged; a slide that reads bottom-heavy gets `top` + 10 px (half the growth).
3. The two lines that still say `2048 x 2732` say `2064 x 2752`: `.claude/skills/app-store-screenshots/SKILL.md:67`
   and `docs/app-store-screenshots.md:18`. Nothing else in the repo names the old size (checked with
   `grep -rnE "2048|2732"`: the other hits are the 2048-iteration deep-zoom fixture, unrelated).

Reused, nothing new: the shared `app-store-screenshots` command and its own slide validation, `contact-sheet`,
`scripts/snapshot-gallery.sh --device ipad --only`, and the skill's `only()` one-liner
(`.claude/skills/app-store-screenshots/SKILL.md` §1). No script, test file or Swift source is added or changed.

## Alternatives rejected

- **Only change width and height.** The pair's iPad would sit 16 px off the seam and the centred slides 8 px off
  centre. Small, but the issue asks for "bezel and text placed as before", and the fix is six numbers.
- **Scale the whole slide by 2064 / 2048.** Needs a renderer change in the shared tool, resamples the captures (today
  they are shown 1:1 before the tilt), and the two ratios differ (1.0078 and 1.0073).
- **Change `displayType` to another iPad type.** Not asked; the 13-inch slot takes both sizes and the release skill
  uploads to `APP_IPAD_PRO_3GEN_129`.
- **A unit test pinning the size in the JSON.** It would restate the config; the render's own output size is the check.

## Test plan

No compiled target reads `AppStore/` (`grep -rn "screenshots-ipad"`: only the skills, docs and plans), so no XCTest
can fail or pass on this change and TDD's red step has no test to write: the checks are the render itself, measured,
then looked at. That by-hand look is needed because "nothing cut, placed as before" is a judgement on pixels of
eleven languages that no existing check makes.

All output goes under `.build/issue-23/` (gitignored). `previews/` is gitignored too, and this workspace has none.

1. **Captures (English only, this workspace).** With the skill's `only()` helper:
   `scripts/snapshot-gallery.sh --device ipad --no-open --only "$(only AppStore/screenshots-ipad.json)"` → ends with
   `CHECK OK [en] (partial): 6 cards` (it leases the pool's iPad itself). Then every slide capture is 2064 x 2752:
   `sips -g pixelWidth -g pixelHeight previews/ipad/en/<capture>.png` for the six captures the slides name (the
   `.dark` one included). A different size is a blocker: stop and report, do not resize.
   The other languages' captures are not rendered: a locale without its own capture shows the English one (the
   renderer's rule), which is enough to judge layout. Jean's next screenshot update renders them as the skill says.
2. **Before** (on the untouched config, before step 1's edit): `mkdir -p .build/issue-23` first (the log's folder
   does not exist in a fresh workspace), then
   `app-store-screenshots --config AppStore/screenshots-ipad.json --captures previews/ipad --out .build/issue-23/before --no-open > .build/issue-23/before.log`.
3. **After** (same command, `--out .build/issue-23/after`, log `after.log`), then:
   - the render exits 0 and prints `5 screenshots` for each of the 11 locales (55 files);
   - every file is 2064 x 2752: `sips -g pixelWidth -g pixelHeight .build/issue-23/after/*/*.png` shows no other size;
   - headline sizes, per locale and slide (`grep "shrunk"` of both logs; a line reads
     `[<locale>] <slide>: headline shrunk to <n>px to fit`): no locale and slide has a smaller size after than before
     (absent = the full 148 px). A size that grew, or a line that disappeared, is the expected effect of 16 px more
     room, not a failure;
   - contact sheets of all eleven locales, never the 55 PNGs one by one:
     `contact-sheet .build/issue-23/after/* -o .build/issue-23/after.png` (55 images: three sheets) and the same for
     `before`, compared sheet by sheet. On each: no headline or sub-line cut, wrapped differently or touching an edge;
     each iPad cut only where it was cut before; the deep-zoom pair's two halves meet across the seam (files `02-…-a`
     and `03-…-b` side by side); the centred Julia iPad is centred and not bottom-heavy. One full-size PNG pair (the
     deep-zoom halves) may be read to check the seam, no more.
   A slide that looks worse than before gets its `left`/`top` adjusted in the config and rendered again; say which in
   the report.
4. **Docs step:** `git diff --check`;
   `grep -nE "2048 ?x ?2732" .claude/skills/app-store-screenshots/SKILL.md docs/app-store-screenshots.md` prints
   nothing (the only two files that named the size).

Landing command (on the final tree, from the workspace root; it fails on a missing or unexpected file, an unreadable
image, a wrong size, a missing doc or a leftover old size; no `xcodebuild`, because nothing compiled changed; the
contact-sheet look above is the part no command makes):

```sh
out=.build/issue-23/after; rm -rf "$out" \
  && app-store-screenshots --config AppStore/screenshots-ipad.json --captures previews/ipad --out "$out" --no-open \
  && for l in en-US fr-FR de-DE it es-ES es-MX pt-BR ja tr ar-SA he; do
       for f in 01-hero 02-deep-zoom-a 03-deep-zoom-b 04-families 05-controls; do
         [ -f "$out/$l/$f.png" ] || { echo "missing $l/$f.png"; exit 1; }; done; done \
  && [ "$(ls "$out"/*/*.png | wc -l | tr -d ' ')" = 55 ] \
  && sizes=$(sips -g pixelWidth -g pixelHeight "$out"/*/*.png) \
  && [ "$(printf '%s\n' "$sizes" | grep -cxE ' *pixelWidth: 2064')" = 55 ] \
  && [ "$(printf '%s\n' "$sizes" | grep -cxE ' *pixelHeight: 2752')" = 55 ] \
  && { grep -nE "2048 ?x ?2732" .claude/skills/app-store-screenshots/SKILL.md docs/app-store-screenshots.md; [ $? -eq 1 ]; } \
  && git diff --check origin/main...HEAD && echo "ISSUE 23 OK"
```

Expected last line: `ISSUE 23 OK`. The five file names are the renderer's (`NN-<slide>.png`, a pair as `-a` and `-b`):
when the "before" render names them otherwise, correct the list here and say so in the report. Run it as a script
file (the worktree guard refuses compound commands typed inline).

## Invariants

- Pure logic in `FractalMath.swift` / `FractalState.swift`, tested: not applicable (no Swift change).
- Math platform-agnostic; product name, bundle ID and scheme names: not applicable, untouched.
- No `#Preview`, every screen state a gallery scenario: holds (no scenario added or changed; the six captures exist).
- Checked-in `project.xcproj`: untouched. `docs/appcast.xml`: untouched (the docs edit is
  `docs/app-store-screenshots.md` only).
- Public repo hygiene: holds. The edits are two numbers, six offsets and two doc lines; the outputs stay in
  gitignored `.build/` and `previews/`. Nothing under `.build/` or `previews/` is committed.
- Nothing ships from `/develop`: holds. No `app-store` command runs, no upload, no version bump.

## Risks and rollout

- **What people see:** the iPad App Store screenshots, but only once Jean uploads them (box 4, later). Until then
  the store keeps the 2048 x 2732 set, which stays valid. Reverting is one commit.
- **Shared renderer changes later:** the offsets assume the iPad frame of today's renderer (2168 x 2856). The render
  at Jean's next update is reviewed anyway (skill §3).
- **Pool:** the capture run needs the pool's iPad; a full pool only makes it wait.
- Both platforms, deep-zoom precision, saved state, the project file, Xcode Cloud: not touched.

## Decisions taken

- Shift the iPads 8 px (16 px on the pair) rather than leave the layout as it falls: keeps the seam and the centring
  exact; six numbers.
- `top` values unchanged unless the contact sheet says otherwise: 20 px over 2752 (0.7 %), everything anchored from
  the top; the fallback is `top` + 10 px on the slide concerned.
- `displayType` unchanged (see Design).
- English captures only for the check; localized captures and the upload belong to the next screenshot update.
- No XCTest run and no Mac build in the gate: no compiled target reads the changed files.
- The check's renders go to `.build/issue-23/`, not the default `.build/app-store-screenshots-ipad/`, so a later
  screenshot update starts from a clean default folder.

## Decision left open for Jean

None. Owed after landing, by Jean: box 4 of the issue (upload the new iPad set at the next screenshot update). The
pull request ticks the first three boxes and says `Refs #23`.

## Steps

1. **Config and render check** — render "before" on the untouched config; set 2064 x 2752 and the six `left` values in `AppStore/screenshots-ipad.json`; render "after"; run the size, shrink-log and contact-sheet checks of the test plan; commit the config.
2. **Docs** — `2064 x 2752` in `.claude/skills/app-store-screenshots/SKILL.md:67` and `docs/app-store-screenshots.md:18`; the docs checks; commit.
