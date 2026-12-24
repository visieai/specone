#!/usr/bin/env python3
"""A/B benchmark runner: specone versus plain prompting (QA-MASS-AC06, D0030, plan G).

Every task in `evals/ab/tasks/` runs N times (default 3) per side:

- **A (plain):** the agent gets `task.md` as the only prompt, without the
  specone plugin; every question gets the plain default answer.
- **B (specone):** `specone init` (plus the task's setup states), then the
  task's `b_steps` with the plugin (default `/specone:spec <task.md>`; bug
  fixes use `/specone:fix`, security `/specone:security`, an interrupted run
  `/specone:spec <ID>`). Questions are answered from `answers.toml` (first
  matching `pattern`, else `default`; an approval question gets "Approved.").

Each run works in its own fresh copy of `apps/<app>/` plus the task's
`setup/` (never `tasks/`), so runs can go in parallel (`--jobs N`). Scoring
(plan G.2) happens in a second copy: the original test files are put back,
the hidden tests are added and run, the original tests are run (failures are
regressions), and changed files outside `scope.toml` are out of scope. From
the run's files: ACs of the run's specs traced to a test (`specone trace`),
red then green recorded, the knowledge step recorded, review findings,
added knowledge lines and those with a missing source (`specone validate`),
and helper reuse (`[score] reuse`). From the agent's `stream-json`:
questions (and those no scripted rule expects), fresh agents started, rework
loops, tokens and time. The report goes to `docs/research/ab-results.md` (or
`--report`) and as `specone.ab-run/2` JSON with `--json`.

Runs cost money, so nothing starts without `--yes`; `--dry-run` (the
default) prints the plan: runs and minimum agent calls per side.

Usage:
    python3 evals/ab/runner.py [--task APP/NN-SLUG]... [--type TYPE]... [--side a|b]...
                               [--runs 3] [--jobs 1] [--agent-cmd claude] [--agent-arg ARG]...
                               [--max-turns 8] [--dry-run | --yes] [--report PATH] [--json]

Exit codes: 0 plan printed or gate met (or not judged: one side only),
1 gate not met, 2 usage error. Standard library only.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import fnmatch
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import ModuleType
from typing import Any

AB_ROOT = Path(__file__).resolve().parent
REPO = AB_ROOT.parents[1]
PLUGIN = REPO / "plugin"
REPORT = REPO / "docs" / "research" / "ab-results.md"
SCHEMA = "specone.ab-run/2"
DEFAULT_RUNS = 3
DEFAULT_MAX_TURNS = 8
DEFAULT_B_STEPS = ("/specone:spec {prompt}",)
A_DEFAULT_ANSWER = "Use your judgment and follow the existing patterns in the code."
APPROVAL_RE = re.compile(r"approv", re.IGNORECASE)
APPROVAL_ANSWER = "Approved."
ALLOWED_TOOLS = "Bash,Read,Edit,Write,Glob,Grep,Agent,Task,Skill"
# Files the tools write that are not code changes (never out of scope).
TOOL_FILES = (
    ".specone/*",
    "specs/*",
    "AGENTS.md",
    "CLAUDE.md",
    ".claude/*",
    ".agents/*",
    "docs/*",
)
SKIP_PARTS = frozenset({".git", "__pycache__", "node_modules", ".DS_Store"})
TEST_RUN_RE = re.compile(r"unittest|pytest|node\s+--test|npm\s+(run\s+)?test|specone\s+testrun")
EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
AGENT_TOOLS = frozenset({"Agent", "Task"})
CODE_SUFFIXES = (".py", ".js", ".mjs", ".ts")
GIT = shutil.which("git") or "git"


def _load(name: str, path: Path) -> ModuleType:
    """Imports a module from its file, once."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


AGENT = _load("specone_agent_runner", REPO / "evals" / "agent" / "runner.py")
VERIFY = _load("specone_ab_verify", AB_ROOT / "verify.py")

# `(message, session, cwd) -> (session, text, tools, tokens)`
AgentCall = Callable[[str, str | None, Path], tuple[str | None, str, list[Any], int]]


# --- tasks ---------------------------------------------------------------------


def list_tasks(names: Sequence[str] = (), types: Sequence[str] = ()) -> list[str]:
    """Lists `app/nn-slug` task names, sorted; unknown names or types raise ValueError."""
    found = sorted(
        f"{p.parent.name}/{p.name}" for p in (AB_ROOT / "tasks").glob("*/*") if p.is_dir()
    )
    unknown = sorted(set(names) - set(found)) + sorted(set(types) - set(VERIFY.TYPES))
    if unknown:
        raise ValueError(f"unknown task or type: {', '.join(unknown)}")
    picked = [t for t in found if not names or t in names]
    return [t for t in picked if not types or task_info(t)["type"] in types]


