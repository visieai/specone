# 0017: A quick lane for small changes

- Status: accepted; partly superseded by 0040 (owner plan 2026-12-02, C.1, C.2 and C.4: fresh reviewers in the quick lane, switch to full without asking, the knowledge step always recorded)
- Date: 2026-11-30
- Decided by: product owner

## Context
Running a one-line fix through the full pipeline costs time and tokens and
drives users away. Spec-driven tools usually fail this way.

## Decision
Every spec has a lane, stored in its state file: `full` (default) or `quick`.

A change qualifies for the quick lane when **all** of these hold:
- it adds or changes at most 2 ACs;
- it touches one app;
- it is expected to change about 3 files or fewer;
- it needs no new dependency.

`/fspec:spec` proposes the lane and tells the user which one it picked and
why. The user can switch to `full` at any time before implementation. The
thresholds are configurable (`[quick]` in config).

What the quick lane keeps and skips:

| Step | Full | Quick |
|---|---|---|
| Interview | Yes | Short (only what is missing) |
| Spec with AC IDs, `fspec validate` | Yes | Yes |
| Product-owner agent review | Yes | Skipped |
| Human approval of ACs (`fspec approve`) | Yes | Yes (always) |
| Plan (`design.md`) | Yes | Skipped |
| Failing test first, red/green recorded | Yes | Yes (always) |
| Separate test-writer and implementer | Yes | One agent may do both |
| Review lenses | All for the phase | Spec-compliance and security, inline |
| Verify (tests, lint, types, validate) | Yes | Yes (always) |
| Done (change note, knowledge proposals) | Yes | Change note; knowledge only if something new was learned |

State machine: in the quick lane, `approved → implementing` and
`implementing → verifying` are allowed, and `design.md` is not required.
Every other guard still applies. If during the work the change grows past
the thresholds, fspec stops and proposes switching to `full`. On a yes, a
spec in `implementing` or `verifying` moves back to `approved` with lane
`full` (logged as rework), so planning runs next.

Config (`.fspec/config.toml`):
```toml
[quick]
max_acs = 2
max_apps = 1
max_files = 3
allow_new_dependencies = false
```
