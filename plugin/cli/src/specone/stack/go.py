"""Go detection: version, toolchain, module, dependencies and commands.

Specs: GO-STACK-AC01 (version, toolchain, module, commands) and GO-AUDIT
(dependencies from `require` and `replace`, versions from go.sum).
`go.mod` and `go.sum` are read as text; Go itself is never run.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from specone.stack.apps import AppRef
from specone.stack.files import AppFiles, root_rel
from specone.stack.locks import read_go_sum
from specone.stack.model import (
    Commands,
    Dependency,
    EcosystemResult,
    RuntimeValue,
    StackWarning,
    invalid_warning,
    is_exact,
)

GO_MOD = "go.mod"
GO_SUM = "go.sum"
GO_TEST = "go test ./..."
GO_VET = "go vet ./..."
GO_TEST_FILES = ("**/*_test.go",)
TOKEN_MAX = 300
TOKEN_RE = re.compile(r"[A-Za-z0-9.\-_~/+]+")
# The `go` value: a version, at most 64 characters (CLI-HARDENING-AC11).
GO_VERSION_RE = re.compile(r"[A-Za-z0-9.+-]+")
GO_VERSION_MAX = 64
# Verbs whose `verb (` opens a block of one statement per line.
BLOCK_VERBS = ("module", "require", "replace", "exclude")


def statements(text: str) -> Iterator[tuple[str, list[str], str, int]]:
    """Splits `go.mod` into statements, with blocks opened up.

    Args:
        text: The `go.mod` text.

    Yields:
        The verb, its arguments, the `//` comment after them (`""` when
        none) and the 1-based line. A line inside a `require (`, `replace (`,
        `exclude (` or `module (` block gets the block's verb.
    """
    block: str | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        code, _, comment = line.partition("//")
        words = code.split()
        if block is not None:
            if words == [")"]:
                block = None
            elif words:
                yield block, words, comment.strip(), number
            continue
        if len(words) == 2 and words[0] in BLOCK_VERBS and words[1] == "(":
            block = words[0]
        elif words:
            yield words[0], words[1:], comment.strip(), number


def directives(text: str) -> dict[str, tuple[str, int]]:
    """Reads the `module`, `go` and `toolchain` directives.

    Args:
        text: The `go.mod` text.

    Returns:
        Directive name mapped to its value (quotes and `//` comments removed)
        and 1-based line; the first one wins. A `module (` block gives the
        path on the next line that holds one; lines inside `require`,
        `replace` and `exclude` blocks are never directives. A `go` line
        with no value or several gives them joined by spaces, which is not
        a version (CLI-HARDENING-AC11).
    """
    found: dict[str, tuple[str, int]] = {}
    for verb, args, _comment, number in statements(text):
        if verb == "go" and len(args) != 1:
            found.setdefault(verb, (" ".join(args), number))
        elif verb in ("module", "go", "toolchain") and len(args) == 1:
            found.setdefault(verb, (args[0].strip('"`'), number))
    return found


def safe_token(value: str) -> bool:
    """Tells whether a module or toolchain token can be written to stack.md.

    Args:
        value: The token.

    Returns:
        True when it uses only module-path characters and is at most 300 long.
    """
    return len(value) <= TOKEN_MAX and TOKEN_RE.fullmatch(value) is not None


def _odd(app: AppFiles, verb: str, number: int) -> None:
    """Records a `require` or `replace` line that cannot be read (GO-AUDIT-AC02).

    Args:
        app: The app's files; the line is recorded as invalid.
        verb: `require` or `replace`.
        number: The 1-based line; the value itself is never echoed.
    """
    reason = "has an odd shape or characters outside a module path"
    app.fail(GO_MOD, f"{verb} on line {number} {reason}")


def requires(app: AppFiles, text: str) -> list[tuple[str, str, int, bool]]:
    """Reads the `require` lines of `go.mod` (GO-AUDIT-AC01, AC02).

    Args:
        app: The app's files; an odd line is recorded as invalid.
        text: The `go.mod` text.

    Returns:
        `(module, version, line, indirect)` per require, versions as written,
        the first one per module; lines with an odd shape or unsafe token
        are skipped with a warning.
    """
    found: dict[str, tuple[str, str, int, bool]] = {}
    for verb, args, comment, number in statements(text):
        if verb != "require":
            continue
        module, version = [arg.strip('"`') for arg in args] if len(args) == 2 else ["", ""]
        if not (safe_token(module) and safe_token(version)):
            _odd(app, verb, number)
        elif module not in found:
            indirect = comment.split(";", 1)[0].strip() == "indirect"
            found[module] = (module, version, number, indirect)
    return list(found.values())


def replacements(app: AppFiles, text: str) -> dict[tuple[str, str | None], tuple[str, str] | None]:
    """Reads the `replace` lines of `go.mod` (GO-AUDIT-AC01, AC02).

    Args:
        app: The app's files; an odd line is recorded as invalid.
        text: The `go.mod` text.

    Returns:
        `(module, version or None)` mapped to the replacement `(module,
        version)`, or None for a local path (no version). Lines with an odd
        shape or unsafe token are skipped with a warning.
    """
    found: dict[tuple[str, str | None], tuple[str, str] | None] = {}
    for verb, args, _comment, number in statements(text):
        if verb != "replace":
            continue
        cut = args.index("=>") if "=>" in args else 0
        left = [arg.strip('"`') for arg in args[:cut]]
        right = [arg.strip('"`') for arg in args[cut + 1 :]]
        shaped = 1 <= len(left) <= 2 and 1 <= len(right) <= 2
        local = len(right) == 1
        if not shaped or not all(safe_token(arg) for arg in left + ([] if local else right)):
            _odd(app, verb, number)
            continue
        key = (left[0], left[1] if len(left) == 2 else None)
        found.setdefault(key, None if local else (right[0], right[1]))
    return found


def go_dependencies(app: AppFiles, text: str, sums: set[tuple[str, str]]) -> list[Dependency]:
    """Builds the Go dependencies from `go.mod` and go.sum (GO-AUDIT-AC01, AC02).

    Args:
        app: The app's files; odd `require` and `replace` lines are recorded.
        text: The `go.mod` text.
        sums: The `(module, version)` pairs of go.sum (empty without one).

    Returns:
        One dependency per require; a replaced module is the replacement,
        a local replacement has no resolved version.
    """
    replaced = replacements(app, text)
    dependencies: list[Dependency] = []
    for module, version, line, indirect in requires(app, text):
        key = (module, version) if (module, version) in replaced else (module, None)
        name: str = module
        resolved: str | None = version
        if key in replaced:
            target = replaced[key]
            name, resolved = target if target is not None else (module, None)
        resolved_from = None
        if resolved is not None:
            resolved_from = GO_SUM if (name, resolved) in sums else GO_MOD
        dependencies.append(
            Dependency(
                name=name,
                ecosystem="go",
                group="indirect" if indirect else "main",
                constraint=version,
                resolved=resolved,
                source=GO_MOD,
                line=line,
                resolved_from=resolved_from,
            )
        )
    return dependencies


def _token(app: AppFiles, found: dict[str, tuple[str, int]], name: str) -> str | None:
    """Gives a directive's value, or None when it is missing or unsafe.

    Args:
        app: The app's files; an unsafe value is recorded as invalid.
        found: The directives.
        name: `module` or `toolchain`.

    Returns:
        The value, or None.
    """
    if name not in found:
        return None
    value, line = found[name]
    if safe_token(value):
        return value
    app.fail(GO_MOD, f"{name} on line {line} has characters outside a module path or is too long")
    return None


def detect_go(root: Path, ref: AppRef, files: frozenset[str]) -> EcosystemResult:
    """Detects the Go version, toolchain, module path, dependencies and commands.

    Args:
        root: The project root.
        ref: The app.
        files: The project's files.

    Returns:
        What was found; `present` is False when there is no go.mod. Requires
        without a go.sum give a `lock_missing` warning (GO-AUDIT-AC02).
    """
    app = AppFiles(root, ref.name, ref.path, files)
    if GO_MOD not in app.names:
        return EcosystemResult("go", False)
    text = app.read(GO_MOD)
    found = directives(text) if text is not None else {}
    if text is not None and "module" not in found:
        app.fail(GO_MOD, "no module line")
    module = _token(app, found, "module")
    toolchain = _token(app, found, "toolchain")
    candidates: tuple[RuntimeValue, ...] = ()
    if "go" in found:
        value, line = found["go"]
        if len(value) <= GO_VERSION_MAX and GO_VERSION_RE.fullmatch(value) is not None:
            candidates = (RuntimeValue("go", value, GO_MOD, line, is_exact(value)),)
        else:
            app.fail(GO_MOD, f"go on line {line} is not a Go version or is too long")
    sum_text = app.read(GO_SUM)
    sums = read_go_sum(sum_text or "")
    dependencies = go_dependencies(app, text, sums) if text is not None else []
    warnings = [invalid_warning(ref.name, f, r) for f, r in app.invalid]
    if dependencies and not app.has(GO_SUM):
        warnings.append(
            StackWarning(
                "lock_missing",
                ref.name,
                (root_rel(ref.path, GO_MOD),),
                f"no go.sum for {ref.name}; Go versions are read from go.mod",
            )
        )
    return EcosystemResult(
        ecosystem="go",
        present=True,
        candidates=candidates,
        dependencies=tuple(dependencies),
        commands=Commands(test=GO_TEST, lint=GO_VET),
        warnings=tuple(warnings),
        module=module,
        toolchain=toolchain,
        test_files=GO_TEST_FILES,
    )
