---
id: HOST-SPECKIT
title: Spec Kit extension: prove ACs after /speckit.implement
status: draft
owner: akmamun
app: plugin
code: [plugin/integrations/speckit/]
tests: [plugin/cli/tests/test_host_speckit.py, evals/host-speckit/]
depends_on: [ADOPT, CLI-VALIDATE, CLI-TRACE]
last_reviewed: 2026-12-01
---

# Spec Kit extension: prove ACs after /speckit.implement

## Purpose

Spec Kit teams get specone's proof without leaving Spec Kit (D0031 item 2,
use case 3). specone ships a Spec Kit extension whose `after_implement` hook
refreshes the adoption of the current feature and runs
`specone validate --require-tests` and `specone trace` on it, so the agent
reports every acceptance scenario that no test covers before it says
"done". All checking is done by the specone CLI; the extension's command file
only tells the agent which commands to run and how to report them.

## Users and scenarios

- A developer finishes `/speckit.implement` for `specs/003-user-auth`; the hook runs and lists `SK003-USER-AUTH-AC02` as untested.
- A team adds specone as a submodule on the `dist` branch and installs the extension with `specify extension add --dev tools/specone/plugin/integrations/speckit`.

## Requirements

- When the extension is installed, Spec Kit shall register one mandatory `after_implement` hook and one command.
- When the hook runs, the system shall adopt the current feature and check it with `specone validate --require-tests` and `specone trace`.
- When specone cannot run, the system shall say why and give the command that fixes it.
- When the hook runs, the system shall not change code, specs or Spec Kit files.

## Acceptance criteria

### HOST-SPECKIT-AC01: Extension manifest Spec Kit accepts

- **Given** the folder `plugin/integrations/speckit/` with `extension.yml` (schema_version `"1.0"`, extension id `specone`, `effect: read-only`), a `README.md`, and `commands/verify.md`
- **When** a test checks the manifest against the Spec Kit extension rules read from the official docs (`docs/extensions/api.md` and `developing.md` of github/spec-kit), and the eval installs it with `specify extension add --dev <folder>` in a scratch Spec Kit project
- **Then** the manifest declares one command `speckit.specone.verify` (name in the `speckit.{ext-id}.{command}` form) and one hook `after_implement` with `command: speckit.specone.verify` and `optional: false`; `requires.speckit_version` names the version the rules were read from; the install succeeds and `.specify/extensions.yml` lists the hook as enabled

### HOST-SPECKIT-AC02: After implement, untested ACs are reported

- **Given** a Spec Kit feature `specs/003-user-auth/` with three acceptance scenarios, and tests that mention the AC IDs of two of them
- **When** the `after_implement` hook runs `speckit.specone.verify` for that feature
- **Then** the command runs, through the project's launcher `.specone/bin/specone`, `specone adopt specs/003-user-auth --json`, then `specone validate --require-tests <ID>` and `specone trace <ID>` with the ID adopt returned; the agent's report names the untested AC with its scenario text and says the feature is not proven; and with all three tested the report says every AC is traced to a test

### HOST-SPECKIT-AC03: Clear message when specone cannot run

- **Given** a Spec Kit project where `.specone/bin/specone` is missing (specone not initialised), or the launcher exits 2 because the CLI is missing
- **When** the hook runs
- **Then** the report says specone is not set up and gives the exact command to run (`tools/specone/specone init` for the submodule install), does not claim the feature is proven or unproven, and does not stop the rest of the Spec Kit flow

### HOST-SPECKIT-AC04: The hook changes nothing

- **Given** a Spec Kit project after `/speckit.implement`
- **When** the hook runs, with or without untested ACs
- **Then** no source, test, Spec Kit file (`specs/<name>/`, `.specify/`) or specone spec written by hand is changed; only adopt's own mapping file and generated spec may be written (ADOPT-AC04, ADOPT-AC05); and the command file tells the agent not to edit code or tests to fix a gap, only to report it

## Constraints and non-goals

- Format source: github/spec-kit `extensions/template/extension.yml`, `docs/extensions/api.md` (hook events, `.specify/extensions.yml`, hook message format) and `docs/extensions/cli.md` (`specify extension add --dev`), read 2026-12-01 at Spec Kit 1.4.x. Hooks there are agent commands (`EXECUTE_COMMAND`), not shell scripts, so the command file must stay short and send all logic to the CLI.
- Install path for now is the submodule on the slim `dist` branch (D0029, owner 2026-12-01); the `dist` branch carries `plugin/`, so `tools/specone/plugin/integrations/speckit` exists there. No catalog submission now.
- The launcher is the portable one approved on 2026-12-01 (proposal easy-on-every-platform item 2), so the hook works for teammates and CI after `git clone --recursive`.
- "Proven" means `specone validate --require-tests <ID>` passes after `specone adopt`, as in `docs/USE_CASES.md` (use case 3). A single `specone verify` command is a Phase 2 spec (CLI-VERIFY); this command switches to it only through a change to this spec.
- In a project with two or more apps, a feature adopted for the first time needs `--app` (ADOPT-AC06): the command asks the user which app and runs adopt again with `--app <name>`.
- CI (use case 6) runs `.specone/bin/specone adopt --check` (ADOPT-AC07) before `specone validate --require-tests`, so a Spec Kit change that was never adopted fails the check instead of passing unseen.
- Non-goal: `before_*` hooks, other Spec Kit events, or Spec Kit presets.
- Non-goal: `specone init --tools speckit` (INSTALL-ANY-TOOL is approved and unchanged; Spec Kit installs its own extensions).

## Glossary

- **Spec Kit extension:** a folder with `extension.yml` and command files that `specify extension add` installs into `.specify/extensions/<id>/`.
- **after_implement hook:** a Spec Kit hook event that the `/speckit.implement` command runs after implementation; `optional: false` makes it run without asking.

## Open questions

- [x] Hook mandatory (`optional: false`) or optional with a prompt. Recommended: mandatory, since the check is read-only and fast. **Decided 2026-12-01:** the recommended answer, accepted by the product owner.
- [x] Should a gap make the agent stop with a failure, or only report it. Recommended: report only; CI enforces with `specone validate --require-tests` (use case 6). **Decided 2026-12-01:** the recommended answer, accepted by the product owner.
- [x] Folder in the specone repo: `plugin/integrations/speckit/` (ships on the `dist` branch, outside the Claude Code plugin's components). Recommended: yes. **Decided 2026-12-01:** the recommended answer, accepted by the product owner.

## History

- 2026-12-01: Created as a draft for Step 1.4 (host tools Spec Kit and Superpowers chosen by the owner). ACs not approved.
- 2026-12-01: ACs approved by the product owner (akmamun), owner-accepted recommendation. Open questions decided with their recommended answers.
- 2026-12-01: Changed by owner-accepted recommendation (Phase 1 checkpoint Q2 and Q3; docs/proposals/2026-12-01-step-1-6-followups.md item 34): Constraints name the commands that work today (`specone verify` is the Phase 2 spec CLI-VERIFY), the `--app` question for a multi-app project, and `specone adopt --check` in CI.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
