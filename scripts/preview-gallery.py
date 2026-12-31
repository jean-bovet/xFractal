#!/usr/bin/env python3
r"""Build and check the xFractal preview gallery (planning/gallery-scenarios-plan.md).

The snapshot test (GalleryTests/SnapshotGalleryTests) writes `<slug>.png`, `<slug>.dark.png` and `manifest.json` into a
directory; this script imports them into previews/<device>/<lang>/ (gitignored) and builds the one page,
previews/index.html: every device and every language, one card per scenario with light and dark side by side, sections
and cards in the manifest's order.

    scripts/preview-gallery.py --import DIR [--partial] [--platform P] [--lang en]   # replace that gallery (--partial: only DIR's files)
    scripts/preview-gallery.py --check                                # the full check: every device, language and image under previews/
    scripts/preview-gallery.py --check --platform P [--lang en] [--measure]   # one device's pass (the partial check)
    scripts/preview-gallery.py --check --only PATTERN [--platform P] [--lang en]   # the partial check of one --only run
    scripts/preview-gallery.py --page                                 # migrate an old layout and rebuild the page
    scripts/preview-gallery.py --coverage-views                       # views no scenario names (informational)
    scripts/preview-gallery.py --coverage XCRESULT                    # app line coverage of a test run onto the page

The tree (the shared layout of the preview-gallery skill, per-platform variant):

    previews/index.html                the only page
    previews/<iphone|ipad|duo>/<lang>/ <slug>.png, <slug>.dark.png, manifest.json, scenarios.json, calibration.json
                                       (and coverage.json in iphone/en/)
    previews/mac/<lang>/<window>.png   the Mac windows (snapshot-mac.sh)
    previews/artwork/<name>.png        the store artwork

PREVIEW_GALLERY_OUT replaces previews/ (the contract tests, a worktree's proof run); --platform names the device, never
the path. An older tree (previews/<lang>/ for the iPhone, a page in every folder, a manifest at the top) is migrated by
the first command that runs, one file at a time, so an interrupted migration is finished by the next command; a PNG at
the top is never deleted, the full check reports it.

--coverage reads the xFractal.app target of a result bundle (`xcrun xccov view --report --json`) into
previews/iphone/en/coverage.json (paths relative to the repo, least covered file first) and rebuilds the page with an
"App coverage" section. Produce a bundle with the test gate of AGENTS.md plus `-enableCodeCoverage YES
-resultBundlePath .build/app-coverage.xcresult`; snapshot-gallery.sh collects no coverage. A bundle without that target
exits 2 and writes nothing; so does --platform other than iphone or --lang other than en. An import keeps coverage.json.
An import replaces its own folder and never touches another. Every import, full or partial, writes `scenarios.json` beside
the manifest: the slugs of the run's own manifest, which lists every scenario whatever --only rendered.
An import ends with `imported <n> image(s) into <dir>/`; a partial one adds `: <r> card(s) rendered, <k> kept from earlier
imports` (the cards this run rendered, and the others that still have an image).
--check --only PATTERN is the partial check of one --only run: only the scenarios PATTERN names (comma-separated
substrings of names or slugs, matched as the snapshot test filters them: names case-blind) are judged, by every rule
below, so it passes in a fresh worktree with no earlier gallery; images of other scenarios are not looked at, and a
PATTERN that names no scenario fails. It ends with `CHECK OK [en] (partial): <n> cards on <device>, ...`; --check
--platform P alone is that device's pass, the same line with every card. The full check (--check with no --platform and
no --only; --lang is refused there, exit 2) judges in one run: English on iphone, ipad and duo (each with a manifest and
complete against its scenarios.json, the three naming the same scenarios), every other language folder that has a
manifest against its own manifest, and every PNG under previews/ (one outside a gallery is `stray image (no gallery)`; a
PNG in mac/<lang>/ or artwork/ must be one the store slides in AppStore/*.json name, PREVIEW_GALLERY_SLIDES replaces that
folder). It ends with `CHECK OK [en]: <n> cards on iphone, ipad and duo, ...` (the English cards of the three devices),
`also checked: <folders>`, then one line per skipped card, `<device>/<lang>/<slug> skipped: <why>`. A gallery migrated from
the old layout has no scenarios.json and fails the full check until its device is rendered again.

Every check rebuilds the page first, then fails on: a scenario missing either image, a stray PNG no scenario expects, a
duplicate slug, a dark image byte-identical to its light one, an image that cannot be decoded, a blank render (every
pixel one colour), an entry (skipped ones too) without `points` and `scale` or whose `points` differ from its `size`,
an image not at the render scale of its entry (`points` times `scale`, written by the harness), an invalid or unmeasured region, the region rules (the fractal drawn, the sheet's background lit, the peek
capsule found), and `.preferredColorScheme` or `\.locale` in a scenario file (comments excluded: the light and dark
passes and -testLanguage set them; a `\.locale` line marked `// gallery: allowed, <why>` passes: a locale forced for
its region, not its language). A skipped scenario's image on disk is stray. The fractal fills most of a screen and is legitimately bright or dark,
so the mean luminance of a whole image is never judged on its own. Flags a scenario writes into the manifest:
`documentCanvas: true` (dark by design in both appearances: the pair is judged instead, the dark image's mean
luminance at least DOCUMENT_CANVAS_DELTA below the light one's), `drawsNothing: true` (a blank render is by design),
`imagery: true` (full-bleed imagery that does not darken in the dark appearance: every rule that compares the light
render's luminance with the dark one's is waived for the pair, the byte-identical rule still applies), `skipped:
"<why>"` (not rendered on this pass: the page says so and the missing pair is accepted for that reason only; the test
resolves a per-pass reason into this field). Nothing on the command line or in the environment turns the
render-scale check off: only the contract tests do, by calling do_check(check_render_scale=False) for their synthetic
images. --measure enforces everything except the peek and sheet thresholds and writes calibration.json with the
numbers those thresholds are set from.
"""
import argparse
import html
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Thresholds (planning/gallery-scenarios-plan.md, "The luminance check judges the UI regions only"). The floors are fixed:
# a measured separation or coverage below them is a finding, never a reason to lower them.
PEEK_DELTA_FLOOR = 0.03
PEEK_DELTA = 0.075   # half the smallest measured separation (0.150, Board · Replay ready)
PEEK_COVERAGE_FLOOR = 0.70
PEEK_OUTSIDE_CEILING = 0.005
PEEK_WIDTH = (120, 380)
PEEK_HEIGHT = (28, 60)
PEEK_CENTER_TOLERANCE = 40
RTL_LANGUAGES = ("he", "ar")   # the trailing side is the left one: the peek capsule sits before a fold, not after it
PEEK_FOLD_SLACK = 2   # pt: the detector's box can start a pixel or two inside the capsule's edge (iPad pass: 495.0 vs 495.5)
SHEET_COVERAGE_FLOOR = 0.50
SHEET_COVERAGE = 0.50   # half the smallest measured coverage is 0.434: the floor wins
# A translucent sheet (opening and medium detents, the regular-width form sheet) lets the board through: its region must
# read lighter in the light render than in the dark one by at least GLASS_DELTA (half the smallest measured, 0.26).
GLASS_DELTA_FLOOR = 0.10
GLASS_DELTA = 0.13
# ... and over enough of the region: the share of pixels brighter in light than in dark by GLASS_PIXEL_DELTA (a sparse
# bright/dark pattern can lift the mean alone).
GLASS_PIXEL_DELTA = 0.05
GLASS_COVERAGE_FLOOR = 0.50
GLASS_COVERAGE = 0.50
FRACTAL_MIN_STD = 0.02
FRACTAL_MEAN = (0.01, 0.98)   # the cold Julia on the Duo's wide inner display measures 0.016
# A card dark in both appearances by design (`documentCanvas`): the dark render's mean luminance is at least this far
# below the light one's.
DOCUMENT_CANVAS_DELTA = 0.05
# The scenario files --check scans for a forced appearance or language (PREVIEW_GALLERY_SCENARIOS, os.pathsep-separated,
# replaces them: the contract tests).
SCENARIO_FILES = [ROOT / "GalleryTests" / "GalleryScenarios.swift", ROOT / "GalleryTests" / "GalleryFixtures.swift"]
# A locale forced for its region, not its language (`en_US` for a 12-hour clock), says so in its line's comment.
ALLOWED_MARKER = re.compile(r"//\s*gallery:\s*allowed,\s*\S")
LOCALE_PATTERN = r"\\\.locale\b"
FORBIDDEN_IN_SCENARIOS = [(r"\.preferredColorScheme\b", ".preferredColorScheme (the light and dark passes set the appearance)"),
                          (LOCALE_PATTERN, r"\.locale (-testLanguage sets the language)")]


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def positive_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def expected_pixels(entry):
    """The pixel size a scenario's images are captured at: its `points` times its `scale` (both written by the harness from
    GallerySize), or None when either is missing or not a finite positive number (points: a list of two)."""
    points, scale = entry.get("points"), entry.get("scale")
    if not (isinstance(points, list) and len(points) == 2 and all(positive_number(v) for v in points) and positive_number(scale)):
        return None
    return round(points[0] * scale), round(points[1] * scale)


