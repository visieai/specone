# Design: Common token files on the secret list (SECRET-LIST)

## Host plan

None.

## Approach

`plugin/cli/src/specone/secrets.py` stays the one matcher (stdlib only, so the
review test can still load it from its file). `DENYLIST` grows to 27 patterns
of three kinds: name (no `/`), path (inner `/`) and folder (ends in `/`).
`ENV_EXAMPLES` holds the three example env files; the `.env.*` built-in skips
them. A frozen `SecretRules` holds the project root (as given and resolved),
the parsed `[secrets] files` entries (gitignore glob turned into a regular
expression; `!` entries as exact lower-case root-relative paths), the first
error message and the entries that touch specone's own files.
`parse_rules(config, root)` builds it from a loaded config (fail safe: any bad
entry drops every `!` entry; adding entries still apply); `load_rules(start)`
finds the project from a folder and reads `.specone/config.toml` with
`read_bounded` (regular file, no link, at most 1 MB), else the built-in list
with `cwd` as the root. `secret_match(path, rules)` returns the matched file or
path to show (`.kube/config`, `.ssh/config`), or None; `is_secret(path, rules)`
is its bool. Without `rules`, the active rules apply: `cli.main` activates the
project's rules for the command (`secrets.active(...)`, reset afterwards), so
the walker, `read_bounded` and every caller apply `[secrets] files` without
passing it around. Callers pass the full path, never `path.name`.

The hook (`guard.py`) loads the rules from the call's `cwd`, checks each whole
value (joined to `cwd`, plus its link target) and the trailing-glob and folder
forms, uses the rules' samples and literal pieces for globs and long commands,
and refuses agent writes of `[secrets]` in `.specone/config.toml` (Edit, Write
or MultiEdit text naming `secrets`, a Write while the file has `[secrets]`, and
any Bash write of the file, found like HUMAN-ONLY-AC06 proof files). Grep
`glob` and Glob `pattern` values never get the `!` allowance. The command-name
list the `--force` check needs becomes a constant (kept equal to the commands by
a test), so the hook reads no source file (SECRET-GUARD-AC03).

