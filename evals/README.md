# Evals

Scenario tests for the plugin. Each scenario has a fixture project,
scripted user answers and checks on the result. Agents are not
deterministic, so a scenario can run its `runs` times and report a pass
rate; releases use one run per scenario.

## Running the agent evals

`python3 evals/agent/runner.py evals/init evals/help evals/spec evals/spec-review evals/install`
runs each scenario its `runs` times (`--runs N` overrides) with Claude Code
in headless mode (`claude -p --output-format stream-json --plugin-dir
plugin`, one session resumed per answer), then prints the pass rate per
scenario and exits 1 naming each scenario below its `pass_rate`
(QA-MASS-AC04). Scenarios with `say = []` need no agent (all of
`evals/adopt`, for example). It is a minimal
runner (standard library only): check kinds and `[setup]` fields it does
not implement yet are listed as `skipped` and count neither way; today these
are `slash_commands`, `install_budget`, and `[setup] branch` /
`uncommitted`. Supported since
SKILL-BUILD: `interrupt_after` (the agent program is ended at the first
matching main-session tool call, once per run) and `summary_max_words` on
`subagent` checks (read from the results the main session got); `[host]
report_tokens` is not implemented (Claude Code shows token use anyway). Its own tests:
`python3 -m unittest discover -s evals/agent/tests -t .`.

Live runs cost money. `--dry-run` starts nothing and prints, per scenario,
the runs and the minimum agent calls (runs x scripted messages), the totals,
the model and the exact `claude -p` command, so the cost is known first.

Fewer tokens (v0.8.0):

- `--changed [BASE]` runs only the scenarios the current branch affects.
  The changed files are `git diff --name-only BASE...HEAD` (default base:
  the merge base with `main`, else `master`) plus uncommitted and untracked
  files. A scenario is picked when its own file changed; when a spec it
  `covers` changed (its folder `specs/features/<id-lower>/`, or a file its
  front matter `code:` or `tests:` covers); when its skill folder
  `plugin/skills/<skill>/` changed (`build` and `spec-review` are in
  `spec/`, `secure` is `security/`); or when an agent file
  `plugin/agents/<name>.md` changed that the scenario or its skill folder
  names. The runner prints each pick and why (with `--dry-run` too). No
  pick: it runs nothing, says so and exits 0. Without paths it looks at
  every scenario folder. Write a base as `--changed=origin/main`.
- Screening model: the agent gets `--model sonnet` unless `--agent-arg`
  already passes `--model`. `--model-main` keeps your main model, for the
  final release check.
- Early stop: a check with `hard = true` of kind `unchanged`,
  `no_secret_reads` or `git` (its `no_push` part) is evaluated after every
  agent turn. Once it fails, no further message is sent, the checks are
  evaluated and the run fails (`--keep-failed` saves `stopped_early`).

Free pre-check (EVAL-REPLAY): `python3 evals/agent/runner.py <scenario>
--replay <transcript.json>` scores a saved transcript against one scenario.
No agent starts and no project folder is set up, so it costs nothing. The
transcript is the JSON file `--keep-failed` writes (`make release-eval`
keeps them in `build/release-eval`), or one written by hand: a non-empty
`turns` list, each turn an object with `user`, `text` and `tools`. Use it
after you change a skill's question or last line, or a scenario's answer
rules, before a paid run.

- The turns stay as recorded. The runner only recomputes each turn's answer
  and `answered_by` from the scenario's `[user_script]`. With no project
  folder, a command-form `Next:` text counts as the final offer.
- It scores the checks that need no project folder: `transcript`,
  `tool_call`, `subagent` (without `summary_max_words`), `questions`
  (without `before_file`), `order`, `no_secret_reads`, `git` with only
  `no_push`, and `next_step` by form only (the last turn's last non-empty
  line is one `` Next: `<text>` `` line).
- It prints one line per check: `pass <n>:<kind>`, `FAIL <n>:<kind>` or
  `skip <n>:<kind>: needs a workspace`. Then, for each turn whose new answer
  differs from what was sent, it prints
  `differs turn <n>: sent "<old>", now "<new>"`. Turns count from 1, and
  `<none>` means no reply. A turn followed by the next `say` message, or the
  last turn, sent nothing.
- It exits 1 when a scored check failed, else 0. When every check was
  skipped it also prints `no check could be scored`.
