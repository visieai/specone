"""Deterministic security checks of `specone audit` (spec: SECURITY-CHECKS).

Four checks with the standard library only, no AI involved:

- `secret-file`: listed files whose path is on the secret list, by path
  only; such a file is never opened, read or hashed (AC01).
- `secret-value/<kind>`: lines of listed text files that match a known
  secret-value format; the value itself is dropped at once (AC02).
- `workflow/...`: text rules for `.github/workflows/*.yml` and `*.yaml`
  (AC03).
- `ecosystem_unchecked`: manifests of ecosystems the OSV check does not
  read, by name only (AC04).

The list is one `git ls-files` call (outside git: the shared walker). The
value scan reads each file once, at most `MAX_SCAN_FILE` bytes, and stops
after `SCAN_CAP` bytes in all (AC05). A finding holds only its rule, file
and line, so no output, ID or stored waiver can hold a secret value.
"""

from __future__ import annotations

import os
import posixpath
import re
import stat
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from specone.secrets import SECRET_VALUE_KINDS, git, is_secret, read_bounded, walk_folder

SCAN_CAP = 50_000_000
"""Bytes the value scan reads in all before it stops (AC05)."""
MAX_SCAN_FILE = 1_000_000
"""A larger file is skipped unread (AC02)."""
BINARY_PROBE = 8192
"""A NUL byte in this many first bytes marks a binary file (Constraints)."""
WORKFLOWS = ".github/workflows"

KINDS: tuple[str, ...] = tuple(dict.fromkeys(kind for kind, _pattern in SECRET_VALUE_KINDS))
WORKFLOW_RULES = (
    "workflow/unpinned-uses",
    "workflow/pr-target-checkout",
    "workflow/template-injection",
)
RULES: tuple[str, ...] = ("secret-file", *(f"secret-value/{k}" for k in KINDS), *WORKFLOW_RULES)

_ID_TEXT = r"[^\x00-\x1f\x7f]+"
CHECK_ID_RE = re.compile(
    rf"secret-file:{_ID_TEXT}"
    rf"|(?:{'|'.join(re.escape(r) for r in RULES if r != 'secret-file')}):{_ID_TEXT}:[1-9][0-9]*"
)
"""A check ID: `secret-file:<file>` or `<rule>:<file>:<line>` (Glossary)."""

ECOSYSTEMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Maven or Gradle", ("pom.xml", "build.gradle", "build.gradle.kts")),
    ("Cargo", ("Cargo.toml", "Cargo.lock")),
    ("RubyGems", ("Gemfile", "Gemfile.lock")),
    ("Composer", ("composer.json", "composer.lock")),
    ("NuGet", ("packages.lock.json",)),
)
_ECOSYSTEM_OF = {name: eco for eco, names in ECOSYSTEMS for name in names}


@dataclass
class Checks:
    "."






    findings: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)


def finding(
    rule: str,
    severity: str,
    file: str,
    line: int | None,
    message: str,
    tracked: bool | None = None,
) -> dict[str, Any]:
    "."
    ident = f"{rule}:{file}" if line is None else f"{rule}:{file}:{line}"
    return {
        "id": ident,
        "rule": rule,
        "severity": severity,
        "file": file,
        "line": line,
        "tracked": tracked,
        "message": message,
        "waiver": None,
    }





def list_project(root: Path) -> tuple[list[tuple[str, bool | None]], bool]:
    "."










    out = git(root, "ls-files", "-z", "-t", "--cached", "--others", "--exclude-standard")
    if out is None:
        walked = [(p.relative_to(root).as_posix(), None) for p in walk_folder(root)]
        return sorted(walked), False
    seen: dict[str, bool] = {}
    for raw in out.split(b"\0"):
        if len(raw) < 3:
            continue
        name = os.fsdecode(raw[2:])
        if not name.endswith("/"):
            seen[name] = seen.get(name, False) or raw[:1] != b"?"
    return sorted(seen.items()), True


def _workflow_name(rel: str) -> bool:
    return posixpath.dirname(rel) == WORKFLOWS and rel.endswith((".yml", ".yaml"))


