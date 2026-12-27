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
  folder and file when needed, same `## ` entry format); never add to
  the app's `patterns.md`. In each entry,
  `Paths` lists only the files the pattern is about, never a whole
  folder tree (`specone validate` warns `pattern_paths_broad` above 10
  files).
- Apply each `replace` and `drop` item in the file it names (relative to
  the app's knowledge folder): match `old` exactly and put `text` in its
  place (`replace`) or remove it (`drop`); skip an item whose `old` is
  not found. Skip an item whose `file` is absolute, has `..` or is not
  a `.md` file inside the app's knowledge folder, its real path (links
  followed) included. A `replace` or `drop`
  may change an existing entry in `patterns.md`; new pattern entries
  still go only into `patterns/<spec-id-lower>.md`.

## Common items, checks and record

- Show `common` items as a proposal only, for the project owner to copy
  by hand, under the line "Common knowledge proposal (not written):".
  Write nothing in `.specone/knowledge/common`.
- Run `specone validate --json`. For each `knowledge_source_missing`,
  correct the source from the code or drop the entry: the CLI refuses
  the knowledge record and done while one is open. For each
  `knowledge_source_moved` whose citation names a file the spec changed,
  check the fact and cite the checked line, or drop the entry.
  After writing the knowledge files, run `specone context <ID> --json`
  once; for each file it flags `file_over_budget` (1,500 tokens unless
  `[knowledge] file_token_budget` says otherwise), shorten that file.
- Record the step: `specone knowledge record <ID> --summary - --json`
  with one line per entry written, replaced or dropped; with no items,
  `specone knowledge record <ID> --nothing-new --reason - --json` with
  the curator's reason, and print exactly "no knowledge updates". The
  CLI refuses done without this record.

## Blocked and handoff

- Curator returns `{"status": "blocked", "question": ...}`: write a `- TODO`
  line with the question in the file it names, then go on.
- `{"status": "handoff", "notes": ...}`: run `specone handoff <ID> --note - --json`
  (stdin: <its notes>) and start a fresh curator from
  step 0's context and `.specone/state/<ID>.handoff.md` only.

## Without subagents or hooks

Read the `knowledge-curator` agent file
(`${CLAUDE_PLUGIN_ROOT}/agents/knowledge-curator.md`, or
`references/knowledge-curator.md` in this skill's folder) and draft the
knowledge items yourself in its update mode and by its rules. The same
write and record rules apply.
