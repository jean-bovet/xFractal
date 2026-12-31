# Issue #27: the gallery script's cleanup always finishes

Revision 2 (after review round 1, codex: after a signal the exit status stays the signal's even when a cleanup step
fails or hits its limit; a step runs in its own process group and the group is killed at the limit, in place of a walk
of the process tree, so the fallback shutdown runs as the script's own `--shutdown`; the new test cases wait on a gate
file, not on a sleep, clear the first pass's markers and signal the holder alone in `--device all`; the landing
command adds the Mac tests). Revision 3 (after review round 2, codex: the limit is checked as a whole number of seconds,
1 or more, before anything runs; `BY_SIGNAL` starts empty; `bounded` returns 0, 1 or 124 only; the hang cases time
from the moment the stub hangs and poll for the group's last process). Two review rounds ran; the one blocker of
round 2 is closed by the limit's check, so no third. Revision 1.
Status: planned. Scope: `scripts/snapshot-gallery.sh`, `scripts/preview-gallery.py`, their two test files, the
`preview-gallery` skill. No app code, no Swift, no project file. The pull request says `Closes #27`.

## Problem

The shared preview-gallery rule (`.claude/skills/preview-gallery/SKILL.md:134-137`): once the cleanup has started it
ignores **every** INT, TERM and HUP, so the simulator lease is always given back; a child that does not stop is killed
after a short grace, so the cleanup still ends; the first signal decides the exit status (130, 143 or 129).

Today:

1. **The cleanup stops on a late signal.** `cleanup` (`scripts/snapshot-gallery.sh:410-450`) installs
   `cleanup_signal` (`:402-408`), which ignores a signal only in the first 2 s (`CLEANUP_T0`). A later one prints
   "cleanup stopped by a second signal" and exits with that second signal's status, before `simpool release` (`:438`)
   or `shutdown_ours` (`:444`) has finished: the lease or the booted simulator is left behind.
2. **A signal to the process group kills the cleanup's own commands.** The traps are handlers, so `simpool release`
   and `simctl shutdown` start with the default disposition: a second Ctrl-C or a closed terminal kills them, even
   inside the 2 s.
3. **`--device all` has the same 2 s rule.** `all_signal` (`:190-206`) ends its wait on a signal 2 s after the first,
   prints "stopped by a second signal" and exits while the running pass is still cleaning up; the holder then frees
   the gallery lock before that cleanup is over (the rule: the lock is released last).
4. **Nothing limits the cleanup's own steps.** The tracked child is bounded (TERM, then KILL after
   `XFRACTAL_SNAPSHOT_KILL_GRACE`, `:424-433`), but `simpool release` and `shutdown_ours` are not. Today a signal can
   stop a hung one; once signals are ignored, nothing could.
5. **The lifecycle test pins the old behaviour.** `cleanup_second_repeat` (`scripts/test_snapshot_gallery.sh:682-698`)
   expects "cleanup stopped by a second signal".
6. **Duplicate slugs in a partial check.** The shared rule (`SKILL.md:397`): in `--check --only` the duplicate-slug
   rule stays a whole-gallery rule. `check_gallery` (`scripts/preview-gallery.py:588-601`) narrows the manifest to
   the pattern's scenarios (`:596`) and only then looks for duplicates (`:599-601`), so a duplicate among the other
   scenarios passes a partial check.

Already in line, nothing to do: the lock is `scripts/gallery-lock.py`'s own descriptor, never inherited; the holder
exits with the first signal's status and waits for its child without limit (the child now always ends).

## Design

### A. `cleanup` ignores every signal (`snapshot-gallery.sh`)

- Right after `local status=$?`, `cleanup` runs `trap '' INT TERM HUP` (before `trap - EXIT`). `cleanup_signal`,
  `CLEANUP_T0`, the three `trap 'cleanup_signal …'` lines and the "cleanup stopped" message are removed.
- `trap ''` (ignore), not an empty handler: an ignored signal is inherited as ignored by every command the cleanup
  starts, so a signal to the whole group no longer kills `simpool release` or `simctl shutdown` (problem 2).
- The exit status is unchanged: the first signal's trap (`exit 130|143|129`, `:452-454`) sets `$?`, the cleanup ends
  with `exit "$status"`.

### B. Each cleanup step has a limit (`snapshot-gallery.sh`)

No signal stops these steps any more (they inherit "ignore"), so each gets a limit and is ended with KILL.

