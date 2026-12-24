# Spec approval through a GitHub pull request

**Closed 2026-12-20 (proposals audit): shipped in another form. The GitHub review is the source of the approval through `specone approve --pr` (APPROVE-PR, v0.18.0), after `specone approval import` (SPEC-PR-SYNC); local approval stays; HUMAN-ONLY applies. specone does not open the spec pull request itself.**

**Earlier status (closed, see the line above): proposed 2026-12-09 (owner: "yes write the proposal").** Decide at
the next checkpoint (D0034).

**Update 2026-12-09:** the sync design below (workflow + bot commit) was
replaced by the CLI import `specone approval import` (owner decision
2026-12-09, SPEC-PR-SYNC). The rest is kept as history.

## Problem

A spec's ACs are approved with `specone approve <ID>`, run by a human on their
own machine. Teams that already review everything on GitHub want the same
place, people and rules for spec approval: a named reviewer, branch
protection and an audit trail in the pull request. Today a GitHub approval and
a specone approval are separate, and nothing connects them.

## Two gates, kept apart

| Gate | When | Question | Source of truth |
|---|---|---|---|
| Spec approval | before any code | is this what we should build? | `approval` in the spec's `state.json` |
| Code review | after the code | was it built right? | the GitHub pull request review |

A code review must not count as a spec approval: by then the code exists, and
specone's proof is that the ACs were approved before the build. This proposal
only connects the first gate to GitHub.

## Proposal

1. **Spec PR (optional mode).** `specone` can open the spec on its own small
   branch and pull request (`spec/<id-lower>`) once it reaches `spec_review`,
   holding only `spec.md` and its `state.json`.
2. **Who may approve.** The team adds a CODEOWNERS rule for `specs/` and turns
   on "require review from code owners" for that path. GitHub then enforces
   the rules: a human with write access, not the pull request's author.
3. **Sync.** A small workflow runs on `pull_request_review` (state
   `approved`) for spec PRs. It checks out the spec PR's head, checks that the
   reviewed commit is the head commit (so the reviewer saw the exact ACs), and
   runs `specone approve <ID> --by "<reviewer login>"` with a note naming the
   review URL. It commits only `state.json` with a bot identity and the
   trailer `Approved-by: <login> (<review URL>)`, then merges the spec PR.
4. **Build.** The build starts from the merged spec as today; the code pull
   request is reviewed as usual.
5. **Local mode stays.** Teams without spec PRs keep running `specone approve`
   themselves. The HUMAN-ONLY guard still stops agents in both modes.

## Safety

- The workflow needs `contents: write` and `pull-requests: write`, only on the
  spec PR's branch; it never runs code from the pull request (it only reads
  `spec.md`), and it ignores reviews on fork pull requests.
- The AC hash already catches any change after the approval; a push to the
  spec PR after the review makes the workflow refuse (the head commit no
  longer matches the reviewed one).
- `specone validate` treats an approval whose note names a review as a normal
  approval; no new trust in the CLI.

## Open points for the owner

- Mode switch: a `[reviewers] spec = "github"` setting, next to `self` and
  `developer`?
- Whether the spec PR is merged automatically after the sync, or by a human.

## Size

Medium: a workflow file and its tests, a small `specone` command to open the
spec PR (or skill steps using `gh`), docs. Two specs: the sync workflow first,
then the spec PR mode.
