# A moving `v0` tag for the review Action

**Rejected by the owner 2026-12-20: published tags never move, and the `release-tags` ruleset now refuses tag updates. Users pin a release tag or a commit SHA.**

**Earlier status (rejected, see the line above): proposed 2026-12-08 (owner: "add the moving tag as a proposal").**
Decide at the next checkpoint (D0034).

## Problem

The review Action is used as `visieai/specone/review@v0.15.0` or with a
full commit SHA. Users who want new releases must change the line by hand,
or rely on their own Dependabot to open a pull request for each release.
Many GitHub Actions also publish a moving major tag (`v4`, `v1`): it always
points to the newest release of that major version, so `@v4` gets fixes and
features without breaking changes. specone has no such tag.

## Proposal

1. The release workflow moves a `v0` tag to the release commit after the
   GitHub Release is created (at 1.x the same would apply to `v1`).
2. Docs show three ways, in this order: a full commit SHA (strictest), a
   release tag such as `@v0.15.0` (exact), and `@v0` (follows releases).
3. A test checks the workflow step and that it only runs after a
   successful release from `main` (RELEASE-GUARD).

## Trade-offs

- **For:** the usual GitHub Actions convention; users get fixes without
  edits; fewer Dependabot pull requests for them.
- **Against:** a moving tag is a supply-chain risk. If the release process
  or a maintainer account is compromised, every `@v0` user runs the new
  code at once; GitHub's hardening guide recommends a full SHA for
  third-party actions. Within 0.x, a minor release may still change beta
  parts (D0053), so `@v0` is less stable than `@v1` would be.
- The CLI and plugin installs are not affected: they already have `#dist`
  / `@dist` for "always newest".

## Recommendation

Accept it, but keep the full SHA as the documented default for teams with
a strict supply-chain policy, and add the `v*` tag rule first (RELEASE-GUARD
follow-up), so only the owner can move tags.

## Size

Small: one workflow step, one test, three doc lines. One spec, quick lane.
