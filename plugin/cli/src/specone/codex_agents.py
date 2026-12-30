"""Plan project-local Codex agents from the CLI's portable role references."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import tomllib
from dataclasses import dataclass
from pathlib import Path

from specone import tools
from specone.frontmatter import parse_frontmatter
from specone.secrets import MAX_TEXT_BYTES, read_text_bounded
from specone.state import write_text_atomic

DIRECTORY = ".codex/agents"
_ROLES = {
    "architect": "plan",
    "implementer": "implement",
    "knowledge-curator": "done",
    "reviewer-security": "review",
    "reviewer-spec-compliance": "review",
    "spec-reviewer": "spec",
    "test-writer": "implement",
}




SHIPPED_ROLES: dict[str, frozenset[str]] = {
    "architect": frozenset(
        {"5d3de0d28b7e576a426ab883b2695dd6992edcf9ee249c6c70225884f33041e3"}
    ),
    "implementer": frozenset(
        {"f721daf8f0409e405ae7df2fa16e4cce3972f72456d656f247f7e7a06942660e"}
    ),
    "knowledge-curator": frozenset(
        {"54a80a96cae70d5d6a801667ce51da7048edf6408a67f292e0a516ad1b54b318"}
    ),
    "reviewer-security": frozenset(
        {"d6c0a493234489b69a0dc6c02978a4decb16ee6c630b97b61103e59a1e742181"}
    ),
    "reviewer-spec-compliance": frozenset(
        {"961e66a4a6dfeec841de5680264563ed116c23e7f2258aa0a45855872ed66f31"}
    ),
    "spec-reviewer": frozenset(
        {"0d04ff158f4ede886f7607fd71f1bece02e332d5a8958ca3c0306751e9552851"}
    ),
    "test-writer": frozenset(
        {"c3b56f4d96a2d92257024145217a6a51f6e602ee9af5426bd0c175a981a53203"}
    ),
}


@dataclass(frozen=True)
class Agent:
    "."

    name: str
    path: str
    content: str | None
    conflict: str | None
    update: bool = False

    def row(self) -> dict[str, str]:
        "."
        if self.conflict:
            action = "not_added"
        elif self.content:
            action = "update" if self.update else "create"
        else:
            action = "unchanged"
        return {"name": self.name, "path": self.path, "action": action}


def shipped(role: str, data: bytes) -> bool:
    "."



    try:
        return hashlib.sha256(data).hexdigest() in SHIPPED_ROLES.get(role, frozenset())
    except Exception:
        return False


def _is_link(path: Path) -> bool:
    "."
    return os.path.islink(path)


def rewrite_if_shipped(root: Path, rel: str, content: str) -> bool:
    "."








    role = Path(rel).stem.removeprefix("specone-")
    path = root / rel

    def check() -> None:
        if not _is_shipped_file(path, role):
            raise OSError(f"{path.name} is no shipped text")

    try:
        mode = stat.S_IMODE(os.lstat(path).st_mode)
        write_text_atomic(path, content, mode=mode, check=check)
    except OSError:
        return False
    return True


def _is_shipped_file(path: Path, role: str) -> bool:
    "."
    if _is_link(path):
        return False
    flags = (
        os.O_RDWR
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_BINARY", 0)
    )
    try:
        fd = os.open(path, flags)
    except OSError:
        return False
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return False
        chunks: list[bytes] = []
        size = 0
        while size <= MAX_TEXT_BYTES and (chunk := os.read(fd, MAX_TEXT_BYTES + 1 - size)):
            chunks.append(chunk)
            size += len(chunk)
        return size <= MAX_TEXT_BYTES and shipped(role, b"".join(chunks))
    except OSError:
        return False
    finally:
        os.close(fd)


def _render(role: str, skill: str) -> str | None:
    "."





    ref = tools.portable_skills_dir() / f"specone-{skill}" / "references" / f"{role}.md"
    try:
        text = ref.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    header = parse_frontmatter(text)
    if header is None or not isinstance(header.values.get("description"), str):
        return None
    body = "".join(text.splitlines(keepends=True)[header.end_line :]).strip()
    boundary = (
        "Use only the assigned inputs and duties. Return questions to the parent. "
        "Never approve, waive, push or grant trust. Reviewers are read-only."
    )
    fields = {
        "name": f"specone-{role}",
        "description": header.values["description"],
        "developer_instructions": f"{boundary}\n\n{body}",
    }

    return "".join(
        f"{key} = {json.dumps(value, ensure_ascii=False)}\n" for key, value in fields.items()
    )


def unsafe_directory(path: Path) -> bool:
    "."




    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return not stat.S_ISDIR(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def plan(root: Path) -> list[Agent]:
    "."
    folder = root / DIRECTORY
    names: dict[str, set[str]] = {}
    contents: dict[str, str] = {}
    problem = None
    if unsafe_directory(folder.parent) or unsafe_directory(folder):
        problem = f"{DIRECTORY} requires real project directories"
    elif folder.exists():
        try:
            for path in sorted(folder.iterdir()):
                if path.suffix.lower() != ".toml":
                    continue
                rel = path.relative_to(root).as_posix()
                text = read_text_bounded(path)
                if path.stem.removeprefix("specone-") in _ROLES:
                    contents[rel] = text
                try:
                    name = tomllib.loads(text).get("name")
                except (tomllib.TOMLDecodeError, RecursionError):
                    continue
                if isinstance(name, str):
                    names.setdefault(name, set()).add(rel)
        except (OSError, UnicodeError) as exc:

            problem = f"cannot check existing Codex agent names ({exc})"

    agents = []
    for role, skill in _ROLES.items():
        name = f"specone-{role}"
        rel = f"{DIRECTORY}/{name}.toml"
        conflict = problem
        other = names.get(name, set()) - {rel}
        content = None
        if not conflict:
            rendered = _render(role, skill)
            if rendered is None:
                conflict = "its role instructions are missing from the bundled skills"
            elif other:
                conflict = f"{name} already defined in {min(other)}"
            elif os.path.lexists(root / rel):
                found = contents.get(rel)
                if found == rendered:
                    pass
                elif found is not None and shipped(role, found.encode("utf-8")):
                    content = rendered
                else:
                    conflict = "existing file differs"
            else:
                content = rendered
        upgrade = content is not None and os.path.lexists(root / rel)
        agents.append(Agent(name, rel, content, conflict, upgrade))
    return agents
