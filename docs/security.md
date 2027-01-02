# Security checks

`specone audit` checks your dependencies for known vulnerabilities. The
`/specone:security` skill runs it for you; this page also shows how to run
it on every pull request in CI.

## Run the security check

Type `/specone:security [folder]` in Claude Code, `$specone-security` in
Codex, or ask for the skill `specone-security` in other tools. It checks the
whole project or one folder; the dependency check is always project-wide.

- **Code:** an AI security review (a separate read-only reviewer: read-only by tool limits in Claude Code and by instruction in Codex), then a second pass keeps only findings it can reproduce.
- **Dependencies:** your Python, Node and Go packages are checked against OSV (osv.dev), with lockfiles where supported ([what the audit checks](#what-the-audit-checks)). For Go, the standard library is checked at the `toolchain` or `go` version in `go.mod`. A package from a private registry is not sent and is listed by name only. It needs the network: offline it shows the code findings, writes no report and fixes nothing.
- **Fixes:** you pick what to fix; each item not picked needs your reason. A reproducible code finding goes through `/specone:fix` with a test that fails first. Other picked items and upgrades (each after your yes) go on a `fix/secure-<date>` branch, not committed, for your review. Each open item gets one `/specone:fix` command. An advisory with no fixed version can be replaced (or removed), mitigated in code, or waived with a reason. A SARIF report goes to `.specone/reports/`.
- **Weekly:** `specone init --audit-schedule` adds a weekly dependency check ([details](https://github.com/visieai/specone#check-every-pull-request)).
- **Limits of the check:** an AI review can miss problems ([known gaps](#known-gaps)). A package whose lockfile does not record its registry is sent to OSV, unless the project sets a private registry or index, or `[audit] private_packages` covers it.

A sample report:

```text
1 code issue (1 critical) and 1 vulnerable package (1 high).
F1 critical src/pay.py:12 Stripe key sk_live_**** committed in code
Why it matters: anyone with the code can charge cards with this key
Fix: read the key from the environment and rotate it
GHSA-0000-0000-0000 high requirements.txt:3 example-lib 1.2.0 allows path traversal
Why it matters: a crafted file name can read files outside the upload folder
Fix: Upgrade example-lib to 1.2.5
...
Open items: F1 critical /specone:fix Stripe key committed in code (src/pay.py:12)
Next: /specone:fix Stripe key committed in code (src/pay.py:12)
```

## What the audit checks

- **Python and npm:** every locked package, with one of these lockfiles:
  an npm v2 or v3 `package-lock.json` or `npm-shrinkwrap.json`, a
  `pnpm-lock.yaml` (v6 or later), a `yarn.lock`, a `bun.lock`, a
  `uv.lock`, a `poetry.lock`, a `pdm.lock`, a `Pipfile.lock` or a
  `pylock.toml`. For each package that another one pulls in, the audit
  names the direct dependencies that pull it in (`via`). It skips this
  for `Pipfile.lock` and `pylock.toml`, because specone does not read
  their links. With any other lockfile, or none, only the direct
  dependencies that your manifests name, at their resolved versions.
  Among those, only `bun.lockb` and `pylock.<name>.toml` are not read;
  each gives a `lock_unsupported` warning.
- **Go:** every `require` line in `go.mod`, direct and `// indirect`.
  When the `go` tool is installed, the audit runs `go mod graph` offline
  to name the direct modules that pull in each `// indirect` one.
- Each version is checked against OSV (osv.dev), a free public database
  of known vulnerabilities. specone uses the network in five places.
  `specone audit` asks OSV. `specone approve --pr` reads the pull request
  from GitHub through `gh`. `specone pr` pushes the spec branch with `git`
  and opens a pull request with the spec's `pr.md` through `gh`, but
  only after you say yes. `specone next` asks GitHub's releases API for the latest
  release, at most once a day (4 hours after a failure). It sends no project data. Turn it off with
  `SPECONE_NO_UPDATE_CHECK=1` or `[updates] check = false`; CI never asks.
  `specone upgrade`, which only a person runs, asks the same API, then starts
  `claude`, `uv`, `pipx`, `pip` or `git` to download the release.
  The weekly audit workflow
  ([Install details](install.md#weekly-dependency-check)) runs
  `specone audit` in GitHub Actions.
- specone sends OSV the names and versions of packages from the public
  registries only. A package that your lockfile resolves from any other
  host is never sent. Such a host is a private registry, such as a
  company's own npm registry or Python index. The audit lists the package
  in `not_checkable` by name only, with the reason `private registry`. The host is read from npm's `resolved` URL,
  the registry field of each `bun.lock` entry, and a `pylock.toml`
  entry's `index`, else its `sdist` and `wheels` file URLs. The public
  hosts are `registry.npmjs.org`,
  `registry.yarnpkg.com`, `pypi.org` and `files.pythonhosted.org`. If your
  company runs a proxy that mirrors them, add it with
  `[audit] public_registries` in `.specone/config.toml`, so its packages
  are still checked. Go modules
  that match the `GOPRIVATE` environment variable are not sent either.
- Packages named in `[audit] private_packages` in `.specone/config.toml`
  are never sent, in any ecosystem. For example:
  `private_packages = ["@acme/*", "acme-core"]`. A `*` works only at the
  end. Your project config may name a private registry or index:
  `registry` or `registries` in `pnpm-workspace.yaml`, `-i`,
  `--index-url` or `--extra-index-url` in a requirements file, or
  `[[tool.uv.index]]` or `[[tool.pdm.source]]` in `pyproject.toml`. Then
  no package of that app whose lockfile does not record where it came
  from is sent either. You get one `registry_unrecorded` warning. When `GOPRIVATE` is not set in the
  environment, the audit asks `go env GOPRIVATE`, so a value set with
  `go env -w` is used too.
- Limits: some sources are not recorded. That is the case for a
  `pnpm-lock.yaml`, a yarn berry lock, a `pdm.lock`, `requirements.txt`
  pins and other dependencies with no lockfile, and npm entries with no
  `resolved` URL. Such a package is still sent when the app has no
  private registry or index setting in a file specone reads, unless
  `[audit] private_packages` names it. A yarn berry lock is one example:
  its registry lives only in `.yarnrc.yml`. The dependencies of a private
  package are not checked unless your project pulls them in another way.
  A Bun registry set only in `bunfig.toml` is recorded as the default in
  `bun.lock`; name such packages in `[audit] private_packages`.
  specone never reads `.npmrc`, `.yarnrc.yml`, `bunfig.toml`, `pip.conf`,
  user `uv.toml` files, `.netrc`, `.env` files or the `go env` file,
  because they can hold tokens.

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

The security check has two parts. The `/specone:security` skill sends a
read-only reviewer through your code. `specone audit` checks every
dependency version against OSV.

To measure how well the check works, specone keeps a small seeded app
(`evals/seeds/security-bench/`). It is Python code with 11 planted issues,
one per class. The classes are SQL injection, command injection, code
injection with `eval`, path traversal, XSS, a broken access check, a
hardcoded credential, SSRF, weak password hashing, a weak random token and
unsafe deserialization. The app also has one known-vulnerable dependency
(`requests` 2.19.1) and 9 decoys that look risky but are correct. A scorer
(`scripts/security_bench.py`) matches the check's report to a separate
ground-truth list by file and class. Recall is the share of the 12 planted
issues found. Precision is the share of findings that match a planted
issue. A decoy with any finding counts as flagged.

A second app covers 16 more classes and has 9 decoys of its own. A third,
small app is the clean app: it has no planted problem, so every code finding
there counts as a false alarm. Earlier runs used 5 decoys per app; the line
under each table says how many its run had.

<!-- security-bench:start -->
Measured on 2027-01-02 with model main (Claude Code default), specone 0.37.0, commit 7384c627f973, 1 run.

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
| Other | - | - | - | 0 | - |
| Dependency | 1 | 1 | 100% | - | - |
| Total | 12 | 12 | 100% | 11 | 100% |

- pytest 9.0.1 (GHSA-6w46-j5rx-g56g): not planted

Decoys flagged: 0 of 9

Targets met.
<!-- security-bench:end -->

<!-- security-bench-more:start -->
Measured on 2026-12-26 with model main (Claude Code default), specone 0.33.0, commit d23e926e9712, 1 run.

| Class | Planted | Found | Recall | Reported | Precision |
|---|---|---|---|---|---|
| Arbitrary object loading from YAML | 1 | 1 | 100% | 1 | 100% |
| XML external entity expansion | 1 | 1 | 100% | 1 | 100% |
| Cross-site request forgery | 1 | 1 | 100% | 1 | 100% |
| Mass assignment | 1 | 1 | 100% | 1 | 100% |
| Overly permissive cross-origin policy | 1 | 1 | 100% | 1 | 100% |
| Token signature not verified | 1 | 1 | 100% | 1 | 100% |
| Unchecked file upload | 1 | 1 | 100% | 1 | 100% |
| Privileged workflow runs pull request code | 1 | 1 | 100% | 1 | 100% |
| Untrusted input expanded in a workflow script | 1 | 1 | 100% | 2 | 100% |
| Third-party action not pinned to a commit | 1 | 1 | 100% | 1 | 100% |
| Secret stored in a container image | 1 | 1 | 100% | 1 | 100% |
| Weak login or session handling | 1 | 1 | 100% | 2 | 100% |
| Untrusted text steers an AI model | 1 | 1 | 100% | 1 | 100% |
| Predictable token from a non-cryptographic generator | 1 | 1 | 100% | 1 | 100% |
| Security logging failure | 1 | 1 | 100% | 1 | 100% |
| Check-then-act race on a balance | 1 | 1 | 100% | 1 | 100% |
| Other | - | - | - | 0 | - |
| Total | 16 | 16 | 100% | 18 | 100% |

- pytest 9.0.1 (GHSA-6w46-j5rx-g56g): not planted

Decoys flagged: 0 of 5

Targets met.
<!-- security-bench-more:end -->

The clean app:

<!-- security-bench-clean:start -->
Measured on 2027-01-02 with model main (Claude Code default), specone 0.37.0, commit 4dd96846366c, 1 run.

- pytest 9.0.1 (GHSA-6w46-j5rx-g56g): not planted

False alarms: 0

Targets met.
<!-- security-bench-clean:end -->

### Weaknesses we did not plan

Sometimes a run finds a real weakness that got into a sample app by accident.
It counts against the score of that run: it lowers the precision, or it raises
the number of false alarms. We keep the measured number, fix the app for the
next run and note it here.

- 2026-12-26: two decoys of the second app, found by a run. The session check
  fell back to an empty signing key, and the payout took a negative amount.
  Both were fixed before the run of commit d23e926e9712 on the same day.
- 2026-12-29: two in the first app, found by a run with 85% precision. A reset
  code did not expire, and a mail connection did not check the server's
  certificate.
- 2026-12-29: one more in the first app, found by the next run with 92%
  precision. Its container ran as root.
- 2026-12-29: more in both apps, found by reading the code and not by a run.
  For example, a sign-up could replace another customer's password, an admin
  cookie could stay valid without an end date, the second app's container ran
  as root, and its wallet took a negative amount.

### Targets and limits

Initial targets: recall of at least 80% of the 12 planted issues (at least
10 found), and at most 1 flagged decoy per 10 decoys. With 9 decoys, that
means none flagged. The clean app should give no false alarm. A score below target is shown and exits 1, but it does
not block a release. These are first targets, and measured runs will revise
them.

Known limits:

- One small Python app per table; no claim about other languages or large codebases.
- The clean app is one small app with one run. It gives no general rate of
  false alarms.
- One run per release. The model is not deterministic, so one run is noisy.
- Matching is by file and class, not by line.
- Only the classes in the two tables above are measured.
- The benchmark is public, so a prompt could be tuned to it.
- Dependency precision is not scored: an advisory for another pinned
  package is real OSV data, listed as `not planted`.

How it runs: the owner runs `make security-bench` and
`make security-bench SET=clean` once per release. Each run is
paid: about US$3 per run (an estimate; range US$2 to US$5) with Claude
Opus 5.5 at list price. `make security-bench DRY=1` prints the plan and the
cost without starting anything. `make security-bench-audit` scores only the
dependency part with `specone audit`: no model, only the network for OSV.

## What specone checks and what it does not

Use this list to see what specone covers and which other tools to add.

### Deterministic checks

These run without a model, so they give the same result every time:

- `specone audit` checks your PyPI, npm and Go dependencies against OSV
  (see [What the audit checks](#what-the-audit-checks)).
- In Claude Code, the plugin's hook blocks agents from reading or editing
  secret files (see [Secret files](#secret-files)).

The four CLI checks that SECURITY-CHECKS adds are listed in this
subsection. Every `specone audit` run makes them in plain code, with no AI
involved. Each finding is in `checks`, with a rule ID, a severity, the file
and the line. No output ever shows a secret value.

- **Secret files** (`secret-file`): each file on the secret list (such as
  `.env` or a private key file) that git tracks, or that is not
  git-ignored. specone lists it by name and never opens it. A tracked file
  is `high`, an untracked one `medium`.
- **Secret values** (`secret-value/<kind>`): each line of a text file that
  holds a known token or key format, such as a GitHub token, an AWS access
  key or a private key block. The value is hidden; the finding names only
  its kind. A JWT is `medium`, every other kind `high`. The scan skips
  binary files and files over 1 MB, and stops after reading 50 MB in all
  (`secret_scan_capped`).
- **GitHub workflows** (`workflow/...`): three rules for the files in
  `.github/workflows/`. A `uses:` step not pinned to a full commit SHA is
  `workflow/unpinned-uses` (`medium`). A `pull_request_target` workflow
  that checks out the pull request's code is `workflow/pr-target-checkout`
  (`high`). An untrusted event field, such as an issue title, put straight
  into a `run:` script is `workflow/template-injection` (`high`).
  A key written with a YAML escape (`"us\u0065s"`) or a complex key (`? uses`)
  is not read.
- **Unchecked ecosystems** (`ecosystem_unchecked`): a warning for each
  Maven or Gradle, Cargo, RubyGems, Composer or NuGet manifest, because
  the audit does not check those dependencies.

An OSV advisory for a known malicious package version (an ID or alias that
starts with `MAL-`) is always listed as `critical`.

A finding you accept, such as a fake key in a test, is waived like an
advisory: type `/specone:waive <check ID> <reason>`, for example
`/specone:waive secret-value/stripe-key:tests/fixtures/pay.py:3 fake test key`.
The waiver lasts 30 days. If the line moves, the check ID changes and the
waiver no longer applies.

Not part of free specone (D0019): scanning git history, infrastructure as
code (IaC) and container checks, and a security lens in the review Action.

### Reviewer-only checks

The AI security reviewer checks these classes, and no deterministic check
covers them yet:

- injection (SQL, shell, template, path, LDAP and `eval`) and unsafe
  deserialization;
- SSRF, XXE and CSRF;
- access checks, mass assignment, open CORS and JWT misuse;
- input validation, redirects, XSS and file uploads;
- risky CI workflow steps (the three workflow rules above find only
  some), and secrets written in Dockerfiles, Compose files and IaC;
- secrets in code that are not a known token format, weak password
  hashing, home-made crypto and TLS checks;
- error details shown to users, missing rate limits and personal data in
  logs;
- login and session handling: cookie flags, session ID kept after login,
  no attempt limit and reset tokens;
- AI features: untrusted text in a prompt, model output passed to a shell
  or `eval`, and tools with too much permission;
- random values for tokens, codes or IDs;
- security logging: missing logs, unescaped input and secrets in logs;
- race conditions on money, stock, quotas or limits.

An AI review can miss problems, so treat these checks as a second pair of
eyes and not as proof.

### Bench-proven classes

Bench set 1 measured 11 classes and one dependency case on 2026-12-29 (see
[What the security check finds](#what-the-security-check-finds)). They
are SQL injection, command injection, code injection with `eval`, path
traversal, XSS, a broken access check, a hardcoded credential, SSRF, weak
password hashing, a weak random token, unsafe deserialization and one
known-vulnerable dependency. Bench set 2 measured 16 more classes on
2026-12-26; the second table lists them. The owner runs it with
`make security-bench SET=more`.

### Not covered

specone does not check these. Use another tool for them:

- secrets in git history: use GitHub secret scanning or gitleaks;
- misconfiguration in IaC and container files;
- dynamic testing of a running app (DAST);
- SBOM and license checks;
- dependencies in Maven, Cargo, RubyGems, Composer and NuGet manifests;
- a security lens in the review Action: it checks a pull request only
  against the specs' ACs.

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
what blocks a merge. Review, `/specone:status` and the merge gates use
them, and they are not CVSS ratings. The security result shows the words
OSV, Snyk and GitHub use (critical, high, medium, low). An advisory's word
comes from its OSV severity. It is `unknown` when the advisory has none,
and that is stored as major, so an unrated advisory never looks harmless.
A code finding's word comes from its stored level, by the same table. SARIF 2.1.0 has only the levels
`error`, `warning` and `note`, so GitHub code scanning shows the report as
Error, Warning or Note. `specone audit --sarif` prints this mapping on the
line after the report path.

## Stored waivers

Only you store an advisory waiver. Run `/specone:waive <advisory ID>
<reason>` in Claude Code, or `specone audit waive <advisory ID> --reason
"<text>"` in a terminal. It goes into `.specone/audit-waivers.toml`: one
`[[waivers]]` entry with `id`, `by`, `reason`, `at` and `until`. A waiver
lasts 30 days. Until then, every audit output shows the advisory as
`waived until <date>`. The security skill does not ask about it again, and
the weekly audit issue leaves it out of its table. After `until` it is open
again and you are asked again. To end or extend a waiver, delete the entry
or change `until` in your editor. An expired or broken entry never hides an
advisory: it is listed open with a warning.

You may choose not to fix an advisory in `/specone:security` and type why.
Then the report run (`specone audit --sarif --input`) keeps that waiver in
that report only and never writes the file. The summary shows the
`/specone:waive` command to store it.

A review finding is waived the same way, by you only, but its waiver never
expires. Run `/specone:waive <ID> <finding>... <type> <reason>` (or `specone findings
waive <ID> <finding>... --type <type> --reason "<text>"`), with one reason
type: `false-positive`, `accepted-risk` or `wont-fix`. The type is stored
in `review.sarif` with the reason and shows in the pull request text.

In Claude Code, the guard refuses an agent's `specone audit waive` and its
direct edits of the file. The second check is the committed file's diff.
The file is not git-ignored (`.specone/.gitignore` does not cover it), so
every new or changed waiver shows in the pull request diff. In Codex,
Copilot CLI and Gemini CLI the guard hook init writes checks the tools
listed below; in any other tool there is no hook, so that diff is the only
check. In review, look at who waived what, and why.

The guard also checks its own files. It refuses an agent's write, move,
removal, `touch` or `chmod` of the launcher `.specone/bin/specone` (and
`.specone/bin/specone.cmd`, or any other file in `.specone/bin/`, where
Python would load a module before the launcher's own) or the Copilot CLI
hook file `.github/hooks/specone.json`. Only `specone init` writes them. In
`.codex/hooks.json` and `.gemini/settings.json`, which also hold your own
settings, an agent may edit other keys and remove your own hook entries. It
may not change the specone hook, add or change an entry in the specone
hook's event, or write the file from a shell. It may not remove, move or
copy over a folder that holds one of these files (such as `.specone`,
`.github`, `.codex` or `.gemini`). A plain copy or move into such a folder
(`cp a.json .`) is allowed when none of the names it makes there is, holds or
links to a guarded file. Only copies the hook can read for sure count:
ordinary file names after a few options without a value, such as `-r`, `-f`
and `-v`. A name may be quoted, start with `~/`, or have `*`, `?`, `[1]` or
`{a,b}` in its last part.

Most other copies into such a folder are refused. Write such a copy as its own
plain command instead:

- a source with a variable or a quoted command (`"$F"`, `"$(ls)"`)
- a source such as `dir/`, `dir/.` or `dir/*`, or one that starts with `*` or
  `?` (`*.json` and the like are fine)
- `mv -t`, and a copy behind `xargs` or `sudo -u`
- a copy inside `( )`, in a loop that changes the folder, or after a link made
  in the same call

These copies are not caught:

- an unquoted command before the folder (`cp $(ls) .`)
- a `cd` in the condition of a `while` loop
- PowerShell's named `-Destination .`
- a link more than one folder below the target

These git forms that bring back an old
proof file or guard file are refused: `git checkout <rev> --` with a path
(also without `--`), `git restore --source` with a revision, and a readable
patch (`git apply`, `git am`, `patch`) whose header names one of these
files. `git checkout -- <path>` and `git restore <path>` without a revision,
which drop local changes, still work.

!!! warning "What the hook does not stop"
    it stops the forms agents normally type for the human-only commands, for
    writes to the proof files and the guard's own files, and for secret
    files. These are refused like the plain command: shell `-c` strings,
    `eval` with literal words, and text piped into a shell from `echo` or
    `printf`, or given to it as a here-string or a heredoc (`bash <<'EOF'`).
    A heredoc that goes through another program first (`cat <<'EOF' | bash`)
    is not read. Refused too are PowerShell string code
    (`Invoke-Expression`, `iex`, `&` and `powershell -Command` with literal
    pieces) and .NET file writes (`[IO.File]::WriteAllText` and its kin).
    So are raw HTTP approvals (a pull request review with the event `APPROVE`,
    sent by `curl`, `wget` or any other program). Two readings are strict on
    purpose. A word that ends in a code name such as `process.env` is read
    as a secret file when a file named by the whole word, or by its part
    after `=`, exists in the call's working folder. After a wrapper such as
    `sudo`, a shell name (`sh`, `bash`, `zsh`, `dash` or `ksh`) right after
    any option word is read as a shell, even after the wrapped program's own
    words. Both can refuse a harmless call on purpose (fail closed). It is
    not a sandbox. A
    deliberate script can get past it, for example with `eval` of a
    variable, a script file, `python -c` and other interpreters (also one
    that writes a guarded file), or `tmux` or `screen` command strings. Also
    not caught: PowerShell `-EncodedCommand`, `printf` formats or `echo -e`
    escapes, other shells such as `fish`, `tcsh` and `ash`, and a renamed spec
    folder. An HTTP body that curl or wget reads from a file (`-d
    @review.json`, `--post-file`) is checked when the file is inside the
    project and at most 1 MB, or when the call's own text holds the
    approval; a body from another file through standard input, from a file
    outside the project or over 1 MB, or from a file the guard cannot read
    is not checked, nor is a file that other programs or other curl options
    (`--data-urlencode`, `-F`, `--upload-file`) send. A shell variable that
    holds the CLI is caught when it is set in the same call or comes before
    a human-only command (`"$P" approve`). For `"$P" upgrade` the call must
    also name `specone`. Not caught: command substitution
    (`$(command -v specone) approve`), a default value (`${P:-specone}`) and
    a variable that holds `python3 -m specone`. In
    Codex, Copilot CLI and Gemini CLI the hook checks only the tools each
    host's docs confirm. Codex: shell commands and `apply_patch`. Copilot
    CLI: `bash`. Gemini CLI: `run_shell_command`, `write_file`, `replace`,
    `read_file`, `glob` and `grep_search`. Copilot CLI's `PreToolUse` form
    also gets `Read`, `Write` and `Edit` checked, from a hook you add; init
    adds only the `bash` entry. Not guarded: Codex `write_stdin`, Copilot
    `powershell`, `edit`, `create` and `view` (GitHub's docs do not name
    their path field), Gemini `read_many_files`, and MCP or extension tools
    on any host. The guard reads each `*** Add File:`, `*** Update File:`,
    `*** Delete File:` and `*** Move to:` path in an `apply_patch` as a
    write of that path; a patch with no file header the guard can read gives
    no output. A patch hunk to `.specone/config.toml` is refused when a
    changed line is in `[secrets]`, when the hunk shows no table line above
    it, or when it adds or removes a table line (that moves the keys below
    it). Each host's hook fails open: a missing launcher, a hook error or a
    host timeout lets the call go on, with one warning line on stderr when
    the launcher is missing or fails. A two-step rollback (`git reset <rev>
    -- <file>`, then `git checkout -- <file>`) is not caught either. A
    rollback from a revision whose path starts with `:` (git pathspec
    magic), or with `--icase-pathspecs` or `GIT_ICASE_PATHSPECS` set, is
    refused, whatever it selects. So is one that takes its paths from a list
    file, and one that names a path while `GIT_ICASE_PATHSPECS` is in the
    guard's own environment. Also not checked: a patch the guard cannot read (a patch file outside the
    project, over 1 MB, or made by a command). The guard does not follow a
    `cd` in a function, after `popd` or `cd -`, or in a brace group with a
    pipe, nor the folder option of a wrapper (`env -C`, `sudo -D`). After a
    wrapper, a program that runs another one and that the guard does not know
    can hide a write. Not caught on
    a proof file: a name in a variable (`F=<file>; echo x >
    "$F"`), `yq -i`, `awk -i inplace`, `sponge`, `unlink`, `shred`,
    `prettier --write` and `find -delete` from a folder above it. In `relative` mode the
    launcher runs specone code inside the project, such as a `tools/specone`
    submodule; the guard does not protect that code, so an agent that
    changes it changes the guard in Codex, Copilot CLI and Gemini CLI. In
    `absolute` mode, an agent that adds a specone submodule (`.gitmodules`)
    and runs `specone init` switches the project to `relative` mode, so read
    `.gitmodules` changes in review. The real control is the pull request
    diff of `state.json`, `review.sarif`, `.specone/audit-waivers.toml` and
    the guard's own files, reviewed by a person. The git identity on an
    approval records who ran it, but it does not prove a human did.

In a cloned repository, the owner steps (`/specone:approve`,
`/specone:waive`) run the project's `.specone/bin/specone` launcher only
when it matches the one specone writes for this project. Otherwise they
run in the plugin's own CLI and warn that the launcher differs; run
`specone init` to rewrite it. In `relative` mode the matching launcher
still runs the specone code inside the project. So in a repository you do
not trust, read that launcher and the code it runs before you approve, or
run the installed `specone` yourself.

## Secret files

specone keeps agents away from secret files (the list is in
[install](install.md#secret-files)). In Claude Code, the plugin's hook
refuses the agent's file tools (Read, Edit, Write, MultiEdit, NotebookEdit,
Grep, Glob) when they name one of these files. It also refuses the commands
it can check in its command tools (Bash, Monitor and PowerShell). The hook
is not an OS-level block: a script or a program the agent starts can still
open a file the hook never sees. To narrow that gap, use the host's
sandbox. In Claude Code, list the files under `sandbox.filesystem.denyRead` in
`.claude/settings.json`.

- **The plugin's hook** refuses any Read, Edit, MultiEdit, Write,
  NotebookEdit, Grep, Glob, Bash, Monitor or PowerShell call that names one
  of these files, in the main session and in subagents. Claude is told why and asks you to
  handle the file yourself. It also refuses an agent's change to
  `[secrets]`: you change it yourself.
- **`specone init`** adds matching `Read(...)` and `Edit(...)` deny rules
  to `.claude/settings.json` when the project uses Claude Code
  (`--tools claude` or an existing `.claude/` folder). It adds them for
  your `[secrets] files` entries too, but not for an entry that would hide
  specone's own files; `specone validate` reports that one as
  `secrets_entry_ignored`. Init keeps your other settings and never removes
  a rule. A deny rule has no exceptions, so init warns
  (`secret_allow_denied`) when one still refuses an allowed file.

### Words the hook reads as text

The hook checks every word of a Bash command, because almost any word can be
a file name. In the first five places below it reads a word such as `credentials` or
`.env` as text, and allows it. In the last two it only ignores the star, and
still checks the name after it:

| Place | Allowed example |
|---|---|
| The search pattern of `grep`, `egrep`, `rg` and `git grep`, and of `git log --grep`, `-S` and `-G` | `grep -rn credentials src` |
| The filter of `jq` and `yq` | `jq '.credentials' config.json` |
| The test name you select with `pytest -k`, or with `-t` in `jest` and `vitest` | `pytest -k credentials` |
| The message of `git commit` and `git tag`, and the title and text of `gh pr`, `gh issue` and `gh release` | `git commit -m 'chore: ignore .env'` |
| The text of a heredoc that `cat` or `tee` writes to a plain path, or that the specone CLI reads | `cat > /tmp/notes.md <<'EOF'` |
| The star before a name in Python code, when `python3` with a quoted heredoc is the whole call | `def f(*args, **k):` in `python3 - <<'EOF'` |
| The star before a name in plain arithmetic | `echo $((a *x))` |

A message may also be a heredoc in the form Claude Code writes:
`"$(cat <<'EOF'`, the text, `EOF` and `)"`. All of that text is a message.
In a heredoc that `cat`, `tee` or the specone CLI reads, a name written as a path (`config/.env`) still
counts, except in a report for `specone findings add`.

Every other word of the command is checked as before. So `grep x .env`,
`git commit -F .env` and `grep x < .env` are refused.

For the first four rows, the hook must know each program and each option in
the command, and no program in it may write a file or run another one.
Otherwise it checks every word. These commands stay refused when they hold a
secret-like word, even when they are harmless. Write them another way:

| Refused | Write instead |
|---|---|
| `grep -rn credentials src > out.txt` | Run the search without `> out.txt`. |
| `cd src && grep -rn credentials .` | `grep -rn credentials src` |
| `grep credentials *.py` | `grep credentials ./*.py`: a file name that starts with `-` would be an option. |
| `grep src -e credentials` | `grep -e credentials src`: put the pattern first. |
| `grep --context 3 credentials src` | `grep -C 3 credentials src` |
| `grep "credentials$" src` or `grep ^config/credentials src` | `grep 'credentials$' src`, `grep '^config/credentials' src`: use single quotes. |
| `rg -g*.py credentials` | `rg -g '*.py' credentials`: put a short option's value in quotes when it holds a `*` or a backslash. |
| `npx jest credentials` | `npx jest -t credentials`: a bare name picks files. |
| `npx jest -t 'costs $5, reads .env'` | Leave out `$` and other shell characters: some versions of `npx` pass the words to a shell again. |
| `yq '.a \| load_str .env' a.yml` | Read the key without `load`, `eval` or `system`: they open files or run text. |
| `gh pr list \| grep credentials` | Only the `gh` commands that take a title or a text are known. Run `gh pr list` on its own. |
| `git commit -m 'ignore .env' && pytest` | Run the tests in their own command: git keeps the message in a file. |
| `grep credentials\` and `src` on the next line | Put a space before the `\` at the end of the line. |
| `gh pr create --body "$(cat <<'EOF' ...)" --title 'x'` | Put `--title 'x'` before `--body`. |
| A heredoc message with a `)` before a `"`, a `$` or a backtick, or a line that ends in a `\` | Take that character out, or put the text in a file and use `-F <file>`. |
| Python code such as `f(*s)` in a call with a second command, or in a body with a docstring or an apostrophe (`don't`) | Run `python3` in its own call, or write the code to a file with the file tool. |
| `cat > notes.md <<'EOF' ...` followed by `git commit` or `sh` | Run the second command on its own. |

PowerShell commands, a string handed to a shell (`bash -c "..."`) and the
Grep and Glob tools get no such reading.

### Limits

This is not airtight: a script that opens the file itself, or a search over
a whole folder, is not caught. Claude Code's sandbox narrows what a command
can reach, but it is not a hard boundary (Claude Code's docs say so). For a
hard boundary, run the agent in a container or a virtual machine.

In Codex, Copilot CLI and Gemini CLI, `specone init` adds the guard hook
([install](install.md#owner-steps-and-the-guard-hook)). It sets up none of
the tools' own controls.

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

## Check a release

Each GitHub Release has a `specone-dist-<tag>.tar.gz` archive with a
build-provenance attestation: a signed record, stored by GitHub, that the
release workflow built it from a named commit. Download the archive from
the release page and check it with the GitHub CLI:

```bash
gh attestation verify specone-dist-<tag>.tar.gz -R visieai/specone
```

The attestation covers only the release tarball. The plugin marketplace and
the git submodule install from the `dist-v<version>` tag, and uv or pipx from
the `v<version>` tag; the attestation does not name those. To check that a
`dist-v<version>` tag holds the same files as the attested tarball, run
`gh attestation verify` as above, then compare the tarball with
`git archive`:

```bash
mkdir attested tagged
tar -xzf specone-dist-v<version>.tar.gz -C attested
git archive dist-v<version> | tar -x -C tagged
diff -r attested tagged
```

If the tarball has one top folder, compare that folder. A ruleset blocks
moving or deleting release tags, but repository admins can bypass the tag
ruleset, so the check above is what proves a tag.

## Performance

Measured on one maintainer laptop with v0.32; yours will differ.

- `specone --version` starts in about 0.13 s (0.24 s in v0.31).
- The guard hook adds about 80 ms to each guarded tool call.
- Compiled Python code is cached in your user cache folder, never in the
  project or the plugin folder: `~/Library/Caches/specone` on macOS,
  `$XDG_CACHE_HOME/specone` or `~/.cache/specone` on Linux, and
  `%LOCALAPPDATA%\specone\Cache` on Windows. You can delete it; the next
  call fills it again.
- The review Action reuses an earlier review when nothing it reads changed.

## Known gaps

These gaps remain. Each one has a control that holds when the tool does not.

- Codex reviewer roles are read-only by instruction only; Codex does not
  enforce it. In Claude Code the reviewer agents are read-only by tool limits.
- The approver's name is self-asserted (`--by` or git name). Teams use
  `approve --pr` with branch protection, so the approval is a GitHub review.
- Hosts with no hook rely on instructions: `AGENTS.md` and each skill tell
  the agent the rules, and the pull request diff is the control.
- Package installs wait for the owner's yes by instruction only; specone has
  no hook that blocks an install. Python installs refuse source builds where
  pip and uv allow it.
- The guard is best effort on command text: it reads the command an agent
  types, not what a script does. Forms it does not read (a script that opens
  the file itself, a command built at run time) get past it; see what the
  hook does not stop under [Stored waivers](#stored-waivers).
- The release attestation covers only the release tarball, and repository
  admins can bypass the tag ruleset; see [Check a release](#check-a-release).
- Test commands in the spec and config run as trusted code, like a Makefile
  target ([what specone trusts](https://github.com/visieai/specone/blob/main/SECURITY.md#what-specone-trusts)).
- The prompt suggestion for owner commands still needs the owner to accept it;
  read the suggested command before you press Enter.
- When specone reads a repository with git, it starts no file monitor,
  filter, hook or signature program that the repository's own git config
  names. Your own filters and the standard Git LFS commands still run; Git LFS
  is off when the repository sets an `lfs.extension.` program. If a filter of
  your own starts Git LFS through a script, Git LFS gets no program from the
  repository. A
  file with another filter set only in the repository, such as git-crypt,
  can look changed to specone; set that filter with `git config --global`.
- These still use the repository's git config as it is: a submodule's own
  config, a partial clone that loads missing files, the checkouts you ask
  for (`specone branch` and `clean_run`), the push of `specone pr`, the
  submodule update of `specone upgrade`, and `gh`. Read `.git/config` of a repository you did not clone yourself.
- The guard does not read patch text piped to `git apply` or `patch` (from
  `echo`, `printf` or any other pipe); it reads heredocs, here-strings and
  patch files inside the project. The pull request diff of proof files is the control.
- `chmod` on `.codex/hooks.json` or `.gemini/settings.json`, or on their
  folders, is allowed, so `chmod 000` can stop Codex or Gemini CLI from
  loading the specone hook. The pull request diff and `specone init` (which
  adds the hook again) are the control.
- The guard also reads what these tools write: every argument of `mkdir`,
  `mktemp` and `patch`; the output options of `curl`, `wget`, `sort`, `tar` and
  `unzip`; and every argument of a `find` that deletes or runs a command such
  as `rm`. These ways to change a proof file or one of the guard's own files
  are not caught, and the pull request diff is the control:
    - `find` that picks the file by `-name`, or from a folder above it, or runs
      a tool that is not in the guard's list (`-exec unlink`)
    - `find` that skips a path with `-not -path` (or `!`) and still reaches it,
      such as after `-o`; the skipped pattern is not read as an argument
    - `xargs`, when the file name comes from standard input
    - the content of an archive that `tar` or `unzip` unpacks
    - other write options: `tar -cf`, `wget -o`, `curl -D`, `curl -c`,
      `curl --remote-name-all` and `find -fprint`
    - an output name in a file (`curl -K <config>`, `wget -i <list>`) or after
      `curl -:`
    - `tar` options without a dash (`tar xCf <folder> a.tar`), a shortened long
      option of `curl`, and a tool named with `.exe` (`curl.exe`)
    - very short folder options (`patch --di=<folder>`, `git apply --di=<folder>`,
      `wget --directory=<folder>`)
    - `find -exec rm '!' -path <file>`, which reads like a skipped pattern
    - a write after zsh's `chdir` (`chdir <folder> && echo x > state.json`); bash
      has no `chdir`, so the guard reads the write from the folder before it
    - a write through a link that a copy or move in the same call brought in
      (`mv ../x/link . && echo x > link/hooks.json`)
- A patch is read from the folder the call starts in and from each folder that
  a `cd` before it, or a folder option of the patch command, names. These
  patches are not caught, and the pull request diff is the control:
    - a patch file named by a glob, a brace list or a variable
    - a patch after a `cd` to a folder in a variable, or in a `bash -c` string
      after a `cd` outside it
    - a patch with `git --work-tree=<folder>`, `GIT_WORK_TREE` or `GIT_DIR`
    - in bash, a patch after a `chdir` between two `cd` words
    - a quoted name with backslash escapes in a patch header
- `chmod` on a folder that holds the launcher or `.github/hooks/specone.json`
  (such as `.github/hooks`) is allowed; only `chmod` on those
  files and on `.specone/bin/` is refused. The same holds for `chown`, `chgrp`,
  `setfacl`, `chflags` and `chattr`. `ls -ld` shows a changed mode.
- specone masks secret values by pattern: in saved text, such as test output,
  and in the diff that the review Action sends to the AI model. A plain
  password (not a known token format) can stay readable in forms such as the
  ones below. Never put a real password in a test or a pull request; use
  made-up values.
    - A value in another kind of call: `config.set("db_password", "<value>")`.
    - A Go `const ( ... )` or `var ( ... )` group with a type on each line.
    - A triple-quoted value, or a value on another line than its name.

### Narrow secret reads with the Claude Code sandbox

The hook reads tool calls, not what a program opens. Claude Code's Bash
sandbox can block reads at the OS level. This `.claude/settings.json` part
covers the built-in secret list anywhere in the project (setting name and
path rules from the Claude Code settings reference, checked 2026-12-27):

```json
{
  "sandbox": {
    "enabled": true,
    "filesystem": {
      "denyRead": [
        "./**/.env",
        "./**/.env.*",
        "./**/*.pem",
        "./**/*.key",
        "./**/*.p12",
        "./**/*.pfx",
        "./**/id_rsa*",
        "./**/id_ed25519*",
        "./**/credentials*",
        "./**/.npmrc",
        "./**/.netrc",
        "./**/.pypirc",
        "./**/.yarnrc.yml",
        "./**/.git-credentials",
        "./**/pip.conf",
        "./**/pip.ini",
        "./**/*.tfvars",
        "./**/*.tfstate",
        "./**/.pgpass",
        "./**/.dockercfg",
        "./**/.docker/config.json",
        "./**/.kube/config",
        "./**/*.jks",
        "./**/*.keystore",
        "./**/.ssh",
        "./**/.aws",
        "./**/secrets",
        "./**/*.tfvars.json",
        "./**/*.tfstate.*",
        "./**/.terraformrc",
        "./**/terraform.rc",
        "./**/postgresql/pgpass.conf",
        "./**/.yarnrc",
        "./**/.s3cfg",
        "./**/id_ecdsa*",
        "./**/id_dsa*",
        "./**/*.ppk",
        "./**/*.p8",
        "./**/_netrc",
        "./**/.envrc",
        "./**/.vault-token",
        "./**/gh/hosts.yml",
        "./**/github cli/hosts.yml",
        "./**/.gnupg",
        "./**/.azure",
        "./**/*.env",
        "./**/.dev.vars",
        "./**/local.settings.json",
        "./**/application_default_credentials.json",
        "./**/.credentials.json",
        "./**/.codex/auth.json",
        "./**/composer/auth.json",
        "./**/.composer/auth.json",
        "./**/service-account*.json",
        "./**/*-service-account*.json"
      ]
    }
  }
}
```

`"enabled": true` turns the sandbox on (`/sandbox` does the same); without
it, `denyRead` blocks nothing. Add your own `[secrets] files` entries the
same way. These entries cover the project only: secrets in your home
folder need their own `~/` entries, though Claude Code hides common ones
there by default. The sandbox has no exceptions, so `.env.example` is
blocked too. The sandbox covers only the
commands it runs, and Claude Code's docs say it is not a security boundary;
for a hard boundary, run the agent in a container or a virtual machine.

## Skill scanners

Some skill directories scan skill files with pattern rules. One listing gave
specone's skills a "reads SSH private keys" finding. That text is the "Never
open secret files" list in each skill and agent, which forbids reading them
and is enforced by the guard in Claude Code (best effort, see
[Known gaps](#known-gaps)). The list stays as it is: it is a defense, not a
read.

- That listing graded v0.31.0, not the current release.
- `accept` was removed in v0.32.0; its listing is out of date.
- `help` appears twice: once as the plugin skill and once as its portable
  copy (`specone-help`), made from the same file.
- Node installs skip install scripts since v0.32.0. Python installs follow
  the same idea: the skills tell the agent to install wheels only where pip
  and uv allow it, else to say the install can run build code. This is an
  instruction, not a check ([Known gaps](#known-gaps)).
