# 0012: Development tools are ruff and mypy

- Status: accepted; amended 2026-12-01 (see Addition: coverage)
- Date: 2026-11-30
- Decided by: product owner

## Decision
| Tool | Version | License | Why |
|---|---|---|---|
| ruff | 0.17.5 | MIT | Linter and formatter; enforces the Google style rules (D0013) |
| mypy | 2.4.1 | MIT | Strict static type checking |

Both are pinned in `requirements-dev.txt`, installed only in `.venv` and CI,
and never needed by fspec users. Both versions were more than 14 days old
when chosen (the newest ruff, 0.17.6, was not).

CI uses `actions/checkout` v7.0.1 and `actions/setup-python` v7.1.0, pinned
to commit SHAs. Dependabot proposes updates with a 14-day cooldown.

## Addition (2026-12-01)

coverage 7.17.3 (Apache-2.0, released 2026-11-12, dev-only), approved by the
product owner for the 90% branch coverage gate (D0025).
