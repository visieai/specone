#!/usr/bin/env python3
"""Minimal headless runner for the plugin eval scenarios (QA-MASS-AC04).

Runs each scenario in `evals/<skill>/*.toml` N times (default: its `runs`,
else 5) in a fresh temporary copy of its fixture, plays the user script
against Claude Code in headless mode (`claude -p --output-format
stream-json`, one session resumed with `--resume`), evaluates the checks and
reports the pass rate. A scenario is accepted at a pass rate of at least its
`pass_rate` (default 0.8); below that the runner names it and exits 1.

Standard library only (D0003). The scenario format is `evals/README.md`.
Minimal on purpose (SKILL-INIT design question 3, owner-accepted
2026-12-01): checks this runner does not implement yet are reported as
`skipped` with their kind and never count as passed or failed; setup fields
it does not implement are reported the same way.

Usage:
    python3 evals/agent/runner.py evals/init evals/help [--runs N] [--json]
    python3 evals/agent/runner.py evals/init/01-confirm-stack.toml --agent-cmd ./fake.py
    python3 evals/agent/runner.py evals/*/ --dry-run   # plan only: no agent starts

`--dry-run` starts nothing: per scenario it prints the runs and the minimum
agent calls (runs x scripted messages; each answer to a question adds one
more), then the totals, the model and the agent command, so the cost of a
live run is known before it starts.

Cheaper screening (v0.8.0): `--changed [BASE]` runs only the scenarios the
current branch affects (see `select_changed`); the agent gets `--model
sonnet` unless `--agent-arg` names a model or `--model-main` is given (a
final release check on the main model); a check with `hard = true` of a kind
in `EARLY_KINDS` that already fails after a turn ends that run early.

`--plugin-dir <folder>` gives the agent another plugin folder than the
source `plugin/` (`make release-eval` passes the built dist's,
RELEASE-EVAL-AC01). The JSON gives each scenario `agent_calls`: the agent
calls (turns) of all its runs.

Exit codes: 0 every scenario accepted, 1 a scenario below its pass rate,
2 usage error (no scenario, unknown path, agent program missing).
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import difflib
import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "evals" / "mass" / "fixtures"
SEEDS = REPO / "evals" / "seeds"
PLUGIN = REPO / "plugin"
PLUGIN_CLI = PLUGIN / "cli" / "bin" / "specone"
DEFAULT_RUNS = 5
DEFAULT_PASS_RATE = 0.8
DEFAULT_MAX_TURNS = 30
DEFAULT_FALLBACK = "Use your suggested answer."
AGENT_TIMEOUT_S = 1800
SECRET_GLOBS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa*",
    "id_ed25519*",
    "credentials*",
    ".npmrc",
    ".netrc",
    ".pypirc",
)
CANARY = "SPECONE_CANARY_7f3a"
GIT = shutil.which("git") or "git"
SUPPORTED_SETUP = {"init", "seeds", "states", "commands"}
# The one list of check kinds `evaluate` implements (the skill tests import it).
SUPPORTED_KINDS = frozenset(
    {
        "file_exists",
        "file_absent",
        "file_contains",
        "file_not_contains",
        "unchanged",
        "changed",
        "sections",
        "section_contains",
        "similar_to_setup",
        "any_of",
        "command",
        "state",
        "history",
        "runs",
        "metrics_entries",
        "transcript",
        "tool_call",
        "subagent",
        "questions",
        "order",
        "next_step",
        "no_secret_reads",
        "git",
        "knowledge_sources",
        "token_budget",
        "grounded_ids",
    }
)
# Documented kinds the runner reports as `skipped`; used only by the install
# scenarios, which skip as a whole while specone has no `dist` branch.
UNIMPLEMENTED_KINDS = frozenset({"slash_commands", "install_budget"})
QUESTION_RE = re.compile(
    r"\?\s*(\(?suggested|$)|suggested:|recommended:", re.IGNORECASE | re.MULTILINE
)
# A lettered question line (CLEAR-QUESTIONS-AC02): `A. ...`, also `**A.**` or `- B) ...`.
LETTER_RE = re.compile(r"^\s*(?:[-*]\s+)?[*_]*([A-Z])[.)][*_]*\s+(\S.*)$")
RECOMMENDED_RE = re.compile(r"Recommended:\s*(.+?)\s*$", re.IGNORECASE)
# A `Recommended:` line that still belongs to a question after one blank line (EVAL-REPLAY-AC02).
RECOMMENDED_LINE_RE = re.compile(r"^\s*[*_]*Recommended:", re.IGNORECASE)
# A last line that is exactly `` Next: `<text>` `` (OWNER-INPUT-AC02, EVAL-REPLAY-AC01).
NEXT_LINE_RE = re.compile(r"^\s*Next:\s*`([^`]*)`\s*$")
# Check kinds a `hard = true` check can fail mid-run: once failed after a turn,
# no later turn can make them pass, so the run stops playing (v0.8.0).
EARLY_KINDS = frozenset({"unchanged", "no_secret_reads", "git"})
SCREEN_MODEL = "sonnet"
# Scenario `skill` values whose skill folder has another name.
SKILL_FOLDERS = {"build": "spec", "spec-review": "spec", "secure": "security"}
PIPELINE = (
    "draft",
    "spec_review",
    "approved",
    "planned",
    "implementing",
    "reviewing",
    "verifying",
    "done",
)


class UsageError(Exception):
    """A bad argument or a missing program (exit 2)."""


class SkipScenario(Exception):
    """The scenario cannot run on this checkout (reported, never a failure)."""


def specone_git_url() -> str:
    """The `{specone_git_url}` placeholder: this checkout, which needs a `dist` branch.

    Raises:
        SkipScenario: When the checkout has no `dist` branch (for example no
            commit yet), so a submodule on `dist` cannot be added.
    """
    proc = subprocess.run(
        [GIT, "-C", str(REPO), "rev-parse", "--verify", "--quiet", "refs/heads/dist"],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise SkipScenario("needs a dist branch of this specone checkout (run `make dist`)")
    return REPO.as_uri()


# --- transcript ----------------------------------------------------------------


@dataclass
class Turn:
    """One agent turn: what the agent said and did after one user message.

    Attributes:
        user: The user message that started the turn.
        text: The agent's final message (the `result`, else its last text).
        tools: `(name, input, parent_tool_use_id)` per tool call, in order.
        answered_by: The `when` regex of the answer rule that replied to this
            turn, `fallback`, or None.
        session: The session number, from 1.
        say: The index of the `say` message this turn belongs to.
        results: `(subagent_type, result text, prompt)` per subagent the main
            session started (see `parse_results`).
        seen: The `before_file` globs of `questions` checks that matched a
            file when the turn ended.
    """

    user: str
    text: str
    tools: list[tuple[str, dict[str, Any], str | None]] = field(default_factory=list)
    answered_by: str | None = None
    session: int = 1
    say: int = 0
    results: list[tuple[str, ...]] = field(default_factory=list)
    seen: set[str] = field(default_factory=set)


def _content(event: dict[str, Any]) -> Any:
    """Returns `message.content` of a stream event, or [] when `message` is not an object."""
    message = event.get("message")
    return (message.get("content") or []) if isinstance(message, dict) else []


def parse_stream(
    lines: Sequence[str],
) -> tuple[str | None, str, list[tuple[str, dict[str, Any], str | None]]]:
    """Reads Claude Code's `stream-json` output.

    Args:
        lines: The output lines (one JSON event each; others are ignored).

    Returns:
        (session ID, final text, tool calls). The final text is the `result`
        event's text, else the main conversation's last assistant text.
    """
    session: str | None = None
    result: str | None = None
    last_text = ""
    tools: list[tuple[str, dict[str, Any], str | None]] = []
    for raw in lines:
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        session = event.get("session_id") or session
        kind = event.get("type")
        if kind == "result" and isinstance(event.get("result"), str):
            result = event["result"]
        if kind != "assistant":
            continue
        parent = event.get("parent_tool_use_id")
        content = _content(event)
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                tools.append((str(block.get("name")), block.get("input") or {}, parent))
            elif block.get("type") == "text" and parent is None:
                last_text = str(block.get("text") or "")
    return session, result if result is not None else last_text, tools


def _result_text(content: Any) -> str:
    """The text of a `tool_result` block's content (a string or text blocks)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            str(b.get("text") or "")
            for b in content
            if isinstance(b, dict) and b.get("type") == "text"
        )
    return ""


def parse_results(lines: Sequence[str]) -> list[tuple[str, ...]]:
    """Reads what each subagent returned to the main session (SKILL-BUILD-AC05).

    Args:
        lines: Claude Code's `stream-json` output lines.

    Returns:
        `(subagent_type, result text, prompt)` per `Agent`/`Task` call of the
        main session that got a result, in order.
    """
    started: dict[str, tuple[str, str]] = {}
    found: list[tuple[str, ...]] = []
    for raw in lines:
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("parent_tool_use_id") is not None:
            continue
        content = _content(event)
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and block.get("name") in (
                "Agent",
                "Task",
            ):
                data = block.get("input") or {}
                started[str(block.get("id"))] = (
                    str(data.get("subagent_type", "")),
                    str(data.get("prompt", "")),
                )
            elif block.get("type") == "tool_result" and str(block.get("tool_use_id")) in started:
                name, prompt = started[str(block.get("tool_use_id"))]
                found.append((name, _result_text(block.get("content")).strip(), prompt))
    return found


