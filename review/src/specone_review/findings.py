"""Finding types shared by all modules (review/ARCHITECTURE.md, Shared types)."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Literal

Lens = Literal["ac-tested", "ac-implemented", "unrequested-change", "spec-drift", "correctness"]
Origin = Literal["deterministic", "llm"]


class Severity(enum.IntEnum):
    """Severity of a finding; a higher value is worse."""

    NIT = 0
    MINOR = 1
    MAJOR = 2
    BLOCKER = 3

    @classmethod
    def parse(cls, text: str) -> Severity:
        """Returns the severity named by `text` ("blocker", "major", "minor", "nit").

        Raises:
            ValueError: `text` names no severity.
        """
        try:
            return cls[text.upper()]
        except KeyError:
            raise ValueError(text) from None

    @property
    def label(self) -> str:
        """The lower-case name used in inputs, logs and summaries."""
        return self.name.lower()


@dataclass(frozen=True)
class Location:
    """Where a code finding points (head side).

    Attributes:
        path: POSIX path relative to the repository root.
        start_line: First line, 1-based.
        end_line: Last line, 1-based.
        code: The lines it points at (used for the fingerprint).
    """

    path: str
    start_line: int
    end_line: int
    code: str


@dataclass(frozen=True)
class Finding:
    """One finding of one lens.

    Attributes:
        lens: The check that raised it.
        rule: The specone slug, such as "no-test".
        severity: How bad it is.
        summary: At most three sentences.
        evidence: Why it was raised; never empty.
        origin: Whether a check without the LLM or the LLM raised it.
        ac_id: The AC it is about, if any.
        location: Code location; None for AC-level findings.
        spec_path: AC-level findings: the `spec.md` path.
        ac_hash: AC-level findings: the hash of the AC's text.
        passes: LLM passes that reported it (1 or 2).
        fingerprint: Set by `fingerprint.fingerprint`.
    """

    lens: Lens
    rule: str
    severity: Severity
    summary: str
    evidence: str
    origin: Origin
    ac_id: str | None
    location: Location | None
    spec_path: str | None
    ac_hash: str | None
    passes: int
    fingerprint: str