PLATFORMS = ("iphone", "ipad", "duo")   # a device's gallery is previews/<device>/<lang>/
DEVICE_TITLES = {"iphone": "iPhone", "ipad": "iPad", "duo": "iPhone Duo", "mac": "Mac"}
# The ten languages of the app, English first (the same list as snapshot-gallery.sh's --lang).
LANGUAGES = ("en", "fr", "de", "it", "es", "pt-BR", "ja", "tr", "ar", "he")
LANGUAGE_NAMES = {"en": "English", "fr": "French", "de": "German", "it": "Italian", "es": "Spanish", "pt-BR": "Brazilian Portuguese",
                  "ja": "Japanese", "tr": "Turkish", "ar": "Arabic", "he": "Hebrew"}
# The store slides (`capture` and `backgroundImage` values) PREVIEW_GALLERY_SLIDES (a folder) replaces.
SLIDES_DIR = ROOT / "AppStore"


def base_dir():
    """The top of the gallery: PREVIEW_GALLERY_OUT or previews/."""
    return Path(os.environ.get("PREVIEW_GALLERY_OUT") or ROOT / "previews")


def gallery_dir(platform, lang):
    return base_dir() / platform / lang


def language_order(lang):
    return (0, 0, lang) if lang == "en" else (1, LANGUAGES.index(lang), lang) if lang in LANGUAGES else (2, 0, lang)


def migrate(base):
    """Moves an older tree into the layout: the iPhone's previews/<lang>/ goes to previews/iphone/<lang>/, every page below
    the top is deleted, and the manifest at the top (the pre-language layout) goes. A PNG at the top is never touched: the
    full check reports it. Each action is one file and safe to repeat, so an interrupted migration is finished by the next
    command. Prints one line when it did something."""
    if not base.is_dir():
        return
    moved = removed = 0
    for lang in LANGUAGES:
        flat = base / lang
        if not flat.is_dir():
            continue
        dest = base / "iphone" / lang
        for file in sorted(flat.iterdir()):
            if not file.is_file() or not (file.suffix == ".png" or file.name in ("manifest.json", "coverage.json", "calibration.json")):
                continue
            dest.mkdir(parents=True, exist_ok=True)
            if file.name == "manifest.json":
                # The list recorded for the manifest this one replaces says nothing of an old script's: the gallery fails
                # the full check until it is rendered again.
                (dest / "scenarios.json").unlink(missing_ok=True)
            os.replace(file, dest / file.name)
            moved += 1
        if (flat / "index.html").is_file():
            (flat / "index.html").unlink()
            removed += 1
        try:
            flat.rmdir()
        except OSError:
            pass
    for page in [*base.glob("*/*/index.html"), base / "manifest.json"]:
        if page.parent.parent.name in PLATFORMS or page == base / "manifest.json":
            if page.is_file():
                page.unlink()
                removed += 1
    if moved or removed:
        print(f"migrated the flat gallery: {moved} file(s) moved, {removed} old page(s) removed")


def only_terms(pattern):
    """The terms of an --only pattern, as the snapshot test reads XFRACTAL_SNAPSHOT_ONLY: split at commas, trimmed,
    lowercased, empty ones dropped."""
    return [t.strip().lower() for t in pattern.split(",") if t.strip()]


def selected_by(entry, terms):
    """The snapshot test's filter: a term in the lowercased name, or in the slug; no term selects every scenario."""
    return not terms or any(t in entry["name"].lower() or t in entry["slug"] for t in terms)


def load_manifest(out):
    path = out / "manifest.json"
    if not path.exists():
        sys.exit(f"no {path}: run scripts/snapshot-gallery.sh")
    return json.loads(path.read_text(encoding="utf-8"))


METADATA_CHUNKS = {b"eXIf", b"tEXt", b"iTXt", b"zTXt"}


