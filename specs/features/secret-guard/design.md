# Design: amended AC01, AC03 and AC04 follow SECRET-LIST (SECRET-GUARD)

## Host plan

None.

## Approach

SECRET-LIST (owner scope 2026-12-23) amended AC01 (the secret list has name,
path and folder patterns and the project's `[secrets] files`), AC03 (the hook
reads the hook input and the project's `.specone/config.toml` only) and AC04
(deny rules for path, folder and anchored patterns and the added entries).
SECRET-LIST builds the code (`secrets.py`, `guard.py`, `init.py`); this spec
brings its own tests in line with the amended text.

`plugin/cli/tests/test_guard.py`:
- AC01: file tools are refused for a path pattern (`deploy/.kube/config`), a
  folder pattern (`~/.ssh/config`) and a `[secrets] files` entry (`certs/a.crt`
  in a project whose config adds `certs/`).
- AC03: `test_SECRET_GUARD_AC03_does_no_waiting_work` allows exactly one read,
  the project's `.specone/config.toml` (through `os.open`), and still fails on
  any other open, listing, process, network call or sleep, also for a Bash
  call with `specone ... --force` words (the command names are a constant, no
  source file is read).
- AC04: the rules for the 27 patterns in their forms (`Read(**/.kube/config)`,
  `Read(**/.ssh/**)`), plus a `[secrets] files` entry's rule.

Rejected: leaving the old 24-rule count in place (the amended AC names the new
forms).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/tests/test_guard.py | amended AC01, AC03 and AC04 checks | SECRET-GUARD-AC01, SECRET-GUARD-AC03, SECRET-GUARD-AC04 |
| plugin/cli/tests/test_init.py | AC04 rule list | SECRET-GUARD-AC04 |
| plugin/cli/src/specone/guard.py | built by SECRET-LIST (hook reads only the config file) | SECRET-GUARD-AC01, SECRET-GUARD-AC03 |
| plugin/cli/src/specone/init.py | built by SECRET-LIST (deny rule forms) | SECRET-GUARD-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| unittest.mock.patch | Python 3.11+ stdlib | already used in test_guard.py |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for amended SECRET-GUARD-AC01, SECRET-GUARD-AC03 and SECRET-GUARD-AC04 (covers: SECRET-GUARD-AC01, SECRET-GUARD-AC03, SECRET-GUARD-AC04; reuse: call (plugin/cli/tests/test_guard.py:55))
- [ ] 1.2 The code comes from SECRET-LIST tasks 2.1, 2.3 and 2.5; this task only checks the green run (covers: SECRET-GUARD-AC01, SECRET-GUARD-AC03, SECRET-GUARD-AC04; new pattern: none, no own code change)
- [x] 1.3 SECRET-GUARD-AC02 and SECRET-GUARD-AC05 are unchanged; their built code and tests stay as they are (covers: SECRET-GUARD-AC02, SECRET-GUARD-AC05; new pattern: none, no change)
