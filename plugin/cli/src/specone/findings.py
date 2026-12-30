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
DRIFT_SEVERITIES = ("minor", "nit")
STATUSES = ("open", "fixed", "waived")
CLOSED = ("waived",)

WAIVER_TYPES = ("false-positive", "accepted-risk", "wont-fix")

LEGACY_ACCEPTED = "accepted"
LEGACY_REASON = "accepted in review"


@dataclass(frozen=True)
class FieldError:
    "."







    index: int | None
    field: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        "."




        return {"index": self.index, "field": self.field, "message": self.message}


def parse_input(text: str) -> list[object]:
    "."










    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as err:
        raise SpeconeError(f"findings input: not valid JSON: {err}") from err
    if isinstance(data, list):
        return list(data)
    if isinstance(data, dict) and isinstance(data.get("findings"), list):
        return list(data["findings"])
    raise SpeconeError("findings input: expected a list or an object with a `findings` list")


def _is_text(value: object) -> bool:
    "."







    return isinstance(value, str) and bool(value.strip())


def _file_problem(value: object) -> str | None:
    "."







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
    "."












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
    "."

    out = secrets.git(root, "--literal-pathspecs", "log", "-1", "--format=%H", "HEAD", "--", rel)
    return bool(out and out.strip())


def check_locations(root: Path, findings: Sequence[dict[str, Any]]) -> list[FieldError]:
    "."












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
                continue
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
    "."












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
                del clean["drift_ac"]
            for name in ("summary", "evidence", "fix"):
                if name in clean:
                    clean[name] = secrets.mask_secret_values(clean[name])
            normalized.append(clean)
    return ([] if errors else normalized), errors


def duplicate_keys(
    normalized: Sequence[dict[str, Any]], same_as: Sequence[object]
) -> list[FieldError]:
    "."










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
    "."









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
        if waiver.get("type"):
            suppression["properties"] = {"type": waiver["type"]}
        result["suppressions"] = [suppression]
    result["properties"] = dict(finding)
    return result


def sarif_log(
    findings: Sequence[dict[str, Any]], *, run_properties: dict[str, Any] | None = None
) -> dict[str, Any]:
    "."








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
    "."







    return spec.path.parent / SARIF_NAME


def _sarif_rel(spec: Spec) -> str:
    "."







    return (PurePosixPath(spec.rel_path).parent / SARIF_NAME).as_posix()


def _number(finding_id: str) -> int:
    "."







    match = FINDING_ID_RE.match(finding_id)
    return int(match.group(1)) if match else 0


def load_findings(spec: Spec) -> list[dict[str, Any]]:
    "."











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
    except (json.JSONDecodeError, RecursionError) as err:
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
    "."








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
    "."







    ids = [f["id"] for f in findings if f["severity"] == "blocker" and f["status"] == "open"]
    return sorted(ids, key=_number)


def open_blockers(spec: Spec) -> list[str]:
    "."







    return _blocker_ids(load_findings(spec))