def strip_metadata(data):
    """The PNG without its text and EXIF chunks (the gallery is shown and shared: images carry no metadata)."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return data
    out, i = [data[:8]], 8
    while i + 8 <= len(data):
        length = struct.unpack(">I", data[i:i + 4])[0]
        end = i + 12 + length
        if data[i + 4:i + 8] not in METADATA_CHUNKS:
            out.append(data[i:end])
        i = end
    return b"".join(out)


def do_import(source, partial, platform, lang):
    base = base_dir()
    migrate(base)
    out = gallery_dir(platform, lang)
    source_manifest = source / "manifest.json"
    if not source_manifest.exists():
        sys.exit(f"{source} has no manifest.json: the snapshot test did not finish")
    pngs = sorted(source.glob("*.png"))
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(source_manifest.read_text(encoding="utf-8"))
    # The run's own manifest lists every scenario, whatever --only rendered: the list the full check holds English to.
    scenario_slugs = [e["slug"] for e in manifest]
    rendered = {p.name[:-len(".dark.png")] if p.name.endswith(".dark.png") else p.name[:-len(".png")] for p in pngs}
    if partial and not (out / "manifest.json").exists():
        # A first partial run in this folder (the App Store captures in another language): the gallery holds only
        # what it rendered.
        manifest = [e for e in manifest if e["slug"] in rendered]
    elif partial:
        # Merge: the entries of the slugs this run rendered replace the existing ones; every other entry that is
        # still a scenario keeps its last measured regions. A scenario that no longer exists leaves with its images.
        # A new scenario this run did not render enters the English gallery, where the check then reports it
        # missing until a full run renders it; it stays out of a language folder, which holds the slides' captures
        # only.
        # A scenario this pass skips takes this run's entry too: the skip reason is the current one.
        existing = load_manifest(out)
        by_slug = {e["slug"]: e for e in manifest}
        fresh = rendered | {e["slug"] for e in manifest if e.get("skipped")}
        merged = [by_slug.pop(e["slug"]) if e["slug"] in fresh and e["slug"] in by_slug else e
                  for e in existing if e["slug"] in by_slug or e["slug"] in rendered]
        for gone in {e["slug"] for e in existing} - {e["slug"] for e in merged}:
            for stale in (out / f"{gone}.png", out / f"{gone}.dark.png"):
                if stale.is_file():
                    stale.unlink()
        known = {e["slug"] for e in merged}
        merged += [e for e in manifest if e["slug"] not in known and (lang == "en" or e["slug"] in rendered)]
        manifest = merged
    elif not partial:
        # This folder only: previews/iphone/fr/ survives an English import.
        for stale in [*out.glob("*.png"), out / "manifest.json", out / "scenarios.json", out / "calibration.json"]:
            if stale.is_file():
                stale.unlink()
    for png in pngs:
        (out / png.name).write_bytes(strip_metadata(png.read_bytes()))
    # A scenario skipped on this pass keeps no image of an earlier run (it would be stray).
    for e in manifest:
        if e.get("skipped"):
            for stale in (out / f"{e['slug']}.png", out / f"{e['slug']}.dark.png"):
                if stale.is_file():
                    stale.unlink()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "scenarios.json").write_text(json.dumps(scenario_slugs, indent=2), encoding="utf-8")
    build_page(base)
    counts = ""
    if partial:
        # A partial import says what it brought and what it left: the cards of this run, and those of earlier imports
        # (a skipped card, or a new one no run has rendered yet, is neither).
        kept = sum(e["slug"] not in rendered and not e.get("skipped")
                   and any((out / f"{e['slug']}{suffix}").is_file() for suffix in (".png", ".dark.png")) for e in manifest)
        counts = f": {sum(e['slug'] in rendered for e in manifest)} card(s) rendered, {kept} kept from earlier imports"
    print(f"imported {len(pngs)} image(s) into {out}/{counts}")


def device_galleries(base):
    """{(device, lang): manifest} of every <device>/<lang>/ folder that has a manifest, and {lang: [PNG names]} of mac/<lang>/."""
    galleries, mac = {}, {}
    for device in PLATFORMS:
        folder = base / device
        for sub in sorted(folder.iterdir()) if folder.is_dir() else []:
            if (sub / "manifest.json").is_file():
                galleries[(device, sub.name)] = json.loads((sub / "manifest.json").read_text(encoding="utf-8"))
    folder = base / "mac"
    for sub in sorted(folder.iterdir()) if folder.is_dir() else []:
        names = sorted(p.name for p in sub.glob("*.png")) if sub.is_dir() else []
        if names:
            mac[sub.name] = names
    return galleries, mac


def build_page(base):
    """The one page, base/index.html, from what is on disk: every device's gallery in every language, the Mac windows."""
    base.mkdir(parents=True, exist_ok=True)
    galleries, mac = device_galleries(base)
    languages = sorted({lang for _, lang in galleries} | set(mac), key=language_order)
    default_lang = languages[0] if languages else "en"

    def slot(folder, dest, label, tag):
        link = f"{folder}/{dest}"
        if (base / folder / dest).exists():
            return f'<a href="{html.escape(link)}"><img src="{html.escape(link)}" alt="{html.escape(label)} · {tag}" loading="lazy"></a>'
        return '<div class="missing">missing</div>'

    def figure(device, lang, entry):
        label, slug = entry["name"], entry["slug"]
        folder = f"{device}/{lang}"
        size = entry.get("size")
        wide = isinstance(size, dict) and size.get("w", 0) > size.get("h", 1) * 0.6
        if entry.get("skipped"):
            pair = f'<div class="skipped">not rendered on this pass<small>{html.escape(str(entry["skipped"]))}</small></div>'
        else:
            pair = (f'<div class="shot shot-light">{slot(folder, slug + ".png", label, "Light")}<span class="tag">Light</span></div>'
                    f'<div class="shot shot-dark">{slot(folder, slug + ".dark.png", label, "Dark")}<span class="tag">Dark</span></div>')
        return (
            f'<figure id="{device}-{lang}-{html.escape(slug)}"{" class=wide" if wide else ""}><figcaption>{html.escape(label)}</figcaption><div class="pair">'
            f'{pair}</div></figure>'
        )

    def window(lang, name):
        title = name[:-len(".png")]
        dest = f"mac/{lang}/{name}"
        return (f'<figure id="mac-{lang}-{html.escape(slugify(title))}" class="window"><figcaption>{html.escape(title)}</figcaption>'
                f'<div class="pair"><div class="shot"><a href="{html.escape(dest)}"><img src="{html.escape(dest)}" alt="{html.escape(title)}" '
                f'loading="lazy"></a></div></div></figure>')

    def not_rendered(lang):
        return f'<p class="meta empty">Not rendered in {html.escape(LANGUAGE_NAMES.get(lang, lang))}</p>'

    sections, device_links = [], []
    for device in (*PLATFORMS, "mac"):
        blocks, found = [], False
        for lang in languages:
            if device == "mac":
                names = mac.get(lang)
                body = f'<div class="row">{"".join(window(lang, n) for n in names)}</div>' if names else not_rendered(lang)
                found = found or bool(names)
                links = ""
            elif (device, lang) in galleries:
                found = True
                groups = {}
                for entry in galleries[(device, lang)]:
                    groups.setdefault(entry["group"], []).append(entry)
                parts, links = [], []
                for title, entries in groups.items():
                    section_id = f"{device}-{lang}-group-{slugify(title)}"   # never equal to a figure's id
                    items = "".join(figure(device, lang, e) for e in entries)
                    parts.append(f'<section id="{section_id}"><h3>{html.escape(title)}</h3><div class="row">{items}</div></section>')
                    links.append(f'<a href="#{section_id}">{html.escape(title)}</a>')
                body = "".join(parts)
                links = f'<nav aria-label="{html.escape(DEVICE_TITLES[device])} groups">{"".join(links)}</nav>'
            else:
                body, links = not_rendered(lang), ""
            blocks.append(f'<div class="lang" data-lang="{html.escape(lang)}" lang="{html.escape(lang)}">{links}{body}</div>')
        if found:
            sections.append(f'<section id="{device}" class="device"><h2>{DEVICE_TITLES[device]}</h2>{"".join(blocks)}</section>')
            device_links.append(f'<a href="#{device}">{DEVICE_TITLES[device]}</a>')
    cards = sum(len(m) for (_, lang), m in galleries.items() if lang == "en")
    hide_rules = "\n".join(f'html[data-lang="{html.escape(lang)}"] .lang:not([data-lang="{html.escape(lang)}"]) {{ display:none; }}'
                           for lang in languages)
    picker = ""
    if len(languages) > 1:
        options = "".join(f'<option value="{html.escape(lang)}">{html.escape(LANGUAGE_NAMES.get(lang, lang))}</option>' for lang in languages)
        picker = f'<label class="picker">Language <select id="lang-picker">{options}</select></label>'

    page = f'''<!doctype html>
<html lang="en" data-lang="{html.escape(default_lang)}"><head>
<script>
(function(){{
  var m;
  try {{ m = localStorage.getItem('xfractal-gallery-mode'); }} catch(e) {{}}
  if (m !== 'light' && m !== 'dark' && m !== 'both') {{
    m = (window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
  }}
  document.documentElement.setAttribute('data-mode', m);
}})();
</script>
<meta charset="utf-8"><title>xFractal — screen gallery</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root {{ --bg:#f4f4f6; --ink:#1c1c1e; --muted:#6a6a70; --card:#fff; --line:#dedee3; --missing-bg:#ececf0; --accent:#3a4fb5; --accent-ink:#2c3d94; }}
html[data-mode="dark"] {{ --bg:#111114; --ink:#ececf0; --muted:#9c9ca6; --card:#1d1d22; --line:#33333a; --missing-bg:#18181c; --accent:#8191f0; --accent-ink:#a5b0f6; }}
@media (prefers-color-scheme: dark) {{
  html[data-mode="both"] {{ --bg:#111114; --ink:#ececf0; --muted:#9c9ca6; --card:#1d1d22; --line:#33333a; --missing-bg:#18181c; --accent:#8191f0; --accent-ink:#a5b0f6; }}
}}
body {{ margin:0; padding:24px 16px 48px; background:var(--bg); color:var(--ink);
  font:15px/1.4 -apple-system, "SF Pro Text", system-ui, sans-serif; }}
h1 {{ font-size:22px; margin:0 0 4px; }} p.meta {{ margin:0 0 24px; color:var(--muted); }}
h2 {{ font-size:20px; font-weight:650; margin:36px 0 16px; }}
.switch {{ display:inline-flex; gap:4px; padding:4px; margin-bottom:20px; background:var(--card); border:1px solid var(--line); border-radius:22px; }}
.switch button {{ appearance:none; border:0; background:transparent; color:var(--muted); font:inherit; font-weight:600; font-size:13px; padding:7px 16px; border-radius:18px; cursor:pointer; }}
.switch button[aria-pressed="true"] {{ background:var(--accent); color:#fff; }}
nav {{ display:flex; flex-wrap:wrap; gap:8px; margin-bottom:28px; }}
nav a {{ color:var(--ink); text-decoration:none; background:var(--card); border:1px solid var(--line); border-radius:20px; padding:7px 12px; }}
nav a:hover, nav a:focus-visible {{ border-color:var(--accent); color:var(--accent-ink); }}
section {{ scroll-margin-top:20px; }}
.row {{ display:flex; flex-wrap:wrap; gap:16px; align-items:flex-start; }}
figure {{ margin:0; width:320px; }}
figure.wide {{ width:480px; }}
figcaption {{ padding:0 4px 8px; font-weight:600; }}
.pair {{ display:flex; gap:8px; }}
.shot {{ width:150px; }}
.wide .shot {{ width:236px; }}
.shot img, .shot .missing {{ width:100%; display:block; border:1px solid var(--line); border-radius:16px; background:var(--card); box-sizing:border-box; }}
.shot .missing {{ aspect-ratio:9/19.5; display:flex; align-items:center; justify-content:center; color:var(--muted); font-size:12px; background:var(--missing-bg); }}
.shot .tag {{ display:block; text-align:center; font-size:11px; color:var(--muted); margin-top:4px; }}
.skipped {{ width:100%; aspect-ratio:9/9; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:6px; text-align:center;
  padding:12px; box-sizing:border-box; color:var(--muted); font-size:12px; border:1px dashed var(--line); border-radius:16px; background:var(--missing-bg); }}
table {{ border-collapse:collapse; font-size:13px; }} td, th {{ padding:3px 12px 3px 0; text-align:left; }}
.skipped small {{ font-size:11px; }}
html[data-mode="light"] .shot-dark, html[data-mode="dark"] .shot-light {{ display:none; }}
html[data-mode="light"] figure, html[data-mode="dark"] figure {{ width:256px; }}
html[data-mode="light"] figure.wide, html[data-mode="dark"] figure.wide {{ width:480px; }}
html[data-mode="light"] .shot, html[data-mode="dark"] .shot {{ width:240px; }}
html[data-mode="light"] .wide .shot, html[data-mode="dark"] .wide .shot {{ width:480px; }}
h3 {{ font-size:17px; font-weight:650; margin:28px 0 14px; }}
.toolbar {{ display:flex; flex-wrap:wrap; align-items:center; gap:16px; margin-bottom:20px; }}
.toolbar .switch {{ margin-bottom:0; }}
.picker {{ color:var(--muted); font-size:13px; font-weight:600; }}
.picker select {{ margin-left:8px; font:inherit; font-size:13px; color:var(--ink); background:var(--card); border:1px solid var(--line); border-radius:12px; padding:6px 10px; }}
.empty {{ margin:12px 0 0; }}
.lang nav {{ margin-bottom:8px; }}
figure.window {{ width:auto; }} .window .shot {{ width:420px; }}
{hide_rules}
</style></head><body>
<h1>xFractal — screen gallery</h1>
<p class="meta">{cards} English screens · light and dark side by side · sections and cards in the order of the scenario list.</p>
<div class="toolbar">
<div class="switch" role="group" aria-label="Appearance">
<button type="button" data-mode-btn="light" aria-pressed="false">Light</button>
<button type="button" data-mode-btn="dark" aria-pressed="false">Dark</button>
<button type="button" data-mode-btn="both" aria-pressed="false">Both</button>
</div>
{picker}
</div>
<nav aria-label="Devices">{''.join(device_links)}</nav>
{''.join(sections)}
{coverage_section(base / "iphone" / "en")}
<script>
(function(){{
  var root = document.documentElement;
  var picker = document.getElementById('lang-picker');
  if (picker) {{
    try {{ var saved = localStorage.getItem('xfractal-gallery-lang'); if (saved) {{ root.setAttribute('data-lang', saved); }} }} catch(err) {{}}
    picker.value = root.getAttribute('data-lang');
    if (picker.value !== root.getAttribute('data-lang')) {{ picker.selectedIndex = 0; root.setAttribute('data-lang', picker.value); }}
    picker.addEventListener('change', function(){{
      root.setAttribute('data-lang', picker.value);
      try {{ localStorage.setItem('xfractal-gallery-lang', picker.value); }} catch(err) {{}}
    }});
  }}
  var btns = document.querySelectorAll('[data-mode-btn]');
  function sync(){{
    var m = root.getAttribute('data-mode');
    for (var i = 0; i < btns.length; i++) {{
      btns[i].setAttribute('aria-pressed', btns[i].getAttribute('data-mode-btn') === m ? 'true' : 'false');
    }}
  }}
  for (var i = 0; i < btns.length; i++) {{
    btns[i].addEventListener('click', function(e){{
      var m = e.currentTarget.getAttribute('data-mode-btn');
      root.setAttribute('data-mode', m);
      try {{ localStorage.setItem('xfractal-gallery-mode', m); }} catch(err) {{}}
      sync();
    }});
  }}
  sync();
}})();
</script>
</body></html>'''
    (base / "index.html").write_text(page, encoding="utf-8")


