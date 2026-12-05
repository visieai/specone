# 0008: Configuration is `.fspec/config.toml`

- Status: accepted
- Date: 2026-11-30
- Decided by: follows from 0001

## Decision
Config is TOML because Python's standard library reads TOML (`tomllib`) but
not YAML. The settings are the same as the brief's `config.yaml`.

Spec front matter stays YAML-style for readability, limited to: `key: value`,
`key: [a, b]`, and `key:` followed by `- item` lines. fspec reports a clear
error for anything else.
