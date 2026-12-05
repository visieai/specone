# 0026: Detect the project first, then adapt everything to it

- Status: accepted
- Date: 2026-12-01
- Decided by: product owner ("first detect the project, then based on that do other stuff")

## Decision
1. Detection runs first (`fspec init`, `fspec stack detect`) and produces, per
   app: runtime, package manager, dependencies with resolved versions, the
   app **kind** (`frontend-web`, `backend-api`, `docs`, `other`) and its
   frameworks (CLI-STACK-AC06), and the test, lint and typecheck commands.
2. Everything after adapts to that profile instead of asking generic
   questions:
   - Phase 1: config commands, the `no_test_command` warning with a
     dependency-free suggestion (SKILL-INIT-AC01), knowledge drafting, and
     version checks against the detected versions.
   - Phase 2: kind-specific checklists for plan and review (for example
     accessibility and bundle size for `frontend-web`, migrations and API
     contracts for `backend-api`).
3. Detection is computed by the CLI (D0011), so every agent and tool sees
   the same facts.
