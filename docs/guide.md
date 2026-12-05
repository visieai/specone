# Spec-driven development with AI agents

One page on the specone way: what to do, what the agent does, and why it
works. Install first: [README](../README.md#quick-start).

## The idea

An AI agent writes code fast, but "done" from an agent is a claim, not a
proof. Spec-driven development puts a short, approved spec in front of the
code, and specone's CLI checks by code (not by prompt) that the code meets
it:

1. every acceptance criterion (AC) has a test;
2. each test was seen failing before the code, and passes now;
3. nothing ships with an open blocker.

## What you do

```text
/specone:spec Users can reset their password by email
```

You answer a few questions the code cannot answer (each comes with a
recommended answer), then approve the ACs. That is your main job: the ACs
are the contract. Bugs go to `/specone:fix <bug>`. When lost, run
`/specone:status` or `/specone:help`.

## What the agent does

After you approve, the run goes on by itself. It never asks "continue?".
It stops only for:

- questions the code cannot answer (asked once, in one batch);
- your AC approval;
- a finding that needs your choice;
- tests still failing after 3 verify rounds, or another retry limit (3 red
  attempts, 3 green failures);
- anything that would install a package, push or touch secrets.

A stopped run resumes with the same command: `/specone:spec <ID>`.

The steps, each done by a **fresh agent** that starts only from
`specone context <ID>` and returns a short summary:

| Step | What happens |
|---|---|
| Plan | Tasks, each with "reuse: ..." (an existing helper) or "new pattern: <why>" |
| Tests | Tests for each AC; `specone testrun --phase red` records them failing |
| Code | One task at a time until green; a reviewer checks each finished task while the next one starts |
| Review | Two lenses on the whole diff: spec compliance and security |
| Verify | Tests, lint and type check in parallel; every AC traced to a passing test |
| Knowledge | New facts and patterns, each citing a real `file:line` (or "nothing new" with a reason) |
| Done | Change note and PR description; every commit is a Conventional Commit |

A step that grows long writes a handoff note (`specone handoff`) and a
new agent continues, so no agent works from a full, stale context.

## Rules that keep agents honest

- **The ACs are frozen once approved.** A change is a new approval, and
  the spec's History says why.
- **Tests name their AC**, for example `test_PWRESET_AC01_link_sent` or a
  `covers: PWRESET-AC01` comment. That is how `specone validate
  --require-tests` traces them.
- **Red first.** A test run that failed at collection or import (a missing
  module, a syntax error) never counts as red.
- **No invented facts.** Versions come from the project's own files
  (`.specone/knowledge/apps/<app>/stack.md`). Every knowledge line cites
  a real source, and `specone validate` reports one that does not exist.
- **Same problem, same solution.** `.specone/knowledge/common/patterns.md`
  (created by `specone init`; the knowledge step may add an app-level
  `patterns.md` in `.specone/knowledge/apps/<app>/`) says "how we do X
  here", with one canonical `file:line`. The agent gets the patterns that
  match its files, and review flags a duplicated helper or a second way of
  doing a known thing.
- **The CLI decides, the prompt reasons.** State, traces, test results
  and the done guard live in the CLI and in each spec's `state.json`, so any AI
  tool gets the same answer.

## The files

```text
specs/features/<id>/spec.md     # the spec: front matter, ACs, History
.specone/config.toml            # settings
.specone/knowledge/             # stack, patterns and notes, with sources
specs/features/<id>/state.json  # state, approvals, red/green runs (commit it)
```

The spec format is specone's open, versioned format, version 1. It is
documented for any tool to use, but is not a ratified or broadly adopted
industry standard: [spec-format.md](spec-format.md).

## In CI

```yaml
- run: specone validate --require-tests --from-state implementing
```

This fails a pull request when a spec is broken or an approved AC has no
test. The free [review Action](../review/README.md) adds a spec-aware
review of each pull request.

## Already using another spec tool?

Keep it. `specone adopt` gives Spec Kit scenarios and Superpowers plan
tasks stable AC IDs, and `specone validate --require-tests` shows which
have no test. See [install.md](install.md#spec-kit-and-superpowers).