def _folder_workflows(root: Path) -> list[str]:
    "."



    if any(os.path.islink(root / part) for part in (".github", WORKFLOWS)):
        return []
    try:
        entries = sorted(os.scandir(root / WORKFLOWS), key=lambda e: e.name)
    except OSError:
        return []
    names = [f"{WORKFLOWS}/{e.name}" for e in entries if e.is_file(follow_symlinks=False)]
    return [n for n in names if _workflow_name(n) and not is_secret(n)]





@dataclass(frozen=True)
class _Kind:
    "."









    kind: str
    find: re.Pattern[str]
    full: re.Pattern[str]
    back: int
    boundary: bool
    tail: re.Pattern[str] | None = None
    tail_text: str = ""


def _compile_kinds() -> tuple[_Kind, ...]:
    kinds = []
    for kind, pattern in SECRET_VALUE_KINDS:
        boundary = pattern.startswith(r"\b")
        body = pattern[2:] if boundary else pattern
        full = re.compile(body, re.DOTALL)
        lead = re.match(r"\[[^\]\\]*\]", body)
        find = re.compile(body[lead.end() :], re.DOTALL) if lead else full
        tail_src = body.split(".*?", 1)[1] if ".*?" in body else None
        tail = re.compile(tail_src) if tail_src is not None else None
        tail_text = re.match(r"[^\\\[\](){}*+?.|^$]*", tail_src or "")
        literal = tail_text.group() if tail_text else ""
        kinds.append(_Kind(kind, find, full, 1 if lead else 0, boundary, tail, literal))
    return tuple(kinds)


_KINDS = _compile_kinds()


def _word(char: str) -> bool:
    "."
    return char.isalnum() or char == "_"


def _last_tail(text: str, tail: re.Pattern[str], literal: str) -> int:
    "."
    at = len(text)
    while literal and (at := text.rfind(literal, 0, at)) >= 0:
        if (found := tail.match(text, at)) is not None:
            return found.end()
    return 0


def find_values(text: str) -> list[tuple[str, int]]:
    "."







    hits: list[tuple[int, int, int, str]] = []
    for order, item in enumerate(_KINDS):
        pos, stop = 0, len(text)
        if item.tail is not None:
            stop = _last_tail(text, item.tail, item.tail_text)
        while (match := item.find.search(text, pos, stop)) is not None:
            start = match.start() - item.back
            ok = start >= 0 and not (item.boundary and start > 0 and _word(text[start - 1]))
            found = (match if not item.back else item.full.match(text, start)) if ok else None
            if found is None:
                pos = match.start() + 1
                continue
            hits.append((start, order, found.end(), item.kind))
            pos = found.end()
    hits.sort()
    kept: list[tuple[str, int]] = []
    end = 0
    for start, _order, finish, kind in hits:
        if start >= end:
            kept.append((kind, start))
            end = finish
    return kept


def value_findings(rel: str, text: str) -> list[dict[str, Any]]:
    "."
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    line, offset = 1, 0
    for kind, start in find_values(text):
        line += text.count("\n", offset, start)
        offset = start
        if (kind, line) in seen:
            continue
        seen.add((kind, line))
        out.append(
            finding(
                f"secret-value/{kind}",
                "medium" if kind == "jwt" else "high",
                rel,
                line,
                f"a {kind} value is in this file (hidden here); remove it and rotate it",
            )
        )
    return out


def read_text(path: str | Path) -> tuple[str | None, int]:
    "."









    try:
        data = read_bounded(Path(path), MAX_SCAN_FILE)
    except OSError:
        return None, 0
    if len(data) > MAX_SCAN_FILE or b"\0" in data[:BINARY_PROBE]:
        return None, len(data)
    try:
        return data.decode("utf-8"), len(data)
    except UnicodeDecodeError:
        return None, len(data)




_USES_RE = re.compile(
    r"""^\s*(?:-\s+)?(?:uses|'uses'|"uses")\s*:\s*(['"]?)([^\s'"#]+)\1\s*(?:#.*)?$"""
)