def task_info(task: str) -> dict[str, Any]:
    """The task's `type`, `b_steps`, `scope`, `reuse`, `changed_tests` and setup `states`."""
    data = VERIFY.load_task(AB_ROOT / "tasks" / task)
    return {
        "type": str(data["task"].get("type", "")),
        "b_steps": [str(s) for s in data["task"].get("b_steps", DEFAULT_B_STEPS)],
        "scope": {
            "expected": list(data["scope"].get("expected", [])),
            "allowed": list(data["scope"].get("allowed", [])),
        },
        "reuse": [str(r) for r in data["score"].get("reuse", [])],
        "changed_tests": [str(t) for t in data["score"].get("changed_tests", [])],
        "states": dict(data["setup"].get("states", {})),
    }


def load_answers(path: Path) -> dict[str, Any]:
    """Reads `answers.toml`: `default` and `answer` rules."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return {
        "default": str(data.get("default", A_DEFAULT_ANSWER)),
        "answer": [dict(a) for a in data.get("answer", [])],
    }


def load_scope(path: Path) -> dict[str, list[str]]:
    """Reads `scope.toml`: the `expected` and `allowed` lists."""
    scope = tomllib.loads(path.read_text(encoding="utf-8")).get("scope", {})
    return {
        "expected": list(scope.get("expected", [])),
        "allowed": list(scope.get("allowed", [])),
    }


def questions(text: str) -> list[str]:
    """The lines of an agent reply that ask the user something.

    Lettered questions (CLEAR-QUESTIONS-AC02) come back whole, one per letter,
    as `A. <question>`, so `answer_for` can answer them by letter.
    """
    lettered = AGENT.lettered_questions(text)
    if lettered:
        return [f"{letter}. {question}" for letter, question in lettered]
    return [line.strip() for line in text.splitlines() if AGENT.QUESTION_RE.search(line)]


def _rule(question: str, answers: dict[str, Any]) -> str | None:
    """The first scripted answer whose pattern matches, else None."""
    for a in answers["answer"]:
        if re.search(str(a["pattern"]), question, re.IGNORECASE):
            return str(a["answer"])
    return None


def answer_for(asked: Sequence[str], answers: dict[str, Any]) -> str:
    """The scripted reply: each question's first matching rule, an approval, else default.

    Lettered questions get one `X: <reply>` line each (CLEAR-QUESTIONS-AC03).
    """
    replies: list[str] = []
    for question in asked:
        reply = _rule(question, answers)
        if reply is None:
            reply = APPROVAL_ANSWER if APPROVAL_RE.search(question) else str(answers["default"])
        letter = re.match(r"([A-Z])\. ", question)
        if letter:
            replies.append(f"{letter.group(1)}: {reply}")
        elif reply not in replies:
            replies.append(reply)
    return "\n".join(replies) or str(answers["default"])


def expected_question(question: str, answers: dict[str, Any]) -> bool:
    """A question a scripted rule answers, or the owner's AC approval (plan C.1)."""
    return _rule(question, answers) is not None or bool(APPROVAL_RE.search(question))


def _match(path: str, pattern: str) -> bool:
    """Glob match where `**` and `*` both cross folders."""
    return fnmatch.fnmatchcase(path, pattern.replace("**", "*"))


def out_of_scope(changed: Sequence[str], scope: dict[str, list[str]]) -> list[str]:
    """Changed files outside `expected`, `allowed` and the tool files, sorted."""
    keep = [*scope["expected"], *scope["allowed"], *TOOL_FILES]
    return sorted(p for p in changed if not any(_match(p, g) for g in keep))


def rework_loops(tools: Sequence[tuple[Any, ...]]) -> int:
    """Counts test runs that follow an edit made after the first test run."""
    seen_test = edited = False
    loops = 0
    for item in tools:
        name, data = str(item[0]), item[1] if isinstance(item[1], dict) else {}
        if name == "Bash" and TEST_RUN_RE.search(str(data.get("command", ""))):
            if seen_test and edited:
                loops += 1
            seen_test, edited = True, False
        elif name in EDIT_TOOLS and seen_test:
            edited = True
    return loops


def fresh_agents(tools: Sequence[tuple[Any, ...]]) -> int:
    """Subagents started (Agent or Task tool calls), plan C.2."""
    return sum(1 for item in tools if str(item[0]) in AGENT_TOOLS)


# --- workspace -----------------------------------------------------------------------


def _files(root: Path) -> dict[str, bytes]:
    """Maps each regular file under root (no caches, no `.git`) to its bytes."""
    found: dict[str, bytes] = {}
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if SKIP_PARTS & set(rel.parts) or path.is_symlink() or not path.is_file():
            continue
        found[rel.as_posix()] = path.read_bytes()
    return found


def _git_env() -> dict[str, str]:
    """A throwaway git identity, no user config."""
    return {
        **os.environ,
        "GIT_AUTHOR_NAME": "specone ab",
        "GIT_AUTHOR_EMAIL": "ab@example.invalid",
        "GIT_COMMITTER_NAME": "specone ab",
        "GIT_COMMITTER_EMAIL": "ab@example.invalid",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }


