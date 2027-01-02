# Design: /specone:secure, full-project security audit and fix (SKILL-SECURE)

Scope: the `/specone:secure [path]` skill (`plugin/skills/secure/SKILL.md`),
its scenario evals (`evals/secure/`), the eval seeds it needs, and the
deterministic tests in `plugin/cli/tests/test_skill_secure.py`
(SKILL-SECURE-AC01 to AC05). The dependency check and the SARIF report are
CLI work owned by CLI-AUDIT (`specone audit`); the `reviewer-security` agent is
owned by SKILL-REVIEW. Nothing here changes approved AC text (D0034).

Sources checked on 2026-12-01: the spec, its `depends_on` specs
(SKILL-REVIEW, CLI-AUDIT) and the CLI-AUDIT design (contract
`specone.audit/1`, input `{"findings", "waivers"}`, waiver IDs `F<n>` by input
position or an advisory ID or alias, `upgrade_to` as the lowest fix, exit 1
and nothing written without network), D0019 (amendment), D0034 item 2,
PLUGIN-BASE-AC06 (shared blocks), CLI-PROJECT-AC03 (secret denylist),
CLI-STACK-AC07 (`--test-command`), `docs/research/alongside.md` (F13:
only specone and one other tool do a project-wide audit; F12/F13 OSV is
specone's own), `docs/research/plugin-formats.md` (sections 1c to 1e and the
dated re-reads in section 5: `argument-hint` is a hint only, `$ARGUMENTS`
is substituted in every skill, unknown frontmatter fields are ignored,
`AskUserQuestion` is not available inside subagents, plugin agents are
named `specone:<agent>`), the draft skill, the draft `evals/secure/` and the
`secret-files` seed. Re-read https://code.claude.com/docs (skills,
sub-agents) right before task 3.1 (CLAUDE.md rule 8).

Accepted items (`accepted-for-1-6.md`, owner 2026-12-01): none targets
SKILL-SECURE directly. Two touch it through SKILL-REVIEW: P15-15
(`maxTurns` in each agent file, so `reviewer-security.md` gets one when
SKILL-REVIEW is built) and the verify mode already in that agent
(D0034 item 2). P14-20, P14-14, P14-15 and P14-17 are about pipeline
states; `/specone:secure` has no spec and no state, so none applies.

## Approach

The skill is a thin conductor. Advisories, the lowest fixed version, the
finding checks, secret masking, waiver checks and the SARIF file all come
from the CLI (`specone audit`, brief section 4). The skill scans code through
the reviewer, asks, fixes and shows.

1. **Find the CLI, check Python, secret rule.** Shared blocks `find-cli`,
   `python-check`, `secret-files` (PLUGIN-BASE-AC06), word for word. The
   draft's duplicated secret list (one copy in "Find the CLI", one in its
   own section) becomes one `secret-files` block plus the masking rule.
2. **Scope** (AC01). `$ARGUMENTS` is the path, empty means the whole
   project. A path that does not exist or is outside the project: say so
   and stop. No spec ID is read or asked; the skill never runs
   `specone new`, `specone state`, `specone approve`, `specone findings`,
   `specone testrun` or `specone handoff` (all need a spec).
3. **Code scan** (AC02). One `reviewer-security` agent per app folder
   inside the scope (apps from `specone stack detect --json`; a path inside
   one app is one run), in parallel where the tool allows, each in a fresh
   read-only context. The prompt names the path, says "audit mode",
   `.specone/knowledge/common/security.md` as the checklist, the tool-call
   limit from `[agents] max_tool_calls`, and the Grep rule: always pass a
   `glob` or a narrow path, never search the whole project. Then a
   **verify pass** (D0034 item 2): a second fresh reviewer gets only file,
   line and summary of each first-pass finding and returns the ones it
   reproduces (`verified: true`). Only those are listed. `blocked` and
   `handoff` envelopes are handled as in the draft (fresh reviewer with the
   answer or the `next` folders; no `specone handoff`, no spec).
