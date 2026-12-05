# Design: Spec Kit extension, prove ACs after /speckit.implement (HOST-SPECKIT)

Scope: the Spec Kit extension in `plugin/integrations/speckit/`
(HOST-SPECKIT-AC01 to AC04), its tests in
`plugin/cli/tests/test_host_speckit.py`, its eval scenarios in
`evals/host-speckit/` and the seed they need. The extension holds no logic:
`specone adopt`, `specone validate --require-tests` and `specone trace` (ADOPT,
CLI-VALIDATE, CLI-TRACE) do all checking. Nothing here changes approved AC
text or an accepted decision (D0034).

Accepted items that land in this spec (owner, 2026-12-01, "accept
recommendations and continue with workflow"; list in the session file
`accepted-for-1-6.md`):

- **HOST-SPECKIT ACs approved**, with the three open questions decided:
  the hook is mandatory (`optional: false`); a gap is reported, never a
  stop (CI enforces with `specone validate --require-tests`); the folder is
  `plugin/integrations/speckit/`, shipped on the `dist` branch.
- **P14-17:** `--require-tests` alone keeps its meaning (every AC of the
  named spec needs a test); `--from-state implementing` is the CI form and
  is not used by the hook.
- **Easy-on-every-platform item 2 (portable launcher, built):** the hook
  calls `.specone/bin/specone`, so it works for teammates and CI after
  `git clone --recursive`. Item 1 (Windows, built): the launcher is a
  POSIX-shell/Python file; on Windows the command file runs it as
  `python .specone/bin/specone`.
- **PEASY-5 (later, Step 1.7):** the end-to-end check per tool. Nothing
  here; the evals below are the Step 1.6 scope.
- **P14-24 (`speckit_found` warning in `specone init`):** owned by ADOPT and
  CLI-INIT, not built here. The extension README points to it.
- **Keep/later items** (P14-6 drafts ship as preview, P14-4 option (b)
  strip host fields later, PEASY-6 uv/pipx deferred): recorded, nothing
  built here.

