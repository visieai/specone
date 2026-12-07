"""SARIF 2.1.0 for GitHub code scanning (spec: REVIEW-PUBLISH-AC06).

`build` turns the counted findings into one canonical SARIF document,
`check` checks the fields this module writes (the full JSON schema would
need a dependency), `encode` gzips and base64-encodes it, `write` saves the
file for the `sarif-file` output and `upload` sends it through
`GitHubClient.upload_sarif`. A refused or impossible upload is skipped with
a reason; only a rate limit is raised (PARTIAL-RUNS-AC02).
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from specone_review.findings import Finding, Severity
from specone_review.github import GitHubClient, GitHubError

VERSION = "2.1.0"
SCHEMA_URI = "https://json.schemastore.org/sarif-2.1.0.json"
TOOL_NAME = "specone-review"
AUTOMATION_ID = "specone-review/"
"""`runs[].automationDetails.id`; GitHub takes the category `specone-review` from it."""
LEVELS: Mapping[Severity, str] = {
    Severity.BLOCKER: "error",
    Severity.MAJOR: "error",
    Severity.MINOR: "warning",
    Severity.NIT: "note",
}
"""specone's severity to SARIF level mapping."""
MAX_RESULTS = 25_000
"""Results GitHub accepts in one upload."""
MAX_GZIP_BYTES = 10 * 1024 * 1024
"""Gzipped size GitHub accepts in one upload."""
REFUSED = frozenset({403, 404, 413, 422})
"""Statuses that mean code scanning is not available or the upload was rejected."""


def _location(found: Finding, heading_lines: Mapping[str, int]) -> dict[str, Any]:
    """Returns the physical location: code lines, or the AC heading in its `spec.md`."""
    if found.location is not None:
        uri, region = (
            found.location.path,
            {"startLine": found.location.start_line, "endLine": found.location.end_line},
        )
    else:
        line = heading_lines.get(found.ac_id or "", 1)
        uri, region = found.spec_path or "", {"startLine": line, "endLine": line}
    return {"physicalLocation": {"artifactLocation": {"uri": uri}, "region": region}}


def _key(item: Mapping[str, Any]) -> tuple[str, int, str]:
    physical = item["locations"][0]["physicalLocation"]
    return (
        physical["artifactLocation"]["uri"],
        physical["region"]["startLine"],
        item["partialFingerprints"]["primaryLocationLineHash"],
    )


def build(
    findings: Sequence[Finding], *, heading_lines: Mapping[str, int], version: str
) -> dict[str, Any]:
    """Returns the SARIF document of `findings`.

    Args:
        findings: Every open finding that passed reproduction (`gate.counted`),
            at every severity: `min-severity` and `max-comments` limit only
            inline comments.
        heading_lines: AC ID to the line of its heading in its `spec.md`,
            where an AC-level finding points.
        version: The tool version.

    Returns:
        The document: one run, rules sorted by ID, results sorted by path,
        line and fingerprint, so the same findings give the same document.
    """
    rules = sorted({f"{f.lens}/{f.rule}" for f in findings})
    results = sorted(
        (
            {
                "ruleId": f"{f.lens}/{f.rule}",
                "level": LEVELS[f.severity],
                "message": {"text": f.summary},
                "locations": [_location(f, heading_lines)],
                "partialFingerprints": {"primaryLocationLineHash": f.fingerprint},
                "properties": {"severity": f.severity.label, "ac": f.ac_id or ""},
            }
            for f in {f.fingerprint: f for f in findings}.values()
        ),
        key=_key,
    )
    return {
        "$schema": SCHEMA_URI,
        "version": VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": TOOL_NAME,
                        "version": version,
                        "rules": [{"id": rule, "name": rule} for rule in rules],
                    }
                },
                "automationDetails": {"id": AUTOMATION_ID},
                "results": results,
            }
        ],
    }


