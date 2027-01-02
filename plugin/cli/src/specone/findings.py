"""Review findings, the SARIF file and the blocker guard (spec: CLI-FINDINGS).

Checks reviewer output, merges it into `review.sarif` next to `spec.md`, and
registers a state guard that refuses moves to `verifying` while a blocker is
open. `scope` decides what a review covers (SKILL-REVIEW-AC01) and `waive`
records the owner's reason type and reason (WAIVE-ONE-AC01). The SARIF file is the
only store: each result carries the full specone finding under `properties`.
The check and SARIF functions are public so `audit.py` (CLI-AUDIT) can reuse
them.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import sys
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, cast

from specone import __version__, secrets, trace
from specone.branch import branch_start, commit_files, scope_re, spec_branches
from specone.command import (
    Result,
    SpeconeError,
    Subparsers,
    UsageError,
    add_command,
    global_flags,
)
from specone.knowledge import _TEST_TASK_RE
from specone.project import Project, app_for, spec_test
from specone.secrets import read_text_bounded
from specone.spec import SARIF_NAME, Spec, load_specs, relative
from specone.state import (
    REVIEW_ROUND_LIMIT,
    Move,
    Refusal,
    asked_at,
    find_spec,
    load_state,
    local_file,
    locked,
    now_iso,
    parse_time,
    register_guard,
    state_path,
    update_state,
    write_json_atomic,
    write_text_atomic,
)
from specone.tools import CONFIG_FILE, not_proof_file
from specone.workflow import (
    DIRTY_OTHER_TREE,
    DIRTY_UNKNOWN,
    END_REVIEW_LENSES,
    command_sha256,
    committed_tasks,
    dirty_feature_files,
    implementing_start,
    load_design,
    narrowed_test,
    outside_spec_folder,
    same_command,
    spec_scoped_test,
)

SEVERITIES = ("blocker", "major", "minor", "nit")
# FIX-BATCH-AC01: every lens specone records: the end review's lenses, the task
# review's `task`, and the review Action's `Lens`.
KNOWN_LENSES = (
    *END_REVIEW_LENSES,
    "task",
    "ac-tested",
    "ac-implemented",
    "unrequested-change",
    "spec-drift",
    "correctness",
)
LEVELS: dict[str, str] = {"blocker": "error", "major": "error", "minor": "warning", "nit": "note"}
SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SLUG_MAX = 64
AC_ID_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*-AC\d{2,3}$")
CWE_RE = re.compile(r"^CWE-\d+$")
FINDING_ID_RE = re.compile(r"^F(\d+)$")
INPUT_FIELDS = (
    "lens",
    "severity",
    "slug",
    "file",
    "line",
    "ac",
    "summary",
    "evidence",
    "verified",
    "cwe",
    "fix",
    "drift_ac",
)
DRIFT_SEVERITIES = ("minor", "nit")  # DRIFT-CHECK-AC02: drift never blocks
STATUSES = ("open", "fixed", "waived")
CLOSED = ("waived",)  # never marked fixed, never reopened (D0034)
# WAIVE-ONE-AC01: the reason types of a waiver, as GitHub code scanning names them.
WAIVER_TYPES = ("false-positive", "accepted-risk", "wont-fix")
# WAIVE-ONE-AC04: an older specone stored a finding the owner accepted as `accepted`.
LEGACY_ACCEPTED = "accepted"
LEGACY_REASON = "accepted in review"


@dataclass(frozen=True)
class FieldError:
    """A problem with one field of one finding.

    Attributes:
        index: The finding's position in the input, or None for the input.
        field: The failing field name.
        message: What is wrong.
    """

    index: int | None
    field: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON form.

        Returns:
            `{"index", "field", "message"}`.
        """
        return {"index": self.index, "field": self.field, "message": self.message}


def parse_input(text: str) -> list[object]:
    """Parses reviewer output: a return object with `findings`, or a bare list.

    Args:
        text: The JSON text.

    Returns:
        The findings, not yet checked.

    Raises:
        SpeconeError: When the text is not JSON or has another shape.
    """
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as err:  # also a number of over 4,300 digits
        raise SpeconeError(f"findings input: not valid JSON: {err}") from err
    if isinstance(data, list):
        return list(data)
    if isinstance(data, dict) and isinstance(data.get("findings"), list):
        return list(data["findings"])
    raise SpeconeError("findings input: expected a list or an object with a `findings` list")


def _is_text(value: object) -> bool:
    """Tells whether a value is a non-empty string.

    Args:
        value: Any value.

    Returns:
        True for a string with non-space content.
    """
    return isinstance(value, str) and bool(value.strip())


def _file_problem(value: object) -> str | None:
    """Checks a finding's `file` value (a non-empty relative POSIX path).

    Args:
        value: The value (not None).

    Returns:
        The problem, or None when the path is fine.
    """
    if not _is_text(value):
        return "must be a non-empty relative path"
    path = cast(str, value)
    if "\\" in path or path.startswith("/") or re.match(r"^[A-Za-z]:", path):
        return "must be a relative POSIX path"
    if ".." in PurePosixPath(path).parts:
        return "must not contain `..`"
    return None


def _check_one(
    index: int,
    item: dict[str, Any],
    lens: str | None,
    ac_ids: Collection[str] | None,
    drift_acs: Collection[str] | None = None,
) -> Iterator[FieldError]:
    """Checks one finding.

    Args:
        index: The finding's position in the input.
        item: The finding.
        lens: The expected lens, or None to accept any lens slug.
        ac_ids: The spec's AC IDs, or None to accept any AC-shaped ID.
        drift_acs: The AC IDs of the project's other specs, or None to accept
            any AC-shaped `drift_ac` (DRIFT-CHECK-AC02).

    Yields:
        One error per failing field.
    """
    for key in item:
        if key not in INPUT_FIELDS:
            yield FieldError(index, str(key), "unknown field")
    value = item.get("lens")
    if not isinstance(value, str) or not SLUG_RE.match(value):
        yield FieldError(index, "lens", "must be a lens name such as `security`")
    elif lens is not None and value != lens:
        yield FieldError(index, "lens", f"is {value!r} but --lens is {lens!r}")
    if item.get("severity") not in SEVERITIES:
        yield FieldError(index, "severity", f"must be one of {', '.join(SEVERITIES)}")
    slug = item.get("slug")
    if not isinstance(slug, str) or not SLUG_RE.match(slug) or len(slug) > SLUG_MAX:
        yield FieldError(index, "slug", "must be lower-case words joined by `-`, at most 64")
    ac = item.get("ac")
    if ac is not None:
        if not isinstance(ac, str) or not AC_ID_RE.match(ac):
            yield FieldError(index, "ac", "must be an AC ID or null")
        elif ac_ids is not None and ac not in ac_ids:
            yield FieldError(index, "ac", f"{ac} is not an AC of this spec")
    file = item.get("file")
    line = item.get("line")
    if file is None:
        if ac is None:
            yield FieldError(index, "file", "is required unless the finding names an AC")
        if line is not None:
            yield FieldError(index, "line", "needs a file")
    else:
        problem = _file_problem(file)
        if problem is not None:
            yield FieldError(index, "file", problem)
        if isinstance(line, bool) or not isinstance(line, int) or line < 1:
            yield FieldError(index, "line", "must be an integer >= 1 when a file is given")
    for name in ("summary", "evidence"):
        if not _is_text(item.get(name)):
            yield FieldError(index, name, "must be a non-empty string")
    if item.get("verified") is not False:
        yield FieldError(index, "verified", "must be false in Phase 1")
    cwe = item.get("cwe")
    if cwe is not None and (not isinstance(cwe, str) or not CWE_RE.match(cwe)):
        yield FieldError(index, "cwe", "must look like CWE-89")
    fix = item.get("fix")
    if fix is not None and not isinstance(fix, str):
        yield FieldError(index, "fix", "must be a string")
    drift = item.get("drift_ac")
    if drift is None:
        return
    if not isinstance(drift, str) or not AC_ID_RE.match(drift):
        yield FieldError(index, "drift_ac", "must be an AC ID of another spec, or null")
    elif item.get("lens") != "spec-compliance":
        yield FieldError(index, "drift_ac", "is allowed only with lens `spec-compliance`")
    elif item.get("severity") not in DRIFT_SEVERITIES:
        yield FieldError(index, "drift_ac", "needs severity `minor` or `nit`; drift never blocks")
    elif ac_ids is not None and drift in ac_ids:
        yield FieldError(index, "drift_ac", f"{drift} is an AC of this spec, not another spec")
    elif drift_acs is not None and drift not in drift_acs:
        yield FieldError(index, "drift_ac", f"{drift} is not an AC of another spec")


MAX_LOCATION_BYTES = 8 * 1024 * 1024


def _known_to_git(root: Path, rel: str) -> bool:
    """Tells whether git has any commit that touched a path (a deleted file)."""
    # Only this branch's history: a file on another branch is not part of the change.
    out = secrets.git(root, "--literal-pathspecs", "log", "-1", "--format=%H", "HEAD", "--", rel)
    return bool(out and out.strip())


def check_locations(root: Path, findings: Sequence[dict[str, Any]]) -> list[FieldError]:
    """Checks that each finding names a real file and a line inside it (AC01).

    A file is real when it is in the working tree inside the root, or git
    knows it (a file the change deletes). The line is checked only for a
    readable file in the tree; a secret file is never opened (CLI-PROJECT-AC03).

    Args:
        root: The project root.
        findings: The checked findings.

    Returns:
        One error per invented file or line past the end of its file.
    """
    errors: list[FieldError] = []
    top = root.resolve()
    for index, item in enumerate(findings):
        rel = item.get("file")
        if not isinstance(rel, str) or not rel:
            continue
        posix = PurePosixPath(rel)
        full = root / rel
        inside = not posix.is_absolute() and ".." not in posix.parts
        if inside and not full.resolve().is_relative_to(top):
            inside = False
        if not inside:
            errors.append(FieldError(index, "file", f"{rel} is not a file inside the project"))
            continue
        if not full.exists():
            if not _known_to_git(root, rel):
                errors.append(FieldError(index, "file", f"{rel} does not exist"))
            continue
        if full.is_dir():
            errors.append(FieldError(index, "file", f"{rel} is a folder, not a file"))
            continue
        line = item.get("line")
        if not isinstance(line, int) or secrets.is_secret(full):
            continue
        if not secrets.is_regular_file(full):
            continue
        try:
            if full.stat().st_size > MAX_LOCATION_BYTES:
                continue  # too big to count its lines: the line is not checked
            data = secrets.read_bounded(full, MAX_LOCATION_BYTES)
        except OSError:
            continue
        count = len(data.decode("utf-8", errors="replace").splitlines())
        if line > count:
            errors.append(FieldError(index, "line", f"{rel} has {count} lines, not {line}"))
    return errors


def check_findings(
    items: Sequence[object],
    *,
    lens: str | None,
    ac_ids: Collection[str] | None,
    drift_acs: Collection[str] | None = None,
) -> tuple[list[dict[str, Any]], list[FieldError]]:
    """Checks reviewer findings.

    Args:
        items: The findings from `parse_input`.
        lens: The expected lens, or None to accept any lens slug.
        ac_ids: The spec's AC IDs, or None to accept any AC-shaped ID.
        drift_acs: The other specs' AC IDs for `drift_ac` (DRIFT-CHECK-AC02).

    Returns:
        The normalized findings (every input field present, missing ones
        None) and the errors. The findings list is empty when there are
        errors.
    """
    errors: list[FieldError] = []
    normalized: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(FieldError(index, "finding", "must be an object"))
            continue
        found = list(_check_one(index, item, lens, ac_ids, drift_acs))
        errors.extend(found)
        if not found:
            clean = {key: item.get(key) for key in INPUT_FIELDS}
            if clean["drift_ac"] is None:
                del clean["drift_ac"]  # stored only on a drift finding
            for name in ("summary", "evidence", "fix"):
                if name in clean:
                    clean[name] = secrets.mask_secret_values(clean[name])  # AC01, D0019
            normalized.append(clean)
    return ([] if errors else normalized), errors


def duplicate_keys(
    normalized: Sequence[dict[str, Any]], same_as: Sequence[object]
) -> list[FieldError]:
    """Refuses two findings with the same lens, slug, file and ac (INPUT-ROBUST-AC05).

    Args:
        normalized: The checked findings, one per input item.
        same_as: The `same_as` of each item; an item with one is left to
            the `same_as` checks (FINDING-SAME-AS-AC02 `run_collision`).

    Returns:
        One error per finding whose key an earlier one has, naming both
        1-based item numbers.
    """
    errors: list[FieldError] = []
    first: dict[tuple[str, str, str, str], int] = {}
    for index, (item, target) in enumerate(zip(normalized, same_as, strict=True)):
        if target is not None:
            continue
        key = _key(item)
        if key not in first:
            first[key] = index
            continue
        file = f" and file `{item['file']}`" if item.get("file") else ""
        errors.append(
            FieldError(
                index,
                "slug",
                f"items {first[key] + 1} and {index + 1} have the same slug `{item['slug']}`"
                f"{file}; give each a unique slug or report it once",
            )
        )
    return errors


def sarif_result(finding: dict[str, Any]) -> dict[str, Any]:
    """Maps a stored finding to a SARIF 2.1.0 result.

    Args:
        finding: The stored finding.

    Returns:
        The result with `ruleId`, `level`, `message`, `locations` (when a
        file is set), `suppressions` (when waived) and `properties`; a fixed
        finding has `kind` `pass` and `level` `none` (FLOW-SHIP-AC04).
    """
    result: dict[str, Any] = {"ruleId": f"{finding['lens']}/{finding['slug']}"}
    if finding.get("status") == "fixed":
        result["kind"] = "pass"
        result["level"] = "none"
    else:
        result["level"] = LEVELS[finding["severity"]]
    result["message"] = {"text": finding["summary"]}
    if finding.get("file"):
        location: dict[str, Any] = {"artifactLocation": {"uri": finding["file"]}}
        if finding.get("line") is not None:
            location["region"] = {"startLine": finding["line"]}
        result["locations"] = [{"physicalLocation": location}]
    if finding.get("status") == "waived":
        waiver = finding.get("waiver") or {}
        suppression: dict[str, Any] = {
            "kind": "external",
            "status": "accepted",
            "justification": waiver.get("reason", ""),
        }
        if waiver.get("type"):  # WAIVE-ONE-AC01: the reason type
            suppression["properties"] = {"type": waiver["type"]}
        result["suppressions"] = [suppression]
    result["properties"] = dict(finding)
    return result


