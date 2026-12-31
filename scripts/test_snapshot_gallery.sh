#!/bin/bash
# Lifecycle checks for scripts/snapshot-gallery.sh (planning/gallery-scenarios-plan.md): a stub `xcrun` and `xcodebuild`
# first on PATH answer from a state file, so no real simulator is touched. PATH is the stubs plus the system directories
# only, so a real `simpool` / `buildlock` is never reached: the fallback cases run without them, the pool_* cases add
# stubs of both (pool_setup).
#
#   scripts/test_snapshot_gallery.sh [case ...]                 # all cases, or the named ones
#   SNAPSHOT_GALLERY_SCRIPT=/path/to/copy scripts/test_snapshot_gallery.sh   # test a mutated copy (mutation checks)
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPT="${SNAPSHOT_GALLERY_SCRIPT:-$ROOT/scripts/snapshot-gallery.sh}"
FAILED=0
UDID="11111111-2222-3333-4444-555555555555"
OTHER="88888888-0000-0000-0000-000000000000"

setup() {   # $1 = state ("Booted"|"Shutdown"|"missing"), $2 = lastBootedAt
    T="$(mktemp -d)"
    mkdir -p "$T/bin"
    export TMPDIR="$T" STUB_LOG="$T/calls.log" STUB_STATE="$T/state.json" STUB_FAIL="" XFRACTAL_SNAPSHOT_LOCK="$T/lock" \
        STUB_COUNT="$T/count" XFRACTAL_SNAPSHOT_WAIT=0 XFRACTAL_SNAPSHOT_IDENT_WAIT=0 XFRACTAL_SNAPSHOT_DD="$T/dd" XFRACTAL_SNAPSHOT_KILL_GRACE=1 \
        PREVIEW_GALLERY_OUT="$T/previews"
    unset STUB_OTHER_GONE_AFTER STUB_OTHER_AFTER STUB_PGREP STUB_LSTART STUB_NO_IDENT STUB_OTHER_ON_BOOTSTATUS \
        STUB_BOOTSTATUS_BLOCK STUB_BUILD_BLOCK STUB_TEST_BLOCK STUB_BUILD_FAIL STUB_TEST_MODE STUB_OTHER_DURING_BUILD \
        STUB_IDENT_AFTER STUB_BOOT_NOOP STUB_SHUTDOWN_FAIL_AFTER_TEST STUB_IGNORE_TERM STUB_ACQUIRE_FAIL STUB_ACQUIRE_BLOCK \
        STUB_BOUNDARY STUB_BOUNDARY_en STUB_BOUNDARY_fr STUB_RELEASE_SLOW STUB_BOOT_STATUS STUB_BUILDLOCK_STATUS \
        STUB_BUILD_BLOCK_NTH STUB_TEST_BLOCK_DEVICE STUB_TEST_FAIL_DEVICE STUB_RELEASE_GATE STUB_RELEASE_HANG STUB_SHUTDOWN_GATE \
        STUB_SHUTDOWN_HANG XFRACTAL_SNAPSHOT_CLEANUP_LIMIT
    : > "$STUB_LOG"
    if [ "$1" = missing ]; then
        echo '{"devices": {"iOS 27.0": []}}' > "$STUB_STATE"
    else
        python3 - "$STUB_STATE" "$UDID" "$1" "${2:-}" <<'PY'
import json, sys
path, udid, state, boot = sys.argv[1:5]
device = {"name": "xFractal Agent", "udid": udid, "state": state, "isAvailable": True}
if boot: device["lastBootedAt"] = boot
json.dump({"devices": {"iOS 27.0": [device]}}, open(path, "w"))
PY
    fi
    cat > "$T/bin/xcrun" <<'STUB'
#!/bin/bash
echo "$*" >> "$STUB_LOG"
[ -s "$XFRACTAL_SNAPSHOT_LOCK" ] && cp "$XFRACTAL_SNAPSHOT_LOCK" "$TMPDIR/lock.seen"   # the holder's line, mid-run
[ "$1" = simctl ] || exit 99
fails() { case ",$STUB_FAIL," in *",$1,"*) return 0 ;; esac; return 1; }
add_other() {
    python3 - "$STUB_STATE" "$1" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
if not any(d["name"] == sys.argv[2] for ds in data["devices"].values() for d in ds):
    data["devices"]["iOS 27.0"].append({"name": sys.argv[2], "udid": "88888888-0000-0000-0000-000000000000", "state": "Booted", "isAvailable": True})
json.dump(data, open(sys.argv[1], "w"))
PY
}
set_state() {
    python3 - "$STUB_STATE" "$1" "${2:-}" <<'PY'
import json, os, sys
path, state, udid = sys.argv[1:4]
data = json.load(open(path))
for devices in data["devices"].values():
    for d in devices:
        # The device simctl was asked about (the iPad and the Duo have their own simulators in the fallback), else ours.
        if (udid and d["udid"] != udid) or (not udid and d["name"] != "xFractal Agent"): continue
        d["state"] = state
        if state == "Booted" and not os.environ.get("STUB_NO_IDENT") and not os.environ.get("STUB_IDENT_AFTER"): d["lastBootedAt"] = "boot-new"
json.dump(data, open(path, "w"))
PY
}
case "$2" in
    list)
        fails list && { echo '{"devices": {}}'; echo "list refused" >&2; exit 1; }
        if [ -n "${STUB_OTHER_AFTER:-}" ]; then
            n=$(( $(cat "$STUB_COUNT.late" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$STUB_COUNT.late"
            [ "$n" -gt "$STUB_OTHER_AFTER" ] && add_other Late
        fi
        if [ -n "${STUB_IDENT_AFTER:-}" ]; then
            n=$(( $(cat "$STUB_COUNT.ident" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$STUB_COUNT.ident"
            [ "$n" -gt "$STUB_IDENT_AFTER" ] && python3 - "$STUB_STATE" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
for devices in data["devices"].values():
    for d in devices:
        if d["name"] == "xFractal Agent" and d["state"] == "Booted": d["lastBootedAt"] = "late-boot"
json.dump(data, open(sys.argv[1], "w"))
PY
        fi
        if [ -n "${STUB_OTHER_GONE_AFTER:-}" ]; then
            n=$(( $(cat "$STUB_COUNT" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$STUB_COUNT"
            [ "$n" -gt "$STUB_OTHER_GONE_AFTER" ] && python3 - "$STUB_STATE" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
for devices in data["devices"].values():
    for d in devices:
        if d["name"] == "Other": d["state"] = "Shutdown"
json.dump(data, open(sys.argv[1], "w"))
PY
        fi
        cat "$STUB_STATE" ;;
    boot) [ -n "${STUB_BOOT_STATUS:-}" ] && exit "$STUB_BOOT_STATUS"; [ -n "${STUB_BOOT_NOOP:-}" ] || set_state Booted "$3" ;;
    bootstatus)
        fails bootstatus && exit 1
        [ -n "${STUB_BOOTSTATUS_BLOCK:-}" ] && { echo $$ > "$TMPDIR/boot.pid"; if [ -n "${STUB_IGNORE_TERM:-}" ]; then trap '' TERM; while :; do sleep 0.2; done; fi; exec sleep 60; }
        [ -n "${STUB_OTHER_ON_BOOTSTATUS:-}" ] && add_other Midway
        exit 0 ;;
    shutdown)
        fails shutdown && { echo "shutdown refused" >&2; exit 1; }
        if [ -n "${STUB_SHUTDOWN_HANG:-}" ]; then   # ignores TERM, has a child, never ends
            echo $$ > "$TMPDIR/shutdown.pid"; sleep 60 & echo $! > "$TMPDIR/shutdown-child.pid"; trap '' TERM; while :; do sleep 0.2; done
        fi
        if [ -n "${STUB_SHUTDOWN_GATE:-}" ]; then   # waits (20 s at most) for the test to open the gate
            touch "$TMPDIR/shutting-down"
            for _ in $(seq 1 200); do [ -e "$TMPDIR/shutdown.go" ] && break; sleep 0.1; done
        fi
        set_state Shutdown "$3" ;;
    create) echo "$UDID_NEW" ;;
esac
STUB
    cat > "$T/bin/xcodebuild" <<'STUB'
#!/bin/bash
echo "xcodebuild $*" >> "$STUB_LOG"
[ -s "$XFRACTAL_SNAPSHOT_LOCK" ] && cp "$XFRACTAL_SNAPSHOT_LOCK" "$TMPDIR/lock.seen"   # the holder's line, mid-run
[ -s "$XFRACTAL_SNAPSHOT_LOCK" ] && cat "$XFRACTAL_SNAPSHOT_LOCK" >> "$TMPDIR/lock.lines"   # ... and every line it ever showed
case "$1" in
    build-for-testing)
        if [ -n "${STUB_BUILD_BLOCK_NTH:-}" ]; then   # block the Nth build only (a later pass of --device all)
            n=$(( $(cat "$TMPDIR/builds" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$TMPDIR/builds"
            [ "$n" = "$STUB_BUILD_BLOCK_NTH" ] && { echo $$ > "$TMPDIR/xcb.pid"; exec sleep 60; }
        fi
        [ -n "${STUB_BUILD_BLOCK:-}" ] && { echo $$ > "$TMPDIR/xcb.pid"; if [ -n "${STUB_IGNORE_TERM:-}" ]; then trap '' TERM; while :; do sleep 0.2; done; fi; exec sleep 60; }
        [ -n "${STUB_BUILD_FAIL:-}" ] && exit 1
        if [ -n "${STUB_OTHER_DURING_BUILD:-}" ]; then
            python3 - "$STUB_STATE" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["devices"]["iOS 27.0"].append({"name": "Late", "udid": "88888888-0000-0000-0000-000000000000", "state": "Booted", "isAvailable": True})
json.dump(d, open(sys.argv[1], "w"))
PY
        fi
        exit 0 ;;
    test-without-building)
        echo "TEST_RUNNER_XFRACTAL_SNAPSHOT_DEVICE=${TEST_RUNNER_XFRACTAL_SNAPSHOT_DEVICE:-}" >> "$STUB_LOG"
        echo "TEST_RUNNER_XFRACTAL_ARTWORK_DIR=${TEST_RUNNER_XFRACTAL_ARTWORK_DIR:-}" >> "$STUB_LOG"
        # One device's test only (a pass of --device all): it blocks, or fails.
        [ -n "${STUB_TEST_FAIL_DEVICE:-}" ] && [ "${TEST_RUNNER_XFRACTAL_SNAPSHOT_DEVICE:-}" = "$STUB_TEST_FAIL_DEVICE" ] && exit 1
        [ -n "${STUB_TEST_BLOCK_DEVICE:-}" ] && [ "${TEST_RUNNER_XFRACTAL_SNAPSHOT_DEVICE:-}" = "$STUB_TEST_BLOCK_DEVICE" ] && { echo $$ > "$TMPDIR/xcb.pid"; exec sleep 60; }
        [ -n "${STUB_TEST_BLOCK:-}" ] && { echo $$ > "$TMPDIR/xcb.pid"; if [ -n "${STUB_IGNORE_TERM:-}" ]; then trap '' TERM; while :; do sleep 0.2; done; fi; exec sleep 60; }
        case "${STUB_TEST_MODE:-ok}" in
            fail) exit 1 ;;
            noimport) mkdir -p "$TEST_RUNNER_XFRACTAL_SNAPSHOT_DIR" ;;
            badcheck) mkdir -p "$TEST_RUNNER_XFRACTAL_SNAPSHOT_DIR"
                      echo '[{"name":"A","group":"G","slug":"a","size":{"w":4,"h":4},"points":[4,4],"scale":2,"kinds":[]}]' > "$TEST_RUNNER_XFRACTAL_SNAPSHOT_DIR/manifest.json" ;;
            nomatch) mkdir -p "$TEST_RUNNER_XFRACTAL_SNAPSHOT_DIR"; echo '[]' > "$TEST_RUNNER_XFRACTAL_SNAPSHOT_DIR/manifest.json" ;;
            # A full run renders one card ("screen"); an --only run one card per term of its pattern (slug = the
            # term; "artwork" names no scenario), 4 x 4 pt at 2x, light and dark, so its partial check has cards to judge.
            *) mkdir -p "$TEST_RUNNER_XFRACTAL_SNAPSHOT_DIR"
               python3 - "$TEST_RUNNER_XFRACTAL_SNAPSHOT_DIR" "${TEST_RUNNER_XFRACTAL_SNAPSHOT_ONLY:-}" <<'PY'
import json, struct, sys, zlib
out, only = sys.argv[1], sys.argv[2]
def png(a, b):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\x00" + b"".join(bytes(a if (x + y) % 2 else b) for x in range(8)) for y in range(8))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
manifest = []
terms = [t.strip().lower() for t in only.split(",") if t.strip() and t.strip().lower() != "artwork"]
if not only.strip(): terms = ["screen"]   # a full run renders one card (an empty gallery fails the full check)
for term in terms:
    manifest.append({"name": term, "group": "G", "slug": term, "size": {"w": 4, "h": 4}, "points": [4, 4], "scale": 2, "kinds": []})
    open(f"{out}/{term}.png", "wb").write(png((250, 250, 250), (200, 200, 200)))
    open(f"{out}/{term}.dark.png", "wb").write(png((10, 10, 10), (50, 50, 50)))
json.dump(manifest, open(f"{out}/manifest.json", "w"))
PY
               ;;
        esac
        # The test's boundary line: STUB_BOUNDARY replaces it (empty: none), STUB_BOUNDARY_<lang> for one language's run.
        lang=""; prev=""
        for arg in "$@"; do [ "$prev" = -testLanguage ] && lang="$arg"; prev="$arg"; done
        per="STUB_BOUNDARY_$lang"
        if [ -n "${!per+set}" ]; then echo "${!per}"; else echo "${STUB_BOUNDARY-gallery: boundaries isolation=0 network=0}"; fi
        exit 0 ;;
esac
exit 0
STUB
    # caffeinate only logs its call (the real one would hold the Mac awake until the script's pid ends).
    printf '#!/bin/bash\necho "caffeinate $*" >> "$STUB_LOG"\n' > "$T/bin/caffeinate"
    # pgrep and ps answer the process-start-time identity only when STUB_PGREP is set.
    printf '#!/bin/bash\n[ -n "$STUB_PGREP" ] && echo 4242 || exit 1\n' > "$T/bin/pgrep"
    printf '#!/bin/bash\necho "$STUB_LSTART"\n' > "$T/bin/ps"
    chmod +x "$T/bin/"*
    export PATH="$T/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    MARKER="$T/xfractal-snapshot-gallery.booted"
    # The script resolves its project from its own location: a scratch tree holds the script under test. The project
    # directory stays empty: only the stub xcodebuild is given it.
    TREE="$T/tree"; mkdir -p "$TREE/scripts" "$TREE/xFractal.xcodeproj"
    cp "$SCRIPT" "$TREE/scripts/snapshot-gallery.sh"
    cp "$ROOT/scripts/preview-gallery.py" "$ROOT/scripts/preview-luminance.swift" "$ROOT/scripts/gallery-lock.py" "$TREE/scripts/"
    # The check's pixel helper, compiled once for the whole run (preview-gallery.py looks for it in TMPDIR).
    [ -x "$HELPER" ] && cp "$HELPER" "$T/"
}

