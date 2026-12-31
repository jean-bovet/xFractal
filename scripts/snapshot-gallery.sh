#!/bin/bash
# Renders every GalleryScenarios entry (light + dark) with one run of the xFractalGalleryTests target, imports the PNGs
# into previews/<device>/en/ and checks the gallery (planning/gallery-scenarios-plan.md, planning/issue-24-plan.md). The
# one page, previews/index.html, shows every device and language.
#
#   scripts/snapshot-gallery.sh [--device iphone|ipad|duo|all] [--only PATTERN] [--lang en] [--keep-booted] [--no-open] [--verbose]
#   scripts/snapshot-gallery.sh --shutdown
#
# --device iphone  (the default) render on the iPhone 17 Pro into previews/iphone/en/ (the artwork, device-independent, comes
#                  with iPhone runs into previews/artwork/)
# --device ipad    render on the pool's iPad (iPad Pro 13-inch (M5), the App Store's 13" screenshots) into previews/ipad/en/
# --device duo     render on the pool's iPhone Duo (iOS 27.1, spec duo) into previews/duo/en/. The simulator must be folded: the
#                  test fails before rendering unless the screen is the 466 x 678 pt outer display and compact. The inner
#                  display's scenarios are fixed-size windows with the regular trait, on every pass
# --device all     the full gallery: the three devices one after the other (each is a one-device run of this script, which
#                  leases, builds, tests, imports, checks its pass and gives its simulator back before the next starts),
#                  then the full check of previews/ (`CHECK OK [en]: <n> cards on iphone, ipad and duo`; with --only no full
#                  check) and the page. About three times as long as one device. Not with SIMULATOR_UDID or --shutdown
#                  (one simulator is not three: name the device), and --keep-booted is not passed on.
# --only PATTERN   comma-separated substrings of scenario names or slugs; renders just those and ends with the partial
#                  check of those scenarios alone (`CHECK OK [en] (partial): <n> cards on <device>`), so it passes in a fresh
#                  worktree with no earlier gallery. A one-device run with no --only ends with that device's pass, the same
#                  partial line; the full check is `--device all`.
#                  A full run (or one whose PATTERN names "artwork") also renders GalleryFixtures.artwork, the App
#                  Store creative-asset backgrounds, into previews/artwork/ at full size.
# --lang en,fr     the languages to render, each one more test run (en, fr, de, it, es, pt-BR, ja, tr, ar, he): each language into its own folder (previews/iphone/en/, previews/iphone/fr/;
#                  previews/ipad/en/, previews/ipad/fr/ on the iPad). A language other than English needs --only (the store
#                  captures or a review set): without it the script exits 2
# --keep-booted    fallback only: leave the simulator running for the next run (shut it down later with --shutdown)
# --no-open        do not open the page
# --verbose        also print the test's per-render timing lines
# --shutdown       fallback only: shut down the simulator this script booted, and nothing else; never creates or boots one
#
# One run at a time (a lock in the shared git directory, held across worktrees by scripts/gallery-lock.py, a holder
# process that keeps it until this script's cleanup is over): a run that finds it held waits XFRACTAL_SNAPSHOT_LOCK_WAIT
# seconds (600), then exits 75 naming the holder (`pid <n> · <checkout> · since <start>`, the line the holding run wrote
# into the lock file, <start> being that pid's `LC_ALL=C ps -o lstart=`; quoted only while that pid is alive and its
# start time matches, else "holder unknown"). A caller that passes SIMULATOR_UDID never waits: a held lock is exit 75 at
# once. 75 means the gallery lock and nothing else: a pool or a build slot that gives up later in the run exits 1. The
# Mac stays awake for the whole run (`caffeinate -dims`, released when the script ends).
#
# The simulator comes from the machine-wide pool when `simpool` and `buildlock` are on PATH: `simpool acquire --spec
# iphone` (iPhone 17 Pro, iOS 27.0) leases a booted simulator to this script, waiting when the pool is full, and the
# cleanup gives it back with `simpool release` (still booted) on success, failure and INT/TERM/HUP. The script then
# never boots, shuts down, creates or erases a simulator, and both xcodebuild commands run under `buildlock` on the
# DerivedData folder (the test without a build slot). A caller that already holds a booted simulator passes its UDID
# in SIMULATOR_UDID: the script uses that one (pool or fallback), and never leases, releases, boots or shuts it down.
#
# Fallback, without those tools: one simulator at a time; the script's own simulator is "xFractal Agent" (created when
# missing) and a simulator of anyone else is never touched. At the start the script
# waits up to 10 minutes for another simulator to go away; right before the boot, the build and the test it fails if
# one has appeared. Ownership is a marker file written the moment the boot is accepted ("pending", then
# "<source>:<identity>" once readable): only that boot is ever shut down, a pending one always. An "xFractal Agent"
# somebody else booted is borrowed and left running. A listing of the simulators that fails is a failure, never
# "none". INT, TERM and HUP run the same cleanup (owned work stopped: TERM, then KILL after XFRACTAL_SNAPSHOT_KILL_GRACE
# seconds, 10 by default; owned boot shut down) and exit 130, 143 and 129. Once the cleanup has started it ignores
# every INT, TERM and HUP (the first signal decides the status), and each of its steps (the lease release, the
# shutdown) is killed with what it started after XFRACTAL_SNAPSHOT_CLEANUP_LIMIT seconds (60 by default; a whole
# number, 1 or more): a step that fails or hits its limit makes a run no signal ended exit 1.
#
# The snapshot test ends with its boundary line, `gallery: boundaries isolation=0 network=0` (GalleryBoundaries: the
# app's real saved state untouched, no request on the shared URL session). The line must appear exactly once in each
# language's log: a run whose log lacks it, holds it twice (even two zero lines), or whose line has a counter that is
# not zero, fails before anything is imported.
#
# DerivedData is persistent (XFRACTAL_SNAPSHOT_DD, default ~/Library/Developer/Xcode/DerivedData/xFractal-snapshots):
# build-for-testing is incremental. The whole gallery target runs, so its plain tests gate every render.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SIM_NAME="${XFRACTAL_SNAPSHOT_SIM:-xFractal Agent}"
DEVICE_TYPE="com.apple.CoreSimulator.SimDeviceType.iPhone-17-Pro"
RUNTIME="com.apple.CoreSimulator.SimRuntime.iOS-27-0"
DD="${XFRACTAL_SNAPSHOT_DD:-$HOME/Library/Developer/Xcode/DerivedData/xFractal-snapshots}"
MARKER="${TMPDIR:-/tmp}/xfractal-snapshot-gallery.booted"

