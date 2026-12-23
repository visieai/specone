# Proposal: protect the rules in older specs

Status: accepted into v0.32 (P1 LEGACY-BASELINE, P2 AMENDED-BY). Proposed 2026-12-23, for the owner's next checkpoint. From the
v0.32 framework consistency check.

## P1: One-time baseline approval of the 36 legacy specs

Status: accepted into v0.32 (spec LEGACY-BASELINE).

**Problem.** 36 spec folders under `specs/features/` have no `state.json`
(for example `cli-core`, `cli-state`, `skill-spec`, `plugin-base`). specone
reads them as `draft`. They have no recorded AC hashes, so
`approval_stale` never fires when their ACs change, and `specone amend`
refuses them (it needs `approved` or later). An agent can edit their ACs
with no check.

**Outcome.** A human runs a one-time baseline approval. It records the
approver and the per-AC hashes (`approval.ac_hashes`) for each of the 36
specs. It does not move their state and adds no test runs.

**Measure.** After the baseline, 0 spec folders lack AC hashes. Changing
an AC of one of them makes `specone validate` report `approval_stale`, and
`specone amend` accepts it.

## P2: Show "amended by" next to each AC

Status: accepted into v0.32 (spec AMENDED-BY).

**Problem.** When a later spec changes an AC, the change is only in a
History line of the older spec (for example SKILL-DONE amended by
FLOW-SHIP-AC02). `specone context` and `specone trace` show the AC text
alone. An agent reading the AC can follow the old rule.

**Outcome.** `specone context` and `specone trace` print
`amended by <SPEC-ACnn>` next to each AC that a later spec amends, read
from the History lines. The JSON output gets the same list per AC.

**Measure.** For every History line that names an amending AC, that AC
shows the `amended by` note in `specone context` and `specone trace`
(text and `--json`). A test covers one amended and one plain AC.