def png_intact(path):
    """True when the file is a whole PNG: signature, every chunk's length and CRC, and a closing IEND. ImageIO happily
    "decodes" a truncated file, so the structure is checked here."""
    try:
        data = path.read_bytes()
    except OSError:
        return False
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return False
    i, kinds = 8, []
    while i + 12 <= len(data):
        length = struct.unpack(">I", data[i:i + 4])[0]
        end = i + 12 + length
        if end > len(data) or zlib.crc32(data[i + 4:i + 8 + length]) != struct.unpack(">I", data[end - 4:end])[0]:
            return False
        kinds.append(data[i + 4:i + 8])
        i = end
    return i == len(data) and bool(kinds) and kinds[0] == b"IHDR" and kinds[-1] == b"IEND"


def helper_command():
    """The pixel helper, compiled once into the temp directory (keyed by its source), or the interpreter as a fallback."""
    import hashlib
    import tempfile
    source = ROOT / "scripts" / "preview-luminance.swift"
    binary = Path(tempfile.gettempdir()) / f"xfractal-preview-luminance-{hashlib.sha256(source.read_bytes()).hexdigest()[:12]}"
    if not binary.exists():
        partial = binary.with_suffix(f".{os.getpid()}")
        built = subprocess.run(["swiftc", "-O", str(source), "-o", str(partial)], capture_output=True, text=True)
        if built.returncode == 0:
            os.replace(partial, binary)
    return [str(binary)] if binary.exists() else ["swift", str(source)]


