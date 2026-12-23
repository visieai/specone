# Design: AC03 checks that the hook does no waiting work (SECRET-GUARD)

## Host plan

None.

## Approach

Amended AC03 (owner decision 2026-12-23) replaces the one-second limit with
"it does not wait: it reads only the hook input and starts no network call or
other process". The hook already behaves this way, so only the tests change.

`plugin/cli/tests/test_guard.py`: `test_SECRET_GUARD_AC03_fast` (a wall-clock
limit) becomes `test_SECRET_GUARD_AC03_does_no_waiting_work`. It runs
`guard.hook_main` in-process on the AC03 inputs (non-secret file tools, plain
Bash commands, bad input) with every way to wait patched to fail: opening or
listing files (`open`, `io.open`, `os.open`, `os.scandir`, `os.listdir`),
starting a process (`subprocess.Popen`, `os.system`, `os.popen`, `os.fork`,
`os.posix_spawn*`, `os.exec*`), network (`socket.socket`,
`socket.create_connection`, `socket.getaddrinfo`) and `time.sleep`. It checks
none was called, the exit code is 0, nothing is printed and all of stdin was
read. The `assertLess(elapsed, 1)` checks in `LongCommandAC03Test` go; their
allow and deny checks stay, and `only_candidate_words_checked` keeps the
counted (not timed) guard against slow scans.

Rejected: a larger time limit (a busy machine can still trip it).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/tests/test_guard.py | no-waiting-work test; no wall-clock limits | SECRET-GUARD-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| unittest.mock.patch | Python 3.11+ stdlib | already used in test_guard.py |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for amended SECRET-GUARD-AC03: no waiting work, no wall-clock limit (covers: SECRET-GUARD-AC03; reuse: call (plugin/cli/tests/test_guard.py:55))
- [x] 1.2 SECRET-GUARD-AC01, SECRET-GUARD-AC02, SECRET-GUARD-AC04 and SECRET-GUARD-AC05 are unchanged; their built code and tests stay as they are (covers: SECRET-GUARD-AC01, SECRET-GUARD-AC02, SECRET-GUARD-AC04, SECRET-GUARD-AC05; new pattern: none, no change)
