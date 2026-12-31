#!/usr/bin/env python3
"""Contract tests for scripts/preview-gallery.py (planning/gallery-scenarios-plan.md).

    python3 -m unittest discover -s scripts -p 'test_preview_gallery.py'

Each test builds small synthetic PNGs in a temp directory (a stand-in for a 402 x 874 pt screen at scale 1), points the
script at a temp output root through PREVIEW_GALLERY_OUT, and runs the real script (and the real pixel helper). No
simulator, no project files. The synthetic images are not at the render scale, so the script runs through
WITHOUT_RENDER_SCALE (do_check(check_render_scale=False), a harness no real run uses), except in RenderScaleTests.
"""
import html
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "preview-gallery.py"
W, H = 402, 874
# Runs the script's main() with the render-scale check off: the only way to turn it off (no flag, no variable).
WITHOUT_RENDER_SCALE = """
import functools, importlib.util, sys
spec = importlib.util.spec_from_file_location("preview_gallery", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.do_check = functools.partial(module.do_check, check_render_scale=False)
sys.argv = sys.argv[1:]
module.main()
"""


class Image:
    """A solid-colour RGB image with rectangles painted on it."""

    def __init__(self, width=W, height=H, color=(128, 128, 128)):
        self.width, self.height = width, height
        self.rows = [bytearray(bytes(color) * width) for _ in range(height)]

    def rect(self, x, y, w, h, color):
        for row in self.rows[y:y + h]:
            row[x * 3:(x + w) * 3] = bytes(color) * w
        return self

    def stripes(self, x, y, w, h, a=(40, 40, 40), b=(210, 210, 210), step=8):
        for i in range(0, w, step):
            self.rect(x + i, y, min(step, w - i), h, a if (i // step) % 2 == 0 else b)
        return self

    def png(self):
        def chunk(kind, data):
            body = kind + data
            return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))
        raw = b"".join(b"\x00" + bytes(r) for r in self.rows)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def gray(v):
    return (v, v, v)


FRACTAL = (0, 60, W, 600)
PEEK_BAND = (0, H - 140, W, 140)
CAPSULE = (91, 790, 220, 40)
SHEET = (16, 300, 370, 500)


def region(kind, rect):
    x, y, w, h = rect
    return {"kind": kind, "x": x, "y": y, "w": w, "h": h}


def board(light_capsule=gray(235), dark_capsule=gray(50), fractal_light=None, fractal_dark=None):
    """Light and dark board images: the same stripes as fractal, a capsule in the bottom band."""
    images = []
    for capsule, bg in ((light_capsule, gray(128)), (dark_capsule, gray(128))):
        img = Image(color=bg).stripes(*FRACTAL)
        img.rect(*CAPSULE, capsule)
        images.append(img)
    return images


def sheet_images(light_sheet=gray(246), dark_sheet=gray(20)):
    out = []
    for color, bg in ((light_sheet, gray(120)), (dark_sheet, gray(120))):
        img = Image(color=bg).stripes(0, 60, W, 200).rect(*SHEET, color)
        out.append(img)
    return out


def entry(name, group, slug, kinds=(), regions=None):
    e = {"name": name, "group": group, "slug": slug, "size": {"w": W, "h": H},
         "points": [W, H], "scale": 2, "kinds": list(kinds)}
    if regions is not None:
        e["regions"] = regions
    return e


def plain(name, group, slug):
    """A manifest entry with no region kinds: only the structural checks apply."""
    return entry(name, group, slug)


MANIFEST = [
    plain("Zeta screen", "Second group", "zeta-screen"),
    plain("Alpha <b> & \"q\"", "First group", "alpha-b-q"),
    plain("Mid screen", "Second group", "mid-screen"),
]


class GalleryTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.out = self.root / "previews"
        self.env = {**os.environ, "PREVIEW_GALLERY_OUT": str(self.out)}
        self.render_scale_check = False

    @property
    def en(self):
        """The iPhone's English gallery: previews/iphone/en/."""
        return self.out / "iphone" / "en"

    @property
    def page(self):
        return self.out / "index.html"

    def small(self, light=(240, 240, 240), dark=(20, 20, 20)):
        """A light and a dark image that drew something (a band of stripes: a blank render fails the check)."""
        return Image(46, 100, light).stripes(0, 0, 46, 8).png(), Image(46, 100, dark).stripes(0, 0, 46, 8).png()

    def source(self, manifest=MANIFEST, only=None, images=None, name="src"):
        """A snapshot-test output directory: both images of every manifest entry (or of `only`).
        `images` maps slug -> (light Image or bytes, dark Image or bytes)."""
        directory = self.root / name
        directory.mkdir(exist_ok=True)
        for e in manifest:
            if only is not None and e["slug"] not in only:
                continue
            light, dark = (images or {}).get(e["slug"], self.small())
            light = light.png() if isinstance(light, Image) else light
            dark = dark.png() if isinstance(dark, Image) else dark
            (directory / f"{e['slug']}.png").write_bytes(light)
            (directory / f"{e['slug']}.dark.png").write_bytes(dark)
        (directory / "manifest.json").write_text(json.dumps(manifest))
        return directory

    def run_script(self, *args):
        launch = [str(SCRIPT)] if self.render_scale_check else ["-c", WITHOUT_RENDER_SCALE, str(SCRIPT)]
        return subprocess.run([sys.executable, *launch, *args], capture_output=True, text=True, env=self.env)

    def imported(self, *args, **kwargs):
        done = self.run_script("--import", str(self.source(**kwargs)), *args)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def check(self, *args):
        """The partial check of the iPhone's gallery (a device's pass), unless the test names a platform or asks for the full one."""
        return self.run_script("--check", *(args if "--platform" in args else (*args, "--platform", "iphone")))

    def full_check(self):
        return self.run_script("--check")

    def one(self, kinds, regions, images, slug="screen", measure=False, flags=None):
        """Imports one scenario with real pixels and checks it."""
        manifest = [{**entry("Screen", "Group", slug, kinds, regions), **(flags or {})}]
        self.imported(manifest=manifest, images={slug: images})
        return self.check(*(["--measure"] if measure else []))

    def board_case(self, light_capsule=gray(235), dark_capsule=gray(50), regions=None, mutate=None, measure=False, flags=None):
        light, dark = board(light_capsule, dark_capsule)
        if mutate:
            mutate(light, dark)
        both = {"light": [region("peek", PEEK_BAND), region("fractal", FRACTAL)],
                "dark": [region("peek", PEEK_BAND), region("fractal", FRACTAL)]}
        return self.one(["peek", "fractal"], regions or both, (light, dark), measure=measure, flags=flags)

    def sheet_case(self, light_sheet=gray(246), dark_sheet=gray(20), mutate=None, measure=False, regions=None, flags=None):
        light, dark = sheet_images(light_sheet, dark_sheet)
        if mutate:
            mutate(light, dark)
        both = {"light": [region("sheet", SHEET), region("fractal", (0, 60, W, 200))],
                "dark": [region("sheet", SHEET), region("fractal", (0, 60, W, 200))]}
        return self.one(["sheet", "fractal"], regions or both, (light, dark), measure=measure, flags=flags)


ROOT = SCRIPT.parent.parent


