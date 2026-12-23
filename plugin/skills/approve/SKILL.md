---
name: approve
description: Approve a spec's acceptance criteria as the owner, under your git name. Only a person can start it.
argument-hint: "[<ID>...] [--pr <N>] [--baseline]"
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" owner approve --exit-zero *)
license: MIT
metadata:
  spec: OWNER-COMMANDS
---

# specone approve

The owner's own step. Claude Code ran this command when the skill loaded,
with the owner's words as text on stdin (no shell reads them); it uses the
project's own specone when the project has one:

```!
"${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" owner approve --exit-zero <<'SPECONE_OWNER_WORDS_END'
$ARGUMENTS
SPECONE_OWNER_WORDS_END
```

Show its output and exit status as they are. Run nothing else. End with
the `Next:` line the output names. If it failed, show the error and no other
command: on a `refused (exit <N>)` line, show the error, that line and one
`Next:` line.

The one exception (FLOW-SHIP-AC01): when the approval succeeded, the words
named no `--pr`, and the `Next:` line is `/specone:spec <ID>` for the ID just
approved, load the spec skill with the Skill tool (`specone:spec`) and
continue the build of that spec in the same reply. On a refusal, with
`--pr`, or with any other next step, end with the `Next:` line.
