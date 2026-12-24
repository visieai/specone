"""Data classes for stack detection results (spec: CLI-STACK).

Every class is frozen and has `to_dict`, whose keys match
`docs/schemas/stack-1.schema.json`.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Literal

Ecosystem = Literal["python", "node", "go"]
Kind = Literal["frontend-web", "backend-api", "docs", "other"]
WarningCode = Literal[
    "runtime_missing",
    "runtime_conflict",
    "manifest_invalid",
    "no_apps",
    "no_test_command",
    "ui_test_runner_missing",
    "lock_missing",
    "ignore_apps_invalid",
    "requirements_include_unread",
    "requirement_unnamed",
]

STACK_FILE = ".specone/knowledge/apps/{name}/stack.md"
DEPS_FILE = ".specone/knowledge/apps/{name}/stack-deps.md"


@dataclass(frozen=True)
class RuntimeValue:
    """A runtime version found in one file (CLI-STACK-AC01, AC03).

    Attributes:
        name: The ecosystem the runtime belongs to.
        value: The version as written (a range is kept as is).
        source: The file, relative to the app folder.
        line: The 1-based line, or None when unknown.
        exact: Whether the value is an exact version such as `3.12.8`.
    """

    name: Ecosystem
    value: str
    source: str
    line: int | None
    exact: bool

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON form."""
        return asdict(self)


@dataclass(frozen=True)
class PackageManager:
    """A Node package manager (CLI-STACK-AC03).

    Attributes:
        name: `npm`, `pnpm`, `yarn` or the name in `packageManager`.
        version: The version from `packageManager`, else None.
        source: The file it came from, relative to the app folder.
        line: The 1-based line, or None when inferred from a lockfile.
    """

    name: str
    version: str | None
    source: str
    line: int | None

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON form."""
        return asdict(self)


@dataclass(frozen=True)
class Dependency:
    """A direct dependency (CLI-STACK-AC02, AC03).

    Attributes:
        name: The name (PEP 503 normalized for Python, as written for Node).
        ecosystem: The ecosystem it belongs to.
        group: `main`, `dev`, `optional`, `extra:<e>` or a group name.
        constraint: The declared constraint, `""` when none.
        resolved: The resolved version, or None.
        source: The declaring file, relative to the app folder.
        line: The declaration's 1-based line, or None.
        resolved_from: The file the resolved version came from, or None.
        direct_url: A requirements line installed from a URL or VCS
            reference (AUDIT-INPUTS-AC03); never a registry version and not
            in the JSON form.
    """

    name: str
    ecosystem: Ecosystem
    group: str
    constraint: str
    resolved: str | None
    source: str
    line: int | None
    resolved_from: str | None
    direct_url: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON form (without `direct_url`)."""
        data = asdict(self)
        del data["direct_url"]
        return data


@dataclass(frozen=True)
class Framework:
    """A dependency that decides the app kind (CLI-STACK-AC06).

    Attributes:
        name: The dependency name.
        resolved: Its resolved version, or None.
        source: The declaring file, relative to the app folder.
        line: The declaration's 1-based line, or None.
    """

    name: str
    resolved: str | None
    source: str
    line: int | None

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON form."""
        return asdict(self)


@dataclass(frozen=True)
class Commands:
    """Suggested commands (CLI-STACK-AC02, AC03).

    Attributes:
        test: The test command, or None.
        lint: The lint command, or None.
        typecheck: The type-check command, or None.
    """

    test: str | None = None
    lint: str | None = None
    typecheck: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON form."""
        return asdict(self)


@dataclass(frozen=True)
class StackWarning:
    """A detection warning.

    Attributes:
        code: The warning code.
        app: The app name, or None for project-wide warnings.
        files: Files involved, relative to the project root.
        message: A human-readable explanation.
    """

    code: WarningCode
    app: str | None
    files: tuple[str, ...]
    message: str

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON form, with `files` as a list."""
        return {
            "code": self.code,
            "app": self.app,
            "files": list(self.files),
            "message": self.message,
        }


@dataclass(frozen=True)
class Change:
    """A value that differs from the previous stack.md (CLI-STACK-AC04).

    Attributes:
        name: The runtime name, `package-manager` or a dependency name.
        old: The previous value, or None when it was added.
        new: The new value, or None when it was removed.
        source: Where the new value came from (`file:line`), else the old one.
    """

    name: str
    old: str | None
    new: str | None
    source: str | None

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON form."""
        return asdict(self)