class CoverageTests(GalleryTestCase):
    def stub_xcrun(self, payload=None, exit_code=0):
        """A fake `xcrun` first on PATH: prints `payload` (a dict, as xccov would) and exits `exit_code`."""
        bin_dir = self.root / "bin"
        bin_dir.mkdir(exist_ok=True)
        (self.root / "report.json").write_text(json.dumps(payload) if payload is not None else "")
        stub = bin_dir / "xcrun"
        stub.write_text(f"#!/bin/sh\ncat '{self.root / 'report.json'}'\nexit {exit_code}\n")
        stub.chmod(0o755)
        self.env = {**self.env, "PATH": f"{bin_dir}{os.pathsep}{self.env['PATH']}"}

    def report(self):
        return {"targets": [
            {"name": "xFractalTests.xctest", "coveredLines": 1, "executableLines": 2,
             "files": [{"path": str(ROOT / "Tests" / "T.swift"), "coveredLines": 1, "executableLines": 2}]},
            {"name": "xFractal.app", "coveredLines": 30, "executableLines": 40, "files": [
                {"path": str(ROOT / "xFractal" / "Well.swift"), "coveredLines": 20, "executableLines": 20},
                {"path": str(ROOT / "xFractal" / "Poor.swift"), "coveredLines": 10, "executableLines": 20},
                {"path": "/private/elsewhere/Other.swift", "coveredLines": 15, "executableLines": 20}]}]}

    def test_coverage_views_lists_view_types(self):
        done = self.run_script("--coverage-views")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("view types appear", done.stdout)

    def test_coverage_without_bundle_is_an_error(self):
        done = self.run_script("--coverage")
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)

    def test_coverage_stores_app_coverage_and_shows_it(self):
        self.stub_xcrun(self.report())
        self.imported()
        done = self.run_script("--coverage", str(self.root / "app.xcresult"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = (self.en / "coverage.json").read_text()
        data = json.loads(text)
        self.assertEqual((data["covered"], data["executable"]), (30, 40))
        self.assertEqual([f["path"] for f in data["files"]], ["xFractal/Poor.swift", "Other.swift", "xFractal/Well.swift"])
        page = self.page.read_text()
        self.assertIn("App coverage", page)
        self.assertIn("75.0%", page)
        for content in (text, page):
            self.assertNotIn(str(ROOT), content)
            self.assertNotIn("/private/elsewhere", content)

    def test_coverage_is_the_iphone_english_file_only(self):
        self.stub_xcrun(self.report())
        for args in (("--platform", "ipad"), ("--lang", "fr")):
            done = self.run_script("--coverage", str(self.root / "app.xcresult"), *args)
            self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertEqual(list(self.out.rglob("coverage.json")) if self.out.exists() else [], [])
        done = self.run_script("--coverage", str(self.root / "app.xcresult"), "--platform", "iphone", "--lang", "en")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((self.out / "iphone" / "en" / "coverage.json").is_file())

    def test_page_without_coverage_has_no_section(self):
        self.imported()
        self.assertNotIn("App coverage", self.page.read_text())

    def test_bad_bundle_writes_nothing(self):
        for payload, code in ((self.report(), 1), ({"targets": [{"name": "Other.app", "files": []}]}, 0), (None, 0)):
            self.stub_xcrun(payload, code)
            done = self.run_script("--coverage", str(self.root / "app.xcresult"))
            self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
            self.assertIn("no app coverage in", done.stderr)
            self.assertFalse((self.en / "coverage.json").exists())

    def test_full_import_keeps_coverage(self):
        self.stub_xcrun(self.report())
        self.imported()
        self.assertEqual(self.run_script("--coverage", str(self.root / "app.xcresult")).returncode, 0)
        self.imported()
        self.assertTrue((self.en / "coverage.json").exists())
        self.assertIn("App coverage", self.page.read_text())


class CheckTests(GalleryTestCase):
    def test_check_ok(self):
        self.imported()
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("CHECK OK [en] (partial): 3 cards on iphone", done.stdout)
        page = self.page.read_text(encoding="utf-8")
        for e in MANIFEST:
            self.assertIn(f"<figcaption>{html.escape(e['name'])}</figcaption>", page)
        self.assertIn("Alpha &lt;b&gt; &amp; &quot;q&quot;", page)
        self.assertNotIn("<b>", page.split("<body>")[1].split("<script>")[0])
        self.assertEqual(page.count("<h3>"), 2)
        self.assertLess(page.index("<h3>Second group</h3>"), page.index("<h3>First group</h3>"))
        self.assertLess(page.index('id="iphone-en-zeta-screen"'), page.index('id="iphone-en-mid-screen"'))
        self.assertLess(page.index('id="iphone-en-zeta-screen"'), page.index('id="iphone-en-alpha-b-q"'))
        for e in MANIFEST:
            figure = page.split(f'<figure id="iphone-en-{e["slug"]}"')[1].split("</figure>")[0]
            self.assertIn(f'href="iphone/en/{e["slug"]}.png"', figure)
            self.assertIn(f'href="iphone/en/{e["slug"]}.dark.png"', figure)

    def test_duplicate_slug(self):
        self.imported(manifest=MANIFEST + [plain("Zeta again", "Second group", "zeta-screen")])
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("duplicate slug: zeta-screen", done.stdout)

    def test_missing_image(self):
        self.imported()
        (self.en / "mid-screen.dark.png").unlink()
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("missing: mid-screen.dark.png", done.stdout)

    def test_stray_png(self):
        self.imported()
        (self.en / "ghost.png").write_bytes(self.small()[0])
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("stray image (no scenario): ghost.png", done.stdout)

    def test_undecodable_png(self):
        self.imported()
        (self.en / "mid-screen.png").write_bytes(b"not a png")
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("undecodable image: mid-screen.png", done.stdout)

    def test_dark_identical_to_light(self):
        light = self.small()[0]
        self.imported(images={e["slug"]: (light, light) for e in MANIFEST})
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("dark identical to light: zeta-screen", done.stdout)

    def test_check_rebuilds_page(self):
        self.imported()
        self.page.unlink()
        self.assertEqual(self.check().returncode, 0)
        self.assertTrue(self.page.exists())

    def test_page_and_manifest_have_no_absolute_paths(self):
        self.imported()
        self.check()
        for path in (self.page, self.en / "manifest.json", self.en / "scenarios.json"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("/Users/", text, path.name)
            self.assertNotIn(str(self.root), text, path.name)


class ImportTests(GalleryTestCase):
    def test_partial_import_preserves(self):
        self.imported()
        before = {p.name: p.read_bytes() for p in self.en.glob("*.png")}
        directory = self.root / "partial"
        directory.mkdir()
        (directory / "mid-screen.png").write_bytes(Image(23, 50, (240, 240, 240)).stripes(0, 0, 23, 4).png())
        (directory / "mid-screen.dark.png").write_bytes(Image(23, 50, (20, 20, 20)).stripes(0, 0, 23, 4).png())
        (directory / "manifest.json").write_text(json.dumps(MANIFEST))
        done = self.run_script("--import", str(directory), "--partial")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        after = {p.name: p.read_bytes() for p in self.en.glob("*.png")}
        self.assertEqual(set(after), set(before))
        for name in before:
            if name.startswith("mid-screen"):
                self.assertNotEqual(after[name], before[name], name)
            else:
                self.assertEqual(after[name], before[name], name)
        self.assertEqual(self.check().returncode, 0)

    def test_partial_import_merges_manifest(self):
        regions = {"light": [region("fractal", FRACTAL)], "dark": [region("fractal", FRACTAL)]}
        manifest = [entry("One", "G", "one", ["fractal"], regions), entry("Two", "G", "two", ["fractal"], regions)]
        light, dark = board()
        self.imported(manifest=manifest, images={"one": (light, dark), "two": (light, dark)})
        # A partial run renders "two" only; its manifest lists both but carries regions for "two" alone.
        new_two = entry("Two", "G", "two", ["fractal"], {"light": [region("fractal", (0, 100, W, 500))],
                                                         "dark": [region("fractal", (0, 100, W, 500))]})
        partial = [entry("One", "G", "one", ["fractal"]), new_two]
        done = self.run_script("--import", str(self.source(manifest=partial, only={"two"}, images={"two": (light, dark)}, name="p")),
                               "--partial")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        merged = {e["slug"]: e for e in json.loads((self.en / "manifest.json").read_text())}
        self.assertEqual(merged["one"]["regions"], manifest[0]["regions"], "an unrendered scenario keeps its last regions")
        self.assertEqual(merged["two"]["regions"]["light"][0]["y"], 100, "a rendered scenario takes the new regions")
        self.assertEqual(self.check().returncode, 0)

    def test_first_partial_import_keeps_rendered_only(self):
        regions = {"light": [region("fractal", FRACTAL)], "dark": [region("fractal", FRACTAL)]}
        light, dark = board()
        # The App Store captures in a new language: the run lists every scenario but renders "two" alone.
        manifest = [entry("One", "G", "one", ["fractal"]), entry("Two", "G", "two", ["fractal"], regions)]
        done = self.run_script("--import", str(self.source(manifest=manifest, only={"two"}, images={"two": (light, dark)})),
                               "--partial", "--lang", "ja")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual([e["slug"] for e in json.loads((self.out / "iphone" / "ja" / "manifest.json").read_text())], ["two"])
        self.assertEqual(self.check("--lang", "ja").returncode, 0)

    def test_partial_import_follows_the_scenario_list(self):
        regions = {"light": [region("fractal", FRACTAL)], "dark": [region("fractal", FRACTAL)]}
        light, dark = board()
        # A language folder from an earlier session: "old" was a scenario then, "two" still is.
        earlier = [entry("Old", "G", "old", ["fractal"], regions), entry("Two", "G", "two", ["fractal"], regions)]
        self.imported("--lang", "ja", manifest=earlier, images={"old": (light, dark), "two": (light, dark)}, name="first")
        # Today's run: "old" is gone, "three" is new but not selected, "two" is rendered again.
        today = [entry("Two", "G", "two", ["fractal"], regions), entry("Three", "G", "three", ["fractal"])]
        done = self.run_script("--import", str(self.source(manifest=today, only={"two"}, images={"two": (light, dark)}, name="p")),
                               "--partial", "--lang", "ja")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual([e["slug"] for e in json.loads((self.out / "iphone" / "ja" / "manifest.json").read_text())], ["two"],
                         "a removed scenario leaves the manifest, an unrendered new one does not enter it")
        self.assertEqual(sorted(p.name for p in (self.out / "iphone" / "ja").glob("*.png")), ["two.dark.png", "two.png"],
                         "the removed scenario's images go with it")
        check = self.check("--lang", "ja")
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_partial_import_lists_a_new_scenario_in_english(self):
        regions = {"light": [region("fractal", FRACTAL)], "dark": [region("fractal", FRACTAL)]}
        light, dark = board()
        self.imported(manifest=[entry("Two", "G", "two", ["fractal"], regions)], images={"two": (light, dark)}, name="first")
        # The English gallery is the whole set: a new scenario an --only run skipped is listed, and the check wants it.
        today = [entry("Two", "G", "two", ["fractal"], regions), entry("Three", "G", "three", ["fractal"])]
        done = self.run_script("--import", str(self.source(manifest=today, only={"two"}, images={"two": (light, dark)}, name="p")),
                               "--partial")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual([e["slug"] for e in json.loads((self.en / "manifest.json").read_text())], ["two", "three"])
        check = self.check()
        self.assertNotEqual(check.returncode, 0)
        self.assertIn("missing: three.png", check.stdout)

    def test_full_import_replaces_own_language_only(self):
        self.imported("--lang", "fr")
        french = {p.name: p.read_bytes() for p in (self.out / "iphone" / "fr").glob("*")}
        (self.out / "artwork").mkdir()
        (self.out / "artwork" / "bg.png").write_bytes(self.small()[0])
        self.en.mkdir(parents=True, exist_ok=True)
        (self.en / "stale-en.png").write_bytes(self.small()[0])
        self.imported(name="src-en")
        self.assertFalse((self.en / "stale-en.png").exists())
        self.assertEqual({p.name: p.read_bytes() for p in (self.out / "iphone" / "fr").glob("*")}, french)
        self.assertTrue((self.out / "artwork" / "bg.png").is_file())
        self.assertEqual(self.check("--lang", "fr").returncode, 0)
        self.assertEqual(self.check().returncode, 0)

    def test_every_import_writes_the_scenario_list(self):
        regions = {"light": [region("fractal", FRACTAL)], "dark": [region("fractal", FRACTAL)]}
        light, dark = board()
        three = [entry(n, "G", n, ["fractal"], regions) for n in ("one", "two", "three")]
        self.imported(manifest=three, images={n: (light, dark) for n in ("one", "two", "three")}, name="full")
        self.assertEqual(json.loads((self.en / "scenarios.json").read_text()), ["one", "two", "three"])
        # A first partial import of the other device and language: one scenario rendered of three.
        done = self.run_script("--import", str(self.source(manifest=three, only={"two"}, images={"two": (light, dark)}, name="part")),
                               "--partial", "--platform", "ipad")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        folder = self.out / "ipad" / "en"
        self.assertEqual(json.loads((folder / "scenarios.json").read_text()), ["one", "two", "three"])
        self.assertEqual([e["slug"] for e in json.loads((folder / "manifest.json").read_text())], ["two"])

    def test_languages_coexist(self):
        self.imported()
        french = [plain("Écran un", "Premier", "ecran-un"), plain("Écran deux", "Premier", "ecran-deux")]
        self.imported("--lang", "fr", manifest=french, name="src-fr")
        en, fr = self.check(), self.check("--lang", "fr")
        self.assertIn("CHECK OK [en] (partial): 3 cards on iphone", en.stdout)
        self.assertIn("CHECK OK [fr] (partial): 2 cards on iphone", fr.stdout)
        self.assertIn("ecran-un", (self.out / "iphone" / "fr" / "manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn("ecran-un", (self.en / "manifest.json").read_text(encoding="utf-8"))
        page = self.page.read_text(encoding="utf-8")
        self.assertIn("Écran un", page)
        self.assertEqual(page.count('id="iphone-fr-ecran-un"'), 1)


class LayoutTests(GalleryTestCase):
    def test_import_lands_in_the_device_and_language_folder(self):
        self.imported()
        self.imported("--platform", "ipad", "--lang", "fr", name="src-fr")
        self.assertTrue((self.en / "manifest.json").is_file())
        self.assertTrue((self.out / "ipad" / "fr" / "manifest.json").is_file())
        self.assertTrue((self.en / "mid-screen.png").is_file())
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["index.html", "ipad", "iphone"], "the only file at the top is the page")
        self.assertEqual([p for p in self.out.rglob("index.html")], [self.page], "no page below the top")

    def test_platform_comes_from_the_option_not_the_output_path(self):
        self.env["PREVIEW_GALLERY_OUT"] = str(self.out / "ipad")
        self.imported()
        self.assertTrue((self.out / "ipad" / "iphone" / "en" / "manifest.json").is_file())
        self.assertFalse((self.out / "ipad" / "en").exists())

    def test_import_writes_the_scenario_list_beside_the_manifest(self):
        self.imported()
        self.assertEqual(json.loads((self.en / "scenarios.json").read_text()), [e["slug"] for e in MANIFEST])


class MigrationTests(GalleryTestCase):
    def legacy(self, lang, manifest=MANIFEST, page=True, name=None):
        """A flat language folder of the old layout: previews/<lang>/ with its images, manifest, coverage, calibration, page."""
        shutil.copytree(self.source(manifest=manifest, name=name or f"legacy-{lang}"), self.out / lang)
        (self.out / lang / "coverage.json").write_text('{"covered": 1, "executable": 2, "files": []}')
        (self.out / lang / "calibration.json").write_text("{}")
        if page:
            (self.out / lang / "index.html").write_text("old page")

    def test_flat_language_folders_move_under_iphone(self):
        self.legacy("en")
        self.legacy("fr")
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("migrated the flat gallery: ", done.stdout)
        for lang in ("en", "fr"):
            self.assertFalse((self.out / lang).exists(), lang)
            folder = self.out / "iphone" / lang
            self.assertEqual(sorted(p.name for p in folder.iterdir()), sorted(
                ["manifest.json", "coverage.json", "calibration.json"] + [f"{e['slug']}{s}.png" for e in MANIFEST for s in ("", ".dark")]))
        self.assertEqual(self.check("--lang", "fr").returncode, 0)

    def test_migration_resumes(self):
        self.legacy("en")
        moved = self.out / "iphone" / "en"
        moved.mkdir(parents=True)
        for name in ("zeta-screen.png", "zeta-screen.dark.png", "manifest.json"):
            os.replace(self.out / "en" / name, moved / name)
        first = self.check()
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn("migrated the flat gallery: ", first.stdout)
        self.assertFalse((self.out / "en").exists())
        self.assertEqual(len(list(moved.glob("*.png"))), 6)
        self.assertNotIn("migrated", self.check().stdout, "a second run has nothing to move")

    def test_a_flat_file_replaces_the_one_already_moved(self):
        self.legacy("en")
        moved = self.out / "iphone" / "en"
        moved.mkdir(parents=True)
        (moved / "coverage.json").write_text('{"covered": 1, "executable": 2, "files": []}')
        (self.out / "en" / "coverage.json").write_text('{"covered": 2, "executable": 2, "files": []}')
        self.assertEqual(self.check().returncode, 0)
        self.assertEqual((moved / "coverage.json").read_text(), '{"covered": 2, "executable": 2, "files": []}')

    def test_a_flat_manifest_drops_the_recorded_scenario_list(self):
        self.imported()
        self.assertTrue((self.en / "scenarios.json").is_file())
        # An older copy of the script ran again and wrote a flat gallery of one scenario.
        self.legacy("en", manifest=[MANIFEST[0]])
        self.assertEqual(self.run_script("--page").returncode, 0)
        self.assertFalse((self.en / "scenarios.json").exists())
        self.assertEqual([e["slug"] for e in json.loads((self.en / "manifest.json").read_text())], ["zeta-screen"])
        done = self.full_check()
        self.assertIn("iphone/en: imported before the layout change", done.stdout)

    def test_device_folders_lose_their_pages_and_keep_their_files(self):
        self.imported("--platform", "ipad")
        before = {p.name: p.read_bytes() for p in (self.out / "ipad" / "en").iterdir()}
        (self.out / "ipad" / "en" / "index.html").write_text("old page")
        (self.out / "mac" / "en").mkdir(parents=True)
        (self.out / "mac" / "en" / "x.png").write_bytes(self.small()[0])
        (self.out / "artwork").mkdir()
        (self.out / "artwork" / "bg.png").write_bytes(self.small()[0])
        self.assertEqual(self.run_script("--page").returncode, 0)
        self.assertFalse((self.out / "ipad" / "en" / "index.html").exists())
        self.assertEqual({p.name: p.read_bytes() for p in (self.out / "ipad" / "en").iterdir()}, before)
        self.assertTrue((self.out / "mac" / "en" / "x.png").is_file())
        self.assertTrue((self.out / "artwork" / "bg.png").is_file())

    def test_a_png_at_the_top_is_kept_and_reported(self):
        self.imported("--lang", "fr")
        (self.out / "board-julia.png").write_bytes(self.small()[0])
        (self.out / "manifest.json").write_text("[]")
        self.imported(name="src-en")
        self.assertFalse((self.out / "manifest.json").exists())
        self.assertIn("<title>", self.page.read_text(encoding="utf-8"))
        self.assertTrue((self.out / "board-julia.png").is_file())
        self.assertTrue((self.out / "iphone" / "fr" / "manifest.json").is_file())
        done = self.full_check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("stray image (no gallery): board-julia.png", done.stdout)

    def test_a_migrated_gallery_fails_the_full_check_until_rendered_again(self):
        one = [plain("Zeta screen", "Second group", "zeta-screen")]
        self.legacy("en", manifest=one)
        for device in ("ipad", "duo"):
            shutil.copytree(self.source(manifest=one, name=f"legacy-{device}"), self.out / device / "en")
        done = self.full_check()
        self.assertEqual(done.returncode, 1, done.stdout)
        for device in ("iphone", "ipad", "duo"):
            self.assertIn(f"{device}/en: imported before the layout change", done.stdout)
        self.assertEqual(self.check("--only", "zeta").returncode, 0, "the partial check of that scenario still passes")

    def test_every_command_migrates(self):
        for args in (("--check", "--platform", "iphone"), ("--page",), ("--coverage-views", "--page")):
            shutil.rmtree(self.out, ignore_errors=True)
            self.legacy("en", name="again")
            done = self.run_script(*args)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertTrue((self.en / "manifest.json").is_file(), args)
            self.assertFalse((self.out / "en").exists(), args)

    def test_coverage_migrates(self):
        CoverageTests.stub_xcrun(self, CoverageTests.report(self))
        self.legacy("en")
        self.assertEqual(self.run_script("--coverage", str(self.root / "app.xcresult")).returncode, 0)
        self.assertTrue((self.en / "manifest.json").is_file())
        self.assertFalse((self.out / "en").exists())


class ImageValidityTests(GalleryTestCase):
    def test_truncated_png_with_valid_header_fails(self):
        # No region kinds: the structural check alone must decode every image.
        light, dark = self.small()
        self.imported(images={"mid-screen": (light[:50], dark)})
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("undecodable image: mid-screen.png", done.stdout)

    def test_dark_image_of_another_size_fails(self):
        light, dark = board()
        regions = {"light": [region("fractal", FRACTAL)], "dark": [region("fractal", FRACTAL)]}
        manifest = [entry("Screen", "Group", "screen", ["fractal"], regions)]
        smaller = Image(W // 2, H // 2, gray(10)).png()
        self.imported(manifest=manifest, images={"screen": (light, smaller)})
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("image size mismatch: screen", done.stdout)

    def test_image_aspect_must_match_the_manifest(self):
        light, dark = board()
        regions = {"light": [region("fractal", FRACTAL)], "dark": [region("fractal", FRACTAL)]}
        manifest = [entry("Screen", "Group", "screen", ["fractal"], regions)]
        wrong = [Image(W, H - 100, gray(128)).stripes(*FRACTAL[:2], W, 400).png() for _ in range(2)]
        self.imported(manifest=manifest, images={"screen": tuple(wrong)})
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("does not match the manifest size: screen", done.stdout)

    def test_output_path_with_spaces(self):
        self.out = self.root / "my previews"
        self.env["PREVIEW_GALLERY_OUT"] = str(self.out)
        done = self.board_case()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class MetadataTests(GalleryTestCase):
    def test_import_strips_metadata_chunks(self):
        def with_chunks(img):
            data = img.png()
            def chunk(kind, body):
                inner = kind + body
                return struct.pack(">I", len(body)) + inner + struct.pack(">I", zlib.crc32(inner))
            head = data[:33]   # signature + IHDR
            return head + chunk(b"eXIf", b"MM\x00*") + chunk(b"tEXt", b"Comment\x00hello") + chunk(b"iTXt", b"k\x00\x00\x00\x00\x00v") + data[33:]
        light, dark = Image(46, 100, (240, 240, 240)).stripes(0, 0, 46, 8), Image(46, 100, (20, 20, 20)).stripes(0, 0, 46, 8)
        directory = self.root / "meta"
        directory.mkdir()
        for e in MANIFEST:
            (directory / f"{e['slug']}.png").write_bytes(with_chunks(light))
            (directory / f"{e['slug']}.dark.png").write_bytes(with_chunks(dark))
        (directory / "manifest.json").write_text(json.dumps(MANIFEST))
        done = self.run_script("--import", str(directory))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for png in self.en.glob("*.png"):
            data = png.read_bytes()
            for kind in (b"eXIf", b"tEXt", b"iTXt", b"zTXt"):
                self.assertNotIn(kind, data, f"{png.name} still has {kind!r}")
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(self.check().returncode, 0)


class FlagTests(GalleryTestCase):
    """The manifest flags a scenario sets for an honest check: documentCanvas, drawsNothing, imagery, skipped."""

    def flagged(self, images=None, **flags):
        manifest = [plain("Zeta screen", "Second group", "zeta-screen"), {**plain("Flat screen", "First group", "flat-screen"), **flags}]
        self.imported(manifest=manifest, images={"flat-screen": images} if images else None)
        return self.check()

    def test_blank_render_fails(self):
        blank = Image(46, 100, gray(128)).png()
        done = self.flagged(images=(blank, Image(46, 100, gray(30)).stripes(0, 0, 46, 8).png()))
        self.assertEqual(done.returncode, 1)
        self.assertIn("blank render (every pixel one colour): flat-screen.png", done.stdout)
        self.assertNotIn("flat-screen.dark.png", done.stdout)

    def test_draws_nothing_accepts_a_blank_render(self):
        done = self.flagged(images=(Image(46, 100, gray(250)).png(), Image(46, 100, gray(10)).png()), drawsNothing=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_document_canvas_judges_the_pair(self):
        # Dark in both appearances: fine when the dark render is darker by at least 0.05 ...
        dark_pair = (Image(46, 100, gray(60)).stripes(0, 0, 46, 8), Image(46, 100, gray(30)).stripes(0, 0, 46, 8))
        done = self.flagged(images=dark_pair, documentCanvas=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        # ... not when the two are as dark as each other.
        same = (Image(46, 100, gray(30)).stripes(0, 0, 46, 8), Image(46, 100, gray(28)).stripes(0, 0, 46, 8))
        done = self.flagged(images=same, documentCanvas=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("document canvas not darker in dark: flat-screen", done.stdout)

    def test_skipped_accepts_the_missing_pair_with_its_reason(self):
        manifest = [plain("Zeta screen", "Second group", "zeta-screen"),
                    {**plain("Folded pose", "First group", "folded-pose"), "skipped": "the folded simulator cannot show this pose"}]
        self.imported(manifest=manifest, only={"zeta-screen"})
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("CHECK OK [en] (partial): 2 cards on iphone", done.stdout)
        self.assertIn("(1 skipped, not rendered on this pass)", done.stdout)
        page = self.page.read_text(encoding="utf-8")
        figure = page.split('<figure id="iphone-en-folded-pose"')[1].split("</figure>")[0]
        self.assertIn("not rendered on this pass", figure)
        self.assertIn("the folded simulator cannot show this pose", figure)
        self.assertNotIn("folded-pose.png", figure)

    def test_check_names_each_skipped_card(self):
        manifest = [{**plain("Folded pose", "First group", "folded-pose"), "skipped": "the folded simulator cannot show this pose"},
                    plain("Zeta screen", "Second group", "zeta-screen"),
                    {**plain("Open pose", "First group", "open-pose"), "skipped": "no hinge here"}]
        self.imported(manifest=manifest, only={"zeta-screen"})
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        lines = done.stdout.splitlines()
        ok = next(i for i, line in enumerate(lines) if line.startswith("CHECK OK [en] (partial): 3 cards on iphone"))
        self.assertEqual(lines[ok + 1:ok + 3], ["folded-pose skipped: the folded simulator cannot show this pose",
                                                "open-pose skipped: no hinge here"])

    def test_check_without_skipped_cards_prints_no_skipped_line(self):
        self.imported()
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn(" skipped: ", done.stdout)

    def partial(self, *args, **kwargs):
        done = self.run_script("--import", str(self.source(**kwargs)), "--partial", *args)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout.splitlines()[-1]

    def test_partial_import_counts_rendered_and_kept(self):
        self.imported()
        last = self.partial(only={"mid-screen"}, name="p")
        self.assertTrue(last.startswith("imported 2 image(s) into "), last)
        self.assertTrue(last.endswith("/: 1 card(s) rendered, 2 kept from earlier imports"), last)

    def test_partial_import_does_not_count_a_skipped_card_as_kept(self):
        self.imported()
        # Today's pass skips "zeta-screen": its earlier images go, and it is neither rendered nor kept.
        today = [{**e, "skipped": "not on this pass"} if e["slug"] == "zeta-screen" else e for e in MANIFEST]
        last = self.partial(manifest=today, only={"mid-screen"}, name="p")
        self.assertTrue(last.endswith("/: 1 card(s) rendered, 1 kept from earlier imports"), last)

    def test_partial_import_does_not_count_a_card_without_images_as_kept(self):
        self.imported(manifest=MANIFEST[:2])
        # "mid-screen" is new and not selected: listed in English, but there is nothing of it to keep.
        last = self.partial(only={"zeta-screen"}, name="p")
        self.assertTrue(last.endswith("/: 1 card(s) rendered, 1 kept from earlier imports"), last)

    def test_first_partial_import_keeps_nothing(self):
        last = self.partial("--lang", "fr", only={"mid-screen"})
        self.assertTrue(last.endswith("/: 1 card(s) rendered, 0 kept from earlier imports"), last)

    def test_full_import_prints_no_counts(self):
        done = self.run_script("--import", str(self.source()))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue(done.stdout.splitlines()[-1].endswith("/previews/iphone/en/"), done.stdout)

    def test_imagery_waives_the_document_canvas_pair_rule(self):
        same = (Image(46, 100, gray(30)).stripes(0, 0, 46, 8), Image(46, 100, gray(28)).stripes(0, 0, 46, 8))
        done = self.flagged(images=same, documentCanvas=True, imagery=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_imagery_waives_the_sheet_rule(self):
        # A region that reads light in the dark render: fails without the flag, passes with it.
        done = self.sheet_case(dark_sheet=gray(240))
        self.assertEqual(done.returncode, 1)
        self.assertIn("sheet background not dark in the dark render of screen", done.stdout)
        done = self.sheet_case(dark_sheet=gray(240), flags={"imagery": True})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_imagery_waives_the_peek_separation(self):
        done = self.board_case(light_capsule=gray(50), dark_capsule=gray(235), flags={"imagery": True})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        done = self.board_case(light_capsule=gray(50), dark_capsule=gray(235))
        self.assertEqual(done.returncode, 1)
        self.assertIn("peek capsule not distinguishable in screen", done.stdout)

    def test_imagery_keeps_the_byte_identical_rule(self):
        light = Image(46, 100, gray(30)).stripes(0, 0, 46, 8).png()
        done = self.flagged(images=(light, light), imagery=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("dark identical to light: flat-screen", done.stdout)

    def test_image_of_a_skipped_scenario_is_stray(self):
        why = "the iPad pass cannot render this pose"
        manifest = [plain("Zeta screen", "Second group", "zeta-screen"), {**plain("Folded pose", "First group", "folded-pose"), "skipped": why}]
        self.imported(manifest=manifest, only={"zeta-screen"})
        (self.en / "folded-pose.dark.png").write_bytes(self.small()[1])
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("stray image (skipped scenario): folded-pose.dark.png", done.stdout)

    def test_import_drops_the_earlier_images_of_a_scenario_now_skipped(self):
        # Rendered on an earlier run, skipped on this pass (a per-pass reason): the partial import removes its pair.
        manifest = [plain("Zeta screen", "Second group", "zeta-screen"), plain("Folded pose", "First group", "folded-pose")]
        self.imported(manifest=manifest)
        skipped = [plain("Zeta screen", "Second group", "zeta-screen"), {**plain("Folded pose", "First group", "folded-pose"), "skipped": "not on this pass"}]
        self.imported("--partial", manifest=skipped, only={"zeta-screen"}, name="src2")
        self.assertFalse((self.en / "folded-pose.png").exists())
        self.assertEqual(self.check().returncode, 0)

    def test_missing_pair_without_a_reason_still_fails(self):
        manifest = [plain("Zeta screen", "Second group", "zeta-screen"), plain("Folded pose", "First group", "folded-pose")]
        self.imported(manifest=manifest, only={"zeta-screen"})
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("missing: folded-pose.png", done.stdout)


class ScenarioFileTests(GalleryTestCase):
    """--check scans the scenario files: no forced appearance or language, outside comments."""

    def scan(self, text):
        file = self.root / "GalleryFixtures.swift"
        file.write_text(text, encoding="utf-8")
        self.env["PREVIEW_GALLERY_SCENARIOS"] = str(file)
        self.imported()
        return self.check()

    def test_forced_appearance_fails(self):
        done = self.scan("let v = ContentView()\n    .preferredColorScheme(.dark)\n")
        self.assertEqual(done.returncode, 1)
        self.assertIn("forbidden in scenario file GalleryFixtures.swift:2: .preferredColorScheme", done.stdout)

    def test_forced_locale_fails(self):
        done = self.scan('let v = ContentView().environment(\\.locale, Locale(identifier: "fr"))\n')
        self.assertEqual(done.returncode, 1)
        self.assertIn("forbidden in scenario file GalleryFixtures.swift:1: \\.locale", done.stdout)

    def test_allowed_marker_lets_a_locale_line_through(self):
        done = self.scan('let v = ContentView().environment(\\.locale, Locale(identifier: "en_US"))  // gallery: allowed, a 12-hour clock\n')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_allowed_marker_without_a_reason_fails(self):
        done = self.scan('let v = ContentView().environment(\\.locale, Locale(identifier: "en_US"))  // gallery: allowed\n')
        self.assertEqual(done.returncode, 1)
        self.assertIn("forbidden in scenario file GalleryFixtures.swift:1: \\.locale", done.stdout)

    def test_allowed_marker_never_lets_a_forced_appearance_through(self):
        done = self.scan("let v = ContentView().preferredColorScheme(.dark)  // gallery: allowed, looks better\n")
        self.assertEqual(done.returncode, 1)
        self.assertIn("forbidden in scenario file GalleryFixtures.swift:1: .preferredColorScheme", done.stdout)

    def test_comments_are_not_scanned(self):
        done = self.scan("// never .preferredColorScheme here\n/* nor\n .environment(\\.locale, x) */\nlet v = ContentView()\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class RenderScaleTests(GalleryTestCase):
    """--check fails an image not at its scenario's render scale, read from the manifest's points and scale."""

    def setUp(self):
        super().setUp()
        self.render_scale_check = True

    def scaled(self, w_pt, h_pt, scale):
        w, h = round(w_pt * scale), round(h_pt * scale)
        pair = (Image(w, h, gray(240)).stripes(0, 0, w, 8), Image(w, h, gray(20)).stripes(0, 0, w, 8))
        return self.scaled_entry(w_pt, h_pt, scale, pair)

    def scaled_entry(self, w_pt, h_pt, entry_scale, pair):
        manifest = [{**plain("Screen", "Group", "screen"), "size": {"w": w_pt, "h": h_pt},
                     "points": [w_pt, h_pt], "scale": entry_scale}]
        self.imported(manifest=manifest, images={"screen": pair})
        return self.check()

    def test_phone_at_2x_passes(self):
        done = self.scaled(23, 50, 2)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_the_old_variable_does_not_turn_the_check_off(self):
        self.env["PREVIEW_GALLERY_RENDER_SCALE"] = "off"
        done = self.scaled_entry(23, 50, 2, (Image(23, 50, gray(240)).stripes(0, 0, 23, 8), Image(23, 50, gray(20)).stripes(0, 0, 23, 8)))
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("image not at the render scale: screen", done.stdout)

    def test_phone_at_1x_and_3x_fail(self):
        for scale in (1, 3):
            w, h = 23 * scale, 50 * scale
            pair = (Image(w, h, gray(240)).stripes(0, 0, w, 8), Image(w, h, gray(20)).stripes(0, 0, w, 8))
            done = self.scaled_entry(23, 50, 2, pair)
            self.assertEqual(done.returncode, 1, scale)
            self.assertIn("image not at the render scale: screen", done.stdout)
            self.assertIn("at 2x: 46 x 100 expected", done.stdout)

    def test_duo_inner_pose_at_3x_passes_and_at_2x_fails(self):
        done = self.scaled(951, 669, 3)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        w, h = 669 * 2, 951 * 2
        pair = (Image(w, h, gray(240)).stripes(0, 0, w, 8), Image(w, h, gray(20)).stripes(0, 0, w, 8))
        done = self.scaled_entry(669, 951, 3, pair)
        self.assertEqual(done.returncode, 1)
        self.assertIn("at 3x: 2007 x 2853 expected", done.stdout)

    def test_scale_comes_from_the_manifest_not_the_size(self):
        done = self.scaled(951, 669, 2)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class ManifestGeometryTests(GalleryTestCase):
    """--check wants points equal to size and a scale in every manifest entry, skipped ones included."""

    BAD = {"no points": {"points": None}, "no scale": {"scale": None}, "one number": {"points": [W]},
           "zero scale": {"scale": 0}, "string scale": {"scale": "2"}}

    def broken(self, change, skipped=False):
        e = plain("Screen", "Group", "screen")
        e.update(change)
        for key in [k for k, v in e.items() if v is None]:
            del e[key]
        if skipped:
            e["skipped"] = "the folded simulator cannot show this pose"
        self.imported(manifest=[e], only=set() if skipped else None)
        return self.check()

    def test_entry_without_points_or_scale_fails(self):
        for label, change in self.BAD.items():
            for skipped in (False, True):
                for with_scale_check in (False, True):
                    self.render_scale_check = with_scale_check
                    done = self.broken(change, skipped)
                    with self.subTest(label=label, skipped=skipped, render_scale_check=with_scale_check):
                        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                        self.assertIn("no points and scale in the manifest: screen", done.stdout)

    def test_points_disagreeing_with_size_fails(self):
        e = {**plain("Screen", "Group", "screen"), "points": [804, 1748], "scale": 1}
        pair = (Image(804, 1748, gray(240)).stripes(0, 0, 804, 8), Image(804, 1748, gray(20)).stripes(0, 0, 804, 8))
        self.render_scale_check = True
        self.imported(manifest=[e], images={"screen": pair})
        done = self.check()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("points do not match size: screen", done.stdout)


class RegionTests(GalleryTestCase):
    def test_bright_fractal_under_dark_sheet_passes(self):
        # The fractal is bright in both appearances; only the sheet differs.
        def bright(light, dark):
            for img in (light, dark):
                img.stripes(0, 60, W, 200, a=(180, 180, 180), b=(250, 250, 250))
        done = self.sheet_case(mutate=bright)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_light_sheet_in_dark_slot_fails(self):
        done = self.sheet_case(dark_sheet=gray(246))
        self.assertEqual(done.returncode, 1)
        self.assertIn("sheet background not dark in the dark render of screen", done.stdout)

    def test_sheet_text_heavy_region_fails_coverage(self):
        # Only a fifth of the region is light: text and controls cover the rest.
        def heavy(light, dark):
            light.rect(SHEET[0], SHEET[1] + 100, SHEET[2], 400, gray(110))
        done = self.sheet_case(mutate=heavy)
        self.assertEqual(done.returncode, 1)
        self.assertIn("sheet background not light in the light render of screen", done.stdout)

    def test_blank_fractal_fails(self):
        def blank(light, dark):
            for img in (light, dark):
                img.rect(0, 60, W, 200, gray(255))
        done = self.sheet_case(mutate=blank)
        self.assertEqual(done.returncode, 1)
        self.assertIn("fractal not drawn in the light render of screen", done.stdout)

    def test_peek_capsule_found(self):
        done = self.board_case()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_peek_missing_capsule_fails(self):
        done = self.board_case(light_capsule=gray(128), dark_capsule=gray(128),
                               mutate=lambda light, dark: dark.rect(0, 0, W, 40, gray(0)))
        self.assertEqual(done.returncode, 1)
        self.assertIn("peek capsule not found in screen", done.stdout)

    def test_peek_fractal_difference_outside_fails(self):
        # The pixels around the capsule differ: the render was not deterministic.
        done = self.board_case(mutate=lambda light, dark: dark.rect(10, 750, 40, 30, gray(160)))
        self.assertEqual(done.returncode, 1)
        self.assertIn("the fractal around the peek capsule differs", done.stdout)

    def test_peek_low_component_coverage_fails(self):
        # Only a thin frame of the capsule differs between the two renders.
        def ring(light, dark):
            for img in (light, dark):
                img.rect(*CAPSULE, gray(128))
            light.rect(CAPSULE[0], CAPSULE[1], CAPSULE[2], 3, gray(240)).rect(CAPSULE[0], CAPSULE[1] + 37, CAPSULE[2], 3, gray(240))
            light.rect(CAPSULE[0], CAPSULE[1], 3, 40, gray(240)).rect(CAPSULE[0] + 217, CAPSULE[1], 3, 40, gray(240))
        done = self.board_case(mutate=ring)
        self.assertEqual(done.returncode, 1)
        self.assertIn("peek capsule poorly covered", done.stdout)

    def test_non_positive_peek_separation_fails(self):
        # The capsule differs, but it is brighter in dark than in light.
        done = self.board_case(light_capsule=gray(100), dark_capsule=gray(160))
        self.assertEqual(done.returncode, 1)
        self.assertIn("peek capsule not distinguishable", done.stdout)

    def test_sheet_coverage_below_floor_fails(self):
        def under(light, dark):
            light.rect(SHEET[0], SHEET[1] + 100, SHEET[2], 400, gray(110))   # 20 % light
        done = self.sheet_case(mutate=under)
        self.assertEqual(done.returncode, 1)
        self.assertIn("coverage 0.2", done.stdout)

    def test_region_on_undecodable_image_fails(self):
        light, dark = board()
        manifest = [entry("Screen", "Group", "screen", ["fractal"],
                          {"light": [region("fractal", FRACTAL)], "dark": [region("fractal", FRACTAL)]})]
        self.imported(manifest=manifest, images={"screen": (light, dark)})
        (self.en / "screen.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 40)
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("undecodable image: screen.png", done.stdout)

    def regions_case(self, light_region, dark_region=None):
        light, dark = board()
        regions = {"light": [region("fractal", light_region)], "dark": [region("fractal", dark_region or light_region)]}
        return self.one(["fractal"], regions, (light, dark))

    def test_region_nan_fails(self):
        done = self.regions_case((float("nan"), 60, W, 600))
        self.assertEqual(done.returncode, 1)
        self.assertIn("invalid fractal region in screen (light): not finite", done.stdout)

    def test_region_non_positive_size_fails(self):
        done = self.regions_case((0, 60, 0, 600))
        self.assertEqual(done.returncode, 1)
        self.assertIn("non-positive size", done.stdout)

    def test_region_outside_image_fails(self):
        done = self.regions_case((0, 600, W, 600))
        self.assertEqual(done.returncode, 1)
        self.assertIn("outside the image", done.stdout)

    def test_region_pair_geometry_mismatch_fails(self):
        done = self.regions_case(FRACTAL, (0, 62, W, 600))
        self.assertEqual(done.returncode, 1)
        self.assertIn("fractal region differs between light and dark: screen", done.stdout)

    def test_missing_regions_fail(self):
        light, dark = board()
        manifest = [entry("Screen", "Group", "screen", ["fractal"])]
        self.imported(manifest=manifest, images={"screen": (light, dark)})
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("no measured regions: screen", done.stdout)


class FoldTests(GalleryTestCase):
    """A scenario with a `fold` rect (pt): the peek capsule must sit just past its trailing edge."""
    FOLD = {"x": 181, "y": 0, "w": 40, "h": H}

    def fold_case(self, capsule_x, lang=None, fold=None, safe=None):
        manifest = [entry("Screen", "Group", "screen", ["peek", "fractal"],
                          {"light": [region("peek", PEEK_BAND), region("fractal", FRACTAL)],
                           "dark": [region("peek", PEEK_BAND), region("fractal", FRACTAL)]})]
        manifest[0]["fold"] = fold or self.FOLD
        if safe:
            manifest[0]["safeArea"] = safe
        images = []
        for capsule in (gray(235), gray(50)):
            img = Image(color=gray(128)).stripes(*FRACTAL)
            img.rect(capsule_x, 790, 120, 40, capsule)
            images.append(img)
        flag = ["--lang", lang] if lang else []
        self.imported(*flag, manifest=manifest, images={"screen": tuple(images)})
        return self.check(*flag)

    def test_capsule_clearing_the_fold_on_the_trailing_side_passes(self):
        done = self.fold_case(221)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_capsule_a_pixel_inside_the_fold_edge_passes(self):
        done = self.fold_case(220)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_centred_capsule_over_the_fold_fails(self):
        done = self.fold_case(141)
        self.assertEqual(done.returncode, 1)
        self.assertIn("peek capsule on the fold in screen", done.stdout)

    def test_capsule_shifted_twice_the_minimum_fails(self):
        done = self.fold_case(281)
        self.assertEqual(done.returncode, 1)
        self.assertIn("peek capsule has the wrong size or position in screen", done.stdout)


    def test_right_to_left_capsule_before_the_fold_passes(self):
        # Hebrew and Arabic: the trailing side is the left one, so the capsule ends where the fold starts (181).
        for lang in ("he", "ar"):
            done = self.fold_case(61, lang)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_right_to_left_capsule_one_device_inset_out_passes_and_180_pt_out_fails(self):
        # The gallery's override is physical while the offset mirrors: the capsule lands one inset (84 pt) past the minimal
        # position (x 61). The inset widens the bound; a capsule 180 pt out fails whatever the inset.
        inset = {"left": 0, "right": 84}
        done = self.fold_case(1, "he", safe=inset)          # 60 pt out, within the inset's allowance
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        done = self.fold_case(1, "he")                       # 60 pt out without an inset: too far
        self.assertEqual(done.returncode, 1)
        self.assertIn("peek capsule has the wrong size or position in screen", done.stdout)
        far = {"x": 361, "y": 0, "w": 40, "h": H}            # the capsule (x 61 to 181) ends 180 pt before this fold's mirrored edge
        done = self.fold_case(61, "ar", fold=far, safe=inset)
        self.assertEqual(done.returncode, 1)
        self.assertIn("peek capsule has the wrong size or position in screen", done.stdout)

    def test_right_to_left_capsule_after_the_fold_fails(self):
        done = self.fold_case(221, "he")
        self.assertEqual(done.returncode, 1)
        self.assertIn("peek capsule not on the trailing side of the fold in screen", done.stdout)

    def test_right_to_left_capsule_over_the_fold_fails(self):
        done = self.fold_case(141, "ar")
        self.assertEqual(done.returncode, 1)
        self.assertIn("peek capsule on the fold in screen", done.stdout)


class SafeAreaTests(GalleryTestCase):
    """Unequal leading and trailing safe-area insets move the centre the capsule is judged against."""
    def inset_case(self, safe):
        manifest = [entry("Screen", "Group", "screen", ["peek", "fractal"],
                          {"light": [region("peek", PEEK_BAND), region("fractal", FRACTAL)],
                           "dark": [region("peek", PEEK_BAND), region("fractal", FRACTAL)]})]
        if safe:
            manifest[0]["safeArea"] = safe
        images = []
        for capsule in (gray(235), gray(50)):
            img = Image(color=gray(128)).stripes(*FRACTAL)
            img.rect(151, 790, 220, 40, capsule)   # centre 261: 60 pt right of the window centre
            images.append(img)
        self.imported(manifest=manifest, images={"screen": tuple(images)})
        return self.check()

    def test_capsule_off_centre_without_insets_fails(self):
        done = self.inset_case(None)
        self.assertEqual(done.returncode, 1)
        self.assertIn("off centre", done.stdout)

    def test_capsule_centred_between_unequal_insets_passes(self):
        done = self.inset_case({"left": 84, "right": 0})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class GlassSheetTests(GalleryTestCase):
    """A translucent sheet (the opening and medium detents, the regular-width form sheet) shows the board through it:
    its background is not lit or dark, but the region still reads lighter in the light render than in the dark one."""

    def glass_case(self, light=gray(205), dark=gray(130), measure=False):
        lightimg, darkimg = Image(color=gray(128)).stripes(0, 60, W, 200), Image(color=gray(128)).stripes(0, 60, W, 200)
        lightimg.rect(*SHEET, light)
        darkimg.rect(*SHEET, dark)
        regions = {"light": [region("sheetGlass", SHEET), region("fractal", (0, 60, W, 200))],
                   "dark": [region("sheetGlass", SHEET), region("fractal", (0, 60, W, 200))]}
        return self.one(["sheetGlass", "fractal"], regions, (lightimg, darkimg), measure=measure)

    def test_glass_sheet_passes(self):
        done = self.glass_case()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_glass_sheet_without_separation_fails(self):
        done = self.glass_case(light=gray(140), dark=gray(130))
        self.assertEqual(done.returncode, 1)
        self.assertIn("translucent sheet does not separate light from dark in screen", done.stdout)

    def test_glass_sparse_difference_fails(self):
        # Bright and dark pixels over 14 % of the region lift the mean difference past the threshold, but the rest of the
        # region does not separate light from dark.
        lightimg, darkimg = Image(color=gray(128)), Image(color=gray(128))
        for img in (lightimg, darkimg):
            img.stripes(0, 60, W, 200)
        lightimg.rect(*SHEET, gray(128)).rect(SHEET[0], SHEET[1], SHEET[2] // 7, SHEET[3], gray(255))
        darkimg.rect(*SHEET, gray(128)).rect(SHEET[0], SHEET[1], SHEET[2] // 7, SHEET[3], gray(0))
        regions = {"light": [region("sheetGlass", SHEET), region("fractal", (0, 60, W, 200))],
                   "dark": [region("sheetGlass", SHEET), region("fractal", (0, 60, W, 200))]}
        done = self.one(["sheetGlass", "fractal"], regions, (lightimg, darkimg))
        self.assertEqual(done.returncode, 1)
        self.assertIn("translucent sheet separates light from dark over too little of its region in screen", done.stdout)

    def test_glass_sheet_reversed_fails(self):
        done = self.glass_case(light=gray(100), dark=gray(200))
        self.assertEqual(done.returncode, 1)
        self.assertIn("translucent sheet does not separate", done.stdout)

    def test_glass_measure_mode_reports(self):
        done = self.glass_case(light=gray(140), dark=gray(130), measure=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("glass_delta", done.stdout)


class MeasureTests(GalleryTestCase):
    def test_measure_mode_reports_without_enforcing(self):
        def heavy(light, dark):
            light.rect(SHEET[0], SHEET[1] + 100, SHEET[2], 400, gray(110))
        done = self.sheet_case(mutate=heavy, measure=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("calibration screen", done.stdout)
        calibration = json.loads((self.en / "calibration.json").read_text())
        self.assertLess(calibration["screen"]["sheet_light_coverage"], 0.3)
        self.assertGreater(calibration["screen"]["sheet_dark_coverage"], 0.9)

    def test_measure_mode_reports_peek(self):
        done = self.board_case(light_capsule=gray(100), dark_capsule=gray(160), measure=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        calibration = json.loads((self.en / "calibration.json").read_text())
        self.assertLess(calibration["screen"]["peek"]["separation"], 0)
        self.assertEqual(calibration["screen"]["peek"]["components"], 1)

    def test_measure_mode_still_enforces_structure(self):
        self.imported()
        (self.en / "mid-screen.dark.png").unlink()
        done = self.check("--measure")
        self.assertEqual(done.returncode, 1)
        self.assertIn("missing: mid-screen.dark.png", done.stdout)

    def test_measure_mode_still_enforces_fractal(self):
        def blank(light, dark):
            for img in (light, dark):
                img.rect(0, 60, W, 200, gray(255))
        done = self.sheet_case(mutate=blank, measure=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("fractal not drawn", done.stdout)


class PartialCheckTests(GalleryTestCase):
    """`--check --only PATTERN [--platform P]`: the partial check of one --only run judges only the scenarios its pattern
    names (comma-separated substrings of names or slugs, as the snapshot test filters them), on the platform it rendered."""

    def partial_import(self, only, manifest=MANIFEST, *args, name="p", images=None):
        done = self.run_script("--import", str(self.source(manifest=manifest, only=only, images=images, name=name)),
                               "--partial", *args)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_fresh_folder_passes_with_only_what_was_rendered(self):
        # A fresh worktree: no earlier gallery. The full check would still pass here (the first partial import keeps only
        # what it rendered), so the English folder of an earlier gallery is the case that matters (below); this one pins
        # the line.
        self.partial_import({"mid-screen"})
        done = self.check("--only", "mid")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("CHECK OK [en] (partial): 1 cards on iphone, light and dark complete and correctly rendered", done.stdout)

    def test_ignores_scenarios_the_pattern_does_not_name(self):
        # An earlier English gallery lacks a new scenario: the full check wants it, the partial check of another one does not.
        self.imported(manifest=MANIFEST[:2])
        self.partial_import({"zeta-screen"})
        self.assertEqual(self.check().returncode, 1)
        done = self.check("--only", "zeta")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("CHECK OK [en] (partial): 1 cards", done.stdout)

    def test_judges_the_named_scenarios_by_every_rule(self):
        blank = Image(46, 100, gray(128)).png()
        self.partial_import({"mid-screen"}, images={"mid-screen": (blank, self.small()[1])})
        done = self.check("--only", "mid")
        self.assertEqual(done.returncode, 1)
        self.assertIn("CHECK FAILED [en]", done.stdout)
        self.assertIn("blank render (every pixel one colour): mid-screen.png", done.stdout)

    def test_a_duplicate_slug_among_the_other_scenarios_fails(self):
        # The duplicate-slug rule is a whole-gallery rule: a pattern that does not name the duplicate does not hide it.
        self.imported(manifest=MANIFEST + [plain("Zeta again", "Second group", "zeta-screen")])
        self.partial_import({"mid-screen"})
        done = self.check("--only", "mid")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("duplicate slug: zeta-screen", done.stdout)

    def test_a_named_scenario_without_its_images_fails(self):
        self.imported(manifest=MANIFEST[:2])
        self.partial_import({"zeta-screen"})
        done = self.check("--only", "zeta,mid")
        self.assertEqual(done.returncode, 1)
        self.assertIn("missing: mid-screen.png", done.stdout)

    def test_matches_names_case_blind_and_slugs(self):
        self.imported()
        done = self.check("--only", " ZETA , mid-screen")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("CHECK OK [en] (partial): 2 cards", done.stdout)

    def test_a_stray_image_of_a_named_scenario_counts_other_strays_do_not(self):
        self.imported()
        (self.en / "elsewhere.png").write_bytes(self.small()[0])
        done = self.check("--only", "mid")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        skipped = [{**e, "skipped": "not on this pass"} if e["slug"] == "mid-screen" else e for e in MANIFEST]
        (self.en / "manifest.json").write_text(json.dumps(skipped))
        (self.en / "mid-screen.png").write_bytes(self.small()[0])
        done = self.check("--only", "mid")
        self.assertEqual(done.returncode, 1)
        self.assertIn("stray image (skipped scenario): mid-screen.png", done.stdout)
        self.assertNotIn("elsewhere.png", done.stdout)

    def test_a_pattern_without_terms_selects_every_scenario(self):
        # As the snapshot test reads it: no term renders every scenario.
        self.imported()
        done = self.check("--only", " , ")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("CHECK OK [en] (partial): 3 cards", done.stdout)

    def test_a_pattern_that_names_no_scenario_fails(self):
        self.imported()
        done = self.check("--only", "nothing-like-it")
        self.assertEqual(done.returncode, 1)
        self.assertIn("no scenario matches --only 'nothing-like-it'", done.stdout)

    def test_the_page_still_shows_every_card(self):
        self.imported()
        self.assertEqual(self.check("--only", "mid").returncode, 0)
        page = self.page.read_text(encoding="utf-8")
        for e in MANIFEST:
            self.assertIn(f'id="iphone-en-{e["slug"]}"', page)

    def test_platform_names_the_device_gallery(self):
        # The iPad's gallery is previews/ipad/<lang>/ (the Duo's previews/duo/<lang>/), the iPhone's previews/iphone/<lang>/.
        self.partial_import({"mid-screen"}, MANIFEST, "--platform", "ipad")
        done = self.check("--only", "mid", "--platform", "ipad")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("CHECK OK [en] (partial): 1 cards on ipad", done.stdout)
        # The iPhone's gallery has no such folder.
        self.assertNotEqual(self.check("--only", "mid").returncode, 0)

    def test_a_device_pass_is_a_partial_check(self):
        self.imported("--platform", "ipad")
        done = self.run_script("--check", "--platform", "ipad")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("CHECK OK [en] (partial): 3 cards on ipad", done.stdout)

    def test_unknown_platform_is_refused(self):
        self.imported()
        done = self.check("--only", "mid", "--platform", "watch")
        self.assertEqual(done.returncode, 2)

    def test_lang_is_refused_with_the_full_check(self):
        self.imported()
        done = self.run_script("--check", "--lang", "fr")
        self.assertEqual(done.returncode, 2)
        self.assertIn("--lang", done.stderr)


class PageTests(GalleryTestCase):
    def three_devices(self):
        for device in ("iphone", "ipad", "duo"):
            self.imported("--platform", device, name=f"src-{device}")

    def mac_window(self, lang="en", name="mac-hero"):
        (self.out / "mac" / lang).mkdir(parents=True, exist_ok=True)
        (self.out / "mac" / lang / f"{name}.png").write_bytes(self.small()[0])

    def test_one_page_shows_every_device_and_language(self):
        self.three_devices()
        self.imported("--platform", "iphone", "--lang", "fr", name="src-fr")
        self.imported("--platform", "ipad", "--lang", "fr", name="src-fr-ipad")
        self.mac_window()
        self.assertEqual(self.run_script("--page").returncode, 0)
        page = self.page.read_text(encoding="utf-8")
        for device in ("iphone", "ipad", "duo", "mac"):
            self.assertIn(f'<section id="{device}" class="device">', page)
        self.assertLess(page.index('id="iphone"'), page.index('id="ipad"'))
        self.assertLess(page.index('id="duo"'), page.index('id="mac"'))
        self.assertIn('href="ipad/fr/zeta-screen.png"', page)
        self.assertTrue((self.out / "ipad" / "fr" / "zeta-screen.png").is_file())
        self.assertIn('href="mac/en/mac-hero.png"', page)
        self.assertIn('<select id="lang-picker"><option value="en">English</option><option value="fr">French</option>', page)
        self.assertIn("Not rendered in French", page.split('<section id="duo"')[1].split('<section id="mac"')[0])
        ids = re.findall(r'\bid="([^"]+)"', page)
        self.assertEqual(len(ids), len(set(ids)), "section and figure ids are unique")
        self.assertNotIn("/Users/", page)
        self.assertNotIn(str(self.root), page)

    def test_a_group_named_like_a_scenario_keeps_ids_unique(self):
        self.imported(manifest=[plain("Alpha", "Zeta screen", "zeta-screen")])
        page = self.page.read_text(encoding="utf-8")
        ids = re.findall(r'\bid="([^"]+)"', page)
        self.assertEqual(len(ids), len(set(ids)), ids)

    def test_english_only_gallery_has_no_language_picker(self):
        self.imported()
        self.assertEqual(self.run_script("--page").returncode, 0)
        page = self.page.read_text(encoding="utf-8")
        self.assertNotIn("<select", page)
        self.assertNotIn("Not rendered in", page)

    def test_a_device_without_any_gallery_has_no_section(self):
        self.imported()
        page = self.page.read_text(encoding="utf-8")
        self.assertIn('<section id="iphone"', page)
        self.assertNotIn('<section id="ipad"', page)
        self.assertNotIn('<section id="mac"', page)


class FullCheckTests(GalleryTestCase):
    def three_devices(self, manifest=MANIFEST):
        for device in ("iphone", "ipad", "duo"):
            self.imported("--platform", device, manifest=manifest, name=f"src-{device}")

    def failed(self):
        done = self.full_check()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        return done.stdout

    def slides(self, **names):
        """A scratch slides folder naming the given captures: PREVIEW_GALLERY_SLIDES."""
        folder = self.root / "slides"
        folder.mkdir(exist_ok=True)
        (folder / "screenshots.json").write_text(json.dumps(
            {"slides": [{"backgroundImage": names.get("background"), "phones": [{"capture": c} for c in names.get("captures", [])]}]}))
        self.env["PREVIEW_GALLERY_SLIDES"] = str(folder)

    def test_three_devices_pass_in_one_run(self):
        self.three_devices()
        done = self.full_check()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("CHECK OK [en]: 9 cards on iphone, ipad and duo, light and dark complete and correctly rendered", done.stdout)
        self.assertNotIn("(partial)", done.stdout)
        self.assertNotIn("also checked", done.stdout)

    def test_an_empty_english_gallery_fails(self):
        for device in ("iphone", "ipad", "duo"):
            self.imported("--platform", device, manifest=[], name=f"empty-{device}")
        out = self.failed()
        for device in ("iphone", "ipad", "duo"):
            self.assertIn(f"{device}/en: no card (an empty gallery is a missing one", out)
        # The partial check of a run keeps judging only what it rendered.
        self.assertEqual(self.run_script("--check", "--platform", "ipad").returncode, 0)

    def test_a_missing_device_fails(self):
        self.imported("--platform", "iphone", name="a")
        self.imported("--platform", "ipad", name="b")
        self.assertIn("duo/en: no gallery (scripts/snapshot-gallery.sh --device duo)", self.failed())

    def test_a_problem_names_its_folder(self):
        self.three_devices()
        (self.out / "ipad" / "en" / "mid-screen.dark.png").unlink()
        out = self.failed()
        self.assertIn("CHECK FAILED [en] (", out)
        self.assertIn("  ipad/en: missing: mid-screen.dark.png", out)

    def test_language_folders_are_judged_too(self):
        self.three_devices()
        self.imported("--lang", "fr", manifest=MANIFEST[:2], name="src-fr")
        done = self.full_check()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("also checked: iphone/fr (2 cards)", done.stdout)
        (self.out / "iphone" / "fr" / "alpha-b-q.png").unlink()
        self.assertIn("  iphone/fr: missing: alpha-b-q.png", self.failed())

    def test_devices_must_name_the_same_scenarios(self):
        self.three_devices()
        self.imported("--platform", "duo", manifest=MANIFEST[:2], name="src-duo-old")
        self.assertIn("duo/en: scenario not in this gallery: mid-screen", self.failed())

    def test_a_language_slug_that_is_no_longer_a_scenario_fails(self):
        self.three_devices()
        self.imported("--lang", "fr", manifest=[plain("Gone", "G", "gone")], name="src-fr")
        self.assertIn("iphone/fr: no longer a scenario: gone", self.failed())

    def test_a_png_outside_the_galleries_is_stray(self):
        self.three_devices()
        for relative in ("board-julia.png", "ipad/loose.png", "watch/en/x.png"):
            (self.out / relative).parent.mkdir(parents=True, exist_ok=True)
            (self.out / relative).write_bytes(self.small()[0])
        out = self.failed()
        for relative in ("board-julia.png", "ipad/loose.png", "watch/en/x.png"):
            self.assertIn(f"stray image (no gallery): {relative}", out)

    def test_mac_and_artwork_pngs_must_be_named_by_a_slide(self):
        self.three_devices()
        self.slides(captures=["mac/mac-hero", "board-julia"], background="artwork/bg")
        for relative in ("mac/en/mac-hero.png", "mac/fr/mac-hero.png", "artwork/bg.png"):
            (self.out / relative).parent.mkdir(parents=True, exist_ok=True)
            (self.out / relative).write_bytes(self.small()[0])
        done = self.full_check()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("mac/en (1 window)", done.stdout)
        (self.out / "mac" / "en" / "x.png").write_bytes(self.small()[0])
        (self.out / "artwork" / "y.png").write_bytes(self.small()[0])
        out = self.failed()
        self.assertIn("stray image (no slide names it): mac/en/x.png", out)
        self.assertIn("stray image (no slide names it): artwork/y.png", out)
        self.assertNotIn("mac-hero.png", out)

    def test_the_check_passes_with_no_mac_or_artwork_file(self):
        self.three_devices()
        self.slides(captures=["mac/mac-hero"], background="artwork/bg")
        self.assertEqual(self.full_check().returncode, 0)

    def test_three_partial_english_galleries_fail(self):
        for device in ("iphone", "ipad", "duo"):
            done = self.run_script("--import", str(self.source(only={"zeta-screen"}, name=f"p-{device}")), "--partial", "--platform", device)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        out = self.failed()
        for device in ("iphone", "ipad", "duo"):
            for slug in ("mid-screen", "alpha-b-q"):
                self.assertIn(f"{device}/en: not rendered: {slug}", out)

    def test_skipped_cards_are_named_with_their_folder(self):
        manifest = [plain("Zeta screen", "Second group", "zeta-screen"),
                    {**plain("Folded pose", "First group", "folded-pose"), "skipped": "no hinge here"}]
        for device in ("iphone", "ipad", "duo"):
            self.imported("--platform", device, manifest=manifest, only={"zeta-screen"}, name=f"s-{device}")
        done = self.full_check()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("ipad/en/folded-pose skipped: no hinge here", done.stdout.splitlines())

    def test_a_scenario_file_problem_is_reported_once(self):
        self.three_devices()
        bad = self.root / "Bad.swift"
        bad.write_text("let x = view.preferredColorScheme(.dark)\n")
        self.env["PREVIEW_GALLERY_SCENARIOS"] = str(bad)
        self.assertEqual(self.failed().count("forbidden in scenario file Bad.swift"), 1)


if __name__ == "__main__":
    unittest.main()
