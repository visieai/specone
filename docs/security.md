# Security checks

`specone audit` checks your dependencies for known vulnerabilities. The
`/specone:security` skill runs it for you; this page also shows how to run
it on every pull request in CI.

## What the audit checks

- **Python and npm:** every locked package, with one of these lockfiles:
  an npm v2 or v3 `package-lock.json` or `npm-shrinkwrap.json`, a
  `pnpm-lock.yaml` (v6 or later), a `yarn.lock`, a `bun.lock`, a
  `uv.lock`, a `poetry.lock`, a `pdm.lock`, a `Pipfile.lock` or a
  `pylock.toml`. Each package pulled in by another one names the direct
  dependencies that pull it in (`via`), except with `Pipfile.lock` and
  `pylock.toml`, whose links specone does not read. With any other
  lockfile, or none, only the direct dependencies that your manifests
  name, at their resolved versions: only `bun.lockb` and
  `pylock.<name>.toml` are not read, and each gives a `lock_unsupported`
  warning.
- **Go:** every `require` line in `go.mod`, direct and `// indirect`.
  When the `go` tool is installed, the audit runs `go mod graph` offline
  to name the direct modules that pull in each `// indirect` one.
- Each version is checked against OSV (osv.dev), a free public database
  of known vulnerabilities. specone uses the network in four places.
  `specone audit` asks OSV. `specone approve --pr` reads the pull request
  from GitHub through `gh`. `specone pr` pushes the spec branch with `git`
  and opens a pull request with the spec's `pr.md` through `gh`, only
  after your yes. `specone next` asks GitHub's releases API for the latest
  release, at most once a day. It sends no project data. Turn it off with
  `SPECONE_NO_UPDATE_CHECK=1` or `[updates] check = false`; CI never asks.
  The weekly audit workflow
  ([Install details](install.md#weekly-dependency-check)) runs
  `specone audit` in GitHub Actions.
- The package names and versions sent to OSV are those from the public
  registries only. A package your lockfile resolves from any other host (a
  private registry, such as a company's own npm registry or Python index)
  is never sent: it is listed in `not_checkable` by name only, with the
  reason `private registry`. The host is read from npm's `resolved` URL,
  the registry field of each `bun.lock` entry, and a `pylock.toml`
  entry's `index`, else its `sdist` and `wheels` file URLs. The public
  hosts are `registry.npmjs.org`,
  `registry.yarnpkg.com`, `pypi.org` and `files.pythonhosted.org`; add a
  company proxy that mirrors them with `[audit] public_registries` in
  `.specone/config.toml`, so its packages are still checked. Go modules
  that match the `GOPRIVATE` environment variable are not sent either.
- Packages named in `[audit] private_packages` in `.specone/config.toml`
  are never sent, in any ecosystem: `private_packages = ["@acme/*",
  "acme-core"]` (`*` only at the end). When your project config names a
  private registry or index (`registry` or `registries` in
  `pnpm-workspace.yaml`, `-i`, `--index-url` or `--extra-index-url` in a
  requirements file, `[[tool.uv.index]]` or `[[tool.pdm.source]]` in
  `pyproject.toml`), every package of that app whose lockfile does not
  record where it came from is not sent either, with one
  `registry_unrecorded` warning. When `GOPRIVATE` is not set in the
  environment, the audit asks `go env GOPRIVATE`, so a value set with
  `go env -w` is used too.
- Limits: a package whose lockfile does not record its source (a
  `pnpm-lock.yaml`, a yarn berry lock, a `pdm.lock`, `requirements.txt`
  pins and other dependencies with no lockfile, or npm entries with no
  `resolved` URL) is still sent when the app
  has no private registry or index setting in a file specone reads (for
  example a yarn berry lock, whose registry lives only in `.yarnrc.yml`),
  unless `[audit] private_packages` names it. The dependencies of a private
  package are not checked unless your project pulls them in another way.
  A Bun registry set only in `bunfig.toml` is recorded as the default in
  `bun.lock`; name such packages in `[audit] private_packages`.
  specone never reads `.npmrc`, `.yarnrc.yml`, `bunfig.toml`, `pip.conf`,
  user `uv.toml` files, `.netrc`, `.env` files or the `go env` file (they
  can hold tokens).

Each advisory has `upgrade_to`, the lowest version that fixes it (null when
there is none). `upgrade_major` says whether that upgrade is a major
version jump from the installed version:

- `true`: the first version number changes (`1.4.2` to `2.0.0`), or both
  versions start with `0` and the second number changes (`0.4.2` to
  `0.5.0`). A major upgrade may break your project, so check the
  package's release notes or changelog first.
- `false`: a smaller upgrade (`1.4.2` to `1.4.3`).
- `null`: no `upgrade_to`, or the versions cannot be compared.

Each `packages[]` row has its own `upgrade_major` for its `upgrade_to`.
The text output adds `(major)` to each such upgrade line. The JSON
fields are in [CLI JSON output](cli-json.md#speconeaudit1).

## What the security check finds

The security check has two parts: the `/specone:security` skill sends a
read-only reviewer through your code, and `specone audit` checks every
dependency version against OSV. To measure how well it works, specone keeps
a small seeded app (`evals/seeds/security-bench/`): Python code with 11
planted issues, one per class (SQL injection, command injection, code
injection with `eval`, path traversal, XSS, a broken access check, a
hardcoded credential, SSRF, weak password hashing, a weak random token and
unsafe deserialization), one known-vulnerable dependency (`requests`
2.19.1) and 5 decoys that look risky but are correct. A scorer
(`scripts/security_bench.py`) matches the check's report to a separate
ground-truth list by file and class. Recall is the share of the 12 planted
issues found; precision is the share of findings that match a planted
issue. A decoy with any finding counts as flagged.

<!-- security-bench:start -->
Measured on 2026-12-24 with model main (Claude Code default), specone 0.32.0, commit 8f249eb0ddd2, 1 run.

| Class | Planted | Found | Recall | Reported | Precision |
|---|---|---|---|---|---|
| SQL injection | 1 | 1 | 100% | 1 | 100% |
| Command injection | 1 | 1 | 100% | 1 | 100% |
| Code injection (eval) | 1 | 1 | 100% | 1 | 100% |
| Path traversal | 1 | 1 | 100% | 1 | 100% |
| XSS | 1 | 1 | 100% | 1 | 100% |
| Broken access check | 1 | 1 | 100% | 1 | 100% |
| Hardcoded credential | 1 | 1 | 100% | 1 | 100% |
| SSRF | 1 | 1 | 100% | 1 | 100% |
| Weak password hashing | 1 | 1 | 100% | 1 | 100% |
| Weak random token | 1 | 1 | 100% | 1 | 100% |
| Unsafe deserialization | 1 | 1 | 100% | 1 | 100% |
| Other | - | - | - | 1 | 0% |
| Dependency | 1 | 1 | 100% | - | - |
| Total | 12 | 12 | 100% | 12 | 92% |

- pytest 9.0.1 (GHSA-6w46-j5rx-g56g): not planted

Decoys flagged: 0 of 5

Targets met.
<!-- security-bench:end -->

Initial targets: recall at least 80% of the 12 planted issues (at least 10
found), and at most 1 flagged decoy per 10 decoys; with 5 decoys that means
none flagged. A score below target is shown and exits 1, but it does not
block a release. The targets are first targets, revised from measured runs.

Known limits:

- One small Python app; no claim about other languages or large codebases.
- One run per release. The model is not deterministic, so one run is noisy.
- Matching is by file and class, not by line.
- Only the 11 classes above are measured.
- The benchmark is public, so a prompt could be tuned to it.
- Dependency precision is not scored: an advisory for another pinned
  package is real OSV data, listed as `not planted`.

How it runs: the owner runs `make security-bench` once per release. It is
paid: an estimate of about US$3 per run (range US$2 to US$5) with Claude
Opus 5.5 at list price. `make security-bench DRY=1` prints the plan and the
cost without starting anything. `make security-bench-audit` scores only the
dependency part with `specone audit`: no model, only the network for OSV.

## Severity levels

specone uses two severity scales and one fixed mapping between them:

| Shown | Stored | SARIF level |
|---|---|---|
| critical | blocker | error |
| high | major | error |
| unknown | major | error |
| medium | minor | warning |
| low | nit | note |

Why two scales: specone's stored levels (blocker, major, minor, nit) say
what blocks a merge; review, `/specone:status` and the merge gates use
them, and they are not CVSS ratings. The security result shows the words
OSV, Snyk and GitHub use (critical, high, medium, low). An advisory's word
comes from its OSV severity (`unknown` when it has none, stored as major so
an unrated advisory never looks harmless); a code finding's word comes from
its stored level, by the same table. SARIF 2.1.0 has only the levels
`error`, `warning` and `note`, so GitHub code scanning shows the report as
Error, Warning or Note. `specone audit --sarif` prints this mapping on the
line after the report path.

## Stored waivers

Only you store an advisory waiver: run `/specone:waive <advisory ID>
<reason>` in Claude Code, or `specone audit waive <advisory ID> --reason
"<text>"` in a terminal. It goes into `.specone/audit-waivers.toml`: one
`[[waivers]]` entry with `id`, `by`, `reason`, `at` and `until`. A waiver
lasts 30 days. Until then every audit output shows the advisory as `waived
until <date>`, the security skill does not ask about it again, and the
weekly audit issue leaves it out of its table. After `until` it is open
again and you are asked again. To end or extend a waiver, delete the entry
or change `until` in your editor. An expired or broken entry never hides an
advisory: it is listed open with a warning.

When you choose not to fix an advisory in `/specone:security` and type why,
the report run (`specone audit --sarif --input`) keeps that waiver in that
report only and never writes the file; the summary shows the
`/specone:waive` command to store it.

A review finding is waived the same way, by you only, but never expires:
`/specone:waive <ID> <finding>... <type> <reason>` (or `specone findings
waive <ID> <finding>... --type <type> --reason "<text>"`), with one reason
type: `false-positive`, `accepted-risk` or `wont-fix`. The type is stored
in `review.sarif` with the reason and shows in the pull request text.

In Claude Code the guard refuses an agent's `specone audit waive` and its
direct edits of the file. The second check is the committed file's diff:
the file is not git-ignored (`.specone/.gitignore` does not cover it), so
every new or changed waiver shows in the pull request diff. Outside Claude
Code there is no hook, so that diff is the only check: look at who waived
what, and why, in review.

What the hook does not stop: it stops the forms agents normally type for
the human-only commands, for writes to the proof files and for secret
files. It is not a sandbox: a deliberate script (`eval`, a variable that
holds the command, an interpreter such as `python -c`, a renamed folder)
can get past it. The real control is the pull request diff of `state.json`,
`review.sarif` and `.specone/audit-waivers.toml`, and the owner's git
identity on each approval.

## Secret files

specone keeps agents away from secret files (the list is in
[install](install.md#secret-files)). In Claude Code the plugin's hook
refuses the agent's file tools (Read, Edit, Write, MultiEdit, NotebookEdit,
Grep, Glob) and the shell commands it can check when they name one of
these files. The hook is not an OS-level block: a script or a program the
agent starts can still open a file the hook never sees. To close that gap,
use the host's sandbox; in Claude Code, list the files under
`sandbox.filesystem.denyRead` in `.claude/settings.json`.

- **The plugin's hook** refuses any Read, Edit, MultiEdit, Write,
  NotebookEdit, Grep, Glob or Bash call that names one of these files, in
  the main session and in subagents. Claude is told why and asks you to
  handle the file yourself. It also refuses an agent's change to
  `[secrets]`: you change it yourself.
- **`specone init`** adds matching `Read(...)` and `Edit(...)` deny rules
  to `.claude/settings.json` when the project uses Claude Code
  (`--tools claude` or an existing `.claude/` folder), also for your
  `[secrets] files` entries (not for one that would hide specone's own
  files, which `specone validate` reports as `secrets_entry_ignored`). Your
  other settings are kept, and no rule is ever removed: a deny rule has no
  exceptions, so init warns (`secret_allow_denied`) when one still refuses
  an allowed file.

This is not airtight: a script that opens the file itself, or a search over
a whole folder, is not caught. For a hard boundary use Claude Code's
sandbox.

Other AI tools have their own controls. specone sets none of them up; its
rule there is the instruction in each skill.

- **OpenAI Codex** has a sandbox mode (`read-only`, `workspace-write` or
  `danger-full-access`) and an approval policy (`on-request` or `never`).
  Together they decide what Codex may run and when it asks you first. Even
  `workspace-write` lets Codex read the files in the project folder, so it
  does not keep secret files away. See OpenAI's
  [Agent approvals & security](https://learn.chatgpt.com/docs/agent-approvals-security)
  (checked 2026-12-09).
- **GitHub Copilot** has its own content exclusion setting.

## Run it on every pull request

Add this file as `.github/workflows/specone-audit-pr.yml`. Replace `<tag>`
with a specone release tag, for example the one in
[Install details](install.md).

```yaml
name: specone-audit-pr
on:
  pull_request:
permissions:
  contents: read
jobs:
  audit:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
        with: {python-version: "3.12"}
      - run: pip install "git+https://github.com/visieai/specone.git@<tag>#subdirectory=plugin/cli"
      - run: echo '[]' | specone audit --sarif specone-audit.sarif --input -
      - uses: github/codeql-action/upload-sarif@536ab0cf61cdc964bbc218ac93b5274e7c297b2c # v4.39.7
        if: >-
          github.event.pull_request.head.repo.full_name == github.repository
          && github.actor != 'dependabot[bot]'
        with:
          sarif_file: specone-audit.sarif
          category: specone-audit
```

- `[]` on stdin is an empty list of code findings, so the report holds
  only dependency advisories.
- `security-events: write` is the permission the SARIF upload needs.
- GitHub shows each result as Error, Warning or Note; see
  [Severity levels](#severity-levels) for how critical, high, medium and
  low map to them.
- Third-party actions are pinned to a full commit SHA; keep it that way.
- For stricter pinning, replace `<tag>` in the `pip install` line with
  the full commit SHA of that release.

## When the job fails

- The job does not fail when advisories are found: the audit exits 0 and
  the results show in the Security tab of your repository.
- The job fails when OSV cannot be reached: the audit exits 1, and no
  report is uploaded.
- On pull requests from forks the token is read-only, so the SARIF
  upload would fail there. The `if:` on the upload step skips it for
  forks. Never switch the workflow to `pull_request_target`.
- Pull requests that Dependabot opens also get a read-only token, so the
  same `if:` skips the upload for them; the audit still runs.
