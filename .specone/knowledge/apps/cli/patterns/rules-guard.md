# Patterns: project rules, guard (cli)

## Which commands the guard keeps human-only

- Use: `plugin/cli/src/specone/guard.py:140`
- Paths: `plugin/cli/src/specone/guard.py`, `plugin/cli/src/specone/cli.py`
- Rule: Human-only commands (HUMAN-ONLY): `specone guard` refuses agent Bash runs of `approve`, `findings waive`, the removed `findings accept` and `--force`, and agent writes to a spec's `state.json`/`review.sarif`; parsing is quote- and heredoc-aware, one pass, capped at 64 KB. Skills show the owner `! <cli> ...` and re-check with `state get` / `findings list`. The CLI rejects shortened options (`allow_abbrev=False`) so flags are seen by full name.

## How the guard checks a very long command for secrets

- Use: `plugin/cli/src/specone/guard.py:306`
- Paths: `plugin/cli/src/specone/guard.py`
- Rule: The secret check in `specone guard` (SECRET-GUARD-AC03) splits a Bash command over 64,000 characters without shlex: quotes removed, each distinct word checked once with backslashes dropped and as `/`; shlex is quadratic on one very long word.

## How the move into spec_review is guarded

- Use: `plugin/cli/src/specone/workflow.py:834`
- Paths: `plugin/cli/src/specone/workflow.py`
- Rule: Spec review guard (SPEC-REVIEW-GUARD): a move into `spec_review` runs `validate` for the spec and refuses (not forceable) on text errors; `_STATE_ERRORS` (`approval_stale`, `untested_ac`) come from the spec's state and never refuse, so reopening works from any state. <!-- source: plugin/cli/src/specone/workflow.py:830, updated: 2026-12-08 -->

## How to show the approve command

- Use: `plugin/cli/src/specone/state.py:196`
- Paths: `plugin/cli/src/specone/state.py`, `plugin/cli/src/specone/approve.py`
- Rule: Shown approve command (APPROVE-BY-DEFAULT): `specone approve` takes the approver from git `user.name` when `--by` is missing or blank. Never hand-write the `specone approve <ID>` text in a message: use `approve_hint` in `plugin/cli/src/specone/state.py` (the command plus the `--by "<name>"` note; `purpose` goes between them), or `reapprove_hint` in `approve.py` for re-approval. <!-- source: plugin/cli/src/specone/state.py:195, updated: 2026-12-09 -->
