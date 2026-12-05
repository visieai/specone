# 0011: Open core, with stable contracts for future products

- Status: accepted
- Date: 2026-11-30
- Decided by: product owner (direction); contract details proposed by the lead engineer

## Context
The product owner plans further plugins and a paid code-review platform
alongside fspec.

## Decision
1. fspec (CLI, plugin, templates) stays open source under MIT (0002). Paid
   products live in separate repositories with their own license and depend
   on fspec, never the reverse.
2. The following are public contracts, versioned and documented, so other
   products can build on them without reading fspec's code:
   - every CLI `--json` output: each has `"schema": "fspec.<command>/<n>"`,
     described in `docs/cli-json.md`;
   - the state file format (`.fspec/state/<id>.json`, with `schema_version`;
     since D0045 the file is `<spec folder>/state.json`);
   - the spec format (front matter and sections);
   - the review finding format (lens, severity, file, line, AC, summary,
     evidence, verified), from Phase 1.6.
3. A breaking change to a contract bumps its number and is listed in the
   changelog.
4. Review lenses are defined so that more lenses can be added by another
   plugin later (the exact mechanism is designed in Phase 2).

## Consequences
Slightly more up-front work on schemas and docs. In return, a review
platform can consume specs, AC traceability and findings directly.

## Open
Whether contributions need a CLA before a paid product exists. Revisit
before accepting outside contributions.
