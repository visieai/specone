# 0001: The product and its repository

- Status: accepted
- Date: 2026-12-01
- Decided by: product owner (fspec D0033, D0011); recorded here by the lead engineer

## Context
fspec D0033 made a spec-aware code review product the next focus after
fspec Steps 1.2 and 1.3. fspec D0011 says paid products live in separate
repositories and depend on fspec, never the reverse.

## Decision
1. The product is **fspec-review**: AI review of pull requests against the
   project's spec acceptance criteria (which ACs a change touches, whether
   they are implemented and tested, and what no AC asked for).
2. It lives in its own private repository, created locally at
   `/Users/mamun/fspec-review`. The owner adds the GitHub remote.
3. It depends only on fspec's public contracts (CLI `--json` output, spec
   format, findings and SARIF). It never imports fspec's code.
4. It follows fspec's conventions for its own work: specs in
   `specs/features/<id>/spec.md`, EARS requirements, Given/When/Then ACs,
   at most 7 ACs per spec, plain language (fspec D0024), simplest thing
   that works (fspec D0021), stability rules (fspec D0034).

## Consequences
- A change fspec-review needs in fspec goes through a proposal in fspec
  (for example `fspec map`), approved by the owner there.
- fspec contract version bumps must be tracked here.
