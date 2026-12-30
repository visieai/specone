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
    "."







    root: Path
    config: dict[str, Any]
    has_config: bool

    @property
    def specs_dir(self) -> Path:
        "."
        return self.root / str(self.config["specs_dir"])


def find_root(start: Path) -> Path | None:
    "."







    found = find_project(start.resolve())
    return found.resolve() if found is not None else None


def load_toml(text: str) -> dict[str, Any]:
    "."





    try:
        return tomllib.loads(text)
    except RecursionError as err:
        raise ValueError("nested too deeply") from err


def load_config(path: Path) -> dict[str, Any]:
    "."














    try:
        with path.open("rb") as handle:

            loaded = load_toml(handle.read().decode("utf-8-sig"))
    except UnicodeDecodeError as err:
        raise SpeconeError(
            f"invalid TOML in {path}: not valid UTF-8 (byte {err.start}); save the file as UTF-8"
        ) from err
    except ValueError as err:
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

            raise SpeconeError(f"{path}: [[apps]] test_spec must be a string containing {{id}}")
        limit = app.get("timeout_s") if isinstance(app, dict) else None
        whole = isinstance(limit, int) and not isinstance(limit, bool)
        if limit is not None and not (whole and limit > 0):

            raise SpeconeError(
                f'{path}: [[apps]] "{app.get("name")}" timeout_s must be a whole '
                "number of seconds above 0"
            )
        clean = app.get("clean_run") if isinstance(app, dict) else None
        if clean is not None and not isinstance(clean, bool):

            raise SpeconeError(f"{path}: [[apps]] clean_run must be true or false")
    return config


def load_project(root: str | None, *, need_config: bool = True, cwd: Path | None = None) -> Project:
    "."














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

            raise UsageError(
                f"no {CONFIG_PATH.as_posix()} found in {start}"
                + ("" if root is not None else " or any parent folder")
                + f"; start with {skill_ref(bare, 'spec')} <idea>, "
                "or `specone init` in a terminal"
            )
        return bare
    return Project(root=found, config=load_config(found / CONFIG_PATH), has_config=True)


def skill_ref(project: Project, name: str) -> str:
    "."













    from specone.tools import SKILL_FOLDERS

    skill = f"specone-{name}"
    if (project.root / ".claude" / "skills" / skill).is_dir():
        return f"/{skill}"
    folders = SKILL_FOLDERS - {".claude/skills"}
    if any((project.root / folder / skill).is_dir() for folder in sorted(folders)):
        return f"the skill {skill}"
    return f"/specone:{name}"



def app_for(project: Project, spec: Spec) -> dict[str, Any] | None:
    "."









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
    "."







    value = spec.frontmatter.values.get("test") if spec.frontmatter else None
    return value.strip() if isinstance(value, str) and value.strip() else None


def spec_test_in_check(project: Project, spec: Spec) -> bool:
    "."









    app = app_for(project, spec)
    if app is None:
        return False
    check, test = app.get("check"), app.get("test")
    if not (isinstance(check, str) and check.strip() and isinstance(test, str)):
        return False
    own = spec_test(spec)
    return own is not None and own == test.strip()