ARGS=("$@")
DEVICE=iphone; ONLY=""; LANGS=(en); KEEP_BOOTED=0; OPEN_PAGE=1; SHUTDOWN_ONLY=0; VERBOSE=0
while [ $# -gt 0 ]; do
    case "$1" in
        --device)
            DEVICE="${2:?--device needs iphone, ipad, duo or all}"
            case "$DEVICE" in iphone|ipad|duo|all) ;; *) echo "--device is iphone, ipad, duo or all (got '$DEVICE')" >&2; exit 2 ;; esac
            shift 2 ;;
        --only) ONLY="${2:?--only needs a pattern}"; shift 2 ;;
        --lang)
            IFS=',' read -r -a LANGS <<< "${2:?--lang needs a list such as en}"
            for l in "${LANGS[@]}"; do
                case "$l" in en|fr|de|it|es|pt-BR|ja|tr|ar|he) ;; *) echo "--lang is en, fr, de, it, es, pt-BR, ja, tr, ar or he (got '$l')" >&2; exit 2 ;; esac
            done
            shift 2 ;;
        --keep-booted) KEEP_BOOTED=1; shift ;;
        --no-open) OPEN_PAGE=0; shift ;;
        --verbose) VERBOSE=1; shift ;;
        --shutdown) SHUTDOWN_ONLY=1; shift ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done

# The limit of each cleanup step (see `bounded`): a whole number of seconds, 1 to 999999, so no step is started that cannot be timed.
CLEANUP_LIMIT="${XFRACTAL_SNAPSHOT_CLEANUP_LIMIT:-60}"
case "$CLEANUP_LIMIT" in
    ''|*[!0-9]*|0|0[0-9]*|???????*) echo "XFRACTAL_SNAPSHOT_CLEANUP_LIMIT is a whole number of seconds, 1 or more, at most 999999 (got '$CLEANUP_LIMIT')" >&2; exit 2 ;;
esac

# The pattern's terms as the snapshot test reads them (split at commas, trimmed, lowercased, empty ones dropped): a
# pattern with no term renders every scenario, so it is a full run.
ONLY="$(python3 -c 'import sys; print(",".join(t.strip().lower() for t in sys.argv[1].split(",") if t.strip()))' "$ONLY")"

# One simulator is not three: the whole gallery names no simulator and has nothing to shut down.
if [ "$DEVICE" = all ]; then
    [ -z "${SIMULATOR_UDID:-}" ] || { echo "--device all leases three simulators: name one device with SIMULATOR_UDID" >&2; exit 2; }
    [ "$SHUTDOWN_ONLY" = 0 ] || { echo "--shutdown goes with one device, not --device all" >&2; exit 2; }
fi

# The gallery is English only: another language renders the App Store captures or a review set, always with --only.
if [ -z "$ONLY" ]; then
    for l in "${LANGS[@]}"; do
        if [ "$l" != en ]; then
            echo "--lang $l needs --only: the gallery is English; other languages render the store captures or a review set" >&2
            exit 2
        fi
    done
fi

