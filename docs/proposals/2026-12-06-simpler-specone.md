# A simpler specone: lessons from a prompt-only setup (for the next checkpoint)

**Closed 2026-12-20 (proposals audit; owner decided the open items). Shipped: 2 (History section), 3 (Files to change lock, REPLAN-GUARD), 5 (`ticket:`), 6 (four stages, D0050), 7 (SKILL-TRIM), 8 (one install in the README). Partly: 1 (Purpose and scenarios in the template). Rejected: the "Where in the code" table of 1, and 4 (hotfix catch-up). Next small batch: 9 (explain `.specone/state/`).**

**Earlier status (closed, see the line above): proposed 2026-12-06; waits for the owner (D0034).** The owner
asked to compare specone with a prompt-only spec-driven setup used in a
private codebase (one shared agent-context git submodule; a spec folder per
ticket; notes kept in the repo; no CLI and no CI check on specs), and to
keep specone "standard and best, no confusion or over-engineering".

## Keep (specone is better here)

- The CLI proves each AC's test failed first and passes now; approved ACs
  are frozen by hash; `specone validate --require-tests` gates CI. A
  status field anyone can edit, with no CI check, gives none of this.
- A pinned submodule (on `dist`) that is updated on purpose. Updating
  agent rules automatically at session start makes runs unreproducible
  and lets the rules change silently: not for specone.
- A deny list is not a permission model: specone never suggests
  allow-all shell rules.

## Adopt (simple, standard)

1. **Plain-language story first, code pointers last.** The spec template
   starts with what the user sees, in plain words, and ends with an
   optional "Where in the code" table. Reviewers who do not know the code
   can read it.
2. **One decision log per spec.** Choices made during the build go to the
   spec's History as dated lines with the reason (already the rule);
   name it clearly in the template so agents use it, instead of a new file.
3. **Every plan task names the files it may touch.** The plan already
   lists files; make "files per task" a rule, and have the review flag a
   change outside them as scope creep.
4. **An honest hotfix path.** `/specone:fix` stays the default; for an
   urgent fix made outside specone, a short catch-up (`/specone:fix` with
   the commit) writes the AC and the test afterwards.
5. **Ticket link.** An optional `ticket:` front-matter field, shown in the
   change note and PR text.

## Simplify (where specone looks heavy)

6. **Fewer visible concepts.** Keep the states in the CLI, but the docs
   and skills talk about four stages users see: draft, approved,
   building, done. The lane stays a detail most users never need.
7. **Smaller skills** (already in v0.8.0): load rarely used sections on
   demand.
8. **One recommended install per tool** in the README; the other paths
   move to `docs/install.md`.
9. **Explain `.specone/state/`:** it holds only local runtime files (locks,
   review diffs, handoff notes, git-ignored); each spec's committed state
   is `state.json` in its folder.

## Not proposed

- Replacing the CLI with prompts, an editable approval field, automatic
  rule updates, or a fixed model ID in settings.
