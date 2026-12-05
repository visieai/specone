# 0036: Knowledge mode, common or app-based

- Status: accepted; changes CLI-INIT (AC03, new AC06), CLI-CONTEXT-AC01 and
  SKILL-INIT-AC01
- Date: 2026-12-01
- Decided by: product owner ("fspec-knowledge-common also can be app based
  like django appliacation"; then "simple ask user to use common or app
  based , need to make sure if app based read their app structure then can
  be do follow standard")

## Problem
Knowledge today is one set of files per app (`.fspec/knowledge/apps/<app>/`)
plus common files. A large app, such as a Django project with many Django
apps or a FastAPI service with many packages, has parts with their own rules
and lessons. One `architecture.md` for the whole app either grows past its
token budget or leaves those parts out. Agents then load too much or too
little.

## Decision
1. The config gets `[knowledge] mode = "common" | "apps"`, default
   `"common"`. `fspec init --knowledge common|apps` sets it. Without the
   flag, init keeps an existing value, else writes `"common"`. When the flag
   differs from an existing config, init changes only that one line and
   reports the config as updated (the second exception to "never
   overwrite", after a broken launcher).
2. `/fspec:init` asks the user exactly one question before it runs init:
   common or app-based. Suggested answer: `common` for a small project,
   `apps` for a project with several apps or modules.
3. In `apps` mode, init reads the real structure of each app and follows
   the framework's standard layout to find its modules. Each module is
   recorded with the file that proves it:
   - Django: every folder with `apps.py` (source: that `apps.py`).
   - Other Python: the packages (folders with `__init__.py`) directly
     inside the main package. The main package is the top-level package
     that holds `main.py` or `app.py`, else the only top-level package
     (source: the module's `__init__.py`).
   - Node: each folder directly under `app/` or `src/app/` (Next.js route
     segments; a route group's parentheses are dropped from the name), else
     each folder under `src/features/`, else each folder under `src/`
     (source: the folder's `page`, `layout` or `route` file, else its first
     file).
   - Skipped everywhere: hidden folders, `_` folders, `tests`, `test`,
     `migrations`, `alembic`, `scripts`, `venv`, `node_modules`,
     `__pycache__`, and folders of other nested apps.
   - None found: no module files and the warning `no_modules`. More than
     50: the first 50 by path and the warning `modules_capped`.
4. Each module gets `.fspec/knowledge/apps/<app>/modules/<module>.md`: front
   matter `paths: [<module folder>/**]` and `source: <proof file>`, then
   empty headings (Purpose, Key files, Rules, Lessons). Nothing is invented;
   `/fspec:init` and `/fspec:done` fill them later from real code. Module
   files are create-only, like every init file.
5. `fspec context <spec>` in `apps` mode also returns the module files of
   the spec's app whose `paths` overlap the spec's `code` or `tests`
   entries, using trace's glob matcher. A spec with neither gets no module
   files; another app's module files are never returned. A module file
   without valid `paths` is named in a warning and not loaded. In `common`
   mode context does not change, and module files are never loaded.

## Consequences
- Small projects see no change (`common` is the default).
- Large apps load only the module notes for the code a spec touches, which
  keeps context within `[agents] max_context_tokens` (D0027).
- Detection is a fixed rule set in the CLI (brief section 4). Other
  frameworks (Rails, Go, monorepo package folders) can be added later by a
  proposal.
- Two globs overlap when some path could match both. The check walks both
  globs segment by segment with trace's glob rules (`**` spans folders); two
  names that both hold wildcards are taken to overlap. So it may load a
  module that no real file links to, but it never misses one that does.
  An entry ending in `/` means everything below that folder, as in
  `fspec map`.

## Amendment (2026-12-01, product owner, owner-accepted recommendations)

Changed by owner-accepted recommendation
(`docs/proposals/2026-12-01-step-1-4-review-followups.md` items 3, 21 and 22):

- Point 2: `/fspec:init` no longer asks the knowledge mode. It uses the
  suggested mode (`common` for a small project, `apps` for a project with
  several apps or modules), says it in one line, and says how to change it
  later (`fspec init --knowledge <mode>`) (SKILL-INIT-AC01).
- Point 3, other Python: the main package is also looked for under `src/`
  (PyPA `src/<pkg>/` layout); for a flat app with `main.py` or `app.py` at
  its root, the modules are the top-level packages next to that file.
- Point 3, Node: after `app/` and `src/app/`, the folders under `pages/` or
  `src/pages/` (Next.js pages router), then `src/features/`, then `src/`
  (CLI-INIT-AC06).