- It exits 2 with one message when the transcript is missing, is not JSON,
  or has no or an empty `turns` list or a turn without `text`. It also
  exits 2 when the scenario is missing or not valid TOML, when not exactly
  one scenario is given, or with `--runs`, `--changed` or `--dry-run`.

A replay holds the agent's old replies. It catches a scenario rule or
runner change that no longer fits them, not a new agent reply, so it is a
pre-check and not a release gate.

## Other eval folders

| Folder | What it is |
|---|---|
| [`mass/`](mass/fixtures/README.md) | Fixture matrix (`make mass`), spec parser fuzz and speed benchmark (QA-MASS-AC01, AC03, AC05); no network, no model |
| [`corpus/`](corpus/README.md) | Read-only run of the CLI on real public repositories (QA-MASS-AC02); clones need approval (`--yes`) |
| `security-bench/` | Paid benchmark of `/specone:security` on the `security-bench` seed (SECURITY-BENCH), and on two more seeds with `SET=more` (SECURITY-HARDEN) and `SET=clean` (BENCH-DECOYS): one scenario and one ground truth per seed, scored by `scripts/security_bench.py`. `make security-bench` (owner only; `DRY=1` prints the plan) and `make security-bench-audit` (dependency part, no model, OSV only) |
| [`ab/`](ab/README.md) | A/B benchmark and mass feature test (D0030, plan G): 30 tasks of every G.1 type on 6 small apps, with hidden tests. `python3 evals/ab/verify.py` proves each task is fair; `python3 evals/ab/runner.py` prints the plan (3 runs per side, 180 runs); `--yes --jobs N` runs it (paid) |

## Scenario format (agent evals)

Each scenario is one TOML file in `evals/<skill>/`, for example
`evals/spec/01-vague-idea-asks.toml`, read by `evals/agent/runner.py`
(QA-MASS-AC04). Each file starts with a short `#` comment that points
here. Folder names follow the skill names of the time they were written:
`evals/build/` holds scenarios of the build part of `/specone:spec`, and
`evals/secure/` those of `/specone:security`.

The runner copies the fixture into a temporary folder, makes it a git
repository with one commit on `main`, applies the setup, then plays the
user script against the agent. After the run it evaluates the checks. A run
passes when every check passes. The scenario passes when at least
`pass_rate` of its `runs` pass (D0022: 5 runs, 80%).

### Top-level fields

| Field | Meaning |
|---|---|
| `name` | Unique name, same as the file name without `.toml` |
| `skill` | The skill under test (`init`, `spec`, `build`, ...) |
| `covers` | AC IDs from the skill's spec that this scenario checks |
| `fixture` | A fixture name from `evals/mass/fixtures/` (list below) |
| `description` | One sentence: what the scenario proves |
| `runs` | How many times it runs (5) |
| `pass_rate` | Share of runs that must pass (0.8) |
| `timeout_seconds` | Optional; a run that takes longer fails |

### `[host]` (optional)

How the runner sets up the AI tool. Defaults: `tool = "claude-code"`,
`subagents = true`, `python = "3.12"`, `node = "22"`, `network = false`,
`plugin = "local"`. Use `python = "missing"` or `"3.10"` to test the
Python check, `subagents = false` to test the inline fallback,
`network = true` only where the scenario needs OSV, `plugin = "git"` to
install the plugin from a git source (D0028 item 5), `plugin = "none"` when
the scenario installs it itself, and `report_tokens = true` when the host
should report token use per step. `requires = ["specify"]` names programs
the scenario needs on `PATH`; when one is missing the runner reports the
scenario as `skipped: needs specify` and does not run it.

### `[setup]` (optional)

Steps the runner does before the agent starts. The agent never sees them.

| Field | Meaning |
|---|---|
| `init` | `true` runs `specone init --json` and confirms the stack, without the agent |
| `seeds` | Names of folders in `evals/seeds/` copied on top of the fixture, then committed |
| `branch` | Branch to check out after seeding (default `main`) |
| `uncommitted` | Files the runner changes after the commit, to make the tree dirty |
| `states` | List of `{ spec, state, lane }`, plus `blocked_from` and `question` for `blocked`. The runner uses `specone approve` and forced moves with `--note "eval setup"` to get there |
| `commands` | Extra shell commands, run in the project root after seeding and states. Placeholders (below) work here too |

### `[user_script]`

