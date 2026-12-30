---
name: app-store-screenshots
description: "App Store screenshots", "change a headline", "retake the screenshots": render xFractal's iPhone store screenshots from the gallery captures with `app-store-screenshots`, review, upload once approved.
allowed-tools: Read, Edit, Bash, AskUserQuestion
---

# /app-store-screenshots: marketing screenshots from the gallery captures

The screenshots are rendered, never hand-made: the app's preview gallery captures every screen, and the
`app-store-screenshots` command (on PATH) lays the captures out on slides described in the repo's
`AppStore/screenshots.json`, renders each store language with headless Chromium, and writes a review page.
A public repo names the command, never where it comes from.

The app: xFractal, App Store product `xFractal-iOS` (`--app xFractal-iOS`). The captures come from
`scripts/snapshot-gallery.sh` (the `/preview-gallery` skill) and land in `previews/iphone/en/` (every device and language has its own folder; `app-store-screenshots` resolves `en-US` to the `en/` folder by itself, so the iPhone's slides are rendered with `--captures previews/iphone`, the iPad's and the Duo's with `--captures previews/ipad` / `previews/duo`; the Mac's slides and the header and search artwork, which name `mac/…` and `artwork/…`, keep the default `previews`; `AppStore/search-results.json` names its phone `iphone/board-julia-spiral-chromatic`). The slides file covers the iPhone
6.9" set (`APP_IPHONE_67`, 1320 x 2868). Store languages, in order: en-US, fr-FR, de-DE, it, es-ES, es-MX, pt-BR, ja, tr, ar-SA, he (both Spanish pages use the `es`
captures). What the captures cannot
show: the app's own text is in the store language only when the slides' captures were rendered in it, else English;
the captures are 2x (804 px wide). The localized captures, right before rendering the slides (the gallery itself stays
English): `scripts/snapshot-gallery.sh --only "$(only AppStore/screenshots.json)" --lang fr,de,it,es,pt-BR,ja,tr,ar,he`
(`previews/iphone/fr/`, …), the same with `--device ipad --only "$(only AppStore/screenshots-ipad.json)"` (`previews/ipad/fr/`, …), and `scripts/snapshot-mac.sh --lang
fr,de,it,es,pt-BR,ja,tr,ar,he` (its four windows are the Mac slides: `previews/mac/fr/`, …). `only` builds each `--only` list from the slides
files (§1).

iPhone Duo, two sets, one config each (`displayType` `IPHONE_DUO`), uploaded together per locale (§4):

- Outer display, 1398 x 2034: `scripts/snapshot-gallery.sh --device duo --only "$(only AppStore/screenshots-duo-outer.json)" --lang fr,de,it,es,pt-BR,ja,tr,ar,he`
  (captures into `previews/duo/`), then `app-store-screenshots --config AppStore/screenshots-duo-outer.json --captures previews/duo`.
- Inner display, 2853 x 2007 (landscape): `scripts/snapshot-gallery.sh --device duo --only "$(only AppStore/screenshots-duo-inner.json)" --lang fr,de,it,es,pt-BR,ja,tr,ar,he`,
  then `app-store-screenshots --config AppStore/screenshots-duo-inner.json --captures previews/duo`.

## 1. Captures

Refresh the captures first when the UI changed since the last gallery run: the slides use the gallery's PNGs by
name (`"capture": "<slug>"` or `"<slug>.dark"`). A slide that needs a screen state the gallery does not have gets a
new gallery scenario (the `/preview-gallery` rules), never a hand-made capture. When the store pages show the app in
each language, re-render the slides' captures in those languages too (`--only` and `--lang`, see the slides file
below): stale localized captures show an older UI than the English one.

Build the `--only` list from the slides files, never by hand: every phone's `capture`, from the pass's slides files, with
any folder prefix and `.dark` suffix stripped (`--only` matches scenario slugs; a run renders light and dark):