`init.py` builds deny rules per kind (`X(name)`, `X(**/a/b)`, `X(**/dir/**)`,
`X(/anchored)`) for the list and the valid adding entries (not those that
would hit specone's own files), appends only missing ones, and warns
`secret_allow_denied` for each existing example env file or `!` file a deny
rule in the settings still matches. `validate.py` reports
`secrets_config_invalid` (error) and `secrets_entry_ignored` (warning);
`init`, `findings scope` and `audit` add `secrets_config_invalid` as a
warning. `audit.private_settings` counts a setting file a user entry makes
secret as unreadable. The review Action's `secrets.py` mirrors the list, the
exception and the path and folder rules, and takes adding entries from the
base and head `.specone/config.toml` (union; `!` never). Skills, agents and
docs name the list; `evals/mass/fixtures/secrets/` becomes `secret-values/`.

Rejected: a cache that finds the project per file (stale in long runs and
tests); passing the rules through every caller (about 20 call sites, easy to
miss one).

Claude Code permission syntax checked on 2026-12-23 at
https://code.claude.com/docs/en/permissions: Read/Edit rules use gitignore
syntax; a bare name matches at any depth; `/path` is relative to the settings
source (the project); `**/` reaches any folder; an allow rule cannot carve an
exception out of a deny rule. Sandbox keys (settings reference):
`sandbox.filesystem.denyRead`, `sandbox.filesystem.allowRead`.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/secrets.py | list, rules, matcher, active rules | SECRET-LIST-AC01, SECRET-LIST-AC02, SECRET-LIST-AC03, SECRET-LIST-AC04, SECRET-LIST-AC05 |
| plugin/cli/src/specone/cli.py | activate the project's rules per command | SECRET-LIST-AC04 |
| plugin/cli/src/specone/guard.py | whole-path checks, project rules, `[secrets]` write guard, constant command names | SECRET-LIST-AC06 |
| plugin/cli/src/specone/init.py | deny rule forms, added entries, warnings | SECRET-LIST-AC05, SECRET-LIST-AC08 |
| plugin/cli/src/specone/validate.py | `secrets_config_invalid`, `secrets_entry_ignored` | SECRET-LIST-AC05 |
| plugin/cli/src/specone/findings.py | full paths; config warning in scope | SECRET-LIST-AC03, SECRET-LIST-AC05, SECRET-LIST-AC07 |
| plugin/cli/src/specone/context.py | full paths | SECRET-LIST-AC03, SECRET-LIST-AC07 |
| plugin/cli/src/specone/map.py | full paths | SECRET-LIST-AC03, SECRET-LIST-AC07 |
| plugin/cli/src/specone/knowledge.py | full paths | SECRET-LIST-AC03, SECRET-LIST-AC07 |
| plugin/cli/src/specone/audit.py | full paths, secret setting files unreadable, config warning | SECRET-LIST-AC05, SECRET-LIST-AC07 |
| plugin/cli/src/specone/stack/files.py | full paths | SECRET-LIST-AC03 |
| review/src/specone_review/secrets.py | mirror list and rules, added entries | SECRET-LIST-AC07 |
| review/src/specone_review/run.py | base and head entries | SECRET-LIST-AC07 |
| specs/features/plugin-base/spec.md | `shared:secret-files` block | SECRET-LIST-AC09 |
| plugin/skills/*/SKILL.md, plugin/agents/*.md, plugin/cli/src/specone/templates/ | block and agent lines (`make skills`) | SECRET-LIST-AC09 |
| docs/install.md, docs/security.md, docs/guide.md, docs/cli-json.md, plugin/cli/ARCHITECTURE.md, README.md | list, limits, setting | SECRET-LIST-AC09 |
| evals/mass/fixtures/secrets/ and its references | rename to `secret-values/` | SECRET-LIST-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| tomllib, fnmatch, re, posixpath | Python 3.11+ stdlib | already used in project.py and secrets.py |
| Claude Code `permissions.deny` Read/Edit rules | current docs | https://code.claude.com/docs/en/permissions, read 2026-12-23 |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for the list, matcher, example env files and path and folder rules (covers: SECRET-LIST-AC01, SECRET-LIST-AC02, SECRET-LIST-AC03; reuse: SecretsAC03Test (plugin/cli/tests/test_project.py:278))
- [x] 1.2 Write failing tests for `[secrets] files` and its fail-safe rules (covers: SECRET-LIST-AC04, SECRET-LIST-AC05; reuse: PrivateCase (plugin/cli/tests/test_audit_private.py:114))
- [x] 1.3 Write failing tests for the hook (covers: SECRET-LIST-AC06; reuse: call (plugin/cli/tests/test_guard.py:55))
- [x] 1.4 Write failing tests for diffs, the Action, context, map, knowledge and audit (covers: SECRET-LIST-AC07; reuse: _load_cli_secrets (review/tests/test_review_secrets.py:115))
- [x] 1.5 Write failing tests for init deny rules and warnings (covers: SECRET-LIST-AC08; reuse: claude_settings_file (plugin/cli/src/specone/init.py:861))
- [x] 1.6 Write failing tests for skills, agents and docs (covers: SECRET-LIST-AC09; reuse: shared_blocks (plugin/cli/tests/test_plugin_files.py:87))
- [x] 2.1 Matcher, rules and active rules in secrets.py and cli.py; callers pass paths (covers: SECRET-LIST-AC01, SECRET-LIST-AC02, SECRET-LIST-AC03, SECRET-LIST-AC04; reuse: is_secret (plugin/cli/src/specone/secrets.py:208))
- [x] 2.2 Config checks and warnings in validate, init, findings scope and audit (covers: SECRET-LIST-AC05; reuse: private_packages (plugin/cli/src/specone/audit.py:201))
- [x] 2.3 Hook: whole paths, project rules, `[secrets]` write guard (covers: SECRET-LIST-AC06; reuse: named_secret (plugin/cli/src/specone/guard.py:122))
- [x] 2.4 Diffs, readers, audit settings and the Action mirror (covers: SECRET-LIST-AC07; reuse: _secret_hunk (review/src/specone_review/prompts.py:150))
- [x] 2.5 init deny rules and `secret_allow_denied` (covers: SECRET-LIST-AC08; reuse: claude_deny_rules (plugin/cli/src/specone/init.py:813))
- [x] 2.6 Skills block, agents, docs, README and the fixture rename (covers: SECRET-LIST-AC09; new pattern: none, text only)
