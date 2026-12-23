# Design: Never send possibly private packages to OSV (AUDIT-PRIVATE)

## Host plan

None.

## Approach

Three new signs that a package may be private, all applied in `audit.py`
before any OSV call, on top of PRIVATE-REGISTRY's recorded hosts:

1. `[audit] private_packages` (validated with `public_registries`, before
   detection): a matching name (prefix `*` or exact; PEP 503 for Python)
   is withheld in every ecosystem, direct, tree and Go `// indirect`, and
   the match wins over other `not_checkable` reasons.
2. Private project settings (`private_settings`): `pnpm-workspace.yaml`
   `registry`/`registries`, requirements `-i`/`--index-url`/
   `--extra-index-url`, and `[[tool.uv.index]]`/`[[tool.pdm.source]]` in
   `pyproject.toml`, read in the app folder and its lockfile folder. Only
   hosts are kept. When one is private (or the file cannot be parsed), the
   app's packages whose lockfile records no source are withheld, and one
   `registry_unrecorded` warning per app and ecosystem names the files.
   Recorded sources come from `locks.private_entries`; withheld tree keys
   are passed to the lock walk as `private`, so the walk stops below them
   (pnpm and pdm walks gain the `private` parameter the others have).
3. `go env GOPRIVATE` (`go_env_private`): run once when a Go app exists and
   the environment's `GOPRIVATE` is empty; `find_program`, list args, temp
   folder, `GOTOOLCHAIN=local`, `GOFLAGS=`, 10 s, 64 KiB, stdin closed,
   stderr discarded. A failed run withholds every Go module; `go` not found
   keeps the environment value; both add one `goprivate_unread` warning.

Rejected: reading `.npmrc`, `.yarnrc.yml` or `pip.conf` (secret files);
withholding every unrecorded package (turns the audit off for most
projects). Risk: the audit suite must not depend on a real `go`; the
shared test case stubs `go_env_private`.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/audit.py | `private_packages`, `private_settings`, `go_env_private`, withheld rows and warnings | AC01-AC03 |
| plugin/cli/src/specone/stack/locks.py | pnpm and pdm walks take `private` keys | AC01, AC02 |
| docs/cli-json.md, security.md, guide.md, troubleshooting.md, install.md | what is read and what is still sent | AC04 |
| plugin/cli/tests/test_audit_private.py | new tests | AC01-AC04 |
| plugin/cli/tests/test_audit.py | `AuditTestCase` answers `go env` as unset | AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| pnpm `registry` / `registries` in pnpm-workspace.yaml | pnpm 10 | https://pnpm.io/settings |
| pip requirements `-i`, `--index-url`, `--extra-index-url` | pip 24 | https://pip.pypa.io/en/stable/reference/requirements-file-format/ |
| uv `[[tool.uv.index]]`, PDM `[[tool.pdm.source]]` | uv 0.5, PDM 2 | https://docs.astral.sh/uv/concepts/indexes/, https://pdm-project.org/en/latest/usage/config/ |
| `go env GOPRIVATE`, `GOTOOLCHAIN=local` | Go 1.21+ | https://go.dev/ref/mod#private-modules, https://go.dev/doc/toolchain |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for AUDIT-PRIVATE-AC01 to AC04 (covers: AUDIT-PRIVATE-AC01, AUDIT-PRIVATE-AC02, AUDIT-PRIVATE-AC03, AUDIT-PRIVATE-AC04; reuse: Case (plugin/cli/tests/test_fix_deps_init.py))
- [x] 1.2 `[audit] private_packages` validated and matched in every ecosystem (covers: AUDIT-PRIVATE-AC01; reuse: public_hosts (plugin/cli/src/specone/audit.py))
- [x] 1.3 Private settings withhold packages with no recorded source, with `registry_unrecorded` (covers: AUDIT-PRIVATE-AC02; reuse: private_entries (plugin/cli/src/specone/stack/locks.py))
- [x] 1.4 `go env GOPRIVATE` read once, with `goprivate_unread` on failure (covers: AUDIT-PRIVATE-AC03; reuse: find_program, _read_capped (plugin/cli/src/specone/audit.py))
- [x] 1.5 Docs name the key, the settings, go env and the limits (covers: AUDIT-PRIVATE-AC04; reuse: PRIVATE-REGISTRY docs sections (docs/security.md, docs/troubleshooting.md))