def run_jobs(jobs):
    """Runs the pixel jobs through the Swift helper; one answer line per job (a JSON array), split into floats (None: undecodable)."""
    if not jobs:
        return [], None
    result = subprocess.run(helper_command(),
                            input="\n".join(json.dumps(j) for j in jobs) + "\n",
                            capture_output=True, text=True)
    if result.returncode != 0:
        return None, result.stderr.strip()[:200]
    lines = result.stdout.splitlines()
    if len(lines) != len(jobs):
        return None, f"luminance helper answered {len(lines)} lines for {len(jobs)} jobs"
    answers = []
    for line in lines:
        values = [float(v) for v in line.split()]
        answers.append(None if values == [-1.0] else values)
    return answers, None


def valid_region(region, width_pt, height_pt):
    """None when the region is valid, else the reason. Points, in the image's coordinate space."""
    values = [region.get(k) for k in ("x", "y", "w", "h")]
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
        return "not finite"
    x, y, w, h = values
    if w <= 0 or h <= 0:
        return "non-positive size"
    if x < 0 or y < 0 or x + w > width_pt + 0.5 or y + h > height_pt + 0.5:
        return "outside the image"
    return None


def pixels(region, scale):
    x, y, w, h = (region[k] * scale for k in ("x", "y", "w", "h"))
    x0, y0 = round(x), round(y)
    return x0, y0, max(1, round(x + w) - x0), max(1, round(y + h) - y0)


def scenario_file_problems():
    """A forced appearance or language in a scenario file, comments excluded (`// ...` and `/* ... */`). A `\\.locale`
    line whose comment says `// gallery: allowed, <why>` passes; a forced appearance never does."""
    paths = os.environ.get("PREVIEW_GALLERY_SCENARIOS")
    files = [Path(p) for p in paths.split(os.pathsep) if p] if paths is not None else SCENARIO_FILES
    problems = []
    for file in files:
        if not file.is_file():
            continue
        text = file.read_text(encoding="utf-8")
        text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group()), text, flags=re.S)
        for number, line in enumerate(text.splitlines(), 1):
            code, _, comment = line.partition("//")
            allowed = bool(ALLOWED_MARKER.search("//" + comment)) if comment else False
            for pattern, what in FORBIDDEN_IN_SCENARIOS:
                if re.search(pattern, code) and not (allowed and pattern == LOCALE_PATTERN):
                    problems.append(f"forbidden in scenario file {file.name}:{number}: {what}")
    return problems


