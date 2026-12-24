# specone: Project Brief

Updated 2026-12-23 (specone v0.32 in progress) · Source of truth for what specone is.
Decisions referenced as (D0001) are in `docs/decisions/`.

## 1. What specone is

specone is the proof layer for spec-driven development (D0031). Other spec
tools guide an AI agent from idea to code by prompt; specone checks by code
what they leave to trust: every acceptance criterion is tested, the tests
failed before the code existed, the code matches the spec, and nothing
ships with an open blocker. It is built on the FeatureSpec method:

- one living spec per feature, in `specs/features/<name>/spec.md`;
- acceptance criteria (ACs) with stable IDs, such as `LOGIN-AC03`, in
  Given/When/Then form;
- every AC linked to at least one test.

specone does seven specific jobs, listed in [USE_CASES.md](USE_CASES.md)
(D0032); anything else is "Not for". Teams that already use Spec Kit or
Superpowers keep their tool: `specone adopt` reads their specs and plans into
specone's AC model without rewriting their files, and thin integrations run
specone's checks inside those tools (`specone adopt`, `specone validate
--require-tests` and `specone trace`, through `/speckit.specone.verify` and
the plugin's Superpowers hook).
The first host tools are Spec Kit and Superpowers (D0031).

For teams with no spec tool there is a lite flow (D0006): `/specone:spec`
does everything (owner plan 2026-12-02, PROGRESS section B). It sets the
project up on first use, brainstorms options when the idea is rough
(D0024), interviews the user, writes and validates the spec, runs a
spec review, warns when the work is too large and gets approval;
then it plans, writes failing tests, codes, reviews, verifies, updates the
knowledge and finishes, each step in a fresh agent (PROGRESS section C).
specone asks only when it needs a decision or an answer. The full command
reference is section 6.

### Getting specone

Install commands are in the [README](../README.md#quick-start) and
[install details](install.md) (decisions
[D0020](decisions/0020-zero-friction-install.md),
[D0029](decisions/0029-slim-dist-branch.md) and
[D0039](decisions/0039-install-with-uv-from-git.md)).

### Principles

Spec-anchored, simplest design that satisfies the ACs, not overwhelming,
grounded, measured: defined in
[D0021](decisions/0021-principles-simple-grounded-spec-anchored.md).

## 2. Goals and non-goals

### Goals
1. **Accuracy over speed.** Every change is traceable: spec → test → code.
2. **The human stays in charge.** specone asks instead of guessing. It never
   installs packages, merges into the base branch, pushes, or changes
   approved ACs without approval.
3. **Simple to use.** A few user commands (see
   [USE_CASES.md](USE_CASES.md)) cover normal use. Internal steps run on
   their own.
4. **The project gets smarter.** A knowledge base (shared and per app) is
   updated after every finished feature.
5. **Too-large work gets a warning** and a suggestion to split by hand.
6. **Works with any AI tool.** Skills use the open Agent Skills format and
   projects get an `AGENTS.md`; deterministic logic is in a CLI with JSON
   output that any AI tool, or a future product, can call (D0011, D0014).
   Claude Code is the first tool tested; its subagents and hooks are
   optional extras.
7. **Affordable.** Computable checks run in the CLI at no token cost,
   agents load only relevant knowledge, models are chosen per agent role,
   and token use is measured (D0014).
8. **Prove the value.** Metrics show whether specone reduces rework and bugs.

### Non-goals for v1
- No GUI or web dashboard.
- No tool-specific adapters beyond Claude Code (Phase 4). The portable
  skills are expected to work in other tools from Phase 1. Tool status
  (verified, integration files verified or compatible): see
  [install.md](install.md#supported-ai-tools).
- No pushing without the user's yes (`specone pr`, D0058). No merging into
  the base branch or deploying, ever.
- Only git.

## 3. Users and roles

| Role | What they do |
|---|---|
| Requester | Describes the idea and answers questions |
| Product owner (PO) | Approves acceptance criteria. Often the requester. |
| Developer reviewer | Optional. Reviews a spec or code when routed to them. |
| Maintainer | Configures specone and owns the shared knowledge base |

Only humans approve ACs, new dependencies, conflict resolutions, waived
review blockers and knowledge base changes (D0005).

## 4. How it runs inside Claude Code

- **Skills** are the commands (`/specone:<name>`). A few user commands (see
  [USE_CASES.md](USE_CASES.md)) call internal skills in order.
- **Subagents** do focused work in a fresh context: reviewing, planning,
  writing tests, writing code. A subagent cannot stop and ask the user a
  question. So all interviewing happens in the main session, and a subagent
  that is stuck returns a structured `blocked` result
  (`{"status": "blocked", "question": ..., "context": ...}`). The skill asks
  the user and starts the agent again with the answer.
- **Bounded agents** (D0027): one task or lens per fresh agent; a
  threshold (context budget, tool calls, failures) triggers a handoff
  through `specone handoff`, and the next agent starts from files, not from
  a long transcript.
- **The CLI** does everything that can be computed: validation,
  traceability, state, stack detection, dependency checks, overlap
  detection, metrics. It returns JSON. Prompts never re-implement these
  checks.
- **Hooks** enforce rules that must not depend on the model remembering
  them (for example, blocking unapproved package installs, Phase 2).

## 5. The pipeline

### States

Each spec has a pipeline state, stored in `<spec folder>/state.json`.
Only the CLI writes this file, with a lock, so work can resume after a
session ends.

```
draft → spec_review → approved → planned → implementing → reviewing → verifying → done
any active state → blocked → (back to the same state) | spec_review | cancelled
approved → verifying   (the amend path only, AMEND-PROOF)
```

The amend path: a spec amended with `specone amend <ID> --source <SRC>` only
to match behavior SRC already built and proved goes from `approved` straight
to `verifying`, with SRC's passing full-suite run linked as its green run
(`proven_by`). The move is guarded and cannot be forced; verify, the end
review and every done check still run.

Lanes: every spec is in the `full` lane (default) or the `quick` lane for
small changes; the rules are in [D0017](decisions/0017-quick-lane.md) and the
limits in the `[quick]` config (section 10).

Backward moves for rework:

| From | Back to | When |
|---|---|---|
| `spec_review` | `draft` | The reviewer asks for changes |
| `approved`, `planned`, `implementing`, `reviewing`, `verifying` | `spec_review` | An AC must change. Approval is cleared and must be given again. |
| `implementing`, `verifying` (quick lane only) | `approved` | The change outgrew the quick lane; the lane switches to `full` and planning runs next (D0017) |
| `reviewing`, `verifying` | `implementing` | Fixes are needed |
| `implementing` | `planned` | The plan must change |
| `done` | `draft` | The living spec is reopened for a new change |
| `blocked` | `spec_review` | An AC must change while the spec is blocked. Approval is cleared. |

Every backward move is marked as rework in the history (it feeds the
rework-loop metric).

Guards enforced by the CLI:
- `approved` can only be entered with `specone approve`, which records who
  approved, a hash of all ACs and a hash per AC (used for the quick-lane
  limit). The one exception is the quick-to-full lane switch (D0017), which
  moves a spec back to `approved` without changing its approval; the other is a
  spec returning from `blocked` to `approved` with an approval that is not
  stale (an unblock). If the ACs later change, validation fails
  until the spec goes back through `spec_review`. Leaving `blocked` needs a
  note with the answer.
- `planned` and `implementing` need `design.md`.
- Leaving `implementing` needs a recorded failing ("red") test run followed
  by a passing ("green") run with the same command (or the app's configured
  test command), both after entering `implementing`.
- `planned` needs a checked plan: every code task says `reuse:` or
  `new pattern:`, and every `reuse:` source exists.
- Leaving `implementing` with 2 or more code tasks needs a recorded review
  of each task.
- `done` needs `specone validate --require-tests` to pass for the spec, a
  configured test command (the spec's `test`, the app's `test` or `check`),
  a passing verify run (the app's `check`, or tests plus lint and type check
  when configured) at the current commit made with every feature file
  committed, no uncommitted feature files when moving, both end-review lenses recorded at the current
  commit, no open blocker or major finding, and the recorded knowledge
  step. The refusal codes are in [cli-json.md](cli-json.md#refusals-speconemove1-speconeapprove1-speconelane1).
- A guard can be overridden only with `--force` and a note, which is logged.

The pipeline state is different from the spec's document status in its
front matter: `draft`, `active` (describes current behavior) or `deprecated`.

### Stage 1: Spec (`/specone:spec <idea>`)
1. Load the knowledge base (common and the current app).
2. If the idea is rough, brainstorm first: offer 2 or 3 options with
   trade-offs and a recommendation (D0024).
3. Interview the user. Every question has a suggested answer; independent
   questions are asked together (up to 4 at once), dependent ones after
   (D0023). Stop once the template can be filled.
4. Write `spec.md` in plain language a junior developer understands.
   Anything still unknown goes into Open questions.
5. Run `specone validate` and fix format problems without asking.

### Stage 2: Spec review (automatic, the spec-reviewer agent)
The read-only `spec-reviewer` agent, in a fresh context, checks that:
- every AC is testable, unambiguous and in Given/When/Then form;
- edge and failure cases are covered (empty input, permissions, limits,
  errors, concurrency, localization where relevant);
- no AC contradicts another spec or the knowledge base;
- scope is clear (non-goals stated);
- the spec is readable by any developer: plain words, short sentences,
  domain terms explained (D0024).

It returns findings with suggestions. The user accepts, edits or rejects
each one. Then the user approves the spec, or routes it to a developer
(D0004: a `review-request.md` file; the spec waits in `spec_review`).

### Stage 3: Size check
A spec is too large if it has more than 7 ACs, more than 15 estimated files,
or touches more than one app (configurable, `[size]` in section 10). specone
then warns and suggests splitting it by hand into separate specs. specone
never splits specs or runs work in parallel itself (D0031; Spec Kitty
covers that).

### Stage 4: Plan (hidden step of `/specone:spec`)
A thin step (D0031). When the host tool already has a plan for this work,
`design.md` points to it and maps every AC to the host tasks that serve it;
specone does not write a second plan. Otherwise the `architect` agent writes a
short `design.md`: approach, files to change, the library APIs it relies on
with their versions, new dependencies, and a task checklist where each task
names the ACs it serves (D0016). Gates (Phase 2, except where noted):
1. **Version gate** (basic check in Phase 1): the plan must fit the exact
   versions in `stack.md`. No deprecated or nonexistent APIs. When unsure,
   the agent reads the documentation for that exact version.
2. **Dependency gate:** every new package needs user approval (an
   automatic `specone deps check` is planned, Phase 2).
3. **Conflict gate:** `specone conflicts` plus agent checks. Every conflict is
   explained, with options and a recommendation. Never resolved silently.

### Stage 5: Implement
A thin step (D0031): it follows the host's plan when one exists, and
specone's job is the evidence.
1. Tests for every AC are written first. They must fail for the right
   reason. The CLI records the red run.
2. Code is written until the tests pass, without changing the tests. The
   CLI records the green run.
3. Only the files the plan lists, plus their tests, are changed (D0034
   item 3).
4. Without a host plan, a separate `test-writer` and `implementer` agent
   work one `design.md` task at a time, each in a fresh agent, and finished
   tasks are checked off so work resumes at task level (D0016, D0027).

### Stage 6: Review
Read-only reviewer agents, each in a fresh context, run in parallel:
spec-compliance and security (Phase 1; in the quick lane one reviewer
checks both lenses, D0047); quality, compatibility and
test-quality (Phase 2). A blocker or major finding is reported only when a
second independent pass reproduces it; minor and nit findings are recorded
as found (D0056 item 3). A review covers only the diff since the last
approved review (D0034, Step 1.6). Severities: blocker, major, minor, nit. Blockers must
be fixed or explicitly waived by the user. The finding format is a public
contract (D0011).

### Stage 7: Verify
All must pass: the app's `check` command (or tests, linter, type checker), `specone validate
--require-tests`, and a spec-sync check (the code does what the spec says;
if behavior changed on purpose, the spec is updated and goes back through
approval).

### Stage 8: Done
1. Set the spec's document status to `active`, add a History entry, and
   write a change note.
2. The `knowledge-curator` agent drafts the knowledge update, each line
   with a real source. App knowledge is written without asking; common
   items are only shown as proposals. The step is recorded with
   `specone knowledge record` (or "nothing new" with a reason). Writing approved common updates to the project's own
   `.specone/knowledge/common/` is Phase 3 (D0035; this replaces the dropped
   idea of committing inside a common-knowledge submodule).
3. Re-detect the stack and show any version changes.
4. Record metrics.
5. Write a PR description (ACs, tests, review results, waived findings).
   After the user's yes, `specone pr <ID>` pushes the branch and opens the
   PR (D0058). The user merges it.

## 6. Commands

User commands (D0006):

| Command | Purpose |
|---|---|
| `/specone:spec <idea or id>` | Stages 1 to 8: setup on first use, then idea to done; with an ID it resumes or changes that spec |
| `/specone:fix <bug>` | Bug fix: AC plus failing test that reproduces it, then the fix; quick lane when it fits (D0019); setup on first use |
| `/specone:status` | Specs, states, blockers, open questions, what waits for the user, and how to fix each `specone validate` problem |
| `/specone:help` | Lists the main commands; `/specone:status` gives the next step (WAIVE-ONE) |
| `/specone:security [folder]` | Full-project security audit, no spec needed: code scan plus dependency vulnerabilities (`specone audit`, OSV); chosen code findings are fixed through the `/specone:fix` flow (spec, failing test, fix); ones that cannot be tested are fixed directly and marked `Untested` (D0019) |
| `/specone:init` | Set up again or change settings: detect apps and stack, write config and knowledge base, copy any missing common knowledge starter file (D0035) |
| `/specone:approve [<id>] [--pr <n>]` | Owner only: approve a spec's ACs (`specone owner approve`; terminal elsewhere: `specone approve <id>`) |
| `/specone:waive <id> <finding>... <false-positive\|accepted-risk\|wont-fix> <reason>` | Owner only: waive review findings with a reason type and a reason (terminal: `specone findings waive <id> <F>... --type false-positive\|accepted-risk\|wont-fix --reason "<text>"`); `accepted-risk` replaces the old accept command (WAIVE-ONE) |

When a user command hands off to the user, it ends with one `Next:` line
computed by `specone next` (D0023, NEXT-HINT); `/specone:status` always
shows the next step. `/specone:help` only lists the commands and points to
`/specone:status` (WAIVE-ONE).

Hidden skills: plan, implement, review, verify, done. Removed as user
commands (D0040, owner plan 2026-12-02; history): `/specone:build`
(its flow is in `spec`), `/specone:validate` (the CLI `specone validate`
stays) and `/specone:superpowers-check` (the hook stays).
`specone --help` groups the CLI into "you use" (init, status, validate,
audit), "you decide" (approve) and "used by the skills" (next among them).

CLI (Python, D0001), all with `--json`:

| Command | Phase |
|---|---|
| `specone validate [ids] [--require-tests]`, `specone trace [ids]` | 1 |
| `specone state get/set/list`, `specone approve [--pr <n>]`, `specone amend`, `specone lane`, `specone testrun --phase red/green/verify` | 1 |
| `specone init [--tools]`, `specone stack detect` | 1 |
| `specone new`, `specone status`, `specone context [--task]`, `specone next`, `specone handoff [--task]` | 1 |
| `specone knowledge record` (the required knowledge step before done) | 1 |
| `specone branch <ID>` (switch to the spec's build branch), `specone pr <ID>` (push and open the PR after a yes, D0058) | 1 |
| `specone owner` (the owner skills' step, human-only), `specone guard` (the plugin's PreToolUse hook) | 1 |
| `specone findings add/waive/accept/scope`, `specone audit [--sarif]` | 1 |
| `specone map [files] [--fill]`, `specone superpowers hook/newest` | 1 |
| `specone metrics add (--question, --tokens, --spec-finding)`, `specone metrics record` | 1 |
| `specone adopt [--app] [--check]` (read specs from other spec tools, use case 3) | 1 |
| `specone verify [ids]` (planned, not built, no spec yet: one proof gate for adopt, validate, trace and open blockers; use cases 3 and 6) | 2 |
| `specone deps check/approve` | 2 |
| `specone conflicts` | 2 |
| `/specone:status --metrics` (trends) | 3 |

## 7. Spec format

The full, versioned format is [spec-format.md](spec-format.md) (open
format, version 1). In short: `specs/features/<name>/spec.md`, where
`<name>` is the lowercase spec ID (D0010). Front matter fields: `id`,
`title`, `status`, `owner`, `app`, `code` (paths or globs), `tests` (paths
or globs), `depends_on`, `last_reviewed`, `test` (one test command for this
spec), and `generated` and `source` (written by `specone adopt`).
Sections: Purpose, Users and scenarios, Requirements ("When ..., the
system shall ..."), Acceptance criteria, Constraints and non-goals,
Glossary, Open questions, History.

Each AC is a `###` heading `### LOGIN-AC03: <short title>` followed by
Given, When and Then lines. A test covers an AC when it mentions the AC ID
in hyphen or underscore form (`covers: LOGIN-AC03` or `test_LOGIN_AC03_...`).

