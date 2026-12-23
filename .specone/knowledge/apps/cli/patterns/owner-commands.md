## Owner-only skills that run a CLI command when they load

- Use: `plugin/skills/approve/SKILL.md:18` (a `!` block that runs `owner approve --exit-zero` with `$ARGUMENTS` in a heredoc quoted with `SPECONE_OWNER_WORDS_END`; `disable-model-invocation: true`; `allowed-tools` names only that command)
- Helper: `owner_only` in `scripts/dist.py` (skills with `disable-model-invocation: true` are left out of portable copies); `owner_ref` in `plugin/cli/src/specone/context.py` (`owner_command` is null when copied Claude Code skills exist)
- Paths: `plugin/skills/approve/SKILL.md`, `plugin/skills/waive/SKILL.md`, `plugin/cli/src/specone/owner.py`
<!-- source: scripts/dist.py:470, updated: 2026-12-22 -->

## OWNER-COMMANDS: specone owner <approve|waive>` hands the step to the project la

`specone owner <approve|waive>` hands the step to the project launcher `.specone/bin/specone` with `--json` passed on and the words on stdin. It sets `SPECONE_OWNER_DELEGATED` so the launcher's own run does not hand off again. It falls back to this CLI on Windows, when there is no launcher, or when an older launcher exits 2 without an `owner` command. A launcher JSON payload is passed through unchanged (OWNER-COMMANDS-AC01, AC02). `owner accept` was removed (WAIVE-ONE): it only answers with the waive command, `accepted-risk` type.

- Paths: `plugin/cli/src/specone/owner.py`
<!-- source: plugin/cli/src/specone/owner.py:246, updated: 2026-12-22 -->
