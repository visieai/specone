# Design: Read npm-shrinkwrap.json, bun.lock and pylock.toml in audit (MORE-LOCKFILES)

## Host plan

None.

## Approach

All parsing stays in `stack/locks.py`, next to the readers it extends; detection and audit only learn the new names.

- Names: `NODE_LOCKS` becomes `npm-shrinkwrap.json`, `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lock` (priority order per folder, manager `bun` for `bun.lock`); `NPM_LOCKS` holds the two npm names; `UNREAD_NODE_LOCKS` keeps only `bun.lockb`; `PYTHON_LOCKS` ends with `pylock.toml`; `PYLOCK_RE` matches only `pylock.<name>.toml`. `packageManager` picks its manager's lockfiles only (`npm`: shrinkwrap then package-lock).
- `npm-shrinkwrap.json` (AC01): every npm branch (`read_package_lock`, `package_lock_aliases`, `private_entries`, `transitive_packages`, `direct_only_reason`, `npm_aliases`) tests `name in NPM_LOCKS` instead of `== "package-lock.json"`.
- `bun.lock` (AC02, AC04): `_bun_data` strips `//` and `/* */` comments and trailing commas outside strings with two string-aware regex passes, parses with `json`, and checks `lockfileVersion` in (0, 1) and `packages`/`workspaces` objects. A key is split into segments (`@scope/name` is one). An entry is a registry one when its first item is `<name>@<version>` and `registry_value(version)` holds; its key is `(name, version)`, so an alias key queries the real name. Direct versions: `<workspace name>/<dep>` else `<dep>`. Walk: `dependencies`, `optionalDependencies`, `peerDependencies` of the entry's info object, child `c` of `a/b` at `a/b/c`, `a/c`, `c`, through the shared `_walk` (edge limit). Private: a non-empty string second item with a non-public host.
- `pylock.toml` (AC03, AC04): `_pylock_packages` reads `tomllib`, requires a string `lock-version` with major `1`, and gives the `[[packages]]` tables with a string `name`. Registry entry: a string `version` that passes `registry_value` and no `vcs`, `directory` or `archive`, nor (with no `index`) a local `path` `sdist` or `wheels` file. Direct: the first registry entry per PEP 503 name, else `""`. Tree: every registry entry the app does not name, no parents (as `Pipfile.lock`). Source: `index`, else `sdist.url` and `wheels[].url`.
- Audit: `TREE_LOCKS` gets the three names; `_lock_warnings` needs no change beyond the constants.
- Skill step 4 and docs name the new files; `make skills` renders the copy.

Rejected: a JSON5 library for `bun.lock` (new dependency); walking `pylock.toml` `dependencies` (optional in PEP 751; the spec chose the Pipfile rule).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/stack/locks.py | names, npm branches, bun and pylock readers, tree, private | MORE-LOCKFILES-AC01, MORE-LOCKFILES-AC02, MORE-LOCKFILES-AC03, MORE-LOCKFILES-AC04 |
| plugin/cli/src/specone/stack/node.py | manager lockfiles per name, bun reader | MORE-LOCKFILES-AC01, MORE-LOCKFILES-AC02 |
| plugin/cli/src/specone/stack/python.py | pylock reader through `read_python_lock` (no change expected) | MORE-LOCKFILES-AC03 |
| plugin/cli/src/specone/audit.py | `TREE_LOCKS`, aliases from shrinkwrap and bun | MORE-LOCKFILES-AC01, MORE-LOCKFILES-AC02, MORE-LOCKFILES-AC03 |
| plugin/skills/security/SKILL.md | step 4: what is read and not read | MORE-LOCKFILES-AC05 |
| plugin/cli/src/specone/templates/skills/specone-security/SKILL.md | rendered by `make skills` | MORE-LOCKFILES-AC05 |
| docs/cli-json.md | lockfiles read | MORE-LOCKFILES-AC05 |
| docs/security.md | lockfiles read, private hosts, `bunfig.toml` | MORE-LOCKFILES-AC05 |
| plugin/cli/tests/test_more_lockfiles.py | New: AC tests | MORE-LOCKFILES-AC01, MORE-LOCKFILES-AC02, MORE-LOCKFILES-AC03, MORE-LOCKFILES-AC04, MORE-LOCKFILES-AC05 |
| plugin/cli/tests/test_audit_safe_install.py | old unread-file cases follow the amended AC01 and AC03 | MORE-LOCKFILES-AC01, MORE-LOCKFILES-AC05 |
| specs/features/audit-safe-install/spec.md | AC01, AC03 text and History | MORE-LOCKFILES-AC01, MORE-LOCKFILES-AC05 |
| specs/features/cli-stack/spec.md | AC02, AC03 text and History | MORE-LOCKFILES-AC01, MORE-LOCKFILES-AC02, MORE-LOCKFILES-AC03 |
| specs/features/audit-transitive/spec.md | AC01 text and History | MORE-LOCKFILES-AC02, MORE-LOCKFILES-AC03 |
| specs/features/private-registry/spec.md | AC01, AC02 text and History | MORE-LOCKFILES-AC02, MORE-LOCKFILES-AC03 |
| specs/features/audit-private/spec.md | AC02 text and History | MORE-LOCKFILES-AC03 |
| specs/features/audit-inputs/spec.md | AC01 text and History | MORE-LOCKFILES-AC01, MORE-LOCKFILES-AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `json`, `re`, `tomllib` | python >=3.11 | already imported in plugin/cli/src/specone/stack/locks.py:14-17 |

## New dependencies

None.

## Tasks

### 1. Failing tests (plugin/cli/tests/test_more_lockfiles.py)

- [x] 1.1 Write failing tests for `npm-shrinkwrap.json` (covers: MORE-LOCKFILES-AC01; reuse: Case (plugin/cli/tests/test_fix_deps_init.py:66))
- [x] 1.2 Write failing tests for `bun.lock` (covers: MORE-LOCKFILES-AC02; reuse: sent (plugin/cli/tests/test_fix_deps_init.py:117))
- [x] 1.3 Write failing tests for `pylock.toml` (covers: MORE-LOCKFILES-AC03; reuse: FakeOsv (plugin/cli/tests/osv_records.py:110))
- [x] 1.4 Write failing tests for broken, newer, empty and CRLF files (covers: MORE-LOCKFILES-AC04; reuse: Case)
- [x] 1.5 Write failing tests for the skill and docs wording (covers: MORE-LOCKFILES-AC05; reuse: copies (plugin/cli/tests/test_skill_wording.py))

### 2. Code

- [x] 2.1 Lockfile names, shrinkwrap, bun and pylock readers, tree and private entries; detection and audit wiring (covers: MORE-LOCKFILES-AC01, MORE-LOCKFILES-AC02, MORE-LOCKFILES-AC03, MORE-LOCKFILES-AC04; reuse: _walk (plugin/cli/src/specone/stack/locks.py:593), registry_value (plugin/cli/src/specone/stack/locks.py:144))
- [x] 2.2 Security skill step 4, `make skills`, `docs/cli-json.md` and `docs/security.md` (covers: MORE-LOCKFILES-AC05; reuse: render_portable)

### 3. Records

- [x] 3.1 Amend AUDIT-SAFE-INSTALL, CLI-STACK, AUDIT-TRANSITIVE, PRIVATE-REGISTRY, AUDIT-PRIVATE and AUDIT-INPUTS (covers: MORE-LOCKFILES-AC01, MORE-LOCKFILES-AC02, MORE-LOCKFILES-AC03, MORE-LOCKFILES-AC05; reuse: specone amend (plugin/cli/src/specone/amend.py))