def _key(finding: dict[str, Any]) -> tuple[str, str, str, str]:
    "."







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
    "."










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
    "."
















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
    "."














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
    "."













    place = _key(item)[:3]
    same = [f for f in stored if _key(f)[:3] == place]
    waived = [f for f in same if f["status"] in CLOSED]
    if not waived:
        return None
    rank = SEVERITIES.index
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
    "."























    now = now_iso()

    by_key = {_key(f): f for f in stored if f["status"] not in CLOSED}
    by_id = {f["id"]: f for f in stored}
    next_number = max((_number(f["id"]) for f in stored), default=0) + 1
    added: list[str] = []
    seen: set[tuple[str, str, str, str]] = set()
    for item, target in zip(reported, same_as, strict=True):
        if target is not None:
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
                continue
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
                "seen_commit": closer.get("commit"),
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
        for name in ("drift_ac", "drift_ac_sha256"):
            if name in item:
                current[name] = item[name]
            else:
                current.pop(name, None)
        if current["status"] == "fixed":
            current["status"] = "open"
            current["fixed_at"] = None
            current["fixed_by"] = None
        current["baseline"] = baseline_of(current)
        current["seen_commit"] = closer.get("commit")
        current.pop("fix_claim", None)
    fixed: list[str] = []
    for finding in stored:
        if finding["status"] != "open":
            continue
        same = finding["lens"] == lens and finding.get("task") == task
        if same and _key(finding) not in seen:
            reason, by_claim = _decide(finding, lens, claims, keep_open, now)
        elif claims is not None and finding.get("fix_claim") is not None and not same:
            reason, by_claim = _settle(finding, claims)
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
    "."











    evidence = claims.evidence.get(finding["id"]) if claims is not None else None
    finding.pop("fix_claim", None)
    reason = keep_open(finding)
    if claims is None or evidence is None or reason not in CLAIMABLE:
        return reason, False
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
    "."





    claim = finding.get("fix_claim")
    commit = claim.get("commit") if isinstance(claim, dict) else None
    if claims.clean and commit is not None and commit == claims.head and claims.full(commit):
        return None, True
    finding.pop("fix_claim", None)
    return "claim dropped", False


def load_last_review(spec: Spec) -> dict[str, Any] | None:
    "."








    load_findings(spec)
    try:
        data = json.loads(read_text_bounded(sarif_path(spec)))
    except FileNotFoundError:
        return None
    runs = data["runs"]
    props = runs[0].get("properties") if runs else None
    record = props.get("last_review") if isinstance(props, dict) else None
    return dict(record) if isinstance(record, dict) else None





