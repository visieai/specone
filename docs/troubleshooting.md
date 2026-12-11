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
update. A tag install (such as `#v0.19.0`) does not move on `claude plugin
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
from the bundled one, because it may hold your changes. If you did not
change it, remove that folder and run `specone init --tools <tool>` again.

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

In Claude Code, the specone plugin's hook stops an agent from running
`specone approve` (also with `--pr`), `specone findings waive`,
`specone findings accept` or any specone command with `--force`, from
approving a pull request with `gh pr review --approve` or `gh api`, and from editing a spec's `state.json`
or `review.sarif` by hand. These are your decisions. Run the command the
agent shows you yourself, at the prompt with `!` in front (for example
`! specone approve CHECKOUT`), or in a terminal. The hook is a
safety net, not a sandbox: a script that calls the CLI itself is not
caught.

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
- `gh_missing`: install the GitHub CLI (`gh`), or run `specone approve <ID>`.
- `gh_not_logged_in`: run `gh auth login`.
- `gh_bad_output`: `gh` gave an answer specone could not read. Update `gh`
  and run it again.

## Is my email stored?

When you approve a spec, specone records the approver name (your git
`user.name`, or the name you pass with `--by` to approve under another
name) and the `user.name` and `user.email` from your git config, in the spec's
`state.json`, which you commit. Every git commit already carries the same
email, so this shows nothing new. To keep your email private, use GitHub's
noreply address in git (`git config user.email
<id>+<user>@users.noreply.github.com`); specone then stores that one.

## Something else

Run `specone next --json` and `specone validate --json`: each problem comes
with the fix to take. If that does not help, open an issue with the output
of `specone --version` and the command you ran.
