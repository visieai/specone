"""A fixture project with several specs, for pipeline tests that need more than GREET.

Each `FixtureSpec` becomes a `spec.md` with `acs` ACs, a code file
`src/<name>.py` whose head changes `lines` lines (so the diff has
`2 * lines` changed lines), and a test file that does not change. AC IDs
are built with `tests.support.ac.ac_id`, so `specone validate` never reads
them as citations. `specone map` is left out of the payloads, so the mapping
uses each spec's front matter (REVIEW-MAP-AC01).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from tests.support.ac import ac_id

BASE_SHA = "a" * 40
HEAD_SHA = "b" * 40


@dataclass(frozen=True)
class FixtureSpec:
    """One spec of the fixture project.

    Attributes:
        spec_id: The spec ID (upper case letters).
        acs: Number of ACs, numbered from 1.
        untested: AC numbers no test mentions at base or head.
        lines: Lines the head changes in the spec's code file.
    """

    spec_id: str
    acs: int
    untested: frozenset[int] = field(default_factory=frozenset)
    lines: int = 1

    @property
    def name(self) -> str:
        """The lower-case name used in paths."""
        return self.spec_id.lower()

    @property
    def spec_path(self) -> str:
        """The `spec.md` path."""
        return f"specs/features/{self.name}/spec.md"

    @property
    def code_path(self) -> str:
        """The code file the spec covers."""
        return f"src/{self.name}.py"

    @property
    def test_path(self) -> str:
        """The test file the spec covers."""
        return f"tests/test_{self.name}.py"

    def ac_ids(self) -> list[str]:
        """Returns the spec's AC IDs, in order."""
        return [ac_id(self.spec_id, n) for n in range(1, self.acs + 1)]

    def spec_md(self) -> bytes:
        """Returns the `spec.md` text."""
        sections = "\n".join(
            f"### {ac}: Rule {n}\n\n- **Given** input {n}\n- **When** it runs\n"
            f"- **Then** result {n}\n"
            for n, ac in enumerate(self.ac_ids(), start=1)
        )
        return (
            f"---\nid: {self.spec_id}\ntitle: {self.name}\nstatus: draft\nowner: someone\n"
            f"code: [{self.code_path}]\ntests: [{self.test_path}]\ndepends_on: []\n"
            f"last_reviewed: 2026-12-01\n---\n\n# {self.name}\n\n## Acceptance criteria\n\n"
            f"{sections}"
        ).encode()


def commits(specs: Sequence[FixtureSpec]) -> dict[str, dict[str, bytes]]:
    """Returns the base and head commits of the fixture project."""
    base: dict[str, bytes] = {".specone/config.toml": b'specs_dir = "specs/features"\n'}
    head: dict[str, bytes] = {}
    for spec in specs:
        base[spec.spec_path] = spec.spec_md()
        base[spec.test_path] = b"def test_placeholder():\n    pass\n"
        base[spec.code_path] = "".join(f"v{i} = 0\n" for i in range(spec.lines)).encode()
        head[spec.code_path] = "".join(f"v{i} = 1\n" for i in range(spec.lines)).encode()
    return {BASE_SHA: base, HEAD_SHA: {**base, **head}}


def payloads(specs: Sequence[FixtureSpec]) -> dict[str, dict[str, Any]]:
    """Returns `specone validate`, `trace` and `stack` payloads (same for base and head)."""
    trace_specs: list[dict[str, Any]] = []
    for spec in specs:
        acs = [
            {
                "id": ac,
                "title": f"Rule {n}",
                "tests": [] if n in spec.untested else [{"file": spec.test_path, "line": 1}],
            }
            for n, ac in enumerate(spec.ac_ids(), start=1)
        ]
        trace_specs.append(
            {
                "id": spec.spec_id,
                "file": spec.spec_path,
                "tested": spec.acs - len(spec.untested),
                "total": spec.acs,
                "acs": acs,
            }
        )
    tested = sum(spec.acs - len(spec.untested) for spec in specs)
    return {
        "validate": {
            "schema": "specone.validate/1",
            "ok": True,
            "issues": [],
            "counts": {"errors": 0, "warnings": 0, "specs": len(specs)},
        },
        "trace": {
            "schema": "specone.trace/1",
            "ok": True,
            "specs": trace_specs,
            "skipped": [],
            "counts": {"tested": tested, "total": sum(s.acs for s in specs)},
        },
        "stack": {"schema": "specone.stack/1", "ok": True, "apps": []},
    }