H2_RE = re.compile(r"^##\s+(.*)$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


def ac_section_text(text: str) -> str:
    "."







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
    "."






    from specone.approve import _json_hash, test_hash

    section = ac_section_text(spec.path.read_text(encoding="utf-8", errors="replace"))
    tests = test_hash(spec) if fields is None else _json_hash(fields)
    return hashlib.sha256(f"{section}\0{tests}".encode()).hexdigest()


def same_review_spec(last: dict[str, Any], spec: Spec) -> bool:
    "."




    if isinstance(last.get("ac_sha256"), str):
        return bool(last["ac_sha256"] == spec_ac_sha256(spec))
    return bool(last.get("spec_sha256") == spec_sha256(spec))


def same_reuse_spec(project: Project, spec: Spec, stored: object, commit: object) -> bool:
    "."















    from specone.approve import test_fields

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
    "."







    return hashlib.sha256(spec.path.read_bytes()).hexdigest()


def _write(
    spec: Spec, findings: Sequence[dict[str, Any]], last_review: dict[str, Any] | None
) -> None:
    "."






    for finding in findings:
        finding.setdefault("fixed_by", None)
    props: dict[str, Any] = {"spec_id": spec.id}
    if last_review is not None:
        props["last_review"] = last_review
    write_json_atomic(sarif_path(spec), sarif_log(findings, run_properties=props))


@register_guard
def _major_guard(move: Move) -> list[Refusal]:
    "."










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
    "."













    if move.frm != "implementing" or move.to not in ("reviewing", "verifying"):
        return []
    if move.state.get("lane") != "full":
        return []
    design = load_design(move.spec)
    if design is None or _host_plan(design.path):
        return []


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
    "."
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
    "."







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
    "."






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

    accept = actions.add_parser("accept", parents=[global_flags()])
    accept.add_argument("words", nargs="*")
    accept.add_argument("--by")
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
    "."














    action = args.findings_action
    if action == "add":
        if args.lens not in KNOWN_LENSES:
            known = ", ".join(KNOWN_LENSES)
            raise UsageError(f"unknown_lens: --lens {args.lens!r} is not one of {known}")
        spec = find_spec(project, args.id)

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

            noted = {"commit": last.get("commit"), "at": last.get("at")}
            update_state(project, str(spec.id), lambda s: s.update(last_review=noted))
        return result
    if action == "list":
        spec = find_spec(project, args.id)
        return _result(spec, load_findings(spec), counts=False, waivers=True)
    if action == "accept":
        raise UsageError(_accept_removed(args.words))
    if action == "scope":
        task = _task_arg(args.task)
        if args.full and (task is not None or args.base is not None):
            other = "--task" if task is not None else "--base"
            raise UsageError(f"--full and {other} cannot be used together")
        if task is not None and args.base is not None:
            raise UsageError("--task and --base cannot be used together")
        if args.fixes and task is None:
            raise UsageError("--fixes needs --task N")
        return _scope(
            project, find_spec(project, args.id), args.base, task, full=args.full, fixes=args.fixes
        )
    if action == "synced":
        return _record_sync(project, find_spec(project, args.id))
    if action == "fixcheck":
        return _fixcheck(project, find_spec(project, args.id), args.since)
    if args.type not in WAIVER_TYPES:
        shown = "missing" if args.type is None else repr(args.type)
        raise UsageError(f"--type is {shown}; use one of {', '.join(WAIVER_TYPES)}")
    by = _owner_name(args, project)
    if not args.reason.strip():
        raise UsageError("--reason must not be empty")
    spec = find_spec(project, args.id)
    return _waive(spec, args.findings, by, args.reason, args.type, _local_file(project, spec))


def _accept_removed(words: Sequence[str]) -> str:
    "."




    typed = [w for w in words if not w.startswith("-")]
    spec_id = typed[0] if typed else "<ID>"
    found = " ".join(typed[1:]) or "<finding>..."
    return (
        "this command was removed; run "
        f"`specone findings waive {spec_id} {found} --type accepted-risk --reason <text>`"
    )


def _owner_name(args: argparse.Namespace, project: Project) -> str:
    "."




    from specone.approve import git_identity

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
    "."




    if value is not None and not TASK_RE.fullmatch(value):
        raise UsageError(f"--task {value!r} must be a task number such as 1.2")
    return value


def _local_file(project: Project, spec: Spec) -> Path:
    "."



    return local_file(project, f"{cast(str, spec.id)}.review.sarif")


def _read_input(source: str) -> str:
    "."











    limit = secrets.MAX_TEXT_BYTES
    if source == "-":
        stream = getattr(sys.stdin, "buffer", None)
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


read_input = _read_input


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
    "."


















    blockers = _blocker_ids(findings)
    data: dict[str, Any] = {
        "id": spec.id,
        "file": _sarif_rel(spec),
        "errors": [e.to_dict() for e in errors],
        "added": list(added),
        "fixed": list(fixed),
        "kept_open": [dict(k) for k in kept_open],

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
        if waivers:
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
    "."















    posix = PurePosixPath(rel)
    if posix.is_absolute() or ".." in posix.parts:
        return OUTSIDE
    try:
        top = root.resolve()
        path = (root / rel).resolve()
    except (OSError, RuntimeError, ValueError):
        return UNREADABLE
    if not path.is_relative_to(top):
        return OUTSIDE
    if not secrets.is_regular_file(path):
        try:
            os.lstat(path)
        except (FileNotFoundError, NotADirectoryError):
            return None
        except OSError:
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
    "."
    from specone.context import uncommitted_files

    parts = [head or ""]
    own = _sarif_rel(spec)
    files = uncommitted_files(project)
    if files is None or DIRTY_UNKNOWN in files or DIRTY_OTHER_TREE in files:
        return None
    for rel in files:
        if rel != own:
            parts.append(f"{rel}\0{_file_sha256(project.root, rel)}")
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def _baseline(project: Project, state: str | None) -> Baseline:
    "."

    def baseline_of(finding: dict[str, Any]) -> dict[str, Any]:
        rel = finding.get("file")
        if isinstance(rel, str) and rel:
            return {"file_sha256": _file_sha256(project.root, rel)}
        return {"tree": state}

    return baseline_of


def _older_changed(project: Project, spec: Spec, finding: dict[str, Any]) -> str:
    "."













    from specone.context import uncommitted_files

    first_seen = finding.get("first_seen")
    if not isinstance(first_seen, str) or not first_seen or first_seen.startswith("-"):
        return "close"
    rel = finding.get("file")
    has_file = isinstance(rel, str) and bool(rel)
    if has_file and _file_sha256(project.root, str(rel)) in (OUTSIDE, UNREADABLE):
        return "unknown"
    commit = _commit_before(project.root, first_seen)
    if commit is None:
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
    "."




    found = secrets.git(root, "log", "-1", "-z", "--format=%H", f"--before={first_seen}", "HEAD")
    if found is None:
        return None
    return next((n for n in os.fsdecode(found).split("\0") if n), "")


def _seen_commit(root: Path, finding: dict[str, Any]) -> str | None:
    "."




    seen = finding.get("seen_commit")
    if isinstance(seen, str) and secrets.COMMIT_RE.fullmatch(seen):
        return seen
    first_seen = finding.get("first_seen")
    if not isinstance(first_seen, str) or not first_seen or first_seen.startswith("-"):
        return None
    commit = _commit_before(root, first_seen)
    return commit if commit and secrets.COMMIT_RE.fullmatch(commit) else None


def _no_git_history(root: Path) -> bool:
    "."




    if secrets.find_program("git") is None:
        return True
    if not secrets.in_git_tree(root):
        return True
    out = secrets.git(root, "rev-list", "-n", "1", "--all")
    return out is not None and not out.strip()


def _valid_baseline(stored: object, key: str) -> bool:
    "."
    if not isinstance(stored, dict) or set(stored) != {key}:
        return False
    value = stored[key]
    if value is None:
        return key == "file_sha256"
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}|size:\d+:mtime:\d+", value))


def _other_ac_hashes(project: Project, spec: Spec) -> dict[str, str]:
    "."
    from specone.approve import ac_hash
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
    "."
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
    "."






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
    "."



















    every = parse_input(text)
    for item in every:
        if isinstance(item, dict) and "lens" not in item:
            item["lens"] = lens

    items, where, claims, errors = _split_claims(every, lens, task)
    same_as: list[object] = []
    for item in items:
        same_as.append(item.pop("same_as", None) if isinstance(item, dict) else None)
    ac_ids = [ac.id for ac in spec.acs if ac.id is not None]

    drifts = any(isinstance(i, dict) and i.get("drift_ac") is not None for i in items)
    others = _other_ac_hashes(project, spec) if drifts else {}
    reported, found = check_findings(items, lens=lens, ac_ids=ac_ids, drift_acs=others)
    for item in reported:
        if "drift_ac" in item:
            item["drift_ac_sha256"] = others[item["drift_ac"]]
    if not found:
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


            kept_tasks = previous.get("task_reviews") if previous else None
            reviews = dict(kept_tasks) if isinstance(kept_tasks, dict) else {}
            last_review = {
                **(previous or {}),
                "task_reviews": {**reviews, task: head},
                "task_rounds": _add_round(previous, task, head),
            }
        else:


            lenses = previous.get("lenses") if previous else None
            kept = dict(lenses) if isinstance(lenses, dict) else {}
            last_review = {**cast(dict[str, Any], last_review), "lenses": {**kept, lens: head}}


            same_round = previous is not None and previous.get("commit") == head
            if same_round and previous and "base_from" in previous:
                last_review["base_from"] = previous["base_from"]
            elif project is not None:
                last_review["base_from"] = _base(project, spec, None, previous)[1]
            old = previous.get("dirty_lenses") if previous else None
            dirty_lenses = {str(x) for x in old} - {lens} if isinstance(old, list) else set()
            last_review["dirty_lenses"] = sorted(dirty_lenses | ({lens} if dirty else set()))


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
    "."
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
    "."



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
    "."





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
    "."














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
    "."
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
    "."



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
    "."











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
    "."


















    ids = list(dict.fromkeys(finding_ids))
    load_findings(spec)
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
    "."












    match = [f for f in stored if f["id"] == finding_id]
    if not match:
        raise SpeconeError(f"unknown finding: {finding_id}")
    if match[0]["status"] == "fixed":
        raise SpeconeError(f"finding {finding_id} is fixed, nothing to {verb}")
    return match[0]


def _refuse_closed(finding: dict[str, Any]) -> None:
    "."







    if finding["status"] == "waived":
        old = finding.get("waiver") or {}
        raise SpeconeError(
            f"finding {finding['id']} is already waived by {old.get('by')} on {old.get('at')}: "
            f"{old.get('reason')}"
        )


def _base(
    project: Project, spec: Spec, option: str | None, last: dict[str, Any] | None
) -> tuple[str | None, str | None]:
    "."
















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


        if merge_base is not None and _strictly_older(root, reviewed, merge_base[0]):
            return merge_base
        return reviewed, "last_review"


    if merge_base is not None:
        return merge_base
    runs = load_state(project, cast(str, spec.id)).get("runs") or []
    for run_record in runs:
        if not isinstance(run_record, dict) or run_record.get("phase") != "red":
            continue
        if run_record.get("matched") is not True or run_record.get("exit_code") == 127:
            continue
        commit = str(run_record.get("commit") or "")
        if secrets.COMMIT_RE.fullmatch(commit):
            return commit, "first_red_run"
    return None, None


def _branch_merge_base(project: Project, spec: Spec) -> tuple[str, str] | None:
    "."










    branch = secrets.git_text(project.root, "branch", "--show-current")
    if branch not in spec_branches(str(spec.id)):
        return None
    return branch_start(project, str(spec.id), "HEAD")


def _strictly_older(root: Path, older: str, newer: str) -> bool:
    "."









    if older == newer:
        return False
    return secrets.git(root, "merge-base", "--is-ancestor", older, newer) is not None


def _untracked(root: Path) -> set[str]:
    "."







    out = secrets.git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".")
    return {os.fsdecode(raw) for raw in (out or b"").split(b"\0") if raw}