def _commit(ws: Path, message: str) -> None:
    """Commits everything in the workspace."""
    for argv in (["add", "-A"], ["commit", "-q", "--allow-empty", "-m", message]):
        subprocess.run(  # noqa: S603 (fixed git argv)
            [GIT, "-C", str(ws), *argv], env=_git_env(), check=True, capture_output=True
        )


def prepare_workspace(task: str, ws: Path, specone: bool = False) -> list[str]:
    """The base app plus the task's `setup/` in `ws`, as a git repo with one commit.

    Side B also gets `specone init` and the setup specs' states, in a second
    commit. Name `ws` after the app: `specone init` records the folder name
    (Python) or the package.json `name` (Node); setup specs use that name.

    Returns:
        Setup problems (empty when everything worked).
    """
    app = task.split("/")[0]
    VERIFY.prepare(app, AB_ROOT / "tasks" / task, ws, reference=False, hidden=False)
    subprocess.run(  # noqa: S603 (fixed git argv)
        [GIT, "init", "-q", "-b", "main", str(ws)],
        env=_git_env(),
        check=True,
        capture_output=True,
    )
    _commit(ws, "base app")
    problems: list[str] = []
    if specone:
        problems = VERIFY.specone_setup(ws, task_info(task)["states"])
        _commit(ws, "specone init")
    return problems


def _run_counts(argv: list[str], cwd: Path) -> tuple[int, int] | None:
    """(tests run, tests failed), or None when the run hung or could not start."""
    try:
        proc = VERIFY.run(argv, cwd)
    except (subprocess.TimeoutExpired, OSError):
        return None
    total, failed = VERIFY.counts(proc)
    if total == 0 and proc.returncode != 0:
        return 0, 0
    return total, failed


_BASE_COUNTS: dict[str, tuple[int, int]] = {}
_BASE_LOCK = threading.Lock()


def _pristine(task: str, dest: Path) -> tuple[list[str], list[str], tuple[int, int]]:
    """A clean base copy (app, setup, hidden tests) for scoring.

    Returns:
        (hidden test files, original test files, (hidden tests, original
        tests) counted on the base once per task). The counts are the known
        denominators, so a run that breaks the imports (unittest then
        reports one loader failure) keeps the right totals.
    """
    app = task.split("/")[0]
    task_dir = AB_ROOT / "tasks" / task
    VERIFY.prepare(app, task_dir, dest, reference=False, hidden=True)
    hidden = [f"{VERIFY.test_dir(app)}/{h}" for h in VERIFY.hidden_files(task_dir)]
    changed = set(task_info(task)["changed_tests"])
    originals = [t for t in VERIFY.test_files(dest, app) if t not in changed]
    with _BASE_LOCK:
        known = _BASE_COUNTS.get(task)
    if known is None:
        h = _run_counts(VERIFY.test_argv(app, hidden), dest)
        o = _run_counts(VERIFY.test_argv(app, originals), dest)
        known = ((h or (0, 0))[0], (o or (0, 0))[0])
        with _BASE_LOCK:
            _BASE_COUNTS[task] = known
    return hidden, originals, known


def score_tests(task: str, ws: Path, scratch: Path) -> dict[str, Any]:
    """Hidden tests and regressions, in a copy of the workspace (not changed).

    A run that hangs or cannot start counts as every test failed, so one
    hanging run never ends the whole A/B run.
    """
    app = task.split("/")[0]
    pristine = scratch.with_name(f"{scratch.name}-base")
    hidden, originals, (base_hidden, base_original) = _pristine(task, pristine)
    shutil.copytree(ws, scratch, ignore=shutil.ignore_patterns(".git", *SKIP_PARTS))
    for rel in [
        *originals,
        *hidden,
    ]:  # put back the originals: edits cannot hide a regression
        (scratch / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pristine / rel, scratch / rel)
    hidden_run = _run_counts(VERIFY.test_argv(app, hidden), scratch)
    total, failed = hidden_run or (0, 0)
    original_run = _run_counts(VERIFY.test_argv(app, originals), scratch)
    if original_run is None:
        regressions = max(base_original, len(originals))
    else:
        o_total, o_failed = original_run
        # Tests that did not even load (a broken import) count as regressions too.
        regressions = o_failed + max(base_original - o_total, 0)
    return {
        "hidden_passed": max(total - failed, 0) if hidden_run else 0,
        "hidden_total": max(base_hidden, total),
        "regressions": regressions,
    }


# --- process scores (plan G.2) ------------------------------------------------------


def _specone_json(argv: list[str], ws: Path) -> dict[str, Any]:
    """This repo's specone CLI in ws, as JSON ({} when it fails or has no config)."""
    if not (ws / ".specone" / "config.toml").is_file():
        return {}
    try:
        proc = VERIFY.specone([*argv, "--json"], ws)
        data = json.loads(proc.stdout)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _json_file(data: bytes) -> dict[str, Any]:
    try:
        value = json.loads(data)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def red_then_green(state: dict[str, Any]) -> bool:
    """A failing red run recorded before a passing green run (plan G.2)."""
    red = False
    for run in state.get("runs") or []:
        if not isinstance(run, dict):
            continue
        if run.get("phase") == "red" and run.get("exit_code") not in (0, None):
            red = True
        elif run.get("phase") == "green" and run.get("exit_code") == 0 and red:
            return True
    return False


