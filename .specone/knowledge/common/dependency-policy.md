# Dependency policy

Rules for adding third-party packages.

- Prefer the standard library and existing dependencies. A new package needs a reason the existing code cannot cover. <!-- source: starter, updated: 2026-11-30 -->
- Allowed licenses: MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC. Anything else needs explicit approval. <!-- source: starter, updated: 2026-11-30 -->
- Do not use a version released less than 14 days ago, unless it fixes a known vulnerability that affects us. <!-- source: starter, updated: 2026-11-30 -->
- Do not add a package with known unfixed vulnerabilities in the version used. <!-- source: starter, updated: 2026-11-30 -->
- Avoid packages that are deprecated or have had no release in two years, unless they are small and stable. <!-- source: starter, updated: 2026-11-30 -->
- Pin exact versions through a lockfile. <!-- source: starter, updated: 2026-11-30 -->
