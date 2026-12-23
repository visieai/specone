---
name: waive
description: Waive an open review finding, or a dependency advisory for 30 days, as the owner, with your reason. Only a person can start it.
argument-hint: "<ID> <finding> <reason> | <advisory ID> <reason>"
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" owner waive --exit-zero *)
license: MIT
metadata:
  spec: OWNER-COMMANDS
---

# specone waive

The owner's own step. Claude Code ran this command when the skill loaded,
with the owner's words as text on stdin (no shell reads them); it uses the
project's own specone when the project has one:

```!
"${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" owner waive --exit-zero <<'SPECONE_OWNER_WORDS_END'
$ARGUMENTS
SPECONE_OWNER_WORDS_END
```

Show its output and exit status as they are. Run nothing else. End with
the `Next:` line the output names. If it failed, show the error and no other
command: on a `refused (exit <N>)` line, show the error, that line and one
`Next:` line.
