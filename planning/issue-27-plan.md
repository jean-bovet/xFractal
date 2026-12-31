# Issue #27: the gallery script's cleanup always finishes

Revision 1.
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

- One helper, used twice:

  ```sh
  # A cleanup step with a limit: it ignores INT, TERM and HUP like the cleanup, so one that hangs is killed (KILL),
  # with everything it started. 124 = killed at the limit.
  bounded() {   # $1 = seconds, rest = command or function
      local limit="$1" pid rc=0; shift
      "$@" &
      pid=$!
      for _ in $(seq 1 $((limit * 10))); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
      if kill -0 "$pid" 2>/dev/null; then kill_tree "$pid"; wait "$pid" 2>/dev/null || true; return 124; fi
      wait "$pid" || rc=$?
      return "$rc"
  }
  kill_tree() {   # $1 = pid: its descendants first, then itself
      local c
      for c in $(/usr/bin/pgrep -P "$1" 2>/dev/null); do kill_tree "$c"; done
      kill -KILL "$1" 2>/dev/null || true
  }
  ```

  `kill_tree` because `shutdown_ours` is a shell function: in the background it is a subshell whose `simctl` runs
  one or two levels below it (`sim_query` uses `$(…)`); killing the subshell alone would leave a hung `simctl` for
  ever. `/usr/bin/pgrep` by full path, as the lock code uses `/bin/ps` (`:176`): the lifecycle tests stub `pgrep` on
  PATH for the simulator identity. Only processes the step started are killed, by pid.
- The limit: `CLEANUP_LIMIT="${XFRACTAL_SNAPSHOT_CLEANUP_LIMIT:-60}"` seconds, per step. Not
  `XFRACTAL_SNAPSHOT_KILL_GRACE` (10 s): that is the wait before killing a child already told to stop; a real
  simulator shutdown, or a release whose reap shuts idle simulators down, can take longer than 10 s and must not be
  cut. The variable exists for the lifecycle tests (as `KILL_GRACE` does), which set it to 1.
- Pool: `bounded "$CLEANUP_LIMIT" simpool release "$LEASED" --app "$APP_BUNDLE_ID"`. A release that fails or is
  killed at the limit prints one line and sets `status=1`, as a failed release does today. At the limit the line is
  `simulator <udid> was not given back within <n> s (simpool status; the pool takes it back once this run has ended)`
  (the lease is on this script's pid, `--pid $$`, and `simpool` reclaims a dead holder's lease).
- Fallback: `bounded "$CLEANUP_LIMIT" shutdown_ours`. A subshell can remove the marker file and print, so
  `shutdown_ours` itself does not change (the `--shutdown` command still calls it directly, where a signal still
  ends it). At the limit: `simulator shutdown did not finish within <n> s; the marker <path> is kept, run --shutdown`
  and `status=1`, the same outcome as a failed shutdown today (marker kept).
- Not bounded: `cat "$LEASE_OUT"`, `rm -rf "$WORK"`, `forget_holder` (local files, no service behind them).
- The worst case of a cleanup: `KILL_GRACE` (10 s) + one `CLEANUP_LIMIT` (60 s).

### C. `--device all` waits for its pass, whatever comes (`snapshot-gallery.sh`)