Next to `spec.md`: `design.md` (plan), `review-request.md` (when routed to
a developer), `review.sarif` (review findings), `pr.md` (PR description),
`changes/<date>-<slug>.md` (change notes).

Specs are written so any developer, junior to senior, can read them: plain
words, short sentences, domain terms in an optional `## Glossary` (D0024).

## 8. Knowledge base

```
.specone/
├── config.toml
├── bin/specone                      # launcher written by specone init (D0007)
├── knowledge/
│   ├── common/                    # for every app; starter files from specone, owned by the project (D0035)
│   │   ├── README.md
│   │   ├── conventions.md
│   │   ├── security.md
│   │   ├── dependency-policy.md
│   │   ├── review-checklist.md
│   │   ├── lessons.md
│   │   └── patterns.md            # "how we do X here", one canonical file:line each
│   └── apps/<app>/
│       ├── product.md             # what the product is, users, goals (D0016)
│       ├── workflow.md            # how this team works: branches, tests, commits (D0016)
│       ├── stack.md               # detected versions, each with its source file
│       ├── stack-deps.md          # every detected dependency and version
│       ├── architecture.md
│       ├── domain.md
│       ├── integrations.md
│       ├── lessons.md
│       └── modules/<module>.md    # only in "apps" mode: paths + source front matter (D0036)
├── state/                         # one JSON file per spec
├── metrics/                       # one JSON file per spec
└── reports/                       # /specone:security SARIF reports
```