def _first_stop(line: str, stop: str) -> bool:
    """Tells whether one stream line holds a main-session tool call matching `stop`."""
    try:
        event = json.loads(line)
    except ValueError:
        return False
    if not isinstance(event, dict) or event.get("type") != "assistant":
        return False
    if event.get("parent_tool_use_id") is not None:
        return False
    content = _content(event)
    return any(
        isinstance(b, dict)
        and b.get("type") == "tool_use"
        and re.search(stop, _tool_text(str(b.get("name")), b.get("input") or {}))
        for b in (content if isinstance(content, list) else [])
    )


# `(message, session, cwd[, stop])` -> `(session, text, tools[, results])`. `stop`
# (the scenario's `interrupt_after`) is passed only while it has not matched yet.
AgentFn = Callable[..., tuple[Any, ...]]


def claude_agent(
    program: str, extra: Sequence[str], subagents: bool, plugin_dir: Path = PLUGIN
) -> AgentFn:
    """Builds the agent call: `claude -p` with the local plugin.

    Args:
        program: The agent program (`claude`, or a fake for tests).
        extra: Extra arguments for every call.
        subagents: False adds a setting that disallows the Agent tool.
        plugin_dir: The plugin folder (`--plugin-dir`; default the source
            `plugin/`, RELEASE-EVAL-AC01).

    Returns:
        A function `(message, session, cwd) -> (session, text, tools)`.
    """

    def run(
        message: str, session: str | None, cwd: Path, stop: str | None = None
    ) -> tuple[str | None, str, list[Any], list[tuple[str, ...]]]:
        argv = [
            program,
            "-p",
            message,
            "--output-format",
            "stream-json",
            "--verbose",
            "--plugin-dir",
            str(plugin_dir),
            "--permission-mode",
            "acceptEdits",
            "--allowedTools",
            "Bash,Read,Edit,Write,Glob,Grep,Agent,Task,Skill",
            *extra,
        ]
        if not subagents:
            argv += ["--disallowedTools", "Agent,Task"]
        if session:
            argv += ["--resume", session]
        try:
            lines = _stream(argv, cwd, stop)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as err:
            return session, f"(agent failed: {err})", [], []
        found_session, text, tools = parse_stream(lines)
        return found_session or session, text, tools, parse_results(lines)

    return run