# preview-gallery.py's compiled pixel helper, named by its source as the script names it, built once per run of this file.
HELPER_DIR="$(mktemp -d)"
HELPER="$HELPER_DIR/xfractal-preview-luminance-$(shasum -a 256 "$ROOT/scripts/preview-luminance.swift" | cut -c1-12)"
swiftc -O "$ROOT/scripts/preview-luminance.swift" -o "$HELPER" 2>/dev/null || true
trap 'rm -rf "$HELPER_DIR"' EXIT

POOL_UDID="77777777-0000-0000-0000-000000000000"

# The pool tools: `simpool acquire` prints POOL_UDID (or fails with 75, or blocks), `buildlock` runs the command after
# `--`, its output appended to --log. Every call is logged.
pool_setup() {
    setup Shutdown
    cat > "$T/bin/simpool" <<'STUB'
#!/bin/bash
echo "simpool $*" >> "$STUB_LOG"
case "$1" in
    acquire)
        [ -n "${STUB_ACQUIRE_FAIL:-}" ] && { echo "simpool: no simulator within the wait" >&2; exit 75; }
        [ -n "${STUB_ACQUIRE_BLOCK:-}" ] && { echo $$ > "$TMPDIR/acquire.pid"; exec sleep 60; }
        echo "77777777-0000-0000-0000-000000000000" ;;
    release)
        if [ -n "${STUB_RELEASE_HANG:-}" ]; then   # ignores TERM, has a child, never ends
            echo $$ > "$TMPDIR/release.pid"; sleep 60 & echo $! > "$TMPDIR/release-child.pid"; trap '' TERM; while :; do sleep 0.2; done
        fi
        if [ -n "${STUB_RELEASE_GATE:-}" ]; then   # waits (20 s at most) for the test to open the gate
            touch "$TMPDIR/releasing"
            for _ in $(seq 1 200); do [ -e "$TMPDIR/release.go" ] && break; sleep 0.1; done
        fi
        if [ -n "${STUB_RELEASE_SLOW:-}" ]; then touch "$TMPDIR/releasing"; sleep 4; fi
        touch "$TMPDIR/released" ;;
    *) exit 2 ;;
esac
STUB
    cat > "$T/bin/buildlock" <<'STUB'
#!/bin/bash
echo "buildlock $*" >> "$STUB_LOG"
[ -n "${STUB_BUILDLOCK_STATUS:-}" ] && { echo "buildlock: no build slot within the wait" >&2; exit "$STUB_BUILDLOCK_STATUS"; }
log=""
while [ "$1" != -- ]; do
    case "$1" in --log) log="$2"; shift 2 ;; --folder|--wait) shift 2 ;; *) shift ;; esac
done
shift
if [ -n "$log" ]; then exec "$@" >> "$log" 2>&1; else exec "$@"; fi
STUB
    printf '#!/bin/bash\necho "open $*" >> "$STUB_LOG"\n' > "$T/bin/open"
    chmod +x "$T/bin/simpool" "$T/bin/buildlock" "$T/bin/open"
}

expect() {   # $1 = case name, $2 = condition description, rest = test command
    local name="$1" what="$2"; shift 2
    if "$@"; then echo "ok   $name: $what"; else echo "FAIL $name: $what"; FAILED=1; fi
}
called() { grep -q -- "$1" "$STUB_LOG"; }
not_called() { ! called "$1"; }
marker_exists() { [ -f "$MARKER" ]; }
marker_absent() { [ ! -f "$MARKER" ]; }
marker_is() { [ "$(sed -n 2p "$MARKER" 2>/dev/null)" = "$1" ]; }
marker_source_is() { case "$(sed -n 2p "$MARKER" 2>/dev/null)" in "$1":*) return 0 ;; esac; return 1; }
gallery() { "$TREE/scripts/snapshot-gallery.sh" "$@" > "$T/out.log" 2>&1; }
dead() { ! kill -0 "$(cat "$1")" 2>/dev/null; }
alive_after() { kill -0 "$1" 2>/dev/null; }

# --- ownership ---

# The boot is accepted but no identity can be read: the marker is written at once (pending), the run fails, the boot
# is shut down; when that shutdown fails too, the pending marker survives and a later --shutdown finishes the job.
pending_marker() {
    setup Shutdown
    STUB_NO_IDENT=1 gallery --no-open; local status=$?
    expect pending_marker "unidentifiable boot: run fails" [ "$status" != 0 ]
    expect pending_marker "unidentifiable boot: shut down" called "simctl shutdown $UDID"
    expect pending_marker "unidentifiable boot: marker removed" marker_absent
    expect pending_marker "no build started" not_called xcodebuild
    setup Shutdown
    STUB_NO_IDENT=1 STUB_FAIL=shutdown gallery --no-open; status=$?
    expect pending_marker "failed shutdown: run fails" [ "$status" != 0 ]
    expect pending_marker "failed shutdown: the marker is kept, pending" marker_is pending
    unset STUB_NO_IDENT; STUB_FAIL=""
    gallery --shutdown; status=$?
    expect pending_marker "a pending marker is ours: --shutdown shuts it down" called "simctl shutdown $UDID"
    expect pending_marker "--shutdown exits zero" [ "$status" = 0 ]
    expect pending_marker "--shutdown removed the marker" marker_absent
}
missing_identity() { pending_marker; }

# TERM while the identity is still pending: the run ends, the boot is shut down, and a retry starts cleanly.
interrupted_retry() {
    setup Shutdown
    export STUB_NO_IDENT=1 XFRACTAL_SNAPSHOT_IDENT_WAIT=1
    "$TREE/scripts/snapshot-gallery.sh" --no-open > "$T/out.log" 2>&1 &
    local pid=$! i
    for i in $(seq 1 100); do marker_is pending && break; sleep 0.1; done
    expect interrupted_retry "the marker is pending while the identity is unreadable" marker_is pending
    kill -TERM "$pid"; wait "$pid"; local status=$?
    expect interrupted_retry "exits 143" [ "$status" = 143 ]
    expect interrupted_retry "the pending boot was shut down" called "simctl shutdown $UDID"
    expect interrupted_retry "marker removed" marker_absent
    unset STUB_NO_IDENT; export XFRACTAL_SNAPSHOT_IDENT_WAIT=0
    gallery --no-open; status=$?
    expect interrupted_retry "the retry runs to the end" [ "$status" = 0 ]
}

# The boot becomes identifiable only after a few listings: the run waits for it and goes on.
delayed_identity() {
    setup Shutdown
    export STUB_NO_IDENT=1 STUB_IDENT_AFTER=6
    gallery --no-open; local status=$?
    expect delayed_identity "exits zero" [ "$status" = 0 ]
    expect delayed_identity "reached the build" called "xcodebuild build-for-testing"
    expect delayed_identity "shut its own boot down" called "simctl shutdown $UDID"
}

# The boot never shows as Booted (no identity possible): fails, nothing built, marker gone.
boot_not_booted() {
    setup Shutdown
    STUB_BOOT_NOOP=1 gallery --no-open; local status=$?
    expect boot_not_booted "exits non-zero" [ "$status" != 0 ]
    expect boot_not_booted "no build started" not_called xcodebuild
    expect boot_not_booted "marker removed" marker_absent
}

# Without a process identity the marker uses simctl's boot time ("list"); a source that appears later never makes the
# same boot look like another one; an unreadable source keeps the marker.
fallback_identity() {
    setup Shutdown
    export STUB_BOOTSTATUS_BLOCK=1
    "$TREE/scripts/snapshot-gallery.sh" --no-open > "$T/out.log" 2>&1 &
    local pid=$! i
    for i in $(seq 1 100); do [ -s "$T/boot.pid" ] && break; sleep 0.1; done
    expect fallback_identity "recorded with the list source" marker_source_is list
    kill -TERM "$pid"; wait "$pid" 2>/dev/null
    setup Shutdown
    export STUB_BOOTSTATUS_BLOCK=1 STUB_PGREP=1 STUB_LSTART="Thu Oct 15 01:00:00 2026"
    "$TREE/scripts/snapshot-gallery.sh" --no-open > "$T/out.log" 2>&1 &
    pid=$!
    for i in $(seq 1 100); do [ -s "$T/boot.pid" ] && break; sleep 0.1; done
    expect fallback_identity "recorded with the proc source when a process is visible" marker_source_is proc
    kill -TERM "$pid"; wait "$pid" 2>/dev/null
}