# The iPad renders into previews/ipad/ and, without the pool, its own simulator. The device reaches the page script
# through --platform, never through PREVIEW_GALLERY_OUT, which is always the top of previews/.
if [ "$DEVICE" = ipad ]; then
    DEVICE_TYPE="com.apple.CoreSimulator.SimDeviceType.iPad-Pro-13-inch-M5-12GB"
    SIM_NAME="${XFRACTAL_SNAPSHOT_SIM:-xFractal Agent iPad}"
    MARKER="${TMPDIR:-/tmp}/xfractal-snapshot-gallery-ipad.booted"
fi

# The Duo renders into previews/duo/ and, without the pool, its own simulator (iOS 27.1 is the only runtime that has
# the device).
if [ "$DEVICE" = duo ]; then
    DEVICE_TYPE="com.apple.CoreSimulator.SimDeviceType.iPhone-Duo"
    RUNTIME="com.apple.CoreSimulator.SimRuntime.iOS-27-1"
    SIM_NAME="${XFRACTAL_SNAPSHOT_SIM:-xFractal Agent Duo}"
    MARKER="${TMPDIR:-/tmp}/xfractal-snapshot-gallery-duo.booted"
fi

# The Mac stays awake until this process ends (a run during which it slept took three times as long). `caffeinate`
# does not pass signals on to a command it runs, so it waits for the pid instead; started once, by the outermost process.
if [ -z "${XFRACTAL_GALLERY_CAFFEINATED:-}" ] && command -v caffeinate > /dev/null; then
    caffeinate -dims -w $$ > /dev/null 2>&1 &
    export XFRACTAL_GALLERY_CAFFEINATED=1
fi

# One run at a time, across the main checkout and its worktrees. XFRACTAL_SNAPSHOT_LOCK is for the lifecycle tests.
# The lock is taken before anything is leased (no lease is held while a run waits) by a small holder process,
# scripts/gallery-lock.py, which this process becomes (exec: same pid, so caffeinate's -w and a caller's signal still
# find it) and which runs the script again as its child. The holder keeps the lock until that child has ended, its
# cleanup included (a bare lockf in the script's process group let go as soon as a HUP or TERM to the group reached it), passes INT, TERM
# and HUP on as TERM and then exits 130, 143 or 129, and frees the lock at once when the child is killed outright. It
# waits XFRACTAL_SNAPSHOT_LOCK_WAIT seconds, then exits 75 naming the holder; with SIMULATOR_UDID (--no-wait) it exits
# 75 at once, since the caller's lease is not this script's to give back while it waits.
if [ -z "${XFRACTAL_GALLERY_LOCKED:-}" ]; then
    NO_WAIT=()
    [ -n "${SIMULATOR_UDID:-}" ] && NO_WAIT=(--no-wait)
    # The lock lives in the git directory shared by the main checkout and its worktrees (also when the repository is a
    # submodule), so it is never part of a checkout.
    COMMON="$(git -C "$ROOT" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
    [ -n "$COMMON" ] || COMMON="$ROOT/.build"
    LOCK="${XFRACTAL_SNAPSHOT_LOCK:-$COMMON/snapshot-gallery.lock}"
    mkdir -p "$(dirname "$LOCK")"
    exec python3 "$ROOT/scripts/gallery-lock.py" ${NO_WAIT[@]+"${NO_WAIT[@]}"} "$LOCK" "${XFRACTAL_SNAPSHOT_LOCK_WAIT:-600}" \
        env XFRACTAL_GALLERY_LOCKED="$LOCK" "$ROOT/scripts/snapshot-gallery.sh" ${ARGS[@]+"${ARGS[@]}"}
fi