@dataclass(frozen=True)
class EcosystemResult:
    """What one ecosystem detector found in an app folder.

    Attributes:
        ecosystem: The ecosystem.
        present: Whether a manifest of this ecosystem is in the app folder.
        candidates: Runtime values in priority order (first Dockerfile FROM only).
        docker_extra: Later Dockerfile FROM lines for the same image.
        dependencies: Direct dependencies.
        package_manager: The package manager (Node only).
        commands: Suggested commands.
        warnings: `manifest_invalid` warnings.
        interpreter: The Python interpreter (Python only, CLI-STACK-AC02).
        module: The module path from `go.mod` (Go only, GO-STACK-AC01).
        toolchain: The `toolchain` line of `go.mod` as written (Go only).
        test_files: The test file globs (Go only).
    """

    ecosystem: Ecosystem
    present: bool
    candidates: tuple[RuntimeValue, ...] = ()
    docker_extra: tuple[RuntimeValue, ...] = ()
    dependencies: tuple[Dependency, ...] = ()
    package_manager: PackageManager | None = None
    commands: Commands = Commands()
    warnings: tuple[StackWarning, ...] = ()
    interpreter: str | None = None
    module: str | None = None
    toolchain: str | None = None
    test_files: tuple[str, ...] = ()


@dataclass(frozen=True)
class AppStack:
    """The detected stack of one app.

    Attributes:
        name: The app name.
        path: The app folder, root-relative POSIX, `.` for the root.
        languages: Ecosystems present, Python first.
        kind: The app kind (CLI-STACK-AC06).
        frameworks: Dependencies that match a kind list.
        runtimes: The chosen runtime per ecosystem.
        candidates: Every runtime value found, Python first.
        package_manager: The Node package manager, or None.
        dependencies: Direct dependencies, Python first.
        commands: Suggested commands.
        warnings: The app's warnings, in output order.
        interpreter: The Python interpreter that answers `--version`
            (CLI-STACK-AC02), None for a Node-only app or when none answers.
        module: The Go module path, None for an app without `go.mod`
            (GO-STACK-AC01).
        toolchain: The Go `toolchain` value as written, or None.
        test_files: The Go test file globs, empty for an app without `go.mod`.
    """

    name: str
    path: str
    languages: tuple[Ecosystem, ...]
    kind: Kind
    frameworks: tuple[Framework, ...]
    runtimes: tuple[RuntimeValue, ...]
    candidates: tuple[RuntimeValue, ...]
    package_manager: PackageManager | None
    dependencies: tuple[Dependency, ...]
    commands: Commands
    warnings: tuple[StackWarning, ...]
    interpreter: str | None = None
    module: str | None = None
    toolchain: str | None = None
    test_files: tuple[str, ...] = ()

    @property
    def language(self) -> Ecosystem:
        """The main language: the first present one, `python` when none is."""
        return self.languages[0] if self.languages else "python"

    @property
    def runtime(self) -> RuntimeValue | None:
        """The main runtime, or None."""
        return self.runtimes[0] if self.runtimes else None

    @property
    def stack_file(self) -> str:
        """The root-relative path of the app's stack.md."""
        return STACK_FILE.format(name=self.name)

    @property
    def deps_file(self) -> str:
        """The root-relative path of the app's stack-deps.md (CLI-STACK-AC04)."""
        return DEPS_FILE.format(name=self.name)

    def to_dict(self, changed: list[Change] | None = None) -> dict[str, Any]:
        """Returns the JSON form of the app.

        Args:
            changed: Changes against the previous stack.md, or None when
                there is none.

        Returns:
            A dict matching an app item of the `specone.stack/1` schema.
        """
        runtime = self.runtime
        return {
            "name": self.name,
            "path": self.path,
            "language": self.language,
            "languages": list(self.languages),
            "kind": self.kind,
            "frameworks": [f.to_dict() for f in self.frameworks],
            "runtime": runtime.to_dict() if runtime else None,
            "runtimes": [r.to_dict() for r in self.runtimes],
            "runtime_candidates": [r.to_dict() for r in self.candidates],
            "package_manager": self.package_manager.to_dict() if self.package_manager else None,
            "dependencies": [d.to_dict() for d in self.dependencies],
            "commands": self.commands.to_dict(),
            "interpreter": self.interpreter,
            "module": self.module,
            "toolchain": self.toolchain,
            "test_files": list(self.test_files),
            "stack_file": self.stack_file,
            "changed": None if changed is None else [c.to_dict() for c in changed],
        }


@dataclass(frozen=True)
class Detection:
    """The result of detecting every selected app.

    Attributes:
        apps: The apps, sorted by path.
        warnings: `no_apps` first (if any), then each app's warnings; `stack detect`
            appends `ignore_apps_invalid` (STACK-DRIFT) after them.
    """

    apps: tuple[AppStack, ...]
    warnings: tuple[StackWarning, ...]


EXACT_RE = re.compile(r"^\d+(\.\d+){0,2}$")


def is_exact(value: str) -> bool:
    """Tells whether a runtime value is an exact version such as `3.12.8`."""
    return EXACT_RE.match(value) is not None


def invalid_warning(app: str, file: str, reason: str) -> StackWarning:
    """Builds a `manifest_invalid` warning (CLI-STACK-AC05).

    Args:
        app: The app name.
        file: The root-relative file.
        reason: Why the file could not be used.

    Returns:
        The warning.
    """
    return StackWarning("manifest_invalid", app, (file,), f"cannot read {file}: {reason}")