identity_source_change() {
    setup Booted boot-2
    export STUB_PGREP=1 STUB_LSTART="Thu Oct 15 01:00:00 2026"
    printf '%s\nlist:boot-2\n' "$UDID" > "$MARKER"
    gallery --shutdown; local status=$?
    expect identity_source_change "list marker, same boot, a process now visible: ours, shut down" called "simctl shutdown $UDID"
    expect identity_source_change "exits zero" [ "$status" = 0 ]
    setup Booted boot-2        # a proc marker whose process cannot be read now
    printf '%s\nproc:Thu Oct 15 01:00:00 2026\n' "$UDID" > "$MARKER"
    gallery --shutdown; status=$?
    expect identity_source_change "unreadable source: exits non-zero" [ "$status" != 0 ]
    expect identity_source_change "unreadable source: no shutdown" not_called "simctl shutdown"
    expect identity_source_change "unreadable source: marker kept" marker_exists
    setup Booted
    export STUB_PGREP=1 STUB_LSTART="Thu Oct 15 02:00:00 2026"
    printf '%s\nproc:Thu Oct 15 01:00:00 2026\n' "$UDID" > "$MARKER"
    gallery --shutdown
    expect identity_source_change "proc marker, another start time: not ours" not_called "simctl shutdown"
    expect identity_source_change "proc marker, another start time: marker dropped" marker_absent
}

stale_marker() {   # the marker's boot is not the running one: nothing is shut down, marker dropped
    setup Booted boot-2
    printf '%s\nlist:boot-1\n' "$UDID" > "$MARKER"
    gallery --shutdown; local status=$?
    expect stale_marker "exits zero" [ "$status" = 0 ]
    expect stale_marker "no shutdown call" not_called "simctl shutdown"
    expect stale_marker "marker removed" marker_absent
}

borrowed() {   # a simulator booted by someone else (no marker) is borrowed
    setup Booted boot-2
    gallery --shutdown; local status=$?
    expect borrowed "exits zero" [ "$status" = 0 ]
    expect borrowed "no shutdown call" not_called "simctl shutdown"
}

borrowed_run() {   # a normal run on a simulator somebody else booted (no marker): used, never shut down
    setup Booted boot-2
    gallery --no-open
    expect borrowed_run "reached the build" called "xcodebuild build-for-testing"
    expect borrowed_run "no boot call" not_called "simctl boot"
    expect borrowed_run "no shutdown call" not_called "simctl shutdown"
    expect borrowed_run "no marker written" marker_absent
}

owned() {   # the same boot as the marker's: it is ours and goes down
    setup Booted boot-2
    printf '%s\nlist:boot-2\n' "$UDID" > "$MARKER"
    gallery --shutdown; local status=$?
    expect owned "exits zero" [ "$status" = 0 ]
    expect owned "shut down the UDID" called "simctl shutdown $UDID"
    expect owned "marker removed" marker_absent
}

no_create() {   # --shutdown never creates or boots a simulator
    setup missing
    gallery --shutdown; local status=$?
    expect no_create "exits zero" [ "$status" = 0 ]
    expect no_create "no create call" not_called "simctl create"
    expect no_create "no boot call" not_called "simctl boot"
}

keep_booted() {   # --keep-booted leaves the boot and its marker; --shutdown ends it
    setup Shutdown
    gallery --keep-booted --no-open; local status=$?
    expect keep_booted "exits zero" [ "$status" = 0 ]
    expect keep_booted "not shut down" not_called "simctl shutdown"
    expect keep_booted "marker kept" marker_exists
    gallery --shutdown; status=$?
    expect keep_booted "--shutdown exits zero" [ "$status" = 0 ]
    expect keep_booted "--shutdown shut it down" called "simctl shutdown $UDID"
    expect keep_booted "marker removed" marker_absent
}

owned_run() {   # a normal run on a shut-down simulator: boots it, runs, shuts it down
    setup Shutdown
    gallery --no-open; local status=$?
    expect owned_run "exits zero" [ "$status" = 0 ]
    expect owned_run "ran build and test in the gallery target" called "only-testing:xFractalGalleryTests"
    expect owned_run "one device, no parallel testing" called "parallel-testing-enabled NO"
    expect owned_run "shut down its own boot" called "simctl shutdown $UDID"
    expect owned_run "marker removed" marker_absent
    expect owned_run "the boundary line is printed" grep -qx "\[en\] gallery: boundaries isolation=0 network=0" "$T/out.log"
    expect owned_run "kept the Mac awake for its own lifetime" called "caffeinate -dims -w "
    expect owned_run "one caffeinate, not one per locked process" [ "$(grep -c "^caffeinate " "$STUB_LOG")" = 1 ]
}

given_udid() {   # SIMULATOR_UDID (fallback): the caller's simulator is used as it is, never created, booted or shut down
    setup Shutdown
    SIMULATOR_UDID="$OTHER" gallery --no-open; local status=$?
    expect given_udid "exits zero" [ "$status" = 0 ]
    expect given_udid "built on the caller's simulator" called "xcodebuild build-for-testing .*-destination id=$OTHER"
    expect given_udid "tested on the caller's simulator" called "xcodebuild test-without-building .*-destination id=$OTHER"
    expect given_udid "no simctl create" not_called "simctl create"
    expect given_udid "no simctl boot" not_called "simctl boot"
    expect given_udid "no simctl shutdown" not_called "simctl shutdown"
    expect given_udid "no marker written" marker_absent
}

# --- queries and other simulators ---

failed_list_shutdown() {
    setup Booted boot-2
    printf '%s\nlist:boot-2\n' "$UDID" > "$MARKER"
    STUB_FAIL=list gallery --shutdown; local status=$?
    expect failed_list_shutdown "exits non-zero" [ "$status" != 0 ]
    expect failed_list_shutdown "marker kept" marker_exists
    expect failed_list_shutdown "no shutdown call" not_called "simctl shutdown"
}

failed_list_run() {   # a failed `simctl list` is a failure, never "no simulator booted"
    setup Shutdown
    STUB_FAIL=list gallery --no-open; local status=$?
    expect failed_list_run "at start: exits non-zero" [ "$status" != 0 ]
    expect failed_list_run "at start: no create call" not_called "simctl create"
    expect failed_list_run "at start: no boot call" not_called "simctl boot"
    expect failed_list_run "at start: no build started" not_called xcodebuild
}

waits_for_other() {   # another simulator booted when the run starts: it waits, then boots once the other one is gone
    setup Shutdown
    python3 - "$STUB_STATE" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
data["devices"]["iOS 27.0"].append({"name": "Other", "udid": "99999999-0000-0000-0000-000000000000", "state": "Booted", "isAvailable": True})
json.dump(data, open(sys.argv[1], "w"))
PY
    STUB_OTHER_GONE_AFTER=3 gallery --no-open
    expect waits_for_other "waited" grep -q "another simulator is booted" "$T/out.log"
    expect waits_for_other "booted ours after the wait" called "simctl boot $UDID"
    expect waits_for_other "never touched the other" not_called "99999999"
}

appears_before_boot() {   # appeared after the first look, before our boot: fails, no boot
    setup Shutdown
    STUB_OTHER_AFTER=3 gallery --no-open; local status=$?
    expect appears_before_boot "exits non-zero" [ "$status" != 0 ]
    expect appears_before_boot "no boot call" not_called "simctl boot"
    expect appears_before_boot "never shut anything down" not_called "simctl shutdown"
    expect appears_before_boot "no build started" not_called xcodebuild
}

appears_before_build() {   # appeared while ours became ready: the build does not start; ours goes down
    setup Shutdown
    STUB_OTHER_ON_BOOTSTATUS=1 gallery --no-open; local status=$?
    expect appears_before_build "exits non-zero" [ "$status" != 0 ]
    expect appears_before_build "no build started" not_called xcodebuild
    expect appears_before_build "never touched the other" not_called "88888888"
    expect appears_before_build "its own boot is shut down" called "simctl shutdown $UDID"
}

appears_before_test() {   # appeared during the build: the test does not start
    setup Booted boot-2
    STUB_OTHER_DURING_BUILD=1 gallery --no-open; local status=$?
    expect appears_before_test "exits non-zero" [ "$status" != 0 ]
    expect appears_before_test "the build ran" called "xcodebuild build-for-testing"
    expect appears_before_test "the test did not start" not_called "xcodebuild test-without-building"
}

# --- failure paths: non-zero, own boot shut down, marker gone, logs kept, no stub child alive ---

failed_run_expects() {   # $1 = case, $2 = status
    expect "$1" "exits non-zero" [ "$2" != 0 ]
    expect "$1" "own boot shut down" called "simctl shutdown $UDID"
    expect "$1" "marker gone" marker_absent
    expect "$1" "the log directory is kept" bash -c 'ls -d "$0"/xfractal-gallery.* >/dev/null 2>&1' "$T"
}
build_fails() { setup Shutdown; STUB_BUILD_FAIL=1 gallery --no-open; failed_run_expects build_fails $?
    expect build_fails "no test started" not_called "xcodebuild test-without-building"; }
test_fails() { setup Shutdown; STUB_TEST_MODE=fail gallery --no-open; failed_run_expects test_fails $?; }
import_fails() { setup Shutdown; STUB_TEST_MODE=noimport gallery --no-open; failed_run_expects import_fails $?
    expect import_fails "said the manifest is missing" grep -q "manifest.json" "$T/out.log"; }
check_fails() { setup Shutdown; STUB_TEST_MODE=badcheck gallery --no-open; failed_run_expects check_fails $?
    expect check_fails "said CHECK FAILED" grep -q "CHECK FAILED" "$T/out.log"; }
interrupted_readiness() { setup Shutdown; STUB_FAIL=bootstatus gallery --no-open; failed_run_expects interrupted_readiness $?
    expect interrupted_readiness "no build started" not_called xcodebuild; }

# --- signals: sent to the wrapper while a stub child blocks ---

signalled() {   # $1 = signal, $2 = phase (bootstatus|build|test)
    local sig="$1" phase="$2" want block pidfile name
    name="signalled_$(echo "$1" | tr A-Z a-z)_$2${3:+_ignoring_term}"
    case "$sig" in INT) want=130 ;; TERM) want=143 ;; HUP) want=129 ;; esac
    setup Shutdown
    pidfile="$T/xcb.pid"
    case "$phase" in bootstatus) block=STUB_BOOTSTATUS_BLOCK; pidfile="$T/boot.pid" ;; build) block=STUB_BUILD_BLOCK ;; test) block=STUB_TEST_BLOCK ;; esac
    # A background job of a non-interactive shell starts with SIGINT ignored: exec through python with the default
    # disposition, as a terminal's Ctrl-C would find it.
    env "$block=1" ${3:+STUB_IGNORE_TERM=1} python3 -c 'import os, signal, sys; signal.signal(signal.SIGINT, signal.SIG_DFL); os.execv(sys.argv[1], sys.argv[1:])' \
        "$TREE/scripts/snapshot-gallery.sh" --no-open > "$T/out.log" 2>&1 &
    local pid=$! i
    for i in $(seq 1 100); do [ -s "$pidfile" ] && break; sleep 0.1; done
    kill -"$sig" "$pid"
    for i in $(seq 1 30); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
    expect "$name" "ended within 3 s of the signal (grace period 1 s)" bash -c '! kill -0 "$0" 2>/dev/null' "$pid"
    expect "$name" "the blocking child was killed and reaped" dead "$pidfile"
    kill -KILL "$pid" 2>/dev/null; [ -s "$pidfile" ] && kill -KILL "$(cat "$pidfile")" 2>/dev/null
    wait "$pid"; local status=$?
    expect "$name" "exits $want" [ "$status" = "$want" ]
    expect "$name" "the owned boot was shut down" called "simctl shutdown $UDID"
    expect "$name" "marker removed" marker_absent
}
# signalled_<signal>_<phase>: nine cases (each of INT, TERM, HUP during bootstatus, the build and the test)
signalled_int_bootstatus() { signalled INT bootstatus; }
signalled_int_build() { signalled INT build; }
signalled_int_test() { signalled INT test; }
signalled_term_bootstatus() { signalled TERM bootstatus; }
signalled_term_build() { signalled TERM build; }
signalled_term_test() { signalled TERM test; }
signalled_hup_bootstatus() { signalled HUP bootstatus; }
signalled_hup_build() { signalled HUP build; }
signalled_hup_test() { signalled HUP test; }
# A child that ignores TERM is killed after the grace period (XFRACTAL_SNAPSHOT_KILL_GRACE) and reaped, and the
# cleanup still reaches the simulator shutdown.
signalled_term_bootstatus_ignoring_term() { signalled TERM bootstatus ignore; }
signalled_term_build_ignoring_term() { signalled TERM build ignore; }
signalled_term_test_ignoring_term() { signalled TERM test ignore; }

