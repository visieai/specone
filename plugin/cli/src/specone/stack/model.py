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
    "."









    name: Ecosystem
    value: str
    source: str
    line: int | None
    exact: bool

    def to_dict(self) -> dict[str, Any]:
        "."
        return asdict(self)


@dataclass(frozen=True)
class PackageManager:
    "."








    name: str
    version: str | None
    source: str
    line: int | None

    def to_dict(self) -> dict[str, Any]:
        "."
        return asdict(self)


@dataclass(frozen=True)
class Dependency:
    "."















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
        "."
        data = asdict(self)
        del data["direct_url"]
        return data


@dataclass(frozen=True)
class Framework:
    "."








    name: str
    resolved: str | None
    source: str
    line: int | None

    def to_dict(self) -> dict[str, Any]:
        "."
        return asdict(self)


@dataclass(frozen=True)
class Commands:
    "."







    test: str | None = None
    lint: str | None = None
    typecheck: str | None = None

    def to_dict(self) -> dict[str, Any]:
        "."
        return asdict(self)


@dataclass(frozen=True)
class StackWarning:
    "."








    code: WarningCode
    app: str | None
    files: tuple[str, ...]
    message: str

    def to_dict(self) -> dict[str, Any]:
        "."
        return {
            "code": self.code,
            "app": self.app,
            "files": list(self.files),
            "message": self.message,
        }


@dataclass(frozen=True)
class Change:
    "."








    name: str
    old: str | None
    new: str | None
    source: str | None

    def to_dict(self) -> dict[str, Any]:
        "."
        return asdict(self)


@dataclass(frozen=True)
class EcosystemResult:
    "."
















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
    "."





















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
        "."
        return self.languages[0] if self.languages else "python"

    @property
    def runtime(self) -> RuntimeValue | None:
        "."
        return self.runtimes[0] if self.runtimes else None

    @property
    def stack_file(self) -> str:
        "."
        return STACK_FILE.format(name=self.name)

    @property
    def deps_file(self) -> str:
        "."
        return DEPS_FILE.format(name=self.name)

    def to_dict(self, changed: list[Change] | None = None) -> dict[str, Any]:
        "."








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
    "."







    apps: tuple[AppStack, ...]
    warnings: tuple[StackWarning, ...]


EXACT_RE = re.compile(r"^\d+(\.\d+){0,2}$")


def is_exact(value: str) -> bool:
    "."
    return EXACT_RE.match(value) is not None


def invalid_warning(app: str, file: str, reason: str) -> StackWarning:
    "."









    return StackWarning("manifest_invalid", app, (file,), f"cannot read {file}: {reason}")
