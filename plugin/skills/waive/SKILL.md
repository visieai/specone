---
name: waive
description: Set aside review findings with a reason type and your reason, or a dependency advisory (a known vulnerability) for 30 days. Only you can run this, not the AI.
argument-hint: "<ID> <finding>... <false-positive|accepted-risk|wont-fix> <reason> | <advisory ID> <reason>"
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" owner waive --exit-zero *)
license: MIT
metadata:
  spec: OWNER-COMMANDS
---

# specone waive

The owner sets aside one or more review findings of a spec with one reason
type and their own words: `false-positive` (the finding is wrong),
`accepted-risk` (it is real, and we accept the risk) or `wont-fix` (it is
real, and we will not fix it). An advisory, or a check ID from `specone audit`
(such as `secret-file:<file>`), takes only a reason and is kept for 30 days.

The owner's own step. Claude Code ran this command when the skill loaded,
with the owner's words as text on stdin (no shell reads them); it uses the
project's own specone when the project has one:

```!
"${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" owner waive --exit-zero <<'SPECONE_OWNER_WORDS_END_936e0ccb0e2ec1642ac6c17bdcfd197b'
$ARGUMENTS
SPECONE_OWNER_WORDS_END_936e0ccb0e2ec1642ac6c17bdcfd197b
```

Show its output and exit status as they are. Run nothing else. End with
the `Next:` line the output names. If it failed, show the error and no other
command: on a `refused (exit <N>)` line, show the error, that line and one
`Next:` line.
