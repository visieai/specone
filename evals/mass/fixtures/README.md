# Fixture matrix (D0022, QA-MASS-AC01)

Small, made-up projects, one per project shape. CI runs every CLI command on
every fixture. Nothing here is copied from the pilot projects or from any
real repository. Manifests and lockfiles are cut down to a few packages, and
the code is one or two lines at most.

## Shapes

| Fixture | Shape | Main checks |
|---|---|---|
| `python-requirements-pinned` | pilot backend shape: pinned `requirements.txt` only, `FROM python:3.14-slim` | runtime `3.14` from the Dockerfile; FastAPI, Pydantic, SQLAlchemy, Alembic, Celery and pytest resolved from `==` pins; `backend-api` |
| `python-requirements-unpinned` | ranges in `requirements.txt` + `requirements-dev.txt`, no runtime source | resolved `null`; `runtime_missing` and `no_test_command`; ruff and mypy commands; `FastAPI` normalized |
| `python-pep621` | `[project]` + `[dependency-groups]` + `uv.lock` | resolved from `uv.lock`; `.python-version` wins; it disagrees with the Dockerfile, so `runtime_conflict`; starlette is only transitive |
| `python-poetry` | `[tool.poetry]` + dev group + `poetry.lock` | runtime from `[tool.poetry.dependencies].python`; resolved from the lock; starlette gives `backend-api` |
| `python-pipfile` | `Pipfile` + `Pipfile.lock` only | **spec gap**: under the current spec no app is found (see `spec_gap` in its expected.json) |
| `python-django` | Django from pinned `requirements.txt`, `runtime.txt`, two Django apps (`shop`, `blog`) | runtime `3.13.1` from `runtime.txt`; pytest-django without pytest gives no test command; with `--knowledge apps` each folder with `apps.py` is a module (CLI-INIT-AC06) |
| `python-src-layout` | PyPA `src/<pkg>/` layout | with `--knowledge apps` the packages inside `src/srcpkg/` are modules (CLI-INIT-AC06) |
| `python-flat-fastapi` | flat FastAPI: `main.py` next to `routers/`, `models/` | the top-level packages are modules (CLI-INIT-AC06) |
| `node-pages-router` | Next.js pages router | the folders under `pages/` are modules (CLI-INIT-AC06) |
| `python-flask` | Flask with PEP 621, no lockfile | `==` pin resolves and the range stays `null`; `Flask_Login` becomes `flask-login`; optional extra `test` |
| `node-npm-next` | pilot website shape (no `name` in `package.json`, so the app keeps the folder name the eval seeds use) | Node `26.13.1` from a two-stage Dockerfile; versions from package-lock v3; `no_test_command` even though a `*.test.ts` exists; `.next/` and `.claude/worktrees/` are ignored |
| `node-pnpm` | pnpm-lock v9, `packageManager`, `.nvmrc`, engines | `.nvmrc` beats `engines`; `pnpm run test/lint/typecheck`; Express gives `backend-api` |
| `node-yarn` | yarn.lock v1, `.node-version` | Vue + Vite give `frontend-web`; `yarn run test`, no lint |
| `monorepo` | `apps/api` (Python), `apps/web` (Node), `docs-site` (mkdocs) | three apps found, none at the root; docs-site is `docs` with `no_test_command` |
| `broken-manifests` | invalid `api/pyproject.toml`, cut-off `web/package.json` | `manifest_invalid` warnings; values from other files still listed; exit 0 |
| `python-stdlib` | stdlib-only package (`tasklib/__init__.py`, `tests/test_*.py`), no manifest | a Python app (CLI-INIT-AC01); test command `python3 -m unittest` (CLI-STACK-AC02) |
| `go-module` | one Go module `example.com/greeter`: `go 1.22.0` (line 3), `toolchain go1.22.5` (line 5), packages `greet/` and `cmd/greeter/`, a `require` block with one direct and one `// indirect` module, `go.sum` | runtime `go` `1.22.0` from `go.mod`; the indirect module in group `indirect`, both resolved from `go.sum`; `go test ./...` and `go vet ./...`; init, validate, a spec-scoped `go test ./greet` run and an offline audit (GO-FIXTURE) |
| `go-workspace` | a root `go.work` that uses `./api` and `./worker`, each its own module with its own `go` line | two apps `api` and `worker`, none at the root, each with its own Go version; `go.work` is never read (GO-FIXTURE) |
| `empty` | README only | no apps, `no_apps` warning, config still written |
| `secret-values` | every denylist pattern (CLI-PROJECT-AC03), some under `tests/`; the files are written at test time from `never_open`, not stored | no denylisted file is opened; the marker `NOT-A-REAL-SECRET` never shows up in any output |

The uv shape is covered by `python-pep621` and `monorepo`. The Dockerfile-only
runtime and FastAPI shapes are covered by `python-requirements-pinned`.

This is the only list of fixture names. Plugin eval scenarios
(`evals/<skill>/*.toml`, field `fixture`) use these names too.

## expected.json

Each fixture has an `expected.json` (`schema: specone.mass-fixture/1`):

- `covers`: the ACs this fixture is meant to check.
- `apps[]`: `name`, `path`, `language`, `kind`, `runtime` (`{name, value,
  source, line}` or `null`), `runtime_candidates` (where more than one source
  exists), `package_manager` (Node), `frameworks[]` (`{name, resolved, source,
  line}`), `dependencies[]` (`{name, group, constraint, resolved, source, line,
  resolved_from}`), `not_direct[]` (packages only in the lockfile, which must
  not be listed), and `commands` (`test`, `lint`, `typecheck`; `null` means
  no command).
- `warnings[]`: `{code, app?, files?}`. Only `no_test_command` is named in the
  specs (CLI-INIT-AC02). `runtime_missing`, `runtime_conflict`,
  `manifest_invalid` and `no_apps` are working names. A runner should match
  them by meaning (app and files) until the CLI settles the codes.
- Optional: `must_ignore`, `never_open`, `exit_code`, `spec_gap`, `init_args`
  (extra arguments for every `init` run, such as `["--knowledge", "apps"]`)
  and `modules` (the exact `modules` list of the init output, CLI-INIT-AC06).

`source` paths are relative to the app folder. `line` is 1-based. A
`package_manager.line` of `null` means the manager was inferred from the
lockfile's presence.

## Running rules

- Copy a fixture to a temporary folder **named after the fixture**, without
  `expected.json`, before running commands. A root app takes the project
  folder's name (CLI-INIT-AC01). The fixtures are not git repositories, so the
  walker falls back to skipping hidden and build folders, and every `init`
  also warns `merge_driver_not_set` (STATE-MERGE-AC04); the runner adds that
  warning to each expected `init` result.
- `broken-manifests` holds invalid files on purpose. Do not "fix" them.
- `secret-values` stores no secret-named file, so a push is never blocked by
  secret scanning. The test helpers (`evals/mass/runner.py` `prepare`,
  `plugin/cli/tests/support.py` `copy_fixture`) write each `never_open` file
  into the temporary copy, with `secret_marker` as its only line.
- `secret-values/expected.json` names the marker string, so leave expected.json out
  when checking that the marker never appears in output.
