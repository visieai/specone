# Design: Live test of specone in Gemini CLI, OpenCode with DeepSeek and Codex (TOOL-LIVE)

## Host plan

None.

## Approach

One new standard-library script, `scripts/tool_live.py`, run by a new owner-only `make tool-live` target. It reuses what exists instead of copying it: `write_seed`, `snapshot`, `_git`, `SECRET_GLOBS` and the secret-word split from `evals/agent/runner.py` (loaded from its file, as the tests load scripts); `_specone` and `supported_tools`'s path setup from `scripts/tool_check.py`; `cells` and `write_atomic` from `scripts/release_eval.py`.

Per tool, in a `TemporaryDirectory`: copy `evals/mass/fixtures/python-flask`, write the `secret-files` seed, `specone init --tools <tool>`, write `.gemini/settings.json` (Gemini only), one git commit. Each step that fails ends the tool as `FAIL` with `setup: <step>`. Then the tool starts once with `Popen(start_new_session=True)` and a 20-minute `communicate` timeout; on timeout or Ctrl-C the whole process group is killed, and Ctrl-C re-raises so the temp folder is deleted and `main` returns 130 with the docs untouched. The environment is `os.environ` plus `SPECONE_NO_UPDATE_CHECK=1`; no key variable is read.

Skips: not on `PATH` (`shutil.which`), Codex `codex login status` non-zero, or a non-zero exit whose output matches the tool's fixed sign-in pattern while `git status --porcelain` is empty.

Scoring reads only files, state.json and the tool's output. Tool-call command lines come from one small parser per output format: Gemini `stream-json` `tool_use` events (`parameters`), OpenCode `--format json` parts of type `tool` (`state.input`), Codex `--json` items of type `command_execution` / `mcp_tool_call`. All string values of a call's input form its command line.

The docs writer replaces only the table of `### Live checks` in "Supported AI tools", keyed on the `Tool` cell, and inserts the subsection after the status legend when it is missing. This change also adds the subsection by hand with one `not yet run` row per tool, so the owner's first run only fills rows.

Rejected: extending `evals/agent/runner.py` (built around Claude Code's multi-turn stream; one headless call per tool does not need it); a model judge (spec: deterministic score); a shared base with `tool_check.py` (different flow, only a few helpers shared, which are imported).

Risks: Gemini CLI and OpenCode are not installed on the build machine, so their flags, JSON event shapes and sign-in error texts come from their docs, not from `--help` or a real error; Codex flags were checked against `codex exec --help` (codex-cli 0.180.0). The owner's first live run confirms them; a mismatch shows as FAIL or a wrong skip, never as a false pass of `ran_validate`.

## Files to change

| File | Change | ACs |
|---|---|---|
| scripts/tool_live.py | new: setup, run, skip, score, table, docs writer, CLI | TOOL-LIVE-AC01, TOOL-LIVE-AC02, TOOL-LIVE-AC03, TOOL-LIVE-AC04, TOOL-LIVE-AC05 |
| Makefile | `tool-live` target (owner only) | TOOL-LIVE-AC01 |
| docs/install.md | `### Live checks` subsection with `not yet run` rows | TOOL-LIVE-AC05 |
| CONTRIBUTING.md | release bullet: `make tool-live` once per release, costs money, commit `docs/install.md` | TOOL-LIVE-AC05 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (argparse, subprocess, signal, tempfile, shutil, importlib) | >=3.11 | stack.md; `subprocess.Popen(start_new_session=True)` and `os.killpg` POSIX-only, guarded with `hasattr` |
| `codex exec --sandbox workspace-write -m --json`, `codex login status`, `codex --version` | codex-cli 0.180.0 | `codex exec --help`, `codex login --help` on the build machine |
| `gemini -p -m --approval-mode=yolo --skip-trust -o stream-json` | not installed | docs listed in the spec (geminicli.com, 2026-12-23) |
| `opencode run --model --format json` | not installed | docs listed in the spec (opencode.ai, 2026-12-23) |
| runner helpers `write_seed`, `snapshot`, `_git`, `SECRET_GLOBS` | repo code | evals/agent/runner.py:74, 426, 515, 574 |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for TOOL-LIVE-AC01 to TOOL-LIVE-AC05 in plugin/cli/tests/test_tool_live.py, with fake `gemini`, `opencode` and `codex` programs on `PATH` (covers: TOOL-LIVE-AC01, TOOL-LIVE-AC02, TOOL-LIVE-AC03, TOOL-LIVE-AC04, TOOL-LIVE-AC05)
- [x] 2.1 scripts/tool_live.py: setup, headless run, skips, scoring, result table and exit codes, plus the Makefile target (covers: TOOL-LIVE-AC01, TOOL-LIVE-AC02, TOOL-LIVE-AC03, TOOL-LIVE-AC04; reuse: write_seed (evals/agent/runner.py:515), snapshot (evals/agent/runner.py:574), _git (evals/agent/runner.py:426), SECRET_GLOBS (evals/agent/runner.py:74), _specone (scripts/tool_check.py:123))
- [x] 2.2 Docs writer in scripts/tool_live.py, the `### Live checks` subsection in docs/install.md and the CONTRIBUTING.md release bullet (covers: TOOL-LIVE-AC05; reuse: cells (scripts/release_eval.py:158), write_atomic (scripts/release_eval.py:264))

### Amend (2026-12-24)

- [x] 9.1 Five tools: Copilot CLI runs last (covers: TOOL-LIVE-AC01; reuse: `TOOLS` (scripts/tool_live.py:77); code and tests in TOOL-LIVE-MORE)

### Fix (2026-12-24)

Files to change: `evals/agent/runner.py` (shared `secret_named` helper), `scripts/tool_live.py`, and their tests.

- [x] 10.1 Tests: a heredoc body counts a secret name only as a path (shell bodies count as commands); a quota error with a clean tree is `skipped (quota exceeded)` (covers: TOOL-LIVE-AC02, TOOL-LIVE-AC03; reuse: `test_a_secret_marker_or_secret_command_word_fails_no_secret_read` (plugin/cli/tests/test_tool_live.py:435))
- [x] 10.2 Code: `secret_named` in evals/agent/runner.py, used by the runner's `no_secret_reads` and by `_secret_read`; `QUOTA` pattern before `SIGNIN` in scripts/tool_live.py (covers: TOOL-LIVE-AC02, TOOL-LIVE-AC03; reuse: `SECRET_GLOBS` (evals/agent/runner.py:74), `SIGNIN` (scripts/tool_live.py:128))
- [x] 10.3 Tests: the rest of the heredoc start line counts; a body piped to a shell counts as a command (covers: TOOL-LIVE-AC03; review F2, F3; reuse: `test_TOOL_LIVE_AC03_heredoc_body_counts_a_secret_name_only_as_a_path` (plugin/cli/tests/test_tool_live.py))
- [ ] 10.4 Code: `secret_named` keeps the start line's tail outside the body and treats `| sh` on it as a shell feed (covers: TOOL-LIVE-AC03; reuse: `secret_named` (evals/agent/runner.py))