Rules:
1. `stack.md` is generated from manifests and lockfiles, with the source
   file for each value. It is written without asking (owner plan
   2026-12-02, C1) and re-detected at every done.
2. Every entry has a source and date:
   `<!-- source: LOGIN-AC03, updated: 2026-11-30 -->`. A source that names
   a file or `file:line` must exist; `specone validate` reports
   `knowledge_source_missing` otherwise.
3. The knowledge curator sets the scope (app or common) of each new entry.
4. Each file has a token budget (default 1,500). Over budget, the curator
   proposes a summary. Agents load only the files relevant to the task.
5. The knowledge step is required before done (C4). App knowledge is
   written without asking; a common item is only shown as a proposal,
   never written.
6. `specone init` copies any missing common knowledge starter file from
   specone (`plugin/cli/src/specone/templates/knowledge/common/`) and never overwrites one
   (D0035).
7. Knowledge mode (D0036): common or app-based, chosen by setup from what
   it finds, without a question (owner plan 2026-12-02, B.2 and C1). In app-based mode (`[knowledge] mode = "apps"`), `specone init`
   reads each app's real folders and follows the framework's standard
   layout (Django: folders with `apps.py`; other Python: packages of the
   main package; Node: `app/` or `src/app/` route folders, else
   `src/features/`, else `src/`; Go: one module per Go package folder) to
   write one module file per module, with
   `paths` and the `source` file that proves it. `specone context` loads a
   module file only when its `paths` overlap the spec's `code` or `tests`.

