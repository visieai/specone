# Troubleshooting

Common problems when setting up or upgrading specone, and their fixes.
Installing is covered in [install.md](install.md).

## "specone needs Python 3.11 or newer"

specone needs Python 3.11 or newer and git, and no other Python packages.
Install a current Python from https://www.python.org/downloads/ (or
`uv python install 3.13`), then run the command again. Check with
`python3 --version` (on Windows, `py -3 --version`).

## `specone: command not found` after `uv tool install`

uv puts tools in a folder that may not be on your `PATH` yet. Run
`uv tool update-shell`, open a new terminal, and check with `specone
--version`. With pipx, run `pipx ensurepath`.

## The Claude Code commands are missing or old after an update

Claude Code loads a plugin when it starts, so restart Claude Code after any
update. A tag install (such as `#dist-v0.31.0`) does not move on `claude plugin
update`: reinstall with the new tag
([install.md](install.md#claude-code-plugin)), then restart. The commands
are named `/specone:<name>` (with a colon); see "`/specone:fix`,
`specone-fix` or `specone fix`?" below.

## `specone next` says "specone was upgraded"

Spec records written before 0.6 use the old names `po_review` (state) and
`po_finding` (metrics kind). Run `specone init` once in the project: it
updates them to `spec_review` and `spec_finding` and lists what it
changed (`migrated`). Commit the updated `state.json` and `metrics.json`
files.

## "skill folder(s) exist and differ from specone's"

`specone init --tools <tool>` never overwrites a skill folder that differs
from the bundled one on its own, because it may hold your changes. The
warning names the exact command that replaces it, for example
`.specone/bin/specone init --tools codex --replace-skills`: each conflicting
`specone-*` folder is moved whole to `.specone/backup/skills/<time>/` and the
current skill is copied in, so nothing is lost. Init lists `backup/` in
`.specone/.gitignore`, so backups are never committed. Delete the backup when
you no longer need it. Add `--dry-run` first to see what would change. Or remove
the folder by hand (after saving your changes) and run init again.

A link, a plain file or a tool folder outside the project is never replaced;
the warning says why and what to do by hand.

## The test command fails before any test runs

specone records red and green runs from your app's own test command. If
that command cannot start (a missing setting in your local environment
file, a missing service, an import error), specone sees a collection error,
not a failing test, and does not count the run. Run the test command by
hand first and fix the setup; specone never reads secret files for you.

## `/specone:fix`, `specone-fix` or `specone fix`?

One specone, three ways to call it. In Claude Code chat it is `/specone:fix`
(Claude Code names plugin commands `/<plugin>:<name>`). In other AI tools
you ask for the skill `specone-fix`. In a terminal, `specone <command>` is
the CLI the agent runs for you; there is no `specone fix` there, because a
fix needs the agent. See [where you type what](../README.md#where-you-type-what).

## Done is refused: `done_uncommitted`

Since v0.10.0, a spec reaches done only with every feature file committed,
and verify runs and reviews made with uncommitted changes do not count.
Commit your work, then run verify (and, when the refusal names the review,
the review step) again on the committed code: `/specone:spec <ID>` does
both. The spec's own folder and `.specone/` never count, except
`.specone/config.toml`, whose commands drive the runs. If the refusal says
the state is unknown, check that `git status` works in the project and that
`GIT_DIR` and `GIT_WORK_TREE` are not set. Then retry.

## Done is refused: `done_test_missing`

Since v0.10.0, done needs a configured test command. Set `test` in the
spec's front matter, or `test` or `check` for the app in
`.specone/config.toml`, then run verify again. `check` is the command your
CI runs, for example `check = "make check"` (it runs from the app's folder).

## "is a human-only command" or "written only by the specone CLI"

In Claude Code, the specone plugin's hook stops an agent from three
things. It cannot run `specone approve` (also with `--pr`),
`specone findings waive`, `specone findings accept`, `specone audit
waive`, `specone owner`, `specone state merge` (git's merge driver for
`state.json`: run `git merge` and git calls it) or any specone command
with `--force`. It cannot approve a pull request with
`gh pr review --approve` or `gh api`. It cannot edit a spec's `state.json`,
its `review.sarif` or `.specone/audit-waivers.toml` by hand. These are your decisions. Run the command the
agent shows you yourself: in Claude Code the slash command (for example
`/specone:approve CHECKOUT`, `/specone:waive` or `/specone:accept`, which
only a person can start), or the CLI command in a terminal. The hook is a
safety net, not a sandbox: a script that calls the CLI itself is not
caught (see [what the hook does not stop](security.md#stored-waivers)).

The hook reads the command as bash would: brace lists (`{--force,}`) and
`$'...'` escapes are expanded, and `specone.cmd`, `.exe`, `.bat` and `.py`,
in any letter case, count as the CLI. A specone command it cannot read
safely is refused as `a command too complex to check` (more than 256 words
from brace lists, or an escape it cannot place) or `a command too long to
check`. Run such a command yourself, written out plainly.

## Approving from a pull request

`specone approve <ID> --pr <n>` records nothing when it refuses; the
refusal code says why:

- `pr_not_for_spec`: the pull request does not change the spec's folder.
  Give the number of the spec's own pull request.
- `no_approving_review`: no approving review of the head commit. Ask a
  reviewer to approve the latest commit on GitHub.
- `reviewer_not_allowed`: the reviewer lacks write, maintain or admin
  access, or is the pull request's author. Ask another teammate to review.
- `head_differs`: the pull request's `spec.md` has other ACs than your
  local copy. Pull or check out the pull request's branch, then run it
  again.
- `gh_missing`: install the GitHub CLI (`gh`), or approve without `--pr`:
  `/specone:approve <ID>` in Claude Code, `specone approve <ID>` in a terminal.
- `gh_not_logged_in`: run `gh auth login`.
- `gh_bad_output`: `gh` gave an answer specone could not read. Update `gh`
  and run it again.

## Skill folders and init warnings

- Running `init` again changes nothing that is already in place
  (`unchanged`). A skill folder that differs from specone's (your edit, or
  a copy from an older specone) is a `conflict` and is left as it is
  ([above](#skill-folders-exist-and-differ-from-specones)).
- `init` only touches `specone-*` entries. Spec Kit's `speckit-*` skills,
  Superpowers and your own skills stay as they are.
- Cursor, Copilot, Cline and OpenCode also read `.claude/skills/`. With
  `claude` plus one of them, each skill shows twice there; init warns
  `skills_duplicated`.
- In a git repository init warns `tools_ignored` when a `.gitignore` rule
  hides the skills, `.specone` or `AGENTS.md`.
- When your project already has an `AGENTS.md`, init prints the specone
  section to add. Keep the line `<!-- specone -->` in it, so a later init
  knows the section is there.
- A linked skill is specone's own file. To customise one, replace the link
  with a copy first.

## Is my email stored?

When you approve a spec, specone records the approver name in the spec's
`state.json`, which you commit. The name is your git `user.name`, or the
name you pass with `--by` to approve under another name. It also records `user.name` and `user.email`
from your git config. Every git commit already carries the same
email, so this shows nothing new. To keep your email private, use GitHub's
noreply address in git (`git config user.email
<id>+<user>@users.noreply.github.com`); specone then stores that one.
Free text (`--note`, waiver reasons, questions, knowledge summaries) is
stored and committed as typed; only secret values are masked.

## Everyday situations

### Remove specone from a project

First uninstall the plugin or the CLI
([install.md](install.md#claude-code-plugin), uninstall lines under
"Claude Code plugin" and "One person: uv or pipx"). Then, in the project:

- delete `.specone/` (config, knowledge, launcher, local state and reports);
- delete the skill folders `.claude/skills/specone-*/` and
  `.agents/skills/specone-*/`;
- in `CLAUDE.md` (or `.claude/CLAUDE.md`), delete only the block from
  `<!-- specone:rule -->` to `<!-- /specone:rule -->`; if specone created
  the file, delete it;
- in an `AGENTS.md` you already had, delete only the `## specone` section;
  if specone created it, delete it;
- in `.claude/settings.json`, delete only the specone deny rules (the ones
  that keep secret files out of reach); keep your own settings.
- in `.gitattributes`, delete only the `merge=specone-state` line; if
  specone created the file, delete it; then run
  `git config --local --remove-section merge.specone-state`.

Keep `specs/features/` (the specs and their proof: approvals and test runs)
unless you want them gone.

### Cancel a spec

`specone state set <ID> cancelled`. `cancelled` is final: to build the idea
later, write a new spec with a new ID.

### Rename or split a spec

Before approval, rename the folder and the ID (in the front matter and the
AC IDs) by hand. After approval, cancel it and write new specs. An approved
AC ID is never reused or renumbered.

### Reopen a done spec

`specone state set <ID> draft`, change the spec, then re-approve it: move
it to `spec_review` (`specone state set <ID> spec_review`) and run
`specone approve <ID>`, or let `/specone:spec <ID>` take it through the
spec review and your approval. Then build again.

### Continue on another machine

Commit and push on the first machine, pull on the second, then run
`specone next <ID>`. The state and runs live in the committed `state.json`;
handoff notes in `.specone/state/` are local and do not travel.

### Update after a re-tagged release

A release tag moved to a new commit is not picked up by an update.
Uninstall and install the plugin again, and for the CLI run
`uv tool uninstall specone`, then the `uv tool install` line again (steps:
[install.md](install.md#claude-code-plugin) and
[install.md](install.md#one-person-uv-or-pipx)). Then restart Claude Code.

## `specone audit` lists every package as `private registry` or warns `registry_unrecorded`

Your lockfile resolves packages from a host that is not a public registry,
often a company proxy (Artifactory, Nexus) that mirrors npm or PyPI. specone
never sends such packages to OSV. If the proxy only mirrors public packages,
name its host in `.specone/config.toml`:

```toml
[audit]
public_registries = ["npm.acme.example"]
```

Only the host name: no `https://`, path, port or `@`.

The same goes for a `registry_unrecorded` warning: your project config
names a registry or index that is not public, and your lockfile does not
record where each package came from, so specone sends none of them. When
that index is a trusted public one (for example `download.pytorch.org`)
or a company proxy, add its host to `public_registries`: the packages with
no recorded source are then sent again. Naming packages in
`private_packages` alone does not do that; while the config names the
non-public index, every unrecorded package stays withheld. So when some
packages are truly private, add the index host to `public_registries` and
list those names in `private_packages`, which are then never sent:

```toml
[audit]
private_packages = ["@acme/*", "acme-core"]
```

## Something else

Run `specone next --json` and `specone validate --json`: each problem comes
with the fix to take. If that does not help, open an issue with the output
of `specone --version` and the command you ran.