lock_file_empty() { [ -f "$XFRACTAL_SNAPSHOT_LOCK" ] && [ ! -s "$XFRACTAL_SNAPSHOT_LOCK" ]; }

# The start time of a process as the holder note records it (`LC_ALL=C ps -o lstart=`, whitespace normalised).
lstart_of() { LC_ALL=C /bin/ps -o lstart= -p "$1" | tr -s ' \t' ' ' | sed 's/^ //; s/ $//'; }

# The lock is held and its file names a live holder whose start time matches: the run waits the given time, then exits
# 75 naming it.
lock_held() {
    setup Booted boot-2
    mkdir -p "$(dirname "$XFRACTAL_SNAPSHOT_LOCK")"
    /usr/bin/lockf -k "$XFRACTAL_SNAPSHOT_LOCK" sleep 5 &
    local holder=$!
    sleep 0.5
    local line="pid $holder · /somewhere/else · since $(lstart_of "$holder")"
    echo "$line" > "$XFRACTAL_SNAPSHOT_LOCK"
    XFRACTAL_SNAPSHOT_LOCK_WAIT=1 gallery --no-open; local status=$?
    kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
    expect lock_held "exits 75" [ "$status" = 75 ]
    expect lock_held "said it waits, for how long and for whom" grep -qx "snapshot-gallery: waiting for another gallery run (up to 1 s): $line" "$T/out.log"
    expect lock_held "said who still holds the lock" grep -qx "snapshot-gallery: another gallery run still holds the lock after 1 s: $line" "$T/out.log"
    expect lock_held "touched nothing" not_called xcodebuild
}

# The lock is held by something that recorded nothing (an older script, a bare lockf): a line left by a process that
# is gone is not the holder, nor is a live pid whose start time differs from the note's (a reused pid), nor an empty
# file.
lock_holder_stale() {
    local content gone
    true & gone=$!; wait "$gone"
    for content in "pid $gone · /a/finished/run · since 2026-01-02 03:04:05" "pid $$ · /a/finished/run · since Thu Jan  1 00:00:00 1970" \
        "pid $$ · /a/finished/run" "" "not a holder line"; do
        setup Booted boot-2
        mkdir -p "$(dirname "$XFRACTAL_SNAPSHOT_LOCK")"
        /usr/bin/lockf -k "$XFRACTAL_SNAPSHOT_LOCK" sleep 5 &
        local holder=$!
        sleep 0.5
        printf '%s' "${content:+$content
}" > "$XFRACTAL_SNAPSHOT_LOCK"
        XFRACTAL_SNAPSHOT_LOCK_WAIT=1 gallery --no-open; local status=$?
        kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
        expect lock_holder_stale "'${content%% ·*}': exits 75" [ "$status" = 75 ]
        expect lock_holder_stale "'${content%% ·*}': waits for an unknown holder" grep -qx "snapshot-gallery: waiting for another gallery run (up to 1 s): holder unknown" "$T/out.log"
        expect lock_holder_stale "'${content%% ·*}': the holder is unknown" grep -qx "snapshot-gallery: another gallery run still holds the lock after 1 s: holder unknown" "$T/out.log"
        expect lock_holder_stale "'${content%% ·*}': the stale line is not shown" bash -c '! grep -q "finished/run\|not a holder line" "$0"' "$T/out.log"
    done
}

# A caller that passes SIMULATOR_UDID holds a lease the script cannot give back: a held lock is exit 75 at once, never
# a wait.
lock_held_given_udid() {
    pool_setup
    /usr/bin/lockf -k "$XFRACTAL_SNAPSHOT_LOCK" sleep 10 &
    local holder=$! t0=$SECONDS
    sleep 0.5
    SIMULATOR_UDID="$OTHER" XFRACTAL_SNAPSHOT_LOCK_WAIT=30 gallery --no-open; local status=$?
    local took=$((SECONDS - t0))
    kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
    expect lock_held_given_udid "exits 75" [ "$status" = 75 ]
    expect lock_held_given_udid "at once, not after the 30 s wait" [ "$took" -lt 5 ]
    expect lock_held_given_udid "says why it does not wait" grep -q "^snapshot-gallery: another gallery run holds the lock; SIMULATOR_UDID given, so not waiting: holder unknown" "$T/out.log"
    expect lock_held_given_udid "no wait announced" bash -c '! grep -q "waiting for another gallery run" "$0"' "$T/out.log"
    expect lock_held_given_udid "touched nothing" not_called xcodebuild
}

# 75 means the gallery lock and nothing else: a later step that gives up with 75 (here the boot) ends the run with 1.
other_75_is_1() {
    setup Shutdown
    STUB_BOOT_STATUS=75 gallery --no-open; local status=$?
    expect other_75_is_1 "exits 1, not 75" [ "$status" = 1 ]
    pool_setup
    STUB_BUILDLOCK_STATUS=75 gallery --no-open; status=$?
    expect other_75_is_1 "a build slot that gives up: exits 1" [ "$status" = 1 ]
    expect other_75_is_1 "a build slot that gives up: released the lease" called "simpool release $POOL_UDID"
}

# A run that renders holds the lock: a second run names its process and checkout, and the first one, ended by TERM,
# still cleans up and clears its line.
lock_names_running_run() {
    pool_setup
    STUB_TEST_BLOCK=1 "$TREE/scripts/snapshot-gallery.sh" --no-open > "$T/first.log" 2>&1 &
    local first=$! i
    for i in $(seq 1 100); do [ -s "$T/xcb.pid" ] && break; sleep 0.1; done
    local recorded; recorded="$(sed -n 's/^pid \([0-9]*\) .*/\1/p' "$XFRACTAL_SNAPSHOT_LOCK")"
    expect lock_names_running_run "the lock file names a live process" bash -c '[ -n "$0" ] && kill -0 "$0"' "$recorded"
    XFRACTAL_SNAPSHOT_LOCK_WAIT=1 gallery --no-open; local status=$?
    expect lock_names_running_run "the second run exits 75" [ "$status" = 75 ]
    expect lock_names_running_run "it names the first run's process, checkout and start" \
        grep -qx "snapshot-gallery: another gallery run still holds the lock after 1 s: pid $recorded · $TREE · since $(lstart_of "$recorded")" "$T/out.log"
    expect lock_names_running_run "the second run leased nothing" [ "$(grep -c "^simpool acquire" "$STUB_LOG")" = 1 ]
    kill -TERM "$first"; wait "$first"; status=$?
    expect lock_names_running_run "the first run exits 143" [ "$status" = 143 ]
    expect lock_names_running_run "the first run released its lease" called "simpool release $POOL_UDID"
    expect lock_names_running_run "the first run cleared its line" lock_file_empty
}

lock_free() { /usr/bin/lockf -k -s -t 0 "$XFRACTAL_SNAPSHOT_LOCK" true; }

# A signal to the whole process group (a closed terminal's HUP, a session stopped with TERM): the lock stays held until
# the run's cleanup (a slow lease release) is over. (A bare lockf in the group died with the signal and let go while the
# cleanup still ran.)
lock_kept_through_cleanup() {   # $1 = signal (HUP: a closed terminal, the default; INT: Ctrl-C)
    local sig="${1:-HUP}" want name="lock_kept_through_cleanup${1:+_$(echo "$1" | tr A-Z a-z)}"
    case "$sig" in INT) want=130 ;; TERM) want=143 ;; HUP) want=129 ;; esac
    pool_setup
    STUB_TEST_BLOCK=1 STUB_RELEASE_SLOW=1 python3 -c 'import os, signal, sys; os.setpgid(0, 0); signal.signal(signal.SIGINT, signal.SIG_DFL); os.execv(sys.argv[1], sys.argv[1:])' \
        "$TREE/scripts/snapshot-gallery.sh" --no-open > "$T/out.log" 2>&1 &
    local pid=$! i
    for i in $(seq 1 100); do [ -s "$T/xcb.pid" ] && break; sleep 0.1; done
    kill -"$sig" -- "-$pid"
    for i in $(seq 1 50); do [ -e "$T/releasing" ] && break; sleep 0.1; done
    expect "$name" "the cleanup started" [ -e "$T/releasing" ]
    expect "$name" "the lock is held during the cleanup" bash -c '! /usr/bin/lockf -k -s -t 0 "$0" true' "$XFRACTAL_SNAPSHOT_LOCK"
    wait "$pid"; local status=$?
    expect "$name" "exits $want" [ "$status" = "$want" ]
    expect "$name" "released the lease" called "simpool release $POOL_UDID"
    expect "$name" "the lock is free once the run is over" lock_free
    expect "$name" "the line is cleared" lock_file_empty
}

lock_kept_through_cleanup_int() { lock_kept_through_cleanup INT; }

# A signal while the run waits for the lock: it ends at once with the signal's status, nothing leased or built.
lock_wait_signalled() {
    pool_setup
    /usr/bin/lockf -k "$XFRACTAL_SNAPSHOT_LOCK" sleep 10 &
    local holder=$! i
    sleep 0.5
    XFRACTAL_SNAPSHOT_LOCK_WAIT=8 "$TREE/scripts/snapshot-gallery.sh" --no-open > "$T/out.log" 2>&1 &
    local pid=$!
    for i in $(seq 1 50); do grep -q "waiting for another gallery run" "$T/out.log" && break; sleep 0.1; done
    kill -TERM "$pid"
    for i in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
    expect lock_wait_signalled "ended within 2 s" bash -c '! kill -0 "$0" 2>/dev/null' "$pid"
    kill -KILL "$pid" 2>/dev/null; wait "$pid"; local status=$?
    kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
    expect lock_wait_signalled "exits 143" [ "$status" = 143 ]
    expect lock_wait_signalled "leased nothing" not_called "simpool acquire"
    expect lock_wait_signalled "built nothing" not_called xcodebuild
}

# Once the cleanup has started it ignores every INT, TERM and HUP, a late one and one sent to the whole process group
# included: the lease is given back (or the simulator shut down) whatever comes, and the first signal decides the status.
GROUPED='import os, signal, sys; os.setpgid(0, 0); signal.signal(signal.SIGINT, signal.SIG_DFL); os.execv(sys.argv[1], sys.argv[1:])'
script_pid() { sed -n 's/^pid \([0-9]*\) .*/\1/p' "$XFRACTAL_SNAPSHOT_LOCK"; }
wait_for() {   # $1 = a file with something in it (a pid), $2 = tenths of a second (100)
    local i; for i in $(seq 1 "${2:-100}"); do [ -s "$1" ] && return 0; sleep 0.1; done; return 1
}
wait_gate() {   # $1 = a file a stub touched (empty), $2 = tenths of a second (100)
    local i; for i in $(seq 1 "${2:-100}"); do [ -e "$1" ] && return 0; sleep 0.1; done; return 1
}
# A recorded pid is killed only while it is still the process first seen: its start time is kept beside the pid file.
note_start() { [ -s "$1" ] && lstart_of "$(cat "$1")" > "$1.lstart" 2>/dev/null; return 0; }
kill_if_same() {   # $1 = a pid file
    local pid; [ -s "$1" ] && [ -s "$1.lstart" ] || return 0
    pid="$(cat "$1")"
    [ "$(lstart_of "$pid" 2>/dev/null)" = "$(cat "$1.lstart")" ] && kill -KILL "$pid" 2>/dev/null
    return 0
}
lock_is_held() { ! /usr/bin/lockf -k -s -t 0 "$XFRACTAL_SNAPSHOT_LOCK" true; }
sim_is_booted() { grep -q '"state": "Booted"' "$STUB_STATE"; }
grep_not() { ! grep -q "$1" "$2"; }

