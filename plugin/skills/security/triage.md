# Security triage plan

Read by `/specone:security` step 5 with 2 or more eligible items: the listed
findings and advisories, without stored waivers and items outside the scan
scope. Zero or one eligible item keeps step 5 as written. The plan is text,
also when the AskUserQuestion tool is present; ask any other question by
`${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md`: the AskUserQuestion tool when it is present,
else lettered text.

Here `${CLAUDE_PLUGIN_ROOT}` is `../..` from this file's folder.

## The plan

Show one numbered plan. List each eligible ID exactly once, with its shown
severity and one decision:

- **Fix**, with how (its step 5 `Fix:` line).
- **Later**: it stays open, no waiver; step 9 gives its fix command.
- **Report-only waiver**: the reason "Accepted risk" or "Not used or not
  reachable", a short justification from the finding, and its effect: "kept
  in this run's report only".

A grouped row names every advisory ID and F-number in it. The Fix rows are
exactly the recommended set of step 5. Always recommend Fix for critical,
high and unknown items. Below the rows, show the prerequisites (a clean
tree; step 6 (`fix.md`) still asks the upgrade plan, major, transitive and no-fix
questions), ask "Go ahead with this plan?" and end with `` Next: `yes` ``:

```text
1. F1 high app/views.py:40: Fix: escape the name.
2. F2 low app/debug.py:12: Later (stays open).
3. F3 low app/dev.py:8: Report-only waiver, Accepted risk: runs only locally.
The working tree must be clean first.
Go ahead with this plan? Reply `yes`, `yes, but fix F2`, or `F2: fix`.
Next: `yes`
```

A plan too long for one reply is split into disjoint batches that together
name every eligible ID once, each asked on its own; a reply applies only to
that batch's IDs.

## Which plan a reply answers

Only the latest complete plan shown, for the same scan, the same IDs and the
same item details, can be accepted: compare the IDs on its rows with the
eligible set. An omitted or repeated ID, a plan cut off, a question asked
after it, a changed item or a new scan voids the consent: show a fresh
complete plan. Never act on an item the owner did not see.

## Reading the reply

- `yes` (`y`, `ok`, `go ahead`) accepts the plan as shown.
- `yes, but fix F2` (or `yes, but F2: later`) changes the named rows and
  accepts the rest.
- Row changes without a yes (`F2: fix`): change only those rows, show the
  revised complete plan and ask again; act on nothing yet.
- `no`: run nothing; every item stays open.
- An unknown, repeated or conflicting answer: act on nothing and re-ask once
  as ${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md says (CLEAR-QUESTIONS-AC03). Never guess an ID.

## Waivers from the plan

- Later creates no waiver.
- A report-only waiver keeps its label and short justification, or the
  owner's typed reason word for word; `by` is `git config user.name`.
- A critical, high or unknown item is waived only when the owner names its ID
  and a waiver reason (`yes, but F2: accepted risk`). A plain `yes`, leaving
  it out or a failed fix never waives it; it stays open.
- Only waivers in a confirmed plan go into this run's report. A plan reply
  never stores a waiver: step 9 shows the owner's separate command to keep
  one for 30 days.

## What the plan does not approve

A yes starts the Fix rows only. It never approves installing a package, a
major or transitive upgrade, a no-fix choice (`replace`, `mitigate`,
`waive`), an owner command or a push: step 6 (`fix.md`) asks each as before, with its
own typed reason on `waive`.
