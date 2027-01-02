"""`specone upgrade`: updates specone the way it was installed (UPGRADE-CMD).

It plans fixed argument lists, then runs them; when it is not sure, it refuses
before anything runs. (`upgrade.py` updates old state files.)
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from specone import __version__, secrets, update
from specone.command import Result, Subparsers, add_command
from specone.project import Project

SCHEMA = "specone.upgrade/1"
PACKAGE = Path(__file__).resolve().parent
CLI = PACKAGE.parents[1] / "bin" / "specone"
WINDOWS = os.name == "nt"
FETCH_S = 10
COMMAND_TIMEOUT_S: float = 600
MARK = f"SPECONE_UPGRADE_{os.getpid()}"
DOCS = "https://visieai.github.io/specone/install/#upgrade"

Command = tuple[str, ...]
# The only text from the network that enters a command.
TAG_RE = re.compile(r"v[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}")
REPO_RE = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)visieai/specone(?:\.git)?/?",
    re.IGNORECASE,
)
PATH_RE = re.compile(r"[\w.@+][\w.@+/ -]*")
PLAIN_RE = re.compile(r"[\w.@+:/=-]+")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]")
MARKET: Command = ("claude", "plugin", "marketplace", "update", "specone")
PLUGIN_UPDATE: Command = ("claude", "plugin", "update", "specone@specone")
INIT = "run `{}init` once in each project"
UNREADABLE = "the answer of `claude plugin` cannot be read"
UNPIN = (
    "claude plugin marketplace remove specone",
    "/plugin install specone --marketplace visieai/specone#dist",
)
# The file each tool keeps in its environment.
VENV_TOOLS = {"uv": "uv-receipt.toml", "pipx": "pipx_metadata.json"}


@dataclass(frozen=True)
class Plan:
    """What `specone upgrade` will do."""

    install: str
    commands: tuple[Command, ...] = ()
    left: tuple[str, ...] = ()  # what the person does afterwards
    cwd: Path = PACKAGE
    newest: bool = False
    refusal: str | None = None  # why nothing is run
    by_hand: tuple[str, ...] = ()  # shown with a refusal instead of `commands`

    def shown(self) -> list[str]:
        """The commands as a person types them."""
        return list(self.by_hand) or [shown(command) for command in self.commands]


def register(subparsers: Subparsers) -> None:
    """Adds `specone upgrade [--dry-run]`."""
    parser = add_command(
        subparsers,
        "upgrade",
        "update specone to the latest release the way it was installed (human-only)",
        needs_config=False,
    )
    parser.add_argument("--dry-run", action="store_true", help="print the commands; change nothing")
    parser.set_defaults(run=run)


def shown(command: Sequence[str]) -> str:
    """A command line for sh; on Windows for PowerShell and cmd.exe (not Git Bash)."""
    words = [w if PLAIN_RE.fullmatch(w) else f'"{w}"' for w in command]
    start = re.match(r"[A-Za-z]:\\|\\\\", command[0]) if WINDOWS else None
    if start:  # PowerShell reads a quote at the start of the line as text
        path = command[0][start.end() :]
        plain = PLAIN_RE.fullmatch(path.replace("\\", "/"))
        words[0] = start.group() + (path if plain else f'"{path}"')
    return " ".join(words)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone upgrade` (UPGRADE-CMD-AC01 to AC04)."""
    # For every tool started here and what it starts; the second is for cmd.exe.
    os.environ |= {
        "PATH": _outside(project, os.environ.get("PATH", "")),
        "NODEFAULTCURRENTDIRECTORYINEXEPATH": "1",
    }
    os.environ |= {"GIT_TERMINAL_PROMPT": "0", MARK: "1"}
    tag, cause = update.fetch_latest(FETCH_S, FETCH_S)
    latest = tag[1:] if tag is not None and TAG_RE.fullmatch(tag) else None
    plan = make_plan(project, latest)
    if latest is None and plan.refusal is None:
        why = "the latest release on GitHub is not named vX.Y.Z"
        if tag is None:
            why = f"GitHub gave no answer ({update.CAUSES[cause]})"
        plan = replace(plan, refusal=why)
    note = None
    if (
        WINDOWS
        and plan.install in (*VENV_TOOLS, "pip")
        and not plan.newest
        and plan.refusal is None
    ):
        note = "Windows cannot replace a running program; run the command yourself"
        if not args.dry_run:
            plan = replace(plan, refusal=note)
    commands = plan.shown()

    def result(status: str, reason: str | None, left: Sequence[str], *text: str) -> Result:
        data: dict[str, Any] = {"install": plan.install, "current": __version__, "latest": latest}
        data |= {"commands": commands, "status": status, "reason": reason, "left": [*left]}
        return Result(SCHEMA, data, int(status in ("refused", "failed")), "\n".join(text))

    if plan.newest:
        return result("newest", None, (), f"specone {__version__} is the newest release")
    head = f"install: {plan.install}\ncurrent: {__version__}\nlatest: {latest or 'unknown'}"
    if plan.refusal is not None:
        text = (f"nothing was changed: {plan.refusal}", *_list("run by hand:", commands))
        return result("refused", plan.refusal, (), head, *text, f"see {DOCS}")
    head = "\n".join((head, *_list("commands:", commands)))
    left = _list("left to do:", plan.left)
    if args.dry_run:
        text = (*left, *([note] if note else ()), "dry run: nothing was run")
        return result("dry_run", note, plan.left, head, *text)
    if not getattr(args, "json", False):
        print(head, flush=True)
    # A command may replace specone's own files: import nothing after the first one.
    for index, command in enumerate(plan.commands):
        if failure := run_command(command, plan.cwd):
            rest = commands[index + 1 :]
            reason = f"`{commands[index]}` failed: {failure}"
            return result("failed", reason, rest, reason, *_list("not run:", rest))
    return result("upgraded", None, plan.left, "done", *left)


