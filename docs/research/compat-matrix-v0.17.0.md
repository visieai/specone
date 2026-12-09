# Compatibility matrix: specone v0.17.0 (2026-12-09)

Release gate for v0.17.0: every tool `specone init --tools` supports, on a
clean temp project, with the release branch's CLI. No model calls. Same
method as [the v0.16.0 matrix](compat-matrix-v0.16.0.md).

## Setup

- CLI: specone 0.17.0 (branch `release/v0.17.0`, run from source with
  `python -P -m specone`).
- Machine: macOS 27.2.1 (arm64), Python 3.15.2, git 2.54.0.
- Live clients installed: Claude Code 2.1.332, Codex CLI 0.174.0, GitHub
  Copilot CLI 1.0.123. The other seven tools are not installed, so they are
  checked at file level only.
- Each project: `git init`, a `package.json`, `specone init --tools <tool>`,
  a spec written by hand from `plugin/templates/feature-spec.md`
  (`scripts/tool_check.py`'s `spec_from_template`), one commit, then
  `specone validate`, `specone state set TOOLCHECK spec_review` and
  `specone state set TOOLCHECK approved`.
- `make tool-check` (now all 10 tools, TOOL-CHECK-ALL; it also runs in CI):
  `tool check: 10 tools, 0 failed`.

## Results

| Tool | init | Skills placed | Folder | `AGENTS.md` | validate (errors) | to `spec_review` | to `approved` | Live client check |
|---|---|---|---|---|---|---|---|---|
| claude | ok | 11, copy | `.claude/skills` | yes | ok (0) | ok | stops at approval by design | `claude plugin validate ./plugin --strict` and `claude plugin validate . --strict` passed |
| codex | ok | 11, copy | `.agents/skills` | yes | ok (0) | ok | stops at approval by design | `codex debug prompt-input`: all 11 skills and `AGENTS.md` in the model's input |
| cursor | ok | 11, copy | `.agents/skills` | yes | ok (0) | ok | stops at approval by design | not installed (file level) |
| gemini | ok | 11, copy | `.agents/skills` | yes | ok (0) | ok | stops at approval by design | not installed (file level) |
| antigravity | ok | 11, copy | `.agents/skills` | yes | ok (0) | ok | stops at approval by design | not installed (file level) |
| copilot | ok | 11, copy | `.agents/skills` | yes | ok (0) | ok | stops at approval by design | `copilot skill list`: all 11 `specone-*` skills listed |
| windsurf | ok | 11, copy | `.agents/skills` | yes | ok (0) | ok | stops at approval by design | not installed (file level) |
| cline | ok | 11, copy | `.cline/skills` | yes | ok (0) | ok | stops at approval by design | not installed (file level) |
| opencode | ok | 11, copy | `.agents/skills` | yes | ok (0) | ok | stops at approval by design | not installed (file level) |
| zed | ok | 11, copy | `.agents/skills` | yes | ok (0) | ok | stops at approval by design | not installed (file level) |

Every placed skill has a `SKILL.md`. The move to `approved` is refused with
`use_approve`: only a human approves (`specone approve <ID>`, HUMAN-ONLY),
so no spec was driven past `spec_review` without an AI and a human. The
states after approval (plan, implement, review, verify, done) need an AI
agent and are not part of this gate.

## What this does not show

- No full run (idea to done) in any tool other than Claude Code. Codex and
  Copilot stay "integration files verified" (D0055): their clients find the
  skills and `AGENTS.md`, but no build was run there.
- Hooks (secret-file and human-only guards) exist only in the Claude Code
  plugin; the other tools get them as instructions.