def sarif_log(
    findings: Sequence[dict[str, Any]], *, run_properties: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Builds a SARIF 2.1.0 log with one run.

    Args:
        findings: The stored findings, in the order to write them.
        run_properties: Properties of the run, for example the spec ID.

    Returns:
        The SARIF log.
    """
    results = [sarif_result(f) for f in findings]
    rules = [{"id": rule} for rule in sorted({r["ruleId"] for r in results})]
    run: dict[str, Any] = {
        "tool": {"driver": {"name": "specone", "version": __version__, "rules": rules}},
        "results": results,
    }
    if run_properties is not None:
        run["properties"] = dict(run_properties)
    return {"$schema": SARIF_SCHEMA, "version": "2.1.0", "runs": [run]}


def sarif_path(spec: Spec) -> Path:
    """Returns the SARIF file of a spec.

    Args:
        spec: The spec.

    Returns:
        `review.sarif` next to `spec.md`.
    """
    return spec.path.parent / SARIF_NAME


def _sarif_rel(spec: Spec) -> str:
    """Returns the SARIF file path relative to the project root.

    Args:
        spec: The spec.

    Returns:
        The POSIX path.
    """
    return (PurePosixPath(spec.rel_path).parent / SARIF_NAME).as_posix()


def _number(finding_id: str) -> int:
    """Returns the number of a finding ID.

    Args:
        finding_id: An ID such as `F3`.

    Returns:
        The number, or 0 when the ID has another shape.
    """
    match = FINDING_ID_RE.match(finding_id)
    return int(match.group(1)) if match else 0


def load_findings(spec: Spec) -> list[dict[str, Any]]:
    """Reads the stored findings from `review.sarif`.

    Args:
        spec: The spec.

    Returns:
        The findings sorted by number; [] when the file does not exist.

    Raises:
        SpeconeError: When the file cannot be read, is not JSON or is not a
            SARIF file written by specone. The message names the file.
    """
    path = sarif_path(spec)
    rel = _sarif_rel(spec)
    try:
        text = read_text_bounded(path)
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as err:
        raise SpeconeError(f"{rel}: cannot read it: {err}") from err
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as err:  # also a number of over 4,300 digits
        raise SpeconeError(f"{rel}: not valid JSON: {err}") from err
    bad = SpeconeError(f"{rel}: not a SARIF file written by specone")
    if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
        raise bad
    findings: list[dict[str, Any]] = []
    for run in data["runs"]:
        results = run.get("results") if isinstance(run, dict) else None
        if not isinstance(results, list):
            raise bad
        for result in results:
            props = result.get("properties") if isinstance(result, dict) else None
            if (
                not isinstance(props, dict)
                or not FINDING_ID_RE.match(str(props.get("id", "")))
                or props.get("status") not in (*STATUSES, LEGACY_ACCEPTED)
                or props.get("severity") not in SEVERITIES
                or not isinstance(props.get("lens"), str)
                or not isinstance(props.get("slug"), str)
                or not isinstance(props.get("summary"), str)
                or not isinstance(props.get("waiver"), (dict, type(None)))
                or not isinstance(props.get("acceptance"), (dict, type(None)))
            ):
                raise bad
            findings.append(_upgrade(dict(props)))
    findings.sort(key=lambda f: _number(f["id"]))
    return findings


def _upgrade(finding: dict[str, Any]) -> dict[str, Any]:
    """Reads an old accepted finding as an accepted-risk waiver (WAIVE-ONE-AC04).

    Args:
        finding: A stored finding as read.

    Returns:
        The same finding without the old `acceptance` key; an `accepted` one
        is `waived` with a `waiver` built from that `acceptance`.
    """
    acceptance = finding.pop("acceptance", None) or {}
    if finding["status"] != LEGACY_ACCEPTED:
        return finding
    finding["status"] = "waived"
    finding["waiver"] = {
        "by": acceptance.get("by"),
        "at": acceptance.get("at"),
        "type": "accepted-risk",
        "reason": LEGACY_REASON,
    }
    return finding


def _blocker_ids(findings: Sequence[dict[str, Any]]) -> list[str]:
    """Lists open blocker IDs.

    Args:
        findings: Stored findings.

    Returns:
        The IDs, sorted by number.
    """
    ids = [f["id"] for f in findings if f["severity"] == "blocker" and f["status"] == "open"]
    return sorted(ids, key=_number)


def open_blockers(spec: Spec) -> list[str]:
    """Lists the spec's open blocker findings.

    Args:
        spec: The spec.

    Returns:
        The IDs of findings with severity blocker and status open.
    """
    return _blocker_ids(load_findings(spec))


def _key(finding: dict[str, Any]) -> tuple[str, str, str, str]:
    """Returns the merge key of a finding.

    Args:
        finding: A normalized or stored finding.

    Returns:
        `(lens, slug, file or "", ac or "")`.
    """
    return (finding["lens"], finding["slug"], finding.get("file") or "", finding.get("ac") or "")


Baseline = Callable[[dict[str, Any]], dict[str, Any]]
"""Returns a finding's current baseline (FINDINGS-CLOSE)."""
KeepOpen = Callable[[dict[str, Any]], str | None]
"""Returns why an unreported finding stays open, or None to close it."""

CLAIMABLE = ("file unchanged", "no feature file changed")
"""The FINDINGS-CLOSE reasons a fixed claim can overcome (FIX-FIRST-AC01)."""
CLAIM_FIELDS = ("lens", "fixed", "same_as", "evidence", *INPUT_FIELDS)
"""The fields a fixed claim may carry; only lens, same_as and evidence count (FIX-FIRST-AC02)."""


@dataclass(frozen=True)
class Claims:
    """The fixed claims of one end review and what decides them (FIX-FIRST-AC01, AC02).

    Attributes:
        evidence: The masked evidence of each finding this run claims fixed.
        head: The run's HEAD, or None outside git.
        clean: Whether the run had no uncommitted feature change.
        full: Tells whether both end-review lenses are recorded clean at a commit.
        seen: Gives a finding's last reported commit, or None when unknown.
        older: Tells whether a commit is an ancestor of HEAD and not HEAD.
    """

    evidence: Mapping[str, str]
    head: str | None
    clean: bool
    full: Callable[[str], bool]
    seen: Callable[[dict[str, Any]], str | None]
    older: Callable[[str], bool]


def _check_same_as(
    stored: Sequence[dict[str, Any]],
    reported: Sequence[dict[str, Any]],
    same_as: Sequence[object],
    lens: str,
    task: str | None,
) -> list[str | None]:
    """Checks every `same_as` of a run before anything changes (FINDING-SAME-AS-AC02).

    Args:
        stored: The stored findings.
        reported: The normalized findings of this run.
        same_as: The `same_as` value of each reported finding (None when
            absent or null), aligned with `reported`.
        lens: The lens of this run.
        task: The plan task of a per-task review, or None.

    Returns:
        The checked finding ID of each reported finding, or None.

    Raises:
        SpeconeError: With exit code 1 (a data refusal, APPROVE-PR-AC04) and a
            message starting `bad_same_as:` for the first wrong value.
    """
    by_id = {f["id"]: f for f in stored}
    used: set[str] = set()
    claimed: dict[tuple[str, str, str, str], str] = {}
    checked: list[str | None] = []
    for index, (item, value) in enumerate(zip(reported, same_as, strict=True)):
        if value is None:
            checked.append(None)
            continue
        reason = _same_as_problem(by_id, item, value, lens, task, used, claimed)
        if reason is not None:
            shown = json.dumps(value)
            raise SpeconeError(
                f"bad_same_as: finding {index + 1} (same_as {shown}): {reason}", exit_code=1
            )
        used.add(cast(str, value))
        claimed[_key(item)] = cast(str, value)
        checked.append(cast(str, value))
    return checked


def _same_as_problem(
    by_id: dict[str, dict[str, Any]],
    item: dict[str, Any],
    value: object,
    lens: str,
    task: str | None,
    used: Collection[str],
    claimed: Mapping[tuple[str, str, str, str], str],
) -> str | None:
    """Says what is wrong with one `same_as` value (FINDING-SAME-AS-AC02).

    Args:
        by_id: The stored findings by ID.
        item: The normalized reported finding.
        value: Its `same_as` value (not None).
        lens: The lens of this run.
        task: The plan task of a per-task review, or None.
        used: The IDs already named by earlier `same_as` values of this run.
        claimed: The new keys earlier `same_as` values of this run gave, with
            the finding ID that took each.

    Returns:
        The reason, or None when the value is right.
    """
    if not isinstance(value, str) or not FINDING_ID_RE.fullmatch(value):
        return "must be a string F<number>"
    target = by_id.get(value)
    if target is None:
        return f"no stored finding {value}"
    if target["lens"] != lens:
        return f"{value} has lens {target['lens']}, not {lens}"
    if (target.get("file") or None) != (item.get("file") or None):
        return f"{value} is in file {target.get('file')}, not {item.get('file')}"
    if target.get("task") != task:
        return f"{value} is from task {target.get('task')}, not {task}"
    if target["status"] in CLOSED:
        return f"{value} is {target['status']}"
    if value in used:
        return f"{value} is used twice in this run"
    key = _key(item)
    # AUDIT-FIXES-AC03: a waived finding with this lens, slug and file never blocks its key.
    same_place = _key(target)[:3] == key[:3]
    other = next(
        (
            f
            for f in by_id.values()
            if f is not target and _key(f) == key and not (same_place and f["status"] in CLOSED)
        ),
        None,
    )
    if other is not None:
        return f"the new key is the key of {other['id']}"
    if key in claimed:
        return f"the new key is already given to {claimed[key]} in this run"
    return None


def _raised_match(
    stored: Sequence[dict[str, Any]],
    item: dict[str, Any],
    task: str | None,
    named: Collection[tuple[str, str, str, str]],
    claimed: Collection[str],
) -> dict[str, Any] | None:
    """Matches a report no open or fixed finding has the key of (AUDIT-FIXES-AC03).

    Args:
        stored: The findings, with those of this run.
        item: The normalized reported finding.
        task: The plan task of a per-task review, or None.
        named: The keys this run reports; a finding with one is never taken.
        claimed: The IDs this run claims fixed; they are never taken either.

    Returns:
        The waived finding whose severity covers the report; else, when a
        waived finding has the same lens, slug and file, the open one that
        takes the report; None for a new finding.
    """
    place = _key(item)[:3]
    same = [f for f in stored if _key(f)[:3] == place]
    waived = [f for f in same if f["status"] in CLOSED]
    if not waived:
        return None
    rank = SEVERITIES.index  # 0 is the highest
    level = rank(item["severity"])
    first = min(waived, key=lambda f: rank(f["severity"]))
    if level >= rank(first["severity"]):
        return first
    free = [
        f
        for f in same
        if f["status"] == "open"
        and f.get("task") == task
        and rank(f["severity"]) >= level
        and _key(f) not in named
        and f["id"] not in claimed
    ]
    return min(free, key=lambda f: _number(f["id"]), default=None)


def merge(
    stored: list[dict[str, Any]],
    reported: Sequence[dict[str, Any]],
    lens: str,
    task: str | None = None,
    *,
    baseline_of: Baseline,
    keep_open: KeepOpen,
    closer: dict[str, Any],
    kept: list[dict[str, str]],
    same_as: Sequence[str | None],
    claims: Claims | None = None,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Merges one review run of a lens into the stored findings.

    Args:
        stored: The stored findings (changed in place).
        reported: The normalized findings of this run.
        lens: The lens of this run.
        task: The plan task a per-task review covers (AC05), or None. Only
            findings of the same lens and task are marked fixed.
        baseline_of: Gives each reported finding its baseline, reset on every
            report (FINDINGS-CLOSE-AC05).
        keep_open: Decides whether an unreported open finding stays open
            (FINDINGS-CLOSE-AC01 to AC03, AC06).
        closer: The `fixed_by` record of this run (FINDINGS-CLOSE-AC04).
        kept: Receives `{id, reason}` for each finding kept open.
        same_as: The checked `same_as` ID of each reported finding, or None,
            aligned with `reported` (FINDING-SAME-AS-AC01). That finding
            takes the reported key and fields.
        claims: The fixed claims of an end review of an end-review lens, or
            None (FIX-FIRST): they decide the claimed findings of this lens
            and settle the other lens's stored claims.

    Returns:
        The stored findings, the IDs added and the IDs marked fixed.
    """
    now = now_iso()
    # AUDIT-FIXES-AC03: a waived finding may have the key of an open one; it is matched apart.
    by_key = {_key(f): f for f in stored if f["status"] not in CLOSED}
    by_id = {f["id"]: f for f in stored}
    next_number = max((_number(f["id"]) for f in stored), default=0) + 1
    added: list[str] = []
    seen: set[tuple[str, str, str, str]] = set()
    for item, target in zip(reported, same_as, strict=True):
        if target is not None:  # re-key first; the loop below then matches it
            moved = by_id[target]
            del by_key[_key(moved)]
            moved["slug"] = item["slug"]
            moved["ac"] = item["ac"]
            by_key[_key(moved)] = moved
    named = {_key(item) for item in reported}
    claimed = claims.evidence if claims is not None else {}
    for item in reported:
        key = _key(item)
        seen.add(key)
        current = by_key.get(key)
        if current is None:
            current = _raised_match(stored, item, task, named, claimed)
            if current is not None and current["status"] in CLOSED:
                continue  # AUDIT-FIXES-AC03: no report changes a waived finding
            if current is not None:
                del by_key[_key(current)]
                current["ac"] = item["ac"]
                by_key[key] = current
        if current is None:
            current = {
                "id": f"F{next_number}",
                **item,
                "status": "open",
                "first_seen": now,
                "seen_commit": closer.get("commit"),  # FIX-FIRST-AC01
                "fixed_at": None,
                "fixed_by": None,
                "waiver": None,
            }
            if task is not None:
                current["task"] = task
            current["baseline"] = baseline_of(current)
            next_number += 1
            stored.append(current)
            by_key[key] = current
            added.append(current["id"])
            continue
        for name in ("severity", "line", "summary", "evidence", "verified", "cwe", "fix"):
            current[name] = item[name]
        for name in ("drift_ac", "drift_ac_sha256"):  # DRIFT-CHECK-AC03: reset on a report
            if name in item:
                current[name] = item[name]
            else:
                current.pop(name, None)
        if current["status"] == "fixed":
            current["status"] = "open"
            current["fixed_at"] = None
            current["fixed_by"] = None
        current["baseline"] = baseline_of(current)  # reset on every report
        current["seen_commit"] = closer.get("commit")  # FIX-FIRST-AC01
        current.pop("fix_claim", None)  # FIX-FIRST-AC02: a report removes a claim
    fixed: list[str] = []
    for finding in stored:
        if finding["status"] != "open":
            continue
        same = finding["lens"] == lens and finding.get("task") == task
        if same and _key(finding) not in seen:
            reason, by_claim = _decide(finding, lens, claims, keep_open, now)
        elif claims is not None and finding.get("fix_claim") is not None and not same:
            reason, by_claim = _settle(finding, claims)  # the other lens's claim
        else:
            continue
        if reason is not None:
            kept.append({"id": finding["id"], "reason": reason})
            continue
        finding["status"] = "fixed"
        finding["fixed_at"] = now
        finding["fixed_by"] = {**closer, "at": now, **({"claim": True} if by_claim else {})}
        fixed.append(finding["id"])
    stored.sort(key=lambda f: _number(f["id"]))
    return stored, added, fixed


def _decide(
    finding: dict[str, Any],
    lens: str,
    claims: Claims | None,
    keep_open: KeepOpen,
    now: str,
) -> tuple[str | None, bool]:
    """Decides an unreported open finding of this run's lens (FIX-FIRST-AC01, AC02).

    Args:
        finding: The finding (its `fix_claim` is set or removed here).
        lens: The lens of this run.
        claims: The run's fixed claims, or None (a task run, another lens).
        keep_open: The FINDINGS-CLOSE rule.
        now: The run's time.

    Returns:
        Why it stays open (None to close it), and whether a claim closes it.
    """
    evidence = claims.evidence.get(finding["id"]) if claims is not None else None
    finding.pop("fix_claim", None)  # AC02: a run that does not claim it again removes it
    reason = keep_open(finding)
    if claims is None or evidence is None or reason not in CLAIMABLE:
        return reason, False  # unclaimed, its code changed, or unknown: as today
    if claims.head is None:
        return "claim needs git", False
    seen = claims.seen(finding)
    if seen is None:
        return "claim needs git", False
    if not claims.older(seen):
        return "claim at the reported commit", False
    if not claims.clean:
        return "claim dropped", False
    finding["fix_claim"] = {"lens": lens, "commit": claims.head, "evidence": evidence, "at": now}
    if claims.full(claims.head):
        return None, True
    return "claim waits for the other lens", False


def _settle(finding: dict[str, Any], claims: Claims) -> tuple[str | None, bool]:
    """Settles the other lens's stored claim at this end review (FIX-FIRST-AC01, AC02).

    Returns:
        None and True when this clean review completes a full two-lens review
        at the claim's commit; else `claim dropped`, with the claim removed.
    """
    claim = finding.get("fix_claim")
    commit = claim.get("commit") if isinstance(claim, dict) else None
    if claims.clean and commit is not None and commit == claims.head and claims.full(commit):
        return None, True
    finding.pop("fix_claim", None)
    return "claim dropped", False


def load_last_review(spec: Spec) -> dict[str, Any] | None:
    """Reads the last review record stored by `findings add` (SKILL-REVIEW-AC01).

    Args:
        spec: The spec.

    Returns:
        `{commit, spec_sha256, at}` from `runs[0].properties.last_review`, or
        None when there is no file or no record.
    """
    load_findings(spec)  # the same checks and messages for a bad file
    try:
        data = json.loads(read_text_bounded(sarif_path(spec)))
    except FileNotFoundError:
        return None
    runs = data["runs"]
    props = runs[0].get("properties") if runs else None
    record = props.get("last_review") if isinstance(props, dict) else None
    return dict(record) if isinstance(record, dict) else None


# A level-2 heading, as the spec parser reads it (HARDENING-AC03); trailing `#`
# marks are stripped in code, so a long line is read in linear time
# (FIX-BATCH-THREE-AC07).
H2_RE = re.compile(r"^##\s+(.*)$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


def ac_section_text(text: str) -> str:
    """Every line of every Acceptance criteria section, white space collapsed.

    Headings are found as the spec parser finds them (any case and spacing,
    never inside a code fence); fenced lines inside a section count. A fence
    closes only with the marker that opened it, and an unclosed one runs to
    the end of the file (FIX-BATCH-THREE-AC04). With no such section the
    whole file counts, so nothing is ever left unhashed.
    """
    kept: list[str] = []
    inside = found = False
    fence: str | None = None
    for line in text.splitlines():
        if fence_match := FENCE_RE.match(line):
            if fence is None:
                fence = fence_match.group(1)
            elif fence_match.group(1) == fence:
                fence = None
        elif fence is None and (heading := H2_RE.match(line)):
            title = heading.group(1).rstrip().rstrip("#").strip()
            inside = title.lower() == "acceptance criteria"
            found = found or inside
            continue
        if inside:
            kept.append(line)
    return " ".join(" ".join(kept if found else text.splitlines()).split())


def spec_ac_sha256(spec: Spec, fields: dict[str, Any] | None = None) -> str:
    """Hashes the Acceptance criteria section and the test fields (HARDENING-AC03).

    Every line of the section counts (wrapped lines and code blocks too); only
    white space is collapsed. The done step's own edits (status, History)
    leave it unchanged. `fields` replaces the spec's own `test_fields`
    (REVIEW-SKIP-AC04 hashes the `tests` list of an older commit).
    """
    from specone.approve import _json_hash, test_hash  # approve imports state peers

    section = ac_section_text(spec.path.read_text(encoding="utf-8", errors="replace"))
    tests = test_hash(spec) if fields is None else _json_hash(fields)
    return hashlib.sha256(f"{section}\0{tests}".encode()).hexdigest()


def same_review_spec(last: dict[str, Any], spec: Spec) -> bool:
    """Tells whether the spec still matches the recorded review (HARDENING-AC03).

    A review that stored `ac_sha256` compares it; an older one compares the
    whole file (`spec_sha256`).
    """
    if isinstance(last.get("ac_sha256"), str):
        return bool(last["ac_sha256"] == spec_ac_sha256(spec))
    return bool(last.get("spec_sha256") == spec_sha256(spec))


def same_reuse_spec(project: Project, spec: Spec, stored: object, commit: object) -> bool:
    """Tells whether the ACs and test fields still match a stored AC hash, for reuse.

    Besides an equal hash, a `tests` list that only grew since `commit`
    counts as the same (REVIEW-SKIP-AC04): the hash is taken again with the
    `tests` list `spec.md` had at `commit`, and it must equal `stored`. A
    changed AC or `test` field, or a removed `tests` entry, still differs.

    Args:
        project: The project.
        spec: The spec.
        stored: The recorded `ac_sha256`.
        commit: The commit that hash was recorded at.

    Returns:
        True when the spec still matches the stored hash.
    """
    from specone.approve import test_fields  # approve imports state peers

    if not isinstance(stored, str):
        return False
    if stored == spec_ac_sha256(spec):
        return True
    old = _spec_at(project, spec, commit)
    if old is None:
        return False
    before, now = test_fields(old), test_fields(spec)
    if before["test"] != now["test"] or not set(before["tests"] or []) <= set(now["tests"] or []):
        return False
    return spec_ac_sha256(spec, {"test": now["test"], "tests": before["tests"]}) == stored


def spec_sha256(spec: Spec) -> str:
    """Returns the SHA-256 of the whole `spec.md` file.

    Args:
        spec: The spec.

    Returns:
        The hex digest.
    """
    return hashlib.sha256(spec.path.read_bytes()).hexdigest()


def _write(
    spec: Spec, findings: Sequence[dict[str, Any]], last_review: dict[str, Any] | None
) -> None:
    """Writes `review.sarif` (the caller holds the lock).

    Args:
        spec: The spec.
        findings: The stored findings.
        last_review: The last review record to keep, or None.
    """
    for finding in findings:
        finding.setdefault("fixed_by", None)  # older findings too, on any write (AC04)
    props: dict[str, Any] = {"spec_id": spec.id}
    if last_review is not None:
        props["last_review"] = last_review
    write_json_atomic(sarif_path(spec), sarif_log(findings, run_properties=props))


@register_guard
def _major_guard(move: Move) -> list[Refusal]:
    """Refuses `done` while a major finding is open (AC03, owner plan C.5 and C.6).

    A major finding is fixed before going on, or the owner closes it with
    `findings waive` (WAIVE-ONE-AC03).

    Args:
        move: The requested move.

    Returns:
        One forceable `open_majors` refusal, or nothing.
    """
    if move.to != "done" or not sarif_path(move.spec).is_file():
        return []
    ids = sorted(
        (
            f["id"]
            for f in load_findings(move.spec)
            if f["severity"] == "major" and f["status"] == "open"
        ),
        key=_number,
    )
    if not ids:
        return []
    return [
        Refusal(
            "open_majors",
            f"open major findings: {', '.join(ids)}; fix them and run the review again, or "
            f"the owner closes one with `specone findings waive {move.spec.id} {ids[0]} "
            "--type <type> --reason <text>`",
            True,
        )
    ]


@register_guard
def _task_review_guard(move: Move) -> list[Refusal]:
    """Refuses leaving `implementing` before each code task was reviewed (AC05).

    With 2 or more code tasks of this build (a task commit since the spec
    last entered `implementing`, TASK-REVIEW-SINCE) in a full-lane plan without
    a host plan, each of them but the last needs a task review (`findings add
    --task`), and no task-lens blocker or major of any build may be open
    (owner plan C.6).

    Args:
        move: The requested move.

    Returns:
        One forceable `task_review_missing` refusal, or nothing.
    """
    if move.frm != "implementing" or move.to not in ("reviewing", "verifying"):
        return []
    if move.state.get("lane") != "full":
        return []
    design = load_design(move.spec)
    if design is None or _host_plan(design.path):
        return []
    # TASK-REVIEW-SINCE: only tasks with a task commit in this build count; the
    # build starts when the spec last entered implementing (not from blocked).
    start = implementing_start(move.state)
    history = move.state.get("history") or []
    entry = history[start - 1] if 0 < start <= len(history) else None
    since = entry.get("at") if isinstance(entry, dict) else None
    built = committed_tasks(move.project, move.spec, since if isinstance(since, str) else None)
    code = [t for t in design.tasks if t.id in built and not _TEST_TASK_RE.search(t.text)]
    if len(code) < 2:
        return []
    last = load_last_review(move.spec) if sarif_path(move.spec).is_file() else None
    reviews = last.get("task_reviews") if last else None
    reviewed = set(reviews) if isinstance(reviews, dict) else set()
    missing = [str(t.id) for t in code[:-1] if t.id not in reviewed]
    open_ids = []
    if sarif_path(move.spec).is_file():
        open_ids = [
            f["id"]
            for f in load_findings(move.spec)
            if f.get("task") is not None
            and f["status"] == "open"
            and f["severity"] in ("blocker", "major")
        ]
    if not missing and not open_ids:
        return []
    parts = []
    if missing:
        parts.append(
            f"no task review for task {', '.join(missing)}; run `specone findings scope "
            f"{move.spec.id} --task <n>` and record the reviewer with "
            f"`specone findings add {move.spec.id} --lens <lens> --task <n>`"
        )
    if open_ids:
        parts.append(f"open task-review findings: {', '.join(open_ids)}; fix them first")
    return [Refusal("task_review_missing", "; ".join(parts), True)]


def _host_plan(path: Path) -> bool:
    """Tells whether design.md names a host plan (its `## Host plan` is not "None.")."""
    try:
        text = read_text_bounded(path)
    except (OSError, UnicodeDecodeError):
        return False
    body: list[str] = []
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip().lower() == "host plan"
            continue
        if inside and line.strip() and not line.lstrip().startswith("<!--"):
            body.append(line.strip())
    return bool(body) and body[0] != "None."


@register_guard
def _blocker_guard(move: Move) -> list[Refusal]:
    """Refuses a move to `verifying` or `done` while a blocker finding is open (AC03).

    Args:
        move: The requested move.

    Returns:
        One `open_blockers` refusal (not forceable), or nothing.
    """
    to_verifying = move.to == "verifying" and move.frm in ("reviewing", "implementing")
    if not to_verifying and move.to != "done":
        return []
    if move.state.get("last_review") and not os.path.lexists(sarif_path(move.spec)):
        return [Refusal("review_missing", "review.sarif is missing; run the review again", False)]
    ids = open_blockers(move.spec)
    if not ids:
        return []
    return [
        Refusal(
            "open_blockers",
            f"open blocker findings: {', '.join(ids)}; fix them, or run "
            f"`specone findings waive {move.spec.id} {ids[0]} --type <type> --reason <text>`",
            False,
        )
    ]


def register(subparsers: Subparsers) -> None:
    """Registers `specone findings add|waive|list|scope|fixcheck|synced`.

    `accept` only refuses (WAIVE-ONE-AC03).

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(subparsers, "findings", "record or waive review findings")
    actions = parser.add_subparsers(dest="findings_action", metavar="<action>", required=True)
    add = actions.add_parser(
        "add", parents=[global_flags()], help="record the findings of one review lens"
    )
    add.add_argument("id", metavar="ID", help="spec ID or folder name")
    add.add_argument("--lens", required=True, help="review lens, for example security")
    add.add_argument(
        "--input",
        default="-",
        metavar="FILE",
        help=(
            "reviewer output as JSON (default: stdin): a list of findings, each "
            '{"severity": "blocker|major|minor|nit", "slug": "...", "file": "path", '
            '"line": 1, "ac": "ID-AC01", "summary": "...", "evidence": "...", '
            '"verified": false}; file and line may be left out when ac is given'
        ),
    )
    add.add_argument(
        "--task",
        metavar="N",
        help="review of plan task N only; the last full review stays as it is",
    )
    waive = actions.add_parser(
        "waive", parents=[global_flags()], help="waive findings with a reason type and a reason"
    )
    waive.add_argument("id", metavar="ID", help="spec ID or folder name")
    waive.add_argument(
        "findings", nargs="+", metavar="finding", help="finding IDs, for example F1 F2"
    )
    waive.add_argument("--type", help=f"the reason type: {', '.join(WAIVER_TYPES)}")
    waive.add_argument("--by", help="who waives them (default: git config user.name)")
    waive.add_argument("--reason", required=True, help="why they are waived (`-` reads stdin)")
    # WAIVE-ONE-AC03: removed; no `help`, so `--help` does not list it. It only refuses.
    accept = actions.add_parser("accept", parents=[global_flags()])
    accept.add_argument("words", nargs="*")
    accept.add_argument("--by")  # an old command line still gets the waive command
    shown = actions.add_parser(
        "list", parents=[global_flags()], help="print the stored findings and their status"
    )
    shown.add_argument("id", metavar="ID", help="spec ID or folder name")
    scope = actions.add_parser(
        "scope",
        parents=[global_flags()],
        help="what a review covers: base commit, changed files and the diff file",
    )
    scope.add_argument("id", metavar="ID", help="spec ID or folder name")
    scope.add_argument("--base", metavar="REF", help="review from this commit or branch")
    scope.add_argument(
        "--task",
        metavar="N",
        help="only plan task N: its commits (subject scope `(<ID>)`, trailer `Task: N`)",
    )
    scope.add_argument(
        "--full",
        action="store_true",
        help=(
            "verify's spec sync: the whole branch since it left main or master (the last "
            "review is ignored; with no merge base, or off the spec's branch, the first "
            "matched red run), without secret files; with no base it exits 1"
        ),
    )
    scope.add_argument(
        "--fixes",
        action="store_true",
        help=(
            "with --task: only the task's commits since its last task review, each "
            "against its parent; else the whole task, with the reason"
        ),
    )
    fixcheck = actions.add_parser(
        "fixcheck",
        parents=[global_flags()],
        help="check a small fix: one failing-test commit after --since, then a small fix",
    )
    fixcheck.add_argument("id", metavar="ID", help="spec ID or folder name")
    fixcheck.add_argument(
        "--since", required=True, metavar="COMMIT", help="HEAD when the small-fix agent started"
    )
    synced = actions.add_parser(
        "synced",
        parents=[global_flags()],
        help="record a clean spec sync at HEAD (used by the review and verify steps)",
    )
    synced.add_argument("id", metavar="ID", help="spec ID or folder name")
    parser.set_defaults(run=run)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone findings add|waive|list|scope`.

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.findings/1` result, or `specone.findings-scope/1` for scope.

    Raises:
        UsageError: For a bad lens name, an empty `--reason`, or no `--by` and no
            usable git name.
        SpeconeError: For unreadable input, a corrupt SARIF file, or a finding
            that cannot be waived.
    """
    action = args.findings_action
    if action == "add":
        if args.lens not in KNOWN_LENSES:  # FIX-BATCH-AC01: refuse before anything is recorded
            known = ", ".join(KNOWN_LENSES)
            raise UsageError(f"unknown_lens: --lens {args.lens!r} is not one of {known}")
        spec = find_spec(project, args.id)
        # JSON-CONTRACT-AC05: an unreadable state.json fails before review.sarif is written.
        load_state(project, str(spec.id), spec=spec)
        lock = _local_file(project, spec)
        task = _task_arg(args.task)
        dirty = task is None and bool(dirty_feature_files(project, spec))
        result = _add(
            spec,
            args.lens,
            _read_input(args.input),
            lock,
            root=project.root,
            task=task,
            dirty=dirty,
            project=project,
        )
        last = load_last_review(spec) if result.exit_code == 0 and task is None else None
        if last is not None:
            # CLI-FINDINGS-AC03: the state notes the review, so a lost review.sarif shows.
            noted = {"commit": last.get("commit"), "at": last.get("at")}
            update_state(project, str(spec.id), lambda s: s.update(last_review=noted))
        return result
    if action == "list":  # HUMAN-ONLY-AC05: the skills check a waiver the owner ran
        spec = find_spec(project, args.id)
        return _result(spec, load_findings(spec), counts=False, waivers=True)
    if action == "accept":
        raise UsageError(_accept_removed(args.words))
    if action == "scope":
        task = _task_arg(args.task)
        if args.full and (task is not None or args.base is not None):
            other = "--task" if task is not None else "--base"
            raise UsageError(f"--full and {other} cannot be used together")  # FULL-DIFF-AC03
        if task is not None and args.base is not None:
            raise UsageError("--task and --base cannot be used together")
        if args.fixes and task is None:
            raise UsageError("--fixes needs --task N")  # REVIEW-COST-AC02
        return _scope(
            project, find_spec(project, args.id), args.base, task, full=args.full, fixes=args.fixes
        )
    if action == "synced":
        return _record_sync(project, find_spec(project, args.id))
    if action == "fixcheck":  # REVIEW-COST-AC04
        return _fixcheck(project, find_spec(project, args.id), args.since)
    if args.type not in WAIVER_TYPES:  # WAIVE-ONE-AC01: checked before anything is read
        shown = "missing" if args.type is None else repr(args.type)
        raise UsageError(f"--type is {shown}; use one of {', '.join(WAIVER_TYPES)}")
    by = _owner_name(args, project)
    if not args.reason.strip():
        raise UsageError("--reason must not be empty")
    spec = find_spec(project, args.id)
    return _waive(spec, args.findings, by, args.reason, args.type, _local_file(project, spec))


def _accept_removed(words: Sequence[str]) -> str:
    """The refusal of the removed `findings accept`, naming the waive command (WAIVE-ONE-AC03).

    Args:
        words: The typed words after `accept`: the spec ID, then the findings.
    """
    typed = [w for w in words if not w.startswith("-")]
    spec_id = typed[0] if typed else "<ID>"
    found = " ".join(typed[1:]) or "<finding>..."
    return (
        "this command was removed; run "
        f"`specone findings waive {spec_id} {found} --type accepted-risk --reason <text>`"
    )


def _owner_name(args: argparse.Namespace, project: Project) -> str:
    """Picks who waives: a non-blank `--by`, else the git name (HUMAN-COMMANDS-AC01).

    Raises:
        UsageError: When `--by` is missing or blank and there is no usable git name.
    """
    from specone.approve import git_identity  # approve imports state peers

    by = (args.by or "").strip() or (git_identity(project)["name"] or "").strip()
    if not by:
        found = " ".join(args.findings)
        raise UsageError(
            f"--by needs a name; for example: specone findings waive {args.id} {found} "
            f'--type {args.type} --reason <text> --by "Your Name"'
        )
    return by


TASK_RE = re.compile(r"^\d+(?:\.\d+)*$")


def _task_arg(value: str | None) -> str | None:
    """Checks a `--task` value: a plan task number such as `1.2` (AC05).

    Raises:
        UsageError: For anything else.
    """
    if value is not None and not TASK_RE.fullmatch(value):
        raise UsageError(f"--task {value!r} must be a task number such as 1.2")
    return value


def _local_file(project: Project, spec: Spec) -> Path:
    """Returns the path whose `.lock` guards `review.sarif`.

    It is under `.specone/state/`, so no lock file is left next to `spec.md`.
    """
    return local_file(project, f"{cast(str, spec.id)}.review.sarif")


def _read_input(source: str) -> str:
    """Reads the reviewer output.

    Args:
        source: A file path, or `-` for stdin.

    Returns:
        The text.

    Raises:
        SpeconeError: When the file cannot be read: a symlink, not a regular
            file, or over `secrets.MAX_TEXT_BYTES` (CLI-HARDENING-AC04).
    """
    limit = secrets.MAX_TEXT_BYTES
    if source == "-":
        stream = getattr(sys.stdin, "buffer", None)  # a text-only stdin has no buffer
        data = stream.read(limit + 1) if stream else sys.stdin.read(limit + 1).encode("utf-8")
        if len(data) > limit:
            raise SpeconeError(f"findings input: stdin is larger than {limit} bytes")
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as err:
            raise SpeconeError(f"findings input: stdin is not UTF-8 text: {err}") from err
    if secrets.is_secret(os.path.abspath(source)):
        raise SpeconeError(f"--input {source}: the name matches the secret denylist; not opened")
    try:
        return secrets.read_text_bounded(Path(source), limit)
    except (OSError, UnicodeDecodeError) as err:
        raise SpeconeError(f"findings input: cannot read {source}: {err}") from err


read_input = _read_input  # public for `audit.py` (CLI-AUDIT-AC02); no behaviour change


def _result(
    spec: Spec,
    findings: Sequence[dict[str, Any]],
    *,
    errors: Sequence[FieldError] = (),
    added: Sequence[str] = (),
    fixed: Sequence[str] = (),
    counts: bool = True,
    waivers: bool = False,
    kept_open: Sequence[dict[str, str]] = (),
    task_round: dict[str, Any] | None = None,
) -> Result:
    """Builds the `specone.findings/1` result.

    Args:
        spec: The spec.
        findings: The stored findings.
        errors: Field errors (exit 1 when any).
        added: IDs added by this run.
        fixed: IDs marked fixed by this run.
        counts: Whether the text names the added and fixed counts (false for
            a waiver, which adds and fixes nothing).
        waivers: Whether the text lists each waived finding with its type
            and reason (`findings list`, WAIVE-ONE-AC02).
        kept_open: `{id, reason}` of the findings this run kept open
            (FINDINGS-CLOSE-AC01).
        task_round: The task review's fix rounds (REVIEW-LOOP-AC01), only with `--task`.

    Returns:
        The result.
    """
    blockers = _blocker_ids(findings)
    data: dict[str, Any] = {
        "id": spec.id,
        "file": _sarif_rel(spec),
        "errors": [e.to_dict() for e in errors],
        "added": list(added),
        "fixed": list(fixed),
        "kept_open": [dict(k) for k in kept_open],
        # Every finding says which review closed it, or null (FINDINGS-CLOSE-AC04).
        "findings": [{**f, "fixed_by": f.get("fixed_by")} for f in findings],
        "open_blockers": blockers,
    }
    if task_round is not None:
        data["task_round"] = task_round
    if errors:
        lines = [
            f"finding {'' if e.index is None else e.index + 1}: {e.field}: {e.message}"
            for e in errors
        ]
        lines.append("nothing was written")
    else:
        open_count = sum(1 for f in findings if f["status"] == "open")
        line = f"{spec.id}: {open_count} open finding(s)"
        if counts:
            line += f", added {len(added)}, fixed {len(fixed)}"
            if kept_open:
                line += f", kept open {len(kept_open)}"
        lines = [line]
        if blockers:
            lines.append(f"open blockers: {', '.join(blockers)}")
        if waivers:  # WAIVE-ONE-AC02: the type next to the reason
            for item in findings:
                if item["status"] == "waived":
                    waiver = item.get("waiver") or {}
                    lines.append(
                        f"{item['id']} waived ({waiver.get('type') or 'untyped'}) by "
                        f"{waiver.get('by')}: {waiver.get('reason')}"
                    )
        if task_round is not None and task_round["limit_reached"]:
            lines.append(
                f"task {task_round['task']}: {task_round['fix_rounds']} fix rounds and still "
                f"open: {', '.join(task_round['open'])}; ask the owner"
            )
    return Result("specone.findings/1", data, 1 if errors else 0, "\n".join(lines))


OUTSIDE = "outside"
"""The baseline value of a path outside the project: never valid (AC06)."""
UNREADABLE = "unreadable"
"""The baseline value of a path that holds something but cannot be read: never valid."""


def _file_sha256(root: Path, rel: str) -> str | None:
    """Hashes a file's content for a finding's baseline (FINDINGS-CLOSE-AC01).

    A secret file or one over 8 MB is never opened: its size and modification
    time stand in for the content.

    Args:
        root: The project root.
        rel: The root-relative path.

    Returns:
        The SHA-256 of the content, a size-and-time stand-in, `OUTSIDE` for
        a path that leaves the project, `UNREADABLE` when something is at the
        path but cannot be read as a file (a folder, a read error, a path
        that cannot be resolved), or None when nothing is at the path
        (FIX-BATCH-THREE-AC03).
    """
    posix = PurePosixPath(rel)
    if posix.is_absolute() or ".." in posix.parts:
        return OUTSIDE
    try:
        top = root.resolve()
        path = (root / rel).resolve()  # a link inside the project counts by its target
    except (OSError, RuntimeError, ValueError):  # a symlink loop, a NUL byte
        return UNREADABLE
    if not path.is_relative_to(top):
        return OUTSIDE
    if not secrets.is_regular_file(path):
        try:
            os.lstat(path)
        except (FileNotFoundError, NotADirectoryError):
            return None  # nothing there (also a dangling link): the file is gone
        except OSError:  # such as a permission error: cannot tell (FIX-BATCH-THREE-AC03)
            return UNREADABLE
        return UNREADABLE
    try:
        info = path.stat()
        if secrets.is_secret(posix) or secrets.is_secret(path):
            return f"size:{info.st_size}:mtime:{info.st_mtime_ns}"
        if info.st_size > MAX_LOCATION_BYTES:
            return f"size:{info.st_size}:mtime:{info.st_mtime_ns}"
        data = secrets.read_bounded(path, MAX_LOCATION_BYTES)
    except OSError:
        return UNREADABLE
    return hashlib.sha256(data).hexdigest()


def _feature_state(project: Project, spec: Spec, head: str | None) -> str | None:
    """Hashes HEAD and the uncommitted feature files with their content (FINDINGS-CLOSE-AC03)."""
    from specone.context import uncommitted_files  # context imports this module

    parts = [head or ""]
    own = _sarif_rel(spec)  # the review's own write is no change, as in unchanged_since
    files = uncommitted_files(project)
    if files is None or DIRTY_UNKNOWN in files or DIRTY_OTHER_TREE in files:
        return None  # outside git, or git could not tell: nothing closes on it
    for rel in files:
        if rel != own:
            parts.append(f"{rel}\0{_file_sha256(project.root, rel)}")
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def _baseline(project: Project, state: str | None) -> Baseline:
    """Returns the baseline function of one run: a file hash, or the feature state."""

    def baseline_of(finding: dict[str, Any]) -> dict[str, Any]:
        rel = finding.get("file")
        if isinstance(rel, str) and rel:
            return {"file_sha256": _file_sha256(project.root, rel)}
        return {"tree": state}

    return baseline_of


def _older_changed(project: Project, spec: Spec, finding: dict[str, Any]) -> str:
    """Tells whether an older finding's code changed since its first sighting (AC06).

    Args:
        project: The project.
        spec: The spec, whose own `review.sarif` is no change.
        finding: A finding with no `baseline`.

    Returns:
        `changed` or `unchanged` from git; `close` outside git, in a
        repository with no commit, or with no commit at or before
        `first_seen` (closed as before); `unknown` when the stored path
        leaves the project or cannot be read, or git fails or cannot tell
        (FIX-BATCH-THREE-AC01 to AC03).
    """
    from specone.context import uncommitted_files  # context imports this module

    first_seen = finding.get("first_seen")
    if not isinstance(first_seen, str) or not first_seen or first_seen.startswith("-"):
        return "close"
    rel = finding.get("file")
    has_file = isinstance(rel, str) and bool(rel)
    if has_file and _file_sha256(project.root, str(rel)) in (OUTSIDE, UNREADABLE):
        return "unknown"  # checked before git (FIX-BATCH-THREE-AC01, AC03)
    commit = _commit_before(project.root, first_seen)
    if commit is None:  # FIX-BATCH-THREE-AC02: a failure is not "no commit"
        return "close" if _no_git_history(project.root) else "unknown"
    if not secrets.COMMIT_RE.fullmatch(commit):
        return "close"
    args = ["--literal-pathspecs", "diff", "--name-only", "-z", "--no-renames", "--relative"]
    args += [commit, "--"]
    if has_file:
        out = secrets.git(project.root, *args, str(rel))
        if out is None:
            return "unknown"
        tracked = secrets.git(project.root, "--literal-pathspecs", "ls-files", "-z", "--", str(rel))
        if tracked is None:
            return "unknown"
        changed = bool(out) or (not tracked and (project.root / str(rel)).exists())
        return "changed" if changed else "unchanged"
    own = _sarif_rel(spec)
    out = secrets.git(project.root, *args)
    files = uncommitted_files(project)
    if out is None or files is None or DIRTY_UNKNOWN in files or DIRTY_OTHER_TREE in files:
        return "unknown"
    names = [n for n in os.fsdecode(out).split("\0") if n]
    specs = relative(project.specs_dir, project.root)
    dirty = [n for n in files if n != own]
    changed = any(n != own and not not_proof_file(n, specs) for n in names) or bool(dirty)
    return "changed" if changed else "unchanged"


def _commit_before(root: Path, first_seen: str) -> str | None:
    """The last commit of HEAD at or before `first_seen` (FINDINGS-CLOSE-AC06).

    Returns:
        The commit, `""` when there is none, or None when git fails.
    """
    found = secrets.git(root, "log", "-1", "-z", "--format=%H", f"--before={first_seen}", "HEAD")
    if found is None:
        return None
    return next((n for n in os.fsdecode(found).split("\0") if n), "")  # a `-z` listing


def _seen_commit(root: Path, finding: dict[str, Any]) -> str | None:
    """The commit where a finding was last reported (FIX-FIRST-AC01).

    `seen_commit`, or for a finding without it the commit FINDINGS-CLOSE-AC06
    finds from `first_seen`; None when neither is known.
    """
    seen = finding.get("seen_commit")
    if isinstance(seen, str) and secrets.COMMIT_RE.fullmatch(seen):
        return seen
    first_seen = finding.get("first_seen")
    if not isinstance(first_seen, str) or not first_seen or first_seen.startswith("-"):
        return None
    commit = _commit_before(root, first_seen)
    return commit if commit and secrets.COMMIT_RE.fullmatch(commit) else None


def _no_git_history(root: Path) -> bool:
    """Tells whether a failed git call means there is no history (FIX-BATCH-THREE-AC02).

    True with no git program, no `.git` in the root or a parent, or a
    repository with no commit yet; False when git cannot tell.
    """
    if secrets.find_program("git") is None:
        return True
    if not secrets.in_git_tree(root):
        return True
    out = secrets.git(root, "rev-list", "-n", "1", "--all")
    return out is not None and not out.strip()


def _valid_baseline(stored: object, key: str) -> bool:
    """Tells whether a stored baseline has the shape this version writes (AC06)."""
    if not isinstance(stored, dict) or set(stored) != {key}:
        return False
    value = stored[key]
    if value is None:
        return key == "file_sha256"  # a file that was missing
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}|size:\d+:mtime:\d+", value))


def _other_ac_hashes(project: Project, spec: Spec) -> dict[str, str]:
    """The AC hash of every AC of the project's other specs (DRIFT-CHECK-AC02, AC03)."""
    from specone.approve import ac_hash  # approve imports modules that import this one
    from specone.spec import load_specs

    own = str(spec.id).upper()
    return {
        ac.id: ac_hash(ac)
        for other in load_specs(project)[0]
        if other.id and str(other.id).upper() != own
        for ac in other.acs
        if ac.id is not None
    }


def _amended_acs(project: Project, spec: Spec) -> set[str]:
    """The other specs' ACs named on an `Amended by <this spec>` line (AGENT-LOOP-AC07)."""
    from specone.spec import amend_lines, load_specs

    own = str(spec.id).upper()
    others = [o for o in load_specs(project)[0] if o.id and str(o.id).upper() != own]
    ids = [str(o.id) for o in others] + [str(spec.id)]
    return {
        ac
        for other in others
        for line in amend_lines(other, ids)
        if own in (s.upper() for s in line.source_specs)
        for ac in line.acs
    }


def _keep_open(project: Project, spec: Spec, baseline_of: Baseline) -> KeepOpen:
    """Returns the close rule of one run (FINDINGS-CLOSE-AC01 to AC03, AC06).

    A `drift_ac` finding also closes when that AC's text changed since the
    report that stored `drift_ac_sha256` (DRIFT-CHECK-AC03), or when the spec
    owning that AC has an `Amended by <this spec>` line naming it
    (AGENT-LOOP-AC07).
    """
    hashes: dict[str, str] | None = None
    amended: set[str] | None = None

    def keep_open(finding: dict[str, Any]) -> str | None:
        nonlocal hashes, amended
        drift, stored = finding.get("drift_ac"), finding.get("drift_ac_sha256")
        if isinstance(drift, str) and isinstance(stored, str):
            if hashes is None:
                hashes = _other_ac_hashes(project, spec)
            if hashes.get(drift) != stored:
                return None
        if isinstance(drift, str):
            if amended is None:
                amended = _amended_acs(project, spec)
            if drift in amended:
                return None
        has_file = isinstance(finding.get("file"), str) and bool(finding.get("file"))
        unchanged = "file unchanged" if has_file else "no feature file changed"
        if "baseline" not in finding:
            older = _older_changed(project, spec, finding)
            if older == "unknown":
                return "baseline unknown"
            return unchanged if older == "unchanged" else None
        key = "file_sha256" if has_file else "tree"
        current = baseline_of(finding)
        if not _valid_baseline(finding["baseline"], key) or not _valid_baseline(current, key):
            return "baseline unknown"
        return unchanged if finding["baseline"] == current else None

    return keep_open


def _add(
    spec: Spec,
    lens: str,
    text: str,
    lock: Path | None = None,
    *,
    root: Path | None = None,
    task: str | None = None,
    dirty: bool = False,
    project: Project,
) -> Result:
    """Checks and records one review run, and stores it as the last review.

    Args:
        spec: The spec.
        lens: The lens.
        text: The reviewer output.
        lock: The path whose `.lock` guards the SARIF file (default: next to it).
        root: The project root, for the commit of the last review record
            (SKILL-REVIEW-AC01); None stores no commit.
        task: The plan task of a per-task review (AC05): the findings get
            `task`, and the last review record is kept as it was.
        dirty: Whether feature files had uncommitted changes (CLI-WORKFLOW-AC03,
            D0051 A2): an end review adds its lens to
            `last_review.dirty_lenses`, a clean one removes it.
        project: The project: a finding closes only when its code changed,
            and records the review that closed it (FINDINGS-CLOSE).

    Returns:
        The result; nothing is written when a field is invalid.
    """
    every = parse_input(text)
    for item in every:  # `lens` defaults to --lens
        if isinstance(item, dict) and "lens" not in item:
            item["lens"] = lens
    # FIX-FIRST-AC02: fixed claims are split from the reported findings first.
    items, where, claims, errors = _split_claims(every, lens, task)
    same_as: list[object] = []  # input only, never stored (FINDING-SAME-AS)
    for item in items:
        same_as.append(item.pop("same_as", None) if isinstance(item, dict) else None)
    ac_ids = [ac.id for ac in spec.acs if ac.id is not None]
    # DRIFT-CHECK-AC02: the other specs are read only when a finding names drift.
    drifts = any(isinstance(i, dict) and i.get("drift_ac") is not None for i in items)
    others = _other_ac_hashes(project, spec) if drifts else {}
    reported, found = check_findings(items, lens=lens, ac_ids=ac_ids, drift_acs=others)
    for item in reported:
        if "drift_ac" in item:
            item["drift_ac_sha256"] = others[item["drift_ac"]]
    if not found:  # INPUT-ROBUST-AC05: one key twice in one input is refused
        found = duplicate_keys(reported, same_as)
    if not found and not errors and root is not None:
        found = check_locations(root, reported)
    errors += [
        FieldError(where[e.index] if e.index is not None else None, e.field, e.message)
        for e in found
    ]
    if errors:
        return _result(spec, load_findings(spec), errors=sorted(errors, key=_error_order))
    head = secrets.git_text(root, "rev-parse", "--verify", "-q", "HEAD") if root else None
    last_review: dict[str, Any] | None = {
        "commit": head,
        "spec_sha256": spec_sha256(spec),
        "ac_sha256": spec_ac_sha256(spec),
        "at": now_iso(),
    }
    with locked(lock or sarif_path(spec)):
        previous = load_last_review(spec)
        if task is not None and head is None:
            last_review = previous
        elif task is not None and head is not None:
            # The commit of each task review, so the CLI can check the review
            # next to the build (owner plan C.6, recheck round 3).
            kept_tasks = previous.get("task_reviews") if previous else None
            reviews = dict(kept_tasks) if isinstance(kept_tasks, dict) else {}
            last_review = {
                **(previous or {}),
                "task_reviews": {**reviews, task: head},
                "task_rounds": _add_round(previous, task, head),
            }
        else:
            # The commit of each lens's last review (owner plan C.6): done needs
            # every end-review lens at HEAD, not just one.
            lenses = previous.get("lenses") if previous else None
            kept = dict(lenses) if isinstance(lenses, dict) else {}
            last_review = {**cast(dict[str, Any], last_review), "lenses": {**kept, lens: head}}
            # Where this review's diff started, so verify can tell a review from
            # the merge base (FLOW-TRIM-AC05); a lens of the same round keeps it.
            same_round = previous is not None and previous.get("commit") == head
            if same_round and previous and "base_from" in previous:
                last_review["base_from"] = previous["base_from"]
            elif project is not None:
                last_review["base_from"] = _base(project, spec, None, previous)[1]
            old = previous.get("dirty_lenses") if previous else None
            dirty_lenses = {str(x) for x in old} - {lens} if isinstance(old, list) else set()
            last_review["dirty_lenses"] = sorted(dirty_lenses | ({lens} if dirty else set()))
            # The task reviews stay, so a spec sent back to implementing by
            # this review can leave it again (AC05).
            tasks = previous.get("task_reviews") if previous else None
            if isinstance(tasks, dict):
                last_review["task_reviews"] = dict(tasks)
            rounds = previous.get("task_rounds") if previous else None
            if isinstance(rounds, dict):
                last_review["task_rounds"] = dict(rounds)
        kept_open: list[dict[str, str]] = []
        baseline_of = _baseline(project, _feature_state(project, spec, head))
        stored = load_findings(spec)
        same_ids = _check_same_as(stored, reported, same_as, lens, task)
        bad = _check_claim_targets(stored, claims, lens, reported, same_ids)
        if bad:
            return _result(spec, stored, errors=bad)
        evidence = {cast(str, item["same_as"]): item["evidence"] for _, item in claims}
        settled = None
        if task is None and lens in END_REVIEW_LENSES:
            settled = _claims_of(project, head, dirty, last_review, evidence)
        stored, added, fixed = merge(
            stored,
            reported,
            lens,
            task,
            baseline_of=baseline_of,
            keep_open=_keep_open(project, spec, baseline_of),
            closer={"lens": lens, "task": task, "commit": head},
            kept=kept_open,
            same_as=same_ids,
            claims=settled,
        )
        _write(spec, stored, last_review)
    task_round = None
    if task is not None:
        task_round = _task_round(project, spec, last_review, stored, task)
    return _result(
        spec, stored, added=added, fixed=fixed, kept_open=kept_open, task_round=task_round
    )


def _round_items(last_review: dict[str, Any] | None, task: str) -> list[dict[str, str]]:
    """The stored `{commit, at}` items of one task's reviews; anything else counts as empty."""
    rounds = last_review.get("task_rounds") if last_review else None
    items = rounds.get(task) if isinstance(rounds, dict) else None
    if not isinstance(items, list):
        return []
    return [
        {"commit": i["commit"], "at": i["at"]}
        for i in items
        if isinstance(i, dict) and isinstance(i.get("commit"), str) and isinstance(i.get("at"), str)
    ]


def _add_round(
    previous: dict[str, Any] | None, task: str, head: str
) -> dict[str, list[dict[str, str]]]:
    """`task_rounds` with one more item for the task when HEAD is new (REVIEW-LOOP-AC01).

    Another lens of the same round (the same HEAD) adds nothing.
    """
    rounds = previous.get("task_rounds") if previous else None
    names = [str(k) for k in rounds] if isinstance(rounds, dict) else []
    kept = {name: _round_items(previous, name) for name in names}
    items = kept.get(task, [])
    if not items or items[-1]["commit"] != head:
        items = [*items, {"commit": head, "at": now_iso()}]
    return {**kept, task: items}


def _task_round(
    project: Project,
    spec: Spec,
    last_review: dict[str, Any] | None,
    stored: Sequence[dict[str, Any]],
    task: str,
) -> dict[str, Any]:
    """The `task_round` of a task review's result (REVIEW-LOOP-AC01).

    `fix_rounds` counts the task's review items but the first that were added
    after the last move into `approved` and after the latest metrics
    `question` with step `implement`.
    """
    state = load_state(project, cast(str, spec.id), spec=spec)
    cutoffs = [asked_at(project, state, "implement")]
    approved = [h for h in state.get("history") or [] if isinstance(h, dict)]
    approved = [h for h in approved if h.get("to") == "approved"]
    if approved:
        cutoffs.append(parse_time(approved[-1].get("at")))
    cutoff = max((c for c in cutoffs if c is not None), default=None)
    fix_rounds = 0
    for item in _round_items(last_review, task)[1:]:
        when = parse_time(item["at"])
        if cutoff is None or (when is not None and when > cutoff):
            fix_rounds += 1
    open_ids = [
        f["id"]
        for f in stored
        if f.get("task") == task and f["status"] == "open" and f["severity"] in ("blocker", "major")
    ]
    return {
        "task": task,
        "fix_rounds": fix_rounds,
        "open": open_ids,
        "limit_reached": fix_rounds >= REVIEW_ROUND_LIMIT and bool(open_ids),
    }


def _error_order(error: FieldError) -> int:
    return -1 if error.index is None else error.index


def _split_claims(
    items: Sequence[object], lens: str, task: str | None
) -> tuple[list[object], list[int], list[tuple[int, dict[str, Any]]], list[FieldError]]:
    """Splits fixed claims from the reported findings (FIX-FIRST-AC02).

    An item with `"fixed": true` is a claim; `false` or null is a normal
    finding (the field is dropped); anything else is refused. A claim needs
    `same_as` and a non-empty `evidence`, and no `--task`.

    Args:
        items: The parsed input, `lens` already defaulted.
        lens: The lens of this run.
        task: The plan task of a per-task review, or None.

    Returns:
        The other items, the input index of each, the claims with their
        input index (evidence masked), and the claim errors.
    """
    rest: list[object] = []
    where: list[int] = []
    claims: list[tuple[int, dict[str, Any]]] = []
    errors: list[FieldError] = []
    for index, item in enumerate(items):
        flag = item.pop("fixed", None) if isinstance(item, dict) else None
        if not isinstance(item, dict) or flag is None or flag is False:
            rest.append(item)
            where.append(index)
            continue
        problem = _claim_problem(item, flag, lens, task)
        if problem is not None:
            errors.append(FieldError(index, "fixed", problem))
            continue
        item["evidence"] = secrets.mask_secret_values(item["evidence"])
        claims.append((index, item))
    return rest, where, claims, errors


def _claim_problem(item: dict[str, Any], flag: object, lens: str, task: str | None) -> str | None:
    """Says what is wrong with one fixed claim before the store is read (FIX-FIRST-AC02)."""
    if flag is not True:
        return "must be true, false or null"
    if task is not None:
        return "a fixed claim is not allowed in a --task review"
    if lens not in END_REVIEW_LENSES:
        return f"a fixed claim needs lens {' or '.join(END_REVIEW_LENSES)}"
    unknown = sorted(str(k) for k in item if k not in CLAIM_FIELDS)
    if unknown:
        return f"a fixed claim has unknown field(s) {', '.join(unknown)}"
    if item.get("lens") != lens:
        return f"a fixed claim has lens {item.get('lens')!r} but --lens is {lens!r}"
    value = item.get("same_as")
    if not isinstance(value, str) or not FINDING_ID_RE.fullmatch(value):
        return "a fixed claim needs `same_as`, the F<number> of the open finding"
    if not _is_text(item.get("evidence")):
        return "a fixed claim needs a non-empty `evidence` of what its file:line shows now"
    return None


def _check_claim_targets(
    stored: Sequence[dict[str, Any]],
    claims: Sequence[tuple[int, dict[str, Any]]],
    lens: str,
    reported: Sequence[dict[str, Any]],
    same_ids: Sequence[str | None],
) -> list[FieldError]:
    """Checks that each claim names an open end-review finding of this lens (FIX-FIRST-AC02).

    A finding claimed twice, or claimed and reported in the same run, is refused.
    """
    by_id = {f["id"]: f for f in stored}
    reported_ids = {i for i in same_ids if i is not None}
    keys = {_key(item) for item in reported}
    used: set[str] = set()
    errors: list[FieldError] = []
    for index, item in claims:
        target_id = cast(str, item["same_as"])
        target = by_id.get(target_id)
        if target is None or target["status"] != "open":
            state = "no stored finding" if target is None else f"{target['status']}, not open"
            errors.append(FieldError(index, "fixed", f"same_as {target_id}: {state}"))
        elif target["lens"] != lens or target.get("task") is not None:
            message = f"same_as {target_id} is not an end-review finding of lens {lens}"
            errors.append(FieldError(index, "fixed", message))
        elif target_id in used or target_id in reported_ids or _key(target) in keys:
            message = f"same_as {target_id} is claimed or reported twice in this run"
            errors.append(FieldError(index, "fixed", message))
        used.add(target_id)
    return errors


def _claims_of(
    project: Project,
    head: str | None,
    dirty: bool,
    last_review: dict[str, Any] | None,
    evidence: Mapping[str, str],
) -> Claims:
    """Builds the claim rule of one end review (FIX-FIRST-AC01, AC02).

    Args:
        project: The project.
        head: The run's HEAD, or None.
        dirty: Whether feature files had uncommitted changes.
        last_review: The last review record this run writes.
        evidence: The masked evidence of each finding claimed in this run.

    Returns:
        The rule `merge` applies.
    """
    record = last_review or {}
    lenses = record.get("lenses")
    lenses = lenses if isinstance(lenses, dict) else {}
    dirty_lenses = record.get("dirty_lenses")
    dirty_set = set(dirty_lenses) if isinstance(dirty_lenses, list) else set()

    def full(commit: str) -> bool:
        clean = not dirty_set & set(END_REVIEW_LENSES)
        return clean and all(lenses.get(name) == commit for name in END_REVIEW_LENSES)

    def older(commit: str) -> bool:
        return head is not None and _strictly_older(project.root, commit, head)

    return Claims(
        evidence=evidence,
        head=head,
        clean=not dirty,
        full=full,
        seen=lambda finding: _seen_commit(project.root, finding),
        older=older,
    )


def _waive(
    spec: Spec,
    finding_ids: Sequence[str],
    by: str,
    reason: str,
    kind: str,
    lock: Path | None = None,
) -> Result:
    """Waives one or more findings with one reason type and reason (WAIVE-ONE-AC01).

    All or nothing: every ID is checked before any finding changes; an ID
    named twice is waived once.

    Args:
        spec: The spec.
        finding_ids: The finding IDs, in the order given.
        by: Who waives them.
        reason: Why.
        kind: The reason type, one of `WAIVER_TYPES`.
        lock: The path whose `.lock` guards the SARIF file (default: next to it).

    Returns:
        The result.

    Raises:
        SpeconeError: When a finding is unknown, fixed or already waived.
    """
    ids = list(dict.fromkeys(finding_ids))
    load_findings(spec)  # a damaged file is refused before the lock file is made
    with locked(lock or sarif_path(spec)):
        stored = load_findings(spec)
        chosen = [_find(stored, fid, "waive") for fid in ids]
        for finding in chosen:
            _refuse_closed(finding)
        at = now_iso()
        for finding in chosen:
            finding["status"] = "waived"
            finding["waiver"] = {
                "by": secrets.mask_secret_values(by),
                "reason": secrets.mask_secret_values(reason),
                "type": kind,
                "at": at,
            }
        _write(spec, stored, load_last_review(spec))
    result = _result(spec, stored, counts=False)
    return Result(
        result.schema,
        result.data,
        result.exit_code,
        f"{spec.id}: {', '.join(ids)} waived ({kind}) by {by}\n{result.text}",
    )


def _find(stored: Sequence[dict[str, Any]], finding_id: str, verb: str) -> dict[str, Any]:
    """Finds one stored finding that is not fixed.

    Args:
        stored: The stored findings.
        finding_id: The finding ID.
        verb: `waive`, for the message.

    Returns:
        The finding.

    Raises:
        SpeconeError: When the finding is unknown or already fixed.
    """
    match = [f for f in stored if f["id"] == finding_id]
    if not match:
        raise SpeconeError(f"unknown finding: {finding_id}")
    if match[0]["status"] == "fixed":
        raise SpeconeError(f"finding {finding_id} is fixed, nothing to {verb}")
    return match[0]


def _refuse_closed(finding: dict[str, Any]) -> None:
    """Refuses a finding that is already waived (an old accepted one included, WAIVE-ONE-AC04).

    Args:
        finding: The stored finding.

    Raises:
        SpeconeError: Naming who closed it, when and (for a waiver) why.
    """
    if finding["status"] == "waived":
        old = finding.get("waiver") or {}
        raise SpeconeError(
            f"finding {finding['id']} is already waived by {old.get('by')} on {old.get('at')}: "
            f"{old.get('reason')}"
        )


def _base(
    project: Project, spec: Spec, option: str | None, last: dict[str, Any] | None
) -> tuple[str | None, str | None]:
    """Finds the commit a review starts from (SKILL-REVIEW-AC01, D0034 item 2).

    Args:
        project: The project.
        spec: The spec.
        option: The `--base` value, or None.
        last: The last review record, or None.

    Returns:
        The commit and where it came from, in this order: `option`,
        `last_review`, the branch's start (`branch_base` or
        `merge_base:<branch>`, on the spec's branch, BRANCH-BASE-AC02), the
        first matched red run `first_red_run`, or (None, None).

    Raises:
        SpeconeError: When `--base` names no commit.
    """
    root = project.root
    if option is not None:
        if option.startswith("-"):
            raise SpeconeError(f"--base {option!r} is not a commit or branch")
        commit = secrets.git_text(root, "rev-parse", "--verify", "-q", f"{option}^{{commit}}")
        if commit is None:
            raise SpeconeError(f"--base {option!r} is not a commit or branch")
        return commit, "option"
    merge_base = _branch_merge_base(project, spec)
    if last is not None and secrets.COMMIT_RE.fullmatch(str(last.get("commit") or "")):
        reviewed = str(last["commit"])
        # A reopened spec's last review can predate its new branch; then the
        # merge base keeps main's later work out of the review (REVIEW-BASE-AC01).
        if merge_base is not None and _strictly_older(root, reviewed, merge_base[0]):
            return merge_base
        return reviewed, "last_review"
    # The merge base comes before the first red run, so a first review also
    # shows the tests written before that run (SKILL-REVIEW Constraints).
    if merge_base is not None:
        return merge_base
    runs = load_state(project, cast(str, spec.id)).get("runs") or []
    for run_record in runs:
        if not isinstance(run_record, dict) or run_record.get("phase") != "red":
            continue
        if run_record.get("matched") is not True or run_record.get("exit_code") == 127:
            continue  # a red run that could not start is never the base
        commit = str(run_record.get("commit") or "")
        if secrets.COMMIT_RE.fullmatch(commit):
            return commit, "first_red_run"
    return None, None


def _branch_merge_base(project: Project, spec: Spec) -> tuple[str, str] | None:
    """Finds where the spec's branch started (BRANCH-BASE-AC02, AC03).

    Args:
        project: The project.
        spec: The spec.

    Returns:
        The recorded start as `branch_base`, else the merge base as
        `merge_base:<name>`; None when HEAD is not on one of the spec's
        branches or there is neither.
    """
    branch = secrets.git_text(project.root, "branch", "--show-current")
    if branch not in spec_branches(str(spec.id)):
        return None
    return branch_start(project, str(spec.id), "HEAD")


def _strictly_older(root: Path, older: str, newer: str) -> bool:
    """Tells whether `older` is an ancestor of `newer` and not the same commit.

    Args:
        root: The project root.
        older: A commit.
        newer: Another commit.

    Returns:
        True only when git confirms the ancestry; False on any git error.
    """
    if older == newer:
        return False
    return secrets.git(root, "merge-base", "--is-ancestor", older, newer) is not None


def _untracked(root: Path) -> set[str]:
    """Lists untracked files that git does not ignore.

    Args:
        root: The project root.

    Returns:
        Paths relative to the root.
    """
    out = secrets.git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".")
    return {os.fsdecode(raw) for raw in (out or b"").split(b"\0") if raw}


def _new_file_diff(root: Path, rel: str) -> str:
    """Builds a unified diff that adds one whole file.

    Args:
        root: The project root.
        rel: The file path relative to the root.

    Returns:
        The diff text; a one-line note for a binary or unreadable file.
    """
    try:
        lines = read_text_bounded(root / rel).splitlines(keepends=True)
    except (OSError, UnicodeDecodeError):
        return f"{rel}: binary or unreadable file, not shown\n"
    if "\0" in "".join(lines):
        return f"{rel}: binary or unreadable file, not shown\n"
    diff = difflib.unified_diff([], lines, "/dev/null", f"b/{rel}")
    text = "".join(line if line.endswith("\n") else line + "\n" for line in diff)
    return f"new file {rel}\n{text}"


def _range_diff(root: Path, base: str, end: str, files: Sequence[str]) -> str | None:
    """Builds the diff of some files between two commits (CLI-FINDINGS-AC05).

    Rename detection is off, whatever the user's `diff.renames`: a moved file
    shows as its old path's removed lines and its new path's added lines.

    Returns:
        The diff text, or None when `git diff` fails.
    """
    out = secrets.git(
        root,
        "--literal-pathspecs",
        "diff",
        "--no-color",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        base,
        end,
        "--",
        *files,
    )
    return None if out is None else os.fsdecode(out)


def _mask_config_diff(text: str) -> str:
    """Masks secret values in the `.specone/config.toml` part of a diff (PROOF-INPUTS-AC04).

    Args:
        text: The unified diff text of one or more files.

    Returns:
        The text with each line of the config file's section passed through
        `secrets.mask_secret_values`; other files are unchanged.
    """
    out: list[str] = []
    section: list[str] = []  # the config section's lines, masked as one text
    in_config = False

    def flush() -> None:
        if section:
            # One text, so patterns that span lines (a private key) match too.
            out.append(cast(str, secrets.mask_secret_values("".join(section))))
            section.clear()

    for line in text.splitlines(keepends=True):
        # Each file section starts with a git header or our own `new file` line
        # (not git's `new file mode`). The config is matched by its path's end,
        # whatever the diff prefix (`b/`, none, mnemonic) or the project's
        # folder in the repository.
        if line.startswith(("diff --git ", "new file ")) and not line.startswith("new file mode "):
            flush()
            last = line.rstrip("\n").rsplit(" ", 1)[-1]
            in_config = last == CONFIG_FILE or last.endswith(f"/{CONFIG_FILE}")
        (section if in_config else out).append(line)
    flush()
    return "".join(out)


def _diff_text(root: Path, base: str | None, files: Sequence[str], has_head: bool) -> str:
    """Builds the review diff of the given files (never a secret file).

    Args:
        root: The project root.
        base: The base commit, or None (diff against HEAD).
        files: The files to show, relative to the root.
        has_head: Whether the repository has a commit.

    Returns:
        The unified diff text.
    """
    untracked = _untracked(root) if has_head else set(files)
    tracked = [f for f in files if f not in untracked]
    parts: list[str] = []
    ref = base or "HEAD"
    if tracked and has_head:
        out = secrets.git(
            root,
            "--literal-pathspecs",
            "diff",
            "--no-color",
            "--no-renames",  # as `_range_diff`
            "--no-ext-diff",
            "--no-textconv",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            ref,
            "--",
            *tracked,
        )
        parts.append(os.fsdecode(out or b""))
    parts.extend(_new_file_diff(root, f) for f in files if f in untracked)
    return "".join(parts)


def task_range(project: Project, spec: Spec, task: str) -> tuple[str, str]:
    """Finds the commits of one plan task (CLI-FINDINGS-AC05).

    A task commit has a Conventional Commits subject with the scope `(<ID>)`
    and a `Task: <N>` trailer line (docs/spec-format.md).

    Args:
        project: The project.
        spec: The spec.
        task: The task number.

    Returns:
        (base, end): the parent of the oldest task commit (the empty tree
        when it has none) and the newest task commit.

    Raises:
        SpeconeError: When no commit of the task is found.
    """
    found = _task_commits(project, spec, task) or []
    if not found:
        raise SpeconeError(
            f"no commit for task {task} of {spec.id}: expected a subject like "
            f"`feat({spec.id}): ...` and a `Task: {task}` line"
        )
    oldest_parents = found[-1][1]
    return oldest_parents[0] if oldest_parents else EMPTY_TREE, found[0][0]


def _task_commits(project: Project, spec: Spec, task: str) -> list[tuple[str, list[str]]] | None:
    """Lists the commits of one plan task, newest first, with their parents.

    Args:
        project: The project.
        spec: The spec.
        task: The task number.

    Returns:
        (commit, parents) pairs from the newest 2,000 commits of HEAD (empty
        when there are none), or None when `git log` fails.
    """
    out = secrets.git(project.root, "log", "-n", "2000", "--format=%H%x00%P%x00%B%x1e", "HEAD")
    if out is None:
        return None
    subject_re = scope_re(str(spec.id))
    trailer = f"Task: {task}"
    found: list[tuple[str, list[str]]] = []
    for record in os.fsdecode(out).split("\x1e"):
        parts = record.strip("\n").split("\0")
        if len(parts) < 3:
            continue
        commit, parents, body = parts[0].strip(), parts[1].split(), parts[2]
        lines = [line.strip() for line in body.splitlines()]
        if lines and subject_re.match(lines[0]) and trailer in lines[1:]:
            found.append((commit, parents))
    return found


FIX_SCOPE_FALLBACKS = {
    "no_task_review": "no task review is stored for this task",
    "not_a_commit": "the stored task review commit is not a commit",
    "not_an_ancestor": "the stored task review commit is not an ancestor of HEAD",
    "no_fix_commits": "no commit of this task comes after its last task review",
    "merge_commit": "a commit of this task after its last task review is a merge commit",
    "git_failed": "a git call failed",
}


def _fix_commits(
    project: Project, spec: Spec, task: str, last: dict[str, Any] | None
) -> tuple[str, list[tuple[str, str, list[str]]]] | str:
    """Finds task N's commits since its last task review (REVIEW-COST-AC01, AC02).

    Args:
        project: The project.
        spec: The spec.
        task: The task number.
        last: The last review record, or None.

    Returns:
        (reviewed commit, [(parent, commit, files)] oldest first), or a
        `FIX_SCOPE_FALLBACKS` code when the narrow scope cannot be used.
    """
    root = project.root
    reviews = last.get("task_reviews") if last else None
    reviewed = reviews.get(task) if isinstance(reviews, dict) else None
    if not isinstance(reviewed, str):
        return "no_task_review"
    if not secrets.COMMIT_RE.fullmatch(reviewed):
        return "not_a_commit"
    # Each git call below exits 0 for a yes or a no, so None is a failure.
    found = secrets.git(root, "rev-list", "--no-walk", "--ignore-missing", f"{reviewed}^{{commit}}")
    if found is None:
        return "git_failed"
    if not found.strip():
        return "not_a_commit"
    ahead = secrets.git(root, "rev-list", "-n", "1", f"HEAD..{reviewed}")
    if ahead is None:
        return "git_failed"
    if ahead.strip():
        return "not_an_ancestor"
    since = secrets.git(root, "rev-list", f"{reviewed}..HEAD")
    task_commits = _task_commits(project, spec, task)
    if since is None or task_commits is None:
        return "git_failed"
    after = set(os.fsdecode(since).split())
    commits = [(c, p) for c, p in task_commits if c in after]
    if not commits:
        return "no_fix_commits"
    if any(len(parents) != 1 for _c, parents in commits):
        return "merge_commit"
    steps: list[tuple[str, str, list[str]]] = []
    for commit, parents in reversed(commits):
        args = ["diff", "--name-only", "-z", "--no-renames", "--relative", parents[0], commit]
        names = secrets.git(root, *args)
        if names is None:
            return "git_failed"
        steps.append((parents[0], commit, [os.fsdecode(r) for r in names.split(b"\0") if r]))
    return reviewed, steps


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def review_paths(project: Project, commit: object, end: str | None = None) -> list[str] | None:
    """Lists the paths changed since a review commit (REVIEW-REUSE-AC02).

    Rename detection is off, so a rename lists its old and new path. The done
    guard's runtime-file check and `review_untouched` share one list, so each
    commit costs one `git diff` (REVIEW-REUSE-AC03).

    Args:
        project: The project.
        commit: The review commit.
        end: The last commit (the done guard's HEAD), or None for the
            working tree plus untracked files (`findings scope`).

    Returns:
        Sorted root-relative POSIX paths, or None for a bad commit or when
        `git diff` fails (for example the commit is gone after a rebase).
    """
    from specone.context import _status_paths  # context imports this module

    if not isinstance(commit, str) or not secrets.COMMIT_RE.fullmatch(commit):
        return None  # never pass a state-file value to git as an option
    args = ["diff", "--name-only", "-z", "--no-renames", "--relative", commit]
    out = secrets.git(project.root, *args, *([end] if end is not None else []))
    if out is None:
        return None
    found = {os.fsdecode(raw) for raw in out.split(b"\0") if raw}
    if end is None:
        prefix = os.fsdecode(secrets.git(project.root, "rev-parse", "--show-prefix") or b"")
        status = _status_paths(project, prefix.strip())
        if status is None:
            return None
        found |= status
    return sorted(found)


def _entry_matcher(project: Project, entry: str) -> Callable[[str], bool]:
    """Matches paths under one `code` or `tests` entry (REVIEW-REUSE-AC01).

    As `module_files`: a path exactly, a folder everything below it, a glob
    by its pattern; a plain entry also matches everything below
    `<entry>/`, whether or not that folder exists. Case-sensitive.
    """
    from specone.context import _folder_glob  # context imports this module
    from specone.trace import compile_glob

    glob = compile_glob(_folder_glob(project, entry))
    if any(c in entry for c in "*?["):
        return glob.fullmatch
    plain = entry.rstrip("/")
    return lambda name: name == plain or name.startswith(f"{plain}/") or glob.fullmatch(name)


def _spec_at(project: Project, spec: Spec, commit: object) -> Spec | None:
    """The spec's `spec.md` parsed as it was at a commit, or None.

    `commit` comes from `review.sarif` or `state.json`, so only a full commit
    ID reaches git: a value starting with `-` never becomes a git option
    (REVIEW-SKIP-AC04, CWE-88).
    """
    from specone.spec import parse_spec

    if not isinstance(commit, str) or not secrets.COMMIT_RE.fullmatch(commit):
        return None
    raw = secrets.git(project.root, "show", f"{commit}:./{spec.rel_path}")
    if raw is None:
        return None
    return parse_spec(raw.decode("utf-8", errors="replace"), spec.path, project.root)


def _entries_at(project: Project, spec: Spec, commit: str) -> list[list[str]] | None:
    """The spec's `code` and `tests` lists in its `spec.md` at a commit, or None."""
    parsed = _spec_at(project, spec, commit)
    if parsed is None:
        return None
    return [parsed.list_field("code"), parsed.list_field("tests")]


def bad_entry(entry: str) -> bool:
    """Tells whether a `code` or `tests` entry is empty, absolute or has `..` (REVIEW-SKIP-AC04).

    Review reuse and the done-step `spec.md` rule (DONE-LEAN-AC03) share it.
    """
    posix = PurePosixPath(entry)
    return not entry.strip() or posix.is_absolute() or ".." in posix.parts


def _entries_kept(before: list[list[str]] | None, code: list[str], tests: list[str]) -> bool:
    """Tells whether each list at HEAD keeps every entry it had at the review (REVIEW-SKIP-AC04).

    Order does not count; a removed or rewritten entry, or an unreadable
    `spec.md` at the review commit, does.
    """
    if before is None:
        return False
    return set(before[0]) <= set(code) and set(before[1]) <= set(tests)


def review_untouched(
    project: Project, spec: Spec, commit: str, end: str | None, paths: Sequence[str]
) -> bool:
    """Tells whether changed paths leave a reviewed spec's files alone (REVIEW-SKIP).

    `findings scope` (committed plus working-tree paths), the done guard (the
    review commit to HEAD) and the spec sync all ask this, so they never
    disagree (REVIEW-REUSE-AC03, REVIEW-SKIP-AC03). The caller has checked
    that the ACs and test fields are unchanged (`same_review_spec`).

    Args:
        project: The project.
        spec: The spec.
        commit: The review commit the paths start from.
        end: The last commit, or None for the working tree.
        paths: Every path changed since `commit` (`review_paths`).

    Returns:
        True when every entry is good and kept (a bad one, or one lost or
        rewritten since `commit`, is always False, REVIEW-SKIP-AC04) and no
        path counts: none changed (besides runtime
        files, `review.sarif` and the spec's `spec.md`, `pr.md` and
        `changes/*.md`), or, with entries that keep every entry they had at
        `commit` (added entries alone count nothing), none is a secret
        file, `.specone/config.toml` or a kept file by REVIEW-SCOPE-AC02 from
        `commit` (REVIEW-SKIP-AC01). Uncommitted files count only when kept
        by another mark, or as any feature file for a spec with no entries
        (REVIEW-SKIP-AC02).
    """
    from specone.context import secret_renames  # context imports this module

    specs = relative(project.specs_dir, project.root)
    sarif = _sarif_rel(spec)
    folder = relative(spec.path.parent, project.root).rstrip("/") + "/"

    def done_file(name: str) -> bool:
        rest = name[len(folder) :].split("/") if name.startswith(folder) else []
        return rest in (["spec.md"], ["pr.md"]) or (
            len(rest) == 2 and rest[0] == "changes" and rest[1].endswith(".md")
        )

    # A bad entry blocks reuse even when only `spec.md` changed (REVIEW-SKIP-AC04).
    code, tests = spec.list_field("code"), spec.list_field("tests")
    if any(bad_entry(entry) for entry in (*code, *tests)):
        return False
    names = [p for p in paths if p != sarif and not not_proof_file(p, specs) and not done_file(p)]
    # A lost or rewritten entry blocks reuse even when only `spec.md` changed
    # (REVIEW-SKIP-AC04, REVIEW-REUSE-AC02); unchanged entries need no git call.
    if (names or folder + "spec.md" in paths) and not _entries_kept(
        _entries_at(project, spec, commit), code, tests
    ):
        return False
    if not names:
        return True
    if CONFIG_FILE in names:
        return False
    if any(secrets.is_secret(p) for p in paths):
        return False
    # REVIEW-SKIP-AC01, AC02: no kept file from the review commit; a failed
    # git call keeps every file. Uncommitted work alone counts only when the
    # spec has no entries to tell its owner by (and never for the done guard).
    # The cheap checks come first; the rename diff runs last (QA-MASS-AC05).
    keep_uncommitted = end is None and not code and not tests
    kept, _left_out = _kept_files(
        project, spec, commit, names, keep_uncommitted=keep_uncommitted, first=True
    )
    if kept:
        return False
    renames = secrets.memo(  # the same for every spec of one `next` run (QA-MASS-AC05)
        ("secret_renames", str(project.root), commit, end, tuple(paths)),
        lambda: secret_renames(project, commit, end, paths),
    )
    return not renames


MAX_AC_SCAN_BYTES = 8 * 1024 * 1024
"""A larger changed file is not read for AC IDs (REVIEW-SCOPE-AC02)."""

_SCOPE_RE = re.compile(r"^[a-z]+\(([^)]*)\)!?: ", re.IGNORECASE)


def _scope_names(subject: str) -> set[str]:
    """The upper-cased names in a subject's Conventional Commits scope, or none."""
    match = _SCOPE_RE.match(subject)
    if match is None:
        return set()
    return {name.strip().upper() for name in match.group(1).split(",") if name.strip()}


def _file_ac_refs(root: Path, rel: str) -> set[str]:
    """The AC IDs a file's content names (as `specone trace`).

    A secret file is never opened; a file over 8 MB, a folder or a missing
    file names none.
    """
    from specone.trace import find_ac_refs

    if secrets.is_secret(rel):
        return set()
    try:
        data = secrets.read_bounded(root / rel, MAX_AC_SCAN_BYTES)
    except OSError:
        return set()
    if len(data) > MAX_AC_SCAN_BYTES or b"AC" not in data:
        return set()
    text = data.decode("utf-8", errors="replace")
    return {ref for line in text.splitlines() if "AC" in line for ref in find_ac_refs(line)}


def _names_ac(root: Path, rel: str, ac_ids: Collection[str]) -> bool:
    """Tells whether a file's content names one of the AC IDs (as `specone trace`)."""
    refs = secrets.memo(("ac_refs", str(root), rel), lambda: _file_ac_refs(root, rel))
    return not refs.isdisjoint(ac_ids)


def _hunk_refs(diff: str) -> dict[str, set[str]]:
    """The AC IDs named in each file's diff hunks, changed and context lines (DRIFT-CHECK-AC01).

    Args:
        diff: The review diff text (`_diff_text`).

    Returns:
        Root-relative path to the AC IDs its hunk lines name; a path whose
        header cannot be read (a quoted name) is left out.
    """
    from specone.trace import find_ac_refs

    found: dict[str, set[str]] = {}
    name: str | None = None
    in_hunk = False
    for line in diff.splitlines():
        # A `\ No newline at end of file` line stays inside the hunk.
        if in_hunk and line[:1] in (" ", "+", "-", "\\"):
            if name is not None and "AC" in line:
                found.setdefault(name, set()).update(find_ac_refs(line))
            continue
        in_hunk = line.startswith("@@")
        if line.startswith(("diff --git ", "new file ")):
            name = None
        elif line.startswith(("--- a/", "+++ b/")):
            name = line[6:].rstrip("\t")
    return found


def _approved_acs(project: Project, other: Spec) -> bool:
    """Tells whether another spec has approved ACs (DRIFT-CHECK-AC01).

    An `approval` in its state, or `status: active`; never a `deprecated`
    spec, nor one whose state is `draft`, `spec_review` or `cancelled`, nor
    one whose state file cannot be read.
    """
    if other.status == "deprecated":
        return False
    path = state_path(project, cast(str, other.id), spec=other)
    if not path.exists():
        return other.status == "active"
    try:
        state = load_state(project, cast(str, other.id), spec=other, path=path)
    except SpeconeError:
        return False
    if state.get("state") in ("draft", "spec_review", "cancelled"):
        return False
    return bool(state.get("approval")) or other.status == "active"


def _other_specs(
    project: Project, spec: Spec, kept: Sequence[str], diff: str
) -> list[dict[str, Any]]:
    """Lists the other specs whose files the review's kept files are (DRIFT-CHECK-AC01).

    A file is another spec X's when X's `code` or `tests` entries match it
    (as `specone map`) or its content names one of X's AC IDs. Secret files
    and files in the specs folder never match.

    Args:
        project: The project.
        spec: The spec under review, never listed.
        kept: The kept changed files, without secret files.
        diff: The review diff text of those files.

    Returns:
        `{id, file, files, acs}` per approved other spec, sorted by ID; `acs`
        are X's ACs named in the matched files' hunks, else in the files,
        else all of them.
    """
    from specone.map import map_files
    from specone.spec import load_specs

    root = project.root
    specs = relative(project.specs_dir, root).rstrip("/") + "/"
    files = [p for p in kept if not secrets.is_secret(p) and not p.startswith(specs)]
    if not files:
        return []
    own = str(spec.id).upper()
    others = sorted(
        (s for s in load_specs(project)[0] if s.id and str(s.id).upper() != own),
        key=lambda s: str(s.id),
    )
    by_entry = {row["file"]: set(row["specs"]) for row in map_files(files, others)["files"]}
    refs = {p: _file_ac_refs(root, p) for p in files}
    hunks = _hunk_refs(diff)
    rows: list[dict[str, Any]] = []
    for other in others:
        acs = [ac for ac in other.acs if ac.id is not None]
        ids = {cast(str, ac.id) for ac in acs}
        matched = [p for p in files if str(other.id) in by_entry.get(p, ()) or refs[p] & ids]
        if not matched or not _approved_acs(project, other):
            continue
        named = set().union(*(hunks.get(p, set()) for p in matched)) & ids
        named = named or set().union(*(refs[p] for p in matched)) & ids or ids
        rows.append(
            {
                "id": other.id,
                "file": other.rel_path,
                "files": matched,
                "acs": [{"id": ac.id, "title": ac.title} for ac in acs if ac.id in named],
            }
        )
    return rows


def _kept_files(
    project: Project,
    spec: Spec,
    base: str | None,
    changed: Sequence[str],
    *,
    keep_uncommitted: bool = True,
    first: bool = False,
) -> tuple[list[str], int]:
    """Keeps the changed files that belong to the spec or to no spec (REVIEW-SCOPE-AC02).

    A file is left out only when it was changed only by commits whose subject
    scope names other specs of the project. Any failed git call keeps every file.

    Args:
        project: The project.
        spec: The spec under review.
        base: The review base, or None.
        changed: Every changed file of the default review scope.
        keep_uncommitted: Keep every uncommitted or untracked file (the
            review diff); False keeps one only by another mark (REVIEW-SKIP-AC02).
        first: Stop at the first file kept by a cheap mark (`review_untouched`
            asks only whether any is kept; QA-MASS-AC05).

    Returns:
        The kept files, in order, and the count of the files left out.
    """
    from specone.context import _status_paths, rename_origins  # context imports this module
    from specone.spec import load_specs

    everything = (list(changed), 0)
    root = project.root
    if base is None or not secrets.COMMIT_RE.fullmatch(base) or not changed:
        return everything
    entries = [*spec.list_field("code"), *spec.list_field("tests")]
    for entry in entries:
        posix = PurePosixPath(entry)
        if not entry.strip() or posix.is_absolute() or ".." in posix.parts:
            return everything
    own = str(spec.id).upper()
    since = secrets.memo(
        ("commits", str(root), base), lambda: commit_files(root, "--cc", f"{base}..HEAD")
    )
    if since is None:
        return everything
    known = {str(s.id).upper() for s in load_specs(project)[0] if s.id}
    marked = {CONFIG_FILE} | {
        str(f.get("file")) for f in load_findings(spec) if f["status"] == "open"
    }
    for merge, subject, files in since:
        if merge or not _scope_names(subject) & known:
            marked.update(files)
    folder = relative(spec.path.parent, root).rstrip("/") + "/"
    matchers = [_entry_matcher(project, entry) for entry in entries]

    def direct(p: str) -> bool:
        return p in marked or p.startswith(folder) or any(match(p) for match in matchers)

    if first and (hit := next((p for p in changed if direct(p)), None)) is not None:
        return [hit], len(changed) - 1  # one kept file answers `review_untouched`
    recent = secrets.memo(("commits", str(root)), lambda: commit_files(root, "-n", "2000", "HEAD"))
    prefix = secrets.git(root, "rev-parse", "--show-prefix")
    status = _status_paths(project, os.fsdecode(prefix or b"").strip())
    if recent is None or prefix is None or status is None:
        return everything
    if keep_uncommitted:  # with the old path of an uncommitted move
        marked |= status | (rename_origins(project) or set())
    for _merge, subject, files in recent:
        if own in _scope_names(subject):
            marked.update(files)
    ac_ids = {ac.id for ac in spec.acs if ac.id}
    kept = [p for p in changed if direct(p) or _names_ac(root, p, ac_ids)]
    return kept, len(changed) - len(kept)


def _sync_reuse(project: Project, spec: Spec, ac_sha: str) -> bool:
    """Tells whether the recorded clean sync still holds (EARLY-SYNC-AC01).

    The rule `reuse` uses (`review_untouched`, REVIEW-SKIP-AC03), from
    `last_sync`'s commit to the working tree, with the same AC hash.

    Args:
        project: The project.
        spec: The spec.
        ac_sha: The spec's current AC hash (`spec_ac_sha256`).

    Returns:
        False with no `last_sync`, another AC hash, a failed `git diff`, or a
        change in the spec's own files since that commit.
    """
    last = load_state(project, cast(str, spec.id)).get("last_sync")
    if not isinstance(last, dict):
        return False
    commit = last.get("commit")
    if last.get("ac_sha256") != ac_sha and not same_reuse_spec(
        project, spec, last.get("ac_sha256"), commit
    ):
        return False
    paths = review_paths(project, commit)  # None for a bad or missing commit
    return paths is not None and review_untouched(project, spec, cast(str, commit), None, paths)


def _record_sync(project: Project, spec: Spec) -> Result:
    """Writes `last_sync` for a clean spec sync at HEAD (EARLY-SYNC-AC02).

    Args:
        project: The project.
        spec: The spec.

    Returns:
        The `specone.findings-sync/1` result.

    Raises:
        SpeconeError: With no commit (also outside git), or with uncommitted
            changes in the spec's own files; then nothing is written.
    """
    spec_id = cast(str, spec.id)
    head = secrets.git_text(project.root, "rev-parse", "--verify", "-q", "HEAD")
    if head is None:
        raise SpeconeError("no commit yet: a clean sync is recorded at a commit; nothing recorded")
    paths = review_paths(project, head)
    if paths is None or not review_untouched(project, spec, head, None, paths):
        raise SpeconeError(
            "the spec's own files have uncommitted changes: commit them, then sync again; "
            "nothing recorded"
        )
    record = {"commit": head, "ac_sha256": spec_ac_sha256(spec), "at": now_iso()}
    update_state(project, spec_id, lambda s: s.update(last_sync=record))
    data = {"id": spec_id, "last_sync": record}
    return Result("specone.findings-sync/1", data, 0, f"{spec_id}: clean spec sync recorded")


def _scope(
    project: Project,
    spec: Spec,
    option: str | None,
    task: str | None = None,
    *,
    full: bool = False,
    fixes: bool = False,
    git_failed: bool = False,
) -> Result:
    """Decides what a review covers and writes the diff file (SKILL-REVIEW-AC01).

    Args:
        project: The project.
        spec: The spec.
        option: The `--base` value, or None.
        task: The plan task of a per-task review (CLI-FINDINGS-AC05), or None.
        full: The whole branch since it left main, for verify's spec sync
            (FULL-DIFF-AC01, AC02).
        fixes: With `task`, only the task's commits since its last task
            review, else the whole task and a fallback code (REVIEW-COST-AC01, AC02).
        git_failed: With `task`, the whole task and the `git_failed` code,
            after a git call of the narrow scope failed (REVIEW-COST-AC02).

    Returns:
        The `specone.findings-scope/1` result.

    Raises:
        SpeconeError: Outside a git repository, or for a bad `--base`.
    """
    from specone.context import changed_files

    root = project.root
    if secrets.git(root, "rev-parse", "--is-inside-work-tree") is None:
        raise SpeconeError("specone findings scope needs a git repository; run `git init` first")
    spec_id = cast(str, spec.id)
    head = secrets.git_text(root, "rev-parse", "--verify", "-q", "HEAD")
    last = load_last_review(spec)
    sarif_rel = _sarif_rel(spec)
    spec_changed = last is None or not same_review_spec(last, spec)
    end = head
    narrow = fixes and not git_failed and task is not None
    fixed = _fix_commits(project, spec, cast(str, task), last) if narrow else None
    steps: list[tuple[str, str, list[str]]] | None = None
    fallback: str | None = "git_failed" if git_failed else fixed if isinstance(fixed, str) else None
    if full:
        # FULL-DIFF-AC01: the merge base on the spec's branch, else the first
        # matched red run; never the last review.
        base, base_from = _base(project, spec, None, None)
        if base is None:
            raise SpeconeError(
                "no base for a full diff: no merge base with main or master and no matched red run"
            )
        specs = relative(project.specs_dir, root)
        branch = outside_spec_folder(spec, changed_files(project, base, include_config=True))
        # FULL-DIFF-AC02: the spec's folder and .specone/ (but config) left out
        changed = [p for p in branch or [] if not not_proof_file(p, specs)]
        reuse_ok = False
        name = f"{spec_id}.full.review.diff"
    elif task is None:
        base, base_from = _base(project, spec, option, last)
        changed = [
            p for p in changed_files(project, base, include_config=True) or [] if p != sarif_rel
        ]
        reuse_ok = option is None  # REVIEW-REUSE-AC02: `--base` never reuses
        name = f"{spec_id}.review.diff"
    elif isinstance(fixed, tuple):
        # REVIEW-COST-AC01: from the task's last review, only its own commits.
        base, steps = fixed
        end = steps[-1][1]
        base_from = f"task:{task}:fixes"
        found = {f for _parent, _commit, files in steps for f in files}
        specs = relative(project.specs_dir, root)
        changed = sorted(p for p in found if p != sarif_rel and not not_proof_file(p, specs))
        reuse_ok = False
        name = f"{spec_id}.task-{task}.review.diff"
    else:
        base, end = task_range(project, spec, task)
        base_from = f"task:{task}"
        args = ["diff", "--name-only", "-z", "--no-renames", "--relative", base, end]
        names = secrets.git(root, *args)
        found = {os.fsdecode(raw) for raw in (names or b"").split(b"\0") if raw}
        specs = relative(project.specs_dir, root)
        changed = sorted(p for p in found if p != sarif_rel and not not_proof_file(p, specs))
        reuse_ok = False
        name = f"{spec_id}.task-{task}.review.diff"
    from specone.context import secret_renames  # context imports this module

    # HARDENING-AC01: a rename or copy touching a secret file hides both paths.
    if steps is None:
        renamed = secret_renames(project, base, end if task is not None else None, changed)
    else:
        renamed = set().union(
            *(
                secret_renames(project, par, com, [f for f in changed if f in files])
                for par, com, files in steps
            )
        )
    changed = sorted(set(changed) | renamed)
    secret = [p for p in changed if p in renamed or secrets.is_secret(p)]
    left_out = 0
    if not full and task is None:
        # REVIEW-SCOPE-AC01: other specs' files leave the default review;
        # `secret_files` above still names every changed secret file.
        changed, left_out = _kept_files(project, spec, base, changed)
    shown = [p for p in changed if p not in secret]
    reuse = False
    if (
        reuse_ok
        and last is not None
        and (  # REVIEW-SKIP-AC04: a `tests` list that only grew keeps the review
            not spec_changed
            or same_reuse_spec(project, spec, last.get("ac_sha256"), last.get("commit"))
        )
    ):
        # REVIEW-REUSE-AC01, AC02: every path since the review commit, renames
        # with both paths; a failed `git diff` (commit gone) never reuses.
        since = review_paths(project, last.get("commit"))
        commit = cast(str, last.get("commit"))
        reuse = since is not None and review_untouched(project, spec, commit, None, since)
    diff_path = local_file(project, name)
    diff_rel: str | None = None
    text = ""
    if shown:
        diff_path.parent.mkdir(parents=True, exist_ok=True)
        if steps is not None:  # REVIEW-COST-AC01: each commit against its parent, oldest first
            parts = [
                _range_diff(root, par, com, [f for f in shown if f in files])
                for par, com, files in steps
                if any(f in files for f in shown)
            ]
            if None in parts:  # REVIEW-COST-AC02: the whole task instead
                return _scope(project, spec, option, task, git_failed=True)
            text = "".join(cast(list[str], parts))
        elif task is None:
            text = _diff_text(root, base, shown, head is not None)
        else:
            text = _range_diff(root, cast(str, base), cast(str, end), shown) or ""
        if not diff_path.parent.resolve().is_relative_to(root.resolve()):
            raise SpeconeError(
                f"{diff_path.parent} is outside the project; review diff not written"
            )
        text = _mask_config_diff(text)  # PROOF-INPUTS-AC04
        write_text_atomic(diff_path, text)  # replaces a symlink, never writes through it
        diff_rel = diff_path.relative_to(root).as_posix()
    elif diff_path.exists():
        diff_path.unlink()
    # DRIFT-CHECK-AC01: other specs whose files the default review's kept files are.
    other_specs = _other_specs(project, spec, shown, text) if not full and task is None else []
    # EARLY-SYNC-AC01: reuse a clean sync while no own file and no AC changed.
    sync_reuse = full and _sync_reuse(project, spec, spec_ac_sha256(spec))
    keep = ("id", "lens", "severity", "slug", "file", "line", "summary", "task")  # REVIEW-COST-AC03
    open_findings = [
        {key: f.get(key) for key in keep} for f in load_findings(spec) if f["status"] == "open"
    ]
    warnings = [w for w in (secrets.config_warning(secrets.current_rules()),) if w]
    data = {
        "id": spec_id,
        "head": head,
        "base": base,
        "base_from": base_from,
        "task": task,
        "end": end,
        "changed_files": changed,
        "left_out": left_out,
        "secret_files": secret,
        "diff_file": diff_rel,
        "spec_changed": spec_changed,
        "reuse": reuse,
        "last_review": last,
        "open_findings": open_findings,
        "sync_reuse": sync_reuse,
        "other_specs": other_specs,
        "warnings": warnings,
    }
    if fallback is not None:  # REVIEW-COST-AC02
        data["fix_scope_fallback"] = {"code": fallback}
    lines = [f"{spec_id}: review from {base or 'uncommitted changes only'}"]
    if base_from:
        lines[0] += f" ({base_from})"
    if fallback is not None:
        lines.append(f"whole task reviewed: {FIX_SCOPE_FALLBACKS[fallback]} ({fallback})")
    if reuse and (changed or left_out):
        lines.append("no change to this spec's files since the last review; reuse its result")
    elif reuse:
        lines.append("nothing changed since the last review; reuse its result")
    elif not changed:
        lines.append("nothing to review")
    else:
        lines.append(f"{len(changed)} changed file(s); diff: {diff_rel or 'none'}")
    if left_out:
        lines.append(f"{left_out} file(s) left out: changed only by other specs' commits")
    if other_specs:
        lines.append(f"other specs touched: {', '.join(str(o['id']) for o in other_specs)}")
    if secret:
        lines.append(f"secret files (path only): {', '.join(secret)}")
    if sync_reuse:
        lines.append("spec sync reused (no change since the clean sync)")
    if open_findings:
        lines.append(f"open findings: {', '.join(str(f['id']) for f in open_findings)}")
    lines += [f"warning: {w['code']}: {w['message']}" for w in warnings]
    return Result("specone.findings-scope/1", data, 0, "\n".join(lines))


FIX_MAX_FILES = 2  # files a small fix may change besides tests (REVIEW-COST-AC04)
FIX_MAX_LINES = 40  # added plus deleted lines of a small fix (REVIEW-COST-AC04)


def _fixcheck(project: Project, spec: Spec, since_ref: str) -> Result:
    """Checks a small fix's proof order and size, changing no file (REVIEW-COST-AC04).

    Args:
        project: The project.
        spec: The spec.
        since_ref: The commit that was HEAD when the small-fix agent started.

    Returns:
        The `specone.findings-fixcheck/1` result: `proof_ok`, `fix_ok` and the
        failed rules in `reasons`; every failure but a bad `since` exits 0.

    Raises:
        SpeconeError: When git does not accept `since_ref` as a commit.
    """
    root = project.root
    since = secrets.git_text(root, "rev-parse", "--verify", "-q", f"{since_ref}^{{commit}}")
    if not since:
        raise SpeconeError(f"--since {since_ref!r} is not a commit")
    spec_id = cast(str, spec.id)
    reasons: list[str] = []
    state: dict[str, Any] | None
    try:
        state = load_state(project, spec_id, spec=spec)
    except SpeconeError:
        state = None
        reasons.append("state_unreadable")
    if state is not None and state.get("state") != "implementing":
        reasons.append("not_implementing")
    state_file = state_path(project, spec_id, spec=spec)
    globs = trace._test_globs(load_specs(project)[0])
    commit = _fix_commit_reasons(root, spec_id, since, state_file, globs, reasons)
    if state is not None:
        reasons += _fix_run_reasons(project, spec, state, commit)
    fix_reasons = _fix_size_reasons(root, state_file, globs)
    proof_ok = not reasons and "git_failed" not in fix_reasons
    reasons += [code for code in fix_reasons if code not in reasons]
    fix_ok = proof_ok and not fix_reasons
    data = {
        "id": spec_id,
        "since": since,
        "commit": commit,
        "proof_ok": proof_ok,
        "fix_ok": fix_ok,
        "reasons": reasons,
    }
    text = f"{spec_id}: proof {'ok' if proof_ok else 'failed'}, fix {'ok' if fix_ok else 'failed'}"
    if reasons:
        text += f" ({', '.join(reasons)})"
    return Result("specone.findings-fixcheck/1", data, 0, text)


def _fix_commit_reasons(
    root: Path,
    spec_id: str,
    since: str,
    state_file: Path,
    globs: trace.GlobSet,
    reasons: list[str],
) -> str | None:
    """Checks the one test commit after `since`; adds failed rules to `reasons`.

    Lists the commit's files from the git repo's top, so a path outside a
    subfolder project counts too; the spec folder's state.json and
    metrics.json are compared by repo-relative path, test globs by
    project-relative path.

    Returns:
        The commit, or None when there is not exactly one.
    """
    top_text = secrets.git_text(root, "rev-parse", "--show-toplevel")
    top = Path(top_text).resolve() if top_text else None
    commits = commit_files(top, f"{since}..HEAD") if top else None
    head = secrets.git_text(root, "rev-parse", "--verify", "-q", "HEAD")
    if top is None or commits is None or not head:
        reasons.append("git_failed")
        return None
    spec_dir = state_file.resolve().parent
    allowed = {relative(spec_dir / name, top) for name in ("state.json", "metrics.json")}
    if len(commits) != 1:
        reasons.append("commit_count")
        return None
    merged, subject, files = commits[0]
    if merged:
        reasons.append("merge_commit")
    if secrets.git_text(root, "rev-parse", "--verify", "-q", "HEAD^") != since:
        reasons.append("parent_not_since")
    if not subject.startswith(f"test({spec_id}):"):
        reasons.append("subject")
    here = root.resolve()
    # Test globs are project-relative; a path outside the project never matches.
    tests = [rel for rel in files if trace.is_test_file(relative(top / rel, here), globs)]
    if len(tests) != 1:
        reasons.append("test_files")
    if any(rel not in allowed and rel not in tests for rel in files):
        reasons.append("other_files_in_commit")
    return head


def _uncommitted(root: Path, rel: str) -> bool:
    """Tells whether a file differs from HEAD, whatever git hides (AUDIT-FIXES-AC01).

    `git diff` skips a skip-worktree or assume-unchanged file, so the content
    is compared too (line endings aside, which `git diff` judges), and the
    index entry, for a staged change. Not in HEAD, unreadable, over the size
    limit or a failed `git` call: changed.
    """
    path = f"./{rel}"
    head = secrets.git_text(root, "rev-parse", "--verify", "-q", f"HEAD:{path}")
    if not head or secrets.git_text(root, "rev-parse", "--verify", "-q", f":{path}") != head:
        return True
    blob = secrets.git(root, "cat-file", "blob", head)
    same = ("diff", "--quiet", "--no-ext-diff", "--no-textconv", "HEAD", "--", path)
    if blob is None or secrets.git(root, *same) is None:
        return True
    try:
        text = secrets.read_bounded(root / rel, secrets.MAX_TEXT_BYTES)
    except OSError:
        return True
    return text.replace(b"\r\n", b"\n") != blob.replace(b"\r\n", b"\n")


def _red_command(project: Project, spec: Spec, run: dict[str, Any]) -> bool:
    """Tells whether a red run used a command that counts (AUDIT-FIXES-AC01).

    The app's `test`; or, in a run with scope `spec`, the command `testrun`
    finds for the spec now. A front matter `test` other than the app's `test`
    has no scoped command.
    """
    app = app_for(project, spec)
    test = app.get("test") if app else None
    whole = command_sha256(test) if isinstance(test, str) and test.strip() else None
    if whole and same_command(run, cast(str, secrets.mask_secret_values(test)), whole):
        return True
    own = spec_test(spec)
    if run.get("scope") != "spec" or (own and command_sha256(own) != whole):
        return False
    commands = (spec_scoped_test(project, spec), narrowed_test(project, spec))
    return run.get("command_sha256") in [command_sha256(c) for c in commands if c]


def _fix_run_reasons(
    project: Project, spec: Spec, state: dict[str, Any], commit: str | None
) -> list[str]:
    """Checks the spec's newest red run, of any round, and the command it used."""
    runs = [r for r in state.get("runs") or [] if isinstance(r, dict) and r.get("phase") == "red"]
    if not runs:
        return ["no_red_run"]
    run = runs[-1]
    out: list[str] = []
    if commit is None or run.get("commit") != commit:
        out.append("run_commit")
    if run.get("dirty") is not False:
        out.append("run_dirty")
    inputs = (CONFIG_FILE, spec.rel_path)
    if any(_uncommitted(project.root, rel) for rel in inputs) or not _red_command(
        project, spec, run
    ):
        out.append("run_command")
    code = run.get("exit_code")
    if not isinstance(code, int) or isinstance(code, bool) or code in (0, 127):
        out.append("run_exit_code")
    if run.get("collection_error") not in (None, False):
        out.append("run_collection_error")
    if run.get("timed_out") not in (None, False):
        out.append("run_timed_out")
    return out


def _fix_size_reasons(root: Path, state_file: Path, globs: trace.GlobSet) -> list[str]:
    """Checks the uncommitted fix: no test file, few files and lines, no binary.

    Counts changes across the whole git repo, also outside a subfolder
    project; only the spec folder's state.json, metrics.json and review.sarif
    (AUDIT-FIXES-AC02) are left out.
    """
    top_text = secrets.git_text(root, "rev-parse", "--show-toplevel")
    if not top_text:
        return ["git_failed"]
    top = Path(top_text).resolve()
    here = root.resolve()
    spec_dir = state_file.resolve().parent
    own = ("state.json", "metrics.json", "review.sarif")
    allowed = {relative(spec_dir / name, top) for name in own}
    out = secrets.git(
        top,
        "diff",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--numstat",
        "-z",
        "HEAD",
    )
    others = secrets.git(top, "ls-files", "--others", "--exclude-standard", "-z")
    if out is None or others is None:
        return ["git_failed"]
    lines: dict[str, int | None] = {}
    for record in os.fsdecode(out).split("\0"):
        added, _, rest = record.partition("\t")
        deleted, _, rel = rest.partition("\t")
        if rel:
            both = f"{added}{deleted}"
            lines[rel] = int(added) + int(deleted) if both.isdigit() else None
    for rel in {os.fsdecode(raw) for raw in others.split(b"\0") if raw}:
        try:
            text = secrets.read_bounded(top / rel, secrets.MAX_TEXT_BYTES)
            binary = b"\0" in text or len(text) > secrets.MAX_TEXT_BYTES
            lines[rel] = None if binary else len(text.decode("utf-8").splitlines())
        except (OSError, UnicodeDecodeError):
            lines[rel] = None
    # Test globs are project-relative; a path outside the project never matches.
    changed = {relative(top / rel, here): n for rel, n in lines.items() if rel not in allowed}
    reasons: list[str] = []
    if any(trace.is_test_file(rel, globs) for rel in changed):
        reasons.append("fix_test_file")
    if sum(not trace.is_test_file(rel, globs) for rel in changed) > FIX_MAX_FILES:
        reasons.append("fix_files")
    counts = list(changed.values())
    if None in counts:
        reasons.append("fix_binary")
    elif sum(n for n in counts if n is not None) > FIX_MAX_LINES:
        reasons.append("fix_lines")
    return reasons
