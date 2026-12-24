# 0005: Default autonomy is balanced; conflicts always ask

- Status: accepted; amended 2026-11-30 (see Note: Phase 1 implements `balanced` only);
  `autonomy` is no longer written or read: `specone init` warns that an old
  config's `autonomy` is unread (INIT-UNREAD-SETTINGS-AC02). The rule that
  specone always asks about ACs, dependencies, conflicts and blockers stays
- Date: 2026-11-30
- Decided by: product owner (accepted recommendation)

## Decision
`autonomy: balanced` is the default. At every autonomy level, including
`auto`, fspec asks the user about acceptance criteria, new dependencies,
conflicts and blockers. This removes the v0.1 brief's contradiction where
`auto` skipped conflict questions while the conflict policy said conflicts
are never resolved silently.

| Level | Asks about |
|---|---|
| `strict` | Everything, including mechanical merges and routine steps |
| `balanced` | ACs, dependencies, conflicts, knowledge updates, blockers |
| `auto` | ACs, dependencies, conflicts, blockers |

## Note (2026-11-30)

Phase 1 implements `balanced` only. `strict` and `auto` arrive in Phase 3
(roadmap: all autonomy levels).