def _new_file_diff(root: Path, rel: str) -> str:
    "."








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
    "."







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
    "."








    out: list[str] = []
    section: list[str] = []
    in_config = False

    def flush() -> None:
        if section:

            out.append(cast(str, secrets.mask_secret_values("".join(section))))
            section.clear()

    for line in text.splitlines(keepends=True):




        if line.startswith(("diff --git ", "new file ")) and not line.startswith("new file mode "):
            flush()
            last = line.rstrip("\n").rsplit(" ", 1)[-1]
            in_config = last == CONFIG_FILE or last.endswith(f"/{CONFIG_FILE}")
        (section if in_config else out).append(line)
    flush()
    return "".join(out)


def _diff_text(root: Path, base: str | None, files: Sequence[str], has_head: bool) -> str:
    "."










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
            "--no-renames",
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
    "."
















    found = _task_commits(project, spec, task) or []
    if not found:
        raise SpeconeError(
            f"no commit for task {task} of {spec.id}: expected a subject like "
            f"`feat({spec.id}): ...` and a `Task: {task}` line"
        )
    oldest_parents = found[-1][1]
    return oldest_parents[0] if oldest_parents else EMPTY_TREE, found[0][0]


def _task_commits(project: Project, spec: Spec, task: str) -> list[tuple[str, list[str]]] | None:
    "."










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
    "."











    root = project.root
    reviews = last.get("task_reviews") if last else None
    reviewed = reviews.get(task) if isinstance(reviews, dict) else None
    if not isinstance(reviewed, str):
        return "no_task_review"
    if not secrets.COMMIT_RE.fullmatch(reviewed):
        return "not_a_commit"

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
    "."















    from specone.context import _status_paths

    if not isinstance(commit, str) or not secrets.COMMIT_RE.fullmatch(commit):
        return None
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
    "."





    from specone.context import _folder_glob
    from specone.trace import compile_glob

    glob = compile_glob(_folder_glob(project, entry))
    if any(c in entry for c in "*?["):
        return glob.fullmatch
    plain = entry.rstrip("/")
    return lambda name: name == plain or name.startswith(f"{plain}/") or glob.fullmatch(name)


