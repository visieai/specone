# specone roadmap

Phases run in order. Each step ends with tests (referencing AC IDs) and an
update to `docs/PROGRESS.md`. The working rhythm is in
[CLAUDE.md](../CLAUDE.md) ("How we work", item 2).

## Phase 0: Setup

| Step | Content |
|---|---|
| 0.1 | Repo: `specone` (local for now, D0009); common knowledge ships inside specone as plain files (D0035, replacing the earlier `specone-knowledge-common` submodule) |
| 0.2 | Decisions recorded, `PROJECT_BRIEF.md`, this roadmap |
| 0.3 | Repo setup: Python CLI package, tests, lint and type check, CI, `CLAUDE.md`, templates |
| 0.4 | specone's own specs for every Phase 1 feature, plus a strict spec review |

**Exit:** the repo builds and tests in CI; Phase 1 ACs are approved by the
product owner.

## Phase 1: MVP (one idea to verified code, single app, sequential)

**Status (2026-12-07):** Steps 1.1 to 1.8 are done. Released: v0.1.0 (the
paid eval re-run was skipped, D0043); v0.2.0 (per-spec files in the spec
folder, D0045); v0.3.0 (agents follow conventions.md; spec-reviewer rename,
D0046); v0.4.0 (secret files enforced in Claude Code; portable command
names); v0.5.0 (faster specone, D0047); v0.6.0 (`po_review` renamed
`spec_review`; contract and troubleshooting pages, D0048); v0.7.0 (security
and standards review fixes); v0.8.0 (feat/ and fix/ branches; smaller spec
skill; contract tests); v0.9.0 (ticket reference; one `check` command,
D0050); v0.10.0 (proof integrity part 1, D0051; the first stable release,
D0053 and D0054; Windows and macOS CI); v0.11.0 (proof integrity part 2: test commands and config covered, D0051); v0.12.0 (part 3: an empty review cannot close findings, D0051); v0.13.0 (part 4: `--no-behavior-change` replaces `--force` in fix steps, D0051); v0.14.0 (part 5: only the owner approves, waives, accepts or forces; a secret-safe verify diff; only this build's tasks need task reviews; gate G1 done); v0.15.0 (hardening: the last review findings closed, a renamed secret stays out of review diffs; frontend-ready: a missing UI test runner found early, UI ACs as checkable behaviour, clear JS load errors). Next is the release plan and its gates
(`docs/proposals/2026-12-06-release-plan.md`, D0052); stable releases are in D0053, and D0054 makes every documented part stable. The table keeps each step as it was
planned: commands it names that were later removed or renamed
(`/specone:validate`, `/specone:build`, `/specone:secure`) are history;
the current user commands are in
[D0040](decisions/0040-owner-plan-2026-12-02.md).

Includes the quick lane for small changes (D0017). The pilot
schedule is in [D0018](decisions/0018-early-pilot.md).
After Steps 1.2 and 1.3, focus moved to the code review product for a
while ([D0033](decisions/0033-code-review-product-next.md), later changed
by [D0038](decisions/0038-review-is-free-and-in-specone.md)); Steps 1.4 to
1.7 followed, with their specs revised at each step with owner approval
(D0031 item 4).

| Step | Content |
|---|---|
| 1.1 | `specone validate`: spec format, unique AC IDs, every AC has a test, no test refers to an unknown AC; JSON schema in `docs/cli-json.md` |
| 1.2 | `specone state`, `specone approve`, `specone testrun`: state machine, guards, transition log, locking; `specone new`, `specone status` |
| 1.3 | `specone init` and `specone stack detect` for Python (first) and Node: config, knowledge base, launcher, `stack.md` with the source file for each value; copies any missing common knowledge starter file (D0035) |
| 1.4 | Check official docs for Agent Skills / `AGENTS.md` support across tools (D0014) and for the Claude Code plugin format. Portable skills plus the Claude Code plugin and marketplace file, with `/specone:init` and `/specone:status`; the CLI ships inside the plugin; `specone init --tools` places skills for other tools; install eval: first `/specone:spec` within 5 minutes and 3 commands (D0020); `specone adopt` (read specs from other spec tools) and the first integrations with host tools, chosen by the owner at this step (D0031 item 2); `make dist` builds the slim `dist` branch (D0029) |
| 1.5 | `/specone:spec` with interview in the main session and a read-only `spec-reviewer` agent; `/specone:validate`. Evals: ACs have IDs and are testable; a vague idea produces questions |
| 1.6 | Internal skills, one at a time, each with an eval: a thin plan that defers to the host's plan when one exists (basic version check), a thin implement that follows that plan (red/green recorded; separate test-writer and implementer only without a host plan; D0031 item 3), review (spec-compliance and security), verify, done (with knowledge-curator). Then `/specone:build`, which runs them in order; `/specone:fix` (quick lane); `/specone:secure` (full-project code scan plus dependency vulnerabilities via `specone audit` and OSV; no spec needed; D0019 amendment) |
| 1.7 | First the owner-accepted Phase 1 checkpoint code items (step-1-6-followups, checkpoint Q2-Q4, E2E bugs 4-5). Then end to end on `evals/ab/apps/tasks-web-node` (Node) and `evals/ab/apps/notes-api-py` (Python): a feature such as "Users can mark a task as important", from `/specone:spec` to done. Report every question asked and whether it was needed. Then, with the product owner's approval, a pilot on the real `pilot backend` project. **1.7b** (Phase 1 exit checkpoint, 2026-12-01): the owner-accepted code items of step-1-7-followups and step-1-7-qa-followups (including the speed work toward 300 ms), then the free network corpus run, the paid agent evals (`--runs 1` first) and the A/B benchmark, then the backend pilot (`/specone:build`, quick lane, new branch, no push) |
| 1.8 | Release v0.1.0 (owner plan 2026-12-02, [D0040](decisions/0040-owner-plan-2026-12-02.md), `docs/PROGRESS.md` sections A to I): rename to specone (D0037), the review Action in `review/` (D0038), install with uv or pipx from git (D0039), the six user commands, the fully agentic flow with a fresh agent per step, the required knowledge step and patterns, the spec format v1, the mass feature corpus, then recheck rounds. Then the paid eval re-run, commit, tag `v0.1.0` and push; after the push, PROGRESS section I |

### Phase 1 specs by step (build in this order; 28 specs, 115 ACs, approved together at the end of Phase 0)

| Step | Specs (folder `specs/features/<lowercase id>/`) |
|---|---|
| 1.1 | CLI-CORE, CLI-PROJECT, CLI-VALIDATE, CLI-TRACE |
| 1.2 | CLI-STATE, CLI-FINDINGS, CLI-APPROVE, CLI-WORKFLOW, CLI-METRICS, CLI-CONTEXT |
| 1.3 | CLI-STACK, CLI-INIT; start QA-MASS fixture matrix |
| 1.4 | PLUGIN-BASE, INSTALL-ANY-TOOL, SKILL-INIT, SKILL-HELP |
| 1.4 (host tools) | ADOPT, HOST-SPECKIT, HOST-SUPERPOWERS (drafted 2026-12-01; host tools Spec Kit and Superpowers chosen by the owner; ACs approved 2026-12-01) |
| 1.5 | SKILL-SPEC, SKILL-SPEC-REVIEW |
| 1.6 | SKILL-PLAN, SKILL-IMPLEMENT, SKILL-REVIEW, SKILL-VERIFY, SKILL-DONE, SKILL-BUILD, SKILL-FIX, CLI-AUDIT, SKILL-SECURE |
| 1.7 | QA-MASS complete (corpus, parser fuzz, eval pass rates), end to end, an end-to-end check per supported tool (init, write a spec, validate; scripted where the tool has a CLI; easy-on-every-platform item 5), backend pilot |

**Exit:** the full flow works on the fixtures, evals pass, `specone validate`
passes on this repo. Gates, each defined in its decision: open standards
([D0015](decisions/0015-open-standards.md)), the A/B benchmark
([D0030](decisions/0030-ab-benchmark.md)), mass testing
([D0022](decisions/0022-mass-testing.md)) and the pilot feature
([D0018](decisions/0018-early-pilot.md)). From then on, new
specone features use `/specone:spec`.

## Phase 2: Safety gates

One step each: `specone deps check` → install-blocking hook plus
manifest/lockfile check at verify → full version gate and compatibility
reviewer → `specone conflicts` (code-path overlap, dependency conflicts) plus
agent-based spec and knowledge conflicts → remaining review lenses with a
pluggable lens format (D0011) → stack detection for Go, Java, .NET, PHP,
Ruby, Rust → spec drift warning (D0021).

New Phase 2 specs from the Phase 1 checkpoint (owner, 2026-12-01;
[step-1-6-followups](proposals/2026-12-01-step-1-6-followups.md) items 13
and 34): **CLI-VERIFY** (`specone verify [ids]`: adopt, validate
`--require-tests`, trace and open blockers in one command, use cases 3 and
6) and **CLI-PR** (`specone pr <ID> [--write]`: the deterministic parts of the
change note and `pr.md`). Also later at Phase 2: host plan discovery in
`specone context` (item 2), `[trace] exclude` (item 8), `specone map` paths with
`--root` (item 16).

From the Phase 1 exit checkpoint (owner, 2026-12-01;
[step-1-7-followups](proposals/2026-12-01-step-1-7-followups.md)): a
project summary for `specone metrics` with no action (item 7), the next free
change-note path in CLI-PR (item 15) and the `app_kept` warning in
`specone.adopt/1` (item 21).

Spec splitting and parallel worktrees are dropped (D0031 item 3), and
`/specone:reverse` is "Not for" (D0032).

**Exit:** evals for the dependency gate and version conflict pass on Node
and Python fixtures.

## Phase 3: Teams and proof

Common knowledge workflow (approved updates written to the project's own `.specone/knowledge/common/`, D0035); developer review via GitHub PRs or issues with
resume on approval; all autonomy levels; metrics and
`/specone:status --metrics`; monorepo multi-app support; `specone revert <id> [--task n]` using commit trailers (D0016); docs and a
10-minute tutorial. `specone mcp` (MCP over stdio, stdlib only, D0015) and
a "proven" badge with a per-PR report are planned earlier, for v0.2 (owner
plan 2026-12-02, E.4).

**Exit:** ready for pilot teams.

## Phase 4: Beyond Claude Code

Tool-specific adapters for Codex, Cursor, Copilot and Gemini CLI on top of
the portable skills (D0014): equivalents of subagents and hooks, command
formats, and evals run in each tool, and a drift report of specs not reviewed since their code changed.
Planned with the product owner before starting. The spec-aware PR review
Action already exists: it is free and lives in this repo as `review/`
(D0038); its build history is in
[`docs/review/ROADMAP.md`](review/ROADMAP.md).