def _list(title: str, items: Sequence[str]) -> list[str]:
    return [title, *(f"  {item}" for item in items)] if items else []


def run_command(command: Sequence[str], cwd: Path) -> str | None:
    """Runs one command with no shell and no input; returns how it failed (AC02).

    Its output goes to a file, since a process left behind can hold a pipe open.
    """
    from specone.workflow import _kill_group

    program = secrets.find_program(command[0])
    if program is None:
        return "could not start"
    with tempfile.TemporaryFile() as out:
        try:
            process = subprocess.Popen(  # noqa: S603 - fixed arguments, no shell
                [program, *command[1:]],
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                start_new_session=not WINDOWS,
            )
        except (OSError, ValueError):
            return "could not start"
        try:
            code = process.wait(COMMAND_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            code = None
        finally:  # also on Ctrl-C
            if process.poll() is None:
                _kill_group(process, f"{MARK}=1")
                process.wait()
        if code == 0:
            return None
        out.seek(max(0, out.seek(0, os.SEEK_END) - 1_000_000))
        text = CONTROL_RE.sub("", out.read().decode("utf-8", errors="replace"))
    masked = str(secrets.mask_secret_values(text)).strip()[-4000:]
    how = "timed out" if code is None else f"exit code {code}"
    return f"{how}\n{masked}".strip()


def _outside(project: Project, path: str) -> str:
    """A PATH without relative entries and those inside the project or its git tree (AC03)."""
    here, home = project.root.resolve(), Path.home().resolve()
    tops = [p for p in (here, *here.parents) if p == here or (p / ".git").exists()]
    tops = [p for p in tops if not home.is_relative_to(p)]

    def ours(entry: str) -> bool:
        return any(q.is_relative_to(p) for q in (Path(entry), Path(entry).resolve()) for p in tops)

    return os.pathsep.join(e for e in path.split(os.pathsep) if os.path.isabs(e) and not ours(e))


def _missing(name: str, project: Project) -> str | None:
    found = secrets.find_program(name)
    if found and _outside(project, found):  # not a link into the project
        return None
    return f"`{name}` was not found on PATH outside this project and its repository"


def make_plan(project: Project, latest: str | None) -> Plan:
    """Finds the install type and plans the upgrade (AC01, AC03)."""
    if update.in_plugin(CLI, os.environ):
        return _plugin(project, latest)
    folder = _submodule_folder(project.root)
    tool = None if folder else _venv_tool() or _pip_tool()
    if _reached(__version__, latest):
        return Plan("submodule" if folder else tool or "unknown", newest=True)
    if folder:
        return _submodule(project, folder)
    if tool:
        return _venv(project, tool, latest or "X.Y.Z")
    return Plan("unknown", refusal="how specone was installed is not known")


def _reached(version: object, latest: str | None) -> bool:
    """Whether a version is the latest or higher."""
    have, new = update.parse(version), update.parse(latest)
    return bool(have and new and have >= new)


def _claude_rows(root: Path, *words: str) -> list[dict[str, Any]] | None:
    """The rows of a `claude plugin` list, or None when unreadable."""
    program = secrets.find_program("claude")
    done = secrets.run_quietly([program, "plugin", *words, "--json"], root) if program else None
    if done is None or done[0] != 0:
        return None
    try:
        rows = json.loads(done[1])
    except (ValueError, RecursionError):
        return None
    return rows if isinstance(rows, list) and all(isinstance(r, dict) for r in rows) else None


def _same_folder(path: object, root: Path) -> bool:
    absolute = isinstance(path, str) and os.path.isabs(path)
    return absolute and Path(str(path)).resolve() == root.resolve()


def _plugin(project: Project, latest: str | None) -> Plan:
    plan = Plan(
        "plugin",
        (MARKET, PLUGIN_UPDATE),
        ("restart Claude Code", INIT.format("/specone:")),
        project.root,
    )
    if why := _missing("claude", project):
        return replace(plan, refusal=why)
    rows = _claude_rows(project.root, "list")
    if rows is None:
        return replace(plan, refusal=UNREADABLE)
    versions = {
        scope: row.get("version")
        for scope in ("user", "project", "local")
        for row in rows
        if row.get("id") == "specone@specone" and row.get("scope") == scope
        if scope == "user" or _same_folder(row.get("projectPath"), project.root)
    }
    if _reached(__version__, latest) and all(_reached(v, latest) for v in versions.values()):
        return replace(plan, newest=True)
    if not versions:
        return replace(plan, refusal="Claude Code lists no specone install for you or this project")
    plan = replace(plan, commands=(MARKET, *((*PLUGIN_UPDATE, "--scope", s) for s in versions)))
    markets = _claude_rows(project.root, "marketplace", "list")
    if markets is None:
        return replace(plan, refusal=UNREADABLE)
    found = [row for row in markets if row.get("name") == "specone"]
    source = found[0] if len(found) == 1 else {}
    why = "the plugin's marketplace is not `visieai/specone#dist`"
    if (source.get("source"), source.get("repo")) == ("github", "visieai/specone"):
        ref = str(source.get("ref"))
        if ref == "dist":
            return plan
        if TAG_RE.fullmatch(ref.removeprefix("dist-")):
            why = f"the plugin is pinned to `#{ref}`"
    return replace(plan, refusal=why, by_hand=UNPIN)


def _venv_tool() -> str | None:
    """The tool whose `specone` environment holds the running package, or None."""
    prefix = Path(sys.prefix).resolve()
    if prefix.name != "specone":  # added to another tool's environment
        return None
    found = [tool for tool, name in VENV_TOOLS.items() if (prefix / name).is_file()]
    return found[0] if len(found) == 1 and PACKAGE.is_relative_to(prefix) else None


def _pip_tool() -> str | None:
    """`pip` when pip installed the running package in a virtual environment (AC06)."""
    prefix = Path(sys.prefix).resolve()
    if sys.prefix == sys.base_prefix or not PACKAGE.is_relative_to(prefix):
        return None
    if any((prefix / name).is_file() for name in VENV_TOOLS.values()):
        return None  # another uv or pipx tool's environment; pipx installs with pip too
    return "pip" if _metadata("INSTALLER").strip() == "pip" else None


def _metadata(name: str) -> str:
    """A file of the running package's metadata folder, or an empty text."""
    try:
        dists = importlib.metadata.distributions(name="specone", path=[str(PACKAGE.parent)])
        return next(iter(dists)).read_text(name) or ""
    except (StopIteration, OSError, ValueError):
        return ""


def _revision() -> str | None:
    """The git revision installed from our repo, or None (PEP 610)."""
    try:
        data = json.loads(_metadata("direct_url.json") or "null")
        ours = data["subdirectory"] == "plugin/cli" and REPO_RE.fullmatch(data["url"])
        return str(data["vcs_info"]["requested_revision"]) if ours else None
    except (ValueError, TypeError, KeyError, RecursionError):
        return None


def _no_pip(project: Project) -> str | None:
    """Why the environment's pip is not run, or None (AC06)."""
    if not _outside(project, str(Path(sys.prefix).resolve())):
        return "specone runs from an environment inside this project or its repository"
    if not (PACKAGE.parent / "pip").is_dir():
        return "specone's environment has no `pip`"
    return None


def _venv(project: Project, tool: str, latest: str) -> Plan:
    revision = _revision()
    ref = "dist" if tool == "pip" and revision == "dist" else f"v{latest}"
    source = f"git+https://github.com/visieai/specone.git@{ref}#subdirectory=plugin/cli"
    words = ("uv", "tool") if tool == "uv" else ("pipx",)
    install: Command = (*words, "install", "--force", source)
    if tool == "pip":  # AC06: the environment's own Python, without the current folder
        install = (sys.executable, "-I", "-m", "pip", "install", "--upgrade", source)
    plan = Plan(
        tool,
        (install,),
        (INIT.format("specone "),),
        # The project's uv or Python settings must not apply.
        Path.home(),
    )
    why = _no_pip(project) if tool == "pip" else _missing(tool, project)
    if revision == "dist" and tool != "pip":
        plan = replace(plan, commands=((*words, "upgrade", "specone"),))
    elif revision != "dist" and not TAG_RE.fullmatch(revision or ""):
        why = f"this {tool} install is not from a release tag or `dist` of visieai/specone"
    return replace(plan, refusal=why)


def _submodule_folder(root: Path) -> Path | None:
    """The submodule that holds the running package, or None (also for an odd path)."""
    from specone.init import submodule_cli

    if submodule_cli(root) != CLI:
        return None
    folder = PACKAGE.parents[3]
    plain = PATH_RE.fullmatch(folder.relative_to(root.resolve()).as_posix())
    return folder if plain else None


def _config(folder: Path, *args: str) -> dict[str, str]:
    """Git config, the last value of each key; empty when git fails."""
    text = os.fsdecode(secrets.git(folder, "config", *args, "--null", "--list") or b"")
    return {key: value for key, _, value in (e.partition("\n") for e in text.split("\0")) if key}


def _submodule(project: Project, folder: Path) -> Plan:
    root = project.root.resolve()
    rel = folder.relative_to(root).as_posix()
    commit = shown(("git", "add", rel)) + ' && git commit -m "chore: update specone"'
    return Plan(
        "submodule",
        (("git", "submodule", "update", "--remote", "--", rel),),
        (f"check and commit it: `{commit}`", INIT.format(".specone/bin/specone ")),
        root,
        refusal=_missing("git", project) or _submodule_problem(root, folder, rel),
    )


def _submodule_problem(root: Path, folder: Path, rel: str) -> str | None:
    """Why the submodule is not updated, or None (UPGRADE-CMD-AC03)."""
    listed = _config(root, "-f", ".gitmodules")
    keys = [
        key.removesuffix("path")
        for key, value in listed.items()
        if re.fullmatch(r"(?s)submodule\..+\.path", key) and value.rstrip("/") == rel
    ]
    top = secrets.git_text(folder, "rev-parse", "--show-toplevel")
    if len(keys) != 1 or not _same_folder(top, folder):
        return f"git does not know {rel} as one submodule"
    used, key = listed | _config(root), keys[0]  # the clone's own config wins
    if used.get(f"{key}update", "checkout") != "checkout":
        return "git's `update` setting keeps the submodule from following `dist`"
    # What git fetches: the remote its branch names, with `insteadOf` applied.
    branch = secrets.git_text(folder, "symbolic-ref", "--quiet", "HEAD")  # None: detached
    name = (branch or "").removeprefix("refs/heads/")
    remote = _config(folder).get(f"branch.{name}.remote", "origin") if name else "origin"
    lines = (secrets.git_text(folder, "remote", "-v") or "").splitlines()
    urls = [
        line.split()[1] for line in lines if line.startswith(f"{remote}\t") and "(fetch)" in line
    ]
    good = len(urls) == 1 and all(map(REPO_RE.fullmatch, (*urls, used.get(f"{key}url", ""))))
    if not good or used.get(f"{key}branch") != "dist":
        return "the submodule does not follow the `dist` branch of visieai/specone"
    if secrets.git(folder, "status", "--porcelain", "--untracked-files=normal") != b"":
        return "the submodule has changed or untracked files"
    head = secrets.git_text(folder, "rev-parse", "HEAD")
    row = secrets.git_text(root, "ls-files", "-s", "--", rel) or ""
    if not row.startswith(f"160000 {head} 0\t"):
        return "the submodule is at another commit than the one the project records"
    return None