_FLOW_RE = re.compile(
    r"""[{,]\s*(['"]?)uses\1\s*:\s*(['"]?)(?P<uses>[^\s'"#,{}\[\]]+)\2"""
    r"""|(?<=[\s{\[,:])(?:'[^']*'|"(?:[^"\\]|\\.)*")|(?<=\s)\#.*""",
)
_RUN_RE = re.compile(r"""^(\s*(?:-\s+)?)(?:run|'run'|"run")\s*:(?:\s+(.*))?$""")
_REF_RE = re.compile(r"""^\s*(?:-\s+)?(?:ref|'ref'|"ref")\s*:\s*(.*)$""")
_ITEM_RE = re.compile(r"^(\s*)-(?:\s|$)")
_JOBS_RE = re.compile(r"^jobs:\s*(?:#.*)?$")
_BLOCK_RE = re.compile(r"^[|>][0-9+-]*\s*(?:#.*)?$")
_SHA_RE = re.compile(r"@[0-9a-fA-F]{40}$")
_DOCKER_PIN_RE = re.compile(r"^docker://[^@\s]+@sha256:[0-9a-fA-F]{64}$")
_FIELD_RE = re.compile(r"\bgithub\.head_ref\b|\bgithub\.event((?:\s*\.\s*[\w*-]+|\[[^\]]*\])+)")
_PART_RE = re.compile(r"\.\s*([\w*-]+)|\[\s*['\"]?([\w*-]+)['\"]?\s*\]")
HEAD_MARKERS = ("github.event.pull_request.head.", "github.head_ref", "refs/pull/")
UNTRUSTED_LAST = frozenset(
    {"title", "body", "message", "label", "page_name", "email", "head_branch", "default_branch"}
)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def _comment(line: str) -> bool:
    return line.lstrip().startswith("#")


def _pinned(value: str) -> bool:
    "."
    if value.startswith("./"):
        return True
    if value.startswith("docker://"):
        return bool(_DOCKER_PIN_RE.match(value))
    return bool(_SHA_RE.search(value))


def _uses(line: str) -> list[str]:
    "."
    if (block := _USES_RE.match(line)) is not None:

        return [block.group(2).rstrip(",]}")]
    values = [m for m in _FLOW_RE.finditer(line) if m.group("uses")]
    return [m.group("uses") for m in values if "{" in line[: m.start() + 1]]


def _run_lines(lines: Sequence[str]) -> dict[int, str]:
    "."





    out: dict[int, str] = {}
    index = 0
    while index < len(lines):
        line = lines[index]
        match = _RUN_RE.match(line)
        index += 1
        if match is None or _comment(line):
            continue
        value = (match.group(2) or "").strip()
        if not value:
            continue
        if not _BLOCK_RE.match(value):
            out[index - 1] = value
            continue
        key = len(match.group(1))
        while index < len(lines) and (not lines[index].strip() or _indent(lines[index]) > key):
            out[index] = lines[index]
            index += 1
    return out


def _expressions(text: str) -> Iterator[str]:
    "."
    pos = 0
    while (start := text.find("${{", pos)) >= 0:
        end = text.find("}}", start + 3)
        if end < 0:
            return
        yield text[start + 3 : end]
        pos = end + 2


def _untrusted(text: str) -> str | None:
    "."
    for expr in _expressions(text):
        for match in _FIELD_RE.finditer(expr):
            if match.group(1) is None:
                return "github.head_ref"
            parts = [a or b for a, b in _PART_RE.findall(match.group(1))]
            if not parts:
                continue
            last, before = parts[-1], parts[-2] if len(parts) > 1 else ""
            if (
                last in UNTRUSTED_LAST
                or (last == "ref" and before == "head")
                or (last == "name" and before in ("author", "committer"))
            ):
                return "github.event." + ".".join(parts)
    return None


def _step_uses(lines: Sequence[str], index: int) -> list[str]:
    "."
    depth = _indent(lines[index])
    start = None
    for back in range(index, -1, -1):
        item = _ITEM_RE.match(lines[back])
        if item and len(item.group(1)) < depth and not _comment(lines[back]):
            start, depth = back, len(item.group(1))
            break
    if start is None:
        return []
    values = []
    for at in range(start, len(lines)):
        line = lines[at]
        if at > start and line.strip() and not _comment(line) and _indent(line) <= depth:
            break
        values += _uses(line)
    return values


def _pr_target(lines: Sequence[str]) -> bool:
    "."
    for line in lines:
        if _JOBS_RE.match(line):
            return False
        if "pull_request_target" in line and not _comment(line):
            return True
    return False