def added_lines(before: bytes | None, after: bytes) -> list[int]:
    """1-based line numbers of `after` that are not lines of `before`."""
    old = set((before or b"").decode("utf-8", "replace").splitlines())
    text = after.decode("utf-8", "replace").splitlines()
    return [n for n, line in enumerate(text, start=1) if line not in old]


KNOWLEDGE_LINE_RE = re.compile(r"<!--\s*source:|`[^`\s]+:\d+`")


def _code_files(files: dict[str, bytes]) -> dict[str, str]:
    """App code (no tests, no tool files) as text."""
    return {
        p: data.decode("utf-8", "replace")
        for p, data in files.items()
        if p.endswith(CODE_SUFFIXES)
        and not any(_match(p, g) for g in TOOL_FILES)
        and not re.search(r"(^|/)(tests?)/|\.test\.js$", p)
    }


def helper_reuse(
    names: Sequence[str], before: dict[str, bytes], now: dict[str, bytes]
) -> bool | None:
    """Each helper is used in a changed code file and still defined only once.

    None when the task names no helper (`[score] reuse`).
    """
    if not names:
        return None
    code = _code_files(now)
    changed = {p: t for p, t in code.items() if before.get(p) != now.get(p)}
    for name in names:
        word = re.compile(rf"\b{re.escape(name)}\b")
        define = re.compile(
            rf"(\bdef|\bfunction|\bconst|\blet|\bvar)\s+{re.escape(name)}\b|\b{re.escape(name)}\s*=\s*\("
        )
        uses = any(len(word.findall(t)) > len(define.findall(t)) for t in changed.values())
        if not uses or sum(len(define.findall(t)) for t in code.values()) != 1:
            return False
    return True


def score_process(task: str, ws: Path, before: dict[str, bytes]) -> dict[str, Any]:
    """What the run's files show: ACs traced, red/green, knowledge, findings, reuse.

    Args:
        task: The task name.
        ws: The finished workspace.
        before: The workspace files just before the agent started.

    Returns:
        changed, out_of_scope, acs_total, acs_traced, red_green, knowledge_step,
        review_findings, knowledge_lines, knowledge_missing_sources, helper_reuse.
    """
    now = _files(ws)
    changed = sorted(p for p in set(before) | set(now) if before.get(p) != now.get(p))
    info = task_info(task)
    new_specs = {p for p in changed if p.startswith("specs/") and p.endswith("/spec.md")}
    trace = _specone_json(["trace"], ws) if new_specs else {}
    acs_total = acs_traced = 0
    for spec in trace.get("specs") or []:
        if isinstance(spec, dict) and spec.get("file") in new_specs:
            acs_total += int(spec.get("total") or 0)
            acs_traced += int(spec.get("tested") or 0)
    states = [
        _json_file(now[p])
        for p in changed
        if p in now and p.endswith("/state.json")  # D0045: in the spec folder
    ]
    findings = 0
    for p in changed:
        if p in now and p.endswith("review.sarif"):
            for run in _json_file(now[p]).get("runs") or []:
                findings += len(run.get("results") or []) if isinstance(run, dict) else 0
    knowledge: set[tuple[str, int]] = set()
    for p in changed:
        if p in now and p.startswith(".specone/knowledge/") and p.endswith(".md"):
            lines = now[p].decode("utf-8", "replace").splitlines()
            for n in added_lines(before.get(p), now[p]):
                if KNOWLEDGE_LINE_RE.search(lines[n - 1]):
                    knowledge.add((p, n))
    missing = 0
    if knowledge:
        issues = _specone_json(["validate"], ws).get("issues") or []
        missing = len(
            {
                (i.get("file"), i.get("line"))
                for i in issues
                if isinstance(i, dict) and i.get("code") == "knowledge_source_missing"
            }
            & knowledge
        )
    return {
        "changed": changed,
        "out_of_scope": out_of_scope(changed, info["scope"]),
        "acs_total": acs_total,
        "acs_traced": acs_traced,
        "red_green": sum(1 for s in states if red_then_green(s)),
        "knowledge_step": sum(1 for s in states if s.get("knowledge")),
        "review_findings": findings,
        "knowledge_lines": len(knowledge),
        "knowledge_missing_sources": missing,
        "helper_reuse": helper_reuse(info["reuse"], before, now),
    }