- One helper, used twice. It starts the command as the leader of a new session (so of its own process group),
  waits up to the limit, and at the limit kills the whole group, so nothing the step started is left, at any depth
  and with no race between listing and killing:

  ```sh
  # A cleanup step with a limit: it ignores INT, TERM and HUP like the cleanup, so one that hangs is killed (KILL)
  # with everything it started (its own process group). 0 = done, 1 = failed, 124 = killed at the limit.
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
  ```

  The helper and the step inherit "ignore" for the three signals from the cleanup's `trap ''` (Python leaves an
  inherited ignored SIGINT alone). Only the group this helper created is killed. The script already runs `python3 -c`
  for small jobs (`:99`, `:328`).
- The limit: `CLEANUP_LIMIT="${XFRACTAL_SNAPSHOT_CLEANUP_LIMIT:-60}"` seconds, per step. Not
  `XFRACTAL_SNAPSHOT_KILL_GRACE` (10 s): that is the wait before killing a child already told to stop; a real
  simulator shutdown, or a release whose reap shuts idle simulators down, can take longer than 10 s and must not be
  cut. The variable exists for the lifecycle tests (as `KILL_GRACE` does), which set it to 1. It is checked where
  the options are (before the lock, a lease or a boot): anything but a whole number of seconds, 1 or more
  (`bad`, `0`, `inf`, `1.5`), is `XFRACTAL_SNAPSHOT_CLEANUP_LIMIT is a whole number of seconds, 1 or more` and exit
  2, so the helper never starts a step it cannot time.
- Pool: `bounded "$CLEANUP_LIMIT" simpool release "$LEASED" --app "$APP_BUNDLE_ID"`. A release that fails prints
  today's line; one killed at the limit (124) prints
  `simulator <udid> was not given back within <n> s (simpool status; the pool takes it back once this run has ended)`
  (the lease is on this script's pid, `--pid $$`, and `simpool` reclaims a dead holder's lease).
- Fallback: a shell function cannot be started in its own group, so the step is the script's own existing command:
  `XFRACTAL_GALLERY_PASS=1 bounded "$CLEANUP_LIMIT" "$ROOT/scripts/snapshot-gallery.sh" --device "$DEVICE" --shutdown`.
  With `XFRACTAL_GALLERY_LOCKED` already in the environment it takes no lock, with `XFRACTAL_GALLERY_PASS` it neither
  writes nor empties the holder line (`:169-174`), and without the pool `--shutdown` is exactly `shutdown_ours`
  (`:319-326`) on that device's marker. `shutdown_ours` does not change. At the limit:
  `simulator shutdown did not finish within <n> s; the marker <path> is kept, run --shutdown`; the marker is kept, as
  after a failed shutdown today.
- **The exit status of a failed step.** `BY_SIGNAL=""` is set beside `CHILD=""` (`:368`, before the traps; the
  script runs under `set -u` and must not read a caller's value). The three signal traps record the signal
  (`BY_SIGNAL=130; exit 130`, …). A
  cleanup step that fails or hits its limit always prints its line; it sets `status=1` only when `BY_SIGNAL` is
  empty. After a signal the run exits with that signal's status whatever the cleanup met (the shared rule: the first
  signal decides), also when the signal reached the script directly and not through the holder.
- Not bounded: `cat "$LEASE_OUT"`, `rm -rf "$WORK"`, `forget_holder` (local files, no service behind them).
- The worst case of a cleanup, once it has started: `KILL_GRACE` (10 s) + one `CLEANUP_LIMIT` (60 s). A signal that
  arrives while bash runs a foreground command (the import, the check, `simctl boot`) is handled when that command
  ends, as today: the limit covers the cleanup, not the time before it starts.

### C. `--device all` waits for its pass, whatever comes (`snapshot-gallery.sh`)