def check_gallery(out, lang, only=None, measure=False, check_render_scale=True):
    """Judges one gallery folder by every rule. Returns (problems, manifest judged, skipped entries); prints only the
    calibration lines of --measure."""
    manifest = load_manifest(out)
    problems = []
    # A duplicate slug is a whole-gallery rule: a partial check reads the whole manifest for it.
    slugs = [e["slug"] for e in manifest]
    for slug in sorted({s for s in slugs if slugs.count(s) > 1}):
        problems.append(f"duplicate slug: {slug}")
    if only is not None:
        # The partial check: the page keeps every card, the rules below judge only the scenarios the pattern names.
        terms = only_terms(only)
        manifest = [e for e in manifest if selected_by(e, terms)]
        if not manifest:
            problems.append(f"no scenario matches --only '{only}'")
        slugs = [e["slug"] for e in manifest]
    # Every entry, skipped or without images, carries the geometry the harness wrote: points equal to size, and a scale.
    for e in manifest:
        size, points = e.get("size") or {}, e.get("points")
        if expected_pixels(e) is None:
            problems.append(f"no points and scale in the manifest: {e['slug']} (run the full gallery)")
        elif not (positive_number(size.get("w")) and positive_number(size.get("h"))
                  and abs(points[0] - size["w"]) <= 0.5 and abs(points[1] - size["h"]) <= 0.5):
            problems.append(f"points do not match size: {e['slug']}")
    # A skipped scenario (not rendered on this pass, with its reason) may miss its pair; nothing else may.
    skipped = {e["slug"] for e in manifest if e.get("skipped")}
    # A skipped scenario expects no image: one on disk is stray (an earlier pass's capture).
    imagery = {e["slug"] for e in manifest if e.get("imagery")}
    expected = {f"{s}{suffix}" for s in slugs if s not in skipped for suffix in (".png", ".dark.png")}
    of_skipped = {f"{s}{suffix}" for s in skipped for suffix in (".png", ".dark.png")}
    on_disk = {p.name for p in out.glob("*.png")}
    if only is not None:   # the images of scenarios the pattern does not name are not this run's
        named = {f"{s}{suffix}" for s in slugs for suffix in (".png", ".dark.png")}
        on_disk &= named
    for file in sorted(expected - on_disk):
        problems.append(f"missing: {file}")
    for file in sorted(on_disk - expected):
        problems.append(f"stray image ({'skipped scenario' if file in of_skipped else 'no scenario'}): {file}")
    for slug in sorted(set(slugs)):
        light, dark = out / f"{slug}.png", out / f"{slug}.dark.png"
        if light.exists() and dark.exists() and light.read_bytes() == dark.read_bytes():
            problems.append(f"dark identical to light: {slug}")

    # Region jobs: collected for every scenario whose two images decode, then answered by one helper run.
    jobs, owners, calibration = [], [], {}
    # Every expected image is decoded in full (a truncated PNG with a valid header is undecodable), whatever its region
    # kinds; the decoded sizes must agree within a pair and with the manifest's size.
    sizes = {}
    present = sorted(on_disk & expected)
    intact = [f for f in present if png_intact(out / f)]
    decoded_ok, error = run_jobs([["decode", str(out / f)] for f in intact])
    decoded_by_file = dict(zip(intact, decoded_ok or []))
    decoded = [decoded_by_file.get(f) for f in present]
    if error:
        problems.append("luminance helper failed: " + error)
        decoded = [None] * len(present)
    luminance = {}   # file -> (mean, std) of the whole image
    for file, answer in zip(present, decoded):
        if answer is None:
            problems.append(f"undecodable image: {file}")
        sizes[file] = (int(answer[0]), int(answer[1])) if answer else None
        luminance[file] = (answer[2], answer[3]) if answer else None
    for e in manifest:
        slug = e["slug"]
        light, dark = sizes.get(f"{slug}.png"), sizes.get(f"{slug}.dark.png")
        if light is None or dark is None:
            continue
        # A blank render (every pixel one colour) is a screen that did not draw, unless it draws nothing by design.
        if not e.get("drawsNothing"):
            for file in (f"{slug}.png", f"{slug}.dark.png"):
                if luminance[file][1] == 0:
                    problems.append(f"blank render (every pixel one colour): {file}; a screen that draws nothing by design sets drawsNothing")
        # Dark in both appearances by design: the pair is judged, the dark render darker than the light one.
        if e.get("documentCanvas") and slug not in imagery:
            delta = luminance[f"{slug}.png"][0] - luminance[f"{slug}.dark.png"][0]
            if delta < DOCUMENT_CANVAS_DELTA:
                problems.append(f"document canvas not darker in dark: {slug} (light {luminance[f'{slug}.png'][0]:.3f}, "
                                f"dark {luminance[f'{slug}.dark.png'][0]:.3f}: light - dark {delta:.3f} < {DOCUMENT_CANVAS_DELTA:.2f})")
        if light != dark:
            problems.append(f"image size mismatch: {slug} (light {light[0]} x {light[1]}, dark {dark[0]} x {dark[1]})")
            sizes[f"{slug}.png"] = sizes[f"{slug}.dark.png"] = None
            continue
        want = e.get("size") or {}
        if want.get("w") and want.get("h") and abs(light[0] / light[1] - want["w"] / want["h"]) > 0.01 * want["w"] / want["h"]:
            problems.append(f"image does not match the manifest size: {slug} ({light[0]} x {light[1]} for {want['w']} x {want['h']} pt)")
            sizes[f"{slug}.png"] = sizes[f"{slug}.dark.png"] = None
            continue
        pixels_wanted = expected_pixels(e)
        if check_render_scale and pixels_wanted:
            if abs(light[0] - pixels_wanted[0]) > 1 or abs(light[1] - pixels_wanted[1]) > 1:
                (pw, ph), scale = e["points"], e["scale"]
                problems.append(f"image not at the render scale: {slug} ({light[0]} x {light[1]} for {pw:g} x {ph:g} pt"
                                f" at {scale:g}x: {pixels_wanted[0]} x {pixels_wanted[1]} expected)")
                sizes[f"{slug}.png"] = sizes[f"{slug}.dark.png"] = None
    for e in manifest:
        slug, kinds = e["slug"], e.get("kinds", [])
        light_file, dark_file = f"{slug}.png", f"{slug}.dark.png"
        if not kinds:
            continue
        regions = e.get("regions")
        if not regions or "light" not in regions or "dark" not in regions:
            problems.append(f"no measured regions: {slug}")
            continue
        if sizes.get(light_file) is None or sizes.get(dark_file) is None:
            continue   # missing or undecodable: reported above
        entry_size = e.get("size") or {}
        width_pt, height_pt = entry_size.get("w", 0), entry_size.get("h", 0)
        if not width_pt or not height_pt:
            problems.append(f"no size in the manifest: {slug}")
            continue
        scale = sizes[light_file][0] / width_pt
        by_kind = {}
        for appearance in ("light", "dark"):
            for r in regions[appearance]:
                reason = valid_region(r, width_pt, height_pt)
                if reason:
                    problems.append(f"invalid {r.get('kind')} region in {slug} ({appearance}): {reason}")
                by_kind.setdefault((appearance, r.get("kind")), r)
        for kind in kinds:
            lr, dr = by_kind.get(("light", kind)), by_kind.get(("dark", kind))
            if lr is None or dr is None:
                problems.append(f"no measured {kind} region: {slug}")
                continue
            if any(valid_region(r, width_pt, height_pt) for r in (lr, dr)):
                continue
            if any(abs(lr[k] - dr[k]) > 1 for k in ("x", "y", "w", "h")):
                problems.append(f"{kind} region differs between light and dark: {slug}")
                continue
            x, y, w, h = pixels(lr, scale)
            region = [x, y, w, h]
            if kind == "fractal":
                jobs.append(["stats", str(out / light_file), *region]); owners.append((slug, "fractal", "light"))
                jobs.append(["stats", str(out / dark_file), *region]); owners.append((slug, "fractal", "dark"))
            elif kind == "sheetGlass":
                jobs.append(["stats", str(out / light_file), *region]); owners.append((slug, "glass", "light"))
                jobs.append(["stats", str(out / dark_file), *region]); owners.append((slug, "glass", "dark"))
                jobs.append(["share", str(out / light_file), str(out / dark_file), *region, GLASS_PIXEL_DELTA]); owners.append((slug, "glassshare", None))
            elif kind == "sheet":
                jobs.append(["stats", str(out / light_file), *region]); owners.append((slug, "sheet", "light"))
                jobs.append(["stats", str(out / dark_file), *region]); owners.append((slug, "sheet", "dark"))
            elif kind == "peek":
                jobs.append(["diff", str(out / light_file), str(out / dark_file), *region])
                owners.append((slug, "peek", scale))

    safes = {e["slug"]: e["safeArea"] for e in manifest if e.get("safeArea")}
    folds = {e["slug"]: e["fold"] for e in manifest if e.get("fold")}
    answers, error = run_jobs(jobs)
    if error:
        problems.append("luminance helper failed: " + error)
        answers = []
    for (slug, kind, extra), answer in zip(owners, answers):
        if answer is None:
            problems.append(f"region on an undecodable image: {slug} ({kind})")
            continue
        record = calibration.setdefault(slug, {})
        if kind == "fractal":
            mean, std = answer[0], answer[1]
            record[f"fractal_{extra}"] = {"mean": mean, "std": std}
            if std < FRACTAL_MIN_STD or not (FRACTAL_MEAN[0] < mean < FRACTAL_MEAN[1]):
                problems.append(f"fractal not drawn in the {extra} render of {slug}: mean {mean:.3f}, std {std:.3f}")
        elif kind == "glassshare":
            share = answer[0]
            record["glass_coverage"] = share
            if not measure and slug not in imagery and share < max(GLASS_COVERAGE, GLASS_COVERAGE_FLOOR):
                problems.append(f"translucent sheet separates light from dark over too little of its region in {slug}: "
                                f"{share:.2f} < {GLASS_COVERAGE:.2f}")
        elif kind == "glass":
            record[f"glass_{extra}_mean"] = answer[0]
            if "glass_light_mean" in record and "glass_dark_mean" in record:
                delta = record["glass_light_mean"] - record["glass_dark_mean"]
                record["glass_delta"] = delta
                if not measure and slug not in imagery and delta < max(GLASS_DELTA, GLASS_DELTA_FLOOR):
                    problems.append(f"translucent sheet does not separate light from dark in {slug}: light - dark {delta:.3f} < {GLASS_DELTA:.2f}")
        elif kind == "sheet":
            share = answer[2] if extra == "light" else answer[3]
            record[f"sheet_{extra}_coverage"] = share
            if not measure and slug not in imagery and share < SHEET_COVERAGE:
                problems.append(f"sheet background not {'light' if extra == 'light' else 'dark'} in the {extra} render of {slug}: "
                                f"coverage {share:.2f} < {SHEET_COVERAGE:.2f}")
        elif kind == "peek":
            scale = extra
            found, bx, by, bw, bh, light_mean, dark_mean, area, components, outside = answer
            width_pt = (sizes[f"{slug}.png"][0]) / scale
            record["peek"] = {"found": int(found), "box_pt": [bx / scale, by / scale, bw / scale, bh / scale],
                              "separation": light_mean - dark_mean, "components": int(components),
                              "coverage": area / (bw * bh) if bw * bh else 0, "outside_diff": outside}
            if not found:
                problems.append(f"peek capsule not found in {slug}")
                continue
            w_pt, h_pt = bw / scale, bh / scale
            fold = folds.get(slug)
            if fold:
                # Beside a fold the capsule sits just past its trailing edge: off the fold, on its trailing side, and no
                # further than the tolerance from the minimal position. Right to left the trailing side is the left one:
                # x is mirrored into the left-to-right frame first, so one rule serves both directions. The gallery's
                # fold override is a physical rectangle while the peek's offset mirrors, so right to left the capsule lands
                # one device inset further out than the minimal position: the inset widens the tolerance (the production
                # regions mirror too: an owed check on a real half-folded Duo).
                fold_x, fold_w = fold["x"], fold["w"]
                left = bx / scale
                tolerance = PEEK_CENTER_TOLERANCE
                if lang in RTL_LANGUAGES:
                    left, fold_x = width_pt - (left + w_pt), width_pt - (fold_x + fold_w)
                    safe = safes.get(slug) or {}
                    tolerance += safe.get("left", 0) + safe.get("right", 0)
                fold_right = fold_x + fold_w
                centre_off = abs(left + w_pt / 2 - (fold_right + w_pt / 2))
                if left < fold_right - PEEK_FOLD_SLACK and left + w_pt > fold_x:
                    problems.append(f"peek capsule on the fold in {slug}: x {left:.0f} ... {left + w_pt:.0f} pt, fold {fold_x:.0f} ... {fold_right:.0f}")
                elif left < fold_right - PEEK_FOLD_SLACK:
                    problems.append(f"peek capsule not on the trailing side of the fold in {slug}")
                elif centre_off > tolerance:
                    problems.append(f"peek capsule has the wrong size or position in {slug}: {centre_off:.0f} pt past the minimal position beside the fold")
                if not (PEEK_WIDTH[0] <= w_pt <= PEEK_WIDTH[1] and PEEK_HEIGHT[0] <= h_pt <= PEEK_HEIGHT[1]):
                    problems.append(f"peek capsule has the wrong size or position in {slug}: {w_pt:.0f} x {h_pt:.0f} pt")
            else:
                # The capsule is centred between the safe-area insets (a device may have unequal ones: the Duo's outer display).
                safe = safes.get(slug) or {}
                centre = width_pt / 2 + (safe.get("left", 0) - safe.get("right", 0)) / 2
                centre_off = abs((bx + bw / 2) / scale - centre)
                if not (PEEK_WIDTH[0] <= w_pt <= PEEK_WIDTH[1] and PEEK_HEIGHT[0] <= h_pt <= PEEK_HEIGHT[1]) or centre_off > PEEK_CENTER_TOLERANCE:
                    problems.append(f"peek capsule has the wrong size or position in {slug}: {w_pt:.0f} x {h_pt:.0f} pt, {centre_off:.0f} pt off centre")
            if not measure and slug not in imagery:
                separation = light_mean - dark_mean
                if separation < max(PEEK_DELTA, PEEK_DELTA_FLOOR):
                    problems.append(f"peek capsule not distinguishable in {slug}: light - dark {separation:.3f} < {PEEK_DELTA:.3f}")
                if record["peek"]["coverage"] < PEEK_COVERAGE_FLOOR:
                    problems.append(f"peek capsule poorly covered by the difference in {slug}: {record['peek']['coverage']:.2f}")
                if outside > PEEK_OUTSIDE_CEILING:
                    problems.append(f"the fractal around the peek capsule differs between light and dark in {slug}: {outside:.4f} of the band")
    if measure:
        (out / "calibration.json").write_text(json.dumps(calibration, indent=2, sort_keys=True), encoding="utf-8")
        for slug, record in sorted(calibration.items()):
            print(f"calibration {slug}: " + json.dumps(record, sort_keys=True))
    return problems, manifest, [e for e in manifest if e.get("skipped")]


