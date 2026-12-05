# 0018: Pilot on kothokai-backend early, step by step

- Status: accepted
- Date: 2026-11-30
- Decided by: product owner

## Decision
fspec is tried on the real project `/Users/mamun/dev/me/kothokai-backend`
(Python, FastAPI) as soon as each piece works, not only after Phase 1:

| After step | Pilot run |
|---|---|
| 1.1 | `fspec validate` (read-only; nothing to validate until specs exist) |
| 1.3 | `fspec stack detect` (read-only), then `fspec init` (writes files, so only with approval) |
| 1.5 | `/fspec:spec` for one small real feature |
| 1.6 / 1.7 | `/fspec:build` on that feature, quick lane first (D0017) |

Rules for every pilot run:
- read-only first; anything that writes to the pilot repo needs the
  product owner's approval;
- never read `.env` or other secret files;
- never commit to, push or change branches in the pilot repo without approval;
- findings go into `docs/pilot-notes.md` in this repo and, where they
  change behavior, into specs.