def _spec_at(project: Project, spec: Spec, commit: object) -> Spec | None:
    "."





    from specone.spec import parse_spec

    if not isinstance(commit, str) or not secrets.COMMIT_RE.fullmatch(commit):
        return None
    raw = secrets.git(project.root, "show", f"{commit}:./{spec.rel_path}")
    if raw is None:
        return None
    return parse_spec(raw.decode("utf-8", errors="replace"), spec.path, project.root)


def _entries_at(project: Project, spec: Spec, commit: str) -> list[list[str]] | None:
    "."
    parsed = _spec_at(project, spec, commit)
    if parsed is None:
        return None
    return [parsed.list_field("code"), parsed.list_field("tests")]


def bad_entry(entry: str) -> bool:
    "."



    posix = PurePosixPath(entry)
    return not entry.strip() or posix.is_absolute() or ".." in posix.parts


def _entries_kept(before: list[list[str]] | None, code: list[str], tests: list[str]) -> bool:
    "."




    if before is None:
        return False
    return set(before[0]) <= set(code) and set(before[1]) <= set(tests)


def review_untouched(
    project: Project, spec: Spec, commit: str, end: str | None, paths: Sequence[str]
) -> bool:
    "."

























    from specone.context import secret_renames

    specs = relative(project.specs_dir, project.root)
    sarif = _sarif_rel(spec)
    folder = relative(spec.path.parent, project.root).rstrip("/") + "/"

    def done_file(name: str) -> bool:
        rest = name[len(folder) :].split("/") if name.startswith(folder) else []
        return rest in (["spec.md"], ["pr.md"]) or (
            len(rest) == 2 and rest[0] == "changes" and rest[1].endswith(".md")
        )


    code, tests = spec.list_field("code"), spec.list_field("tests")
    if any(bad_entry(entry) for entry in (*code, *tests)):
        return False
    names = [p for p in paths if p != sarif and not not_proof_file(p, specs) and not done_file(p)]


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




    keep_uncommitted = end is None and not code and not tests
    kept, _left_out = _kept_files(
        project, spec, commit, names, keep_uncommitted=keep_uncommitted, first=True
    )
    if kept:
        return False
    renames = secrets.memo(
        ("secret_renames", str(project.root), commit, end, tuple(paths)),
        lambda: secret_renames(project, commit, end, paths),
    )
    return not renames


