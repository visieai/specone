---
name: approve
description: Approve a spec's acceptance criteria (its "done when" checks) under your git name. Only you can run this, not the AI.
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
"${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" owner approve --exit-zero <<'SPECONE_OWNER_WORDS_END_936e0ccb0e2ec1642ac6c17bdcfd197b'
$ARGUMENTS
SPECONE_OWNER_WORDS_END_936e0ccb0e2ec1642ac6c17bdcfd197b
```

Show its output and exit status as they are. Run nothing else. End with
the `Next:` line the output names. If it failed, show the error and no other
command: on a `refused (exit <N>)` line, show the error, that line and one
`Next:` line.

The one exception (FLOW-SHIP-AC01): when the approval succeeded, the words
named no `--pr`, and the `Next:` line is `/specone:spec <ID>` for the ID just
approved, continue the build of that spec in the same reply. Run
`specone context <ID> --json` (the CLI path above) and read `state.change_type`: for `fix`, load
the fix skill with the Skill tool (`specone:fix`) with the ID, so it resumes
at its reproduce step; else load the spec skill (`specone:spec`). On a
refusal, with `--pr`, or with any other next step, end with the `Next:` line.