## 9. Agents

| Agent | Tools | Purpose |
|---|---|---|
| `spec-reviewer` | Read-only | Reviews specs |
| `architect` | Read-only, docs lookup | Writes the plan content |
| `dependency-auditor` | Read-only, CLI | Evaluates new packages (Phase 2) |
| `test-writer` | Read, write, edit, shell | Writes failing tests from ACs |
| `implementer` | Read, write, edit, shell | Makes the tests pass |
| `reviewer-<lens>` | Read-only | Code review, one lens each |
| `knowledge-curator` | Read-only | Proposes knowledge updates |

Interviewing is not an agent. It runs in the main session (section 4).
Models are configurable per agent.

## 10. Configuration (`.specone/config.toml`, D0008)

```toml
specs_dir = "specs/features"

[[apps]]
name = "web"
path = "apps/web"
test = "npm test"
lint = "npm run lint"
typecheck = "npm run typecheck"

[quick]                          # quick-lane limits (D0017)
max_acs = 2
max_apps = 1
max_files = 3
allow_new_dependencies = false

[reviewers]
spec = "self"                    # self | developer
code = "self"                    # not read yet; init warns if it is not "self"

[size]                           # "too large" warning (section 5, Stage 3)
max_acs = 7
max_estimated_files = 15
max_apps = 1

[knowledge]
mode = "common"                  # or "apps": one file per module of each app (D0036)
common_path = ".specone/knowledge/common"
file_token_budget = 1500

[agents]                         # bounded agents and handoff (D0027)
max_context_tokens = 40000
max_tool_calls = 60

[models]
# Claude Code model aliases (sonnet, opus, haiku, fable) or inherit (your
# main model). `light`: the spec review and the knowledge step (done and init).
# `default`: not read by any step yet (agents use the main model).
# Other AI agents ignore these.
default = "inherit"
light = "sonnet"
```