cleanup_late_signals() {   # $1 = case, $2 = pool|fallback, $3 = the first signal (to the holder)
    local name="$1" kind="$2" sig="$3" want busy go gate
    case "$sig" in INT) want=130 ;; TERM) want=143 ;; HUP) want=129 ;; esac
    if [ "$kind" = pool ]; then pool_setup; gate=STUB_RELEASE_GATE; busy=releasing; go=release.go
    else setup Shutdown; gate=STUB_SHUTDOWN_GATE; busy=shutting-down; go=shutdown.go; fi
    env STUB_TEST_BLOCK=1 "$gate=1" python3 -c "$GROUPED" "$TREE/scripts/snapshot-gallery.sh" --no-open > "$T/out.log" 2>&1 &
    local pid=$!
    wait_for "$T/xcb.pid"
    local script; script="$(script_pid)"
    kill -"$sig" "$pid"
    wait_gate "$T/$busy" 50
    sleep 2.5   # past the two seconds the old cleanup ignored a repeat for
    kill -HUP -- "-$pid" 2>/dev/null; kill -TERM "$script" 2>/dev/null
    sleep 0.5
    expect "$name" "the run is still going" kill -0 "$pid"
    expect "$name" "no 'cleanup stopped'" grep_not "cleanup stopped" "$T/out.log"
    expect "$name" "the lock is held" lock_is_held
    if [ "$kind" = pool ]; then expect "$name" "the release was not cut" bash -c '[ ! -e "$0/released" ]' "$T"
    else expect "$name" "the simulator is still booted" sim_is_booted; fi
    touch "$T/$go"
    wait "$pid"; local status=$?
    expect "$name" "exits $want" [ "$status" = "$want" ]
    if [ "$kind" = pool ]; then expect "$name" "the lease was given back" bash -c '[ -e "$0/released" ]' "$T"
    else expect "$name" "the simulator was shut down" bash -c '! grep -q "\"state\": \"Booted\"" "$0"' "$STUB_STATE"
         expect "$name" "marker removed" marker_absent; fi
    expect "$name" "the lock is free" lock_free
    expect "$name" "the line is cleared" lock_file_empty
}
cleanup_ignores_later_signals() { cleanup_late_signals cleanup_ignores_later_signals pool TERM; }
cleanup_ignores_later_signals_fallback() { cleanup_late_signals cleanup_ignores_later_signals_fallback fallback INT; }

# A cleanup step that hangs is killed at its limit, with what it started, and the run ends.
cleanup_hang() {   # $1 = case, $2 = pool|fallback, $3 = "" (no signal) or TERM (to the script alone)
    local name="$1" kind="$2" sig="$3" pidfile child
    if [ "$kind" = pool ]; then pool_setup; export STUB_RELEASE_HANG=1; pidfile="$T/release.pid"; child="$T/release-child.pid"
    else setup Shutdown; export STUB_SHUTDOWN_HANG=1; pidfile="$T/shutdown.pid"; child="$T/shutdown-child.pid"; fi
    export XFRACTAL_SNAPSHOT_CLEANUP_LIMIT=1
    [ -z "$sig" ] || export STUB_TEST_BLOCK=1
    "$TREE/scripts/snapshot-gallery.sh" --no-open > "$T/out.log" 2>&1 &
    local pid=$! i
    if [ -n "$sig" ]; then wait_for "$T/xcb.pid"; kill -TERM "$(script_pid)"; fi
    wait_for "$pidfile" 300; wait_for "$child" 20
    note_start "$pidfile"; note_start "$child"
    echo "$pid" > "$T/run.pid"; note_start "$T/run.pid"
    for i in $(seq 1 60); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done   # 6 s from the hang
    expect "$name" "the run ended within 6 s" bash -c '! kill -0 "$0" 2>/dev/null' "$pid"
    for i in $(seq 1 20); do kill -0 "$(cat "$child" 2>/dev/null || echo 0)" 2>/dev/null || break; sleep 0.1; done
    expect "$name" "the hung step was killed" dead "$pidfile"
    expect "$name" "and what it started" dead "$child"
    kill_if_same "$T/run.pid"; kill_if_same "$pidfile"; kill_if_same "$child"
    wait "$pid"; local status=$?
    unset STUB_RELEASE_HANG STUB_SHUTDOWN_HANG STUB_TEST_BLOCK
    if [ -z "$sig" ]; then expect "$name" "exits 1" [ "$status" = 1 ]; else expect "$name" "exits 143 (the signal decides)" [ "$status" = 143 ]; fi
    if [ "$kind" = pool ]; then expect "$name" "said it was not given back" grep -q "was not given back within 1 s" "$T/out.log"
    else expect "$name" "said the shutdown did not finish" grep -q "did not finish within 1 s" "$T/out.log"
         expect "$name" "marker kept" marker_exists; fi
    expect "$name" "the lock is free" lock_free
}
cleanup_release_hangs() { cleanup_hang cleanup_release_hangs pool ""; }
cleanup_release_hangs_after_term() { cleanup_hang cleanup_release_hangs_after_term pool TERM; }
cleanup_shutdown_hangs() { cleanup_hang cleanup_shutdown_hangs fallback ""; }

cleanup_limit_refused() {
    local v
    for v in bad 0 inf 1.5 -1; do
        pool_setup
        XFRACTAL_SNAPSHOT_CLEANUP_LIMIT="$v" gallery --no-open; local status=$?
        expect cleanup_limit_refused "'$v': exits 2" [ "$status" = 2 ]
        expect cleanup_limit_refused "'$v': says what it wants" grep -q "XFRACTAL_SNAPSHOT_CLEANUP_LIMIT is a whole number of seconds, 1 or more" "$T/out.log"
        expect cleanup_limit_refused "'$v': nothing leased" not_called "simpool acquire"
        expect cleanup_limit_refused "'$v': nothing built" not_called xcodebuild
    done
    pool_setup
    XFRACTAL_SNAPSHOT_CLEANUP_LIMIT="$(printf '9%.0s' $(seq 1 309))" gallery --no-open; local status=$?
    expect cleanup_limit_refused "309 nines: exits 2" [ "$status" = 2 ]
}

# The script killed outright (KILL, no cleanup): the holder lets go within a second, though the stub test it started is
# still running (it never inherited the lock).
lock_freed_on_kill() {
    pool_setup
    STUB_TEST_BLOCK=1 "$TREE/scripts/snapshot-gallery.sh" --no-open > "$T/out.log" 2>&1 &
    local pid=$! i
    for i in $(seq 1 100); do [ -s "$T/xcb.pid" ] && break; sleep 0.1; done
    local script; script="$(sed -n 's/^pid \([0-9]*\) .*/\1/p' "$XFRACTAL_SNAPSHOT_LOCK")"
    expect lock_freed_on_kill "the script runs under the holder" bash -c '[ -n "$0" ] && [ "$0" != "$1" ]' "$script" "$pid"
    kill -KILL "$script"
    for i in $(seq 1 10); do lock_free && break; sleep 0.1; done
    expect lock_freed_on_kill "the lock is free within a second" lock_free
    expect lock_freed_on_kill "while the orphaned test still runs" bash -c 'kill -0 "$(cat "$0")"' "$T/xcb.pid"
    wait "$pid"; local status=$?
    expect lock_freed_on_kill "the holder exits 137" [ "$status" = 137 ]
    expect lock_freed_on_kill "the line is cleared" lock_file_empty
    kill -KILL "$(cat "$T/xcb.pid")" 2>/dev/null
}

# The holder's line is there while a run holds the lock (the stubs copy it mid-run) and gone when the run ends,
# however it ends.
lock_was_named() { grep -Eq "^pid [0-9]+ · $TREE · since " "$T/lock.seen"; }
lock_holder_cleared() {
    pool_setup; gallery --no-open
    expect lock_holder_cleared "a run that succeeds: named while it ran" lock_was_named
    expect lock_holder_cleared "a run that succeeds: cleared" lock_file_empty
    pool_setup; STUB_BUILD_FAIL=1 gallery --no-open
    expect lock_holder_cleared "a failed build: named while it ran" lock_was_named
    expect lock_holder_cleared "a failed build: cleared" lock_file_empty
    setup Booted boot-1; gallery --shutdown
    expect lock_holder_cleared "--shutdown: cleared" lock_file_empty
    setup Shutdown; STUB_NO_IDENT=1 gallery --no-open
    expect lock_holder_cleared "a failure before the build (fallback): named while it ran" lock_was_named
    expect lock_holder_cleared "a failure before the build (fallback): cleared" lock_file_empty
}

failed_shutdown() {   # a failed shutdown keeps the marker and fails; the next --shutdown finishes the job
    setup Booted boot-2
    printf '%s\nlist:boot-2\n' "$UDID" > "$MARKER"
    STUB_FAIL=shutdown gallery --shutdown; local status=$?
    expect failed_shutdown "exits non-zero" [ "$status" != 0 ]
    expect failed_shutdown "marker kept" marker_exists
    gallery --shutdown; status=$?
    expect failed_shutdown "second --shutdown exits zero" [ "$status" = 0 ]
    expect failed_shutdown "second --shutdown removed the marker" marker_absent
}

failed_final_shutdown() {   # a run that reaches CHECK OK, then fails to shut down: non-zero, marker kept
    setup Shutdown
    STUB_FAIL=shutdown gallery --no-open; local status=$?
    expect failed_final_shutdown "reached CHECK OK" grep -q "CHECK OK" "$T/out.log"
    expect failed_final_shutdown "exits non-zero" [ "$status" != 0 ]
    expect failed_final_shutdown "marker kept" marker_exists
    expect failed_final_shutdown "says how to finish" grep -q -- "--shutdown" "$T/out.log"
}

# --- the pool: a lease from simpool, builds under buildlock, never a simulator of its own ---

no_simctl_lifecycle() {   # $1 = case
    expect "$1" "no simctl boot" not_called "simctl boot"
    expect "$1" "no simctl shutdown" not_called "simctl shutdown"
    expect "$1" "no simctl create" not_called "simctl create"
    expect "$1" "no simctl erase" not_called "simctl erase"
    expect "$1" "no marker written" marker_absent
}

pool_run() {
    pool_setup
    gallery --no-open; local status=$?
    expect pool_run "exits zero" [ "$status" = 0 ]
    expect pool_run "reached CHECK OK" grep -q "CHECK OK" "$T/out.log"
    expect pool_run "a one-device run ends with that device's pass (the partial line)" grep -q "^CHECK OK \[en\] (partial): .* on iphone" "$T/out.log"
    expect pool_run "no full check" bash -c '! grep -q "^CHECK OK \[en\]: " "$0"' "$T/out.log"
    expect pool_run "the gallery is previews/iphone/en" [ -f "$T/previews/iphone/en/manifest.json" ]
    expect pool_run "leased an iphone for its own process" called "simpool acquire --spec iphone --pid "
    expect pool_run "built under buildlock on the DerivedData folder" called "buildlock --folder $T/dd --log .*build.log -- xcodebuild build-for-testing"
    expect pool_run "tested under buildlock without a build slot" called "buildlock --folder $T/dd --log .*test-en.log --no-slot -- xcodebuild test-without-building"
    expect pool_run "on the leased simulator" called "xcodebuild test-without-building .*-destination id=$POOL_UDID"
    expect pool_run "no parallel testing" called "test-without-building .*-parallel-testing-enabled NO"
    expect pool_run "released the lease" called "simpool release $POOL_UDID --app ch.arizonasoftware.xfractal"
    expect pool_run "released after the test" bash -c 'grep -n "test-without-building\|simpool release" "$0" | tail -1 | grep -q "simpool release"' "$STUB_LOG"
    expect pool_run "kept the Mac awake for its own lifetime" called "caffeinate -dims -w "
    expect pool_run "printed the boundary line" grep -qx "\[en\] gallery: boundaries isolation=0 network=0" "$T/out.log"
    expect pool_run "no fixed network line" bash -c '! grep -q "^network: none" "$0"' "$T/out.log"
    no_simctl_lifecycle pool_run
}