`all_signal` loses `ALL_T0` and the "stopped by a second signal" branch. On the first signal it runs
`trap '' INT TERM HUP`, sends TERM to the running pass, waits for it (the pass's cleanup is bounded by B),
`forget_holder`, and exits with the first signal's status. The pass started before any signal, so it keeps its own
traps. The wait is as long as the pass takes to reach and finish its cleanup (see the worst case in B). The comment above (`:181-186`) says so.

### D. Duplicate slugs are a whole-gallery rule (`preview-gallery.py`)

In `check_gallery`, the two lines that report duplicates (`:599-601`) move above the `if only is not None:` block
(`:593`) and read the whole manifest; `slugs` is computed again after the narrowing for the rules below. The full
check (`only=None`) is unchanged.

### E. Comments and the skill

- Script header (`:34-56`) and the comment in `cleanup` (`:415-418`): the cleanup ignores every INT, TERM and HUP
  once started; each of its steps has a limit (`XFRACTAL_SNAPSHOT_CLEANUP_LIMIT`, 60 s).
- `.claude/skills/preview-gallery/SKILL.md`: remove the four "Not yet in xFractal's script (issue #27)" passages
  (`:88-91`, `:138-139`, `:190-191`, `:398-399`), replacing the first and third with what the script now does (every
  signal ignored during the cleanup; the limit and its variable).
- Earlier plans (`planning/issue-20-plan.md`, `issue-24-plan.md`, `gallery-shared-rules-plan.md`) record what was
  decided then: not edited.

## Alternatives rejected

- **An empty handler (`trap : INT TERM HUP`)**: the cleanup's own commands would still die on a signal to the group.
- **`/usr/bin/timeout` or `perl -e 'alarm …; exec'`** for the limit: neither bounds a shell function
  (`shutdown_ours`), and `timeout` is not on every macOS a contributor may have.
- **`set -m` for the process group**: changes job control for the whole cleanup in bash 3.2; the helper's new
  session gives the group without it.
- **Walking the process tree (`pgrep -P`) and killing each pid** (revision 1): a child started between the listing
  and the kill is missed.
- **`shutdown_ours &` in a subshell**: not a group of its own, so a hung `simctl` below it would outlive the kill.
- **Reusing `KILL_GRACE` as the limit**: 10 s cuts a healthy simulator shutdown short (and the tests run it at 1 s
  with a 4 s slow release).
- **Bounding the tracked child's tree too** (a `buildlock` killed at the grace leaves its `xcodebuild`): not in the
  issue; today's behaviour is kept.

## Test plan

Red first: each new case fails on today's script for the reason given, then passes.

`scripts/test_snapshot_gallery.sh`. Stub changes: the `simpool release` stub touches `$TMPDIR/released` when it
ends; with `STUB_RELEASE_GATE` it touches `releasing`, then waits (20 s at most) for the file `$TMPDIR/release.go`
before it ends; with `STUB_RELEASE_HANG` it writes its pid to `$TMPDIR/release.pid`, starts a `sleep 60` child whose
pid goes to `$TMPDIR/release-child.pid`, ignores TERM and loops. In cases 3-5 the 6 s start when that pid file
appears, and the test polls up to 2 s more for the child to be gone (the helper reaps only the group's leader). The `simctl shutdown` stub has the same three
(`STUB_SHUTDOWN_GATE` with `shutting-down` and `shutdown.go`, `STUB_SHUTDOWN_HANG` with `shutdown.pid` and
`shutdown-child.pid`); `setup` unsets the new variables. No new case depends on a sleep racing a stub: each sends its
late signals, checks, then opens the gate. Where it stays readable the cases extend the existing helpers
(`lock_kept_through_cleanup`, `pool_all_signalled`) with a parameter instead of copying them.

1. `cleanup_ignores_later_signals` (replaces `cleanup_second_repeat`; pool). The run is started in its own process
   group (as `lock_kept_through_cleanup`), blocked in the test, with `STUB_RELEASE_GATE`. TERM to the holder; once
   `releasing` exists, sleep 2.5 s (past today's 2 s); then HUP to the whole group and TERM to the script's pid (from
   the lock file); 0.5 s later: the run is still alive, `released` does not exist, the lock is held, no "cleanup
   stopped" in the output. Then `release.go`: the run ends, exit 143, `released` exists, the lock is free, the holder
   line empty. Red today: after the late signals the run is over ("cleanup stopped" printed) and the release stub
   was killed by the group's HUP.
2. `cleanup_ignores_later_signals_fallback`. The same with no pool and `STUB_SHUTDOWN_GATE`, first signal INT:
   still alive and the simulator still Booted after the late signals; after `shutdown.go`, exit 130, state Shutdown,
   marker removed. Red today: the cleanup is stopped, the marker stays and the simulator stays Booted.
3. `cleanup_release_hangs` (pool, `STUB_RELEASE_HANG`, `XFRACTAL_SNAPSHOT_CLEANUP_LIMIT=1`, a run that otherwise
   succeeds, no signal). Expects: the run ends within 6 s, exit 1, the "was not given back within 1 s" line, the hung
   release and its child both dead (the group kill), the lock free. Red today: the run never ends (the test stops
   waiting at 6 s, then kills the run and the stubs by their recorded pids).
4. `cleanup_release_hangs_after_term`. The same, blocked in the test and ended by a TERM sent to the script's pid
   alone (from the lock file; the holder gets no signal, so the status is the script's own). Expects: ends within
   6 s, the "was not given back" line, exit 143 (the first signal decides, not the failed step). Red today: never ends.
5. `cleanup_shutdown_hangs` (fallback, `STUB_SHUTDOWN_HANG`, limit 1, no signal). Expects: ends within 6 s, exit 1,
   the "did not finish within 1 s" line, marker kept, the hung `simctl` and its child dead. Red today: never ends.
6. `pool_all_signalled_repeat` (`--device all`, the iPad pass blocked in its test, `STUB_RELEASE_GATE`; the iPhone
   pass's release is let through by a `release.go` that the test removes, with `releasing` and `released`, once the
   iPad's test blocks). TERM to the holder; once `releasing` exists again, sleep 2.5 s, then TERM and HUP to the
   holder alone (it passes each on to the `--device all` run only, so the pass's own cleanup is not what is tested);
   0.5 s later: the run is still alive, the lock held, no "stopped by a second signal". Then `release.go`: exit 143,
   `released` exists, lease order `acquire:iphone release acquire:ipad release`, lock free, holder line empty.
   Red today: the run is over and the lock free while the iPad's release is still waiting at its gate.
7. `cleanup_limit_refused`: `XFRACTAL_SNAPSHOT_CLEANUP_LIMIT=bad` (then `0`, `inf`): exit 2, the message, nothing
   leased, built or booted. Red today: the run goes ahead.
8. Unchanged and still green: every `signalled_*`, `pool_signalled_*`, `pool_all_signalled_*`,
   `lock_kept_through_cleanup*`, `*_ignoring_term`, `failed_shutdown`, `failed_final_shutdown`, `keep_booted` case
   (`KILL_GRACE=1` in `setup`; the default limit of 60 s is far above the 4 s slow release). The seven new names join
   `ALL`/`POOL_CASES`; `cleanup_second_repeat` leaves them.

`scripts/test_preview_gallery.py`, `PartialCheckTests`:

9. `test_a_duplicate_slug_among_the_other_scenarios_fails`: a gallery imported with `MANIFEST` plus a second
   `zeta-screen` (as `CheckTests.test_duplicate_slug`), then `--check --only mid`: exit 1, `duplicate slug:
   zeta-screen`. Red today: exit 0. `CheckTests.test_duplicate_slug` (full check) stays as it is.

No simulator, no `xcodebuild`, no gallery render: nothing on screen changes, and the stub tests cover every changed
line. Landing command (the two script suites that exercise the change, then the Mac tests `AGENTS.md` asks for
before any commit, which the change cannot reach but which gate every landing):

```sh
scripts/test_snapshot_gallery.sh && python3 -m unittest discover -s scripts -p 'test_preview_gallery.py' && bash -n scripts/snapshot-gallery.sh && \
buildlock --folder "$PWD/.build/DerivedData" -- xcodebuild test -project xFractal.xcodeproj -scheme xFractal-MAS -configuration Debug -destination 'platform=macOS' -derivedDataPath "$PWD/.build/DerivedData"
```

## Invariants

- Pure logic in `FractalMath.swift`/`FractalState.swift`, platform-agnostic math, bundle ID, scheme names, no
  `#Preview`, the project file, `docs/appcast.xml`: not applicable (no app code or project change).
- 75 is the gallery lock's status alone: holds (the cleanup still maps 75 to 1; a step at its limit returns 124,
  reported as 1).
- The lock is released last and no child inherits it: holds; C closes the one path that freed it early.
- Only processes this script started are ever killed: holds (the helper kills the one process group it created).
- Never boots, shuts down or erases a pool simulator: holds (B changes how long the cleanup waits, not what it calls).

## Risks and rollout

- Scripts and docs only; public-repo hygiene: no path, name or id added.
- A cleanup can no longer be interrupted. Once started, its length is bounded (70 s at worst by default); `kill -KILL` on the
  script still works and the holder then frees the lock within a second (`lock_freed_on_kill`, unchanged).
- A real `simpool release` or simulator shutdown slower than 60 s would be killed and the run reported failed
  (exit 1); the pool reclaims the lease of a dead pid, and `--shutdown` finishes a kept marker.
- A signal while bash runs a foreground command outside the cleanup (the import, the check) is still handled when
  that command ends: unchanged.

## Decisions taken

- `--device all` follows the same rule (C): the issue names only `cleanup`, the shared rule covers the whole script.
- The limit is its own variable, 60 s per step, not `KILL_GRACE` (reason in B).
- A release or shutdown that fails or hits its limit ends a run that no signal ended with 1 (today's behaviour);
  after a signal the status stays the signal's (the shared rule; today such a run exits 1 unless the holder got the
  signal too).
- The fallback's bounded shutdown is the script's own `--shutdown`, not a second copy of the logic.
- The tracked child is still killed alone, not with its tree (today's behaviour; not in the issue).
- Earlier plans are not rewritten.

## Decision left open for Jean

None.

## Steps

1. **The cleanup always finishes** — A, B and C in `scripts/snapshot-gallery.sh`, with test cases 1-7 written first
   and red, then green with case 8; header and cleanup comments (E, script part).
2. **Duplicate slugs in a partial check, and the skill** — D with test 9 written first and red; the four passages of
   `.claude/skills/preview-gallery/SKILL.md` (E).
