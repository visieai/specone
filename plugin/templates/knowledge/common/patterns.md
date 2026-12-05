# Patterns

How we do common things here, so the same problem always gets the same
solution. One `## ` entry per pattern. Reuse the helper; never add a second
way. A new pattern needs a reason in the plan ("new pattern: <why>").

Each entry names one canonical example as `<file>:<line>`, the helper to
reuse, and (optional) the paths it applies to. `specone context` sends an
agent only the entries whose paths match its files.

## <How we do X here>

- Use: `<file>:<line>`
- Helper: `<name>` in `<file>`
- Paths: `<glob>`
<!-- source: starter, updated: 2026-12-02 -->