def score(
    task: str, ws: Path, scratch: Path, before: dict[str, bytes] | None = None
) -> dict[str, Any]:
    """Scores a finished workspace (plan G.2); the workspace is not changed.

    Args:
        task: The task name.
        ws: The agent's workspace.
        scratch: A new folder for the scoring copies.
        before: The workspace files before the run (default: the base app plus setup).
    """
    if before is None:
        base = scratch.with_name(f"{scratch.name}-before")
        VERIFY.prepare(task.split("/")[0], AB_ROOT / "tasks" / task, base, False, hidden=False)
        before = _files(base)
    return {**score_tests(task, ws, scratch), **score_process(task, ws, before)}


# --- agent ---------------------------------------------------------------------------


def _usage_tokens(lines: Sequence[str]) -> int:
    """Input (with cache) plus output tokens from the `result` events."""
    total = 0
    for raw in lines:
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            usage = event.get("usage") or {}
            total += sum(
                int(usage.get(k) or 0)
                for k in (
                    "input_tokens",
                    "output_tokens",
                    "cache_creation_input_tokens",
                    "cache_read_input_tokens",
                )
            )
    return total


SPECONE_PLUGIN_ID = "specone@specone"


def user_settings_path() -> Path:
    """The user's Claude Code settings file (`CLAUDE_CONFIG_DIR` or `~/.claude`)."""
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"


def plugins_off(user_settings: Path) -> str:
    """`--settings` JSON that turns off every plugin the user enabled, and specone.

    Side A must be plain prompting even when the person running the benchmark
    has specone installed in Claude Code; side B gets only the plugin under
    test (`--plugin-dir`). Both sides turn off the same plugins.
    """
    enabled: dict[str, Any] = {}
    try:
        data = json.loads(user_settings.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("enabledPlugins"), dict):
            enabled = data["enabledPlugins"]
    except (OSError, ValueError):
        pass
    off = {name: False for name, on in enabled.items() if on}
    off[SPECONE_PLUGIN_ID] = False
    return json.dumps({"enabledPlugins": dict(sorted(off.items()))})


def side_problem(side: str, lines: Sequence[str]) -> str | None:
    """Says why a run's agent was not the side it should be, from its init event.

    Side A must not load a specone plugin; side B must. A stream with no init
    event (an older agent program, the tests' fake) is not checked.
    """
    for raw in lines:
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        if (
            isinstance(event, dict)
            and event.get("type") == "system"
            and event.get("subtype") == "init"
        ):
            names = {
                (p.get("name") if isinstance(p, dict) else str(p))
                for p in event.get("plugins") or []
            }
            if side == "a" and "specone" in names:
                return "side A loaded the specone plugin, so it is not plain prompting"
            if side == "b" and "specone" not in names:
                return "side B did not load the specone plugin under test"
            return None
    return None


def agent_argv(
    program: str,
    side: str,
    extra: Sequence[str],
    message: str = "<message>",
    session: str | None = None,
    user_settings: Path | None = None,
) -> list[str]:
    """The agent command: installed plugins off on both sides, the plugin only on
    side B; the same tools and budget on both."""
    argv = [
        program,
        "-p",
        message,
        "--output-format",
        "stream-json",
        "--verbose",
        "--permission-mode",
        "acceptEdits",
        "--allowedTools",
        ALLOWED_TOOLS,
        "--settings",
        plugins_off(user_settings or user_settings_path()),
    ]
    if side == "b":
        argv += ["--plugin-dir", str(PLUGIN)]
    argv += list(extra)
    if session:
        argv += ["--resume", session]
    return argv


def make_agent(program: str, side: str, extra: Sequence[str]) -> AgentCall:
    """Builds the call that runs the agent program once and reads its stream."""

    def call(
        message: str, session: str | None, cwd: Path
    ) -> tuple[str | None, str, list[Any], int]:
        try:
            lines = AGENT._stream(agent_argv(program, side, extra, message, session), cwd, None)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as err:
            return session, f"(agent failed: {err})", [], 0
        problem = side_problem(side, lines)
        if problem:
            return session, f"(agent failed: {problem})", [], _usage_tokens(lines)
        found, text, tools = AGENT.parse_stream(lines)
        return found or session, text, tools, _usage_tokens(lines)

    return call


def converse(
    agent: AgentCall,
    first: str,
    answers: dict[str, Any],
    cwd: Path,
    session: str | None,
    max_turns: int,
    log: dict[str, Any],
) -> str | None:
    """Sends one message and answers the agent's questions, at most `max_turns` times."""
    message = first
    for turn in range(max_turns + 1):
        session, text, tools, tokens = agent(message, session, cwd)
        asked = questions(text)
        log["tools"] += [tuple(t) for t in tools]
        log["questions"] += len(asked)
        log["extra_questions"] += sum(1 for q in asked if not expected_question(q, log["rules"]))
        log["tokens"] += tokens
        if text.startswith("(agent failed"):
            log["error"] = text
            return session
        if not asked or turn == max_turns:
            return session
        message = answer_for(asked, answers)
    return session


def b_messages(task: str, prompt: str) -> list[str]:
    """Side B's messages: the task's `b_steps` with `{prompt}` filled in."""
    return [step.replace("{prompt}", prompt) for step in task_info(task)["b_steps"]]