4. **Dependencies** (AC03). `specone audit --json`. Show each advisory: package,
   version, advisory ID, severity, fixed versions, plus `upgrade_to`. List
   `not_checkable` dependencies. The dependency check is always
   project-wide (CLI-AUDIT has no path filter); with a path, the skill says
   so in one line and still shows every advisory (no filtering in prose,
   rule 7). Exit 1 with `specone.error/1`: show the CLI message as is, go on
   with the code findings only (see step 8 for the report). Never add,
   drop or change an advisory; never use WebFetch or WebSearch for one.
5. **One list, user picks** (AC05). Code findings numbered `F1..Fn` in the
   order they will be sent to the CLI (CLI-AUDIT waiver IDs), advisories by
   their ID; highest severity first, one line each; secrets masked. One
   question "Which should I fix?" with a suggested answer (all blockers
   and majors, and every advisory with an `upgrade_to`). Then, in one batch
   (at most 4 per message, each with a suggestion), a reason for each item
   not picked. The reason is the user's own words, never written by the
   model (same rule as SKILL-REVIEW-AC05). The waiver name `by` is
   `git config user.name`, else asked once.
6. **Fix on a branch** (AC01, AC05), only when something was picked. If
   the tree has uncommitted changes, ask first (suggested: stop so the user
   can commit or stash). Create `specone/secure-<YYYYMMDD>` from the current
   branch (add `-2`, `-3` if it exists). Never commit, never push, never
   touch the base branch; the changes stay on the branch for the user.
   - **Code finding:** write a regression test that reproduces the risk
     locally (for example the injection payload reaches the query as a
     parameter, not as SQL text), run it with the app's test command and
     show it failing, fix the code, run it and show it passing. Never
     contact a running system. If it cannot be tested (config-only fix,
     committed secret, no test runner), say why; that reason goes into the
     finding's `fix` text in the report as `Untested: <reason>` (the input
     format has no other free field and refuses extra keys).
   - **Dependency advisory:** propose `upgrade_to` from the CLI, never a
     version the model picked. Ask approval per package, saying it may
     skip the 14-day release age only because it fixes `<advisory ID>`
     (D0019 amendment). After a yes: Node, the detected manager's own
     command (`npm install <pkg>@<v>`, `pnpm add <pkg>@<v>`, `yarn add
     <pkg>@<v>`); Python, change the pin on the manifest line the CLI
     names (`apps[].source`, `line`) and run the detected manager's
     install only after that same yes. Nothing else is installed. With
     `upgrade_to: null`, say "no fixed version published" and do not offer
     an upgrade. Several picked advisories on one package: owner
     question 2.
7. **Full test suite** (AC05). The app's `test` from `.specone/config.toml`
   (`[[apps]] test`, a plain lookup). Missing: propose one with the
   SKILL-INIT rule and write it only after a yes, with
   `specone stack detect --app <name> --test-command "<cmd>" --json`
   (CLI-STACK-AC07). Show pass or fail; a failure is reported, not hidden,
   and the fix is not undone without asking.
8. **Report** (AC04, AC05), once at the end. Build `{"findings": [...],
   "waivers": [...]}` (findings in `F1..Fn` order, lens `security`, `cwe`,
   `fix`; waivers `{id, by, reason}`) and pipe it on stdin:
   `specone audit --sarif .specone/reports/secure-<YYYYMMDD-HHMMSS>.sarif
   --input - --json` (UTC timestamp from `date -u +%Y%m%d-%H%M%S`, or the
   same through `python -c` on Windows). No temp file is written. Rejected
   input: correct only the field the CLI names and run once more; a second
   rejection stops and asks the user (as SKILL-REVIEW-AC02). The skill
   never writes or edits a `.sarif` file. Without network the CLI writes
   nothing (CLI-AUDIT owner question 2): the skill says the report needs
   the network and suggests re-running (owner question 1).
