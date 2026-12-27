"""Project root and config (spec: CLI-PROJECT).

The project root is the nearest folder, from the current folder upward, that
holds `.specone/config.toml`. `--root` is used as given, with no upward search.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from specone.command import SpeconeError, UsageError
from specone.secrets import find_project

if TYPE_CHECKING:
    from specone.spec import Spec

CONFIG_PATH = Path(".specone") / "config.toml"
DEFAULT_CONFIG: dict[str, Any] = {"specs_dir": "specs/features"}


@dataclass(frozen=True)
class Project:
    """The project a command works on.

    Attributes:
        root: The absolute, resolved project root.
        config: `DEFAULT_CONFIG` merged with the config file (the file wins).
        has_config: Whether `.specone/config.toml` exists.
    """

    root: Path
    config: dict[str, Any]
    has_config: bool

    @property
    def specs_dir(self) -> Path:
        """The folder that holds the feature specs."""
        return self.root / str(self.config["specs_dir"])


def find_root(start: Path) -> Path | None:
    """Finds the nearest folder, from `start` upward, that holds the config.

    Args:
        start: The folder to start from.

    Returns:
        The resolved project root, or None when no folder holds the config.
    """
    found = find_project(start.resolve())  # the one upward search (SECRET-LIST)
    return found.resolve() if found is not None else None


def load_toml(text: str) -> dict[str, Any]:
    """Parses TOML text like `tomllib.loads` (STATE-SIZE-AC07, WAIVER-STORE-AC04).

    Raises:
        ValueError: When the text is not TOML (`tomllib.TOMLDecodeError`) or
            is nested too deeply for Python's recursion limit.
    """
    try:
        return tomllib.loads(text)
    except RecursionError as err:
        raise ValueError("nested too deeply") from err


def load_config(path: Path) -> dict[str, Any]:
    """Loads a config file and merges it over `DEFAULT_CONFIG`.

    Args:
        path: The path of `.specone/config.toml`.

    Returns:
        The merged config.

    Raises:
        SpeconeError: (exit 1) when the file cannot be read, is not valid TOML,
            `specs_dir` is not a string or points outside the project root, or
            an `[[apps]]` `test_spec` is not a string containing `{id}`, or
            an `[[apps]]` `clean_run` is not a boolean.
    """
    try:
        with path.open("rb") as handle:
            # INPUT-ROBUST-AC01: a leading UTF-8 BOM is read as if it were absent.
            loaded = load_toml(handle.read().decode("utf-8-sig"))
    except UnicodeDecodeError as err:  # STATE-SIZE-AC07: same form as invalid TOML
        raise SpeconeError(
            f"invalid TOML in {path}: not valid UTF-8 (byte {err.start}); save the file as UTF-8"
        ) from err
    except ValueError as err:  # tomllib.TOMLDecodeError, or too deep (load_toml)
        raise SpeconeError(f"invalid TOML in {path}: {err}") from err
    except OSError as err:
        raise SpeconeError(f"cannot read {path}: {err.strerror}") from err
    config: dict[str, Any] = {**DEFAULT_CONFIG, **loaded}
    specs_dir = config["specs_dir"]
    if not isinstance(specs_dir, str):
        raise SpeconeError(f"{path}: specs_dir must be a string")
    root = path.resolve().parent.parent
    if not (root / specs_dir).resolve().is_relative_to(root):
        raise SpeconeError(f"{path}: specs_dir {specs_dir!r} is outside the project root")
    apps = config.get("apps")
    for app in apps if isinstance(apps, list) else []:
        value = app.get("test_spec") if isinstance(app, dict) else None
        if value is not None and not (isinstance(value, str) and "{id}" in value):
            # RUN-SCOPE-AC05: the spec ID must have a place in the command.
            raise SpeconeError(f"{path}: [[apps]] test_spec must be a string containing {{id}}")
        clean = app.get("clean_run") if isinstance(app, dict) else None
        if clean is not None and not isinstance(clean, bool):
            # CLEAN-RUN-AC03: the clean checkout is opted into with true or false only.
            raise SpeconeError(f"{path}: [[apps]] clean_run must be true or false")
    return config


def load_project(root: str | None, *, need_config: bool = True, cwd: Path | None = None) -> Project:
    """Finds the project root and loads its config.

    Args:
        root: The `--root` value, or None to search upward from `cwd`.
        need_config: Whether the command needs `.specone/config.toml`.
        cwd: The folder to start from. Defaults to the current folder.

    Returns:
        The project.

    Raises:
        UsageError: When `root` is not a folder, or the config is needed but
            not found.
        SpeconeError: When the config file is invalid (see `load_config`).
    """
    base = (cwd if cwd is not None else Path.cwd()).resolve()
    if root is not None:
        folder = (base / root).resolve()
        if not folder.is_dir():
            raise UsageError(f"--root is not a folder: {root}")
        found: Path | None = folder if (folder / CONFIG_PATH).is_file() else None
        start = folder
    else:
        found = find_root(base)
        start = base
    if found is None:
        bare = Project(root=start, config=dict(DEFAULT_CONFIG), has_config=False)
        if need_config:
            # COMMAND-CONSISTENCY-AC03: the spec skill sets specone up on first use.
            raise UsageError(
                f"no {CONFIG_PATH.as_posix()} found in {start}"
                + ("" if root is not None else " or any parent folder")
                + f"; start with {skill_ref(bare, 'spec')} <idea>, "
                "or `specone init` in a terminal"
            )
        return bare
    return Project(root=found, config=load_config(found / CONFIG_PATH), has_config=True)


def skill_ref(project: Project, name: str) -> str:
    """Names a specone command the way this project's AI tools see it.

    Placed Claude Code skills (`.claude/skills/specone-<name>`) run as
    `/specone-<name>`; when only another tool's skill folder exists (any
    `tools.TOOLS` folder, such as `.agents/skills/`), hints name that skill;
    else the plugin command.

    Args:
        project: The project.
        name: The command name, for example `spec`.

    Returns:
        `/specone-<name>`, `the skill specone-<name>` or `/specone:<name>`.
    """
    from specone.tools import SKILL_FOLDERS  # lazy: tools imports this module

    skill = f"specone-{name}"
    if (project.root / ".claude" / "skills" / skill).is_dir():
        return f"/{skill}"
    folders = SKILL_FOLDERS - {".claude/skills"}
    if any((project.root / folder / skill).is_dir() for folder in sorted(folders)):
        return f"the skill {skill}"
    return f"/specone:{name}"


# Shared by workflow and validate (FIX-DEPS-INIT-AC06); not a command module.
def app_for(project: Project, spec: Spec) -> dict[str, Any] | None:
    """Finds the `[[apps]]` entry of a spec.

    Args:
        project: The project.
        spec: The spec.

    Returns:
        The first app named by the spec's `app` field; with no `app` field and
        exactly one app configured, that app; else None.
    """
    apps = (
        [a for a in project.config.get("apps", []) if isinstance(a, dict)]
        if isinstance(project.config.get("apps"), list)
        else []
    )
    names = spec.list_field("app")
    for name in names:
        for app in apps:
            if app.get("name") == name:
                return cast(dict[str, Any], app)
    if not names and len(apps) == 1:
        return cast(dict[str, Any], apps[0])
    return None


def spec_test(spec: Spec) -> str | None:
    """Returns the spec's own `test` command from its front matter (AC04).

    Args:
        spec: The spec.

    Returns:
        The command, or None when `test` is missing, empty or not text.
    """
    value = spec.frontmatter.values.get("test") if spec.frontmatter else None
    return value.strip() if isinstance(value, str) and value.strip() else None


def spec_test_in_check(project: Project, spec: Spec) -> bool:
    """Tells whether the app's `check` already runs the spec's `test` (AGENT-LOOP-AC05).

    Args:
        project: The project.
        spec: The spec.

    Returns:
        True when the app sets a non-blank `check` and the spec's front matter
        `test` equals the app's `test` after trimming spaces; else False.
    """
    app = app_for(project, spec)
    if app is None:
        return False
    check, test = app.get("check"), app.get("test")
    if not (isinstance(check, str) and check.strip() and isinstance(test, str)):
        return False
    own = spec_test(spec)
    return own is not None and own == test.strip()
