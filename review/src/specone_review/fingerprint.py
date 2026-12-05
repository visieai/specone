"""Fingerprints of findings (FINDINGS-STORE-AC01, AC02).

Fields are joined with NUL and hashed with SHA-256; line numbers are never
part of a fingerprint.
"""

from __future__ import annotations

import hashlib
import re

from specone_review.findings import Finding

_SPACE_RE = re.compile(r"\s+")


def normalize(code: str) -> str:
    """Collapses every whitespace run to one space and strips the ends."""
    return _SPACE_RE.sub(" ", code).strip()


def fingerprint(finding: Finding) -> str:
    """Returns the SHA-256 hex fingerprint of a finding.

    A code finding hashes lens, rule, path, normalized code and AC ID
    (FINDINGS-STORE-AC01); an AC-level finding hashes lens, rule, spec path,
    AC hash and AC ID (FINDINGS-STORE-AC02).

    Args:
        finding: The finding; its `fingerprint` field is ignored.

    Returns:
        The hex digest.
    """
    if finding.location is not None:
        parts = [finding.location.path, normalize(finding.location.code)]
    else:
        parts = [finding.spec_path or "", finding.ac_hash or ""]
    fields = [finding.lens, finding.rule, *parts, finding.ac_id or ""]
    return hashlib.sha256("\x00".join(fields).encode("utf-8")).hexdigest()


def short(fp: str, lens: str) -> str:
    """Returns the short form `<lens>/<first 6 hex>`."""
    return f"{lens}/{fp[:6]}"
