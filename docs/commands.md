# Commands

This page lists every skill and every CLI command, one line each. To see
which syntax to use in which tool, read the
[Where you type what](https://github.com/visieai/specone#where-you-type-what)
table in the README. Flags and JSON output are in [cli-json.md](cli-json.md).

## Skills

You type these in your AI tool. Day to day, they are all you need. A
stopped run (a question, your approval) goes on with the same command.

- `/specone:spec` or `$specone-spec`: build a feature from an idea, all the way to done; with a spec ID, pick up where it stopped.
- `/specone:fix` or `$specone-fix`: fix a bug with a test that fails first, then keeps the bug fixed.
- `/specone:status` or `$specone-status`: show the specs that are open or wait for you, count the finished ones, and say how to fix each problem.
- `/specone:security` or `$specone-security`: check the code and the dependencies for security problems, then help fix them.
- `/specone:init` or `$specone-init`: set specone up again or change its settings.
- `/specone:help` or `$specone-help`: list the main commands.
- `/specone:approve`: approve a spec's acceptance criteria. Only a person starts it; outside Claude Code, run `specone approve` in a terminal.
- `/specone:waive`: set aside a review finding or a dependency advisory, and give a reason. Only a person starts it; outside Claude Code, run `specone findings waive` or `specone audit waive` in a terminal.

The other skills (plan, implement, review, verify, done) are steps inside
`/specone:spec`. You do not run them yourself.

## CLI commands

The agent runs most of these for you. `specone --help` shows them in the
same three groups. Without `specone` on your PATH, use `.specone/bin/specone`
from the project root (Windows `.specone/bin/specone.cmd`).

### You use

- `specone init`: set up specone in this project.
- `specone status`: show what each spec needs next. With `--open`, list only the specs that are open or wait for you.
- `specone validate`: check specs, plans and knowledge sources. It can also check that every AC has a test.
- `specone audit`: check your dependency versions against OSV and write the security report.

### You decide

- `specone approve`: approve a spec's acceptance criteria under your git name. Only a person runs it.

### Used by the skills

- `specone adopt`: give Spec Kit scenarios and Superpowers plan tasks specone AC IDs.
- `specone amend`: record a changed AC and send the spec back for approval.
- `specone branch`: switch to the spec's build branch.
- `specone context`: print everything a skill needs about one spec.
- `specone findings`: record review findings, or waive them with a reason.
- `specone guard`: the hook that refuses secret files, human-only commands and proof-file writes.
- `specone handoff`: write a handoff note for the next session.
- `specone knowledge`: record that the knowledge step ran.
- `specone lane`: put a spec in the quick or full lane.
- `specone map`: map changed files to their specs and ACs.
- `specone metrics`: add metrics entries or record the summary.
- `specone new`: create a spec from the template.
- `specone next`: suggest the next step.
- `specone owner`: run an owner step (approve or waive) for the matching skill. Only a person runs it.
- `specone pr`: push a done spec's branch and open its pull request, after your yes.
- `specone stack`: detect the project's stack.
- `specone state`: read or change a spec's state.
- `specone superpowers`: adopt Superpowers plans as they are written.
- `specone testrun`: run the tests and record the result.
- `specone trace`: show which tests cover each acceptance criterion.
- `specone upgrade`: update specone the way it was installed. Only a person runs it.