`all_signal` loses `ALL_T0` and the "stopped by a second signal" branch. On the first signal it runs
`trap '' INT TERM HUP`, sends TERM to the running pass, waits for it (the pass's cleanup is bounded by B),
`forget_holder`, and exits with the first signal's status. The pass started before any signal, so it keeps its own
traps. The comment above (`:181-186`) says so.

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
- **`set -m` and a process-group kill**: changes job control for the whole cleanup in bash 3.2; the small tree walk
  touches nothing else.
- **Reusing `KILL_GRACE` as the limit**: 10 s cuts a healthy simulator shutdown short (and the tests run it at 1 s
  with a 4 s slow release).
- **Bounding the tracked child's tree too** (a `buildlock` killed at the grace leaves its `xcodebuild`): not in the
  issue; today's behaviour is kept.

## Test plan

Red first: each new case fails on today's script for the reason given, then passes.

`scripts/test_snapshot_gallery.sh` (stub changes: the `simpool release` stub touches `$TMPDIR/released` when it
ends, and with `STUB_RELEASE_HANG` writes its pid to `$TMPDIR/release.pid`, ignores TERM and loops; the `simctl
shutdown` stub with `STUB_SHUTDOWN_SLOW` touches `$TMPDIR/shutting-down` and sleeps 4 s before it changes the state,
and with `STUB_SHUTDOWN_HANG` writes `$TMPDIR/shutdown.pid` and loops; `setup` unsets the new variables):

1. `cleanup_ignores_later_signals` (replaces `cleanup_second_repeat`; pool). The run is started in its own process
   group (as `lock_kept_through_cleanup`), blocked in the test, with `STUB_RELEASE_SLOW`. TERM to the holder; once
   `releasing` exists, sleep 2.5 s; then HUP to the whole group and TERM to the script's pid (from the lock file).
   Expects, read the moment the run ends: `released` exists (the release ran to its end), exit 143, no "cleanup
   stopped" in the output, the lock held until then and free after, the holder line empty.
   Red today: the second signal ends the cleanup at 2.5 s ("cleanup stopped" printed, `released` missing).
2. `cleanup_ignores_later_signals_fallback`. The same with no pool and `STUB_SHUTDOWN_SLOW`, first signal INT:
   expects exit 130, `simctl shutdown <udid>` completed (state Shutdown), marker removed.
   Red today: the cleanup is stopped, the marker stays and the simulator stays Booted.
3. `cleanup_release_hangs` (pool, `STUB_RELEASE_HANG`, `XFRACTAL_SNAPSHOT_CLEANUP_LIMIT=1`, a run that otherwise
   succeeds, no signal). Expects: the run ends within 6 s, exit 1, the "was not given back within 1 s" line, the hung
   release dead (its recorded pid), the lock free. Red today: the run never ends (the test stops waiting at 6 s, then
   kills the run and the stub by their recorded pids).
4. `cleanup_shutdown_hangs` (fallback, `STUB_SHUTDOWN_HANG`, limit 1). Expects: ends within 6 s, exit 1, the "did not
   finish within 1 s" line, marker kept, the hung `simctl` dead (proves `kill_tree` reaches below the subshell).
   Red today: never ends.
5. `pool_all_signalled_repeat` (`--device all`, the iPad pass blocked in its test, `STUB_RELEASE_SLOW`). TERM, then
   2.5 s after `releasing` appears a second TERM and a HUP to the run. Expects: exit 143, `released` exists when the
   run ends, no "stopped by a second signal", lease order `acquire:iphone release acquire:ipad release`, lock free
   and holder line empty. Red today: the parent exits at the second signal, before the pass's release has ended.
6. Unchanged and still green: every `signalled_*`, `pool_signalled_*`, `pool_all_signalled_*`,
   `lock_kept_through_cleanup*`, `*_ignoring_term` case (`KILL_GRACE=1` in `setup`; the default limit of 60 s is far
   above the 4 s slow release). The five new names join `ALL`/`POOL_CASES`; `cleanup_second_repeat` leaves them.

`scripts/test_preview_gallery.py`, `PartialCheckTests`:

7. `test_a_duplicate_slug_among_the_other_scenarios_fails`: a gallery imported with `MANIFEST` plus a second
   `zeta-screen` (as `CheckTests.test_duplicate_slug`), then `--check --only mid`: exit 1, `duplicate slug:
   zeta-screen`. Red today: exit 0. `CheckTests.test_duplicate_slug` (full check) stays as it is.

No simulator, no `xcodebuild`, no gallery render: nothing on screen changes, and the stub tests cover every changed
line. Landing command:

```sh
scripts/test_snapshot_gallery.sh && python3 -m unittest discover -s scripts -p 'test_preview_gallery.py' && bash -n scripts/snapshot-gallery.sh
```

## Invariants

- Pure logic in `FractalMath.swift`/`FractalState.swift`, platform-agnostic math, bundle ID, scheme names, no
  `#Preview`, the project file, `docs/appcast.xml`: not applicable (no app code or project change).
- 75 is the gallery lock's status alone: holds (the cleanup still maps 75 to 1; a step at its limit returns 124,
  reported as 1).
- The lock is released last and no child inherits it: holds; C closes the one path that freed it early.
- Only processes this script started are ever killed, by pid: holds (`kill_tree` walks from the step's own pid).
- Never boots, shuts down or erases a pool simulator: holds (B changes how long the cleanup waits, not what it calls).

## Risks and rollout

- Scripts and docs only; public-repo hygiene: no path, name or id added.
- A cleanup can no longer be interrupted. Its length is bounded (70 s at worst by default); `kill -KILL` on the
  script still works and the holder then frees the lock within a second (`lock_freed_on_kill`, unchanged).
- A real `simpool release` or simulator shutdown slower than 60 s would be killed and the run reported failed
  (exit 1); the pool reclaims the lease of a dead pid, and `--shutdown` finishes a kept marker.
- A signal while bash runs a foreground command outside the cleanup (the import, the check) is still handled when
  that command ends: unchanged.

## Decisions taken

- `--device all` follows the same rule (C): the issue names only `cleanup`, the shared rule covers the whole script.
- The limit is its own variable, 60 s per step, not `KILL_GRACE` (reason in B).
- A release or shutdown that fails or hits its limit ends the run with 1, also after a signal (today's behaviour
  for a failed release; the shared rule is silent). The holder still exits with the signal's status when it received
  the signal.
- The tracked child is still killed alone, not with its tree (today's behaviour; not in the issue).
- Earlier plans are not rewritten.

## Decision left open for Jean

None.

## Steps

1. **The cleanup always finishes** — A, B and C in `scripts/snapshot-gallery.sh`, with test cases 1-5 written first
   and red, then green with case 6; header and cleanup comments (E, script part).
2. **Duplicate slugs in a partial check, and the skill** — D with test 7 written first and red; the four passages of
   `.claude/skills/preview-gallery/SKILL.md` (E).
