# Self-build friction from the SKILL-TICKET proof

**Triage 2026-12-12 (v0.21.0 plan in `docs/PROGRESS.md`):** Items 1 (16 skill specs on `app: cli`) and 2 (STALE-MAIN, v0.19) are done; items 3 (PROOF-SCOPE) and 4 (SKILL-WORDING) go into v0.21.0.

**Closed 2026-12-20 (proposals audit). Item 1 done another way (skill specs set to `app: cli`, 2026-12-12); item 2 shipped (STALE-MAIN, v0.19.0); item 3 shipped (PROOF-SCOPE, v0.21.0); item 4 shipped (SKILL-WORDING, v0.21.0).**

**Earlier status (closed, see the line above): proposed 2026-12-06.** Source: the self-build proof
(`docs/research/proof-skill-ticket-2026-12-06.md`). Already fixed without
an AC change: lost task reviews (`fix/task-reviews-kept`, CLI-FINDINGS-AC05)
and the E501 lint miss. The items below change approved ACs or config, so
they need the owner (D0034).

## 1. Skill specs name an app that does not exist

All 13 `SKILL-*` specs say `app: plugin`; `.specone/config.toml` has only
`cli` and `action`. `context` warns `app_unknown`, but `validate` reports
nothing, so verify finds no test, lint or typecheck command.

- **Recommended:** add `[[apps]] name = "plugin", path = "plugin"` with
  `test = "make test"`, `lint = "make lint"`, `typecheck = "make typecheck"`
  (config only, no AC change). Then drop `test: make test` from SKILL-TICKET.
- **Also:** `validate` warns `app_unknown` for a spec whose `app` is not in
  `[[apps]]` (new warning in CLI-VALIDATE-AC01).

## 2. A stale main branch gives the wrong base without a warning

`findings scope`, `map --fill` and verify's spec sync use the merge base
with local `main`. With `main` behind (here its upstream was gone), the base
pulled in ~130 unrelated files, and `map --fill` wrote them into the spec.

- **Recommended:** when local `main` is behind its upstream, or has no
  upstream, `findings scope` and `map --fill` add a `base_warning`, and
  `map --fill` writes nothing and exits 1 unless `--base` is given
  (CLI-MAP-AC05, CLI-WORKFLOW-AC08).
- **Simpler alternative:** document `git fetch` + updating `main` before a
  build in `docs/troubleshooting.md` (no AC change).

## 3. Uncommitted user files enter the end-review diff

`findings scope` diffs the base against the working tree, so the user's
unrelated uncommitted edits reach the reviewers and keep `reuse` false.

- **Recommended:** the end-review scope diffs `base..HEAD` (committed work
  only), as the task scope already does; uncommitted paths are listed in a
  `dirty_paths` field for the skill to mention (CLI-WORKFLOW-AC08).

## 4. Approval does not cover Requirements

The approval hash covers only the AC sections (`approve.py:105-116`).
SKILL-TICKET's Requirements said "non-scalar" while AC02 said "list"; the
gap became findings F1/F2.

- **Recommended:** keep the hash on ACs only (small edits to prose stay
  cheap); add a spec-review checklist line: "every Requirement is covered
  by an AC's Given/Then". No CLI change.

## Decision needed

Approve, change or drop each item.