def _result_problems(index: int, item: Any) -> list[str]:
    if not isinstance(item, Mapping):
        return [f"results[{index}] is not an object"]
    problems = []
    if not isinstance(item.get("ruleId"), str) or not item.get("ruleId"):
        problems.append(f"results[{index}].ruleId is missing")
    if item.get("level") not in LEVELS.values():
        problems.append(f"results[{index}].level is not a SARIF level")
    if not isinstance((item.get("message") or {}).get("text"), str):
        problems.append(f"results[{index}].message.text is missing")
    locations = item.get("locations")
    try:
        physical = locations[0]["physicalLocation"]  # type: ignore[index]
        ok = isinstance(physical["artifactLocation"]["uri"], str) and (
            isinstance(physical["region"]["startLine"], int) and physical["region"]["startLine"] > 0
        )
    except (KeyError, IndexError, TypeError):
        ok = False
    if not ok:
        problems.append(f"results[{index}].locations has no valid physical location")
    fingerprints = item.get("partialFingerprints")
    if not isinstance(fingerprints, Mapping) or not isinstance(
        fingerprints.get("primaryLocationLineHash"), str
    ):
        problems.append(f"results[{index}].partialFingerprints.primaryLocationLineHash is missing")
    return problems


def check(doc: Mapping[str, Any]) -> list[str]:
    """Returns what is wrong with the fields this module writes; empty when fine.

    Checks the version, `$schema`, one run with the tool name, and each
    result's `ruleId`, `level`, `message.text`, location and fingerprint.
    """
    problems = []
    if doc.get("version") != VERSION:
        problems.append(f"version is not {VERSION}")
    if not isinstance(doc.get("$schema"), str):
        problems.append("$schema is missing")
    runs = doc.get("runs")
    if not isinstance(runs, list) or len(runs) != 1 or not isinstance(runs[0], Mapping):
        return [*problems, "runs must hold exactly one run"]
    run = runs[0]
    driver = (run.get("tool") or {}).get("driver") or {}
    if driver.get("name") != TOOL_NAME:
        problems.append("tool.driver.name is not specone-review")
    results = run.get("results")
    if not isinstance(results, list):
        return [*problems, "results is not a list"]
    for index, item in enumerate(results):
        problems += _result_problems(index, item)
    return problems


def encode(doc: Mapping[str, Any]) -> tuple[str, int]:
    """Returns the document gzipped then base64-encoded, and the gzip size.

    The gzip `mtime` is 0, so the same document always gives the same bytes.
    """
    raw = gzip.compress(json.dumps(doc, sort_keys=True).encode("utf-8"), mtime=0)
    return base64.b64encode(raw).decode("ascii"), len(raw)


def write(doc: Mapping[str, Any], path: Path) -> None:
    """Writes the document as JSON to `path` (the `sarif-file` output)."""
    path.write_text(
        json.dumps(doc, sort_keys=True, indent=1) + "\n", encoding="utf-8", newline="\n"
    )


def digest(doc: Mapping[str, Any], commit_sha: str) -> str:
    """Returns a short digest of the document and the commit it is for (REVIEW-PUBLISH-AC06).

    A reused run whose digest equals the one in the last summary uploads
    nothing; another document or another head commit always uploads.
    """
    data = json.dumps(doc, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(f"{commit_sha}\n{data}".encode()).hexdigest()[:16]


def upload(
    github: GitHubClient, doc: Mapping[str, Any], *, commit_sha: str, ref: str
) -> str | None:
    """Uploads the document to code scanning, or says why not.

    Nothing is sent when the document fails `check`, has more than
    `MAX_RESULTS` results, or gzips to more than `MAX_GZIP_BYTES` (both read
    at call time). A 403, 404, 413 or 422 that is not a rate limit means
    code scanning is not available or rejected the file: skipped.

    Args:
        github: The GitHub API.
        doc: The SARIF document.
        commit_sha: The head SHA the results are for.
        ref: `refs/pull/<n>/head`.

    Returns:
        None when uploaded; else the reason it was skipped.

    Raises:
        GitHubError: The upload is still rate limited, or failed otherwise.
    """
    problems = check(doc)
    if problems:
        return f"the SARIF file is not valid: {problems[0]}"
    count = sum(len(run.get("results") or []) for run in doc["runs"])
    if count > MAX_RESULTS:
        return f"{count} results is over GitHub's limit of {MAX_RESULTS}"
    b64, size = encode(doc)
    if size > MAX_GZIP_BYTES:
        return f"{size} bytes gzipped is over GitHub's limit of {MAX_GZIP_BYTES}"
    try:
        github.upload_sarif(commit_sha, ref, b64)
    except GitHubError as err:
        if err.rate_limited or err.status not in REFUSED:
            raise
        return f"code scanning is not available or refused the upload ({err.status})"
    return None
