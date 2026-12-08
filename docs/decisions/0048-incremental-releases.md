# 0048: Incremental releases

- Status: accepted (the release-order proposal it changed was removed by D0055)
- Date: 2026-12-06
- Decided by: product owner, at the release-order checkpoint ("not need to
  direct 1 also can be incremental and stable release if all ok do it
  immediately"; "Rename in v0.6"; "Keep it")

## Problem
A release-order proposal grouped the work into fixed releases (v0.6
breaking decisions, v0.7 release engineering, v0.8 release candidate).
Bundles make users wait for finished work.

## Decision
1. **Incremental releases.** Each finished piece of work ships as its own
   0.x release as soon as it is merged and every check passes (CI, `make
   mass`, `specone validate --require-tests`). No fixed bundles. (The
   owner later asked for one release per batch of specs.)
2. **`po_review` becomes `spec_review`** in the next minor release.
   `specone init` rewrites old state files once; no old-name support after
   that (no compatibility layers). The metrics kind `po_finding` and the
   option `--po-finding` follow the same rename.
3. **`[reviewers] spec = "developer"` stays** (teams that need a second
   approver).

## Consequences
- Testing stays lean per release (owner: "not too much test"): CI is the
  gate on every PR.
