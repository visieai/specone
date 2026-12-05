# Real-world corpus

This folder holds the list of public repositories used for the mass test in
decision D0022 (part 2: "real-world corpus, on demand, read-only"). The list
is `repos.toml`. The runner is `runner.py` (QA-MASS-AC02, built in Step
1.7).

## What is in the list

`repos.toml` has 65 well-known public GitHub repositories: 33 Python and 32
Node. Each entry is pinned to an exact commit (`sha`). `ref` is the release
tag the pin came from, or `HEAD` when the project publishes no releases.

The list covers the manifest layouts specone has to recognise:

- Python: requirements.txt only, PEP 621 with and without `uv.lock`, setup.py
  and setuptools, Poetry, Pipfile, uv workspaces, and full-stack repos with a
  Python backend plus a Node frontend (FastAPI, Django, Flask).
- Node: npm, pnpm, yarn classic and yarn berry, apps without a lockfile, and
  monorepos (pnpm workspaces, npm workspaces with lerna, yarn workspaces,
  turbo, nx), covering Next.js, React/Vite, Vue/Nuxt, Svelte/SvelteKit,
  Express, NestJS, Astro and docs sites.

`kind` is the expected answer for project kind (`frontend-web`,
`backend-api`, `docs`, `other`) when it is obvious. Full-stack and mixed
repos have no `kind`. Their results are recorded but not marked right or
wrong.

## How a run works

```sh
python3 evals/corpus/runner.py [--repo NAME]... [--yes] [--keep] [--json]
python3 evals/corpus/runner.py --local PATH [--local PATH]... [--json]
```

1. **Approval first.** The runner prints the list of repositories and the
   summed size and clones only after `--yes`, or `yes` typed on a terminal.
   It asks every run; from a pipe without `--yes` it exits 2 and clones
   nothing. Nothing in CI, `make test` or any default target clones these
   repositories.
2. **Clone.** Each repo is fetched at depth 1 at its pinned `sha` (`git init`,
   `git fetch --depth 1 origin <sha>`, `git checkout FETCH_HEAD`) into one
   temporary folder outside the working tree. Submodules and LFS objects are
   not fetched; hooks are off (an empty `core.hooksPath`); user and system git
   config are not read. A failed clone is recorded, not counted as a crash.
   The repos file is checked first (exit 2 on a bad entry): `name` is one
   plain folder name, `sha` is 40 hex characters and `url` starts with
   `https://`. Git may use only the `https` protocol
   (`protocol.allow=never`); tests pass `--allow-file-urls` for local
   `file://` origins.
3. **Local mode** (`--local`, no network, no approval): each folder is copied
   into its own temporary folder first (two folders with the same name stay
   apart), without `.git`, dependency and build
   folders, files over 5 MB and every secret-file name (the CLI denylist).
   A secret file is never opened and the source folder is never written.
   This is how the pilot repos are checked.
4. **Run specone, read-only.** In each copy the runner runs
   `specone stack detect --json`, `specone init --dry-run --json` and
   `specone validate --json`. Nothing in the clone is installed, built or
   executed. A stat snapshot (path, size, mtime, mode; no file is opened)
   before and after shows any file a command changed.
5. **Record.** Per repo: exit code, seconds and crash reasons per command
   (a traceback, an odd exit code, or JSON that breaks its schema), the
   detected languages and kinds, differences from `ecosystem` / `kind`
   (recorded, never a failure), changed files. `--json` prints
   `specone.corpus-run/1`.
6. **Clean up.** The temporary folder is deleted at the end, unless `--keep`.

## Pass bar

Phase 1 exit (D0022) needs zero crashes across the corpus. Wrong detections
are bugs to triage, not automatic failures. A wrong `kind` on an entry that
has an expected `kind` is a bug. A missing or uncertain answer is better than
a wrong one.

## Updating the list

- Keep 50 or more entries, roughly half Python and half Node.
- Prefer permissively licensed, actively maintained repos under about 500 MB.
  Exceptions are noted in the entry (mealie is AGPL-3.0, ClassQuiz is
  MPL-2.0, vuejs/docs is CC-BY-4.0. These are read-only test inputs and are
  never copied into this repository).
- Pin a release tag and its commit sha. Check that the sha resolves before
  committing. Refresh pins on purpose, never automatically.
- Use a `shape` label that already exists when one fits, so results can be
  grouped.