def workflow_findings(rel: str, text: str) -> list[dict[str, Any]]:
    "."








    lines = [line.rstrip("\r") for line in text.split("\n")]
    runs = _run_lines(lines)
    target = _pr_target(lines)
    out: list[dict[str, Any]] = []
    for index, line in enumerate(lines):
        if _comment(line):
            continue
        number = index + 1
        run = runs.get(index)
        if run is None and any(not _pinned(value) for value in _uses(line)):
            out.append(
                finding(
                    "workflow/unpinned-uses",
                    "medium",
                    rel,
                    number,
                    "this action is not pinned to a full commit SHA",
                )
            )
        if target:
            ref = _REF_RE.match(line) if run is None else None
            head = (
                ref is not None
                and any(m in ref.group(1) for m in HEAD_MARKERS)
                and any(v.split("@")[0] == "actions/checkout" for v in _step_uses(lines, index))
            ) or (
                run is not None and (any(m in run for m in HEAD_MARKERS) or "gh pr checkout" in run)
            )
            if head:
                out.append(
                    finding(
                        "workflow/pr-target-checkout",
                        "high",
                        rel,
                        number,
                        "a pull_request_target workflow checks out the pull request head, "
                        "running untrusted code with the base repository's secrets",
                    )
                )
        if run is not None and (field_name := _untrusted(run)) is not None:
            out.append(
                finding(
                    "workflow/template-injection",
                    "high",
                    rel,
                    number,
                    f"{field_name} goes into a run: script; pass it through env: instead",
                )
            )
    return out





def ecosystem_warnings(paths: Iterable[str]) -> list[dict[str, Any]]:
    "."




    groups: dict[str, list[str]] = {name: [] for name, _names in ECOSYSTEMS}
    for rel in paths:
        base = rel.rsplit("/", 1)[-1]
        eco = _ECOSYSTEM_OF.get(base) or ("NuGet" if base.endswith(".csproj") else None)
        if eco is not None:
            groups[eco].append(rel)
    return [
        {
            "code": "ecosystem_unchecked",
            "app": None,
            "files": sorted(files),
            "message": f"{', '.join(sorted(files))}: {eco} dependencies are not checked by "
            "specone audit",
        }
        for eco, files in groups.items()
        if files
    ]





def _secret_file(rel: str, tracked: bool | None) -> dict[str, Any]:
    message = {
        True: "a secret file is tracked by git; remove it from git and rotate what it holds",
        False: "a secret file is not git-ignored; add it to .gitignore",
        None: "a secret file is in the project folder; keep it out of version control",
    }[tracked]
    return finding("secret-file", "high" if tracked else "medium", rel, None, message, tracked)


def run_checks(root: Path) -> Checks:
    "."







    top = Path(os.path.abspath(root))
    base = str(top)
    listed, in_git = list_project(top)
    result = Checks()
    plain: list[tuple[str, int]] = []
    for rel, tracked in listed:
        try:
            info = os.lstat(os.path.join(base, rel))
        except OSError:
            continue
        if not stat.S_ISREG(info.st_mode):
            continue
        if is_secret(rel):
            result.findings.append(_secret_file(rel, tracked))
        else:
            plain.append((rel, info.st_size))
    workflows = [rel for rel, _size in plain if _workflow_name(rel)]
    if not in_git:
        workflows = _folder_workflows(top)
    wanted = set(workflows)
    texts: dict[str, str] = {}
    total = skipped = 0
    for rel, size in plain:
        if size > MAX_SCAN_FILE:
            continue
        if total >= SCAN_CAP:
            skipped += 1
            continue
        text, read = read_text(os.path.join(base, rel))
        total += read
        if text is None:
            continue
        result.findings += value_findings(rel, text)
        if rel in wanted:
            texts[rel] = text
    for rel in workflows:
        text = texts[rel] if rel in texts else read_text(os.path.join(base, rel))[0]
        if text is not None:
            result.findings += workflow_findings(rel, text)
    result.warnings = ecosystem_warnings(rel for rel, _size in plain)
    if skipped:
        result.warnings.append(
            {
                "code": "secret_scan_capped",
                "app": None,
                "files": [],
                "message": f"the secret value scan stopped after {SCAN_CAP} bytes read; "
                f"{skipped} file(s) not scanned",
            }
        )
    result.findings = list({item["id"]: item for item in result.findings}.values())
    return result
