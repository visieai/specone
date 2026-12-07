# Design: Test commands and config cannot change unseen (PROOF-INPUTS)

## Host plan

None.

## Approach

Approval (AC01, AC02): `approve.py` gets `test_fields(spec)` (the parsed
`test` string and `tests` list, or null), `test_hash(spec)` (SHA-256 of
their compact JSON) and `changed_test_fields(spec, state)`. `specone approve`
stores `test_hash` plus `test_field_hashes` (one hash per field, so the
message can name each changed field). For an approval without `test_hash`,
the baseline is read from git: the last commit at or before `approval.at`
(`git log -1 --before`), then `git show <commit>:./spec.md`, parsed with the
front matter parser; no commit or no git means no baseline (not stale). The
result is cached per spec path and approval time. `is_stale` is true when
the AC hash or a test field differs; `stale_text` names the changed ACs and
fields. Every caller of `is_stale` keeps working unchanged.

Config (AC03 to AC05): `tools.py` gets `CONFIG_FILE` and
`not_proof_file(rel, specs)`, which is `not_feature_file` except that
`.specone/config.toml` counts. It replaces `not_feature_file` in
`context.uncommitted_files` (dirty check, AC03), `workflow.unchanged_since`
(verify and review at HEAD, AC05) and both `findings scope` paths (AC04;
`context.changed_files` gets `include_config`). The quick-lane count
(`branch_files`) and `map --fill` keep `not_feature_file`, so config does
not use up the file budget. In the review diff, lines of the
`.specone/config.toml` section go through `secrets.mask_secret_values`.

Rejected: hashing the raw front matter text (a quoting change would make
every spec stale); snapshotting the commands in state (the hash is enough
and keeps secrets out of state); masking the whole diff (separate proposal).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/approve.py | test fields, hashes, git baseline, stale check and text | PROOF-INPUTS-AC01, PROOF-INPUTS-AC02 |
| plugin/cli/src/specone/tools.py | `CONFIG_FILE`, `not_proof_file` | PROOF-INPUTS-AC03, PROOF-INPUTS-AC04, PROOF-INPUTS-AC05 |
| plugin/cli/src/specone/context.py | `uncommitted_files` and `changed_files(include_config)` | PROOF-INPUTS-AC03, PROOF-INPUTS-AC04 |
| plugin/cli/src/specone/workflow.py | `unchanged_since` counts config | PROOF-INPUTS-AC05 |
| plugin/cli/src/specone/findings.py | scope counts config; masks its diff | PROOF-INPUTS-AC04 |
| docs/schemas/state-1.schema.json, docs/cli-json.md | `test_hash`, `test_field_hashes`; config is a feature file | PROOF-INPUTS-AC01, PROOF-INPUTS-AC04 |
| plugin/cli/tests/test_proof_inputs.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (`hashlib`, `json`, `functools`) | 3.11+ | plugin/cli/pyproject.toml |

## New dependencies

None.

## Tasks

### Phase 1: approval
- [x] 1.1 Write failing tests: a changed `test` or `tests` makes the spec stale and names the field; approve clears it; an old approval without `test_hash` uses the git baseline; outside git it is not stale (covers: PROOF-INPUTS-AC01, PROOF-INPUTS-AC02)
- [x] 1.2 Implement test fields, hashes, git baseline and stale text (covers: PROOF-INPUTS-AC01, PROOF-INPUTS-AC02; reuse: `is_stale`, `stale_text`, `ac_hashes` (plugin/cli/src/specone/approve.py:119), `parse_frontmatter` (plugin/cli/src/specone/frontmatter.py))

### Phase 2: config is a feature file
- [x] 2.1 Write failing tests: uncommitted config refuses done; a config commit after verify and review needs both again; scope lists config, reuse false, secrets masked in its diff; the quick-lane count ignores config (covers: PROOF-INPUTS-AC03, PROOF-INPUTS-AC04, PROOF-INPUTS-AC05)
- [x] 2.2 Implement `not_proof_file` and use it in the dirty check, `unchanged_since` and scope; mask the config diff (covers: PROOF-INPUTS-AC03, PROOF-INPUTS-AC04, PROOF-INPUTS-AC05; reuse: `not_feature_file` (plugin/cli/src/specone/tools.py:245), `mask_secret_values` (plugin/cli/src/specone/secrets.py:104))
