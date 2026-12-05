# 0010: Spec ID and acceptance-criterion ID format

- Status: accepted; partly superseded by 0031 (spec splitting is dropped, so
  sub-spec IDs such as `CLI-VALIDATE.1` and "keep their ID when a spec is
  split" no longer apply)
- Date: 2026-11-30
- Decided by: kickoff prompt examples (LOGIN-AC03, test_CLI_VALIDATE_AC02)

## Decision
- Spec ID: uppercase words joined by hyphens, 2 to 40 characters, for example
  `LOGIN` or `CLI-VALIDATE`. Sub-specs add a number: `CLI-VALIDATE.1`.
- AC ID: `<root spec ID>-AC<2 or 3 digits>`, for example `LOGIN-AC03`. AC IDs
  are never reused or renumbered **once the spec has been approved**, and keep
  their ID when a spec is split. Before the first approval (status `draft`,
  never approved) ACs may be renumbered freely.
- A test covers an AC when its file mentions the AC ID in hyphen form
  (`covers: CLI-VALIDATE-AC02`) or underscore form
  (`test_CLI_VALIDATE_AC02_...`).
- Specs live in `specs/features/<name>/spec.md`, where `<name>` is the
  lowercase spec ID (`specs/features/cli-validate/spec.md`).