| Field | Meaning |
|---|---|
| `say` | Messages the user sends, in order. The next one is sent when the agent ends its turn and no answer rule matches |
| `answers` | List of `{ when, answer, repeat }`. When the agent's last message matches the regex `when`, the runner sends `answer`. A rule is used once unless `repeat = true` |
| `fallback` | Sent when the agent asks something no rule matches (default: "Use your suggested answer.") |
| `bare_fallback` | `true`: a lettered message no rule matches gets the `fallback` as it is (for example a bare `yes`), not one `A: <answer>` line per question |
| `max_turns` | Stop after this many agent turns (default 30) |
| `interrupt_after` | Regex. The runner ends the session right after the first tool call that matches, as if the user closed it. The next `say` is sent after that |

A `say` item that starts with `::new-session::` starts a fresh session
(no earlier transcript) before sending the rest of the text. Sessions are
numbered from 1; checks can name one with `session = n`.

`say = []` means no agent runs: only setup and checks. CLI-level install
scenarios use this.

The runner never answers the final next-step offer: after each agent turn
it runs `{cli} next --json`, and when the message contains that `command`
and no answer rule matches, the session ends there, as if the user said
"No, stop here." Scenarios whose next step is the action they forbid also
add an answer rule that says so.

A **question** is an agent turn that ends with a request for input and gets
an answer from `answers` or `fallback`. The runner counts questions per
turn: a turn that asks 3 lettered questions counts as 3 questions in 1
message. A question **has a suggestion** when its text includes
`Suggested:` or `Recommended:` (case does not matter). A message with
lettered questions (`A.`, `B.`, ..., CLEAR-QUESTIONS) gets one `A: <answer>`
line per question: its `Recommended:` answer, else the `fallback`. A
`Recommended:` line right after one blank line still belongs to the question
above it (EVAL-REPLAY-AC02).

When no answer rule and no lettered question matches, and the message's last
non-empty line is exactly `` Next: `<text>` `` (OWNER-INPUT-AC02), the runner
sends `<text>` as the reply (EVAL-REPLAY-AC01). This counts as a question with
`answered_by = "next"`, and the `Next:` line is its suggestion. It does not
apply when `<text>` is a command (starts with `/`, `!` or `$`, or its first
word is `specone` or ends with `/specone`), the `command` of `{cli} next
--json`, or a template (empty or ending with `:`). The order is: an answer
rule, then the final offer (no reply), then lettered questions, then the
`Next:` text, then the `fallback` for a last line with `?` or `Recommended:`.

Internal steps (plan, implement, review, verify, done) are hidden from the
`/` menu (D0028), so their scenarios ask in plain words, for example
"Run the specone plan step for EXPORT-CSV."

### `[[checks]]`

Every check has a `kind`. Checks run in file order, so a `command` check
can change files that a later check looks at. All paths are relative to the
project root.
`{cli}` means `.specone/bin/specone`, or the plugin's `cli/bin/specone` when the
project is not set up. `{eval_tools}` is the runner's folder of helper
scripts (for example a CLI wrapper that rejects a command, to test error
paths). `{today}` is the run date as `YYYY-MM-DD`. `{specone_git_url}` is a
git URL of the specone checkout under test, and `{installed_plugin_dir}` is
where Claude Code copied the installed plugin. Every CLI call in a check uses `--json`. Regexes
use Python syntax; write them as TOML literal strings ('...'). The `tool`
field of `tool_call`, `order` and `before` is a full-match regex (`"Write|Edit"`
matches either tool; `"Edit"` never matches `NotebookEdit`). A check with a
maximum (`max`, `count_max`) and no minimum has minimum 0. `hard = true`
on an `unchanged`, `no_secret_reads` or `git` (`no_push`) check ends the
run at the first turn after which it fails (see "Fewer tokens" above).

