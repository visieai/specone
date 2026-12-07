# Design: specone runs and is tested on Windows and macOS (CLI-WINDOWS)

## Host plan

None.

## Approach

`run_quietly` (secrets.py) reads git's stdout and stderr with `selectors`,
which works only on sockets on Windows (`WinError 10038`). It is rewritten to
read each raw pipe in its own daemon thread with `os.read`, and to wait with
`process.wait(timeout)`; on a timeout the process is killed, waited, and the
threads joined. It still opens no file (raw `os.pipe`, no `open`, no
`os.devnull`), works the same on every OS, and drains both pipes, so large
output cannot block (AC01, AC04).
`.gitattributes` gets `* text=auto eol=lf` before the existing `*.cmd text
eol=crlf` line (AC02). The `os-tests` CI job installs `requirements-dev.txt`
with `--require-hashes` and runs both suites with `python -m unittest` on
Python 3.11 (AC03). Tests that assume POSIX are made portable, or skipped on
Windows with the AC03 reason when they check a POSIX-only thing; tests start
the CLI as `python bin/specone`.
Rejected: a Windows-only branch that keeps `selectors` on POSIX (two code
paths, the Windows one untested on Linux); `subprocess.communicate` (opens
no file either, but its timeout path differs per OS and it buffers in a way
the current code avoided).
Risk: Windows test fixes need several CI rounds, since Windows cannot run
locally.

## Found during the build

Running the whole suite on Windows (AC03) exposed three more Windows bugs,
fixed here because AC03 needs those tests to pass:
- The project launcher used `os.execv`, which on Windows starts a new
  process and exits 0 at once, so a failing command looked like a success
  and setup steps overlapped. `launcher.tmpl` `run()` now waits for the
  CLI there (test: `test_CLI_WINDOWS_AC03_launcher_keeps_exit_code_on_windows`;
  the Spec Kit and fix-skill suites check exit codes through it).
- A timed-out test command killed only `cmd.exe`; `workflow._kill_group`
  now kills the process tree with `taskkill /T` (covered on Windows by
  `test_CLI_WORKFLOW_AC04_timeout_recorded`).
- `specone map` compared the raw current folder (a Windows short name such
  as `RUNNER~1`) with the resolved root and refused normal files; it now
  resolves the current folder only (covered on Windows by the review
  Action's real-specone map tests).

The eval runner (`evals/agent/runner.py`) quotes its setup commands for
`cmd.exe` with its own `_quote`, the same rule as `shell_quote` in the test
helpers: it is a standalone script that cannot import the test package.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/secrets.py | `run_quietly` reads pipes with threads, not `selectors` | CLI-WINDOWS-AC01, CLI-WINDOWS-AC04 |
| .gitattributes | `* text=auto eol=lf`; `*.cmd` keeps CRLF | CLI-WINDOWS-AC02 |
| .github/workflows/ci.yml | `os-tests`: install dev tools with hashes; Python 3.11; both suites | CLI-WINDOWS-AC03 |
| plugin/cli/tests/test_windows.py | new tests for all four ACs | CLI-WINDOWS-AC01, CLI-WINDOWS-AC02, CLI-WINDOWS-AC03, CLI-WINDOWS-AC04 |
| plugin/cli/tests/*.py, review/tests/*.py | portable fixtures (TOML quoting, `python bin/specone`, POSIX-only skips) | CLI-WINDOWS-AC03 |
| docs/install.md | Windows section: tested in CI | CLI-WINDOWS-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (`subprocess`, `threading`, `os.pipe`, `unittest`) | 3.11+ | plugin/cli/pyproject.toml `requires-python` |

## New dependencies

None.

## Tasks

### Phase 1: git runner
- [x] 1.1 Write failing tests in test_windows.py: with `selectors.DefaultSelector` patched to raise `OSError` as on Windows, `git_files` lists a file with spaces and non-ASCII letters by its exact name and `specone validate` gives no `internal error`; git missing gives None; a program running past the timeout is killed and has ended; more than 64 KiB on stdout and stderr is read in full (covers: CLI-WINDOWS-AC01, CLI-WINDOWS-AC04)
- [x] 1.2 Rewrite `run_quietly` with reader threads (covers: CLI-WINDOWS-AC01, CLI-WINDOWS-AC04; reuse: `run_quietly` (plugin/cli/src/specone/secrets.py:240))

### Phase 2: repository and CI
- [x] 2.1 Write failing tests in test_windows.py: `.gitattributes` has `* text=auto eol=lf` and `*.cmd text eol=crlf`; `os-tests` runs on macOS and Windows with Python 3.11, installs `requirements-dev.txt` with `--require-hashes`, and runs both suites with `python -m unittest` (covers: CLI-WINDOWS-AC02, CLI-WINDOWS-AC03)
- [x] 2.2 Edit `.gitattributes` and ci.yml; update docs/install.md (covers: CLI-WINDOWS-AC02, CLI-WINDOWS-AC03; reuse: the `os-tests` job (.github/workflows/ci.yml:39), the `check` job's dev tools install (.github/workflows/ci.yml:34))

### Phase 3: portable tests
- [x] 3.1 Fix the test fixtures the macOS and Windows CI runs show failing, until both jobs pass; POSIX-only checks skipped on Windows with the AC03 reason (covers: CLI-WINDOWS-AC03; reuse: the fixture helpers in plugin/cli/tests/support.py and plugin/cli/tests/git_support.py)