```sh
only() { python3 -c "import json,sys;print(','.join(sorted({p['capture'].rpartition('/')[2].removesuffix('.dark') for f in sys.argv[1:] for s in json.load(open(f))['slides'] for p in s['phones']})))" "$@"; }
```

Pre-render check: a missing localized capture falls back to English silently, so list every slide capture, as written
(`.dark` included), missing in English or in any language folder (a language folder beside each capture, English in `en/`); any output stops the render (the check exits 1):

```sh
python3 -c "
import json,os,sys
bad=0
for f,c in [('AppStore/screenshots.json','previews/iphone'),('AppStore/screenshots-ipad.json','previews/ipad'),
              ('AppStore/screenshots-duo-inner.json','previews/duo'),('AppStore/screenshots-duo-outer.json','previews/duo'),
              ('AppStore/screenshots-mac.json','previews')]:
    for s in json.load(open(f))['slides']:
        for p in s['phones']:
            d,_,b=p['capture'].rpartition('/')
            for l in ('en','fr','de','it','es','pt-BR','ja','tr','ar','he'):
                x=os.path.join(c,d,l,b+'.png')
                if not os.path.exists(x): print('missing',x); bad=1
sys.exit(bad)"
```

## iPad and Mac

- iPad: `scripts/snapshot-gallery.sh --device ipad` (captures into `previews/ipad/en/`), then
  `app-store-screenshots --config AppStore/screenshots-ipad.json --captures previews/ipad` (2064 x 2752,
  `APP_IPAD_PRO_3GEN_129`: the iPhone's slides and headlines, `"device": "ipad"` frames).
- Mac: `scripts/snapshot-mac.sh` (the real window, into `previews/mac/en/`), then
  `app-store-screenshots --config AppStore/screenshots-mac.json` (2880 x 1800, `APP_DESKTOP`: `"device": "window"`
  under a centred headline, `textStyle`). Upload with `--app xFractal-iOS --platform MAC_OS --display-type
  APP_DESKTOP`; the Mac version is its own version in App Store Connect.

## 2. Render

```sh
app-store-screenshots                      # every language -> .build/app-store-screenshots/<locale>/NN-<slide>.png
app-store-screenshots --locale en-US       # one language
```

It checks the slides first and stops with one line per problem: a language without text, captions that do not match a
slide's panels, a missing capture, more than the App Store's 10 screenshots. It reports a headline shrunk to fit.

## 3. Review

The review page (`.build/app-store-screenshots/index.html`) opens with one row per language, in store order. Look at
the PNGs yourself first (Read a few, the longest language above all): the headline reads, a phone is not cut where it
should not be, a pair's two halves line up. Then show Jean and wait for his go. Never upload what he has not seen.

## 4. Upload

Only inside `/release`, or when Jean asks: one call per language and display type, the files in their numbered order
(a pair's two halves must stay neighbours; the right-to-left exception is below):

```sh
app-store screenshots --app xFractal-iOS --version <v> --locale <locale> --display-type APP_IPHONE_67 \
  .build/app-store-screenshots/<locale>/*.png
```

Hebrew (`he`) and Arabic (`ar-SA`) are right to left, and the renderer lays their headlines out right to left. Whether
their storefronts show a locale's screenshots right to left too is unverified until the first upload: open the live page
on a device set to Hebrew, then Arabic. If the carousel runs right to left, the deep-zoom pair's phone only meets across
the seam when `b` is displayed to the right of `a`: swap the pair's two captions in the `ar-SA` and `he` `text` arrays of
the slides files and upload the pair's two files in reverse order for those two locales (`03-deep-zoom-b.png` before
`02-deep-zoom-a.png` in the file list); no renderer change is needed.

The two iPhone Duo sets go through the App Asset Library, not a display type: one call per locale with both sets'
files in page order (the inner display's slides, then the outer's; at most 10 together, PNG without alpha at
2853 x 2007 / 2007 x 2853 / 1398 x 2034 / 2034 x 1398). It replaces the locale's Duo placements and reuses an image
the library already holds, so a rerun with the same files only redoes the order:

```sh
app-store screenshots --app xFractal-iOS --version <v> --locale <locale> --display-class IPHONE_DUO \
  .build/app-store-screenshots-duo-inner/<locale>/*.png .build/app-store-screenshots-duo-outer/<locale>/*.png
```

`app-store check` then lists them as `IPHONE_DUO: <n> (asset library)`. Sizes, badge and the April 2027 deadline: `docs/iphone-duo.md`, next to the tools the global working agreement names.

App Preview videos are not rendered here. A repo that makes them has its own preview generator (a script in the repo, if it
has one); upload what it produces, once Jean approved it, beside the screenshots: one call per locale, or `--locale all`
for the same videos on every locale. It replaces the locale's set for that preview type and waits until App Store Connect
has processed the videos:

```sh
app-store previews --app xFractal-iOS --version <v> --locale <locale>|all --preview-type IPHONE_67 FILE...
```

At most 3 videos of 15-30 seconds per set (`IPHONE_67` is the 6.9-inch, 886 x 1920); `--frame` sets the poster frame and
`--remove-preview-type` deletes an outdated set. `check` lists each locale's videos as `App Preview videos`.

After the upload, `app-store check --app xFractal-iOS --platform IOS --version <v> --families iphone,ipad` must
report 0 problems (the Mac set: `--platform MAC_OS --families mac`).

## The slides file (`AppStore/screenshots.json`)

- `displayType`, `width`, `height`: the App Store set it renders (iPhone 6.9": `APP_IPHONE_67`, 1320 x 2868).
- `locales`: the store languages, in store order. A right-to-left locale (`ar-SA`, `he`) is laid out right to left by the renderer; its pitfalls (keyword bytes, the pair's order in the storefront) are in `docs/right-to-left.md`, next to the tools the global working agreement names.
- `slides`: in display order. Each has an `id`, a CSS `background`, `phones` (a `capture` and a CSS `style` that places
  and tilts it: `left`, `top`, `transform: perspective(...) rotateX/Y/Z(...) scale(...)`) and `text`: per locale, one
  `{ "title", "sub" }` per panel; `\n` breaks the title. A right-to-left locale (`he`, `ar-SA`) is laid out right to
  left by the renderer; write its headlines as plain text, no direction marks.
- Captures in the app's own languages: a capture `X` (or `dir/X`) shows as `<locale>/X` or `<language>/X` (`dir/fr/X`)
  in the locale that has one; a locale without one shows the English capture. The gallery itself stays English: render
  only the slides' captures in each other store language, right before rendering the slides (`scripts/snapshot-gallery.sh
  --only <the slides' captures> --lang fr,de`, the same for each device family). Never a full gallery in another
  language.
- `"device"` per phone: `"iphone"` (the default), `"ipad"` (a thin uniform bezel, no island: the iPad set, 2064 x 2752,
  `APP_IPAD_PRO_3GEN_129`, from an iPad gallery pass), `"duo"` (the iPhone Duo's inner display: an open book with a thin
  bezel and a hinge line, no island; the inner set, 2853 x 2007, from a `--device duo` gallery pass), `"duo-outer"` (its
  outer display: the iPhone rim with the Duo's asymmetric corners, no island; the outer set, 1398 x 2034, from the
  phone-sized captures of that pass) or `"window"` (a Mac window capture shown at its natural size with
  a shadow, no frame: the Mac set, 2880 x 1800, `APP_DESKTOP`). A config-level `"textStyle"` adds CSS to every headline
  block (e.g. centred above a Mac window). One slides file per set; upload each with its own `--display-type` (the Mac
  set with `--platform MAC_OS`; the two Duo sets together with `--display-class IPHONE_DUO`, §4).
- A phone can also carry its device chrome: `"statusBar": "dark"` or `"light"` (9:41, signal, Wi-Fi and battery in the
  color the screen under them needs) and `"buttons": true` (action, volume and side buttons).
- `"panels": 2` makes a pair: one canvas two screenshots wide, cut in two, so one phone can lie across the seam. Its
  two titles read as one sentence ("A trillion times deeper" / "and every detail stays sharp").

## The product page header and the search results asset

On iOS 27 and later the App Store shows a creative asset at the top of the product page and in search results
(without one, it falls back to screenshots and previews). xFractal gives each its own image (a universal 5244 x 2950
image could serve both, but each place wants a different layout): PNG, no alpha, no text, one per placement for every
language. The sizes: a **universal** image 5244 x 2950 (16:9), the **header** 3840 x 1646 (21:9), the **search
results** asset 3:2 (1920 x 1280 to 3840 x 2560). Each has a slides file (`"max": 1`, one slide, no `text`: a text-less
image serves every language), rendered by the same command into `.build/app-store-<slides file name>/`:

```sh
scripts/snapshot-gallery.sh --only artwork                       # the full-size backgrounds, into previews/artwork/
app-store-screenshots --config AppStore/header.json              # -> .build/app-store-header/en-US/01-header.png
app-store-screenshots --config AppStore/search-results.json      # -> .build/app-store-search-results/en-US/01-search-results.png
```

- **Header** (3840 x 1646, 21:9): only the yellow Mandelbrot, whole and centered, no phone. The iPhone product page keeps
  just the middle of the header, so the set sits inside the header template's art safe area (x 1097..2743,
  y 493..1154, drawn on the review page).
- **Search results** (3840 x 2560, 3:2): the Mandelbrot on the left, an upright phone with its status bar and buttons
  (`"statusBar"`, `"buttons"`) showing the Julia Spiral in Chromatic (colour, little black: the
  `board-julia-spiral-chromatic` scenario) on the right, vertically centered and whole. The search template's
  art safe area is x 836..3004, y 765..1795.
- Simple, as Apple asks: a plain field, one motif, no tilt; a phone showing the app is upright with its device chrome,
  the way Apple's own examples look. `"backgroundImage"` names the full-size render among the captures
  (`artwork/<name>`); `"guides"` draw the art safe areas above on the review page (the universal one is
  x 1921..3323, y 660..1622). The backgrounds are `GalleryFixtures.artwork`
  (`mandelbrot-header`, `mandelbrot-search`) rendered at their exact size by the app's own Metal renderer: never upscale a
  screen capture to that size.
- Upload: `app-store creative --app xFractal-iOS --placement header FILE` (then `--placement search` with the other
  file; `both` would upload a universal image) puts it in the asset library (reused when the same file is already there); with `--version <v>` (an editable
  version) it is placed on every locale, replacing the previous one. It goes through App Review with that version.
- A localized image (one whose phone shows each locale's capture, or that carries text) is rendered per locale and
  uploaded one call per locale, `app-store creative --placement <p> --version <v> --locale <l> FILE`; a text-less
  image is one upload for every locale (xFractal's two are text-less, rendered from the English captures only). Uploads
  happen in `/release` §6, after Jean approved the renders.

## Rules

- The screenshots must show the app's real UI (App Review): tilted is fine, a mock-up of a screen the app does not have
  is not. Keep the tilt moderate so the UI stays readable.
- Headlines in every store language, written in the tone of that language's store description (formal or informal
  address as it does). Keep claims to what the description already says.
- A new or changed headline in a language Jean does not read gets checked against Apple's glossary and a blind
  back-translation; record the result in the repo's translation-check review file.
- No Apple product artwork in the repo: the phone is drawn in CSS by the renderer.
- The output (`.build/`) and the captures are not committed; the slides file is.

The slides today: the hero (Mandelbrot, orange), the deep-zoom pair (the `board-mandelbrot-deep-zoom-chromatic`
scenario, which exists for it, on green), the four fractal families (Newton, Julia, Multibrot fanned out) and the
Controls sheet. French uses "vous", German "Sie", Italian "tu", as the store descriptions do.
