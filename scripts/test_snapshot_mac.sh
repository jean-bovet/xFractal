#!/bin/bash
# Checks for scripts/snapshot-mac.sh (planning/issue-24-plan.md): a stub `xcodebuild` first on a PATH of the stubs and the
# system directories (no `buildlock`, as in the lifecycle tests of the gallery script) prints the Mac windows as the test
# does; PREVIEW_GALLERY_OUT is a temp folder, so nothing is written under a checkout.
#
#   scripts/test_snapshot_mac.sh [case ...]
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FAILED=0

# A 1 x 1 PNG, base64 on one line.
PNG_B64="iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="

setup() {   # $1 = "windows" (the test prints two) or "none"
    T="$(mktemp -d)"
    mkdir -p "$T/bin" "$T/tree/scripts" "$T/tree/xFractal.xcodeproj"
    cp "$ROOT/scripts/snapshot-mac.sh" "$ROOT/scripts/preview-gallery.py" "$ROOT/scripts/preview-luminance.swift" "$T/tree/scripts/"
    cat > "$T/bin/xcodebuild" <<STUB
#!/bin/bash
echo "xcodebuild \$*" >> "$T/calls.log"
if [ "$1" = windows ]; then
    echo "mac-gallery: 2 window(s)"
    echo "mac-gallery-png mac-mandelbrot $PNG_B64"
    echo "mac-gallery-png mac-controls-julia $PNG_B64"
fi
exit 0
STUB
    printf '#!/bin/bash\n' > "$T/bin/caffeinate"
    chmod +x "$T/bin/"*
    export PATH="$T/bin:/usr/bin:/bin:/usr/sbin:/sbin" PREVIEW_GALLERY_OUT="$T/previews"
    : > "$T/calls.log"
}

run() { "$T/tree/scripts/snapshot-mac.sh" "$@" > "$T/out.log" 2>&1; }
expect() { local name="$1" what="$2"; shift 2; if "$@"; then echo "ok   $name: $what"; else echo "FAIL $name: $what"; FAILED=1; fi }

writes_under_the_output_root() {
    setup windows
    run; local status=$?
    expect writes_under_the_output_root "exits zero" [ "$status" = 0 ]
    expect writes_under_the_output_root "both windows are in previews/mac/en/" bash -c '[ -s "$0/previews/mac/en/mac-mandelbrot.png" ] && [ -s "$0/previews/mac/en/mac-controls-julia.png" ]' "$T"
    expect writes_under_the_output_root "decoded to PNG files" bash -c 'head -c 4 "$0/previews/mac/en/mac-mandelbrot.png" | tail -c 3 | grep -q PNG' "$T"
    expect writes_under_the_output_root "nothing under the checkout's previews/" [ ! -e "$T/tree/previews" ]
}

clears_the_language_folder_first() {
    setup windows
    mkdir -p "$T/previews/mac/en" "$T/previews/mac/fr"
    echo old > "$T/previews/mac/en/old.png"
    echo keep > "$T/previews/mac/fr/keep.png"
    run; local status=$?
    expect clears_the_language_folder_first "exits zero" [ "$status" = 0 ]
    expect clears_the_language_folder_first "the stale window is gone" [ ! -e "$T/previews/mac/en/old.png" ]
    expect clears_the_language_folder_first "another language's folder stays" [ -f "$T/previews/mac/fr/keep.png" ]
}

rebuilds_the_page() {
    setup windows
    run; local status=$?
    expect rebuilds_the_page "exits zero" [ "$status" = 0 ]
    expect rebuilds_the_page "previews/index.html links the windows" bash -c 'grep -q "mac/en/mac-mandelbrot.png" "$0/previews/index.html" && grep -q "mac/en/mac-controls-julia.png" "$0/previews/index.html"' "$T"
}

fails_without_a_png() {
    setup none
    mkdir -p "$T/previews/mac/en"
    echo old > "$T/previews/mac/en/old.png"
    run; local status=$?
    expect fails_without_a_png "exits 1" [ "$status" = 1 ]
    expect fails_without_a_png "says the test printed no PNG" grep -q "the test printed no PNG \[en\]" "$T/out.log"
    expect fails_without_a_png "the earlier windows are kept" [ -f "$T/previews/mac/en/old.png" ]
    expect fails_without_a_png "no page built" [ ! -e "$T/previews/index.html" ]
}

ALL="writes_under_the_output_root clears_the_language_folder_first rebuilds_the_page fails_without_a_png"
for c in ${@:-$ALL}; do
    if declare -F "$c" > /dev/null; then "$c"; else echo "FAIL unknown case: $c"; FAILED=1; fi
done
[ "$FAILED" = 0 ] && echo "all Mac snapshot checks passed"
exit "$FAILED"