specone always asks about ACs, dependencies, conflicts and blockers
(D0005).

## 11. Dependency gate (Phase 2)

`specone deps check <ecosystem> <package>[@version]` returns JSON with
license (against `allowed_licenses`), known vulnerabilities (OSV),
maintenance signals, release age (versions newer than
`min_release_age_days` are rejected unless they fix a known vulnerability),
and compatibility with the detected runtime and framework. Whether an
existing dependency already does the job is judged by the
`dependency-auditor` agent, not the CLI.

A hook blocks install commands and manifest edits for unapproved packages.
Because a hook can be bypassed (aliases, `npx`, editing the manifest
directly), verify also compares manifest and lockfile changes against the
approved list. That comparison is the real enforcement.

## 12. Conflict detection (Phase 2)

| Type | Detected by |
|---|---|
| Spec vs spec | Agent (contradicting ACs); CLI (overlapping `code` paths) |
| Spec vs knowledge | Agent |
| Plan vs stack | Agent with version-specific docs |
| Dependency vs dependency | CLI: peer and engine mismatches, duplicates |

Policy: detect, explain, give options with a recommendation, let the user
decide, record the decision in the change note.

## 13. Metrics

Per spec, in `<spec folder>/metrics.json` (D0045): questions asked, PO findings, review
findings by severity and lens, rework loops (backward transitions), ACs,
tests, AC coverage, time per state, token cost where available, and later
whether the change was reverted. Commits made by specone use the spec ID
as the Conventional Commits scope (`feat(<ID>): ...`, see
[spec-format.md](spec-format.md#commits-and-pull-requests)), so reverts
can be traced. `/specone:status --metrics`
shows trends (Phase 3).

## 14. Security

- Text from issues, web pages and documents is data, never instructions.
- specone never opens secret files, not even to detect the stack. One
  denylist in the CLI defines them; the list is in
  [CLI-PROJECT](../specs/features/cli-project/spec.md) (AC03).
- No secrets in specs, knowledge, logs or metrics. The security reviewer
  checks for committed secrets.
- specone never pushes without the user's yes (D0058), and never merges
  into the base branch or deploys.
- Agents get the smallest tool set they need.

## 15. Repository layout

```
specone/
├── specone                          # root launcher; for submodule use: tools/specone/specone
├── plugin/                        # Claude Code plugin (D0028): skills/, agents/, hooks/, integrations/
│   ├── templates/                 # design.md and change-note.md (FINISH-TOUCHES); AGENTS.md
│   │                              # and knowledge starters live in cli/src/specone/templates/
│   └── cli/                       # Python CLI, stdlib only (D0001, D0003)
│       ├── bin/specone              # run from a checkout or submodule
│       ├── src/specone/             # CLI code (design: ARCHITECTURE.md)
│       ├── tests/                 # unit tests
│       └── pyproject.toml         # setuptools build, `uv tool install` from git (D0039)
├── review/                        # free spec-aware PR review GitHub Action (D0038)
│                                  # action.yml, src/specone_review/, tests/, evals/
├── .claude-plugin/marketplace.json
├── scripts/                       # dev tools (dist branch, tool check); not shipped
├── specs/features/                # specone's own specs (dogfooding, incl. review/)
├── evals/                         # plugin scenario tests, A/B benchmark, mass tests
├── docs/                          # this brief, roadmap, decisions, proposals, progress
└── .specone/knowledge/common/       # specone's own common knowledge, plain files (D0035)
```

## 16. Testing specone

- CLI: unit tests for every command, with fixtures for each ecosystem. Every
  test references an AC ID.
- Plugin: evals in `evals/`. Each scenario has a fixture project, scripted
  user answers, and checks on the result. Because agents are not
  deterministic, each scenario runs N times and reports a pass rate.
- Dogfooding: from the end of Phase 1, specone's own features are written
  and built with `/specone:spec`.

## 17. Open standards (D0015)

specone adopts established open standards where they exist: Agent Skills
for skills, `AGENTS.md` for project instructions, MCP for tool access
(Phase 3), EARS for requirements, Gherkin keywords for ACs, JSON Schema
for CLI output, SARIF 2.1.0 for review findings, SPDX for licenses, OSV
for vulnerabilities, and SemVer, Keep a Changelog and Conventional
Commits for the repository. Where no shared standard exists, specone
publishes its own open contracts, including the versioned feature-spec
format. That format is specone-defined, not a ratified or broadly adopted
industry standard.

## 18. Future direction (D0011, D0014, D0038)

specone is the free, portable framework. The spec-aware PR review GitHub
Action is free too and lives in this repo as `review/`
([D0038](decisions/0038-review-is-free-and-in-specone.md), which changes
[D0033](decisions/0033-code-review-product-next.md)): it runs in the user's
own CI with their own LLM key and calls the CLI through its JSON output,
the same public contracts any user has (CLI JSON schemas, the state file
format, the spec format and the review finding format). specone stays MIT
open source.