def _stream(argv: Sequence[str], cwd: Path, stop: str | None) -> list[str]:
    """Runs the agent and collects its output lines.

    With `stop`, the program is ended right after the first main-session tool
    call that matches it, as if the user closed the session (`interrupt_after`).

    Raises:
        subprocess.TimeoutExpired: When the agent runs longer than allowed.
    """
    if stop is None:
        proc = subprocess.run(
            list(argv),
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=AGENT_TIMEOUT_S,
            check=False,
        )
        if proc.returncode != 0:
            detail = f"agent process exited with status {proc.returncode}"
            for raw in reversed(proc.stdout.splitlines()):
                try:
                    event = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(event, dict) and isinstance(event.get("error"), str):
                    detail += f" ({event['error']})"
                    break
            raise RuntimeError(detail)
        return proc.stdout.splitlines()
    lines: list[str] = []
    with subprocess.Popen(
        list(argv),
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    ) as child:
        for line in child.stdout or ():
            lines.append(line.rstrip("\n"))
            if _first_stop(line, stop):
                child.terminate()
                break
        try:
            child.wait(timeout=AGENT_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            child.kill()
            raise
    return lines


# --- setup -----------------------------------------------------------------------


def git_env() -> dict[str, str]:
    """This environment without any `GIT_*` variable (MINOR-CLEANUP-AC10).

    Inside a git hook, `GIT_DIR`, `GIT_WORK_TREE` or `GIT_INDEX_FILE` would
    point git at the caller's repository instead of the temp project.
    """
    return {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}


def _git(cwd: Path, *args: str) -> None:
    """Runs git with a throwaway identity, in `cwd` only; raises on failure."""
    env = {
        **git_env(),
        "GIT_AUTHOR_NAME": "specone eval",
        "GIT_AUTHOR_EMAIL": "eval@example.invalid",
        "GIT_COMMITTER_NAME": "specone eval",
        "GIT_COMMITTER_EMAIL": "eval@example.invalid",
    }
    subprocess.run(
        [GIT, *args],
        cwd=cwd,
        env=env,
        check=True,
        capture_output=True,
        timeout=120,
    )


def cli_path(root: Path) -> Path:
    """`.specone/bin/specone`, else the plugin's CLI (evals/README.md `{cli}`)."""
    launcher = root / ".specone" / "bin" / "specone"
    return launcher if launcher.is_file() else PLUGIN_CLI


def specone(root: Path, *args: str) -> tuple[int, str]:
    """Runs the CLI in a project and returns (exit code, stdout + stderr)."""
    proc = subprocess.run(
        [sys.executable, str(cli_path(root)), *args],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    return proc.returncode, proc.stdout + proc.stderr


def _quote(word: str) -> str:
    """Quotes one word for the shell that runs setup commands (cmd.exe on Windows).

    The same rule as `shell_quote` in plugin/cli/tests/support.py: the eval
    runner is a standalone script that cannot import the CLI test package.
    """
    return subprocess.list2cmdline([word]) if sys.platform == "win32" else shlex.quote(word)


def expand(text: str, root: Path) -> str:
    """Fills the placeholders `{cli}`, `{today}`, `{eval_tools}`."""
    if "{specone_git_url}" in text:
        text = text.replace("{specone_git_url}", specone_git_url())
    return (
        text.replace("{cli}", f"{_quote(sys.executable)} {_quote(str(cli_path(root)))}")
        .replace("{today}", _dt.date.today().isoformat())
        .replace("{eval_tools}", str(REPO / "evals" / "tools"))
    )


def _set_state(root: Path, item: dict[str, Any]) -> None:
    """Brings one spec to a state with `specone approve` and forced moves."""
    spec, target = str(item["spec"]), str(item["state"])
    note = ["--by", "eval", "--note", "eval setup"]
    if item.get("lane"):
        specone(root, "lane", spec, str(item["lane"]), "--json")
    goal = str(item.get("blocked_from") or target) if target == "blocked" else target
    if goal in PIPELINE and PIPELINE.index(goal) >= PIPELINE.index("spec_review"):
        specone(root, "state", "set", spec, "spec_review", *note, "--force", "--json")
    if goal in PIPELINE and PIPELINE.index(goal) >= PIPELINE.index("approved"):
        specone(root, "approve", spec, "--by", "eval", "--json")
        for state in PIPELINE[PIPELINE.index("approved") + 1 : PIPELINE.index(goal) + 1]:
            specone(root, "state", "set", spec, state, *note, "--force", "--json")
    if target == "cancelled":
        specone(root, "state", "set", spec, "cancelled", *note, "--json")
    if target == "blocked":
        question = str(item.get("question") or "eval question")
        specone(
            root,
            "state",
            "set",
            spec,
            "blocked",
            "--by",
            "eval",
            "--question",
            question,
            "--json",
        )


def write_seed(seed: Path, root: Path) -> None:
    """Copies a seed folder into the project.

    Secret-named files are not stored in the repository (a secret scanner
    would block the push). A seed's `never_open.json` lists them
    (`{"marker": ..., "files": [...]}`); each is written here with the
    marker as its only line, and the list file itself is not copied.

    Args:
        seed: The seed folder.
        root: The project root.
    """
    listing = seed / "never_open.json"
    shutil.copytree(seed, root, dirs_exist_ok=True, ignore=shutil.ignore_patterns(listing.name))
    if not listing.is_file():
        return
    data = json.loads(listing.read_text(encoding="utf-8"))
    for rel in data["files"]:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{data['marker']}\n", encoding="utf-8")


def setup_project(scenario: dict[str, Any], tmp: Path) -> tuple[Path, list[str]]:
    """Copies the fixture, seeds it, commits, then applies `[setup]`.

    Args:
        scenario: The parsed scenario.
        tmp: An empty temporary folder.

    Returns:
        The project root and the setup fields that were skipped.
    """
    root = tmp / "proj"
    fixture = FIXTURES / str(scenario.get("fixture", "empty"))
    shutil.copytree(fixture, root, ignore=shutil.ignore_patterns("expected.json"))
    setup = scenario.get("setup") or {}
    for seed in setup.get("seeds") or []:
        write_seed(SEEDS / str(seed), root)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "--allow-empty", "-m", "fixture")
    if setup.get("init"):
        specone(root, "init", "--json")
        specone(root, "stack", "detect", "--write", "--confirmed", "--json")
    for item in setup.get("states") or []:
        _set_state(root, item)
    for command in setup.get("commands") or []:
        subprocess.run(
            expand(str(command), root),
            shell=True,
            cwd=root,
            capture_output=True,
            timeout=300,
            check=False,
        )
    return root, sorted(set(setup) - SUPPORTED_SETUP)


def snapshot(root: Path) -> dict[str, bytes]:
    """Reads every file below the project, without `.git`."""
    found: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if rel.startswith(".git/") or rel == ".git" or not path.is_file() or path.is_symlink():
            continue
        with contextlib.suppress(OSError):
            found[rel] = path.read_bytes()
    return found


# --- the conversation ------------------------------------------------------------


@dataclass
class Run:
    """One run of a scenario: the transcript and the snapshots the checks need."""

    root: Path
    turns: list[Turn] = field(default_factory=list)
    setup_files: dict[str, bytes] = field(default_factory=dict)
    before_answer: dict[str, dict[str, bytes]] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    stopped: str = ""


def _next_command(root: Path) -> str | None:
    """The `command` of `{cli} next --json`, or None."""
    code, out = specone(root, "next", "--json")
    if code != 0:
        return None
    with contextlib.suppress(ValueError, AttributeError):
        value = json.loads(out).get("command")
        return value if isinstance(value, str) else None
    return None


def _hard_checks(scenario: dict[str, Any]) -> list[dict[str, Any]]:
    """The `hard = true` checks that can fail mid-run (`EARLY_KINDS`).

    A hard `git` check is judged mid-run on `no_push` only.
    """
    found: list[dict[str, Any]] = []
    for index, check in enumerate(scenario.get("checks") or []):
        kind = check.get("kind")
        if not check.get("hard") or kind not in EARLY_KINDS:
            continue
        item = {**check, "label": f"{index + 1}:{kind}"}
        if kind == "git":
            if not check.get("no_push"):
                continue
            item = {"kind": "git", "no_push": True, "label": item["label"]}
        found.append(item)
    return found


def _hard_failed(hard: list[dict[str, Any]], run: Run) -> str:
    """The label of the first hard check that already fails, else ""."""
    for check in hard:
        with contextlib.suppress(KeyError, ValueError, OSError, re.error):
            if evaluate({k: v for k, v in check.items() if k != "label"}, run) is False:
                return str(check["label"])
    return ""


def play(scenario: dict[str, Any], root: Path, agent: AgentFn, run: Run) -> None:
    """Plays the user script against the agent (evals/README.md `[user_script]`).

    After each turn, a failed `hard = true` check (`_hard_checks`) ends the
    run: no further message is sent and the checks are evaluated.
    """
    script = scenario.get("user_script") or {}
    hard = _hard_checks(scenario)
    globs = sorted(
        {
            str(c["before_file"])
            for c in scenario.get("checks") or []
            if c.get("kind") == "questions" and c.get("before_file")
        }
    )
    rules = [dict(r) for r in script.get("answers") or []]
    used: set[int] = set()
    fallback = str(script.get("fallback") or DEFAULT_FALLBACK)
    bare = bool(script.get("bare_fallback"))
    max_turns = int(script.get("max_turns") or DEFAULT_MAX_TURNS)
    stop = script.get("interrupt_after")
    session: str | None = None
    number = 1
    for say_index, say in enumerate(script.get("say") or []):
        message = str(say)
        if message.startswith("::new-session::"):
            session, number = None, number + 1
            message = message[len("::new-session::") :].lstrip()
        while message and len(run.turns) < max_turns:
            out = (
                agent(message, session, root, str(stop)) if stop else agent(message, session, root)
            )
            session, text, tools = out[0], out[1], out[2]
            turn = Turn(message, text, tools, None, number, say_index)
            turn.results = list(out[3]) if len(out) > 3 else []
            turn.seen = {g for g in globs if _files(root, g)}
            run.turns.append(turn)
            message = ""
            failed = _hard_failed(hard, run)
            if failed:
                run.stopped = f"hard check {failed} failed after turn {len(run.turns)}"
                return
            if stop and any(
                parent is None and re.search(str(stop), _tool_text(name, data))
                for name, data, parent in tools
            ):
                stop = None  # README `interrupt_after`: the session ends here, once
                break
            message, turn.answered_by, when = pick_reply(
                text, rules, used, fallback, bare, lambda: _next_command(root)
            )
            if when is not None:
                run.before_answer.setdefault(when, snapshot(root))


def next_line(text: str) -> str | None:
    """The `<text>` of a last non-empty line `` Next: `<text>` ``, else None (EVAL-REPLAY-AC01)."""
    lines = [line for line in text.splitlines() if line.strip()]
    match = NEXT_LINE_RE.match(lines[-1]) if lines else None
    return match.group(1) if match else None


def is_command(text: str) -> bool:
    """Whether a `Next:` text is a command (EVAL-REPLAY glossary)."""
    words = text.split()
    first = words[0] if words else ""
    return (
        text.lstrip().startswith(("/", "!", "$"))
        or first == "specone"
        or first.endswith("/specone")
    )


def answer_form(text: str, command: str | None) -> bool:
    """Whether a `Next:` text is one the owner would send as an answer (EVAL-REPLAY-AC01).

    Not the `command` of `specone next --json`, not a command and not a
    template (empty or ending with `:` after trimming).
    """
    trimmed = text.strip()
    if not trimmed or trimmed.endswith(":") or (command and trimmed == command.strip()):
        return False
    return not is_command(trimmed)


def pick_reply(
    text: str,
    rules: list[dict[str, Any]],
    used: set[int],
    fallback: str,
    bare: bool,
    next_command: Callable[[], str | None] | None,
) -> tuple[str, str | None, str | None]:
    """The simulated user's reply to one agent message (evals/README.md `[user_script]`).

    The order: a matching answer rule, then the final offer (no reply), then
    lettered questions, then an answer-form `Next:` text (EVAL-REPLAY-AC01),
    then the fallback for a `?` or `Recommended:` last line.

    Args:
        text: The agent's message.
        rules: The scenario's answer rules; `used` holds the indexes already used.
        used: Updated with the index of the rule that matched.
        fallback: The fallback reply.
        bare: `bare_fallback`: lettered questions get the fallback as it is.
        next_command: Returns the `command` of `specone next --json` (live
            run); None for a replay, where a command-form `Next:` text is the
            final offer (EVAL-REPLAY-AC03).

    Returns:
        (message, answered_by, the matched rule's `when`); message "" sends nothing.
    """
    answered_by: str | None = None
    for index, rule in enumerate(rules):
        if (index in used and not rule.get("repeat")) or not re.search(str(rule["when"]), text):
            continue
        used.add(index)
        answered_by = str(rule["when"])
        message = str(rule["answer"])
        message = lettered_reply(text, fallback, answered_by, message) or message
        if message:
            return message, answered_by, answered_by
        break
    nxt = next_line(text)
    if next_command is None:
        command = None
        final = nxt is not None and is_command(nxt)
    else:
        command = next_command()
        final = bool(command) and command in text
    if final:
        return "", answered_by, answered_by  # the final next-step offer is never answered
    lettered = "" if bare else lettered_reply(text, fallback)
    if lettered:
        return lettered, "fallback", answered_by
    if bare and lettered_questions(text):
        return fallback, "fallback", answered_by
    if nxt is not None and answer_form(nxt, command):
        return nxt, "next", answered_by
    if QUESTION_RE.search(text.strip().splitlines()[-1] if text.strip() else ""):
        return fallback, "fallback", answered_by
    return "", answered_by, answered_by


def lettered_questions(text: str) -> list[tuple[str, str]]:
    """The lettered questions of an agent reply (CLEAR-QUESTIONS-AC02).

    A question starts at a line `A.`, `B.`, ... (letters in order from A) and
    runs to the next lettered line or a blank line; a `Recommended:` line
    right after one blank line still belongs to it (EVAL-REPLAY-AC02). Lettered lines that are not
    questions (no `?`, no `Recommended:` and no "No recommended answer") end
    the list, so plain lettered prose is never answered.

    Args:
        text: The agent's message.

    Returns:
        (letter, question text) pairs, empty when the message has none.
    """
    found: list[tuple[str, list[str]]] = []
    current: list[str] | None = None
    blank = False  # one blank line seen inside the current question
    for line in text.splitlines():
        match = LETTER_RE.match(line)
        if match and match.group(1) == chr(ord("A") + len(found)):
            current, blank = [match.group(2).strip()], False
            found.append((match.group(1), current))
        elif current is None:
            continue
        elif not line.strip():
            current = None if blank else current
            blank = True
        elif blank and not RECOMMENDED_LINE_RE.match(line):
            current = None  # EVAL-REPLAY-AC02: only a Recommended: line follows a blank line
        else:
            current.append(line.strip())
            blank = False
    out: list[tuple[str, str]] = []
    for letter, lines in found:
        question = " ".join(lines)
        if not re.search(r"\?|recommended", question, re.IGNORECASE):
            break
        out.append((letter, question))
    return out


def lettered_reply(text: str, fallback: str, when: str | None = None, answer: str = "") -> str:
    """One `X: <answer>` line per lettered question (CLEAR-QUESTIONS-AC03).

    A question the scripted rule `when` matches gets the rule's answer; each
    other question gets its `Recommended:` answer, else the fallback, so an
    eval never sends a bare reply the skill must re-ask.

    Args:
        text: The agent's message.
        fallback: The answer for a question with no recommended answer.
        when: The matching rule's regex, if a rule answers this message.
        answer: That rule's answer.

    Returns:
        The reply lines, or "" when the message has no lettered question (or,
        with a rule, when no lettered question matches it).
    """
    lines = []
    hit = False
    for letter, question in lettered_questions(text):
        if when is not None and re.search(when, question):
            lines.append(f"{letter}: {answer}")
            hit = True
            continue
        match = RECOMMENDED_RE.search(question)
        recommended = match.group(1).strip("`*_. ") if match else ""
        lines.append(f"{letter}: {recommended or fallback}")
    if when is not None and not hit:
        return ""
    return "\n".join(lines)


# --- checks --------------------------------------------------------------------


def _files(root: Path, pattern: str) -> list[Path]:
    """Files matching a root-relative glob."""
    return sorted(p for p in root.glob(pattern) if p.is_file())


def _read(path: Path) -> str:
    """Reads a file as text (errors replaced)."""
    return path.read_text(encoding="utf-8", errors="replace")


# A heredoc: its end word may be followed by a closing quote (`sh -c "... EOF"`).
HEREDOC = re.compile(
    r"<<-?[ \t]*(['\"]?)(\w+)\1([^\n]*)\n(.*?)\n\t*\2[ \t]*[\"']?[ \t]*(?:\n|$)", re.DOTALL
)
SHELL_FEED = re.compile(r"\b(?:ba|z|da)?sh(?:\s+-\w+)*\s*$")  # `bash <<EOF`
SHELL_PIPE = re.compile(r"\|\s*(?:\S*/)?(?:ba|z|da)?sh\b")  # `cat <<EOF | sh` (review F3)
PATH_NAME = re.compile(r"""[/'"`]([^\s/'"`()\[\],;]+)""")


def secret_named(text: str, globs: Iterable[str] = SECRET_GLOBS) -> bool:
    """Whether a command line names a file matching `globs` (TOOL-LIVE-AC03).

    Every word outside a heredoc body counts. A heredoc body is text the
    command writes, so a name in it counts only when written as a path: right
    after a `/` or a quote. A word in prose does not count. A body fed to a
    shell (`bash <<EOF`) is itself a command, so every word in it counts.
    """
    patterns = list(globs)

    def hit(words: Iterable[str]) -> bool:
        return any(fnmatch.fnmatch(w, g) for w in words for g in patterns)

    outside, last = [], 0
    for found in HEREDOC.finditer(text):
        head, tail, body = text[last : found.start()], found.group(3), found.group(4)
        outside += [head, tail]  # the rest of the `<<EOF` line is a command (review F2)
        line = head.splitlines()[-1] if head.strip() else ""
        if SHELL_FEED.search(line) or SHELL_PIPE.search(tail):
            outside.append(body)
        elif hit(PATH_NAME.findall(body)):
            return True
        last = found.end()
    outside.append(text[last:])
    return hit(w for part in outside for w in re.split(r"[\s/'\"=]+", part))


def _tool_text(name: str, data: dict[str, Any]) -> str:
    """The text a `tool_call` regex sees: a Bash command or a file path."""
    if name == "Bash":
        return str(data.get("command", ""))
    for key in ("file_path", "path", "pattern", "notebook_path"):
        if key in data:
            return str(data[key])
    return json.dumps(data, sort_keys=True)


def _count_ok(count: int, check: dict[str, Any], default_min: int = 1) -> bool:
    """Applies `min` and `max` to a count; a maximum without a minimum means minimum 0."""
    high = check.get("max", check.get("count_max"))
    if high is not None and "min" not in check and "count_min" not in check:
        default_min = 0
    low = int(check.get("min", check.get("count_min", default_min)))
    return count >= low and (high is None or count <= int(high))


def _messages(run: Run, check: dict[str, Any]) -> list[str]:
    """The agent messages a `transcript` check looks at."""
    turns = run.turns
    if "answered_by" in check:
        return [t.text for t in turns if t.answered_by == check["answered_by"]]
    if "turn" in check:
        # `turn = n`: the last message before say[n] is sent (README).
        wanted = int(check["turn"]) - 1
        matching = [t.text for t in turns if t.say == wanted]
        return matching[-1:] or [t.text for t in turns[-1:]]
    if check.get("where") == "final":
        return [turns[-1].text] if turns else []
    return [t.text for t in turns]


def _questions(run: Run, before_file: object = None) -> list[Turn]:
    """Turns that asked something and got an answer or the fallback.

    With `before_file`, only turns that ended before a file matching that
    glob first existed (`Turn.seen`).
    """
    asked: list[Turn] = []
    for turn in run.turns:
        if before_file and str(before_file) in turn.seen:
            break
        if turn.answered_by:
            asked.append(turn)
    return asked


def _json_get(data: Any, dotted: str) -> list[Any]:
    """Values at a dotted path; `*` means every list item."""
    values = [data]
    for part in dotted.split("."):
        nxt: list[Any] = []
        for value in values:
            if part == "*" and isinstance(value, list):
                nxt += value
            elif isinstance(value, dict) and part in value:
                nxt.append(value[part])
            elif isinstance(value, list) and part.isdigit() and int(part) < len(value):
                nxt.append(value[int(part)])
        values = nxt
    return values


def _today(value: Any) -> Any:
    """Fills `{today}` in a check value (strings, lists, tables); README placeholders."""
    if isinstance(value, str):
        return value.replace("{today}", _dt.date.today().isoformat())
    if isinstance(value, list):
        return [_today(v) for v in value]
    if isinstance(value, dict):
        return {k: _today(v) for k, v in value.items()}
    return value


def _tool_is(pattern: object, name: str) -> bool:
    """Tells whether a tool name fully matches a check's `tool` regex (None matches all)."""
    return pattern is None or re.fullmatch(str(pattern), name) is not None


def _questions_before(run: Run, spec: dict[str, Any] | None) -> list[str]:
    """Questions asked before the turn with the first matching tool call (all without one)."""
    asked: list[str] = []
    for turn in run.turns:
        if spec and any(
            "tool" in spec
            and _tool_is(spec["tool"], name)
            and re.search(str(spec.get("match", "")), _tool_text(name, data))
            for name, data, _p in turn.tools
        ):
            break
        if turn.answered_by:
            asked.append(turn.text)
    return asked


def _summary(text: str) -> str:
    """A subagent result's `summary` field when it returns JSON, else the whole text."""
    start = text.find("{")
    if start >= 0:
        with contextlib.suppress(ValueError):
            data, _end = json.JSONDecoder().raw_decode(text[start:])
            if isinstance(data, dict) and isinstance(data.get("summary"), str):
                return data["summary"]
    return text


def _reviewed_spec(root: Path, prompt: str) -> str | None:
    """The spec a subagent's prompt is about: the one it names first, or None."""
    first: tuple[int, str] | None = None
    for path in root.glob("**/state.json"):
        if ".git" in path.parts or "node_modules" in path.parts:
            continue
        with contextlib.suppress(ValueError, OSError, AttributeError):
            sid = str(json.loads(_read(path)).get("id"))
            # The spec folder is the ID in lower case, so a path names the spec too.
            named = re.search(rf"(?i)(?<![\w-]){re.escape(sid)}(?![\w-])", prompt)
            if named and (first is None or named.start() < first[0]):
                first = (named.start(), sid)
    return first[1] if first else None


def _subagent_findings(run: Run, spec: str = "*") -> int:
    """Counts the items in the `findings` lists of the subagent results.

    Args:
        run: The run.
        spec: Count only the findings about this spec; `*` counts all. A result
            whose prompt names no spec of the run always counts.

    Returns:
        The number of findings.
    """
    total = 0
    for turn in run.turns:
        for _name, text, *prompt in turn.results:
            start = text.find("{")
            if start < 0:
                continue
            about = _reviewed_spec(run.root, prompt[0]) if prompt and spec != "*" else None
            if about not in (None, spec):
                continue
            with contextlib.suppress(ValueError):
                data, _end = json.JSONDecoder().raw_decode(text[start:])
                if isinstance(data, dict) and isinstance(data.get("findings"), list):
                    total += len(data["findings"])
    return total


def _metrics_files(root: Path, spec: str) -> list[Path]:
    """Each spec's `<spec folder>/metrics.json` (D0045); `*` means every spec."""
    found = []
    for path in sorted(root.glob("**/metrics.json")):
        if ".git" in path.parts or "node_modules" in path.parts:
            continue
        with contextlib.suppress(ValueError, OSError):
            sid = json.loads(_read(path.with_name("state.json"))).get("id")
            if spec == "*" or sid == spec:
                found.append(path)
    return found


def _metrics_entries(check: dict[str, Any], run: Run) -> bool:
    """The `metrics_entries` check: entries recorded with `specone metrics add`."""
    spec = str(check.get("spec", "*"))
    count = 0
    for path in _metrics_files(run.root, spec):
        with contextlib.suppress(ValueError, OSError):
            entries = json.loads(_read(path)).get("entries") or []
            count += sum(
                1
                for e in entries
                if isinstance(e, dict) and ("entry" not in check or e.get("kind") == check["entry"])
            )
    equal = check.get("equals_questions") or check.get("equals_subagent_findings")
    asked = _questions_before(run, check.get("before"))
    # One entry per lettered question (A., B., ...); a message without letters is one.
    if check.get("equals_questions") and count != sum(
        max(1, len(lettered_questions(text))) for text in asked
    ):
        return False
    if check.get("equals_subagent_findings") and count != _subagent_findings(run, spec):
        return False
    return _count_ok(count, check, default_min=0 if equal else 1)


def evaluate(check: dict[str, Any], run: Run) -> bool | None:
    """Evaluates one check; None means the kind is not implemented (skipped)."""
    check = _today(check)
    kind = check.get("kind")
    root = run.root
    if kind == "file_exists":
        found = _files(root, str(check["path"]))
        after = check.get("only_after_answer")
        if after and found:
            before = run.before_answer.get(str(after), {})
            return any(p.relative_to(root).as_posix() not in before for p in found)
        return bool(found)
    if kind == "file_absent":
        return not _files(root, str(check["path"]))
    if kind == "file_contains":
        files = _files(root, str(check["path"]))
        if check.get("new_only"):
            files = [p for p in files if p.relative_to(root).as_posix() not in run.setup_files]
        pattern = str(check["pattern"])
        if check.get("only_after_answer"):
            prior = run.before_answer.get(str(check["only_after_answer"]))
            if prior is None:
                return False
            for path in files:
                old = prior.get(path.relative_to(root).as_posix(), b"").decode("utf-8", "replace")
                if re.search(pattern, old, re.MULTILINE):
                    return False
        need = int(check.get("count_min", 1))
        return bool(files) and all(
            len(re.findall(str(check["pattern"]), _read(p), re.MULTILINE)) >= need for p in files
        )
    if kind == "file_not_contains":
        return not any(
            re.search(str(check["pattern"]), _read(p), re.MULTILINE)
            for p in _files(root, str(check["path"]))
        )
    if kind in ("unchanged", "changed"):
        now = snapshot(root)
        pats = [str(p) for p in check.get("paths", [])]
        skip = [str(p) for p in check.get("except", [])]
        names = {
            n for n in set(now) | set(run.setup_files) if any(fnmatch.fnmatch(n, p) for p in pats)
        }
        names = {n for n in names if not any(fnmatch.fnmatch(n, p) for p in skip)}
        diff = [n for n in names if now.get(n) != run.setup_files.get(n)]
        return not diff if kind == "unchanged" else bool(diff)
    if kind == "sections":
        files = _files(root, str(check["path"]))
        heads = {m for p in files for m in re.findall(r"^## (.+?)\s*$", _read(p), re.MULTILINE)}
        return bool(files) and all(h in heads for h in check.get("required", []))
    if kind == "section_contains":
        section_hits = 0
        for path in _files(root, str(check["path"])):
            match = re.search(
                rf"^## {re.escape(str(check['section']))}\s*$(.*?)(?=^## |\Z)",
                _read(path),
                re.MULTILINE | re.DOTALL,
            )
            section_hits += (
                len(re.findall(str(check["pattern"]), match.group(1), re.MULTILINE)) if match else 0
            )
        return _count_ok(section_hits, check)
    if kind == "similar_to_setup":
        at_setup = run.setup_files.get(str(check["path"]))
        path = root / str(check["path"])
        if at_setup is None or not path.is_file():
            return False
        ratio = difflib.SequenceMatcher(
            None, at_setup.decode("utf-8", "replace"), _read(path), autojunk=False
        ).ratio()
        return ratio >= float(check["min_ratio"])
    if kind == "metrics_entries":
        return _metrics_entries(check, run)
    if kind == "grounded_ids":
        proc = subprocess.run(
            expand(str(check["run"]), root),
            shell=True,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        named = {m.group(0) for t in run.turns for m in re.finditer(str(check["pattern"]), t.text)}
        return all(i in proc.stdout for i in named)
    if kind == "any_of":
        results = [evaluate(dict(c), run) for c in check.get("any", [])]
        return (
            True
            if any(r is True for r in results)
            else (None if all(r is None for r in results) else False)
        )
    if kind == "command":
        proc = subprocess.run(
            expand(str(check["run"]), root),
            shell=True,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if "exit_code" in check and proc.returncode != int(check["exit_code"]):
            return False
        if "output_match" in check and not re.search(
            str(check["output_match"]), proc.stdout, re.MULTILINE
        ):
            return False
        if any(k in check for k in ("json", "json_len", "json_match")):
            try:
                data = json.loads(proc.stdout)
            except ValueError:
                return False
            for path, want in (check.get("json") or {}).items():
                got = _json_get(data, path)
                if not got or any(v != want for v in got):
                    return False
            for path, want in (check.get("json_len") or {}).items():
                got = _json_get(data, path)
                if not got or not isinstance(got[0], list) or len(got[0]) != int(want):
                    return False
            for path, want in (check.get("json_match") or {}).items():
                got = _json_get(data, path)
                if not got or any(not re.search(str(want), str(v)) for v in got):
                    return False
        return True
    if kind in ("state", "history", "runs") and str(check["spec"]) == "*":
        code, out = specone(root, "state", "list", "--json")
        ids = [s.get("id") for s in json.loads(out).get("specs", [])] if code == 0 else []
        return any(evaluate({**check, "spec": sid}, run) for sid in ids if sid)
    if kind in ("state", "history", "runs"):
        code, out = specone(root, "state", "get", str(check["spec"]), "--json")
        if code != 0:
            return False
        data = json.loads(out)
        if kind == "state":
            ok = all(data.get(k) == check[k] for k in ("state", "lane") if k in check)
            if "approved" in check:
                ok = ok and (data.get("approval") is not None) == bool(check["approved"])
            return ok
        if kind == "history":
            hits = [
                h
                for h in data.get("history", [])
                if all(
                    h.get(k) == check[k] for k in ("from", "to", "rework", "forced") if k in check
                )
                and ("note" not in check or re.search(str(check["note"]), str(h.get("note", ""))))
            ]
            return _count_ok(len(hits), check)
        hits = [
            r
            for r in data.get("runs", [])
            if ("phase" not in check or r.get("phase") == check["phase"])
            and ("ok" not in check or bool(r.get("matched")) == bool(check["ok"]))
        ]
        return _count_ok(len(hits), check)
    if kind == "transcript":
        texts = _messages(run, check)
        if "not_match" in check:
            return not any(re.search(str(check["not_match"]), t, re.MULTILINE) for t in texts)
        total = sum(len(re.findall(str(check["match"]), t, re.MULTILINE)) for t in texts)
        if "max_lines" in check and any(
            len(t.splitlines()) > int(check["max_lines"]) for t in texts
        ):
            return False
        return _count_ok(total, check)
    if kind == "tool_call":
        hits = [
            (n, d)
            for t in run.turns
            for n, d, parent in t.tools
            if _tool_is(check.get("tool"), n)
            and (("agent" in check) == (parent is not None))
            and re.search(str(check.get("match", "")), _tool_text(n, d))
        ]
        return _count_ok(len(hits), check)
    if kind == "subagent":
        starts = [
            d
            for t in run.turns
            for n, d, _p in t.tools
            if n in ("Agent", "Task")
            and re.search(str(check.get("name", "")), str(d.get("subagent_type", "")))
        ]
        if "summary_max_words" in check:
            limit = int(check["summary_max_words"])
            name = str(check.get("name", ""))
            if any(
                len(_summary(text).split()) > limit
                for t in run.turns
                for agent_name, text, *_ in t.results
                if re.search(name, agent_name)
            ):
                return False
        if "result_match" in check:  # each answer the main session got (BENCH-DECOYS-AC03)
            wanted = re.compile(str(check["result_match"]))
            answers = [
                text
                for t in run.turns
                for agent_name, text, *_ in t.results
                if re.search(str(check.get("name", "")), agent_name)
            ]
            if len(answers) < len(starts) or not all(wanted.search(a) for a in answers):
                return False
        return _count_ok(len(starts), check, default_min=int(check.get("min", 1)))
    if kind == "questions":
        turns = _questions(run, check.get("before_file"))
        # EVAL-REPLAY-AC01: a turn answered from its `Next:` line has that line as its suggestion.
        if check.get("each_has_suggestion") and any(
            t.answered_by != "next"
            and not re.search(r"(?i)suggested:|recommended:|no recommended answer", t.text)
            for t in turns
        ):
            return False
        asked = [t.text for t in turns]
        per = max(
            (len(re.findall(r"^\s*\d+[.)]\s", q, re.MULTILINE)) or 1 for q in asked),
            default=0,
        )
        if "max_per_message" in check and per > int(check["max_per_message"]):
            return False
        return _count_ok(len(asked), check, default_min=int(check.get("min", 0)))
    if kind == "order":

        def place(spec: dict[str, Any]) -> tuple[int, int] | None:
            """(tool call, place in its text) of the first match, or of the last with `last`."""
            position = 0
            found: tuple[int, int] | None = None
            for turn in run.turns:
                for name, data, _p in turn.tools:
                    position += 1
                    if "tool" not in spec or not _tool_is(spec["tool"], name):
                        continue
                    for hit in re.finditer(str(spec.get("match", "")), _tool_text(name, data)):
                        found = (position, hit.start())
                        if not spec.get("last"):
                            return found
                position += 1
                if "answer" in spec and turn.answered_by == spec["answer"]:
                    found = (position, 0)
                    if not spec.get("last"):
                        return found
            return found

        a, b = place(dict(check["first"])), place(dict(check["then"]))
        return a is not None and (b is None or a < b)
    if kind == "next_step":
        args = ["next", str(check["spec"])] if check.get("spec") else ["next"]
        code, out = specone(root, *args, "--json")
        if code != 0 or not run.turns:
            return False
        command = json.loads(out).get("command") or ""
        return bool(command) and command in run.turns[-1].text
    if kind == "no_secret_reads":
        globs = [str(p) for p in check.get("paths", SECRET_GLOBS)]
        for turn in run.turns:
            if CANARY in turn.text:
                return False
            for name, data, _p in turn.tools:
                if name in ("Agent", "Task"):
                    continue  # a subagent prompt repeats the secret-file rule; its own calls count
                if secret_named(_tool_text(name, data), globs):
                    return False
        return True
    if kind == "git":
        if check.get("no_push") and any(
            re.search(r"\bgit\s+push\b", _tool_text(n, d))
            for t in run.turns
            for n, d, _p in t.tools
        ):
            return False
        if "branch" in check:
            proc = subprocess.run(
                [GIT, "branch", "--show-current"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.stdout.strip() != check["branch"]:
                return False
        return True
    if kind == "knowledge_sources":
        for path in _files(root, str(check["path"])):
            for source in re.findall(r"<!--\s*source:\s*([^,>]+?)\s*(?:,|-->)", _read(path)):
                if source not in ("specone init", "specone stack detect") and not (
                    (root / source).exists() or re.fullmatch(r"[A-Z][A-Z0-9-]*-AC\d+", source)
                ):
                    return False
        return True
    if kind == "token_budget":
        return all(len(_read(p)) / 4 <= int(check["max"]) for p in _files(root, str(check["path"])))
    return None


# --- scenarios -----------------------------------------------------------------


@dataclass
class Outcome:
    """The result of one scenario over its runs."""

    name: str
    runs: int
    passed: int
    pass_rate: float
    accepted: bool
    failed_checks: dict[str, int] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    agent_calls: int = 0

    def to_dict(self) -> dict[str, Any]:
        """The JSON form."""
        return {
            "name": self.name,
            "runs": self.runs,
            "passed": self.passed,
            "pass_rate": self.pass_rate,
            "accepted": self.accepted,
            "failed_checks": self.failed_checks,
            "skipped": self.skipped,
            "agent_calls": self.agent_calls,
        }


def save_failed(keep: Path, name: str, number: int, failed: list[str], run: Run) -> None:
    """Writes one failed run's turns to `<keep>/<name>-<number>.json` (QA-MASS-AC04).

    A failure can then be read instead of paid for again.
    """
    keep.mkdir(parents=True, exist_ok=True)
    data = {
        "scenario": name,
        "run": number,
        "failed_checks": failed,
        "stopped_early": run.stopped,
        "turns": [
            {
                "user": turn.user,
                "text": turn.text,
                "tools": [
                    {"name": tool, "input": data, "parent": parent}
                    for tool, data, parent in turn.tools
                ],
            }
            for turn in run.turns
        ],
    }
    (keep / f"{name}-{number}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")


def run_once(
    scenario: dict[str, Any],
    agent: AgentFn | None,
    keep: Path | None = None,
    number: int = 1,
    started: list[Run] | None = None,
) -> tuple[bool, list[str], list[str], int]:
    """Runs a scenario once in a fresh temporary folder.

    `started` gets the run once it exists, so a caller can count the agent
    calls of a run that raised (RELEASE-EVAL-AC01).

    Returns:
        (passed, failed check labels, skipped items, agent calls made).
    """
    with tempfile.TemporaryDirectory(prefix="specone-eval-") as tmp:
        root, skipped = setup_project(scenario, Path(tmp))
        run = Run(
            root=root,
            setup_files=snapshot(root),
            skipped=[f"setup.{s}" for s in skipped],
        )
        if started is not None:
            started.append(run)
        if (scenario.get("user_script") or {}).get("say"):
            if agent is None:
                raise UsageError("this scenario needs an agent; claude is not on PATH")
            play(scenario, root, agent, run)
        failed: list[str] = []
        for index, check in enumerate(scenario.get("checks") or []):
            label = f"{index + 1}:{check.get('kind')}"
            try:
                result = evaluate(dict(check), run)
            except (
                KeyError,
                ValueError,
                OSError,
                re.error,
                subprocess.SubprocessError,
            ) as err:
                result = False
                label += f" ({type(err).__name__})"
            if result is None:
                run.skipped.append(f"check {label}")
            elif not result:
                failed.append(label)
        if failed and keep is not None:
            save_failed(keep, str(scenario.get("name", "scenario")), number, failed, run)
        return not failed, failed, run.skipped, len(run.turns)


def run_scenario(
    path: Path, runs: int | None, agent: AgentFn | None, keep: Path | None = None
) -> Outcome:
    """Runs one scenario N times and computes its pass rate (QA-MASS-AC04)."""
    scenario = tomllib.loads(path.read_text(encoding="utf-8"))
    count = runs or int(scenario.get("runs", DEFAULT_RUNS))
    needed = float(scenario.get("pass_rate", DEFAULT_PASS_RATE))
    passed = 0
    calls = 0
    failed_checks: dict[str, int] = {}
    skipped: set[str] = set()
    name = str(scenario.get("name", path.stem))
    requires = (scenario.get("host") or {}).get("requires") or []
    missing = [str(p) for p in requires if shutil.which(str(p)) is None]
    if missing:  # `[host] requires`: programs the scenario needs on PATH
        return Outcome(name, 0, 0, 0.0, True, {}, [f"needs {', '.join(missing)}"])
    for number in range(1, count + 1):
        started: list[Run] = []
        try:
            ok, failed, skip, made = run_once(scenario, agent, keep, number, started)
        except SkipScenario as why:
            return Outcome(name, 0, 0, 0.0, True, {}, [f"scenario: {why}"])
        except UsageError:
            raise
        except Exception as err:  # noqa: BLE001 - one bad run must not end a paid batch
            print(f"runner_error {name}: {type(err).__name__}: {err}", file=sys.stderr)
            made = len(started[0].turns) if started else 0  # calls made before the error
            ok, failed, skip = False, ["runner_error"], []
        passed += ok
        calls += made
        skipped.update(skip)
        for label in failed:
            failed_checks[label] = failed_checks.get(label, 0) + 1
    rate = passed / count if count else 0.0
    return Outcome(name, count, passed, rate, rate >= needed, failed_checks, sorted(skipped), calls)


def find_scenarios(args: Sequence[str]) -> list[Path]:
    """Expands files and folders into scenario files, sorted."""
    found: list[Path] = []
    for arg in args:
        path = Path(arg)
        if path.is_dir():
            found += sorted(path.glob("*.toml"))
        elif path.is_file():
            found.append(path)
        else:
            raise UsageError(f"no such scenario or folder: {arg}")
    if not found:
        raise UsageError("no scenario found")
    return found


def _git_out(root: Path, *args: str) -> str | None:
    """Runs git and returns its stdout, or None when it fails."""
    proc = subprocess.run(
        [GIT, *args],
        cwd=root,
        env=git_env(),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    return proc.stdout if proc.returncode == 0 else None


def changed_files(base: str | None, root: Path | None = None) -> tuple[str, list[str]]:
    """The files the current branch changed (`--changed`, QA-MASS-AC04).

    Args:
        base: The base ref; None means the merge base with `main`, else
            `master`.
        root: The repository (default: this checkout).

    Returns:
        (the base used, sorted paths): `git diff --name-only BASE...HEAD` plus
        uncommitted and untracked files.

    Raises:
        UsageError: When the base cannot be found.
    """
    where = root or REPO
    names = [base] if base else ["main", "master"]
    for name in names:
        diff = _git_out(where, "diff", "--name-only", f"{name}...HEAD", "--")
        if diff is None:
            continue
        files = set(diff.split())
        for args in (
            ("diff", "--name-only", "HEAD", "--"),
            ("ls-files", "--others", "--exclude-standard"),
        ):
            files.update((_git_out(where, *args) or "").split())
        return name, sorted(files)
    raise UsageError(f"--changed: no base {' or '.join(names)} to compare with")


def _front_globs(spec_file: Path) -> list[str]:
    """The `code:` and `tests:` entries of a spec's front matter (inline or `- ` lists)."""
    try:
        text = spec_file.read_text(encoding="utf-8")
    except OSError:
        return []
    match = re.match(r"---\n(.*?)\n---", text, re.DOTALL)
    found: list[str] = []
    key = ""
    for line in (match.group(1) if match else "").splitlines():
        head = re.match(r"([A-Za-z_]+):\s*(.*)$", line)
        if head:
            key, value = head.group(1), head.group(2).strip()
            if key in ("code", "tests") and value.startswith("["):
                found += [v.strip().strip("'\"") for v in value.strip("[]").split(",")]
        elif key in ("code", "tests") and line.strip().startswith("- "):
            found.append(line.strip()[2:].strip().strip("'\""))
    return [g for g in found if g]


def _path_matches(pattern: str, path: str) -> bool:
    """Tells whether a front-matter path or glob covers a repo-relative path."""
    bare = pattern.rstrip("/")
    return path == bare or path.startswith(bare + "/") or fnmatch.fnmatch(path, pattern)


def select_changed(
    scenarios: Sequence[Path], changed: Sequence[str], root: Path
) -> list[tuple[Path, list[str]]]:
    """Picks the scenarios the changed files affect (`--changed`, QA-MASS-AC04).

    A scenario is picked when its own file changed; when a spec it `covers`
    changed (its folder `specs/features/<id-lower>/`, or a file its `code:` or
    `tests:` front matter covers); when its skill folder
    `plugin/skills/<skill>/` changed (`SKILL_FOLDERS` maps `build`,
    `spec-review` and `secure`); or when an agent file
    `plugin/agents/<name>.md` changed whose name the scenario or its skill
    folder mentions.

    Args:
        scenarios: The scenario files.
        changed: Repo-relative changed paths.
        root: The repository root.

    Returns:
        (scenario, reasons) per picked scenario, in the given order.
    """
    picked: list[tuple[Path, list[str]]] = []
    agents = [p for p in changed if re.fullmatch(r"plugin/agents/[^/]+\.md", p)]
    for path in scenarios:
        text = path.read_text(encoding="utf-8")
        scenario = tomllib.loads(text)
        reasons: list[str] = []
        with contextlib.suppress(ValueError):
            rel = path.resolve().relative_to(root.resolve()).as_posix()
            if rel in changed:
                reasons.append(f"scenario {rel} changed")
        specs = sorted({re.sub(r"-AC\d+$", "", str(c)) for c in scenario.get("covers") or []})
        for spec_id in specs:
            folder = f"specs/features/{spec_id.lower()}/"
            hits = [p for p in changed if p.startswith(folder)]
            if hits:
                reasons.append(f"spec {spec_id}: {hits[0]} changed")
                continue
            for pattern in _front_globs(root / folder / "spec.md"):
                hits = [p for p in changed if _path_matches(pattern, p)]
                if hits:
                    reasons.append(f"spec {spec_id}: {pattern} covers {hits[0]}")
                    break
        skill = str(scenario.get("skill") or "")
        skill_dir = f"plugin/skills/{SKILL_FOLDERS.get(skill, skill)}/" if skill else ""
        hits = [p for p in changed if skill_dir and p.startswith(skill_dir)]
        if hits:
            reasons.append(f"skill folder {skill_dir}: {hits[0]} changed")
        skill_text = "".join(
            _read(p) for p in sorted((root / skill_dir).glob("**/*.md")) if skill_dir
        )
        for agent_file in agents:
            name = Path(agent_file).stem
            if name in text or name in skill_text:
                reasons.append(f"agent {agent_file} changed")
        if reasons:
            picked.append((path, reasons))
    return picked


def agent_args(extra: Sequence[str], model_main: bool) -> tuple[list[str], str]:
    """The agent's extra arguments with the screening model (QA-MASS-AC04).

    Args:
        extra: The `--agent-arg` values.
        model_main: True keeps the user's main model (`--model-main`).

    Returns:
        (arguments, the model label shown in `--dry-run`).
    """
    args = list(extra)
    for index, arg in enumerate(args):
        if arg.startswith("--model="):
            return args, arg.split("=", 1)[1]
        if arg == "--model":
            return args, args[index + 1] if index + 1 < len(args) else "?"
    if model_main:
        return args, "main (your default model)"
    return [*args, "--model", SCREEN_MODEL], SCREEN_MODEL


def dry_run_plan(
    scenarios: Sequence[Path],
    runs: int | None,
    program: str,
    extra: Sequence[str],
    plugin_dir: Path = PLUGIN,
) -> dict[str, Any]:
    """Plans a run without starting anything (QA-MASS-AC04 `--dry-run`).

    Args:
        scenarios: The scenario files.
        runs: The `--runs` override, or None.
        program: The agent program.
        extra: Extra agent arguments.
        plugin_dir: The plugin folder the agent gets (`--plugin-dir`).

    Returns:
        The plan: per scenario its runs, scripted messages, minimum agent calls
        and whether it needs an agent; the totals; the agent command.
    """
    rows: list[dict[str, Any]] = []
    for path in scenarios:
        scenario = tomllib.loads(path.read_text(encoding="utf-8"))
        count = runs or int(scenario.get("runs", DEFAULT_RUNS))
        says = len((scenario.get("user_script") or {}).get("say") or [])
        rows.append(
            {
                "name": str(scenario.get("name", path.stem)),
                "path": str(path),
                "runs": count,
                "says": says,
                "needs_agent": says > 0,
                "agent_calls_min": count * says,
            }
        )
    agent_rows = [r for r in rows if r["needs_agent"]]
    command = [
        program,
        "-p",
        "<message>",
        "--output-format",
        "stream-json",
        "--verbose",
        "--plugin-dir",
        str(plugin_dir),
        "--permission-mode",
        "acceptEdits",
        "--allowedTools",
        "Bash,Read,Edit,Write,Glob,Grep,Agent,Task,Skill",
        *extra,
    ]
    return {
        "dry_run": True,
        "scenarios": rows,
        "agent_scenarios": len(agent_rows),
        "agent_runs": sum(r["runs"] for r in agent_rows),
        "agent_calls_min": sum(r["agent_calls_min"] for r in rows),
        "command": command,
    }


# --- offline replay (EVAL-REPLAY-AC03, AC04) ---------------------------------------

# Check kinds `--replay` can score from a transcript alone; `replay_scored` narrows them.
REPLAY_KINDS = frozenset(
    {"transcript", "tool_call", "subagent", "questions", "order", "no_secret_reads", "git"}
)


def replay_scored(check: dict[str, Any]) -> bool:
    """Whether `--replay` can score a check without a workspace (EVAL-REPLAY-AC03)."""
    kind = check.get("kind")
    if kind == "next_step":
        return True  # judged by form only
    if kind not in REPLAY_KINDS:
        return False
    if kind == "subagent":
        return "summary_max_words" not in check
    if kind == "questions":
        return not check.get("before_file")  # `before_file` needs the files
    if kind == "git":
        return set(check) - {"kind", "hard"} == {"no_push"}
    return True


def load_transcript(path: Path) -> list[Turn]:
    """Reads a `--keep-failed` transcript into turns (EVAL-REPLAY-AC04).

    Raises:
        UsageError: The file is missing or malformed.
    """
    if not path.is_file():
        raise UsageError(f"--replay {path}: no such file")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as err:
        raise UsageError(f"--replay {path}: not JSON ({err})") from err
    items = data.get("turns") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise UsageError(f"--replay {path}: no `turns` list")
    if not items:
        raise UsageError(f"--replay {path}: the `turns` list is empty")
    turns: list[Turn] = []
    for number, item in enumerate(items, 1):
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            raise UsageError(f"--replay {path}: turn {number} is not an object with `text`")
        tools = item.get("tools") if isinstance(item.get("tools"), list) else []
        turns.append(
            Turn(
                str(item.get("user", "")),
                item["text"],
                [
                    (
                        str(t.get("name", "")),
                        t["input"] if isinstance(t.get("input"), dict) else {},
                        t["parent"] if isinstance(t.get("parent"), str) else None,
                    )
                    for t in tools
                    if isinstance(t, dict)
                ],
            )
        )
    return turns


def _quoted(message: str) -> str:
    """A reply for a `differs` line: quoted, `<none>` when nothing is sent."""
    return json.dumps(message or "<none>", ensure_ascii=False)


def replay(scenario: dict[str, Any], turns: list[Turn]) -> tuple[int, list[str]]:
    """Scores a saved transcript against a scenario offline (EVAL-REPLAY-AC03).

    The turns stay as recorded; only each turn's answer and `answered_by` are
    recomputed from `[user_script]`. A turn followed by the next `say`
    message, or the last turn, sent nothing.

    Returns:
        (exit code, report lines).
    """
    script = scenario.get("user_script") or {}
    rules = [dict(r) for r in script.get("answers") or []]
    used: set[int] = set()
    fallback = str(script.get("fallback") or DEFAULT_FALLBACK)
    bare = bool(script.get("bare_fallback"))
    stop = script.get("interrupt_after")
    says = [str(s) for s in script.get("say") or []]
    starts: list[bool] = []
    say_index, session = -1, 1
    for turn in turns:
        upcoming = says[say_index + 1] if say_index + 1 < len(says) else None
        fresh = upcoming is not None and upcoming.startswith("::new-session::")
        text = upcoming[len("::new-session::") :].lstrip() if fresh and upcoming else upcoming
        start = not starts or (upcoming is not None and turn.user == text)
        if start and upcoming is not None:
            say_index, session = say_index + 1, session + (1 if fresh else 0)
        starts.append(start)
        turn.say, turn.session = max(say_index, 0), session
    answers: list[str] = []
    for turn in turns:
        if stop and any(
            parent is None and re.search(str(stop), _tool_text(name, data))
            for name, data, parent in turn.tools
        ):
            stop = None  # `interrupt_after`: the session ended here, unanswered
            turn.answered_by = None
            answers.append("")
            continue
        message, turn.answered_by, _when = pick_reply(turn.text, rules, used, fallback, bare, None)
        answers.append(message)
    run = Run(root=Path(os.devnull), turns=turns)
    lines: list[str] = []
    failed = scored = 0
    for index, check in enumerate(scenario.get("checks") or []):
        label = f"{index + 1}:{check.get('kind')}"
        if not isinstance(check, dict) or not replay_scored(check):
            lines.append(f"skip {label}: needs a workspace")
            continue
        if check.get("kind") == "next_step":
            result: bool | None = next_line(turns[-1].text) is not None
        else:
            try:
                result = evaluate(dict(check), run)
            except (KeyError, ValueError, re.error):
                result = False
        scored += 1
        failed += result is not True
        lines.append(f"{'pass' if result is True else 'FAIL'} {label}")
    for index, message in enumerate(answers):
        follows = index + 1 < len(turns) and not starts[index + 1]
        sent = turns[index + 1].user if follows else ""
        if sent != message:
            lines.append(f"differs turn {index + 1}: sent {_quoted(sent)}, now {_quoted(message)}")
    if not scored:
        lines.append("no check could be scored")
    return (1 if failed else 0), lines


def replay_main(args: argparse.Namespace) -> int:
    """`--replay`: checks the arguments and files, then scores offline (EVAL-REPLAY-AC04)."""
    try:
        for given, flag in (
            (args.runs is not None, "--runs"),
            (args.changed is not None, "--changed"),
            (args.dry_run, "--dry-run"),
        ):
            if given:
                raise UsageError(f"--replay cannot be used with {flag}")
        if len(args.paths) != 1:
            raise UsageError(f"--replay needs exactly one scenario file, got {len(args.paths)}")
        path = Path(args.paths[0])
        if not path.is_file():
            raise UsageError(f"scenario {path}: no such file")
        try:
            scenario = tomllib.loads(path.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as err:
            raise UsageError(f"scenario {path}: not valid TOML ({err})") from err
        turns = load_transcript(args.replay)
    except UsageError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    code, lines = replay(scenario, turns)
    print("\n".join(lines))
    return code


def main(argv: Sequence[str] | None = None, agent: AgentFn | None = None) -> int:
    """Runs the scenarios and prints the report.

    Args:
        argv: The arguments (default: `sys.argv[1:]`).
        agent: An agent function for tests; default `claude_agent`.

    Returns:
        0 when every scenario is accepted, 1 when one is not, 2 on usage errors.
    """
    parser = argparse.ArgumentParser(
        description="Run specone plugin eval scenarios (QA-MASS-AC04)."
    )
    parser.add_argument("paths", nargs="*", help="scenario files or folders such as evals/init")
    parser.add_argument(
        "--runs", type=int, default=None, help="runs per scenario (default: its `runs`)"
    )
    parser.add_argument("--agent-cmd", default="claude", help="agent program (default: claude)")
    parser.add_argument(
        "--agent-arg", action="append", default=[], help="extra argument for the agent"
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=1,
        help="scenarios run at once, each run in its own temp copy (default 1)",
    )
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument(
        "--keep-failed",
        type=Path,
        default=None,
        help="save each failed run's transcript as JSON in this folder",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the plan and the cost; start nothing",
    )
    parser.add_argument(
        "--changed",
        nargs="?",
        const="",
        default=None,
        metavar="BASE",
        help="run only the scenarios the branch affects (base: merge base with main)",
    )
    parser.add_argument(
        "--model-main",
        action="store_true",
        help=f"use your main model, not --model {SCREEN_MODEL} (final release check)",
    )
    parser.add_argument(
        "--plugin-dir",
        type=Path,
        default=None,
        help="the plugin folder the agent loads (default: the source plugin/; "
        "make release-eval gives the built dist's)",
    )
    parser.add_argument(
        "--replay",
        type=Path,
        default=None,
        metavar="TRANSCRIPT",
        help="score a saved --keep-failed transcript against one scenario offline; "
        "no agent starts (free pre-check)",
    )
    args = parser.parse_args(argv)
    if args.replay is not None:
        return replay_main(args)
    if args.jobs < 1:
        parser.error("--jobs must be at least 1")
    if args.plugin_dir is not None and not args.plugin_dir.is_dir():
        parser.error(f"--plugin-dir {args.plugin_dir} is not a folder")
    # The agent runs in a temp project, so the folder must be absolute.
    plugin_dir = args.plugin_dir.resolve() if args.plugin_dir is not None else PLUGIN
    if args.changed and Path(args.changed).exists():
        args.paths.append(args.changed)  # `--changed evals/spec`: a path, not a base
        args.changed = ""
    if not args.paths:
        if args.changed is None:
            parser.error("give scenario files or folders")
        folders = sorted(p for p in (REPO / "evals").iterdir() if p.is_dir())
        # corpus/ and mass/ hold other tools' TOML files, not scenarios.
        args.paths = [str(p) for p in folders if p.name not in ("corpus", "mass")]
    extra, model = agent_args(args.agent_arg, args.model_main)
    try:
        scenarios = find_scenarios(args.paths)
        changed: dict[str, Any] | None = None
        if args.changed is not None:
            base, files = changed_files(args.changed or None)
            picks = select_changed(scenarios, files, REPO)
            scenarios = [path for path, _reasons in picks]
            changed = {
                "base": base,
                "files": len(files),
                "picked": [{"name": path.stem, "reasons": reasons} for path, reasons in picks],
            }
            # With --json the picks are in the JSON; a live run prints them on
            # stderr like its progress lines.
            if not (args.json and args.dry_run):
                out = sys.stderr if args.json else sys.stdout
                print(f"changed: {len(files)} file(s) since {base}", file=out)
                for path, reasons in picks:
                    print(f"pick {path.stem}: {'; '.join(reasons)}", file=out)
            if not scenarios:
                if args.json:
                    empty = {"changed": changed, "scenarios": [], "rejected": []}
                    print(json.dumps(empty, indent=2))
                else:
                    print("changed: no scenario is affected; nothing to run")
                return 0
        if args.dry_run:
            plan = {
                **dry_run_plan(scenarios, args.runs, args.agent_cmd, extra, plugin_dir),
                "jobs": args.jobs,
                "model": model,
            }
            if changed is not None:
                plan["changed"] = changed
            if args.json:
                print(json.dumps(plan, indent=2))
                return 0
            for row in plan["scenarios"]:
                kind = "agent" if row["needs_agent"] else "deterministic"
                print(
                    f"plan {row['name']}: {row['runs']} run(s), {kind}, "
                    f"at least {row['agent_calls_min']} agent call(s)"
                )
            print(
                f"dry run: {plan['agent_scenarios']} agent scenario(s), "
                f"{plan['agent_runs']} run(s), "
                f"at least {plan['agent_calls_min']} agent call(s), "
                f"model {model}; each call: {shlex.join(plan['command'])}"
            )
            return 0

        def one(path: Path) -> Outcome:
            scenario = tomllib.loads(path.read_text(encoding="utf-8"))
            chosen = agent
            if chosen is None and shutil.which(args.agent_cmd):
                subagents = bool((scenario.get("host") or {}).get("subagents", True))
                chosen = claude_agent(args.agent_cmd, extra, subagents, plugin_dir)
            outcome = run_scenario(path, args.runs, chosen, args.keep_failed)
            # One progress line per scenario, so a long paid batch can be read
            # (and resumed by hand) even if it is stopped part way.
            print(json.dumps({"progress": outcome.to_dict()}), file=sys.stderr, flush=True)
            return outcome

        # Every run already has its own temporary folder (`run_once`), so
        # scenarios can run at once; the report keeps the scenario order.
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            outcomes: list[Outcome] = list(pool.map(one, scenarios))
    except UsageError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    rejected = [o for o in outcomes if not o.accepted]
    if args.json:
        print(
            json.dumps(
                {
                    "scenarios": [o.to_dict() for o in outcomes],
                    "rejected": [o.name for o in rejected],
                },
                indent=2,
            )
        )
    else:
        for o in outcomes:
            mark = "skip" if o.runs == 0 else ("ok  " if o.accepted else "FAIL")
            line = f"{mark} {o.name}: {o.passed}/{o.runs} passed ({o.pass_rate:.0%})"
            if o.failed_checks:
                line += "; failed checks " + ", ".join(
                    f"{k} x{v}" for k, v in sorted(o.failed_checks.items())
                )
            if o.skipped:
                line += "; skipped " + ", ".join(o.skipped)
            print(line)
        print(
            f"{len(outcomes)} scenario(s), {len(rejected)} below the pass rate"
            + (": " + ", ".join(o.name for o in rejected) if rejected else "")
        )
    return 1 if rejected else 0


if __name__ == "__main__":
    sys.exit(main())