# The locked run names itself in the lock file (XFRACTAL_GALLERY_LOCKED is its path), for a run that waits: a separate
# open, so the write does not touch the holder's lock. It empties the file when it ends, while the holder still holds the
# lock for it, so it never erases a later holder's line: here for the exits before the cleanup trap, then in the
# cleanup. The holder empties it too once this process has ended (a run ended by KILL included). "since" is this
# process's start time as `LC_ALL=C ps -o lstart=` prints it (whitespace normalised): a waiter quotes the line only
# while the pid is alive with that same start time, so a reused pid is never named. /bin/ps, not the PATH's: the lock
# has nothing to do with the simulator identity the lifecycle tests stub.
# A pass of --device all (XFRACTAL_GALLERY_PASS, set by the run that started it) neither writes nor empties the line: it stays
# the parent's for the whole run.
forget_holder() {
    [ -z "${XFRACTAL_GALLERY_PASS:-}" ] || return 0
    case "$XFRACTAL_GALLERY_LOCKED" in /*) : > "$XFRACTAL_GALLERY_LOCKED" 2>/dev/null || true ;; esac
}
case "$XFRACTAL_GALLERY_LOCKED" in
    /*) [ -n "${XFRACTAL_GALLERY_PASS:-}" ] || printf 'pid %s · %s · since %s\n' "$$" "$ROOT" "$(LC_ALL=C /bin/ps -o lstart= -p $$ | tr -s ' \t' ' ' | sed 's/^ //; s/ $//')" \
            > "$XFRACTAL_GALLERY_LOCKED" || true ;;
esac
trap forget_holder EXIT

# --device all: this run holds the lock and the holder line for the whole gallery and leases nothing; each device is a
# child run of this script (a one-device run, with its own lease, build, test, import and pass check, its simulator given
# back before the next pass starts). The first pass that fails ends the run with its status. With no --only the full
# check of previews/ follows the last import. On INT, TERM or HUP the running pass gets TERM and is waited for (its own
# cleanup gives its lease back and bounds itself; it is never killed outright); every later INT, TERM or HUP is ignored,
# so the lock is let go only once that cleanup is over.
if [ "$DEVICE" = all ]; then
    PASS_PID=""
    all_signal() {   # $1 = the exit status of the signal
        trap '' INT TERM HUP
        # A signal between starting a pass and recording its pid still reaches it (the job table knows it).
        [ -n "$PASS_PID" ] || PASS_PID="$(jobs -p | tail -1)"
        [ -z "$PASS_PID" ] || kill -TERM "$PASS_PID" 2>/dev/null || true
        while [ -n "$PASS_PID" ] && kill -0 "$PASS_PID" 2>/dev/null; do wait "$PASS_PID" 2>/dev/null || true; done
        forget_holder
        exit "$1"
    }
    trap 'all_signal 130' INT
    trap 'all_signal 143' TERM
    trap 'all_signal 129' HUP
    PASS_ARGS=(--no-open)
    [ -z "$ONLY" ] || PASS_ARGS+=(--only "$ONLY")
    PASS_ARGS+=(--lang "$(IFS=,; echo "${LANGS[*]}")")
    [ "$VERBOSE" = 0 ] || PASS_ARGS+=(--verbose)
    for pass_device in iphone ipad duo; do
        echo "== $pass_device =="
        pass_rc=0
        XFRACTAL_GALLERY_PASS=1 "$ROOT/scripts/snapshot-gallery.sh" --device "$pass_device" "${PASS_ARGS[@]}" &
        PASS_PID=$!
        wait "$PASS_PID" || pass_rc=$?
        while kill -0 "$PASS_PID" 2>/dev/null; do wait "$PASS_PID" || pass_rc=$?; done   # a trapped signal ends the first wait
        PASS_PID=""
        [ "$pass_rc" = 0 ] || exit "$pass_rc"
    done
    if [ -z "$ONLY" ]; then
        python3 "$ROOT/scripts/preview-gallery.py" --check
    fi
    [ "$OPEN_PAGE" = 0 ] || open "${PREVIEW_GALLERY_OUT:-$ROOT/previews}/index.html"
    exit 0
fi

# The machine-wide simulator pool and build lock, when installed.
POOL=0
if command -v simpool > /dev/null && command -v buildlock > /dev/null; then POOL=1; fi
APP_BUNDLE_ID="ch.arizonasoftware.xfractal"

# --- simulator queries (fallback) (one `simctl list devices -j` each) ---
# The listing is captured first and validated: a failed `simctl list` (inside `$(...)` errexit does not fire) must
# fail the script and never read as "no simulator booted".
sim_list() {
    local json
    json="$(xcrun simctl list devices -j)" || { echo "snapshot-gallery: 'xcrun simctl list devices' failed" >&2; return 1; }
    printf '%s' "$json" | python3 -c 'import json, sys; json.load(sys.stdin)["devices"]' \
        || { echo "snapshot-gallery: 'xcrun simctl list devices' printed no device list" >&2; return 1; }
    printf '%s' "$json"
}

sim_query() {   # $1 = mode (udid|state|boottime|others), $2 = name or UDID
    local json
    json="$(sim_list)" || return 1
    printf '%s' "$json" | python3 -c '
import json, sys
mode, arg = sys.argv[1], sys.argv[2]
devices = [d for ds in json.load(sys.stdin)["devices"].values() for d in ds if d.get("isAvailable", True)]
if mode == "udid":        # our simulator by name
    print(next((d["udid"] for d in devices if d["name"] == arg), ""))
elif mode == "state":     # Booted | Shutdown | ... | gone
    d = next((d for d in devices if d["udid"] == arg), None)
    print(d["state"] if d else "gone")
elif mode == "boottime":  # simctl'"'"'s lastBootedAt, when it lists one
    d = next((d for d in devices if d["udid"] == arg), None)
    print(d.get("lastBootedAt", "") if d else "")
elif mode == "others":    # every other booted simulator
    print(" ".join(d["udid"] for d in devices if d["state"] == "Booted" and d["udid"] != arg))
' "$1" "$2"
}

# --- boot identity: ONE representation, "<source>:<value>", recorded with its source ---
# `proc` is the start time of the device's launchd_sim process (always there on a real Mac); `list` is simctl's
# lastBootedAt. A marker is only ever compared with the source it recorded, so a source that appears later cannot
# make the same boot look like another one. Empty = this source cannot be read now.
identity_from() {   # $1 = UDID, $2 = proc|list
    local pid started stamp
    case "$2" in
        proc)
            pid="$(pgrep -f "launchd_sim.*$1" | head -1 || true)"
            [ -n "$pid" ] || return 0
            started="$(ps -o lstart= -p "$pid" 2>/dev/null || true)"
            [ -n "$started" ] && echo "proc:$started"
            return 0 ;;
        list)
            stamp="$(sim_query boottime "$1")" || return 1
            [ -n "$stamp" ] && echo "list:$stamp"
            return 0 ;;
    esac
}
current_identity() {   # the first source that can be read now
    local ident
    ident="$(identity_from "$1" proc)" || return 1
    [ -n "$ident" ] || ident="$(identity_from "$1" list)" || return 1
    echo "$ident"
}

# Shuts down the simulator this script booted, if that boot is still running. A `pending` marker (written the moment
# the boot was accepted, before an identity could be read) is ours by definition. A readable identity that differs is
# somebody else's boot: the marker is dropped. An unreadable one keeps the marker and fails; so does a failed shutdown.
shutdown_ours() {
    [ -f "$MARKER" ] || return 0
    local udid rec state now
    udid="$(sed -n 1p "$MARKER")"; rec="$(sed -n 2p "$MARKER")"
    state="$(sim_query state "$udid")" || { echo "cannot read the state of simulator $udid; the marker $MARKER is kept" >&2; return 1; }
    if [ "$state" != Booted ]; then rm -f "$MARKER"; return 0; fi
    if [ "$rec" != pending ]; then
        now="$(identity_from "$udid" "${rec%%:*}")" || return 1
        if [ -z "$now" ]; then
            echo "cannot read the boot identity of simulator $udid; the marker $MARKER is kept" >&2
            return 1
        fi
        if [ "$now" != "$rec" ]; then rm -f "$MARKER"; return 0; fi   # another boot: not ours
    fi
    if xcrun simctl shutdown "$udid"; then
        rm -f "$MARKER"
        echo "simulator $udid shut down"
    else
        echo "could not shut down simulator $udid; the marker $MARKER is kept, run --shutdown again" >&2
        return 1
    fi
}

if [ "$SHUTDOWN_ONLY" = 1 ]; then
    if [ "$POOL" = 1 ]; then
        echo "--shutdown: simulators come from the pool (simpool), which shuts them down itself; nothing done" >&2
        exit 0
    fi
    shutdown_ours
    exit $?
fi

now() { python3 -c 'import time; print(time.time())'; }
elapsed() { python3 -c "print(f'{$2 - $1:.1f} s')"; }
T0=$(now)

# One simulator at a time (fallback): wait for anybody else's to go away, never touch it.
wait_for_others() {
    local i others
    for i in $(seq 1 40); do
        others="$(sim_query others "$UDID")" || exit 1
        [ -z "$others" ] && return 0
        [ "$i" = 40 ] && { echo "another simulator is still booted after 10 minutes; not using one: $others" >&2; exit 1; }
        echo "another simulator is booted ($others); waiting" >&2
        sleep "${XFRACTAL_SNAPSHOT_WAIT:-15}"
    done
}
# Right before the boot, the build and the test: a lock wait, a readiness wait or a build can take long enough for
# another session to boot its own. Fails rather than waits.
fail_if_others() {
    [ "$POOL" = 1 ] && return 0    # the pool keeps to the host's budget
    local others
    others="$(sim_query others "$UDID")" || exit 1
    [ -z "$others" ] || { echo "another simulator appeared ($others); not $1" >&2; exit 1; }
}
# The caller's simulator (SIMULATOR_UDID): used as it is, never leased, released, booted or shut down.
UDID="${SIMULATOR_UDID:-}"
if [ -n "$UDID" ]; then
    echo "using simulator $UDID (SIMULATOR_UDID: the caller's, left as it is)"
elif [ "$POOL" = 0 ]; then
    # Our simulator, created when missing (never another project's).
    UDID="$(sim_query udid "$SIM_NAME")" || exit 1
    if [ -z "$UDID" ]; then
        UDID="$(xcrun simctl create "$SIM_NAME" "$DEVICE_TYPE" "$RUNTIME")"
        echo "created simulator $SIM_NAME ($UDID)"
    fi
    wait_for_others
elif [ "$KEEP_BOOTED" = 1 ]; then
    echo "--keep-booted: the pool keeps its simulators booted anyway" >&2
fi

WORK="$(mktemp -d "${TMPDIR:-/tmp}/xfractal-gallery.XXXXXX")"
CHILD=""
LEASE_OUT=""    # the file a running `simpool acquire` prints its UDID to (read by the cleanup too)
LEASED=""       # the pool simulator to give back

# A foreground command that a signal can interrupt: run in the background, wait, and stop it from the cleanup.
run_logged() {   # $1 = log file, rest = command
    local log="$1" rc=0
    shift
    "$@" > "$log" 2>&1 &
    CHILD=$!
    wait "$CHILD" || rc=$?
    CHILD=""
    return "$rc"
}

# xcodebuild, under buildlock on the DerivedData folder with the pool (a build takes a build slot, a test does not),
# its output in $1. Run in the background like run_logged, so the cleanup can stop it (buildlock passes the signal on).
run_xcodebuild() {   # $1 = log file, $2 = build|test, rest = xcodebuild arguments
    local log="$1" kind="$2" rc=0 lock
    shift 2
    if [ "$POOL" = 1 ]; then
        lock=(--folder "$DD" --log "$log")
        [ "$kind" = test ] && lock+=(--no-slot)
        : > "$log"
        buildlock "${lock[@]}" -- xcodebuild "$@" < /dev/null &
    else
        xcodebuild "$@" > "$log" 2>&1 < /dev/null &
    fi
    CHILD=$!
    wait "$CHILD" || rc=$?
    CHILD=""
    return "$rc"
}

# A cleanup step with a limit: it ignores INT, TERM and HUP like the cleanup, so one that hangs is killed (KILL) with
# everything it started (its own process group, made by a new session). 0 = done, 1 = failed, 124 = killed at the limit.
bounded() {   # $1 = seconds, rest = a command (not a shell function)
    python3 -c '
import os, signal, subprocess, sys
p = subprocess.Popen(sys.argv[2:], stdin=subprocess.DEVNULL, start_new_session=True)
try:
    rc = p.wait(timeout=float(sys.argv[1]))
except subprocess.TimeoutExpired:
    os.killpg(p.pid, signal.SIGKILL)
    p.wait()
    sys.exit(124)
sys.exit(0 if rc == 0 else 1)' "$@"
}

cleanup() {
    local status=$? rc   # first: $? is the exit status being handled (the traps above already ignore every signal)
    # Once the cleanup has started it ignores every INT, TERM and HUP (a Ctrl-C or a closed terminal often sends more
    # than one, and one to the whole process group): the lease is always given back. An ignored signal is inherited as
    # ignored by every command started below. Each step has a limit (CLEANUP_LIMIT) and is killed at it.
    trap '' INT TERM HUP
    # 75 is the gallery lock's alone (scripts/gallery-lock.py): a later step that gave up with it (a pool, a build slot)
    # ends the run with 1, so a caller never mistakes it for a busy gallery.
    [ "$status" = 75 ] && status=1
    trap - EXIT
    if [ -n "$CHILD" ]; then
        # TERM first; a child that ignores it is killed after a grace period (only the one this script started), then reaped.
        kill "$CHILD" 2>/dev/null || true
        for _ in $(seq 1 $(( ${XFRACTAL_SNAPSHOT_KILL_GRACE:-10} * 10 ))); do
            kill -0 "$CHILD" 2>/dev/null || break
            sleep 0.1
        done
        if kill -0 "$CHILD" 2>/dev/null; then kill -KILL "$CHILD" 2>/dev/null || true; fi
        wait "$CHILD" 2>/dev/null || true
    fi
    if [ "$POOL" = 1 ]; then
        # A lease granted while the script was being signalled is given back too.
        if [ -n "$LEASE_OUT" ]; then LEASED="$(cat "$LEASE_OUT" 2>/dev/null || true)"; fi
        if [ -n "$LEASED" ]; then
            rc=0
            bounded "$CLEANUP_LIMIT" simpool release "$LEASED" --app "$APP_BUNDLE_ID" || rc=$?
            if [ "$rc" = 124 ]; then
                echo "simulator $LEASED was not given back within $CLEANUP_LIMIT s (simpool status; the pool takes it back once this run has ended)" >&2
            elif [ "$rc" != 0 ]; then
                echo "could not give simulator $LEASED back to the pool (simpool status)" >&2
            fi
            if [ "$rc" != 0 ] && [ -z "$BY_SIGNAL" ]; then status=1; fi
        fi
    # A pending marker is ours whatever --keep-booted says: an identity that could not be read must not leave a
    # simulator nobody can account for.
    elif [ "$KEEP_BOOTED" = 0 ] || [ "$(sed -n 2p "$MARKER" 2>/dev/null)" = pending ]; then
        # The script's own --shutdown (no lock, no holder line in a pass) is the step: a function cannot be killed as a group.
        rc=0
        XFRACTAL_GALLERY_PASS=1 bounded "$CLEANUP_LIMIT" "$ROOT/scripts/snapshot-gallery.sh" --device "$DEVICE" --shutdown || rc=$?
        if [ "$rc" = 124 ]; then
            echo "simulator shutdown did not finish within $CLEANUP_LIMIT s; the marker $MARKER is kept, run --shutdown" >&2
        fi
        if [ "$rc" != 0 ] && [ -z "$BY_SIGNAL" ]; then status=1; fi
    fi
    # After a signal the run exits with that signal's status, whatever the cleanup met (the first signal decides).
    # The logs of a failed run stay; the message names the directory.
    [ "$status" = 0 ] && rm -rf "$WORK"
    forget_holder
    exit "$status"
}
BY_SIGNAL=""
trap cleanup EXIT
# Each trap ignores the three signals first, so a second signal between the first and the cleanup's own `trap ''` runs
# no other trap (which could skip the cleanup or change the status).
trap "trap '' INT TERM HUP; BY_SIGNAL=130; exit 130" INT
trap "trap '' INT TERM HUP; BY_SIGNAL=143; exit 143" TERM
trap "trap '' INT TERM HUP; BY_SIGNAL=129; exit 129" HUP

cd "$ROOT"

T_BOOT0=$(now)
if [ -n "${SIMULATOR_UDID:-}" ]; then
    :    # the caller's simulator: nothing to lease or boot
elif [ "$POOL" = 1 ]; then
    # Leased to this script's process ($$): waits, interruptibly, while the pool is full.
    LEASE_OUT="$WORK/lease"
    : > "$LEASE_OUT"
    rc=0
    simpool acquire --spec "$DEVICE" --pid $$ > "$LEASE_OUT" < /dev/null &
    CHILD=$!
    wait "$CHILD" || rc=$?
    CHILD=""
    LEASED="$(cat "$LEASE_OUT")"; LEASE_OUT=""
    UDID="$LEASED"
    if [ "$rc" != 0 ] || [ -z "$UDID" ]; then
        # Not simpool's 75 (a wait that ran out): 75 is the gallery lock's own wait (scripts/gallery-lock.py).
        echo "no $DEVICE simulator from the pool (simpool exit $rc; simpool status shows who holds them)" >&2
        exit 1
    fi
    echo "leased simulator $UDID from the pool"
else
    STATE="$(sim_query state "$UDID")" || exit 1
    # A marker whose simulator is not running, or whose identity is no longer the one recorded, is stale.
    if [ -f "$MARKER" ] && [ "$STATE" != Booted ]; then rm -f "$MARKER"; fi
    if [ -f "$MARKER" ] && [ "$STATE" = Booted ] && [ "$(sed -n 2p "$MARKER")" != pending ]; then
        rec="$(sed -n 2p "$MARKER")"; now_id="$(identity_from "$UDID" "${rec%%:*}")" || exit 1
        [ -z "$now_id" ] || [ "$now_id" = "$rec" ] || rm -f "$MARKER"
    fi
    if [ "$STATE" != Booted ]; then
        fail_if_others "booting"
        xcrun simctl boot "$UDID"
        # Ownership is written the moment the boot is accepted: pending, then the identity with its source once it can be
        # read. Without an identity the run fails, and the pending marker makes the cleanup shut this boot down.
        printf '%s\npending\n' "$UDID" > "$MARKER"
        IDENT=""
        for _ in 1 2 3 4 5 6 7 8 9 10; do
            if [ "$(sim_query state "$UDID" 2>/dev/null)" = Booted ]; then
                IDENT="$(current_identity "$UDID" 2>/dev/null)" || IDENT=""
                [ -n "$IDENT" ] && break
            fi
            sleep "${XFRACTAL_SNAPSHOT_IDENT_WAIT:-1}"
        done
        if [ -z "$IDENT" ]; then
            echo "booted $UDID but cannot identify the boot; the marker stays pending and the boot is shut down" >&2
            exit 1
        fi
        printf '%s\n%s\n' "$UDID" "$IDENT" > "$MARKER"
        run_logged "$WORK/bootstatus.log" xcrun simctl bootstatus "$UDID"    # interruptible: the cleanup stops it
    elif [ ! -f "$MARKER" ]; then
        echo "$SIM_NAME was booted by someone else: borrowing it, it stays running" >&2
    fi
fi
T_BOOT1=$(now)

T_BUILD0=$(now)
fail_if_others "building"    # after readiness: another session may have booted meanwhile
run_xcodebuild "$WORK/build.log" build build-for-testing -project xFractal.xcodeproj -scheme xFractal-iOS \
    -destination "id=$UDID" -derivedDataPath "$DD" \
    || { tail -30 "$WORK/build.log"; echo "build failed (log: $WORK/build.log)" >&2; exit 1; }
T_BUILD1=$(now)

ARTWORK_DIR=""
[ "$DEVICE" = iphone ] && case ",$ONLY," in ,,|*artwork*) ARTWORK_DIR="${PREVIEW_GALLERY_OUT:-$ROOT/previews}/artwork" ;; esac

region() { case "$1" in en) echo US ;; ja) echo JP ;; he) echo IL ;; ar) echo SA ;; *-*) echo "${1#*-}" ;; *) echo "$1" | tr a-z A-Z ;; esac; }   # fr -> FR, ja -> JP, he -> IL, ar -> SA, pt-BR -> BR

FIRST_PAGE=""
for lang in "${LANGS[@]}"; do
    fail_if_others "testing"    # immediately before the test command
    T_TEST0=$(now)
    # TEST_RUNNER_<name> in xcodebuild's environment reaches the test process as <name>.
    TEST_RUNNER_XFRACTAL_SNAPSHOT_DEVICE="$DEVICE" TEST_RUNNER_XFRACTAL_SNAPSHOT_DIR="$WORK/png-$lang" TEST_RUNNER_XFRACTAL_SNAPSHOT_ONLY="$ONLY" \
    TEST_RUNNER_XFRACTAL_ARTWORK_DIR="$ARTWORK_DIR" \
    run_xcodebuild "$WORK/test-$lang.log" test test-without-building -project xFractal.xcodeproj -scheme xFractal-iOS \
        -destination "id=$UDID" -derivedDataPath "$DD" \
        -only-testing:xFractalGalleryTests \
        -parallel-testing-enabled NO -enableCodeCoverage NO \
        -testLanguage "$lang" -testRegion "$(region "$lang")" \
        || { grep -E "^gallery: |: error: |✘" "$WORK/test-$lang.log" | sed 's/^/  /' || true
             echo "snapshot test failed [$lang] (log: $WORK/test-$lang.log)" >&2; exit 1; }
    T_TEST1=$(now)
    grep -E "^gallery: [0-9]+ scenario" "$WORK/test-$lang.log" | sed "s/^/[$lang] /" || true
    # The boundary line is a gate, not a note: exactly one in this language's log, with every counter at zero (the test
    # asserts the same; this keeps the script's gate independent of it). Two lines, even two zero ones, mean the log is
    # not one snapshot run's. Nothing is imported otherwise.
    BOUNDARIES="$(grep -cE "^gallery: boundaries" "$WORK/test-$lang.log" || true)"
    if [ "${BOUNDARIES:-0}" -gt 1 ]; then
        echo "the boundary line appears $BOUNDARIES times in the log, not once [$lang] (log: $WORK/test-$lang.log)" >&2
        exit 1
    fi
    BOUNDARY="$(grep -E "^gallery: boundaries" "$WORK/test-$lang.log" || true)"
    if [ "$BOUNDARY" != "gallery: boundaries isolation=0 network=0" ]; then
        echo "the boundary line 'gallery: boundaries isolation=0 network=0' is missing or a counter is not zero [$lang]: ${BOUNDARY:-no line} (log: $WORK/test-$lang.log)" >&2
        exit 1
    fi
    echo "[$lang] $BOUNDARY"
    grep -E "^gallery: artwork " "$WORK/test-$lang.log" | sed "s/^/[$lang] /" || true
    ARTWORK_DIR=""    # the artwork has no text: one language renders it
    [ "$VERBOSE" = 1 ] && { grep -E '^gallery: [a-z0-9-]+ (light|dark) ' "$WORK/test-$lang.log" | sed "s/^/[$lang] /" || true; }
    echo "[$lang] $(grep -cE '^gallery: [a-z0-9-]+ (light|dark) ready' "$WORK/test-$lang.log" || true) per-render timing line(s)"
    lang_flag=(--platform "$DEVICE" --lang "$lang")
    python3 scripts/preview-gallery.py --import "$WORK/png-$lang" ${ONLY:+--partial} "${lang_flag[@]}"
    # A run of one device with no --only ends with that device's pass (every scenario of this folder, the partial line);
    # the full check of previews/ is `--device all`. An --only run ends with the partial check of its own scenarios, which
    # passes in a fresh worktree with no earlier gallery. An --only run of the artwork alone renders no card.
    if [ -z "$ONLY" ]; then
        python3 scripts/preview-gallery.py --check "${lang_flag[@]}"
    elif [ -z "$(printf '%s' "$ONLY" | tr ',' '\n' | grep -vx artwork || true)" ]; then
        echo "[$lang] the artwork alone: no card to check"
    else
        python3 scripts/preview-gallery.py --check --only "$ONLY" --platform "$DEVICE" "${lang_flag[@]}"
    fi
    echo "timings [$lang]: test $(elapsed "$T_TEST0" "$T_TEST1")"
    [ "$DEVICE" = duo ] && { grep -E "^gallery: duo screen " "$WORK/test-$lang.log" | sed "s/^/[$lang] /" || true; }
done
FIRST_PAGE="${PREVIEW_GALLERY_OUT:-$ROOT/previews}/index.html"

echo "timings: boot $(elapsed "$T_BOOT0" "$T_BOOT1"), build $(elapsed "$T_BUILD0" "$T_BUILD1"), total $(elapsed "$T0" "$(now)")"
[ "$OPEN_PAGE" = 1 ] && open "$FIRST_PAGE"
exit 0