def slide_names():
    """The `capture` and `backgroundImage` values of the store slides that name a Mac window or an artwork image
    (`mac/<name>`, `artwork/<name>`), without a language folder."""
    folder = Path(os.environ["PREVIEW_GALLERY_SLIDES"]) if "PREVIEW_GALLERY_SLIDES" in os.environ else SLIDES_DIR
    names = set()

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("capture", "backgroundImage") and isinstance(value, str) and value.startswith(("mac/", "artwork/")):
                    names.add(value)
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for file in sorted(folder.glob("*.json")):
        try:
            walk(json.loads(file.read_text(encoding="utf-8")))
        except ValueError:
            continue
    return names


def do_check(platform=None, lang=None, measure=False, check_render_scale=True, only=None):
    """With a platform (or --only, which implies one): the partial check of one folder. With neither: the full check."""
    base = base_dir()
    migrate(base)
    scenario_problems = scenario_file_problems()
    if platform is None and only is None:
        return full_check(base, measure, check_render_scale, scenario_problems)
    platform, lang = platform or "iphone", lang or "en"
    out = gallery_dir(platform, lang)
    load_manifest(out)
    build_page(base)
    problems, manifest, skipped = check_gallery(out, lang, only, measure, check_render_scale)
    problems = scenario_problems + problems
    mark = " (partial)"
    if problems:
        print(f"CHECK FAILED [{lang}]{mark} ({len(problems)}):")
        for problem in problems:
            print("  " + problem)
        sys.exit(1)
    print(f"CHECK OK [{lang}]{mark}: {len(manifest)} cards on {platform}, light and dark complete and correctly rendered"
          + (f" ({len(skipped)} skipped, not rendered on this pass)" if skipped else "")
          + (" (measure mode: peek and sheet thresholds not enforced)" if measure else ""))
    # Each skipped card on its own line, with its reason.
    for e in skipped:
        print(f"{e['slug']} skipped: {e['skipped']}")


