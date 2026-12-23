# Design: One severity mapping, stated where the two scales meet (SEVERITY-ONE)

## Host plan

None.

## Approach

1. **Mapping line in code (AC02).** `audit.levels_line()` builds the text
   from `FINDING_SEVERITY` and `findings.LEVELS`, grouping shown words with
   the same stored level in the order critical, high, unknown, medium, low:
   `critical = blocker (SARIF error), high and unknown = major (error),
   medium = minor (warning), low = nit (note)`. `_text` appends
   `levels: <line>` right after the `report:` line, only when `report` is
   set. JSON output and `audit-1.schema.json` are untouched.
2. **Docs (AC01).** `docs/security.md` gets a `## Severity levels` section:
   one table (Shown, Stored, SARIF level) with five rows in AC01's order,
   then the why (merge gates versus CVSS words; where each word comes from;
   GitHub shows Error, Warning or Note). The "Run it on every pull request"
   section and the `--sarif` paragraph of `docs/cli-json.md` link to it.
3. **Skill (AC03).** Step 5's sentence is replaced with the mapping line
   (no `levels: ` prefix), keeping that `/specone:status` and code review
   keep blocker, major, minor and nit. Step 9 shows step 5's mapping as
   `Levels: ...` on the line after the report path when a report was
   written, never when there is none. Portable copy regenerated with
   `make skills`.

## Tasks

1. SEVERITY-ONE-AC01, SEVERITY-ONE-AC02, SEVERITY-ONE-AC03: tests `plugin/cli/tests/test_severity_one.py` (AC01-AC03), red.
2. Code, docs and skill; `make skills`; green.

## Tests

- AC01: parse the table from `docs/security.md`; rows equal the expected
  five and equal what the two code maps give.
- AC02: `_text` with a report has the exact line right after `report:`;
  without a report it has none; the schema has no `levels` key.
- AC03: both skill copies hold the line once, the old sentence is gone,
  step 9 names `Levels: `; no other skill or agent names the four words as
  a severity.

## Risks

- A test of "no other skill names critical as a severity" must not catch
  ordinary English; it matches the severity list pattern only.
