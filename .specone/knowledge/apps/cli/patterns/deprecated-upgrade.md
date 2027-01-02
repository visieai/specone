## How a security eval copes with live npm data

- Use: `evals/secure/07-dependency-upgrade.toml:29` (the answer rule takes the plan question or `Install lodash <v> anyway?`: npm can deprecate a fix version at any time)
- Helper: a bare `yes` never answers the deprecated question, so `10-yes-takes-all` uses the `vulnerable-minimist` seed
- Paths: `evals/secure/07-dependency-upgrade.toml`, `evals/secure/10-yes-takes-all.toml`, `evals/secure/11-upgrade-plan.toml`