MAX_AC_SCAN_BYTES = 8 * 1024 * 1024
"""A larger changed file is not read for AC IDs (REVIEW-SCOPE-AC02)."""

_SCOPE_RE = re.compile(r"^[a-z]+\(([^)]*)\)!?: ", re.IGNORECASE)


def _scope_names(subject: str) -> set[str]:
    "."
    match = _SCOPE_RE.match(subject)
    if match is None:
        return set()
    return {name.strip().upper() for name in match.group(1).split(",") if name.strip()}


def _file_ac_refs(root: Path, rel: str) -> set[str]:
    "."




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
    "."
    refs = secrets.memo(("ac_refs", str(root), rel), lambda: _file_ac_refs(root, rel))
    return not refs.isdisjoint(ac_ids)


def _hunk_refs(diff: str) -> dict[str, set[str]]:
    "."








    from specone.trace import find_ac_refs

    found: dict[str, set[str]] = {}
    name: str | None = None
    in_hunk = False
    for line in diff.splitlines():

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
    "."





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
    "."
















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
    "."

















    from specone.context import _status_paths, rename_origins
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
        return [hit], len(changed) - 1
    recent = secrets.memo(("commits", str(root)), lambda: commit_files(root, "-n", "2000", "HEAD"))
    prefix = secrets.git(root, "rev-parse", "--show-prefix")
    status = _status_paths(project, os.fsdecode(prefix or b"").strip())
    if recent is None or prefix is None or status is None:
        return everything
    if keep_uncommitted:
        marked |= status | (rename_origins(project) or set())
    for _merge, subject, files in recent:
        if own in _scope_names(subject):
            marked.update(files)
    ac_ids = {ac.id for ac in spec.acs if ac.id}
    kept = [p for p in changed if direct(p) or _names_ac(root, p, ac_ids)]
    return kept, len(changed) - len(kept)


