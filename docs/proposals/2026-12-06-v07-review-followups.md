# v0.7 review follow-ups (for the next checkpoint)

**Triage 2026-12-12 (v0.21.0 plan in `docs/PROGRESS.md`):** Items 2 and 3 are done; items 1 and 5 go into v0.21.0 as MINORS-CLEANUP; item 4 was rejected by the owner (low value).

**Closed 2026-12-20 (proposals audit). Shipped: 1 (MINORS-CLEANUP, one git helper), 2 (`specone branch`, v0.8.0), 3 (SKILL-TRIM). Rejected: 4 (owner, 2026-12-12). Item 5: `MultiEdit` stays in the hook matcher; the plan removed it only once the docs confirm the tool is gone.**

**Earlier status (closed, see the line above): proposed 2026-12-06; waits for the owner (D0034).** From the
standards and optimisation review and the security review run for v0.7.0
(`docs/research/validation-v0.7.0.md`). The items that mattered for a
stable release were fixed in v0.7.0; these are optional cleanups.

1. **One git helper.** `workflow.git`, `findings._git_text` and inline
   decoding in `map.py` and `approve.py` do the same job, and the "merge
   base with main or master" loop exists four times (`map` behaves slightly
   differently). One `git_text()` and one `merge_base_main()` in a small
   `gitutil.py` (moved out of `secrets.py`) would remove the copies.
2. **`specone branch <ID>`.** The implement skill tells the model to sort
   `git status` paths and pick between `git switch -c`, `switch` and `-C`.
   That is deterministic and belongs in the CLI (PROJECT_BRIEF section 4).
3. **Smaller prompts.** The largest skills are spec (23 KB), implement
   (17 KB), security, fix, verify and done (11-14 KB each); a full build
   loads about 80 KB. Moving reference sections into supporting files the
   skill reads only when needed would cut tokens on every run.
4. **`specone next` stops at the first match.** It computes every spec's
   next step before picking one; fine at 45 specs, slow at hundreds.
5. **Hook matcher.** `hooks.json` still lists `MultiEdit`; remove it if
   Claude Code no longer has that tool.