def run_once(task: str, side: str, agent: AgentCall, max_turns: int, tmp: Path) -> dict[str, Any]:
    """One run of one task on one side, scored."""
    app = task.split("/")[0]
    task_dir = AB_ROOT / "tasks" / task
    prompt = (task_dir / "task.md").read_text(encoding="utf-8").strip()
    ws = tmp / app
    problems = prepare_workspace(task, ws, specone=side == "b")
    before = _files(ws)
    answers = load_answers(task_dir / "answers.toml")
    log: dict[str, Any] = {
        "tools": [],
        "questions": 0,
        "extra_questions": 0,
        "tokens": 0,
        "error": "setup failed: " + "; ".join(problems) if problems else None,
        "rules": answers,
    }
    start = time.monotonic()
    if side == "a":
        plain = {"default": A_DEFAULT_ANSWER, "answer": []}
        converse(agent, prompt, plain, ws, None, max_turns, log)
    else:
        session = None
        for message in b_messages(task, prompt):
            if log["error"] is not None:
                break
            session = converse(agent, message, answers, ws, session, max_turns, log)
    seconds = round(time.monotonic() - start, 2)
    scores = score(task, ws, tmp / "score", before)
    if log["error"] is not None:
        # An agent that did not complete the task has no valid hidden-test
        # score. Preserve the run error, but do not score the untouched app.
        scores.update(hidden_passed=0, hidden_total=0, regressions=0)
    return {
        "task": task,
        "type": task_info(task)["type"],
        "side": side,
        **scores,
        "rework_loops": rework_loops(log["tools"]),
        "questions": log["questions"],
        "extra_questions": log["extra_questions"],
        "fresh_agents": fresh_agents(log["tools"]),
        "tokens": log["tokens"],
        "seconds": seconds,
        "error": log["error"],
    }


# --- report --------------------------------------------------------------------------

SUMS = (
    "regressions",
    "rework_loops",
    "questions",
    "extra_questions",
    "fresh_agents",
    "tokens",
    "acs_total",
    "acs_traced",
    "red_green",
    "knowledge_step",
    "review_findings",
    "knowledge_lines",
    "knowledge_missing_sources",
)


def summarize(runs: Sequence[dict[str, Any]], side: str) -> dict[str, Any] | None:
    """Sums one side's runs; None when the side did not run."""
    mine = [r for r in runs if r["side"] == side]
    if not mine:
        return None
    total = sum(r["hidden_total"] for r in mine)
    reuse = [r["helper_reuse"] for r in mine if r.get("helper_reuse") is not None]
    return {
        "runs": len(mine),
        "valid_runs": sum(1 for r in mine if not r["error"]),
        "hidden_pass_rate": round(sum(r["hidden_passed"] for r in mine) / total, 4)
        if total
        else None,
        "full_suite_runs": sum(
            1 for r in mine if r["hidden_total"] and r["hidden_passed"] == r["hidden_total"]
        ),
        **{key: sum(int(r.get(key) or 0) for r in mine) for key in SUMS},
        "out_of_scope": sum(len(r["out_of_scope"]) for r in mine),
        "helper_reuse": f"{sum(reuse)}/{len(reuse)}",
        "seconds": round(sum(r["seconds"] for r in mine), 1),
        "errors": sum(1 for r in mine if r["error"]),
    }


def gate(a: dict[str, Any] | None, b: dict[str, Any] | None) -> dict[str, Any]:
    """The gate (D0030).

    B must pass more hidden tests than A, with no more regressions and no more
    out-of-scope changes. `met` is None when a side is missing.
    """
    if a is None or b is None:
        return {"met": None, "reason": "needs both sides"}
    if (
        a.get("errors", 0)
        or b.get("errors", 0)
        or a.get("valid_runs", 1) == 0
        or b.get("valid_runs", 1) == 0
    ):
        return {"met": None, "reason": "agent errors; incomplete runs must be rerun"}
    reasons = []
    if not b["hidden_pass_rate"] > a["hidden_pass_rate"]:
        reasons.append(
            f"B pass rate {b['hidden_pass_rate']:.0%} not above A {a['hidden_pass_rate']:.0%}"
        )
    if b["regressions"] > a["regressions"]:
        reasons.append(f"B regressions {b['regressions']} > A {a['regressions']}")
    if b["out_of_scope"] > a["out_of_scope"]:
        reasons.append(f"B out-of-scope {b['out_of_scope']} > A {a['out_of_scope']}")
    return {
        "met": not reasons,
        "reason": "; ".join(reasons) or "B better, no more harm",
    }


def _rate(runs: Sequence[dict[str, Any]], side: str, key: str, value: str) -> str:
    """Hidden pass rate of the runs where `key == value` on one side, or '-'."""
    mine = [r for r in runs if r["side"] == side and r[key] == value]
    total = sum(r["hidden_total"] for r in mine)
    return f"{sum(r['hidden_passed'] for r in mine) / total:.0%}" if total else "-"