Sources read on 2026-12-01 from a clone of github/spec-kit (commit
`e30ccdc`, 2026-11-30, `pyproject` 1.4.6.dev0; latest release v1.4.5):
`extensions/template/extension.yml`, `docs/extensions/api.md` (manifest
schema 1.0, hook events, `.specify/extensions.yml`, hook message format),
`docs/extensions/developing.md` (command file format, `{SCRIPT}`, script
path rewriting, `__SPECKIT_COMMAND_<NAME>__`), `docs/extensions/cli.md`
(`specify extension add --dev <path>`), `templates/commands/implement.md`
("Mandatory Post-Execution Hooks"), `scripts/{bash,powershell,python}/check-prerequisites*`
(`--paths-only` never writes `.specify/feature.json`) and
`src/specify_cli/extensions/__init__.py` (`effect` must be one of
`VALID_EFFECTS`). Also `docs/research/alongside.md` (Spec Kit row,
"after_implement hooks") and `docs/research/plugin-formats.md` 5d (Spec
Kit's `speckit-<command>` skill folders never clash with `specone-*`). The
builder re-reads these pages at the release tag before writing the
manifest (task 0.1).

## Approach

Spec Kit hooks are agent commands, not shell scripts: after
`/speckit.implement` finishes, its template reads
`.specify/extensions.yml` and, for a mandatory hook, prints
`EXECUTE_COMMAND: speckit.specone.verify` and must run that command in the
same session before its Completion Report. So the extension is two short
files plus a README, and the command file is a thin conductor (brief
section 4):

1. **Manifest** (AC01). `extension.yml`, schema `"1.0"`: id `specone`,
   `effect: read-only`, `requires.speckit_version: ">=1.4.5"` (the release
   the rules were read from), one command `speckit.specone.verify`
   (`commands/verify.md`), one hook `after_implement` with
   `command: speckit.specone.verify`, `optional: false`, a `description`,
   no `prompt` and no `condition` (current templates skip a hook with a
   non-empty condition). No `config`, `templates`, `scripts` or `tools`
   entries. Written in a small YAML subset (block mappings, `- ` lists,
   double-quoted strings) so the test can read it with the stdlib.
2. **Find the feature** (AC02). In this order: a feature folder passed as
   `$ARGUMENTS`; else the `FEATURE_DIR` that `/speckit.implement` already
   resolved in this session; else run `{SCRIPT}`, which Spec Kit rewrites
   to its own `check-prerequisites` script with `--json --paths-only`
   (`sh`, `ps` and `py` variants in the frontmatter `scripts:`, paths
   `../../scripts/...` so the registrar targets the core scripts). That
   mode is pure resolution and never writes `.specify/feature.json`
   (AC04). The command never guesses a folder.
3. **Find the CLI** (AC03). Use `.specone/bin/specone`; on Windows run it as
   `python .specone/bin/specone`. If the file does not exist, or a call exits
   2 (setup error: launcher target gone, Python missing), stop the check
   and report: "specone is not set up in this project", the CLI's own
   message when there is one, and the fix
   `tools/specone/specone init` (submodule install; the README also names the
   plugin form). Say the feature is neither proven nor unproven. End the
   command normally so `/speckit.implement` goes on to its Completion
   Report.
4. **Adopt, validate, trace** (AC02). Run, in order and each with
   `--json`:
   `specone adopt <FEATURE_DIR> --json`, take the adopted spec ID from its
   output, then `specone validate --require-tests <ID> --json` and
   `specone trace <ID> --json`. Exit 1 of validate means gaps, not a broken
   tool. Adopt exit 1 (`specone.error/1`, for example no recognised format
   or `specs_dir = "specs"`) is reported with its message, like step 3.
5. **Report** (AC02). From the JSON only, never by reading tests: for each
   `untested_ac` error, the AC ID and its scenario text (from the adopt
   output's AC entry; fallback: the generated spec at the `file:line` the
   issue gives), then "Not proven: N of M acceptance scenarios have no
   test." When validate has no error: "Proven: every acceptance scenario
   is traced to a test", with the trace's file:line per AC. Other
   validate errors (such as `unknown_ac`) are listed as they come. At
   most one closing line names the fix (`add a test that names <AC ID>`)
   and the CI line `specone validate --require-tests`.
6. **Change nothing** (AC04). The command file says: do not edit code,
   tests, specs or Spec Kit files to close a gap, and do not run tests or
   any other command; only report. The only writes are adopt's own
   `.specone/adopted.json` and its generated spec (ADOPT-AC04, AC05).

When `specone verify` ships, step 4 switches to it (spec Constraints). No
Step 1.6 spec defines a CLI `specone verify` (SKILL-VERIFY is the internal
skill), so this design keeps validate plus trace and builds no switch.

Install (README, AC01): specone as a submodule on the `dist` branch, then
`tools/specone/specone init --tools <list>`, then
`specify extension add --dev tools/specone/plugin/integrations/speckit`.
`dist` already ships all of `plugin/**` except CLI tests (`scripts/dist.py`),
so the folder is on the branch with no change to the allowlist; a test
pins that.

Rejected: a `scripts:` entry that runs specone itself (an extension script
runs through Spec Kit's resolver and cannot see the launcher reliably;
and logic in a shell script is not testable here); `optional: true` with a
prompt (decided: mandatory); stopping `/speckit.implement` on a gap
(decided: report only); `specone init --tools speckit` (non-goal);
reading `.specify/feature.json` in the CLI (would change approved ADOPT
text; the core script already resolves it read-only).

## Interfaces

`plugin/integrations/speckit/extension.yml` (shape; exact text set in the
build):

```yaml
schema_version: "1.0"
extension:
  id: "specone"
  name: "specone proof"
  version: "0.1.0"            # PEP 440; the test pins it to specone's version
  description: "After /speckit.implement, lists acceptance scenarios that no test covers (specone)."
  effect: "read-only"
  author: "specone"
  license: "MIT"
requires:
  speckit_version: ">=1.4.5"
provides:
  commands:
    - name: "speckit.specone.verify"
      file: "commands/verify.md"
      description: "Adopt the current feature and check every acceptance scenario has a test"
hooks:
  after_implement:
    command: "speckit.specone.verify"
    optional: false
    description: "Check every acceptance scenario is traced to a test"
```

`plugin/integrations/speckit/commands/verify.md` frontmatter:

```yaml
description: "Check that every acceptance scenario of the current feature has a test (specone). Read-only."
scripts:
  sh: ../../scripts/bash/check-prerequisites.sh --json --paths-only
  ps: ../../scripts/powershell/check-prerequisites.ps1 -Json -PathsOnly
  py: ../../scripts/python/check_prerequisites.py --json --paths-only
```

CLI calls the command makes (all exist or are ADOPT's; no new CLI code):

```text
.specone/bin/specone adopt <FEATURE_DIR> --json            # specone.adopt/1 (ADOPT-AC01)
.specone/bin/specone validate --require-tests <ID> --json  # specone.validate/1, exit 0 or 1
.specone/bin/specone trace <ID> --json                     # specone.trace/1
# exit 2 from any of them = setup error (launcher: CLI missing, Python missing)
```

What the command needs from `specone.adopt/1` (ADOPT builder, see
Dependencies): per adopted spec its `id` and `source`, and per AC its `id`
and scenario text. Field names follow `docs/schemas/adopt-1.schema.json`;
the command file names the fields the schema defines, and a test checks
that each field the command names exists in the schema.

`.specify/extensions.yml` after install (Spec Kit writes it; AC01 eval
checks it):

```yaml
installed: [specone]
hooks:
  after_implement:
    - extension: specone
      command: speckit.specone.verify
      enabled: true
      optional: false
```

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/integrations/speckit/extension.yml` | New: manifest above | HOST-SPECKIT-AC01 |
| `plugin/integrations/speckit/commands/verify.md` | New: steps 2 to 6, under 80 lines | HOST-SPECKIT-AC02, HOST-SPECKIT-AC03, HOST-SPECKIT-AC04 |
| `plugin/integrations/speckit/README.md` | New: what it does, install (submodule on `dist`, `specone init`, `specify extension add --dev`), update (re-run with `--force` after a submodule update), read-only note, Windows line | HOST-SPECKIT-AC01, HOST-SPECKIT-AC03 |
| `plugin/cli/tests/test_host_speckit.py` | New: manifest rules, command text, and the exact CLI sequence on a temp Spec Kit project | HOST-SPECKIT-AC01, HOST-SPECKIT-AC02, HOST-SPECKIT-AC03, HOST-SPECKIT-AC04 |
| `scripts/tests/test_dist.py` | One test: `dist_files` keeps `plugin/integrations/speckit/**` | HOST-SPECKIT-AC01 |
| `evals/host-speckit/01-07*.toml` | New scenarios (below) | HOST-SPECKIT-AC01, HOST-SPECKIT-AC02, HOST-SPECKIT-AC03, HOST-SPECKIT-AC04 |
| `evals/seeds/speckit-user-auth/` | New seed: `specs/003-user-auth/{spec.md,plan.md,tasks.md}` in the Spec Kit 1.4.x template format, three numbered acceptance scenarios in one user story plus Edge Cases and `FR-` lines, `src/auth.py`; test files are written by setup commands (Risks) | HOST-SPECKIT-AC02, HOST-SPECKIT-AC04 |
| `evals/README.md` | Seed table row for `speckit-user-auth` | HOST-SPECKIT-AC02 |
| `README.md`, `CHANGELOG.md` | "Use specone with Spec Kit" lines in the tool table; changelog entry | HOST-SPECKIT-AC01 |

No file in `plugin/cli/src/` changes (all logic is ADOPT's or already
built), so the coverage floor is unaffected.

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Spec Kit extension manifest schema `"1.0"`, hook events, `.specify/extensions.yml` | Spec Kit v1.4.5 (docs at `e30ccdc`) | `docs/extensions/api.md`, `extensions/template/extension.yml` |
| Command file frontmatter `scripts:`, `{SCRIPT}`, `$ARGUMENTS` | Spec Kit v1.4.5 | `docs/extensions/developing.md` |
| `specify extension add --dev <path>` | Spec Kit v1.4.5 | `docs/extensions/cli.md` |
| `check-prerequisites --json --paths-only` (read-only) | Spec Kit v1.4.5 | `scripts/bash/check-prerequisites.sh`, `common.sh` (`--no-persist`) |
| `effect` values | Spec Kit v1.4.5 | `src/specify_cli/extensions/__init__.py` (`VALID_EFFECTS`) |
| `.specone/bin/specone` launcher, exit 2 on setup errors | specone (CLI-INIT-AC05) | `plugin/cli/src/specone/templates/launcher.tmpl` |
| `tempfile`, `subprocess`, `hashlib`, `re`, `json` | Python 3.11+ stdlib | Python docs |

## New dependencies

None at runtime (stdlib; the extension is Markdown and YAML). The evals
and one optional test need the Spec Kit CLI `specify` (`specify-cli`
1.4.5) on the machine that runs them: an eval-only tool, not installed by
specone. See owner question 1.

## Test plan (QA)

Unit and integration (run by `make check`). The integration tests build a
temp Spec Kit-shaped project (`specs/003-user-auth/spec.md` in the
template format, `.specify/` with a `feature.json`), run the real
`specone init` from this checkout so `.specone/bin/specone` exists, and call the
launcher with `subprocess`, exactly as the command file does.

| AC | Test file | Test name | Kind |
|---|---|---|---|
| HOST-SPECKIT-AC01 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC01_folder_has_manifest_readme_and_command` | unit |
| HOST-SPECKIT-AC01 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC01_manifest_schema_and_extension_fields` (schema `"1.0"`, id `specone` matches `^[a-z0-9-]+$`, name, PEP 440 version, description under 200 chars, `effect: read-only`) | unit |
| HOST-SPECKIT-AC01 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC01_one_command_namespaced_with_existing_file` (`^speckit\.[a-z0-9-]+\.[a-z0-9-]+$`, `speckit.specone.verify`) | unit |
| HOST-SPECKIT-AC01 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC01_one_mandatory_after_implement_hook` (`optional: false`, no condition, command matches) | unit |
| HOST-SPECKIT-AC01 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC01_speckit_version_names_rules_version` (`>=1.4.5`, same version as the spec's Constraints) | unit |
| HOST-SPECKIT-AC01 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC01_command_scripts_use_core_paths_only` (sh, ps, py; `--paths-only` / `-PathsOnly`) | unit |
| HOST-SPECKIT-AC01 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC01_specify_extension_add_dev_registers_hook` (skips with a reason when `specify` is missing) | integration |
| HOST-SPECKIT-AC01 | `scripts/tests/test_dist.py` | `test_HOST_SPECKIT_AC01_dist_ships_speckit_integration` | unit |
| HOST-SPECKIT-AC02 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC02_command_runs_launcher_adopt_validate_trace_in_order` | unit |
| HOST-SPECKIT-AC02 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC02_command_resolves_feature_without_guessing` | unit |
| HOST-SPECKIT-AC02 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC02_command_reports_scenario_text_and_not_proven` | unit |
| HOST-SPECKIT-AC02 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC02_command_names_only_adopt_schema_fields` | unit |
| HOST-SPECKIT-AC02 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC02_sequence_two_of_three_tested_reports_untested` (validate exit 1, one `untested_ac` for the third AC; trace lists two with file:line) | integration |
| HOST-SPECKIT-AC02 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC02_sequence_all_tested_validate_exits_0` | integration |
| HOST-SPECKIT-AC03 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC03_command_handles_missing_launcher_and_exit_2` (names `tools/specone/specone init`, neither proven nor unproven, ends normally) | unit |
| HOST-SPECKIT-AC03 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC03_launcher_with_gone_cli_exits_2_with_error` (`specone.error/1`) | integration |
| HOST-SPECKIT-AC04 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC04_command_forbids_edits_and_other_commands` | unit |
| HOST-SPECKIT-AC04 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC04_sequence_writes_only_adopt_files` (hash every file before and after: only `.specone/adopted.json` and the generated spec differ; a second run changes nothing) | integration |
| HOST-SPECKIT-AC04 | `plugin/cli/tests/test_host_speckit.py` | `test_HOST_SPECKIT_AC04_paths_only_script_flags_are_read_only` (frontmatter passes `--paths-only`, never a persisting form) | unit |

The integration tests skip with a clear reason until `specone adopt`
exists (ADOPT), and must not be skipped at the Step 1.6 checkpoint.

Agent evals (`evals/host-speckit/`, 5 runs, pass rate 0.8, D0022).
Common setup (`[setup] commands`, `[host] plugin = "none"`):
`specify init --here --integration claude --script sh --force`,
`git submodule add -b dist {specone_git_url} tools/specone`,
`tools/specone/specone init --tools claude --json`,
`specify extension add --dev tools/specone/plugin/integrations/speckit`, seed
`speckit-user-auth`, write `.specify/feature.json`, then the test file
for the scenario.

| AC | Scenario | What it proves |
|---|---|---|
| HOST-SPECKIT-AC01 | `01-install-registers-hook` (`say = []`) | install exits 0; `.specify/extensions.yml` lists `specone` and an enabled `after_implement` hook with `optional: false`; `.specify/extensions/specone/extension.yml` exists |
| HOST-SPECKIT-AC02 | `02-untested-reported` | "run /speckit.specone.verify": `tool_call` order launcher `adopt specs/003-user-auth --json` then `validate --require-tests` then `trace`; final message names the untested AC ID (`grounded_ids` against `adopt --json`) and its scenario text, and says not proven |
| HOST-SPECKIT-AC02 | `03-all-tested` | all three tested: final message says every AC is traced to a test; no AC named as untested |
| HOST-SPECKIT-AC01, HOST-SPECKIT-AC02 | `04-after-implement-hook` | "run /speckit.implement" on a seed whose last task is small: `EXECUTE_COMMAND: speckit.specone.verify` appears, the specone calls run before the Completion Report, without a prompt |
| HOST-SPECKIT-AC03 | `05-not-set-up` | no `specone init` (launcher missing): message says specone is not set up and gives `tools/specone/specone init`; no "proven"/"not proven"; Spec Kit's report still follows |
| HOST-SPECKIT-AC03 | `06-cli-gone` | launcher present, submodule folder removed (exit 2): same message, includes the CLI's hint |
| HOST-SPECKIT-AC04 | `07-changes-nothing` | with a gap: `unchanged` on `src/**`, `tests/**`, `specs/003-user-auth/**`, `.specify/**` and hand-written specs; `changed` only on `.specone/adopted.json` and the generated spec; no Edit/Write tool call; transcript says the gap is reported, not fixed |

Manual check (scratch only, session scratchpad): install `specify-cli`
1.4.5 if approved, run the 01 setup by hand on a copy of fixture
`python-flask` plus the seed, run `/speckit.implement` in Claude Code, and
record what was seen in `docs/PROGRESS.md`.

## Tasks

### Phase 0: Sources and prerequisites

- [x] 0.1 Re-read the Spec Kit extension docs at the v1.4.5 tag (`docs/extensions/api.md`, `developing.md`, `cli.md`, `extensions/template/extension.yml`, `templates/commands/implement.md`) and note the date and version in `docs/research/plugin-formats.md` 5d; change `speckit_version` only if the release moved (covers: HOST-SPECKIT-AC01). Done 2026-12-01: v1.4.5 is still the latest release; rules unchanged; in Claude skills mode the command is `/speckit-specone-verify`
- [x] 0.2 Confirm ADOPT is built and read `docs/schemas/adopt-1.schema.json` for the spec ID and per-AC text field names (covers: HOST-SPECKIT-AC02)

### Phase 1: Manifest

- [x] 1.1 Write failing tests for the folder, the manifest fields, the namespaced command, the mandatory hook, the version and the frontmatter scripts; see them fail (covers: HOST-SPECKIT-AC01)
- [x] 1.2 Write `extension.yml` and the README; make 1.1 pass (covers: HOST-SPECKIT-AC01)
- [x] 1.3 Write the `dist_files` test for `plugin/integrations/speckit/**` and the `specify extension add --dev` integration test (skips without `specify`) (covers: HOST-SPECKIT-AC01)

### Phase 2: Command file

- [x] 2.1 Write failing text tests: launcher, order adopt then validate `--require-tests` then trace, feature resolution without guessing, report wording, adopt schema fields only (covers: HOST-SPECKIT-AC02)
- [x] 2.2 Write failing text tests: missing launcher and exit 2 handling with `tools/specone/specone init`, no verdict, ends normally (covers: HOST-SPECKIT-AC03)
- [x] 2.3 Write failing text tests: no edits to code, tests, specs or Spec Kit files, no other commands, `--paths-only` only (covers: HOST-SPECKIT-AC04)
- [x] 2.4 Write `commands/verify.md` (under 80 lines); make 2.1 to 2.3 pass (covers: HOST-SPECKIT-AC02, HOST-SPECKIT-AC03, HOST-SPECKIT-AC04)

### Phase 3: The CLI sequence on a real project

- [x] 3.1 Write the integration tests: two of three tested gives one `untested_ac`; all tested exits 0 (covers: HOST-SPECKIT-AC02)
- [x] 3.2 Write the integration test: launcher whose CLI is gone exits 2 with `specone.error/1` (covers: HOST-SPECKIT-AC03)
- [x] 3.3 Write the integration test: file hashes before and after show only adopt's files changed; second run changes nothing (covers: HOST-SPECKIT-AC04)
- [x] 3.4 Make 3.1 to 3.3 pass (expected: no code; a failure is reported to the ADOPT builder, not patched here); `make check` (covers: HOST-SPECKIT-AC02, HOST-SPECKIT-AC03, HOST-SPECKIT-AC04). Done: no CLI code changed. Note for ADOPT: adopt leaves the git-ignored runtime lock `.specone/adopted.json.lock` (same as the state locks); the hash test leaves `.specone/**/*.lock` out

### Phase 4: Evals and docs

- [x] 4.1 Add seed `speckit-user-auth` and scenarios 01 to 07; README seed row (covers: HOST-SPECKIT-AC01, HOST-SPECKIT-AC02, HOST-SPECKIT-AC03, HOST-SPECKIT-AC04). Done: the seed (built with ADOPT, two user stories, three scenarios, kept so `evals/adopt` stays green) gains `plan.md`, `tasks.md` and `src/auth.py`; the `specify` integration test also needs `SPECONE_HOST_TESTS=1`, since `specify init` may reach the network
- [ ] 4.2 (not run 2026-12-01: `specify` is not installed and this checkout has no `dist` branch; the runner skips 01 with "needs a dist branch") Run `evals/host-speckit/` with `python3 evals/agent/runner.py evals/host-speckit`, 5 runs each, pass rate 0.8, when `specify` is available; else record them as not run (covers: HOST-SPECKIT-AC01, HOST-SPECKIT-AC02, HOST-SPECKIT-AC03, HOST-SPECKIT-AC04)
- [x] 4.3 README tool table and CHANGELOG; `make check`; `./specone validate HOST-SPECKIT --require-tests` 0 errors (covers: HOST-SPECKIT-AC01, HOST-SPECKIT-AC02, HOST-SPECKIT-AC03, HOST-SPECKIT-AC04)

## Dependencies on other Step 1.6 specs

- **ADOPT (hard).** Phases 3 and 4 need `specone adopt <feature dir> --json`
  and the generated specs. The command file reads the adopted spec ID and
  each AC's scenario text from `specone.adopt/1`; the ADOPT builder should
  include the scenario text per AC in the output (ADOPT-AC01 already
  records it in the mapping). Phases 1 and 2 can be built before ADOPT.
- **CLI-INIT / P14-24** (`speckit_found` warning): built with ADOPT; the
  README refers to it, nothing here depends on it.
- **HOST-SUPERPOWERS:** independent (different files; both only call
  `specone adopt`).
- **SKILL-VERIFY:** none. A CLI `specone verify` is not in Step 1.6, so the
  command keeps validate plus trace.

## Risks

- **Adopted AC IDs in this repo's own tests.** `specone validate` scans
  `**/test_*.py` and `**/tests/**/*.py` in specone itself; a literal
  `SK003-USER-AUTH-AC02` in `test_host_speckit.py` or in a seed test file
  would be an `unknown_ac` error here. Rule: tests read adopted IDs from
  `adopt --json` or join them from parts; seed test files are written by
  `[setup] commands`, never stored under a test-looking path.
- **The hook is prompt-run.** Spec Kit only prints `EXECUTE_COMMAND`; the
  agent must then run the command. Eval 04 is the guard; nothing in specone
  can force it.
- **Feature folder resolution.** If the session lost `FEATURE_DIR`, the
  core script resolves it from `SPECIFY_FEATURE`, `.specify/feature.json`
  or the branch. If that fails, the command reports it and asks for the
  folder; it never picks one.
- **`effect: read-only` while adopt writes.** Adopt writes specone-owned
  files (`.specone/adopted.json`, generated specs), never Spec Kit or
  project files; the README says so in one line. This is the approved AC
  text.
- **Stale installed copy.** `specify extension add --dev` copies the folder
  into `.specify/extensions/specone/`; after a submodule update the copy can
  be old. The README gives the re-install line with `--force`.
- **Spec Kit format drift.** Rules are pinned to v1.4.5. A newer manifest
  schema or hook format is a new spec change (ADOPT Constraints), not a
  silent edit; the version test makes drift visible.
- **Windows.** `.specone/bin/specone` is a shell/Python file; under PowerShell
  the command runs it as `python .specone/bin/specone`. Only the `ps`
  frontmatter script path is Spec Kit's own.
- **Plugin validation.** `plugin/integrations/` sits inside the Claude Code
  plugin root but is not a plugin component. Run
  `claude plugin validate ./plugin --strict` after adding it; if strict
  mode complains, raise it at the checkpoint rather than move the folder
  (the folder was decided).

## Open questions for the owner

1. The evals and one integration test need the Spec Kit CLI `specify`
   (`specify-cli` 1.4.5), a new tool on the machine that runs evals (not a
   runtime dependency of specone). Recommended: approve it as an eval-only
   tool that the owner installs (`uv tool install specify-cli==1.4.5`);
   the test skips and the evals report "not run" without it.
2. The agent runner has no way to mark a scenario as needing a host CLI,
   so without `specify` the setup step fails rather than skips.
   Recommended: a proposal for an optional `[host] requires = ["specify"]`
   field (runner reports `skipped`), raised at the Step 1.6 checkpoint;
   until then the failed setup names the missing tool.
