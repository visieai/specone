# 0015: Use open standards everywhere one exists

- Status: accepted (direction); exact versions confirmed when each part is built;
  OSV row amended by 0019 (OSV comes in Phase 1 through `fspec audit`)
- Date: 2026-11-30
- Decided by: product owner ("do it like a standard, with everything supported")

## Context
fspec should work in any AI coding tool (D0014) and feed future paid
products such as a code-review plugin (D0011). Using the open standard for
each concern means other tools understand fspec's files and outputs without
custom adapters.

## Decision
| Concern | Standard | Where | Phase |
|---|---|---|---|
| Skills | Agent Skills (`SKILL.md`, agentskills.io, Agentic AI Foundation) | `plugin/skills/` | 1.4 |
| Project instructions for agents | `AGENTS.md` (Agentic AI Foundation) | written by `fspec init` | 1.3 |
| Tool access for any agent | Model Context Protocol (MCP): an `fspec mcp` server over stdio, stdlib only, exposing the same commands as the CLI | `plugin/cli` | 3 |
| Requirements wording | EARS ("When ..., the system shall ...") | spec template | 0.3 (done) |
| Acceptance criteria | Gherkin keywords (Given / When / Then / And / But) | spec template, `fspec validate` | 1.1 |
| CLI `--json` output | JSON Schema (draft 2020-12), one schema file per output | `docs/schemas/` | 1.1 onward |
| Review findings | SARIF 2.1.0 (OASIS), so GitHub code scanning, IDEs and the paid review product can read them | `fspec review` output | 1.6 |
| Licenses | SPDX license identifiers | `fspec deps check`, config | 2 |
| Vulnerabilities | OSV schema and database | `fspec deps check` | 2 |
| Versions and changes | Semantic Versioning, Keep a Changelog, Conventional Commits | repo | 0.3 (done) |
| Decisions | Architecture decision records | `docs/decisions/` | 0.2 (done) |

Rules:
1. When a standard has optional fields, fspec fills the ones other tools
   rely on (for example SARIF `ruleId`, `level`, `locations`).
2. fspec-specific data goes into the standard's extension point (SARIF
   `properties`, Agent Skills `metadata`), never into renamed or invented
   fields.
3. Before building each part, read the current official specification and
   note the version used in the decision or the code.

## Consequences
- Specs, findings and outputs are readable by other tools on day one.
- MCP gives every MCP-capable tool access to fspec even where running a
  shell command is awkward.
- Slightly more work per feature to follow each specification exactly.