def _sync_reuse(project: Project, spec: Spec, ac_sha: str) -> bool:
    "."













    last = load_state(project, cast(str, spec.id)).get("last_sync")
    if not isinstance(last, dict):
        return False
    commit = last.get("commit")
    if last.get("ac_sha256") != ac_sha and not same_reuse_spec(
        project, spec, last.get("ac_sha256"), commit
    ):
        return False
    paths = review_paths(project, commit)
    return paths is not None and review_untouched(project, spec, cast(str, commit), None, paths)


def _record_sync(project: Project, spec: Spec) -> Result:
    "."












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
    "."



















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


        base, base_from = _base(project, spec, None, None)
        if base is None:
            raise SpeconeError(
                "no base for a full diff: no merge base with main or master and no matched red run"
            )
        specs = relative(project.specs_dir, root)
        branch = outside_spec_folder(spec, changed_files(project, base, include_config=True))

        changed = [p for p in branch or [] if not not_proof_file(p, specs)]
        reuse_ok = False
        name = f"{spec_id}.full.review.diff"
    elif task is None:
        base, base_from = _base(project, spec, option, last)
        changed = [
            p for p in changed_files(project, base, include_config=True) or [] if p != sarif_rel
        ]
        reuse_ok = option is None
        name = f"{spec_id}.review.diff"
    elif isinstance(fixed, tuple):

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
    from specone.context import secret_renames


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


        changed, left_out = _kept_files(project, spec, base, changed)
    shown = [p for p in changed if p not in secret]
    reuse = False
    if (
        reuse_ok
        and last is not None
        and (
            not spec_changed
            or same_reuse_spec(project, spec, last.get("ac_sha256"), last.get("commit"))
        )
    ):


        since = review_paths(project, last.get("commit"))
        commit = cast(str, last.get("commit"))
        reuse = since is not None and review_untouched(project, spec, commit, None, since)
    diff_path = local_file(project, name)
    diff_rel: str | None = None
    text = ""
    if shown:
        diff_path.parent.mkdir(parents=True, exist_ok=True)
        if steps is not None:
            parts = [
                _range_diff(root, par, com, [f for f in shown if f in files])
                for par, com, files in steps
                if any(f in files for f in shown)
            ]
            if None in parts:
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
        text = _mask_config_diff(text)
        write_text_atomic(diff_path, text)
        diff_rel = diff_path.relative_to(root).as_posix()
    elif diff_path.exists():
        diff_path.unlink()

    other_specs = _other_specs(project, spec, shown, text) if not full and task is None else []

    sync_reuse = full and _sync_reuse(project, spec, spec_ac_sha256(spec))
    keep = ("id", "lens", "severity", "slug", "file", "line", "summary", "task")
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
    if fallback is not None:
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


FIX_MAX_FILES = 2
FIX_MAX_LINES = 40


def _fixcheck(project: Project, spec: Spec, since_ref: str) -> Result:
    "."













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
    "."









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

    tests = [rel for rel in files if trace.is_test_file(relative(top / rel, here), globs)]
    if len(tests) != 1:
        reasons.append("test_files")
    if any(rel not in allowed and rel not in tests for rel in files):
        reasons.append("other_files_in_commit")
    return head


def _uncommitted(root: Path, rel: str) -> bool:
    "."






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
    "."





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
    "."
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
    "."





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
