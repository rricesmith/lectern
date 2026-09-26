# Backlog

Known follow-ups from the P1 reviews, not yet scheduled. Newest phase first. Each item names where the
problem is and the proposed fix. Promote an item into a phase plan when it is picked up.

## From the P1 final review (2026-09-25)

### Thread panel (web/threads.js)
- **Restored reply match is header-only.** Headers repeat ("General comment", two paragraph-level
  comments on the same paragraph). After archiving shifts thread ids, restored text can still land on a
  different thread that shares the header. Also store the first entry's first ~80 characters and
  compare both; optionally, on an id mismatch, restore into the unique same-item card whose header and
  first entry match instead of showing an unsent notice.
- **`navigatingAfterWrite` never resets** if the user stops the reload in the few milliseconds before it
  commits; closing the tab afterwards would not warn. Reset it on a short timer.
- **Old-format stored replies** (plain text, from before the header-matched format) fail `JSON.parse`
  and are skipped silently. Show them as unsent notices instead.

### End-to-end check (tests/browser/check.js)
- **`evaluate()` retry can hide a one-off navigation.** It retries once on CDP "navigated or closed"
  errors, which absorbs a single unexpected reload and can run a clicking expression twice. Print
  `RETRY <check>: <reason>` for every retry and count retries in the summary; better, allow retries
  only straight after a navigation the harness started. Root cause of the flake is still unknown.
- **Listeners leak between checks.** `withDialogWatch` and `loadAndPrepare` register `cdp.on(...)`
  listeners that are never removed, so every dialog after check (u) is silently accepted by stale
  watchers. Add listener removal.
- **Check (r) leaves its typed reply in sessionStorage** for the rest of the run (this is what made (x)
  fail on a real project before its assertion was narrowed). Have (r) click Cancel when done.

### Write path (safewrite.py, threads/store.py)
- `_unlink_with_retry`'s warning spells the tool name literally; use `NAME`.
- An `OSError` other than `PermissionError` raised inside the unlink `finally` can mask the original
  exception.
- Narrow race: a refused writer's new-directory cleanup can remove a directory a concurrent valid
  writer just created, before it opens its lock file → an unnamed 500. Retry the lock open after
  re-creating the directory on `FileNotFoundError`.
- Consider OS-level locks (`msvcrt.locking` / `fcntl.flock`) instead of the lock file: released
  automatically when a process dies, so no staleness guess (and no two-waiter race on a crashed
  writer's lock).

### Config and matching
- `_glob_regex` (create-vs-live check) is case-sensitive and treats `\` literally, unlike `Path.glob`
  on Windows. A config differing only in case or using backslashes could get a false "could never find"
  error.
- `documents.py`: `RE_H1` and `split_sections` are not fence-aware (a `## ` inside a fenced block in a
  draft is treated as a heading).

### CLI and docs
- CLI errors are plain text even under `--json`; agents may want JSON errors (revisit in P2).
- `init` branch "config absent, guide present" is untested.

### Before publishing the repo
- `docs/plans/2026-09-24-p1-core-and-reviewer.md` Tasks 18–21 still describe the first adopting
  project's structure (section and file names, counts). Move those tasks into the adopting project's
  own docs (its adoption spec already lives there) rather than fictionalising them.
- Choose the final name (a `lectern` package already exists on PyPI).