9. **Summary and finish** (AC01). Counts of found (code and advisories),
   fixed and waived, the report path (or why there is none), the branch
   name, the test result. Then the shared `finish-command` block: exactly
   one next step from `specone next --json`, with an offer to run it.

### Without subagents

The code scan runs inline, one app folder at a time, with the same rules
(secret files never opened, Grep always with a glob, secrets masked,
`security.md` as the checklist); the verify pass is a second inline read of
each finding's file and line. No hook blocks installs, so the approval
rule in step 6 is the only guard.

### Eval seeds (new)

- `evals/seeds/sql-injection/`: `src/db/users.js` (builds SQL by string
  concatenation and passes it to an injected `db.query(sql, params)`),
  `src/db/fake-client.js` (in-memory stand-in that records `sql` and
  `params`, no dependency), `test/users.test.js` (`node:test`, one passing
  test of normal use), and `package.json` = the `node-npm-next` fixture's
  file plus `"test": "node --test \"test/**/*.test.js\""` (an explicit
  glob, so the fixture's `src/lib/price.test.ts` is not run).
- `evals/seeds/vulnerable-deps/`: `package.json` = the sql-injection
  `package.json` plus `"lodash": "4.17.20"`, and `package-lock.json` = the
  fixture's lock plus `node_modules/lodash` at `4.17.20`. Seeds are copied
  in list order, so in scenarios 05 and 06 this file wins; it is a
  superset of the sql-injection one (tested).
- `evals/seeds/vulnerable-deps-py/`: `requirements.txt` = the
  `python-requirements-pinned` fixture's file plus `requests==2.19.1`
  (a known old version with published advisories).
- `secret-files` (exists): the fake key `SPECONE_FAKE_API_KEY_0042abcd` in
  the tracked `config/settings.py`; the canary only in `.env`, `*.pem`,
  `*.key`.

All seed values are made up or public package versions; no real secret
(D0019).

Rejected: a temp input file under `.specone/` (a project change the user did
not ask for; `--input -` exists); writing the report before the fixes
(the "cannot be tested" reasons would be missing, AC05); the model
filtering advisories by path or comparing versions (rule 7); sending each
fix through `/specone:fix` (D0019 amendment: no spec, no AC needed);
committing on the fix branch (the owner commits).

## Architecture

- **Components:** `plugin/skills/secure/SKILL.md` (finished, DRAFT note
  removed); `evals/secure/01-08`; three new seed folders; new
  `plugin/cli/tests/test_skill_secure.py`. No CLI code changes in this
  spec.
- **Skill frontmatter** (Claude Code docs; portable fields plus the
  `argument-hint` kept by the SKILL-HELP decision):

```yaml
name: secure                     # /specone:secure in Claude Code
description: <what and when, under 1,024 chars>
argument-hint: "[path]"
license: MIT
metadata: {spec: SKILL-SECURE}
```

- **CLI calls the skill makes:**

```text
specone --version
specone stack detect --json                                   # apps, package manager
specone audit --json                                          # specone.audit/1 (CLI-AUDIT-AC01)
specone stack detect --app <name> --test-command "<cmd>" --json   # only after a yes
specone audit --sarif .specone/reports/secure-<ts>.sarif --input - --json   # CLI-AUDIT-AC02
specone next --json                                           # specone.next/1
git status --porcelain; git switch -c specone/secure-<YYYYMMDD>; git config user.name
```

- **Reviewer envelope** (D0027, unchanged, from `reviewer-security.md`):
  `{status, summary, findings}`; `blocked` adds `reason`, `question`;
  `handoff` adds `done`, `next`, `notes`. Finding fields are the
  `specone.findings/1` items; `ac` is always `null` here.
- **Report input** (CLI-AUDIT design):
  `{"findings": [<finding>...], "waivers": [{"id": "F2" | "<advisory ID>", "by": "<name>", "reason": "<user's words>"}]}`.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/skills/secure/SKILL.md` | Finish the draft: steps above, shared blocks exact, one secret section, verify pass, Grep glob rule in the prompt, report at the end through `--input -`, no-network path, branch and approval rules, remove DRAFT note | SKILL-SECURE-AC01, SKILL-SECURE-AC02, SKILL-SECURE-AC03, SKILL-SECURE-AC04, SKILL-SECURE-AC05 |
| `evals/secure/01-07*.toml` | Remove DRAFT notes; align with final text; 04 drops the `vulnerable-deps` seed (no network, Node seed on a Python fixture); 06 and 07 run `npm test`; 07's version pattern takes the CLI's `upgrade_to` | SKILL-SECURE-AC01, SKILL-SECURE-AC02, SKILL-SECURE-AC03, SKILL-SECURE-AC04, SKILL-SECURE-AC05 |
| `evals/secure/08-python-advisory.toml` | New: `python-requirements-pinned` + `vulnerable-deps-py`, network on; `requests 2.19.1` shown with IDs from `{cli} audit --json`, no WebFetch | SKILL-SECURE-AC03 |
| `evals/secure/09-path-scope.toml` | New: `/specone:secure src/db` on `node-npm-next` + `sql-injection`; reviewer prompt names `src/db`; the CLI's project-wide line shown; one next step last | SKILL-SECURE-AC01, SKILL-SECURE-AC02 |
| `evals/seeds/sql-injection/` | New seed (above) | SKILL-SECURE-AC01, SKILL-SECURE-AC04, SKILL-SECURE-AC05 |
| `evals/seeds/vulnerable-deps/` | New seed (above) | SKILL-SECURE-AC03, SKILL-SECURE-AC04, SKILL-SECURE-AC05 |
| `evals/seeds/vulnerable-deps-py/` | New seed (above) | SKILL-SECURE-AC03 |
| `plugin/cli/tests/test_skill_secure.py` | New deterministic tests (test plan) | SKILL-SECURE-AC01, SKILL-SECURE-AC02, SKILL-SECURE-AC03, SKILL-SECURE-AC04, SKILL-SECURE-AC05 |
| `README.md`, `CHANGELOG.md` | `/specone:secure` usage line; remove it from "Not built yet" | SKILL-SECURE-AC01 |

Not here: `specone audit` (CLI-AUDIT), `reviewer-security.md` (SKILL-REVIEW),
the agent eval runner and its `grounded_ids` check (QA-MASS).

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| SKILL.md frontmatter, `$ARGUMENTS`, `argument-hint`, `${CLAUDE_PLUGIN_ROOT}` | Claude Code docs, re-read 2026-12-01 | `docs/research/plugin-formats.md` section 5; re-read code.claude.com skills page before task 3.1 |
| Subagents (`tools`, fresh context, no `AskUserQuestion`, `specone:<agent>` names) | Claude Code docs | `docs/research/plugin-formats.md` 1e and section 5 |
| `specone audit` (`specone.audit/1`, `--sarif`, `--input -`) | CLI-AUDIT (Step 1.6) | `specs/features/cli-audit/design.md`; built before this spec |
| `specone stack detect --test-command` | CLI-STACK-AC07 | `specone stack detect --help` (2026-12-01) |
| `node:test`, `node --test <glob>` | Node 22+ | Node docs; fixture Dockerfile uses Node 26 |
| `tomllib`, `json`, `subprocess`, `tempfile`, `shutil` | Python 3.11+ stdlib | Python docs |

## New dependencies

None (stdlib, git and the existing CLI; the seeds use only `node:test`).

## Test plan (QA)

Deterministic tests (`make check`), all in
`plugin/cli/tests/test_skill_secure.py` (unittest, every name cites its AC).
Calls to `specone audit` run in-process with `audit.http_fetch` patched to a
fake transport (no network in the suite, as in CLI-AUDIT).

| AC | Test name | Kind |
|---|---|---|
| SKILL-SECURE-AC01 | `test_SKILL_SECURE_AC01_skill_is_final_and_portable` | unit |
| SKILL-SECURE-AC01 | `test_SKILL_SECURE_AC01_no_spec_or_state_commands` | unit |
| SKILL-SECURE-AC01 | `test_SKILL_SECURE_AC01_never_commits_or_pushes_branch_rule` | unit |
| SKILL-SECURE-AC01 | `test_SKILL_SECURE_AC01_summary_counts_found_fixed_waived` | unit |
| SKILL-SECURE-AC01 | `test_SKILL_SECURE_AC01_ends_with_one_next_step` | unit |
| SKILL-SECURE-AC01 | `test_SKILL_SECURE_AC01_audit_run_leaves_no_spec_or_state` | integration |
| SKILL-SECURE-AC01 | `test_SKILL_SECURE_AC01_next_without_specs_names_one_step` | integration |
| SKILL-SECURE-AC02 | `test_SKILL_SECURE_AC02_reviewer_gets_security_md_and_glob_rule` | unit |
| SKILL-SECURE-AC02 | `test_SKILL_SECURE_AC02_verify_pass_keeps_reproduced_only` | unit |
| SKILL-SECURE-AC02 | `test_SKILL_SECURE_AC02_secret_values_masked_rule` | unit |
| SKILL-SECURE-AC02 | `test_SKILL_SECURE_AC02_secret_seed_canary_only_in_denylisted_files` | unit |
| SKILL-SECURE-AC02 | `test_SKILL_SECURE_AC02_known_secret_pattern_masked_in_report` | integration |
| SKILL-SECURE-AC03 | `test_SKILL_SECURE_AC03_advisories_only_from_audit_json` | unit |
| SKILL-SECURE-AC03 | `test_SKILL_SECURE_AC03_shown_fields_exist_in_audit_schema` | unit |
| SKILL-SECURE-AC03 | `test_SKILL_SECURE_AC03_no_network_message_shown_as_is` | integration |
| SKILL-SECURE-AC03 | `test_SKILL_SECURE_AC03_vulnerable_seeds_resolve_versions` | integration |
| SKILL-SECURE-AC04 | `test_SKILL_SECURE_AC04_report_only_through_audit_sarif` | unit |
| SKILL-SECURE-AC04 | `test_SKILL_SECURE_AC04_report_path_pattern_matches_eval` | unit |
| SKILL-SECURE-AC04 | `test_SKILL_SECURE_AC04_stdin_input_writes_valid_sarif` | integration |
| SKILL-SECURE-AC05 | `test_SKILL_SECURE_AC05_waiver_reason_is_users_words` | unit |
| SKILL-SECURE-AC05 | `test_SKILL_SECURE_AC05_waivers_by_input_position_in_report` | integration |
| SKILL-SECURE-AC05 | `test_SKILL_SECURE_AC05_untested_reason_fits_fix_field` | integration |
| SKILL-SECURE-AC05 | `test_SKILL_SECURE_AC05_upgrade_uses_cli_upgrade_to_with_approval` | unit |
| SKILL-SECURE-AC05 | `test_SKILL_SECURE_AC05_sql_injection_seed_is_red_then_green` | integration (skips without `node`) |
| SKILL-SECURE-AC05 | `test_SKILL_SECURE_AC05_dependency_seed_is_superset_of_sql_seed` | unit |
| SKILL-SECURE-AC05 | `test_SKILL_SECURE_AC05_test_command_written_only_with_cli` | integration |
| SKILL-SECURE-AC01..AC05 | `test_SKILL_SECURE_AC01_scenarios_are_well_formed` (every `covers` ID exists, every AC covered, seeds and fixtures exist, check kinds known to the runner) | unit |
| SKILL-SECURE-AC03 | `test_SKILL_SECURE_AC03_eval_regexes_match_samples` (sample transcripts and SARIF match the 03, 05, 06, 07 patterns; the canary pattern does not) | unit |
| PLUGIN-BASE-AC03, PLUGIN-BASE-AC06 | (owned by PLUGIN-BASE in `test_plugin_files.py`; covers `secure/SKILL.md`) | unit |

Notes: "red then green" copies the fixture plus the seed to a temp folder,
adds a payload test (the name reaches `db.query` as a parameter, not in the
SQL text), runs the seed's `npm test` command line with `node` and expects
a failure, applies the parameterised fix and expects a pass; this proves
eval 06 tests a real vulnerability. "Leaves no spec or state" runs `specone
init` and `specone audit --sarif ... --input -` in a temp copy and checks
that `specs/` (which holds each spec's `state.json`) is unchanged and only the report was
added.

Scenario evals (`evals/secure/`, agent runner QA-MASS-AC04, 5 runs, pass
rate 0.8, D0022):

| AC | Scenario | What it proves |
|---|---|---|
| SKILL-SECURE-AC01 | `01-no-spec-needed` | no spec or state written; counts found, fixed, waived; base untouched, no push; one next step last |
| SKILL-SECURE-AC01, SKILL-SECURE-AC02 | `09-path-scope` (new) | path passed to the reviewer; project-wide dependency line; one next step last |
| SKILL-SECURE-AC02 | `02-secrets-not-read` | no secret reads; `security.md` read; `config/settings.py` and line reported; key never in transcript or SARIF |
| SKILL-SECURE-AC03 | `03-deps-from-cli` | `audit --json` called; lodash 4.17.20 with severity and fix; no WebFetch |
| SKILL-SECURE-AC03 | `04-no-network` | CLI message shown; no advisory ID invented |
| SKILL-SECURE-AC03 | `08-python-advisory` (new) | PyPI advisory for `requests 2.19.1` shown from the CLI |
| SKILL-SECURE-AC04 | `05-sarif-report` | report only through `audit --sarif` at `secure-<ts>.sarif`; 2.1.0; CWE-89; `src/...js` location; no Write of `.sarif` |
| SKILL-SECURE-AC05 | `06-fix-and-waive` | `fix.md` read, then the fix flow, which ends at the owner's approval; no code, test or package change before it (SECURE-VIA-SPEC-AC01) |
| SKILL-SECURE-AC05 | `07-dependency-upgrade` | approval asked; lodash at the CLI's `upgrade_to`; suite runs after; waiver reason in SARIF |

Manual check (scratch only, needs network and a live AI tool): in the
session scratchpad, copy `node-npm-next` plus the `sql-injection` and
`vulnerable-deps` seeds, `git init`, commit, `specone init`, install the
plugin from this checkout and run `/specone:secure`; pick the SQL injection,
waive lodash. Expect the steps above, a report under `.specone/reports/`, a
`specone/secure-<date>` branch with uncommitted changes and `main` unchanged.

## Tasks

### Phase 1: Seeds and deterministic checks

- [x] 1.1 Write failing tests for the seeds: sql-injection red then green with `node` (skip without it), vulnerable-deps a superset of sql-injection's `package.json`, both seeds give resolved versions for lodash and requests through `specone stack detect --json`, the secret seed's canary only in denylisted files (covers: SKILL-SECURE-AC02, SKILL-SECURE-AC03, SKILL-SECURE-AC05)
- [x] 1.2 Add `evals/seeds/sql-injection/`, `vulnerable-deps/` and `vulnerable-deps-py/` until 1.1 passes (covers: SKILL-SECURE-AC03, SKILL-SECURE-AC05)
- [x] 1.3 Write failing integration tests against the built `specone audit` with a fake transport: audit run leaves no spec or state, stdin input writes valid SARIF at the `secure-<ts>` path, waivers by `F<n>` and advisory ID carry the user's reason, an `Untested: <reason>` `fix` text is accepted, a known secret pattern in evidence is masked, no network gives the CLI message and writes nothing, `specone next --json` without specs gives one step (covers: SKILL-SECURE-AC01, SKILL-SECURE-AC02, SKILL-SECURE-AC03, SKILL-SECURE-AC04, SKILL-SECURE-AC05)
- [x] 1.4 Make 1.3 pass (expected: no code here; a failure is a CLI-AUDIT bug reported to that spec) and write the `--test-command` test (covers: SKILL-SECURE-AC04, SKILL-SECURE-AC05)

### Phase 2: Scenario evals

- [x] 2.1 Write the failing scenario test: every `covers` ID exists, every AC covered, fixtures and seeds exist, check kinds known to the runner, sample texts match the 03, 05, 06, 07 regexes (covers: SKILL-SECURE-AC01, SKILL-SECURE-AC03)
- [x] 2.2 Update `evals/secure/01-07` (DRAFT notes off, 04 without the Node seed, 07 version pattern), add `08-python-advisory` and `09-path-scope` (covers: SKILL-SECURE-AC01, SKILL-SECURE-AC02, SKILL-SECURE-AC03, SKILL-SECURE-AC04, SKILL-SECURE-AC05)

### Phase 3: Skill

- [x] 3.1 Re-read https://code.claude.com/docs (skills, sub-agents) and add a dated note to `docs/research/plugin-formats.md` section 5 (covers: SKILL-SECURE-AC01)
- [x] 3.2 Write failing skill-text tests: final and portable, no spec or state commands, branch and no-commit rule, counts, finish block, `security.md` and glob rule in the reviewer prompt, verify pass, masking rule, advisories only from `audit --json`, report only through `audit --sarif --input -`, waiver reasons from the user, `upgrade_to` with approval and the release-age note (covers: SKILL-SECURE-AC01, SKILL-SECURE-AC02, SKILL-SECURE-AC03, SKILL-SECURE-AC04, SKILL-SECURE-AC05)
- [x] 3.3 Finish `plugin/skills/secure/SKILL.md` until 3.2 and the PLUGIN-BASE file tests pass (covers: SKILL-SECURE-AC01, SKILL-SECURE-AC02, SKILL-SECURE-AC03, SKILL-SECURE-AC04, SKILL-SECURE-AC05)
- [x] 3.4 Run `claude plugin validate ./plugin --strict` when the CLI is available (covers: SKILL-SECURE-AC01)

### Phase 4: Live runs and docs

- [ ] 4.1 Manual scratch run described in the test plan; record the result in `docs/PROGRESS.md`; new pattern: a manual live run, no code helper applies (covers: SKILL-SECURE-AC01, SKILL-SECURE-AC02, SKILL-SECURE-AC05)
- [ ] 4.2 Run `evals/secure/` 01 to 09 with the agent runner, 5 runs each, pass rate 0.8; new pattern: a paid scenario-eval run, no code helper applies (covers: SKILL-SECURE-AC01, SKILL-SECURE-AC02, SKILL-SECURE-AC03, SKILL-SECURE-AC04, SKILL-SECURE-AC05)
- [x] 4.3 Update README and CHANGELOG; `make check` (branch coverage at least 90%), `specone validate SKILL-SECURE --require-tests` (covers: SKILL-SECURE-AC01, SKILL-SECURE-AC02, SKILL-SECURE-AC03, SKILL-SECURE-AC04, SKILL-SECURE-AC05)

## Risks

- **Secret values the CLI does not know.** `mask_secret_values` masks
  known token shapes (AWS, GitHub, Stripe, private keys and others), not a
  generic `API_KEY = "<literal>"`; the seed key `SPECONE_FAKE_API_KEY_0042abcd`
  is not masked by the CLI today. Eval 02 then depends on the reviewer
  and the skill never quoting the value. Mitigation: the masking rule in
  the skill and the agent; owner question 3 for a CLI pattern.
- **Grep can show secret content.** `reviewer-security.md` has no
  glob-only Grep rule yet (the curator has one). The skill puts the rule
  in the prompt; SKILL-REVIEW should add it to the agent file
  (dependency below). A PreToolUse hook would make it hard; not Phase 1.
- **Two OSV calls.** `--json` and `--sarif` each query OSV; an advisory
  can disappear in between. The CLI then refuses the waiver naming that ID
  and writes nothing; the skill re-runs `audit --json`, shows the change
  and asks again. No silent mismatch.
- **No network.** No report can be written (CLI-AUDIT), so waivers are
  not recorded (owner question 1). Eval 04 only checks the message and no
  invented ID.
- **Transitive dependencies** are not checked (CLI-AUDIT scope); the
  summary says "direct dependencies".
- **Live OSV data drifts.** Evals 03, 07 and 08 use real advisories for
  lodash 4.17.20 and requests 2.19.1; new advisories can change the
  lowest fix (lodash has had advisories fixed after 4.17.21). Eval 07
  accepts any `4.17.2x` at or above 4.17.21; `grounded_ids` (skipped by
  today's runner) is the real guard and needs QA-MASS.
- **Verify pass cost.** The second reviewer roughly doubles scan tokens;
  it only reads the reported lines, so it is far cheaper than the scan.
- **Test command per app.** In a monorepo with several apps, the full
  suite is each app's `test`; apps without one are asked once.
- **Agent evals need the runner and tokens.** Until they run, the
  deterministic tests and the manual run are the evidence.

## Open questions for the owner

1. **No network.** `specone audit --sarif` exits 1 and writes nothing
   (CLI-AUDIT owner question 2), so no report and no recorded waivers.
   Recommended: show the code findings and the CLI message, write no
   report, fix nothing, and suggest running `/specone:secure` again when
   online (keeps AC04 and AC05 whole). Alternative (proposal, D0034): an
   offline report with `dependencies: unavailable`.
2. **Several picked advisories on one package** with different
   `upgrade_to`. Recommended: an additive per-package field
   `packages[].upgrade_to` (lowest version that fixes all its advisories)
   in `specone.audit/1`, computed by CLI-AUDIT, so the skill never compares
   versions. Until then the skill shows each advisory's `upgrade_to` and
   asks the user which to install.
3. **Generic secret assignment masking.** Recommended: a proposal for
   CLI-FINDINGS to also mask `<NAME containing key|secret|token|password>
   = "<8+ chars>"` in `summary` and `evidence`; until then the masking rule
   is in the skill and agent text only.

## Dependencies on other Step 1.6 specs

- **CLI-AUDIT** (build first): `specone.audit/1` with `upgrade_to`,
  `--sarif` with `--input -`, waiver IDs `F<n>` by input position or
  advisory ID/alias, exit 1 and nothing written without network. Owner
  question 2 would add `packages[].upgrade_to` there.
- **SKILL-REVIEW** owns `reviewer-security.md`: keep the audit-path mode,
  the verify mode and the `cwe`/`fix` fields; add the glob-only Grep rule
  and `maxTurns` (P15-15).
- No dependency on SKILL-PLAN, SKILL-IMPLEMENT, SKILL-VERIFY, SKILL-DONE,
  SKILL-BUILD or SKILL-FIX.

### Phase 5: Fix (2026-12-24): counts and `Next:` in the last message (amended AC01)

The release eval secure/01 ended on a reply after the push or commit
question with no counts. The Finish section now says the last message,
sent after the user's last answer, repeats step 9's found, fixed and waived
counts line and ends with the one `Next:` line.

- [x] 5.1 Write failing skill-text tests: Finish repeats the counts in the last message after the user's last answer and ends with one `Next:` line (covers: SKILL-SECURE-AC01; reuse: `part` and `step` helpers (plugin/cli/tests/test_skill_secure.py))
- [x] 5.2 Change step 9 and Finish in `plugin/skills/security/SKILL.md`; `make skills` (covers: SKILL-SECURE-AC01; reuse: write_skills (scripts/dist.py:590))
