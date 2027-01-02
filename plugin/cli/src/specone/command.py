"""Shared types for the CLI and its command modules (spec: CLI-CORE).

Command modules import from here instead of `specone.cli`, which imports the
command modules; that keeps the imports free of cycles.
"""

from __future__ import annotations

import argparse
import json
import pkgutil
import re
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Any, TypeAlias

Subparsers: TypeAlias = "argparse._SubParsersAction[argparse.ArgumentParser]"

_PACKAGE_DIR = Path(__file__).resolve().parent


_ADD_COMMAND = re.compile(r"""\badd_command\(\s*\w+\s*,\s*["']([^"'\s]+)["']""")


class SpeconeError(Exception):
    "."

    def __init__(self, message: str, exit_code: int = 1) -> None:
        "."





        super().__init__(message)
        self.exit_code = exit_code


class UsageError(SpeconeError):
    "."

    def __init__(self, message: str) -> None:
        "."




        super().__init__(message, exit_code=2)


@dataclass(frozen=True)
class Result:
    "."








    schema: str
    data: dict[str, Any]
    exit_code: int
    text: str

    def payload(self) -> dict[str, Any]:
        "."





        return {"schema": self.schema, "ok": self.exit_code == 0, **self.data}


def error_payload(message: str) -> dict[str, object]:
    "."







    return {"schema": "specone.error/1", "ok": False, "error": message}


def compact_json(payload: dict[str, object]) -> str:
    "."











    def dump(value: object) -> str:
        return json.dumps(value, separators=(",", ":"))

    fields = []
    for key, value in payload.items():
        text = dump(value)
        if isinstance(value, list) and value:
            text = "[\n" + ",\n".join(dump(item) for item in value) + "\n]"
        fields.append(f"{dump(key)}:{text}")
    return "{\n" + ",\n".join(fields) + "\n}"


def global_flags() -> argparse.ArgumentParser:
    "."







    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument(
        "--json",
        action="store_true",
        default=argparse.SUPPRESS,
        help="print machine-readable JSON",
    )
    parser.add_argument(
        "--root",
        metavar="PATH",
        default=argparse.SUPPRESS,
        help="project root (default: nearest folder with .specone/config.toml)",
    )
    return parser


def add_command(
    subparsers: Subparsers,
    name: str,
    help_text: str,
    *,
    needs_config: bool = True,
) -> argparse.ArgumentParser:
    "."










    parser = subparsers.add_parser(
        name, parents=[global_flags()], help=help_text, description=help_text
    )
    parser.set_defaults(needs_config=needs_config)
    return parser


def command_module_names() -> list[str]:
    "."







    names = (info.name for info in pkgutil.iter_modules([str(_PACKAGE_DIR)]))
    return sorted(n for n in names if not n.startswith("_") and n != "cli")


def module_source(name: str) -> str:
    "."







    package = _PACKAGE_DIR / name
    files = sorted(package.rglob("*.py")) if package.is_dir() else [_PACKAGE_DIR / f"{name}.py"]
    return "\n".join(f.read_text(encoding="utf-8") for f in files if f.is_file())


def registered_commands(name: str) -> set[str]:
    "."







    return set(_ADD_COMMAND.findall(module_source(name)))


def modules_calling(function: str) -> list[str]:
    "."







    pattern = re.compile(rf"(?:^\s*@{function}\b|\b{function}\()", re.MULTILINE)
    return [n for n in command_module_names() if pattern.search(module_source(n))]


def import_command_modules() -> list[ModuleType]:
    "."







    return [import_module(f"specone.{name}") for name in command_module_names()]