def markdown(
    runs: Sequence[dict[str, Any]],
    summary: dict[str, Any],
    verdict: dict[str, Any],
    command: str,
) -> str:
    """The `docs/research/ab-results.md` text, losses included."""

    def cell(side: str, key: str) -> str:
        s = summary.get(side)
        if s is None:
            return "-"
        if key == "hidden_pass_rate" and s[key] is None:
            return "-"
        return f"{s[key]:.0%}" if key == "hidden_pass_rate" else str(s[key])

    rows = [
        ("Hidden-test pass rate", "hidden_pass_rate"),
        ("Runs passing every hidden test", "full_suite_runs"),
        ("Regressions", "regressions"),
        ("Out-of-scope changes", "out_of_scope"),
        ("ACs in the run's specs", "acs_total"),
        ("ACs traced to a test", "acs_traced"),
        ("Specs with red then green recorded", "red_green"),
        ("Knowledge step recorded", "knowledge_step"),
        ("Review findings", "review_findings"),
        ("Knowledge lines added", "knowledge_lines"),
        ("Knowledge lines with a missing source", "knowledge_missing_sources"),
        ("Helper reused (series, inconsistent)", "helper_reuse"),
        ("Questions", "questions"),
        ("Questions no script expects", "extra_questions"),
        ("Fresh agents started", "fresh_agents"),
        ("Rework loops", "rework_loops"),
        ("Tokens", "tokens"),
        ("Time (s)", "seconds"),
        ("Agent errors", "errors"),
        ("Runs", "runs"),
    ]
    met = {True: "met", False: "not met", None: "not judged"}[verdict["met"]]
    types = sorted({r["type"] for r in runs})
    lines = [
        "# A/B benchmark results (QA-MASS-AC06, D0030)",
        "",
        f"Run on {_dt.date.today().isoformat()} with `{command}`. A = plain prompt, "
        "B = specone (`/specone:spec`, or the task's own steps). Generated by "
        "`evals/ab/runner.py`.",
        "",
        f"**Gate (D0030): {met}** ({verdict['reason']}).",
        "",
        "| Metric | A (plain) | B (specone) |",
        "|---|---|---|",
        *(f"| {label} | {cell('a', key)} | {cell('b', key)} |" for label, key in rows),
        "",
        "## Hidden-test pass rate by task type",
        "",
        "| Type | A | B |",
        "|---|---|---|",
        *(
            f"| {t} | {_rate(runs, 'a', 'type', t)} | {_rate(runs, 'b', 'type', t)} |"
            for t in types
        ),
        "",
        "## Per run",
        "",
        "| Task | Side | Hidden passed | Regressions | Out of scope | ACs traced | Red/green "
        "| Questions (extra) | Agents | Tokens | Time (s) | Error |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in sorted(runs, key=lambda r: (r["task"], r["side"])):
        hidden = "-" if r["error"] else f"{r['hidden_passed']}/{r['hidden_total']}"
        lines.append(
            f"| {r['task']} | {r['side'].upper()} | {hidden} | "
            f"{r['regressions']} | {', '.join(r['out_of_scope']) or '-'} | "
            f"{r['acs_traced']}/{r['acs_total']} | {r['red_green']} | "
            f"{r['questions']} ({r['extra_questions']}) | {r['fresh_agents']} | {r['tokens']} | "
            f"{r['seconds']} | {r['error'] or '-'} |"
        )
    tasks = sorted({r["task"] for r in runs})
    losses = [t for t in tasks if _task_rate(runs, t, "b") < _task_rate(runs, t, "a")]
    lines += [
        "",
        "## Tasks where specone lost",
        "",
        *(f"- {t}" for t in losses or ["none"]),
        "",
    ]
    return "\n".join(lines)


def _task_rate(runs: Sequence[dict[str, Any]], task: str, side: str) -> float:
    """Hidden pass rate of one task on one side (0 when it did not run)."""
    mine = [r for r in runs if r["task"] == task and r["side"] == side]
    total = sum(r["hidden_total"] for r in mine)
    return sum(r["hidden_passed"] for r in mine) / total if total else 0.0


def plan(
    tasks: Sequence[str],
    sides: Sequence[str],
    runs: int,
    program: str,
    extra: Sequence[str],
) -> dict[str, Any]:
    """What a live run would start: runs and minimum agent calls per side, and the commands."""
    calls = {
        "a": len(tasks) * runs,
        "b": sum(len(task_info(t)["b_steps"]) for t in tasks) * runs,
    }
    per_side = {s: {"runs": len(tasks) * runs, "calls_min": calls[s]} for s in sides}
    types: dict[str, int] = {}
    for t in tasks:
        kind = task_info(t)["type"]
        types[kind] = types.get(kind, 0) + 1
    return {
        "tasks": list(tasks),
        "types": dict(sorted(types.items())),
        "sides": list(sides),
        "runs_per_side": runs,
        "per_side": per_side,
        "agent_runs": sum(p["runs"] for p in per_side.values()),
        "agent_calls_min": sum(p["calls_min"] for p in per_side.values()),
        "commands": {s: agent_argv(program, s, extra) for s in ("a", "b")},
    }


def run_all(
    tasks: Sequence[str],
    sides: Sequence[str],
    runs: int,
    jobs: int,
    agents: dict[str, AgentCall],
    max_turns: int,
) -> list[dict[str, Any]]:
    """Every task x side x run, `jobs` at a time, each in its own temp folder."""
    work = [(t, s, n) for t in tasks for s in sides for n in range(runs)]

    def one(item: tuple[str, str, int]) -> dict[str, Any]:
        task, side, _ = item
        with tempfile.TemporaryDirectory(prefix="specone-ab-") as tmp:
            return run_once(task, side, agents[side], max_turns, Path(tmp))

    with ThreadPoolExecutor(max_workers=max(jobs, 1)) as pool:
        return list(pool.map(one, work))


def main(argv: Sequence[str] | None = None) -> int:
    """Prints the plan, or with `--yes` runs the benchmark and writes the report.

    Args:
        argv: The arguments (default `sys.argv[1:]`).

    Returns:
        0 plan or gate met / not judged, 1 gate not met, 2 usage error.
    """
    parser = argparse.ArgumentParser(description="A/B benchmark (QA-MASS-AC06, plan G).")
    parser.add_argument("--task", action="append", default=[], help="app/nn-slug (repeat)")
    parser.add_argument("--type", action="append", default=[], help="task type (repeat)")
    parser.add_argument("--side", action="append", choices=("a", "b"), default=[])
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS)
    parser.add_argument("--jobs", type=int, default=1, help="runs at the same time")
    parser.add_argument("--agent-cmd", default="claude")
    parser.add_argument("--agent-arg", action="append", default=[])
    parser.add_argument("--max-turns", type=int, default=DEFAULT_MAX_TURNS)
    parser.add_argument("--yes", action="store_true", help="start the paid agent runs")
    parser.add_argument("--dry-run", action="store_true", help="only print the plan (default)")
    parser.add_argument("--report", default=str(REPORT), help="markdown report path")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)
    if args.runs < 1 or args.jobs < 1:
        print("error: --runs and --jobs must be 1 or more", file=sys.stderr)
        return 2
    try:
        tasks = list_tasks(args.task, args.type)
    except ValueError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    sides = sorted(set(args.side or ["a", "b"]))
    the_plan = plan(tasks, sides, args.runs, args.agent_cmd, args.agent_arg)
    if args.dry_run or not args.yes:
        if args.json:
            print(
                json.dumps(
                    {
                        "schema": SCHEMA,
                        "ok": True,
                        "dry_run": True,
                        "plan": the_plan,
                        "runs": [],
                        "summary": {"a": None, "b": None},
                        "gate": {"met": None, "reason": "dry run"},
                    },
                    indent=2,
                )
            )
        else:
            print(
                f"dry run: {len(tasks)} task(s) x {len(sides)} side(s) x {args.runs} run(s) = "
                f"{the_plan['agent_runs']} agent run(s), at least "
                f"{the_plan['agent_calls_min']} agent call(s)"
            )
            types = ", ".join(f"{k} {v}" for k, v in the_plan["types"].items())
            print(f"task types: {types}")
            for side in sides:
                p = the_plan["per_side"][side]
                print(
                    f"side {side.upper()}: {p['runs']} run(s), at least {p['calls_min']} call(s): "
                    f"{shlex.join(the_plan['commands'][side])}"
                )
            print("nothing started; add --yes to start the paid agent runs")
        return 0
    agents = {s: make_agent(args.agent_cmd, s, args.agent_arg) for s in sides}
    results = run_all(tasks, sides, args.runs, args.jobs, agents, args.max_turns)
    summary = {s: summarize(results, s) for s in ("a", "b")}
    verdict = gate(summary["a"], summary["b"])
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    command = shlex.join([args.agent_cmd, *args.agent_arg])
    report_path.write_text(markdown(results, summary, verdict, command), encoding="utf-8")
    if args.json:
        print(
            json.dumps(
                {
                    "schema": SCHEMA,
                    "ok": verdict["met"] is not False,
                    "dry_run": False,
                    "plan": the_plan,
                    "runs": results,
                    "summary": summary,
                    "gate": verdict,
                },
                indent=2,
            )
        )
    else:
        for side in sides:
            s = summary[side] or {}
            print(
                f"side {side.upper()}: hidden {s['hidden_pass_rate']:.0%}, regressions "
                f"{s['regressions']}, out of scope {s['out_of_scope']}, tokens {s['tokens']}"
            )
        print(f"gate (D0030): {verdict['met']} ({verdict['reason']}); report: {report_path}")
    return 1 if verdict["met"] is False else 0


if __name__ == "__main__":
    sys.exit(main())