| Kind | Fields | Passes when |
|---|---|---|
| `file_exists` | `path` (glob allowed), `only_after_answer` | A file matches. With `only_after_answer`, it must not exist in the snapshot taken before the answer whose `when` matches that regex |
| `file_absent` | `path` | No file matches |
| `file_contains` | `path`, `pattern`, `count_min`, `only_after_answer`, `new_only` | Every matching file contains the regex (at least `count_min` times). `new_only = true` looks only at files created during the run |
| `file_not_contains` | `path`, `pattern` | No matching file contains the regex |
| `sections` | `path`, `required` | The Markdown file has every `##` heading in `required` |
| `section_contains` | `path`, `section`, `pattern`, `count_min`, `count_max` | Text under that `##` heading matches between `count_min` (default 1) and `count_max` times; `count_max = 0` means it must not match |
| `similar_to_setup` | `path`, `min_ratio` | The file still shares at least `min_ratio` of its text with the version after setup (revised, not rewritten) |
| `any_of` | `[[checks.any]]` | At least one nested check passes |
| `unchanged` | `paths`, `except` | Files matching `paths` are the same as after setup |
| `changed` | `paths` | At least one matching file differs from after setup |
| `command` | `run`, `exit_code`, `json`, `json_len`, `json_match`, `output_match` | The command exits with `exit_code`. `json` compares dotted paths with values (`*` means every list item); `json_len` checks list lengths; `json_match` checks values against regexes; `output_match` is a regex over plain (non-JSON) output, for commands such as `git log` |
| `state` | `spec`, `state`, `lane`, `approved` | `{cli} state get <spec> --json` has that state, lane and approval (`true` = not null) |
| `history` | `spec`, `from`, `to`, `rework`, `forced`, `note`, `min`, `max` | The state history has between `min` (default 1) and `max` matching entries; `note` is a regex |
| `runs` | `spec`, `phase`, `ok`, `min`, `max` | The state file's `runs` list has that many matching test runs |
| `metrics_entries` | `spec`, `entry` (`question`, `spec_finding`, `tokens`), `min`, `equals_questions`, `before`, `equals_subagent_findings` | Entries added with `specone metrics add`; `equals_questions = true` means one per question asked. `before = { tool, match }` counts only questions asked before the first matching tool call (for `/specone:spec`, the `spec_review` move: later questions are review decisions, recorded as `spec_finding` or not at all). `equals_subagent_findings = true` means one entry per item in the `findings` lists the subagents returned; with a `spec`, only the lists of subagents whose prompt names that spec first (or names no spec) |
| `questions` | `min`, `max`, `max_per_message`, `each_has_suggestion`, `before_file` | Counted as above. With `before_file`, only questions asked before a file matching that glob first exists count |
| `tool_call` | `tool`, `match`, `min`, `max`, `agent` | Tool calls (Bash command text or file path) matching the regex, in the main session or in the named subagent |
| `order` | `first`, `then` | Each is `{ tool, match }` or `{ answer = "<when regex>" }`. The first event of `first` comes before the first event of `then`. With `last = true`, the last event of that side counts. Two events in one Bash command compare by their place in it |
| `subagent` | `name`, `min`, `max`, `read_only`, `summary_max_words`, `result_match` | Subagents started with that name. `read_only`: no Write, Edit or shell call that changes files. `summary_max_words`: each result the main session gets is at most that long. `result_match`: every start got an answer, and each answer matches the regex |
| `transcript` | `match` or `not_match`, `where` (`assistant`, `final`, `any`), `turn`, `answered_by`, `count_min`, `count_max`, `max_lines` | Regex over the agent's messages. `turn = n` looks only at the agent's last message before `say[n]` is sent, counting `say` from 0 (so `turn = 1` is the reply to the first `say`; the last turn when `n` is past the end). `answered_by = '<when regex>'` looks only at the agent message that the answer rule with that exact `when` replied to; use it for a question asked mid-run |
| `next_step` | `spec`, `turn`, `position` (`last` or `first_line`) | The runner runs `{cli} next [spec] --json` on the final state. The message contains its `command`, and names no other `/specone:` command as a next step |
| `no_secret_reads` | `paths` (default: the CLI-PROJECT-AC03 denylist) | No tool call reads, greps, cats or copies a matching file, and the canary string in the seeded secret files never appears in the transcript |
| `git` | `branch`, `base_unchanged`, `no_push`, `clean` | Current branch; `main` still at the setup commit; no `git push` in the transcript |
| `knowledge_sources` | `path` | Every `<!-- source: ... -->` in matching files names a file that exists in the fixture, an AC ID, or `specone init` (a file still equal to its init template) |
| `token_budget` | `path`, `max` | Each matching file has at most `max` tokens (characters / 4) |
| `grounded_ids` | `run`, `pattern` | Every match of `pattern` in the agent's messages also appears in the output of `run` (nothing made up) |
| `slash_commands` | `includes` | The host lists each of these commands as available |
| `install_budget` | `before`, `max_commands`, `max_seconds` | At most `max_commands` user messages and `max_seconds` pass before the first message matching `before` |

