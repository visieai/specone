# 0048: Incremental releases on the way to 1.0

- Status: accepted (its 1.0 goal retired by D0055)
- Date: 2026-12-06
- Decided by: product owner, at the path-to-1.0 checkpoint ("not need to
  direct 1 also can be incremental and stable release if all ok do it
  immediately"; "Rename in v0.6"; "Keep it")
- Changes: `docs/proposals/2026-12-05-path-to-1.0.md` section 6 (Order)
  and section 1 (the `po_review` and `[reviewers]` items)

## Problem
The path-to-1.0 proposal grouped the work into fixed releases (v0.6
breaking decisions, v0.7 release engineering, v0.8 release candidate).
Bundles make users wait for finished work, and 1.0 is a promise, not a
deadline.

## Decision
1. **Incremental releases.** Each finished piece of work ships as its own
   0.x release as soon as it is merged and every check passes (CI, `make
   mass`, `specone validate --require-tests`). No fixed bundles; the list
   in the proposal is an order of work, not a release plan.
2. **1.0 when ready.** v1.0.0 is tagged when every 1.0 gate in the
   proposal holds; there is no date.
3. **`po_review` becomes `spec_review`** in the next minor release.
   `specone init` rewrites old state files once; no old-name support after
   that (before 1.0, no compatibility layers). The metrics kind
   `po_finding` and the option `--po-finding` follow the same rename.
4. **`[reviewers] spec = "developer"` stays** (teams that need a second
   approver), final for 1.0.

## Consequences
- Testing stays lean per release (owner: "not too much test"): CI is the
  gate on every PR; paid runs only where the proposal names them.
