# Done: knowledge items

Read by the done skill in step 3 (and for a blocked or handoff curator).
Follow it as if it were written there.

Ask every question as [questions.md](questions.md) says: with the
AskUserQuestion tool when it is present, else as lettered text.

## App items

- Write each `app` item into `.specone/knowledge/apps/<app>/` (in `apps`
  mode a module file may be the target), each entry with its line
  `<!-- source: <source>, updated: <today> -->`. A `patterns.md` item
  goes into `patterns/<spec-id-lower>.md` in that folder (make the
  folder and file when needed, same `## ` entry format); never edit
  the app's `patterns.md`. In each entry,
  `Paths` lists only the files the pattern is about, never a whole
  folder tree (`specone validate` warns `pattern_paths_broad` above 10
  files).

## Common items, checks and record

- Show `common` items as a proposal only, for the project owner to copy
  by hand, under the line "Common knowledge proposal (not written):".
  Write nothing in `.specone/knowledge/common`.
- Run `specone validate --json`. For each `knowledge_source_missing`,
  correct the source from the code or drop the entry: the CLI refuses
  the knowledge record and done while one is open.
  After writing the knowledge files, run `specone context <ID> --json`
  once; for each file it flags `file_over_budget` (1,500 tokens unless
  `[knowledge] file_token_budget` says otherwise), shorten that file.
- Record the step: `specone knowledge record <ID> --summary - --json`
  with one line per entry written; with no items,
  `specone knowledge record <ID> --nothing-new --reason - --json` with
  the curator's reason, and print exactly "no knowledge updates". The
  CLI refuses done without this record.

## Blocked and handoff

- Curator returns `{"status": "blocked", "question": ...}`: write a `- TODO`
  line with the question in the file it names, then go on.
- `{"status": "handoff", "notes": ...}`: run `specone handoff <ID> --note - --json`
  (stdin: <its notes>) and start a fresh curator from
  step 0's context and `.specone/state/<ID>.handoff.md` only.
