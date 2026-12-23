# The specone spec format, version 1

An open, plain-text format for feature specs that people and AI agents both
read and check. Any tool may read or write it; it is defined by specone,
not by a standards body. `specone validate` checks it, and
[`schemas/spec-format-1.schema.json`](schemas/spec-format-1.schema.json)
describes the front matter as JSON Schema. A test keeps this page, the
schema and the validator in agreement.

Format version: **1**. A change that breaks a valid v1 spec needs version 2.

## File and folder

One feature, one file: `specs/features/<id-lower>/spec.md` (the folder name
is the lower-case ID; the base folder is `specs_dir` in
`.specone/config.toml`). The plan sits next to it as `design.md`.

## Front matter

The file starts with a `---` block. Only this YAML subset is allowed:
`key: value`, `key: [a, b]`, `key: []`, and `key:` followed by `- item`
lines. Values are text; matching outer quotes are removed.

| Field | Required | Value |
|---|---|---|
| `id` | yes | Words of upper-case letters and digits, each starting with a letter, joined by `-`; 2 to 40 characters, with an optional `.<number>` suffix: `LOGIN`, `OAUTH2-LOGIN`, `CLI-VALIDATE.2`. Never reused. |
| `title` | yes | One line. |
| `status` | yes | The document's status, not the workflow state: `draft` (not built yet; `specone new` writes it), `active` (describes current behavior; the done step sets it) or `deprecated` (every AC retired; never built). |
| `owner` | yes | Who owns the spec. |
| `app` | no | The app name (or a list) from `[[apps]]` in the config. With a list, red, green and verify run the first listed app's commands; the other apps' tests run only through a spec-level `test` or the first app's `check`. |
| `code` | no | Globs of the code this spec owns. A folder ends in `/`. |
| `tests` | no | Globs of its test files. |
| `depends_on` | no | Spec IDs this one builds on. |
| `last_reviewed` | no | `YYYY-MM-DD`. |
| `test` | no | One test command for this spec, used before the app's `test` (for example when the full suite cannot run locally). Red, green and verify runs of it count. |
| `generated` | no | `specone adopt` on a spec generated from Spec Kit or Superpowers. |
| `source` | no | The file a generated spec was adopted from. |
| `ticket` | no | A ticket ID such as `PROJ-123`, or a URL. The done step copies it as plain text into the change note and the PR text. |

Other keys are allowed and kept.

## Sections

`## ` headings, in this order. Purpose, Acceptance criteria and Constraints
and non-goals are required; the others are recommended.

1. `## Purpose`: who needs it and why, one paragraph.
2. `## Users and scenarios`
3. `## Requirements`: "When <trigger>, the system shall <response>." The
   opener is one of When, While, If or Where; `specone validate` warns
   `requirement_form` about a requirement in another form.
4. `## Acceptance criteria`
5. `## Constraints and non-goals`
6. `## Glossary`
7. `## Open questions`: `- [ ] question` while open, `- [x] question: answer`
   once answered. A spec with an open question cannot be approved.
8. `## History`

## Acceptance criteria

Each AC is a `### ` heading under Acceptance criteria:

```text
### <ID>-AC01: <short title>

- **Given** <the starting situation>
- **When** <the action>
- **Then** <the result that a test can check>
```

- A spec that is not `deprecated` has at least one AC.
- The AC ID is the spec ID without its `.<number>` suffix, then `-AC` and
  two or three digits: `LOGIN-AC03` (also for spec `LOGIN.2`). AC IDs are
  never reused or renumbered once approved; a removed AC leaves a gap.
- Every AC has a Given, a When and a Then line (`And` and `But` lines may
  follow each).
- An approved AC is frozen. A change goes through a new approval and gets a
  History line.

## History

One line per change, newest last: `- YYYY-MM-DD: <what changed and why>`.
A change to an approved AC names who decided it.

When a later spec changes how an approved AC works, the AC text stays and
the older spec gets an amend line (AMENDED-BY; this is the one place that
defines the form):

`- YYYY-MM-DD: Amended by <SPEC>[-ACnn]: <ID>-ACnn[, <ID>-ACnn]: <what changed>. AC text unchanged.`

- `Changed by` is read the same way. Several sources are joined by `, ` or
  ` and `; `<SPEC>-ACnn/ACmm` names two ACs of the source. A source must be
  another spec of the project.
- The amended ACs are named by full ID (`LOGIN-AC03`) or short form
  (`AC03`) after the sources; they must be ACs of this spec. A line that
  changes no AC says `no AC changed`.
- An item may wrap onto the next lines; it ends at the next `- ` item or
  `## ` heading.
- `specone context` and `specone trace` list the sources per AC
  (`amended_by`); `specone validate` warns `amend_line_no_ac` when a spec
  in progress writes a line that names no AC.

## How tests cite AC IDs

A test is linked to an AC by naming its ID in the test file: in a test name
(`test_LOGIN_AC03_rejects_expired_token`, with `_` for `-`) or in a comment
(`# LOGIN-AC03`). An underscore or hyphen counts as a word boundary;
`LOGIN-AC031` is not `LOGIN-AC03`. Test files are found by the default
patterns (`**/test_*.py`, `**/*_test.py`, `**/tests/**/*.py`,
`**/*.test.{js,ts,jsx,tsx}`, `**/*.spec.{js,ts,jsx,tsx}`, `**/*_test.go`)
and the spec's `tests` globs. A leading `Test` is also a boundary
(`TestLOGIN_AC03_...` proves LOGIN-AC03). `specone validate --require-tests` makes an untested AC an
error, and `specone trace` lists the tests per AC.

## Commits and pull requests

The flow writes [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/)
with the spec ID as the scope:

```text
test(<ID>): failing tests for <ID>-AC01, <ID>-AC02
feat(<ID>): <what the code now does>
fix(<ID>): <the bug that is fixed>
docs(<ID>): <spec, knowledge or change note update>
refactor(<ID>): <change without new behavior>
chore(<ID>): <anything else>
```

A commit for one plan task ends with the trailer line `Task: <N>` (for
example `Task: 1.2`). `specone findings scope <ID> --task <N>` uses it to
review one task's commits.

A pull request description has four parts: **Summary**; **Acceptance
criteria** with the tests that check each one; **Evidence**: the red run
then the green run; and **Review**: the findings and how each was handled.

## Example

```markdown
---
id: PWRESET
title: Password reset by email
status: draft
owner: ann
app: api
code: [src/auth/reset.py]
tests: [tests/test_reset.py]
test: "pytest tests/test_reset.py"
---

# Password reset by email

## Purpose

People who forget their password can set a new one without help.

## Acceptance criteria

### PWRESET-AC01: Reset link sent

- **Given** a user with a confirmed email
- **When** they ask for a reset
- **Then** one email with a link that works for 30 minutes is sent

## Constraints and non-goals

- No reset by SMS.

## Open questions

## History

- 2026-12-02: Created.
```
