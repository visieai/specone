"""`DiskSpeconeRunner`: an specone `Runner` that answers from the `--root` tree on disk.

EVAL-SUITE tests run the real pipeline on recorded pull requests without
the real specone (the paid run uses real specone; a contract test checks it
against the CLI of this repo). The runner reads the tree that `run.run` extracted:

- `validate [IDS]`: `approval_stale` for every spec whose specone state file
  (`<spec folder>/state.json`, specone D0045) holds an approval whose per-AC hashes differ
  from the spec's ACs on disk; otherwise no issue.
- `trace`: every AC of every `spec.md` under the configured specs folder,
  with the test files (`test_*.py` anywhere in the tree) that name the AC ID
  in hyphen or underscore form.
- `state get ID`: the state file, or an `specone.error/1` payload when there
  is none.
- `stack detect`: no apps.
- `map`: unknown ("invalid choice"), so the mapping uses each spec's front
  matter (REVIEW-MAP-AC01).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from specone_review import specdoc
from specone_review.inputs import DEFAULT_SPECS_PATH, config_specs_dir
from specone_review.specone_cli import Completed

COMMANDS = ("validate", "trace", "map", "state", "stack")


def _completed(payload: dict[str, Any], code: int = 0) -> Completed:
    return Completed(returncode=code, stdout=json.dumps(payload), stderr="")


def _error(message: str, code: int) -> Completed:
    return _completed({"schema": "specone.error/1", "ok": False, "error": message}, code)


def _specs(root: Path) -> list[tuple[str, str, str]]:
    """Returns (spec ID, relative path, text) of every spec in the tree, by path."""
    folder = root / (config_specs_dir(root) or DEFAULT_SPECS_PATH)
    found: list[tuple[str, str, str]] = []
    for path in sorted(folder.glob("*/spec.md")):
        text = path.read_text(encoding="utf-8")
        spec_id = specdoc.front_matter(text).get("id")
        if isinstance(spec_id, str) and spec_id:
            found.append((spec_id, path.relative_to(root).as_posix(), text))
    return found


def _state(root: Path, spec_id: str) -> dict[str, Any] | None:
    found = [rel for sid, rel, _text in _specs(root) if sid == spec_id]
    if not found:
        return None
    path = root / Path(found[0]).parent / "state.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


def _tests(root: Path) -> list[tuple[str, list[str]]]:
    """Returns (relative path, lines) of every `test_*.py` file in the tree."""
    return [
        (path.relative_to(root).as_posix(), path.read_text(encoding="utf-8").splitlines())
        for path in sorted(root.rglob("test_*.py"))
        if ".git" not in path.parts
    ]


class DiskSpeconeRunner:
    """Answers specone commands from the tree under `--root` and records each call.

    Attributes:
        calls: (tree folder name, command, arguments) of every call, in order.
    """

    def __init__(self) -> None:
        """Creates the runner."""
        self.calls: list[tuple[str, str, tuple[str, ...]]] = []

    def __call__(self, argv: Sequence[str], *, cwd: Path, timeout: float) -> Completed:
        """Returns the payload of the command in `argv` for the `--root` tree."""
        words = list(argv)
        root = Path(words[words.index("--root") + 1])
        at = next((i for i, word in enumerate(words) if word in COMMANDS), None)
        if at is None:
            return _error("argument <command>: invalid choice", 2)
        command = words[at]
        args = tuple(word for word in words[at + 1 :] if word != "--json")
        self.calls.append((root.name, command, args))
        if command == "validate":
            return self._validate(root, args)
        if command == "trace":
            return self._trace(root)
        if command == "state" and args[:1] == ("get",) and len(args) == 2:
            state = _state(root, args[1])
            if state is None:
                return _error(f"unknown spec: {args[1]}", 1)
            return _completed({**state, "schema": "specone.state/1", "ok": True, "id": args[1]})
        if command == "stack":
            return _completed({"schema": "specone.stack/1", "ok": True, "apps": []})
        return _error(f"argument <command>: invalid choice: {command!r}", 2)

    def _validate(self, root: Path, ids: Sequence[str]) -> Completed:
        issues: list[dict[str, Any]] = []
        specs = _specs(root)
        for spec_id, rel, text in specs:
            if ids and spec_id not in ids:
                continue
            approval = ((_state(root, spec_id) or {}).get("approval")) or {}
            approved = approval.get("ac_hashes") or {}
            now = specdoc.ac_hashes(text)
            if any(now.get(ac) != digest for ac, digest in approved.items()):
                issues.append(
                    {
                        "severity": "error",
                        "code": "approval_stale",
                        "spec_id": spec_id,
                        "file": rel,
                        "line": 1,
                        "message": f"{spec_id} changed since approval",
                        "hint": "",
                    }
                )
        payload = {
            "schema": "specone.validate/1",
            "ok": not issues,
            "issues": issues,
            "counts": {"errors": len(issues), "warnings": 0, "specs": len(specs)},
        }
        return _completed(payload, 1 if issues else 0)

    def _trace(self, root: Path) -> Completed:
        tests = _tests(root)
        out: list[dict[str, Any]] = []
        tested_total = 0
        total = 0
        for spec_id, rel, text in _specs(root):
            acs: list[dict[str, Any]] = []
            for ac in specdoc.parse_acs(text):
                names = (ac.ac_id, ac.ac_id.replace("-", "_"))
                links = [
                    {"file": path, "line": number}
                    for path, lines in tests
                    for number, line in enumerate(lines, start=1)
                    if any(name in line for name in names)
                ]
                acs.append({"id": ac.ac_id, "title": ac.title, "tests": links})
            tested = sum(1 for ac in acs if ac["tests"])
            tested_total += tested
            total += len(acs)
            out.append(
                {"id": spec_id, "file": rel, "tested": tested, "total": len(acs), "acs": acs}
            )
        payload = {
            "schema": "specone.trace/1",
            "ok": True,
            "specs": out,
            "skipped": [],
            "counts": {"tested": tested_total, "total": total},
        }
        return _completed(payload)