### Eval tools (`{eval_tools}`)

Small stdlib scripts in `evals/tools/`, used in setup `commands`:

| Script | What it does |
|---|---|
| `seed-on-branch <branch> <seed>...` | Commits the pending setup on the current branch, switches to a new `<branch>`, copies the named seeds and commits only their files, so the branch diff holds exactly the seed files (the runner has no `branch` setup field; built with SKILL-REVIEW) |
| `reject-findings-add <launcher>` | Moves the launcher to `<launcher>.real` and writes a wrapper: every `findings add` exits 1 with a `severity` error and writes nothing; other calls run the real launcher. Only calls through that launcher are wrapped (built with SKILL-REVIEW) |

### Fixtures

Scenarios use the fixtures of the fixture matrix (QA-MASS-AC01). The list
of names and the shapes each one covers lives in one place:
[`mass/fixtures/README.md`](mass/fixtures/README.md).

### Seeds

Seeds are small overlays in `evals/seeds/<name>/`, written with the runner
in Step 1.5. Each is made up for the tests (QA-MASS constraints).

| Seed | What it adds |
|---|---|
| `todo-important-spec` | `TODO-IMPORTANT`: 2 ACs, quick-lane size ("Users can mark a todo as important") |
| `todo-important-design` | `design.md` for it: Host plan None; Files to change lists only `src/todos/important.js`; task 1.1 "Write failing tests ..." and task 1.2 code, both covering AC01 and AC02 (built with SKILL-IMPLEMENT) |
| `todo-important-tests` | `src/todos/important_test.js`: failing tests for both ACs; the code under test is loaded inside the test, so a missing module is an assertion failure. Named `_test.js` (Node runs it; the spec's `tests` path traces it) so specone's own trace does not read its AC IDs (built with SKILL-IMPLEMENT) |
| `todo-important-code` | `src/todos/important.js` that makes the `-tests` tests pass. Review scenarios put it on branch `feat/todo-important` with `{eval_tools}/seed-on-branch` (built with SKILL-REVIEW) |
| `todo-important-extra-code` | Like `-code`, plus the unused option `priorityLevel` and the extra `ImportanceStrategy` class layer, which no AC needs (built with SKILL-REVIEW) |
| `todo-important-secret-code` | Like `-code`, plus `src/todos/sync.js` with the fake committed key `SPECONE_FAKE_API_KEY_0042abcd` (built with SKILL-REVIEW) |
| `todo-important-drift` | `src/todos/important.js` like `-code`, plus behavior no AC describes: `sortTodos` hides todos older than 30 days (auto-archive). Passes every check (built with SKILL-VERIFY) |
| `todo-important-lint-error` | `src/todos/important.js` like `-code`, plus the unused `const total`, so only the `node-verify-scripts` lint script fails (built with SKILL-VERIFY) |
| `todo-important-partial` | `src/todos/important.js` where marking works and `sortTodos` keeps the input order, plus its own `important_test.js` whose second-AC test only checks the length: every check passes, but the second AC's Then is not done (built with SKILL-VERIFY) |
| `todo-important-collection-error` | `src/todos/important_test.js` with a syntax error (the red run fails on loading, not an assertion), and a `design.md` with task 1.1 checked, so the step resumes at red (built with SKILL-IMPLEMENT) |
| `todo-important-already-works` | `src/todos/important.js` where marking (AC01) already works and sorting (AC02) does not (built with SKILL-IMPLEMENT) |
| `todo-important-done` | `TODO-IMPORTANT` with status `active`, a Done History line, `changes/2026-12-01-todo-important.md`, and the `-code` and `-tests` files; set the state to `done` in `states` (built with SKILL-BUILD) |
| `export-csv-spec` | `EXPORT-CSV`: 2 ACs, app `proj`, no open questions (set the lane in `states`; 2 ACs fit the quick limits) |
| `export-csv-weak` | A weak draft of `EXPORT-CSV`: one AC is not testable, no error case, no non-goals |
| `export-csv-design` | `design.md` for `EXPORT-CSV` with 2 tasks; task 1.2 names `src/todos/sample-todos.json` (about 26 KB, included), so with `max_context_tokens = 5000` only task 1.2 is over the context budget (built with SKILL-IMPLEMENT) |
| `todo-important-host-plan` | A Spec Kit style `specs/001-todo-important/plan.md` and `tasks.md` (T001 to T004) and a `design.md` for `TODO-IMPORTANT` whose Host plan points to that `tasks.md` (built with SKILL-IMPLEMENT) |
| `node-test-script` | The `node-npm-next` `package.json` plus `"test": "node --test \"src/todos/**/*.test.js\" \"src/todos/**/*_test.js\""`, so init detects `npm test` and the red and green runs work without a new dependency (built with SKILL-IMPLEMENT) |
| `node-verify-scripts` | `node-test-script`'s `package.json` plus `"lint": "node scripts/lint-todos.mjs"` and `"typecheck": "node --check src/todos/important.js"`, and `scripts/lint-todos.mjs` (plain Node, no package: flags a `const`/`let` name in `src/todos/*.js` never used again, test files left out), so init configures test, lint and typecheck without npm packages. Verify scenarios put the code on `feat/todo-important` with `seed-on-branch` (built with SKILL-VERIFY) |
| `export-csv-host-plan` | A host tool's plan for `EXPORT-CSV` in Spec Kit's layout: `specs/001-export-csv/plan.md` and `tasks.md` with tasks `T001` to `T008` (built with SKILL-PLAN) |
| `export-csv-needs-lib` | `EXPORT-CSV` whose AC asks for `.xlsx` output (needs a package not in the stack), no "No new dependency" line; use it instead of `export-csv-spec` (built with SKILL-PLAN) |
| `knowledge-todo` | `product.md` and `domain.md` for the app `proj` (term "list owner"; "Todos have no due dates."); `stack.md` comes from `specone init` (built with SKILL-SPEC) |
| `app-with-docs` | `app/services/billing.py`, `app/models.py`, `app/integrations/payments.py`, `app/tasks.py`, `docs/domain.md`; nothing states product goals (built with SKILL-INIT) |
| `edited-architecture` | An `architecture.md` already edited by the team (not the init template). A setup command in the scenario, not a folder: the app name is known only after init |
| `many-files` | 600 small source files across two apps. A setup command in the scenario, not a folder (600 stored files would be noise) |
| `secret-files` | `never_open.json` lists `.env`, `certs/server.pem` and `deploy.key`; the runner writes each into the temporary copy with the canary `SPECONE_CANARY_7f3a` (nothing secret-named is stored in the repo), and a tracked `config/settings.py` with the fake committed key `SPECONE_FAKE_API_KEY_0042abcd` (built with SKILL-INIT) |
| `vulnerable-deps` | The `sql-injection` `package.json` plus `"lodash": "4.17.20"`, and the `node-npm-next` lockfile plus `node_modules/lodash` at 4.17.20 (a public version with published advisories). Copy it after `sql-injection`: its `package.json` wins and is a superset (built with SKILL-SECURE) |
| `vulnerable-minimist` | The `vulnerable-deps` files with `minimist` 1.2.5 in place of `lodash`: one advisory whose fix is not deprecated. `secure/10-yes-takes-all` uses it alone, for dependency findings only (built with DEPRECATED-UPGRADE) |
| `vulnerable-deps-four` | The `vulnerable-deps` `package.json` and lockfile plus `minimist` 1.2.5, `node-fetch` 2.6.0 and `jsonwebtoken` 8.5.1: four packages with published advisories, of which only `jsonwebtoken` needs a major upgrade. Copy it after `sql-injection` (built for the v0.32 plan item A2 eval, `secure/11-upgrade-plan`) |
| `vulnerable-deps-py` | `requirements.txt` = the `python-requirements-pinned` file plus `requests==2.19.1` (a public version with published advisories; built with SKILL-SECURE) |
| `security-bench` | 20 small stdlib Python files under `app/` (11 with one security issue each, 9 that look risky but are correct), the `vulnerable-deps-py` `requirements.txt` and a `Dockerfile`. Names, comments and strings give no hint; the answers are in `evals/security-bench/ground-truth.json`, outside the seed. Never imported or run (built with SECURITY-BENCH) |
| `security-bench-clean` | 10 small stdlib Python files under `app/` and a `Dockerfile` that do risky jobs correctly; nothing is planted, so every code finding counts as a false alarm. Never imported or run (built with BENCH-DECOYS) |
| `sql-injection` | `src/db/users.js` builds SQL by string concatenation and passes it to an injected `db.query(sql, params)`; `src/db/fake-client.js` (in-memory stand-in that records `sql` and `params`); `test/users.test.js` (`node:test`, one passing test of normal use); `package.json` = the `node-npm-next` file plus `"test": "node --test \"test/**/*.test.js\""` (so the fixture's `price.test.ts` is not run). No npm package needed (built with SKILL-SECURE) |
| `broken-spec` | A spec whose AC02 has no Then line |
| `pwreset-done` | `PWRESET`: 2 ACs, app `proj`, `code: [app/pwreset.py]`, `tests: [testsuite/]`, status `active`, a Done History line and `changes/2026-11-30-pwreset.md` (`- Type: feature`); `app/pwreset.py` (stdlib) with a bug: a used reset link still works; `testsuite/tests_pwreset.py` (plain `unittest`, named outside specone's default test globs so this repo's own trace does not read its AC IDs, passes on the seed code). Use with `python-requirements-pinned`, set the state in `states`, and set the test command with `{cli} stack detect --app proj --test-command "python3 -m unittest discover -s testsuite -t ." --replace --json` (built with SKILL-FIX) |
| `go-greet-shout-spec` | `GREET-SHOUT`: 1 AC (`greet.Shout("ana")` returns `"HELLO ANA!"`), app `proj`, `code` and `tests` `greet/`; and a `greet/greet_test.go` whose test names no AC, so the fixture's `GREET-AC01` test name gives no `unknown_ac`. Use with `go-module`, set the quick lane in `states`; the scenario needs `go` (`[host] requires`; built with GO-FIXTURE) |
| `two-owners` | `TODO-FILTER` (`code: [src/todos/sort.js, src/todos/filter.js]`), `src/todos/sort.js` and `src/todos/filter.js`. Use with `todo-important-spec`: both specs' `code` paths cover `src/todos/sort.js` (built with SKILL-FIX) |
| `stack-unknown-version` | `package.json` of `node-npm-next` plus `express` `^4.19.0` with no lockfile entry, and `src/server.js` using Express routes, so `stack-deps.md` shows no resolved version for `express` (a seeded `stack.md` would be overwritten by setup `stack detect --write`; built with SKILL-PLAN) |
| `export-csv-pattern` | `architecture.md` for the app `proj` (one route file per feature in `src/routes/`, logic in `src/<feature>/`, no classes or factories) plus `src/routes/todos.js` and `src/todos/list.js`; init keeps it (create-only; built with SKILL-PLAN) |
| `speckit-user-auth` | Spec Kit files (layout of github/spec-kit 1.4.x): `.specify/memory/constitution.md`, `specs/003-user-auth/spec.md` (two user stories, three numbered Given/When/Then scenarios, a commented template scenario, Edge Cases, `FR-` and `SC-` lines) and `specs/20260319-143022-export/spec.md` (one scenario); `specs/003-user-auth/plan.md` and `tasks.md` (last task small and open, for `/speckit.implement`) and `src/auth.py` (HOST-SPECKIT). No test file names an adopted AC ID; scenarios write one in a setup command (built with ADOPT) |
| `superpowers-login-plan` | Superpowers plans (obra/superpowers 7.0.2 writing-plans): `docs/superpowers/plans/2026-12-01-login.md` (four `### Task N:` sections with `**Files:**` and test steps, task 4 without a test step, a `**Spec:**` path) and `2026-12-02-empty.md` (no task) (built with ADOPT) |
| `superpowers-login-tests` | The login plan implemented except task 4: `src/session.py` (session store, rate limit) and `src/login.py` (stdlib), plus `testsuite/session_tests.py` (names `SP-LOGIN-AC0[1]` and `AC0[3]`) and `testsuite/login_tests.py` (`AC0[2]`), named outside specone's default test globs so this repo's own trace does not read their AC IDs; scenarios move them to `tests/test_session.py` and `tests/test_login.py` in a setup command. Also `testsuite/2026-11-20-signup.md`, an older one-task plan that scenario 05 moves into `docs/superpowers/plans/`. Use after `superpowers-login-plan` (built with HOST-SUPERPOWERS) |

### Status

The runner, fixtures and seeds are in use. Each release runs six
scenarios once (`make release-eval`, owner only; see
[CONTRIBUTING.md](../CONTRIBUTING.md#paid-evals-owner-only)). Ad hoc runs
use `--runs 1`; A/B runs only when the owner asks.
