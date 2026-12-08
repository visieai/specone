# specone for Spec Kit

A [Spec Kit](https://github.com/github/spec-kit) extension. After
`/speckit.implement`, its mandatory `after_implement` hook runs
`/speckit.specone.verify`: specone gives each acceptance scenario of the
feature an AC ID (`specone adopt`), then `specone validate --require-tests` and
`specone trace` list every scenario that no test names. A gap is reported,
never a stop; CI enforces it (see "CI" below).

Needs Spec Kit 1.4.5 or newer. Spec and design:
`specs/features/host-speckit/` in the specone repository.

## Install

specone as a git submodule on its slim `dist` branch, then specone's own setup,
then the extension:

```sh
git submodule add -b dist https://github.com/visieai/specone.git tools/specone
tools/specone/specone init --tools codex   # your AI tool; leave out claude when you use the Claude Code plugin
specify extension add --dev tools/specone/plugin/integrations/speckit
```

`specone init` writes the project launcher `.specone/bin/specone` that the hook
calls, so teammates and CI only need `git clone --recursive`. When it finds
`.specify/`, `specone init` warns `speckit_found` and names `specone adopt`.
The extension needs specone as the submodule `tools/specone`: the install
command and the "not set up" fix use that path. With only the Claude Code
plugin, the launcher points at your local plugin copy and is kept out of
git, so add the submodule before you install the extension.

## Update

After updating the submodule, install the copy again (Spec Kit keeps its own
copy in `.specify/extensions/specone/`):

```sh
specify extension add --dev tools/specone/plugin/integrations/speckit --force
```

## What it changes

The command never edits your code, tests or Spec Kit files and runs no
tests (the manifest says `effect: read-only`). The only files
written are specone's own: `.specone/adopted.json` and the generated specs in
`specs/features/sk*/`.

If specone is not set up, the report says so and gives the fix
(`tools/specone/specone init`), and `/speckit.implement` goes on to its own
report.

## Apps

In a project with two or more apps in `.specone/config.toml`, a feature
adopted for the first time needs its app: the command asks which app and
runs `specone adopt <feature folder> --app <name>`. The app is kept in
`.specone/adopted.json`, so later runs need no `--app`.

## CI

Commit `.specone/adopted.json` and the generated specs. In CI, run:

```sh
tools/specone/specone adopt --check
tools/specone/specone validate --require-tests --from-state implementing
```

`specone adopt --check` writes nothing. It fails when the source changed
since the last adopt (a stale adoption). Adopt records line numbers, so it
also fails when lines only moved. Then run `specone adopt` and commit the
result.

## Windows

The launcher is a POSIX-shell/Python file. On Windows the command runs it as
`python .specone/bin/specone`; in a terminal, use `.specone\bin\specone.cmd`
(it tries `py -3`, then `python`).
