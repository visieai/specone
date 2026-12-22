# Design: Safer upgrade installs and unsupported-lockfile warnings (AUDIT-SAFE-INSTALL)

## Host plan

None.

## Approach

CLI: a new `_lock_warnings(root, files, detection, trees, tree_warnings)` in
`audit.py`, beside `_trees`, builds the `lock_unsupported` and
`lock_direct_only` warnings per app and ecosystem from file names (found
with `find_up` over the same file list `detect` uses, now listed once in
`run` and passed to `detect`) and from the supported lockfile already
picked in `_trees`. Unread files are matched by name only, never opened.
For an npm or pnpm lock that gave no tree, the reason comes from a small
`locks.lock_direct_reason(name, text)` (npm: no v2 `packages` tree; pnpm:
the raw `lockfileVersion`, below 6 or missing). The tree, unsupported and
direct-only warnings are sorted together by (app path, ecosystem, files,
code) and still follow the detection warnings and precede
`go_graph_unavailable`. `_direct_only` (the text line) is not changed.
Skills: step 4 of the security skill names the unread lockfiles and shows
both warnings as given; step 6 gets one "Node install" rule (script flags
per manager, the yarn major from `packageManager` or a bounded
`yarn --version`, the rebuild sentence, no command for other managers,
failed installs) that every Node install in step 6 points to; the fix
skill's upgrade route uses the same rule. The security skill grows from
496 to about 525 lines; trimming it is left to a later pass. Rejected: parsing bun,
shrinkwrap or `pylock.toml` (non-goal); a shared reference file (the fix
and security skills render separately).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/audit.py | `_lock_warnings`, sorting, list files once | AC01, AC02 |
| plugin/cli/src/specone/stack/locks.py | `lock_direct_reason`, unread lockfile names | AC01, AC02 |
| docs/cli-json.md | audit section and warning codes name both codes | AC01, AC02 |
| plugin/skills/security/SKILL.md | step 4 warnings, step 6 Node install rule | AC03, AC04 |
| plugin/skills/fix/SKILL.md | upgrade installs use the same rule | AC04 |
| plugin/cli/src/specone/templates/skills/specone-security/SKILL.md | regenerated (`make skills`) | AC03, AC04 |
| plugin/cli/src/specone/templates/skills/specone-fix/SKILL.md | regenerated (`make skills`) | AC04 |
| plugin/cli/src/specone/templates/skill-releases.json | regenerated if the generator updates it | AC03, AC04 |
| plugin/cli/tests/test_audit_safe_install.py | new tests | AC01-AC04 |
| plugin/cli/tests/test_skill_secure.py, plugin/cli/tests/test_security_clarity.py | needles of the amended ACs (SKILL-SECURE-AC05, AUDIT-TRANSITIVE-AC03, SECURITY-CLARITY-AC04) name the script-flag commands | AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (`re`, `json`, `pathlib`) | 3.11+ | already used in `audit.py` and `locks.py` |
| `specone.stack.files.find_up`, `list_files` | in repo | read `stack/files.py` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for AUDIT-SAFE-INSTALL-AC01 to AC04 (covers: AUDIT-SAFE-INSTALL-AC01, AUDIT-SAFE-INSTALL-AC02, AUDIT-SAFE-INSTALL-AC03, AUDIT-SAFE-INSTALL-AC04)
- [x] 1.2 `lock_unsupported` warnings from unread lockfile names (covers: AUDIT-SAFE-INSTALL-AC01; reuse: find_up (plugin/cli/src/specone/stack/files.py:175))
- [x] 1.3 `lock_direct_only` warnings and the joint sort (covers: AUDIT-SAFE-INSTALL-AC02; reuse: _trees (plugin/cli/src/specone/audit.py:281))
- [x] 1.4 docs/cli-json.md names both codes (covers: AUDIT-SAFE-INSTALL-AC01, AUDIT-SAFE-INSTALL-AC02; reuse: Warning codes list (docs/cli-json.md:764))
- [x] 1.5 Security skill step 4 shows both warnings (covers: AUDIT-SAFE-INSTALL-AC03; reuse: step 4 Dependencies (plugin/skills/security/SKILL.md:143))
- [x] 1.6 Security and fix skills install Node packages without scripts; `make skills` (covers: AUDIT-SAFE-INSTALL-AC04; reuse: render_portable via make skills (scripts/dist.py:503))
