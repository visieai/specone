## How a security eval copes with live npm data

<!-- source: evals/secure/07-dependency-upgrade.toml:29, updated: 2027-01-02 -->
- Use: `evals/secure/07-dependency-upgrade.toml:29` (the answer rule accepts the plan question or `Install lodash <v> anyway?`, because npm can mark a fix version as deprecated at any time)
- Helper: an eval where a bare `yes` must take everything uses the `vulnerable-minimist` seed (`evals/secure/10-yes-takes-all.toml:15`), not a lodash one: a bare `yes` never answers the deprecated-version question
- Paths: `evals/secure/07-dependency-upgrade.toml`, `evals/secure/10-yes-takes-all.toml`, `evals/secure/11-upgrade-plan.toml`