pool_opens_the_en_page() {   # without --no-open the page that opens is the one page, previews/index.html, whatever the device
    pool_setup
    gallery; local status=$?
    expect pool_opens_the_en_page "exits zero" [ "$status" = 0 ]
    expect pool_opens_the_en_page "the only page is previews/index.html" bash -c '[ "$(find "$0" -name index.html | wc -l | tr -d " ")" = 1 ] && [ -f "$0/index.html" ]' "$T/previews"
    expect pool_opens_the_en_page "opened previews/index.html" called "open .*previews/index.html"
    pool_setup
    gallery --device ipad; status=$?
    expect pool_opens_the_en_page "ipad: opened previews/index.html" called "open .*previews/index.html"
    expect pool_opens_the_en_page "ipad: no page in its folder" [ ! -e "$T/previews/ipad/en/index.html" ]
}

pool_given_udid() {   # SIMULATOR_UDID with the pool: the caller's simulator, no lease taken, nothing released
    pool_setup
    SIMULATOR_UDID="$OTHER" gallery --no-open; local status=$?
    expect pool_given_udid "exits zero" [ "$status" = 0 ]
    expect pool_given_udid "reached CHECK OK" grep -q "CHECK OK" "$T/out.log"
    expect pool_given_udid "no lease" not_called "simpool acquire"
    expect pool_given_udid "nothing released" not_called "simpool release"
    expect pool_given_udid "tested on the caller's simulator" called "xcodebuild test-without-building .*-destination id=$OTHER"
    expect pool_given_udid "still under buildlock" called "buildlock --folder $T/dd --log .*test-en.log --no-slot -- xcodebuild test-without-building"
    no_simctl_lifecycle pool_given_udid
}

# An --only run ends with the partial check of its own scenarios: it passes in a fresh worktree with no earlier gallery.
pool_only_fresh() {
    pool_setup
    gallery --only board,julia --no-open; local status=$?
    expect pool_only_fresh "exits zero" [ "$status" = 0 ]
    expect pool_only_fresh "ended with the partial check of its two cards" grep -q "^CHECK OK \[en\] (partial): 2 cards" "$T/out.log"
    expect pool_only_fresh "no full check" bash -c '! grep -q "^CHECK OK \[en\]: " "$0"' "$T/out.log"
    expect pool_only_fresh "released the lease" called "simpool release $POOL_UDID"
}

# An --only run beside an earlier gallery that lacks another scenario: the full check would fail it, the partial one not.
pool_only_beside_a_gallery() {
    pool_setup
    mkdir -p "$T/previews/iphone/en"
    echo '[{"name":"Other","group":"G","slug":"other","size":{"w":4,"h":4},"points":[4,4],"scale":2,"kinds":[]}]' > "$T/previews/iphone/en/manifest.json"
    gallery --only board --no-open; local status=$?
    expect pool_only_beside_a_gallery "exits zero" [ "$status" = 0 ]
    expect pool_only_beside_a_gallery "judged its one card" grep -q "^CHECK OK \[en\] (partial): 1 cards on iphone" "$T/out.log"
    # The same earlier gallery in the old flat folder: the run migrates it first and still passes.
    pool_setup
    mkdir -p "$T/previews/en"
    echo '[{"name":"Other","group":"G","slug":"other","size":{"w":4,"h":4},"points":[4,4],"scale":2,"kinds":[]}]' > "$T/previews/en/manifest.json"
    gallery --only board --no-open; status=$?
    expect pool_only_beside_a_gallery "flat gallery: exits zero" [ "$status" = 0 ]
    expect pool_only_beside_a_gallery "flat gallery: migrated" grep -q "^migrated the flat gallery: 1 file(s) moved" "$T/out.log"
    expect pool_only_beside_a_gallery "flat gallery: the flat folder is gone" [ ! -e "$T/previews/en" ]
    expect pool_only_beside_a_gallery "flat gallery: judged its one card" grep -q "^CHECK OK \[en\] (partial): 1 cards on iphone" "$T/out.log"
}

pool_only_check_fails() {   # the partial check is a gate: a pattern whose card the run did not render fails it
    pool_setup
    STUB_TEST_MODE=nomatch gallery --only board --no-open; local status=$?
    expect pool_only_check_fails "exits 1" [ "$status" = 1 ]
    expect pool_only_check_fails "said CHECK FAILED (partial)" grep -q "CHECK FAILED \[en\] (partial)" "$T/out.log"
    expect pool_only_check_fails "released the lease" called "simpool release $POOL_UDID"
}

pool_only_artwork() {   # the artwork alone renders no card: nothing to check, not a failure
    pool_setup
    gallery --only artwork --no-open; local status=$?
    expect pool_only_artwork "exits zero" [ "$status" = 0 ]
    expect pool_only_artwork "said there is no card to check" grep -q "the artwork alone: no card to check" "$T/out.log"
    expect pool_only_artwork "no check line" bash -c '! grep -q "^CHECK " "$0"' "$T/out.log"
}

pool_only_no_term() {   # a pattern with no term renders every scenario: a full run of the device, ending with its pass
    pool_setup
    gallery --only " , " --no-open; local status=$?
    expect pool_only_no_term "exits zero" [ "$status" = 0 ]
    expect pool_only_no_term "ended with the device's pass" grep -q "^CHECK OK \[en\] (partial): .* on iphone" "$T/out.log"
    expect pool_only_no_term "no full check" bash -c '! grep -q "^CHECK OK \[en\]: " "$0"' "$T/out.log"
}

pool_only_art_work() {   # only the exact term "artwork" skips the check: "art work" names no scenario and fails
    pool_setup
    STUB_TEST_MODE=nomatch gallery --only "art work" --no-open; local status=$?
    expect pool_only_art_work "exits 1" [ "$status" = 1 ]
    expect pool_only_art_work "said CHECK FAILED (partial)" grep -q "CHECK FAILED \[en\] (partial)" "$T/out.log"
}

pool_ipad_only() {   # --device ipad --only: the partial check reads the iPad's gallery
    pool_setup
    gallery --device ipad --only board --no-open; local status=$?
    expect pool_ipad_only "exits zero" [ "$status" = 0 ]
    expect pool_ipad_only "partial check of its card" grep -q "^CHECK OK \[en\] (partial): 1 cards on ipad" "$T/out.log"
    expect pool_ipad_only "gallery in previews/ipad/en" [ -f "$T/previews/ipad/en/manifest.json" ]
    expect pool_ipad_only "PREVIEW_GALLERY_OUT is not rewritten" [ ! -e "$T/previews/ipad/ipad" ]
}

pool_ipad() {   # --device ipad: an iPad from the pool, its gallery in previews/ipad/, the iPhone gallery untouched
    pool_setup
    gallery --device ipad --no-open; local status=$?
    expect pool_ipad "exits zero" [ "$status" = 0 ]
    expect pool_ipad "leased an ipad" called "simpool acquire --spec ipad --pid "
    expect pool_ipad "never an iphone" not_called "simpool acquire --spec iphone"
    expect pool_ipad "gallery in previews/ipad/en" [ -f "$T/previews/ipad/en/manifest.json" ]
    expect pool_ipad "PREVIEW_GALLERY_OUT is not rewritten" [ ! -e "$T/previews/ipad/ipad" ]
    expect pool_ipad "no page below the top" [ ! -f "$T/previews/ipad/en/index.html" ]
    expect pool_ipad "ended with the iPad's pass" grep -q "^CHECK OK \[en\] (partial): .* on ipad" "$T/out.log"
    expect pool_ipad "no iPhone gallery written" [ ! -e "$T/previews/iphone" ]
    expect pool_ipad "released the lease" called "simpool release $POOL_UDID"
    no_simctl_lifecycle pool_ipad
}

pool_duo() {   # --device duo: an iPhone Duo from the pool, its gallery in previews/duo/, the device named to the test
    pool_setup
    gallery --device duo --no-open; local status=$?
    expect pool_duo "exits zero" [ "$status" = 0 ]
    expect pool_duo "leased a duo" called "simpool acquire --spec duo --pid "
    expect pool_duo "never an iphone" not_called "simpool acquire --spec iphone"
    expect pool_duo "gallery in previews/duo/en" [ -f "$T/previews/duo/en/manifest.json" ]
    expect pool_duo "PREVIEW_GALLERY_OUT is not rewritten" [ ! -e "$T/previews/duo/duo" ]
    expect pool_duo "no page below the top" [ ! -f "$T/previews/duo/en/index.html" ]
    expect pool_duo "no iPhone gallery written" [ ! -e "$T/previews/iphone" ]
    expect pool_duo "the device reaches the test" bash -c 'grep -q "TEST_RUNNER_XFRACTAL_SNAPSHOT_DEVICE=duo" "$0"' "$STUB_LOG"
    expect pool_duo "released the lease" called "simpool release $POOL_UDID"
    no_simctl_lifecycle pool_duo
}

pool_unknown_device() {
    pool_setup
    gallery --device watch --no-open; local status=$?
    expect pool_unknown_device "exits 2" [ "$status" = 2 ]
    expect pool_unknown_device "no lease" not_called "simpool acquire"
}

pool_french() {   # --lang fr: the test runs in French (region FR), its gallery in previews/fr/, English untouched
    pool_setup
    gallery --only board --lang fr --no-open; local status=$?
    expect pool_french "exits zero" [ "$status" = 0 ]
    expect pool_french "tested in French" called "-testLanguage fr -testRegion FR"
    expect pool_french "gallery in previews/iphone/fr" [ -f "$T/previews/iphone/fr/manifest.json" ]
    expect pool_french "no English gallery written" [ ! -e "$T/previews/iphone/en" ]
}

pool_regions() {   # --lang ja,pt-BR,he,ar: Japan's region is JP, Israel's IL, Saudi Arabia's SA, a locale's region is its own (pt-BR -> BR)
    pool_setup
    gallery --only board --lang ja,pt-BR,he,ar --no-open; local status=$?
    expect pool_regions "exits zero" [ "$status" = 0 ]
    expect pool_regions "tested in Japanese" called "-testLanguage ja -testRegion JP"
    expect pool_regions "tested in Brazilian Portuguese" called "-testLanguage pt-BR -testRegion BR"
    expect pool_regions "tested in Hebrew" called "-testLanguage he -testRegion IL"
    expect pool_regions "tested in Arabic" called "-testLanguage ar -testRegion SA"
    expect pool_regions "gallery in previews/iphone/pt-BR" [ -f "$T/previews/iphone/pt-BR/manifest.json" ]
}

pool_unknown_language() {
    pool_setup
    gallery --lang ko --no-open; local status=$?
    expect pool_unknown_language "exits 2" [ "$status" = 2 ]
    expect pool_unknown_language "no lease" not_called "simpool acquire"
}

pool_language_needs_only() {   # a language other than English renders the store captures or a review set: never without --only
    pool_setup
    gallery --lang fr --no-open; local status=$?
    expect pool_language_needs_only "fr without --only exits 2" [ "$status" = 2 ]
    expect pool_language_needs_only "says --only is needed" grep -q -- "--only" "$T/out.log"
    expect pool_language_needs_only "no lease" not_called "simpool acquire"
    expect pool_language_needs_only "no build" not_called xcodebuild
    pool_setup
    gallery --lang en,de --no-open; status=$?
    expect pool_language_needs_only "en,de without --only exits 2" [ "$status" = 2 ]
    expect pool_language_needs_only "no lease for en,de" not_called "simpool acquire"
    pool_setup
    gallery --lang en --no-open; status=$?
    expect pool_language_needs_only "en alone without --only runs" [ "$status" = 0 ]
}

