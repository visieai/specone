# specone CLI architecture

Developer doc for the CLI in `plugin/cli/` (users: [README](../../README.md)).
Setup and checks: `make setup`, then `make check` from the repo root
([CONTRIBUTING](../../CONTRIBUTING.md)). Run it from a checkout with
`./specone` or `plugin/cli/bin/specone`; install it with
`uv tool install` from git (D0039, setuptools build). Layout: `src/specone/`
(described here), `tests/` (one file per spec, test names carry AC IDs),
`bin/specone` (launcher), `pyproject.toml`.

The shared contract for the CLI modules. Designs in
`specs/features/cli-*/design.md` build on it; change it here first. The
module map below names the spec of each module. Standard library only
(D0003), Python 3.11+, `mypy --strict`, Google docstrings (D0013).

## Module map

Every top-level import (one in a module's body, run when the module loads)
points down this table: a module imports only modules below it. An import
inside a function may point up; each one is listed under the table. The
test `tests/test_arch_docs.py` checks both (ARCH-DOCS-AC01).

The module layers: `cli.py` discovers the command modules (each has a
top-level `register`), and they use the shared modules. An edge `A --> B`
is an import of `B` in `A`.

```mermaid
flowchart TD
  cli[cli.py: parse and dispatch] --> commands
  subgraph commands[command modules]
    adopt
    amend
    approve
    audit
    branch
    context
    findings
    guard
    init
    knowledge
    map
    metrics
    owner
    pr
    self_upgrade
    stack[stack/]
    state
    status
    superpowers
    trace
    validate
    workflow
  end
  commands --> shared
  subgraph shared[shared modules]
    approval
    audit_checks
    checkout
    claims
    codex_agents
    command
    frontmatter
    guard_text
    modules
    project
    secrets
    shared_proof
    spec
    state_merge
    tools
    update
    upgrade
  end
  state --> spec
  spec --> frontmatter
  spec --> project
  project --> secrets
  project --> command
```

| Module | Role | Spec |
|---|---|---|
| `cli.py` | Parser, command discovery, dispatch, output, exit codes | CLI-CORE |
| `guard.py` | `specone guard`: the plugin's PreToolUse hook; refuses a tool call that names a secret file, runs a human-only command (`approve`, also with `--pr`, `findings waive`, the removed `findings accept`, `owner`, `--force`, or `gh pr review --approve`/`-a`, and a `gh api` review write without an inline `COMMENT` or `REQUEST_CHANGES` event; one linear pass) or writes a spec's `state.json` or `review.sarif` (`deny` decision), lets everything else through, always exit 0. `cli.main` runs it before any project loading | SECRET-GUARD, HUMAN-ONLY, APPROVE-PR |
| `init.py` | `specone init`: config, knowledge files, module files (`apps` mode), AGENTS.md, launcher | CLI-INIT |
| `status.py` | `specone status` (rows: waiting for the user first, then by ID; PLUGIN-BASE-AC04) | CLI-WORKFLOW |
| `amend.py` | `specone amend <ID> --note -` (internal; the spec and fix skills run it after an approved AC edit): needs a changed or added AC (`approve.changed_acs`), adds the History line, moves the spec to `spec_review` (`done` through `draft`) with `apply_move` and prints the approve command from `specone next`; never approves | SPEC-AMEND |
| `context.py` | `specone context` (module files by glob overlap in `apps` mode), `specone next`, `specone handoff` | CLI-CONTEXT |
| `upgrade.py` | `migrate`: renames the names from before 0.6 (`po_review`, `po_finding`) in spec `state.json` and `metrics.json` files; used by `init` (writes) and `next` (detects) | CLI-INIT |
| `owner.py` | `specone owner approve|waive`: the owner's words from stdin (the `/specone:approve` and `/specone:waive` skills; waive takes a reason type `false-positive|accepted-risk|wont-fix`; the removed `accept` action only answers with the removal message, WAIVE-ONE), split on whitespace, checked, then run through `approve`'s and `findings`' own parsers and run functions; on success the text adds `specone next`; `--exit-zero` (applied after any launcher hand-over, never passed to it) turns a refusal into exit 0 with `refused (exit <N>)`, the next step and `exit_code` | OWNER-COMMANDS, FLOW-TRIM |
| `pr.py` | `specone pr <ID>`: for a `done` spec on its own branch (`branch.run` dry run names it; never the main branch), `git push -u origin <branch>`, then the open PR of the branch or `gh pr create` with pr.md's first line as title and the rest in a temporary body file; argument lists only, no `--force`; on any failure the error as it is and the commands to run by hand | FLOW-SHIP |
| `self_upgrade.py` | `specone upgrade` (human-only): finds the install type (plugin, uv, pipx, pip, submodule), plans fixed argument lists, refuses before any change when it is not sure, runs them with no shell and no input and stops at the first failure. Loads every module before the first command, which may replace specone's files | UPGRADE-CMD |
| `update.py` | `check`: for `specone next` only, the latest release from GitHub (`https://api.github.com/repos/visieai/specone/releases/latest`, `User-Agent: specone/<version>`, no project data) at most once a day, 4 hours after a failure (cached in the user cache folder, 2-second timeout; a failure is silent until checks failed on 3 days, then one line a week names one of four fixed causes; off with `SPECONE_NO_UPDATE_CHECK`, `CI` or `[updates] check = false`) and the notice line that names `specone upgrade`; `fetch_latest` is the one request, also for `self_upgrade.py` | UPDATE-NOTICE |
| `approval.py` | No command: the checks behind `specone approve <id> --pr <n>`. Reads the spec pull request through `gh` as untrusted data, checks that it changes a file in the spec's folder, the reviewer's write access, that the reviewer is not the author, the head commit and the AC hash, and returns the approver; each refusal is a `PrRefusedError` that `approve` reports in `refusals` | SPEC-PR-SYNC, APPROVE-PR |
| `audit.py` | `specone audit`: OSV dependency check; `specone audit waive` stores one advisory waiver for 30 days (human-only). The check (`collect`, `lookup`, `advisory`, CVSS 3.x score, version key) and the `--sarif` security report through `findings` (no copy of its checks or mapping). One of the network uses (the others are `specone approve --pr`, which calls GitHub through `gh` in `approval.py`, the release check of `specone next` and `specone upgrade` in `update.py`, and the pushes of `pr.py`): `_http_fetch`, only `https://api.osv.dev/v1/...`, stdlib `urllib`, 30 s timeout, 16 MB body limit, `User-Agent: specone/<version>`, nothing sent but package names and versions; tests pass a fake transport | CLI-AUDIT |
| `audit_checks.py` | No command: the deterministic checks of `specone audit` (`run_checks`): secret-named files by path from one `git ls-files -t` call (outside git, the folder walk), secret values in listed text files (`secrets.SECRET_VALUE_KINDS`, each format searched on its own for speed; 1 MB per file, 50 MB in all), text rules for `.github/workflows/*.yml` and unchecked ecosystems by file name. Imports only `secrets`; `audit` imports it and runs it while OSV answers | SECURITY-CHECKS |
| `metrics.py` | `specone metrics add|record|summary`; `summary` gives medians per lane across `done` specs and writes nothing | CLI-METRICS, METRICS-BASELINE |
| `findings.py` | `specone findings add|waive|list|scope|fixcheck|synced` (waive takes `--type false-positive|accepted-risk|wont-fix`; the hidden `accept` only answers with the removal message, WAIVE-ONE), `review.sarif` (with the `last_review` run property), `open_blockers` guard; `scope` picks the review base, lists changed and secret files and writes `.specone/state/<ID>.review.diff` without secret files (imports `context.changed_files` inside the function: `context` imports `findings`); `fixcheck` checks a small fix's proof order and size without changing a file; `synced` records a clean spec sync (`last_sync`), which `scope --full` reuses by `review_untouched` | CLI-FINDINGS, SKILL-REVIEW, EARLY-SYNC, REVIEW-COST |
| `knowledge.py` | `specone knowledge record` (the knowledge step), the `knowledge_missing` done guard, the `knowledge_source_missing` validate check (a cited path or `file:line` that does not exist) and pattern entries (`patterns.md` and the per-spec `patterns/<spec-id-lower>.md` files) matched to a task's files for `context` | CLI-KNOWLEDGE |
| `state_merge.py` | No `register`: the `state.json` merge driver behind `specone state merge` (git runs it): joins runs, takes one-side changes, else git's line merge and exit 1 | STATE-MERGE |
| `workflow.py` | `specone new|lane|testrun`; plan, red-green and done guards | CLI-WORKFLOW |
| `checkout.py` | No command: a temporary `git worktree` checkout of HEAD for one test run, with the ignored `node_modules`, `.venv` and `venv` folders linked in, removed after the run; `testrun` uses it for verify when `clean_run` is set | CLEAN-RUN |
| `approve.py` | `specone approve [--pr N]`, AC hashes, `use_approve`/`approval_stale` guards, late-state check | CLI-APPROVE, APPROVE-PR |
| `shared_proof.py` | Reads every spec's runs: reuses another spec's clean passing run at HEAD (`proven_by`), refuses on any failed run or unreadable state file | VERIFY-ONCE |
| `modules.py` | Module detection for app-based knowledge: framework layouts on the walker's file list, no file opened (D0036) | CLI-INIT |
| `stack/` | `specone stack detect` (package; inside: cmd > stackmd > detect > python, node, go > locks > apps > files > model) | CLI-STACK |
| `superpowers.py` | `specone superpowers hook|newest`: the plugin's `PostToolUse` hook (plan filter, project root from the plan's path, adopt in process, `additionalContext` text capped at 9,000 characters, always exit 0) and `newest` (the newest plan in `docs/superpowers/plans/`; see "HOST-SUPERPOWERS" below). Imports `adopt`, `project` | HOST-SUPERPOWERS |
| `map.py` | `specone map`: changed files to specs and ACs (uses trace's `compile_glob`) | CLI-MAP |
| `branch.py` | `specone branch <ID>`: the spec's build branch, `feat/<id-lower>` or `fix/<id-lower>` (after a `fix:` note), reusing an existing branch of that kind, else an older `specone/<id-lower>` branch; switches with `git switch` (`-c` new, `-C` when already merged) and lists the uncommitted paths it carried; `spec_branches()` is used by `findings scope` and `map --fill` | CLI-WORKFLOW |
| `claims.py` | No command: advisory worktree ownership of a spec build, kept under the git common dir; stalled after `[agents] stall_hours`; only `specone handoff --takeover` replaces another owner | SPEC-CLAIM |
| `codex_agents.py` | No command: plans the project's Codex custom agents (`.codex/agents/specone-<role>.toml`) from the role references in the portable skills `tools.portable_skills_dir()` gives; keeps every existing file except one whose exact bytes hash to an older shipped text for its role (`SHIPPED_ROLES`; init rewrites it, `update`, and hashes it again right before the write with `still_shipped`), reports a name clash, any other changed file or a missing reference as a conflict (init warns `codex_agent_not_added`). `unsafe_directory` is the real-folder check (lstat, never followed) init uses for `.codex`. Imports `frontmatter`, `secrets`, `tools`; `init` uses it for `--tools codex` | CODEX-AGENTS, CODEX-ROLE-UPGRADE |
| `tools.py` | Tool table and `init --tools`: plan, link or copy the portable `specone-*` skills, `unchanged`/`update`/`conflict` (no `register`) | INSTALL-ANY-TOOL, SKILL-UPGRADE |
| `trace.py` | Test discovery, AC mentions, `specone trace`, trace checks for validate; `compile_glob` and `globs_overlap` | CLI-TRACE |
| `validate.py` | `specone validate`, `Issue`, check registry | CLI-VALIDATE |
| `adopt.py` | `specone adopt`: Spec Kit scenarios and Superpowers plan tasks to stable AC IDs in `.specone/adopted.json`, one generated spec each in `specs_dir` (see "ADOPT" below). Imports `state`, `spec`, `secrets`, `frontmatter`, `project`, `command`; imported at the top by `context`, `status`, `superpowers`, `validate` and `stack/` (`stack/stackmd.py`), and inside a function by `approve` | ADOPT |
| `state.py` | State file, transition table, lock, atomic write, `apply_move`, `specone state get|set|list|merge` (`merge` is the merge driver git runs, see `state_merge.py`) | CLI-STATE |
| `spec.py` | `Spec` and `AC` data classes, parse, discover, select; `amend_lines` and `amended_by` read History amend lines once for context, trace and validate | CLI-VALIDATE, AMENDED-BY |
| `guard_text.py` | No command: `without_text` proves that a Bash call is clear and gives it back without the words a program reads as text (patterns, filters, selectors, messages), else None; `without_stars` takes the star off a name in Python code or arithmetic; one option table per program; `guard.py` then checks the rest as always | GUARD-PROSE |
| `frontmatter.py` | Front matter subset parser (D0008) | CLI-VALIDATE |
| `project.py` | Project root and config | CLI-PROJECT |
| `secrets.py` | Secret denylist and the shared file walker | CLI-PROJECT |
| `command.py` | `SpeconeError`, `UsageError`, `Result`, `error_payload`, `add_command` | CLI-CORE |

Imports inside a function that point up the table:

- `approve.py` → `approval.py`, `approve.py` → `findings.py`
- `context.py` → `init.py`
- `findings.py` → `context.py`
- `map.py` → `metrics.py`
- `owner.py` → `cli.py`, `owner.py` → `context.py`, `owner.py` → `init.py`
- `project.py` → `tools.py`
- `shared_proof.py` → `workflow.py`
- `stack/` → `init.py`
- `self_upgrade.py` → `init.py`
- `state.py` → `claims.py`, `state.py` → `context.py`, `state.py` → `findings.py`,
  `state.py` → `metrics.py`, `state.py` → `shared_proof.py`, `state.py` → `state_merge.py`,
  `state.py` → `validate.py`, `state.py` → `workflow.py`
- `update.py` → `init.py`
- `validate.py` → `stack/`
- `workflow.py` → `context.py`, `workflow.py` → `findings.py`

`cli.py` discovers every command module (see Command discovery). Importing
a provider registers its checks or guards. The check providers, which call
`register_check`, are `approve`, `knowledge`, `stack/` and `trace`. The guard
providers, which call `register_guard`, are `approve`, `findings`,
`knowledge`, `state` and `workflow`. `validate.py` and `state.py` import
the other providers only inside functions (`validate.py` imports `state`
itself at the top). `init.py` imports
`codex_agents`, `modules`, `tools` and `stack`; `modules.py` imports only `stack.model`;
`tools.py` imports only `command`.

## command.py (shared types, no specone imports except `__version__`)

```python
Subparsers: TypeAlias = "argparse._SubParsersAction[argparse.ArgumentParser]"

class SpeconeError(Exception):             # moved from cli.py; cli.py re-exports it
    def __init__(self, message: str, exit_code: int = 1) -> None: ...
    exit_code: int

class UsageError(SpeconeError):            # exit_code is always 2
    def __init__(self, message: str) -> None: ...

@dataclass(frozen=True)
class Result:
    schema: str                          # "specone.<command>/<n>"
    data: dict[str, Any]                 # payload fields other than schema and ok
    exit_code: int                       # 0 or 1 only
    text: str                            # human report, printed when --json is not set
    def payload(self) -> dict[str, Any]: # {"schema": schema, "ok": exit_code == 0, **data}

def error_payload(message: str) -> dict[str, object]:
    # {"schema": "specone.error/1", "ok": False, "error": message}

def global_flags() -> argparse.ArgumentParser:
    # add_help=False parent with --json (store_true) and --root PATH,
    # both default=argparse.SUPPRESS so a subparser never overwrites them.

def add_command(subparsers: Subparsers, name: str, help_text: str,
                *, needs_config: bool = True) -> argparse.ArgumentParser:
    # subparsers.add_parser(name, parents=[global_flags()], help=help_text)
    # then set_defaults(needs_config=needs_config); returns the subparser.
```

## Command modules

Each command module provides:

```python
def register(subparsers: Subparsers) -> None:
    # p = add_command(subparsers, "<name>", "<help>"); add arguments;
    # p.set_defaults(run=run)
def run(args: argparse.Namespace, project: Project) -> Result: ...
```

`run` returns a `Result` for success (exit 0) and for failed checks or
refusals (exit 1, listed inside `data`). It raises `SpeconeError` only when no
result can be produced.

## cli.py

```python
COMMANDS: tuple[Callable[[Subparsers], None], ...] | None = None
    # None: found on first use by _commands() (see Command discovery);
    # tests may set it to a fixed tuple.

class _Parser(argparse.ArgumentParser):  # error() raises UsageError instead of exiting
def _build(only=None) -> tuple[ArgumentParser, Subparsers]  # --version, global flags, COMMANDS
def command_names() -> list[str]                # registered subcommand names, sorted
def main(argv: Sequence[str] | None = None) -> int
```

`main` flow: argv exactly `["guard"]` is a short-cut: it runs
`guard.hook_main` with no parser and no project loading, so a broken config
can never become exit 2 (which Claude Code reads as "block"). Otherwise
`want_json = "--json" in argv` (tokens before `--`), so usage errors can
print JSON. Parse; `UsageError` gives exit 2. No subcommand:
print help, exit 0. `project = load_project(getattr(args, "root", None),
need_config=args.needs_config)`. `result = args.run(args, project)`.
Output: with `--json`, `compact_json(result.payload())` on stdout
and nothing else on stdout; without it, `result.text` on stdout. Return
`result.exit_code`. `SpeconeError`: error payload on stdout (`--json`) or
`specone: error: <msg>` on stderr, return `err.exit_code`. Any other
`Exception`: same, message `internal error: <type>: <msg>`, exit 1.
`--version` and `--help` keep argparse's `SystemExit(0)`.

Exit codes (CLI-CORE-AC02): 0 success (warnings allowed); 1 failed check,
refusal or internal error; 2 unknown command, invalid arguments, no project.

## project.py

```python
CONFIG_PATH = Path(".specone") / "config.toml"
DEFAULT_CONFIG: dict[str, Any] = {"specs_dir": "specs/features"}

@dataclass(frozen=True)
class Project:
    root: Path                 # absolute, resolved
    config: dict[str, Any]     # DEFAULT_CONFIG merged with the file (file wins)
    has_config: bool
    @property
    def specs_dir(self) -> Path:   # root / config["specs_dir"]

def find_root(start: Path) -> Path | None          # nearest start or parent with CONFIG_PATH
def load_config(path: Path) -> dict[str, Any]      # tomllib; SpeconeError(exit 1) on bad TOML
                                                   # or a non-string / escaping specs_dir
def load_project(root: str | None, *, need_config: bool = True,
                 cwd: Path | None = None) -> Project
```

`--root` is used as is (no upward search); a missing folder is a
`UsageError`. No config and `need_config`: `UsageError("no .specone/config.toml
found in <dir> or any parent folder; start with <skill spec> <idea>, or `specone
init` in a terminal")`, the skill in its `skill_ref` form (COMMAND-CONSISTENCY-AC03).
No config and not
`need_config`: root is `--root` or the current folder, config is defaults.

## secrets.py

```python
DENYLIST: tuple[str, ...]            # 55 name, path (`.kube/config`) and folder (`.ssh/`) patterns
ENV_EXAMPLES: tuple[str, ...]        # .env.example, .env.sample, .env.template: allowed
IGNORED_DIRS: frozenset[str] = frozenset({".git", "node_modules", ".venv", "venv",
    "__pycache__", "dist", "build", ".specone", "out", "coverage", ".next"})

def parse_rules(config, root) -> SecretRules   # built-in list + `[secrets] files`; .error, .ignored
def load_rules(start) -> SecretRules           # nearest .specone/config.toml, bounded read; fail safe
def active(rules)                              # context manager; cli.main runs each command in it
def secret_match(path, rules=None, *, allow=True) -> str | None  # the one matcher; what matched
def is_secret(path, rules=None) -> bool        # secret_match(...) is not None
def deny_forms(rules=None) -> list[str]        # Claude Code deny rule patterns (init)
def walk_files(root: Path) -> Iterator[Path]
    # CLI-PROJECT-AC04. In a git repo: `git ls-files -z --cached --others
    # --exclude-standard` with cwd=root (so .gitignore decides), folder
    # entries dropped, sorted by full path. Otherwise: os.walk(followlinks=
    # False) pruning IGNORED_DIRS and hidden folders, sorted per folder.
    # Secret names and non-regular files (lstat) are always dropped; yields
    # absolute paths. Never opens a file.
def git(root: Path, *args: str) -> bytes | None   # the one git runner; None on failure
def run_quietly(argv: list[str], cwd: Path) -> tuple[int, bytes] | None  # raw pipes, 60 s
def is_regular_file(path: Path) -> bool           # lstat; never opens
def read_bounded(path: Path, limit: int) -> bytes # O_NOFOLLOW|O_NONBLOCK, regular files only
def read_text_bounded(path: Path, limit: int = 1_000_000) -> str  # UTF-8; OSError if larger
```

Every read of a file specone does not write itself goes through
`read_bounded` (no symlink, FIFO or secret name). Every git call goes
through `git` or `run_quietly`. A read through `git` starts no
filter, hook, file monitor or signature program from the repository's own
config (SECRETS-HARDEN-TWO-AC05): fixed `-c` settings, plus `-c` settings
built from one config read per command and folder. `switch` and `worktree
add` run as typed by hand.

`secret_match` is the one matcher (SECRET-LIST): a name pattern matches the
file name, a path pattern the path's last parts, a folder pattern any
folder below the project root (every folder outside it). The project's
`[secrets] files` entries follow gitignore rules after the built-in list;
the last match wins, `!` allows one exact file, and no entry hides
specone's own files. Callers pass whole paths, never only a name. The hook
(`guard.py`) loads the rules from the call's `cwd`; the review Action keeps
a mirror in `review/src/specone_review/secrets.py`.

**Changing the secret-file list.** The built-in patterns live in
`DENYLIST` in `plugin/cli/src/specone/secrets.py`. The list text that agents
and skills show lives in one source file, `scripts/blocks/secret-files.md`.
A list change edits `DENYLIST`, that file, the review Action's mirror
(`review/src/specone_review/secrets.py`), `docs/install.md`,
`docs/security.md` and the `AGENTS.md` template
(`plugin/cli/src/specone/templates/AGENTS.md`), then runs `make skills`,
which writes the list into every agent and skill and their portable copies.
The copies in agents and skills are never edited by hand: the unit tests
(`make check`), `dist.py skills --check` and `make dist` fail on a copy
that differs (SECRET-RULE-ONE).

### Speed

Everyday commands should finish in under 300 ms (D0023). `make bench`
(`evals/mass/bench.py`) times `validate`, `status`, `context` and `next` on a
generated project of 200 specs x 7 ACs and 2,000 test files, 5 runs each,
and warns on a median at or over the limit. Wall times swing with machine
load; to compare two trees, run both against the same generated project in
turns and compare the child CPU time.

The matcher runs once or twice per project file, so it stays cheap: the
built-in name patterns are one compiled regex, a path is decided from its
text alone when no built-in folder or path pattern can apply and the
project has no `[secrets] files`, and an absolute path's result is kept for
the command (the walker and `read_bounded` check a file once). Links are
resolved per folder: a folder that is not a link resolves to its resolved
parent plus its name, cached per command (cleared by `active`); a link, or
any folder on Windows, is resolved in full. `spec_folder` and `runtime_dir`
use the same cache (`secrets.real_path`), and `amend_lines` compiles its
per-spec regex only for a spec with amend lines. Medians (CPU ms, 21
interleaved runs on one generated project, 2026-12-23, machine under load):

| Command | v0.31 | v0.32 |
|---|---|---|
| `validate` | 323 | 323 |
| `status` | 350 | 324 |
| `context BENCH-S001` | 294 | 294 |
| `next` | 351 | 320 |

The `specone guard` hook stays at about 45 ms a call.

## frontmatter.py

Subset (D0008): `key: value`, `key: [a, b]`, `key: []`, and `key:` followed
by `  - item` lines. Blank lines and lines starting with `#` are skipped.
Values are strings; matching outer quotes are removed. Anything else
(nested mapping, indented `key: value`, `- item` without a key, duplicate
key, a key that is not `[A-Za-z_][A-Za-z0-9_-]*`, no closing `---`) raises.

```python
FrontValue = str | list[str]

class FrontMatterError(ValueError):
    def __init__(self, message: str, line: int) -> None: ...   # line is 1-based in the file
    message: str
    line: int

@dataclass(frozen=True)
class FrontMatter:
    values: dict[str, FrontValue]
    lines: dict[str, int]      # key -> 1-based line
    end_line: int              # line of the closing ---

def parse_frontmatter(text: str) -> FrontMatter | None
    # None when line 1 is not exactly "---"; raises FrontMatterError otherwise
```

## spec.py

```python
SPEC_ID_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*(?:\.\d+)?$")  # root part 2..40 chars
AC_HEADING_RE = re.compile(
    r"^###\s+([A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*-AC\d{2,3})\s*:\s*(\S.*)$")
STATUSES = ("draft", "active", "deprecated")

@dataclass(frozen=True)
class Section:  name: str; line: int; lines: list[tuple[int, str]]   # name lower-cased
@dataclass(frozen=True)
class AC:       id: str | None; title: str; line: int; body: list[tuple[int, str]]
                # id None: a ### heading in Acceptance criteria without a valid AC ID
@dataclass(frozen=True)
class Spec:
    path: Path; rel_path: str; folder: str           # rel_path is POSIX, relative to root
    frontmatter: FrontMatter | None
    frontmatter_error: FrontMatterError | None
    sections: dict[str, Section]                      # "## " headings, outside code fences
    acs: list[AC]                                     # "### " headings in "acceptance criteria"
    @property id -> str | None       # frontmatter "id" when it is a str
    @property status -> str | None
    @property root_id -> str | None  # id without ".<n>"
    @property label -> str           # id, else folder.upper()
    def list_field(self, key: str) -> list[str]       # str -> [str], missing -> []

@dataclass(frozen=True)
class SpecLoadError: path: Path; rel_path: str; folder: str; message: str

def root_id(spec_id: str) -> str
def discover_specs(specs_dir: Path) -> list[Path]     # sorted specs_dir/*/spec.md; [] if missing
def parse_spec(text: str, path: Path, root: Path) -> Spec
def load_specs(project: Project) -> tuple[list[Spec], list[SpecLoadError]]
    # OSError / UnicodeDecodeError -> SpecLoadError, other specs still load
def select(specs: list[Spec], failures: list[SpecLoadError], ids: Sequence[str]
           ) -> tuple[list[Spec], list[SpecLoadError], list[str]]
    # an id selects a spec when it equals spec.id or arg.lower() == folder;
    # returns (specs, failures, unknown ids); empty ids selects everything
```

## validate.py

```python
Severity = Literal["error", "warning"]

@dataclass(frozen=True)
class Issue:
    severity: Severity; code: str; spec_id: str | None; file: str | None
    line: int | None; message: str; hint: str
    def to_dict(self) -> dict[str, Any]   # keys exactly as the fields above

@dataclass(frozen=True)
class CheckContext:
    project: Project
    specs: list[Spec]          # every loaded spec (cross-spec rules)
    selected: list[Spec]       # specs being reported on
    selected_ids: list[str]    # the ids given on the command line ([] = all)
    require_tests: bool

Check = Callable[[CheckContext], Iterable[Issue]]
def register_check(fn: Check) -> Check     # appends once; usable as a decorator
def validate(project: Project, ids: Sequence[str], *, require_tests: bool = False
             ) -> tuple[list[Issue], int]   # (sorted issues, number of specs checked)
def register(subparsers) -> None            # "validate [ids...] [--require-tests]"
def run(args: argparse.Namespace, project: Project) -> Result
```

Issue order: `(file or "", line or 0, code, message)`. Payload
`specone.validate/1`: `{"issues": [Issue], "counts": {"errors", "warnings",
"specs"}}`; exit 1 when `errors > 0`.

After all checks run, a warning is dropped when an error with the same
`(code, file, line)` exists, so an issue is reported once at its highest
severity (CLI-APPROVE-AC03 `untested_ac`).

Issue codes. Errors: `read_error`, `frontmatter_missing`,
`frontmatter_syntax`, `field_missing`, `id_format`, `folder_name`,
`status_invalid`, `section_missing`, `ac_heading`, `ac_prefix`,
`ac_duplicate`, `gwt_missing`, `placeholder_text`, `acs_missing`, `test_invalid`,
`unknown_spec`, `unknown_ac` and `tests_glob_not_tests` (trace), `knowledge_source_missing` and
`plan_source_missing` (knowledge). Warnings: `plan_reuse_missing` and
`plan_latest_version` (knowledge), `requirement_form` (REQ-WORDING), `forced_move`, `waived_blocker` (approve), `no_specs`, `test_file_skipped` (trace), `test_syntax_error` (trace,
only with `--require-tests`: a cited `.py` test file that `ast.parse` rejects;
never imported or run; CLI-TRACE-AC05). Either:
`open_question` (error if `active`, warning if `draft`), `untested_ac`
(trace; error with `--require-tests`, and from CLI-APPROVE in `reviewing`,
`verifying` and `done`). CLI-APPROVE: `approval_stale` (error).

## trace.py

```python
DEFAULT_TEST_GLOBS: tuple[str, ...] = ("**/test_*.py", "**/*_test.py", "**/tests/**/*.py",
    "**/*.test.js", "**/*.test.ts", "**/*.test.jsx", "**/*.test.tsx",
    "**/*.spec.js", "**/*.spec.ts", "**/*.spec.jsx", "**/*.spec.tsx", "**/*_test.go")
MAX_TEST_FILE_BYTES = 1024 * 1024
AC_REF_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]*(?:[-_][A-Z][A-Z0-9]*)*)[-_]AC(\d{2,3})(?![A-Za-z0-9])")

@dataclass(frozen=True)
class Mention:      ac_id: str; file: str; line: int              # ac_id in hyphen form
@dataclass(frozen=True)
class SkippedFile:  file: str; reason: Literal["too_large", "not_utf8", "unreadable"]
@dataclass(frozen=True)
class Scan:         files: list[str]; mentions: list[Mention]; skipped: list[SkippedFile]

def glob_to_regex(pattern: str) -> re.Pattern[str]  # "**/" -> (?:.*/)?, "*" -> [^/]*, "?" -> [^/]
def is_test_file(rel_path: str, globs: Sequence[re.Pattern[str]]) -> bool
def find_ac_refs(line: str) -> list[str]   # AC_REF_RE.finditer, "_" -> "-"
def scan_tests(project: Project, specs: list[Spec]) -> Scan
    # walk_files(project.root); match DEFAULT_TEST_GLOBS + every spec's "tests";
    # stat size first, then read bytes and decode UTF-8 strictly
def register(subparsers) -> None            # "trace [ids...]"
def run(args: argparse.Namespace, project: Project) -> Result
register_check(_trace_check)                # at import time
```

Payload `specone.trace/1`: `{"specs": [{"id", "file", "tested", "total",
"acs": [{"id", "title", "tests": [{"file", "line"}]}]}], "skipped":
[{"file", "reason"}], "counts": {"tested", "total"}}`. Always exit 0; an
unknown id raises `SpeconeError("unknown spec: <id>")` (exit 1).

## JSON contract

`docs/cli-json.md` lists every schema; `docs/schemas/<command>-<n>.schema.json`
(JSON Schema 2020-12) describes it. Schemas use only `type` (a name or list of names), `const`,
`enum`, `properties`, `required`, `additionalProperties`, `items`,
`minimum`, `minLength`, `pattern` and `oneOf` (exactly one branch matches),
so `tests/schema_check.py` (stdlib) can check outputs against them.

## Command discovery (2026-12-01, D0028)

`cli._commands()` imports every module in the `specone` package (except `cli`
and names starting with `_`) and registers each module that defines a
top-level `register(subparsers)`. Adding a command means adding one new
module; no shared file is edited. This lets steps be built in parallel.

## Step 1.2: state and the modules that move it

Full interfaces are in `specs/features/cli-state/design.md` (the Step 1.2
contract) and each spec's design. The shared rules:

- **State file** `<spec folder>/state.json` (`schema_version` 1): `id`,
  `state`, `lane`, `approval` (`{by, at, hash, ac_hashes}` or null),
  `blocked_from`, `question`, `runs` (testrun records with `move_index` and
  `matched`) and `history` (`{from, to, at, by, note, rework, forced}`).
- **IDs**: `state.check_id` refuses any ID that does not fully match
  `SPEC_ID_RE` before it becomes a file name (state, metrics, handoff).
- **Moves**: every state change goes through `state.apply_move` (inside
  `state.locked(path)`, written with `write_json_atomic`). A move the table
  forbids returns `not_allowed` without running guards. Guards are
  registered with `state.register_guard` at import; a move is blocked unless
  `force` is set and every refusal is forceable.
- **Refusals**: a guard returns a `Refusal` with a stable code, a message
  and whether it is forceable; a move is refused when any guard refuses,
  and `--force` (with a note) passes only when every refusal is forceable.
  `specone state set <id> approved` is always refused: approval goes
  through `specone approve`. The one list of codes, and of the forceable
  ones, is in [docs/cli-json.md](../../docs/cli-json.md#refusals-speconemove1-speconeapprove1-speconelane1)
  ("Refusals").
- **Locks**: `state.locked(path)` holds `<path>.lock` (never deleted).
- **Helpers others reuse**: `state.find_spec`, `load_state`, `update_state`,
  `move_result`; `findings.load_findings`,
  `open_blockers`, `check_findings`, `sarif_log`; `approve.spec_hash`,
  `open_questions`, `is_stale`; `workflow.load_design`, `app_for`,
  `config_int`, `changed_acs`.
- **Commands without a config**: `--version`, `init`, `next` (it answers
  with the init step), `stack detect` (used before init and by the mass
  runner), `audit`, `owner` (its run checks the config itself),
  `superpowers hook`, `state merge` (git runs it), `upgrade` and `guard` (all
  `needs_config=False`).
- **`testrun`**: runs the command in its own process group with an empty
  stdin, keeps only the last 64 KB of output in memory, kills the group at
  the timeout, and refuses an app path outside the project root. At the
  timeout it stops the group, then kills every process of the run: each
  descendant `ps` lists, and each process whose environment has the run's
  random `SPECONE_TESTRUN_<hex>=1` entry (`ps -E` on macOS,
  `/proc/<pid>/environ` on Linux), which finds one that left the group and
  lost its parent; then it kills the group (Windows: `taskkill /T`). The
  timeout and `duration_s` use a clock that counts sleep (macOS
  `CLOCK_MONOTONIC`, Linux `CLOCK_BOOTTIME`), as `time.monotonic` stops
  while the computer sleeps (CLI-WORKFLOW-AC10).

### State machine

The moves `state.allowed_moves` gives (guards not applied), checked by
`tests/test_arch_docs.py` (ARCH-DOCS-AC05). Edges without a label are the
full lane; edges labelled `quick` exist only in the quick lane, which skips
`planned` and `reviewing`. `approved --> verifying` is the guarded amend
path (AMEND-PROOF). Every active state can also move to `blocked` or
`cancelled`; the diagram shows that as one note, not as edges.

```mermaid
stateDiagram-v2
  [*] --> draft
  draft --> spec_review
  spec_review --> approved
  spec_review --> draft
  approved --> planned
  approved --> spec_review
  approved --> verifying : amend
  planned --> implementing
  planned --> spec_review
  implementing --> reviewing
  implementing --> planned
  implementing --> spec_review
  reviewing --> verifying
  reviewing --> implementing
  reviewing --> spec_review
  verifying --> done
  verifying --> implementing
  verifying --> spec_review
  done --> draft
  approved --> implementing : quick
  implementing --> verifying : quick
  implementing --> approved : quick
  verifying --> approved : quick
  blocked --> spec_review
  blocked --> cancelled
  cancelled --> [*]
  note left of cancelled : blocked and cancelled: from any active state
  note right of blocked : or back to the state it came from
```

## Step 1.3: stack detection, init and the fixture matrix

- `stack/` (CLI-STACK): `stack.cmd.register` adds `stack detect`;
  `stack.detect.detect` returns the frozen dataclasses of `stack.model`.
  Manifests and lockfiles are read with `stack.files.read_text`
  (`read_bounded`, 1 MB); a parse failure (including too-deep nesting) is a
  `manifest_invalid` warning, never a crash.
- `init.py` (CLI-INIT): `plan_init` then `apply_plan`; templates live in
  `src/specone/templates/`, the one copy of `AGENTS.md` and the common
  knowledge starter files (D0060).
- `init --audit-schedule` (SCHEDULED-AUDIT): `_audit_workflow_file` renders
  `templates/specone-audit.yml.tmpl` (`{{VERSION}}`) as a planned file; an
  existing file is skipped with `audit_workflow_exists` or
  `audit_workflow_outdated` (read from its first line).
  `--no-audit-schedule` sets `[audit] schedule = false` through
  `set_audit_schedule_off`. The workflow runs `specone audit --issue`
  (`audit.issue_text`) and keeps one labelled issue with `gh`.
- `init --pr-check` (FLOW-SHIP-AC03): `_check_workflow_file` renders
  `templates/specone-check.yml.tmpl` through the same `_workflow_file`
  (warnings `pr_check_workflow_exists`, `pr_check_workflow_outdated`);
  `--no-pr-check` sets `[ci] pr_check = false` through `set_pr_check_off`.
  The workflow runs `specone validate --require-tests` on pull requests.
  `_commit_command` builds the printed `git add` line, also the JSON
  `commit` (FLOW-TRIM-AC02).
- `init --tools` (INSTALL-ANY-TOOL): `tools.parse_tools` runs first, so a
  bad name exits 2 before anything is written. `tools.plan_tools` plans one
  `ToolItem` per tool and portable skill; `apply_tools` writes each path
  once (a relative symlink, or `shutil.copytree` when the source is outside
  the project or `os.symlink` fails). The source is `templates/skills/` of
  the specone the launcher runs when it is a submodule (`skills_source`),
  else this package's. `templates/skills/specone-*/` is generated by `make
  skills` (`scripts/dist.py skills`, `render_portable` rewrites only
  `name:`); a test and `make dist` refuse a stale copy. A kept, working
  absolute launcher next to a submodule gives `launcher_not_portable`.
  A tool folder that resolves outside the project, a dangling link and a
  link across Windows drives are `conflict`. Symlinks inside skills are
  never followed (refused when rendering). `render_portable` adds each
  `${CLAUDE_PLUGIN_ROOT}/agents|templates/<f>` the skill names as
  `references/<f>`. `claude` placed with `cursor` or `copilot` gives
  `skills_duplicated` (both also read `.claude/skills/`).
- Skill updates (SKILL-UPGRADE): `templates/skill-releases.json` lists, per
  skill, the `{rel path: sha256}` file maps of that skill at each earlier
  release tag. `make skill-releases` (`scripts/dist.py releases`) writes
  it from the git tags; it is committed, never edited by hand, and `make
  dist` runs `releases --check` to refuse a stale list. A copy equal to
  the current skill is `unchanged`; a copy whose files equal one release
  map exactly (no links, no other files) is `update` and is swapped in
  through hidden sibling folders, the old copy restored on failure (exit
  1); anything else, or a missing or bad list, is `conflict`.
  In the file each hash is written once, in base64, in the `#` list, and a release names
  its place there (`releases_text`, `load_releases`), to keep the dist small.
- Knowledge mode (D0036, CLI-INIT-AC06, CLI-CONTEXT-AC01): `[knowledge]
  mode = "common" | "apps"`. In `apps` mode `init.py` calls
  `modules.scan_modules` and plans one create-only module file per module;
  `--knowledge` on an existing config changes only the `mode` line
  (`set_knowledge_mode`). `context.py` loads an app's
  `modules/*.md` only in `apps` mode and only when a `paths` glob overlaps
  a spec `code`/`tests` glob (`trace.globs_overlap`, segment by segment with
  `Glob`'s rules); invalid `paths` give a `module_paths_invalid` warning.
- E2E fixes (2026-12-01): module names are stable (`existing_modules` reads
  the `paths` of module files already on disk; a clash is `x-group` for a
  route group `(x)`, else the path joined with `-`); a Python folder with
  `.py` files but no `__init__.py` is a module (PEP 420). Init writes
  `.specone/.gitignore` (`*.lock`, `state/`, `*.handoff.md`, `reports/`,
  `backup/`), skips the AGENTS.md section when it is
  already there, warns `launcher_absolute`, `test_command_not_found` and
  `knowledge_mode_invalid` (the mass runner ignores the first two: they
  depend on the machine), and prints the detected facts and next steps.
  The launcher adds `--root <its project>` when the cwd is outside any
  project, honours `SPECONE_CLI` in every mode, and on a missing CLI exits 2
  (`specone.error/1` under `--json`). `testrun` treats exit 126/127 as "did
  not run" (never a matched red) and leaves `.specone/` out of `dirty`.
- PLUGIN-BASE (Step 1.4): `choose_launcher` order is the running CLI inside
  the project, then a specone git submodule (`submodule_cli` reads
  `path = ...` lines of `.gitmodules` with a regex, no `git` call; the path
  must stay inside the project and hold `plugin/cli/bin/specone` and a root
  `specone`), then the plugin, then absolute. The plugin is recognised by
  `/.claude/plugins/` in the path, `CLAUDE_PLUGIN_ROOT` or
  `CLAUDE_CODE_PLUGIN_CACHE_DIR`, or the cache layout
  `cache/<mkt>/specone/<version>/` with a specone manifest (the Bash tool has
  no `CLAUDE_PLUGIN_ROOT`). `bin/specone` and the generated
  `.specone/bin/specone` are sh / Python files: the shell part finds the
  first Python 3.11+ on PATH (`python3.14` down to `python3`, then `python`
  and `py -3`) and re-runs the file with it, else uses a `specone` on PATH
  (a uv or pipx install), else exits 2 with the install message on stderr;
  Python reads that part as a string. The root `specone` uses the same
  search. `bin/specone` writes compiled code for every command only to the
  user cache folder (`sys.pycache_prefix`, FINISH-TOUCHES-AC01), never next
  to the source, so a dist submodule stays clean; a relative or `~` home, or
  a cache folder inside the current folder or the plugin, gives no cache. `scripts/dist.py` (`make dist`, dev
  tooling outside the package and outside `dist`) is type-checked and
  covered with the CLI (`pyproject.toml` lists `../../scripts`).
- `evals/mass/runner.py` (QA-MASS-AC01): runs every CLI command on a copy of
  each fixture in `evals/mass/fixtures/` and compares `stack detect` and
  `init` with `expected.json`; output `specone.mass-run/1`.
- Step 1.7 eval tools (design: `specs/features/qa-mass/design.md`, "Step
  1.7"), all stdlib, sharing `run_specone` and `crash_reasons` of the mass
  runner: `evals/corpus/runner.py` (AC02, read-only corpus run, network
  clones only after approval, `--local` copies without secrets;
  `specone.corpus-run/1`), `evals/mass/fuzz.py` (AC03, seeded spec fuzz;
  `specone.fuzz-run/1`), `evals/mass/bench.py` (AC05, medians on a generated
  200-spec project; `specone.bench-run/1`), `evals/agent/runner.py
  --dry-run` (AC04, cost plan, starts nothing), `evals/ab/runner.py` (AC06,
  dry run unless `--yes`; `specone.ab-run/2`) and `scripts/tool_check.py`
  (per-tool init + hand-written spec + validate, no model;
  `specone.tool-check/1`).

## ADOPT (Step 1.6)

`adopt.py` works in four pure stages and one write stage: find sources
(discovery or path arguments, resolved and checked against the root),
parse (`visible_lines` drops fenced blocks and HTML comments;
`parse_speckit`, `parse_superpowers`; line based, no Markdown library),
assign IDs (`spec_id_for`; `match_items` pairs by fingerprint, anchor,
position), render (`render_mapping`, `render_spec`: sorted keys, no run
timestamp, so a re-run is byte for byte equal) and write (`apply_plan`).
`plan_adopt` does every check before the first write: ownership of each
target (listed in the mapping and equal to `generated_sha256`), the
`specs_dir` clash, `mapping_invalid`, and `check_write_target`, the final
guard that only `.specone/adopted.json` and `<specs_dir>/*/spec.md` are
written. A run that changes something plans again under
`state.locked(.specone/adopted.json)`; a dry run and a no-change run take no
lock. `adopt(project, paths, cwd=..., dry_run=..., day=...)` returns the
`specone.adopt/1` data for the host integrations (HOST-SPECKIT,
HOST-SUPERPOWERS). Adopted ACs reach validate and trace only through the
generated specs; neither module knows about adopt.

## HOST-SUPERPOWERS (Step 1.6)

`plugin/hooks/hooks.json` has one `PostToolUse` handler for `Write|Edit`:
`sh "${CLAUDE_PLUGIN_ROOT}/hooks/superpowers-plan.sh"`. The wrapper uses
shell built-ins only, passes stdin to `cli/bin/specone superpowers hook`
and always exits 0; if the CLI cannot run and the input names
`docs/superpowers/plans/`, it prints one fixed `additionalContext` line
(Python 3.11 missing, or "run `specone adopt`"). In Python,
`superpowers.hook_context` does the rest: `plan_path` (a `.md` file whose
parent folders are exactly `docs/superpowers/plans`, after `..`),
`find_root` (nearest `.specone/config.toml` above the plan, which must be the
plan folder's own project; the hook's `cwd` is not used, so a git worktree
with its own config works), then `adopt.adopt(project, [rel], cwd=root)`
and `context_text`. Every exception becomes one line ("specone could not
adopt ..."), so the hook never blocks and never starts a subprocess.
`newest_plan` orders by the `YYYY-MM-DD-` prefix, then mtime, then name.
The command works without a config in the current folder (`hook` sets
`needs_config=False`).
