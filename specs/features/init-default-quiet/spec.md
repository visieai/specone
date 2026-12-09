---
id: INIT-DEFAULT-QUIET
title: Re-running init does not warn about its own default settings
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/init.py, docs/cli-json.md, evals/mass/runner.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [INIT-UNREAD-SETTINGS]
last_reviewed: 2026-12-09
---

# Re-running init does not warn about its own default settings

## Purpose

`specone init` writes `[reviewers] code = "self"` (the stable contract lists
it) and, since INIT-UNREAD-SETTINGS, warns `unread_setting` about that key on
every later run, so a project nobody changed gets a warning about a value init
wrote itself. A setting nothing reads only matters when someone changed it.
This change warns only about values that differ from what init writes.

## Acceptance criteria

### INIT-DEFAULT-QUIET-AC01: init's own value is not warned about

- **Given** a config whose `[reviewers] code` equals the value init writes
  (taken from the same constant or template init uses, so the two cannot
  drift)
- **When** `specone init` runs again
- **Then** it gives no `unread_setting` warning for that key, in text or in
  `--json`

### INIT-DEFAULT-QUIET-AC02: Changed values and the other keys are still warned about

- **Given** a config whose `[reviewers] code` differs in any way (another
  string, other letter case, or not a string), or that holds `autonomy`,
  `[dependencies]` or `[agents] max_failed_attempts` (init writes none of
  these, so they have no default and always warn)
- **When** `specone init` runs again
- **Then** it warns `unread_setting` once for each such key, exactly as before;
  a config with the default `code` plus one changed key gives one warning

## Constraints and non-goals

- **Amends INIT-UNREAD-SETTINGS-AC02** (done spec): there, init warns for any
  `[reviewers] code`; here only for a value other than init's own. The owner's
  approval of this spec is that AC change (D0034).
- The config file is never changed. `docs/cli-json.md` says the warning skips
  init's own default (a test checks that sentence).
- No new dependency.

## History

- 2026-12-09: Created (owner: "draft all" follow-ups after v0.17.0).
- 2026-12-09: Spec review applied: amends INIT-UNREAD-SETTINGS-AC02 (owner approval), one source for the default, type and case rule, only `code` has a default.
- 2026-12-09: Done (full lane); change note changes/2026-12-09-init-default-quiet.md.