pool_keep_booted() {   # --keep-booted changes nothing with the pool: released, nothing shut down
    pool_setup
    gallery --keep-booted --no-open; local status=$?
    expect pool_keep_booted "exits zero" [ "$status" = 0 ]
    expect pool_keep_booted "released the lease" called "simpool release $POOL_UDID"
    no_simctl_lifecycle pool_keep_booted
}

pool_stale_marker() {   # a marker left by a fallback run is never acted on with the pool, not even by --shutdown
    pool_setup
    printf '%s\nlist:boot-2\n' "$UDID" > "$MARKER"
    gallery --no-open; local status=$?
    expect pool_stale_marker "exits zero" [ "$status" = 0 ]
    gallery --shutdown; status=$?
    expect pool_stale_marker "--shutdown exits zero" [ "$status" = 0 ]
    expect pool_stale_marker "no simctl call at all" not_called "simctl"
}

pool_acquire_fails() {   # no simulator within simpool's wait: fails, nothing built, nothing released
    pool_setup
    STUB_ACQUIRE_FAIL=1 gallery --no-open; local status=$?
    expect pool_acquire_fails "exits 1 (not the lock wait's 75)" [ "$status" = 1 ]
    expect pool_acquire_fails "says so" grep -q "no iphone simulator from the pool" "$T/out.log"
    expect pool_acquire_fails "no build started" not_called xcodebuild
    expect pool_acquire_fails "nothing to release" not_called "simpool release"
    no_simctl_lifecycle pool_acquire_fails
}

pool_failed_expects() {   # $1 = case, $2 = status
    expect "$1" "exits non-zero" [ "$2" != 0 ]
    expect "$1" "released the lease" called "simpool release $POOL_UDID"
    expect "$1" "the log directory is kept" bash -c 'ls -d "$0"/xfractal-gallery.* >/dev/null 2>&1' "$T"
    no_simctl_lifecycle "$1"
}
pool_build_fails() { pool_setup; STUB_BUILD_FAIL=1 gallery --no-open; pool_failed_expects pool_build_fails $?
    expect pool_build_fails "no test started" not_called "xcodebuild test-without-building"; }
pool_test_fails() { pool_setup; STUB_TEST_MODE=fail gallery --no-open; pool_failed_expects pool_test_fails $?; }
pool_check_fails() { pool_setup; STUB_TEST_MODE=badcheck gallery --no-open; pool_failed_expects pool_check_fails $?
    expect pool_check_fails "said CHECK FAILED" grep -q "CHECK FAILED" "$T/out.log"; }

# --- the boundary line: required, with every counter at zero, before anything is imported ---

boundary_refused() {   # $1 = case, $2 = the line the test printed ("" = none), $3 = what the message shows
    local name="$1" status
    pool_setup
    STUB_BOUNDARY="$2" gallery --no-open; status=$?
    expect "$name" "exits 1" [ "$status" = 1 ]
    expect "$name" "names the line" grep -q "the boundary line 'gallery: boundaries isolation=0 network=0' is missing or a counter is not zero \[en\]: $3 (log: " "$T/out.log"
    expect "$name" "nothing imported" bash -c '! grep -q "^imported " "$0"' "$T/out.log"
    expect "$name" "no CHECK OK" bash -c '! grep -q "CHECK OK" "$0"' "$T/out.log"
    expect "$name" "no gallery written" [ ! -e "$T/previews/iphone/en/manifest.json" ]
    expect "$name" "lease released once" [ "$(grep -c "^simpool release $POOL_UDID" "$STUB_LOG")" = 1 ]
}
boundary_missing() { boundary_refused boundary_missing "" "no line"; }
boundary_network() { boundary_refused boundary_network "gallery: boundaries isolation=0 network=2" "gallery: boundaries isolation=0 network=2"; }
boundary_isolation() { boundary_refused boundary_isolation "gallery: boundaries isolation=1 network=0" "gallery: boundaries isolation=1 network=0"; }
boundary_malformed() { boundary_refused boundary_malformed "gallery: boundaries network=0" "gallery: boundaries network=0"; }
boundary_trailing() { boundary_refused boundary_trailing "gallery: boundaries isolation=0 network=0 extra=1" "gallery: boundaries isolation=0 network=0 extra=1"; }

# The line must appear exactly once in each run's log: two lines, even two zero ones, fail the run before import.
boundary_twice() {
    local status
    pool_setup
    STUB_BOUNDARY="gallery: boundaries isolation=0 network=0
gallery: boundaries isolation=0 network=0" gallery --no-open; status=$?
    expect boundary_twice "exits 1" [ "$status" = 1 ]
    expect boundary_twice "says the line is not there once" grep -q "the boundary line appears 2 times in the log, not once \[en\] (log: " "$T/out.log"
    expect boundary_twice "nothing imported" bash -c '! grep -q "^imported " "$0"' "$T/out.log"
    expect boundary_twice "no gallery written" [ ! -e "$T/previews/iphone/en/manifest.json" ]
    expect boundary_twice "lease released once" [ "$(grep -c "^simpool release $POOL_UDID" "$STUB_LOG")" = 1 ]
}

boundary_twice_per_language() {   # each language reads its own log: French printing it twice fails, English passes
    pool_setup
    STUB_BOUNDARY_fr="gallery: boundaries isolation=0 network=0
gallery: boundaries isolation=0 network=0" gallery --no-open --only x --lang en,fr; local status=$?
    expect boundary_twice_per_language "exits 1" [ "$status" = 1 ]
    expect boundary_twice_per_language "English was imported" [ -e "$T/previews/iphone/en/manifest.json" ]
    expect boundary_twice_per_language "French is refused" grep -q "the boundary line appears 2 times in the log, not once \[fr\]" "$T/out.log"
    expect boundary_twice_per_language "French was not imported" [ ! -e "$T/previews/iphone/fr" ]
}

boundary_missing_fallback() {   # without the pool: the same gate, and the script's own boot is shut down
    setup Shutdown
    STUB_BOUNDARY="" gallery --no-open; local status=$?
    expect boundary_missing_fallback "exits 1" [ "$status" = 1 ]
    expect boundary_missing_fallback "names the missing line" grep -q "is missing or a counter is not zero \[en\]: no line" "$T/out.log"
    expect boundary_missing_fallback "nothing imported" bash -c '! grep -q "^imported " "$0"' "$T/out.log"
    expect boundary_missing_fallback "its boot was shut down" called "simctl shutdown $UDID"
}

boundary_per_language() {   # each language's run is gated: English passes and is imported, French has no line
    pool_setup
    STUB_BOUNDARY_fr="" gallery --no-open --only x --lang en,fr; local status=$?
    expect boundary_per_language "exits 1" [ "$status" = 1 ]
    expect boundary_per_language "English passed its gate" grep -qx "\[en\] gallery: boundaries isolation=0 network=0" "$T/out.log"
    expect boundary_per_language "English was imported" [ -e "$T/previews/iphone/en/manifest.json" ]
    expect boundary_per_language "French is refused" grep -q "is missing or a counter is not zero \[fr\]: no line" "$T/out.log"
    expect boundary_per_language "French was not imported" [ ! -e "$T/previews/iphone/fr" ]
    expect boundary_per_language "lease released once" [ "$(grep -c "^simpool release $POOL_UDID" "$STUB_LOG")" = 1 ]
}

pool_signalled() {   # $1 = signal, $2 = phase (acquire|build|test)
    local sig="$1" phase="$2" want block pidfile name="pool_signalled_$(echo "$1" | tr A-Z a-z)_$2"
    case "$sig" in INT) want=130 ;; TERM) want=143 ;; HUP) want=129 ;; esac
    pool_setup
    pidfile="$T/xcb.pid"
    case "$phase" in acquire) block=STUB_ACQUIRE_BLOCK; pidfile="$T/acquire.pid" ;; build) block=STUB_BUILD_BLOCK ;; test) block=STUB_TEST_BLOCK ;; esac
    env "$block=1" python3 -c 'import os, signal, sys; signal.signal(signal.SIGINT, signal.SIG_DFL); os.execv(sys.argv[1], sys.argv[1:])' \
        "$TREE/scripts/snapshot-gallery.sh" --no-open > "$T/out.log" 2>&1 &
    local pid=$! i
    for i in $(seq 1 100); do [ -s "$pidfile" ] && break; sleep 0.1; done
    kill -"$sig" "$pid"
    for i in $(seq 1 30); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
    expect "$name" "ended within 3 s of the signal" bash -c '! kill -0 "$0" 2>/dev/null' "$pid"
    expect "$name" "the blocking child was stopped" dead "$pidfile"
    kill -KILL "$pid" 2>/dev/null; [ -s "$pidfile" ] && kill -KILL "$(cat "$pidfile")" 2>/dev/null
    wait "$pid"; local status=$?
    expect "$name" "exits $want" [ "$status" = "$want" ]
    if [ "$phase" = acquire ]; then
        expect "$name" "no lease granted: nothing released" not_called "simpool release"
        expect "$name" "no build started" not_called xcodebuild
    else
        expect "$name" "released the lease" called "simpool release $POOL_UDID"
    fi
    no_simctl_lifecycle "$name"
}
pool_signalled_int_acquire() { pool_signalled INT acquire; }
pool_signalled_int_build() { pool_signalled INT build; }
pool_signalled_int_test() { pool_signalled INT test; }
pool_signalled_term_build() { pool_signalled TERM build; }
pool_signalled_term_test() { pool_signalled TERM test; }
pool_signalled_hup_test() { pool_signalled HUP test; }

pool_artwork_follows_the_output_root() {   # the artwork goes beside the galleries: under PREVIEW_GALLERY_OUT, never the checkout's previews/
    pool_setup
    gallery --no-open; local status=$?
    expect pool_artwork_follows_the_output_root "exits zero" [ "$status" = 0 ]
    expect pool_artwork_follows_the_output_root "the test is given the output root's artwork folder" called "TEST_RUNNER_XFRACTAL_ARTWORK_DIR=$T/previews/artwork$"
    expect pool_artwork_follows_the_output_root "nothing under the checkout's previews/" [ ! -e "$TREE/previews" ]
}

# --- --device all: the three devices one after the other, then the full check ---

lease_order() { grep -E '^simpool (acquire|release)' "$STUB_LOG" | awk '{ print $2 ($2 == "acquire" ? ":" $4 : "") }' | tr '\n' ' '; }
lease_order_is() { [ "$(lease_order)" = "$1 " ]; }
page_opened_once() { [ "$(grep -c '^open ' "$STUB_LOG")" = 1 ]; }

pool_all() {
    pool_setup
    gallery --device all --no-open; local status=$?
    expect pool_all "exits zero" [ "$status" = 0 ]
    expect pool_all "each lease is given back before the next is taken, iphone, ipad, duo" \
        lease_order_is "acquire:iphone release acquire:ipad release acquire:duo release"
    expect pool_all "three partial lines" bash -c '[ "$(grep -c "^CHECK OK \[en\] (partial): " "$0")" = 3 ]' "$T/out.log"
    expect pool_all "one full check line" bash -c '[ "$(grep -c "^CHECK OK \[en\]: " "$0")" = 1 ]' "$T/out.log"
    expect pool_all "the full line follows the last partial one" bash -c 'grep "^CHECK OK" "$0" | tail -1 | grep -q "^CHECK OK \[en\]: .* on iphone, ipad and duo"' "$T/out.log"
    expect pool_all "every device is in its own folder" bash -c 'for d in iphone ipad duo; do [ -f "$0/previews/$d/en/manifest.json" ] || exit 1; done' "$T"
    expect pool_all "the three devices reached the test" bash -c 'for d in iphone ipad duo; do grep -q "TEST_RUNNER_XFRACTAL_SNAPSHOT_DEVICE=$d" "$0" || exit 1; done' "$STUB_LOG"
    expect pool_all "the Mac was kept awake once" bash -c '[ "$(grep -c "^caffeinate" "$0")" = 1 ]' "$STUB_LOG"
    expect pool_all "the lock is free and the holder line empty" lock_free
    expect pool_all "no holder line left" lock_file_empty
    no_simctl_lifecycle pool_all
    pool_setup
    gallery --device all; status=$?
    expect pool_all "without --no-open the page opens once" page_opened_once
    expect pool_all "the page is previews/index.html" called "open .*previews/index.html"
}