def full_check(base, measure, check_render_scale, problems):
    """The check of a whole previews/ tree: English on every device complete against its scenario list, every other
    language folder against its own manifest, and no PNG outside a gallery, a Mac window or the artwork."""
    build_page(base)
    galleries, mac = device_galleries(base)
    problems = list(problems)
    scenarios = {}   # device -> the slugs its English import recorded
    for device in PLATFORMS:
        if (device, "en") not in galleries:
            problems.append(f"{device}/en: no gallery (scripts/snapshot-gallery.sh --device {device})")
            continue
        recorded = base / device / "en" / "scenarios.json"
        if recorded.is_file():
            scenarios[device] = json.loads(recorded.read_text(encoding="utf-8"))
        else:
            problems.append(f"{device}/en: imported before the layout change, render it again (scripts/snapshot-gallery.sh --device {device})")
    english_cards, checked, skipped = 0, [], []
    for (device, lang), _ in sorted(galleries.items(), key=lambda item: (PLATFORMS.index(item[0][0]), language_order(item[0][1]))):
        folder = f"{device}/{lang}"
        found, manifest, skips = check_gallery(base / device / lang, lang, None, measure, check_render_scale)
        problems += [f"{folder}: {problem}" for problem in found]
        skipped += [f"{folder}/{e['slug']} skipped: {e['skipped']}" for e in skips]
        if lang == "en":
            english_cards += len(manifest)
            if not manifest:
                problems.append(f"{folder}: no card (an empty gallery is a missing one: scripts/snapshot-gallery.sh --device {device})")
            if device in scenarios:
                have = {e["slug"] for e in manifest}
                problems += [f"{folder}: not rendered: {slug}" for slug in scenarios[device] if slug not in have]
        else:
            checked.append(f"{folder} ({len(manifest)} cards)")
            if device in scenarios:
                problems += [f"{folder}: no longer a scenario: {e['slug']}" for e in manifest if e["slug"] not in scenarios[device]]
    everything = set().union(*map(set, scenarios.values())) if scenarios else set()
    for device in PLATFORMS:
        if device in scenarios:
            problems += [f"{device}/en: scenario not in this gallery: {slug}" for slug in sorted(everything - set(scenarios[device]))]
    named = slide_names()
    for png in sorted(base.rglob("*.png")):
        relative = png.relative_to(base)
        parts = relative.parts
        if len(parts) == 3 and parts[0] in PLATFORMS and (base / parts[0] / parts[1] / "manifest.json").is_file():
            continue   # judged with its gallery
        if len(parts) == 3 and parts[0] == "mac" or len(parts) == 2 and parts[0] == "artwork":
            if f"{parts[0]}/{png.stem}" not in named:
                problems.append(f"stray image (no slide names it): {relative}")
            continue
        problems.append(f"stray image (no gallery): {relative}")
    for lang, names in sorted(mac.items(), key=lambda item: language_order(item[0])):
        checked.append(f"mac/{lang} ({len(names)} window{'' if len(names) == 1 else 's'})")
    if problems:
        print(f"CHECK FAILED [en] ({len(problems)}):")
        for problem in problems:
            print("  " + problem)
        sys.exit(1)
    print(f"CHECK OK [en]: {english_cards} cards on iphone, ipad and duo, light and dark complete and correctly rendered"
          + (f" ({len(skipped)} skipped, not rendered on this pass)" if skipped else "")
          + (" (measure mode: peek and sheet thresholds not enforced)" if measure else ""))
    if checked:
        print("also checked: " + ", ".join(checked))
    for line in skipped:
        print(line)


def do_coverage_views():
    """View types under xFractal/ that neither GalleryScenarios nor GalleryFixtures mentions."""
    views = set()
    for file in (ROOT / "xFractal").rglob("*.swift"):
        views |= set(re.findall(r"^\s*(?:public |private |fileprivate )?struct (\w+)\s*:\s*[^{]*\b(?:View|PlatformRepresentable)\b",
                                file.read_text(encoding="utf-8"), re.M))
    sources = "".join((ROOT / "GalleryTests" / name).read_text(encoding="utf-8")
                      for name in ("GalleryScenarios.swift", "GalleryFixtures.swift") if (ROOT / "GalleryTests" / name).exists())
    missing = sorted(v for v in views if not re.search(rf"\b{v}\b", sources))
    print(f"{len(views) - len(missing)} of {len(views)} view types appear in a scenario or fixture; not rendered:")
    for view in missing:
        print("  " + view)


def do_coverage(xcresult):
    """Writes previews/iphone/en/coverage.json from the xFractal.app target of an xcresult bundle and rebuilds the page."""
    def fail(why):
        print(f"no app coverage in {xcresult}: {why}", file=sys.stderr)
        sys.exit(2)

    try:
        done = subprocess.run(["xcrun", "xccov", "view", "--report", "--json", str(xcresult)],
                              capture_output=True, text=True)
    except OSError as error:
        fail(str(error))
    if done.returncode != 0:
        fail(f"xccov failed ({done.stderr.strip() or 'exit ' + str(done.returncode)})")
    try:
        report = json.loads(done.stdout)
        target = next((t for t in report["targets"] if t.get("name") == "xFractal.app"), None)
        if target is None:
            fail("no xFractal.app target")

        def relative(path):
            try:
                return str(Path(path).relative_to(ROOT))
            except ValueError:
                return Path(path).name

        files = [{"path": relative(f["path"]), "covered": int(f["coveredLines"]), "executable": int(f["executableLines"])}
                 for f in target["files"]]
        covered, executable = int(target["coveredLines"]), int(target["executableLines"])
    except (ValueError, KeyError, TypeError) as error:
        fail(f"unreadable report ({error!r})")
    files.sort(key=lambda f: (f["covered"] / f["executable"] if f["executable"] else 1.0, f["path"]))
    out = gallery_dir("iphone", "en")
    out.mkdir(parents=True, exist_ok=True)
    (out / "coverage.json").write_text(
        json.dumps({"covered": covered, "executable": executable, "files": files}, indent=2), encoding="utf-8")
    build_page(base_dir())
    print(f"app coverage {percent(covered, executable)} ({covered} of {executable} lines) into {out}/coverage.json")


def percent(covered, executable):
    return f"{100 * covered / executable:.1f}%" if executable else "n/a"


def coverage_section(out):
    """The page's "App coverage" section from coverage.json, empty when the folder has none."""
    path = out / "coverage.json"
    if not path.exists():
        return ""
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = "".join(f"<tr><td>{html.escape(f['path'])}</td><td>{percent(f['covered'], f['executable'])}</td>"
                   f"<td>{f['covered']} / {f['executable']}</td></tr>" for f in data["files"])
    return (f'<section id="app-coverage"><h2>App coverage</h2><p class="meta">{percent(data["covered"], data["executable"])} '
            f'of {data["executable"]} executable lines, least covered files first.</p>'
            f'<table><tr><th>File</th><th>Covered</th><th>Lines</th></tr>{rows}</table></section>')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--import", dest="source", type=Path)
    parser.add_argument("--partial", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--measure", action="store_true")
    parser.add_argument("--page", action="store_true")
    parser.add_argument("--coverage-views", action="store_true")
    parser.add_argument("--coverage", type=Path, metavar="XCRESULT")
    parser.add_argument("--lang")
    parser.add_argument("--only", metavar="PATTERN")
    parser.add_argument("--platform", choices=PLATFORMS)
    opts = parser.parse_args()
    if opts.only is not None and not opts.check:
        parser.error("--only goes with --check (the partial check)")
    if opts.check and opts.platform is None and opts.only is None and opts.lang is not None:
        parser.error("--lang goes with --platform or --only: the full check judges every language")
    if opts.coverage and (opts.platform not in (None, "iphone") or opts.lang not in (None, "en")):
        parser.error("--coverage is the app's, not a device's or a language's: no --platform other than iphone, no --lang other than en")
    if opts.source:
        do_import(opts.source, opts.partial, opts.platform or "iphone", opts.lang or "en")
    if opts.page:
        migrate(base_dir())
        build_page(base_dir())
    if opts.check:
        do_check(opts.platform, opts.lang, opts.measure, only=opts.only)
    if opts.coverage:
        migrate(base_dir())
        do_coverage(opts.coverage)
    if opts.coverage_views:
        do_coverage_views()
    if not (opts.source or opts.check or opts.coverage or opts.coverage_views or opts.page):
        parser.print_help()


if __name__ == "__main__":
    main()