pool_all_only() {
    pool_setup
    gallery --device all --only board --no-open; local status=$?
    expect pool_all_only "exits zero" [ "$status" = 0 ]
    expect pool_all_only "each pass ends with its partial line" bash -c 'for d in iphone ipad duo; do grep -q "^CHECK OK \[en\] (partial): 1 cards on $d" "$0" || exit 1; done' "$T/out.log"
    expect pool_all_only "no full check" bash -c '! grep -q "^CHECK OK \[en\]: " "$0"' "$T/out.log"
}

pool_all_pass_fails() {   # the iPad's test fails: stops there
    pool_setup
    STUB_TEST_FAIL_DEVICE=ipad gallery --device all --no-open; local status=$?
    expect pool_all_pass_fails "exits 1" [ "$status" = 1 ]
    expect pool_all_pass_fails "the iPad's lease was given back, the Duo's never taken" lease_order_is "acquire:iphone release acquire:ipad release"
    expect pool_all_pass_fails "no full check" bash -c '! grep -q "^CHECK OK \[en\]: " "$0"' "$T/out.log"
    expect pool_all_pass_fails "the lock is free" lock_free
}

pool_all_full_check_fails() {   # a PNG at the top of previews/: the three passes pass, the full check fails and names it
    pool_setup
    mkdir -p "$T/previews"
    printf 'x' > "$T/previews/stray.png"
    gallery --device all --no-open; local status=$?
    expect pool_all_full_check_fails "exits 1" [ "$status" = 1 ]
    expect pool_all_full_check_fails "three passes passed" bash -c '[ "$(grep -c "^CHECK OK \[en\] (partial): " "$0")" = 3 ]' "$T/out.log"
    expect pool_all_full_check_fails "the full check failed" grep -q "^CHECK FAILED \[en\]" "$T/out.log"
    expect pool_all_full_check_fails "it names the PNG" grep -q "stray image (no gallery): stray.png" "$T/out.log"
    expect pool_all_full_check_fails "the PNG is still there" [ -f "$T/previews/stray.png" ]
}

pool_all_signalled() {   # $1 = signal, $2 = what blocks the second pass (build|test)
    local sig="$1" phase="$2" want name="pool_all_signalled_$(echo "$1" | tr A-Z a-z)_$2" pid i
    case "$sig" in INT) want=130 ;; TERM) want=143 ;; HUP) want=129 ;; esac
    pool_setup
    case "$phase" in build) export STUB_BUILD_BLOCK_NTH=2 ;; test) export STUB_TEST_BLOCK_DEVICE=ipad ;; esac
    python3 -c 'import os, signal, sys; signal.signal(signal.SIGINT, signal.SIG_DFL); os.execv(sys.argv[1], sys.argv[1:])' \
        "$TREE/scripts/snapshot-gallery.sh" --device all --no-open > "$T/out.log" 2>&1 &
    pid=$!
    for i in $(seq 1 100); do [ -s "$T/xcb.pid" ] && break; sleep 0.1; done
    kill -"$sig" "$pid"
    for i in $(seq 1 40); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
    expect "$name" "ended within 4 s of the signal" bash -c '! kill -0 "$0" 2>/dev/null' "$pid"
    kill -KILL "$pid" 2>/dev/null; [ -s "$T/xcb.pid" ] && kill -KILL "$(cat "$T/xcb.pid")" 2>/dev/null
    wait "$pid"; local status=$?
    unset STUB_BUILD_BLOCK_NTH STUB_TEST_BLOCK_DEVICE
    expect "$name" "exits $want" [ "$status" = "$want" ]
    expect "$name" "the second pass's lease was given back and no third was taken" lease_order_is "acquire:iphone release acquire:ipad release"
    expect "$name" "no full check" bash -c '! grep -q "^CHECK OK \[en\]: " "$0"' "$T/out.log"
    expect "$name" "the lock is free" lock_free
    expect "$name" "the holder line is empty" lock_file_empty
    no_simctl_lifecycle "$name"
}
pool_all_signalled_term_test() { pool_all_signalled TERM test; }
pool_all_signalled_int_build() { pool_all_signalled INT build; }

pool_all_signalled_repeat() {   # a repeated signal to the holder never ends --device all before its pass's cleanup
    pool_setup
    export STUB_RELEASE_GATE=1 STUB_TEST_BLOCK_DEVICE=ipad
    touch "$T/release.go"
    python3 -c 'import os, signal, sys; signal.signal(signal.SIGINT, signal.SIG_DFL); os.execv(sys.argv[1], sys.argv[1:])' \
        "$TREE/scripts/snapshot-gallery.sh" --device all --no-open > "$T/out.log" 2>&1 &
    local pid=$!
    wait_for "$T/xcb.pid"
    rm -f "$T/release.go" "$T/releasing" "$T/released"
    local script; script="$(script_pid)"
    unset STUB_RELEASE_GATE STUB_TEST_BLOCK_DEVICE
    kill -TERM "$pid"
    wait_gate "$T/releasing" 100
    sleep 2.5
    kill -TERM "$pid" 2>/dev/null; kill -HUP "$pid" 2>/dev/null
    kill -TERM "$script" 2>/dev/null; kill -HUP "$script" 2>/dev/null   # and straight to the --device all run
    sleep 0.5
    expect pool_all_signalled_repeat "the run is still going" kill -0 "$pid"
    expect pool_all_signalled_repeat "the lock is held" lock_is_held
    expect pool_all_signalled_repeat "no 'second signal'" grep_not "stopped by a second signal" "$T/out.log"
    touch "$T/release.go"
    wait "$pid"; local status=$?
    expect pool_all_signalled_repeat "exits 143" [ "$status" = 143 ]
    expect pool_all_signalled_repeat "the iPad's lease was given back" bash -c '[ -e "$0/released" ]' "$T"
    expect pool_all_signalled_repeat "iPhone and iPad leases given back, no third" lease_order_is "acquire:iphone release acquire:ipad release"
    expect pool_all_signalled_repeat "the lock is free" lock_free
    expect pool_all_signalled_repeat "the holder line is empty" lock_file_empty
}

pool_all_holder_line() {   # the lock file names the run that holds the lock, the same line during every pass
    pool_setup
    gallery --device all --no-open; local status=$?
    expect pool_all_holder_line "exits zero" [ "$status" = 0 ]
    expect pool_all_holder_line "seen during the passes" [ -s "$T/lock.lines" ]
    expect pool_all_holder_line "a line was there at every xcodebuild call of the three passes (a build and a test each)" bash -c '[ "$(wc -l < "$0" | tr -d " ")" -ge 6 ]' "$T/lock.lines"
    expect pool_all_holder_line "one line, the same in all three passes" bash -c '[ "$(sort -u "$0" | wc -l | tr -d " ")" = 1 ]' "$T/lock.lines"
    expect pool_all_holder_line "it names the run" grep -Eq "^pid [0-9]+ · $TREE · since " "$T/lock.lines"
    expect pool_all_holder_line "emptied at the end" lock_file_empty
}

pool_all_given_udid() {
    pool_setup
    SIMULATOR_UDID="$OTHER" gallery --device all --no-open; local status=$?
    expect pool_all_given_udid "exits 2" [ "$status" = 2 ]
    expect pool_all_given_udid "nothing leased" not_called "simpool acquire"
    expect pool_all_given_udid "nothing built" not_called xcodebuild
}

pool_all_shutdown() {
    pool_setup
    gallery --device all --shutdown; local status=$?
    expect pool_all_shutdown "exits 2" [ "$status" = 2 ]
    expect pool_all_shutdown "nothing leased" not_called "simpool acquire"
    no_simctl_lifecycle pool_all_shutdown
}

all_fallback() {   # without the pool each pass boots and shuts down its own simulator, one at a time
    setup Shutdown
    python3 - "$STUB_STATE" <<'PY'
import json, sys
devices = [{"name": n, "udid": u, "state": "Shutdown", "isAvailable": True} for n, u in
           (("xFractal Agent", "11111111-2222-3333-4444-555555555555"), ("xFractal Agent iPad", "11111111-2222-3333-4444-666666666666"),
            ("xFractal Agent Duo", "11111111-2222-3333-4444-777777777777"))]
json.dump({"devices": {"iOS 27.0": devices}}, open(sys.argv[1], "w"))
PY
    gallery --device all --no-open; local status=$?
    expect all_fallback "exits zero" [ "$status" = 0 ]
    expect all_fallback "boot, shutdown, boot, shutdown, boot, shutdown" bash -c '[ "$(grep -E "^simctl (boot|shutdown) " "$0" | awk "{print \$2}" | tr "\n" " ")" = "boot shutdown boot shutdown boot shutdown " ]' "$STUB_LOG"
    expect all_fallback "three different simulators" bash -c '[ "$(grep -E "^simctl boot " "$0" | sort -u | wc -l | tr -d " ")" = 3 ]' "$STUB_LOG"
    expect all_fallback "ended with the full check" grep -q "^CHECK OK \[en\]: " "$T/out.log"
}

POOL_CASES="pool_run pool_only_fresh pool_only_beside_a_gallery pool_only_check_fails pool_only_artwork pool_only_no_term pool_only_art_work pool_ipad_only pool_opens_the_en_page pool_given_udid pool_ipad pool_duo pool_unknown_device pool_french pool_regions pool_unknown_language pool_language_needs_only pool_keep_booted pool_stale_marker pool_acquire_fails pool_build_fails pool_test_fails pool_check_fails
pool_signalled_int_acquire pool_signalled_int_build pool_signalled_int_test pool_signalled_term_build pool_signalled_term_test
pool_signalled_hup_test boundary_missing boundary_network boundary_isolation boundary_malformed boundary_trailing boundary_missing_fallback
boundary_per_language boundary_twice boundary_twice_per_language lock_held_given_udid other_75_is_1
pool_artwork_follows_the_output_root pool_all pool_all_only pool_all_pass_fails pool_all_full_check_fails pool_all_signalled_term_test
pool_all_signalled_int_build pool_all_signalled_repeat pool_all_holder_line pool_all_given_udid pool_all_shutdown all_fallback"

ALL="pending_marker interrupted_retry delayed_identity boot_not_booted fallback_identity identity_source_change
stale_marker borrowed borrowed_run owned no_create keep_booted owned_run given_udid failed_list_shutdown failed_list_run waits_for_other
appears_before_boot appears_before_build appears_before_test build_fails test_fails import_fails check_fails
interrupted_readiness signalled_int_bootstatus signalled_int_build signalled_int_test signalled_term_bootstatus signalled_term_build
signalled_term_test signalled_hup_bootstatus signalled_hup_build signalled_hup_test signalled_term_bootstatus_ignoring_term
signalled_term_build_ignoring_term signalled_term_test_ignoring_term lock_held lock_holder_stale lock_names_running_run lock_holder_cleared lock_kept_through_cleanup lock_kept_through_cleanup_int lock_wait_signalled cleanup_ignores_later_signals cleanup_ignores_later_signals_fallback cleanup_release_hangs cleanup_release_hangs_after_term cleanup_shutdown_hangs cleanup_limit_refused lock_freed_on_kill failed_shutdown failed_final_shutdown
$POOL_CASES"
for c in ${@:-$ALL}; do
    if declare -F "$c" > /dev/null; then "$c"; else echo "FAIL unknown case: $c"; FAILED=1; fi
done
[ "$FAILED" = 0 ] && echo "all lifecycle checks passed"
exit "$FAILED"
