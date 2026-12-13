"""`specone audit`: dependency vulnerabilities and the security report (spec: CLI-AUDIT).

The deterministic half of `/specone:security`. `specone audit` checks every
resolved dependency version from stack detection (CLI-STACK) against the
OSV database (AC01). `specone audit --sarif PATH --input FILE` checks the
security reviewer's code findings and the user's waivers and writes one
SARIF 2.1.0 report with the code findings and the advisories (AC02); the
finding checks and the SARIF mapping are CLI-FINDINGS' own.

Network access goes only through `http_fetch`, only to `OSV_API`, with the
standard library (D0003, D0019 amendment). Tests pass a fake transport.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import urllib.parse
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import specone.findings as findings
from specone import __version__
from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command
from specone.findings import FieldError
from specone.metrics import METRICS_FILE
from specone.project import Project
from specone.secrets import is_secret, mask_secret_values
from specone.spec import SARIF_NAME
from specone.stack.detect import apps_from_config, detect
from specone.stack.files import pep503
from specone.stack.model import Detection
from specone.state import STATE_FILE, write_json_atomic

SCHEMA = "specone.audit/1"
OSV_API = "https://api.osv.dev/v1"
OSV_HOST = "https://api.osv.dev"
OSV_VULN_URL = "https://osv.dev/vulnerability/"
ECOSYSTEMS: dict[str, str] = {"python": "PyPI", "node": "npm", "go": "Go"}
BATCH_MAX = 1000
MAX_PAGES = 50  # pages per query; more is an unexpected answer, never a hang
# A version a registry publishes: starts with a digit (an optional `v`), no `:`
# `/` or `@`, so git URLs, `file:`/`link:` paths and aliases are never sent (D0019).
REGISTRY_VERSION_RE = re.compile(r"^v?\d[0-9A-Za-z.+!_-]*$")
URL_USERINFO_RE = re.compile(r"(?<=://)[^/@\s]+@")
WORKERS = 8
# The files in a spec folder that `--sarif` must never overwrite (CLI-HARDENING-AC01).
SPEC_FILE_NAMES = frozenset({SARIF_NAME, STATE_FILE, METRICS_FILE, "spec.md"})
TIMEOUT_SECONDS = 30
MAX_BODY = 16 * 1024 * 1024
LEVELS = ("critical", "high", "medium", "low", "unknown")
DATABASE_LEVELS: dict[str, str] = {
    "critical": "critical",
    "high": "high",
    "moderate": "medium",
    "medium": "medium",
    "low": "low",
}
FINDING_SEVERITY: dict[str, str] = {
    "critical": "blocker",
    "high": "major",
    "medium": "minor",
    "low": "nit",
    "unknown": "major",  # an unrated advisory is never shown as harmless (design Q1)
}
WAIVER_FIELDS = ("id", "by", "reason")
VERSION_RE = re.compile(r"^v?(\d+(?:\.\d+)*)(?:[-.]?(a|alpha|b|beta|c|rc|pre|preview)[.-]?(\d*))?$")
PRE_RANK: dict[str, int] = {"a": 0, "alpha": 0, "b": 1, "beta": 1}

Fetch = Callable[[str, str, object], object]


class OsvError(Exception):
    """The OSV database could not be reached or gave an unexpected answer."""


@dataclass(frozen=True, order=True)
class Query:
    """One package version to check.

    Attributes:
        ecosystem: The OSV ecosystem (`PyPI`, `npm` or `Go`).
        name: The package name (PEP 503 normalized for PyPI; the module path
            for Go).
        version: The resolved version.
    """

    ecosystem: str
    name: str
    version: str


# ---------------------------------------------------------------- collect


def registry_version(version: str) -> bool:
    """Tells whether a resolved version is a registry version OSV can check (D0019)."""
    return bool(REGISTRY_VERSION_RE.match(version))


def _masked(value: object) -> object:
    """Strips URL user info and known secret values from a shown value."""
    if not isinstance(value, str):
        return value
    return mask_secret_values(URL_USERINFO_RE.sub("***@", value))


def collect(
    detection: Detection,
) -> tuple[dict[Query, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Turns detected dependencies into OSV queries (AC01).

    Args:
        detection: The stack detection result.

    Returns:
        The queries, each mapped to where it is used (`app`, root-relative
        `source`, `line`), and the dependencies without a resolved version.
    """
    queries: dict[Query, list[dict[str, Any]]] = {}
    not_checkable: list[dict[str, Any]] = []
    for app in detection.apps:
        for dep in app.dependencies:
            source = dep.source if app.path == "." else f"{app.path}/{dep.source}"
            if dep.resolved is None or not registry_version(dep.resolved):
                not_checkable.append(
                    {
                        "app": app.name,
                        "name": dep.name,
                        "ecosystem": dep.ecosystem,
                        "constraint": _masked(dep.constraint),
                        "source": source,
                        "line": dep.line,
                        "reason": "no resolved version"
                        if dep.resolved is None
                        else "not a registry version",
                    }
                )
                continue
            query = Query(ECOSYSTEMS[dep.ecosystem], dep.name, dep.resolved)
            usage = {"app": app.name, "source": source, "line": dep.line}
            uses = queries.setdefault(query, [])
            if usage not in uses:
                uses.append(usage)
    not_checkable.sort(key=lambda d: (d["app"], d["name"]))
    return queries, not_checkable


# ---------------------------------------------------------------- pure logic


def version_key(version: str) -> tuple[Any, ...] | None:
    """Returns a sort key for a version, or None when it cannot be parsed.

    The leading release numbers compare as numbers (`1.2.10` > `1.2.9`,
    trailing zeros ignored); a pre-release (`a`, `b`, `rc`, `-alpha`) sorts
    before its release. Epochs, post, dev and local versions give None.

    Args:
        version: The version text.

    Returns:
        The key, or None.
    """
    match = VERSION_RE.match(version.strip().lower())
    if match is None:
        return None
    release = [int(part) for part in match.group(1).split(".")]
    while len(release) > 1 and release[-1] == 0:
        release.pop()
    pre = match.group(2)
    if pre is None:
        return (tuple(release), (1, 0, 0))
    return (tuple(release), (0, PRE_RANK.get(pre, 2), int(match.group(3) or 0)))


_CVSS_WEIGHTS: dict[str, dict[str, float]] = {
    "AV": {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2},
    "AC": {"L": 0.77, "H": 0.44},
    "PR": {"N": 0.85, "L": 0.62, "H": 0.27},
    "UI": {"N": 0.85, "R": 0.62},
    "S": {"U": 0.0, "C": 1.0},
    "C": {"H": 0.56, "L": 0.22, "N": 0.0},
    "I": {"H": 0.56, "L": 0.22, "N": 0.0},
    "A": {"H": 0.56, "L": 0.22, "N": 0.0},
}
_CVSS_OPTIONAL = frozenset(
    {"E", "RL", "RC", "CR", "IR", "AR", "MAV", "MAC", "MPR", "MUI", "MS", "MC", "MI", "MA"}
)


def _roundup(value: float) -> float:
    """CVSS v3.1 Roundup: the smallest one-decimal number >= value."""
    scaled = round(value * 100_000)
    if scaled % 10_000 == 0:
        return scaled / 100_000.0
    return (math.floor(scaled / 10_000) + 1) / 10.0


def cvss3_score(vector: str) -> float | None:
    """Computes the CVSS 3.x base score of a vector (FIRST CVSS v3.1, section 7).

    Args:
        vector: A vector such as `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`.

    Returns:
        The base score, or None for a malformed vector.
    """
    parts = vector.strip().split("/")
    if parts[0] not in ("CVSS:3.0", "CVSS:3.1"):
        return None
    metrics: dict[str, str] = {}
    for part in parts[1:]:
        name, sep, value = part.partition(":")
        if not sep or name in metrics:
            return None
        if name not in _CVSS_WEIGHTS and name not in _CVSS_OPTIONAL:
            return None
        metrics[name] = value
    weights: dict[str, float] = {}
    for name, table in _CVSS_WEIGHTS.items():
        if metrics.get(name) not in table:
            return None
        weights[name] = table[metrics[name]]
    changed = metrics["S"] == "C"
    if changed and metrics["PR"] in ("L", "H"):
        weights["PR"] = {"L": 0.68, "H": 0.5}[metrics["PR"]]
    iss = 1 - (1 - weights["C"]) * (1 - weights["I"]) * (1 - weights["A"])
    impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15 if changed else 6.42 * iss
    exploitability = 8.22 * weights["AV"] * weights["AC"] * weights["PR"] * weights["UI"]
    if impact <= 0:
        return 0.0
    total = impact + exploitability
    return _roundup(min(1.08 * total if changed else total, 10.0))


def _rating(score: float) -> str:
    """Maps a CVSS 3.x base score to a level (0.0 has no rating)."""
    if score >= 9.0:
        return "critical"
    if score >= 7.0:
        return "high"
    if score >= 4.0:
        return "medium"
    if score >= 0.1:
        return "low"
    return "unknown"


def _dict(value: object) -> dict[str, Any]:
    """Returns the value when it is a dict, else an empty dict."""
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def _list(value: object) -> list[Any]:
    """Returns the value when it is a list, else an empty list."""
    return value if isinstance(value, list) else []


def _same_package(package: dict[str, Any], query: Query) -> bool:
    """Tells whether an `affected[].package` is the queried package."""
    if package.get("ecosystem") != query.ecosystem or not isinstance(package.get("name"), str):
        return False
    name = cast(str, package["name"])
    return (pep503(name) if query.ecosystem == "PyPI" else name) == query.name


def _sort_key(version: str) -> tuple[Any, ...]:
    """Sort key for a list of versions: parsable ones by version, then by text."""
    key = version_key(version)
    return (0, key, version) if key is not None else (1, (), version)


def _fixed(record: dict[str, Any], query: Query) -> list[str]:
    """Lists the `fixed` versions of the queried package's ECOSYSTEM/SEMVER ranges."""
    found: set[str] = set()
    for affected in _list(record.get("affected")):
        if not _same_package(_dict(_dict(affected).get("package")), query):
            continue
        for item in _list(_dict(affected).get("ranges")):
            if _dict(item).get("type") not in ("ECOSYSTEM", "SEMVER"):
                continue
            for event in _list(_dict(item).get("events")):
                fixed = _dict(event).get("fixed")
                if isinstance(fixed, str) and fixed:
                    found.add(fixed)
    return sorted(found, key=_sort_key)


def _upgrade_to(fixed: Sequence[str], version: str) -> str | None:
    """Returns the lowest fixed version above the installed one, or None.

    None when there is no such fix or a version cannot be compared: a guess
    is never made.
    """
    current = version_key(version)
    keys = [version_key(f) for f in fixed]
    if current is None or any(k is None for k in keys):
        return None
    above = [(k, f) for k, f in zip(keys, fixed, strict=True) if k is not None and k > current]
    return min(above)[1] if above else None


def _severity(record: dict[str, Any]) -> dict[str, Any]:
    """Finds the severity level, its source and every raw vector."""
    vectors: list[str] = []
    cvss3: list[str] = []
    for item in _list(record.get("severity")):
        score = _dict(item).get("score")
        if isinstance(score, str):
            vectors.append(score)
            if _dict(item).get("type") == "CVSS_V3":
                cvss3.append(score)
    word = _dict(record.get("database_specific")).get("severity")
    if isinstance(word, str) and word.strip().lower() in DATABASE_LEVELS:
        return {
            "level": DATABASE_LEVELS[word.strip().lower()],
            "source": "database",
            "vectors": vectors,
        }
    for vector in cvss3:
        score = cvss3_score(vector)
        if score is not None and _rating(score) != "unknown":
            return {"level": _rating(score), "source": "cvss_v3", "vectors": vectors}
    return {"level": "unknown", "source": None, "vectors": vectors}


def advisory(record: dict[str, Any], query: Query) -> dict[str, Any]:
    """Builds the advisory fields of one OSV record for one package version.

    Args:
        record: The OSV record (`GET /v1/vulns/{id}`).
        query: The package version it was found for.

    Returns:
        The advisory without `apps` (added by the caller).
    """
    record_id = str(record.get("id", ""))
    fixed = _fixed(record, query)
    cwe = [
        c
        for c in _list(_dict(record.get("database_specific")).get("cwe_ids"))
        if isinstance(c, str)
    ]
    summary = record.get("summary")
    return {
        "id": record_id,
        "aliases": sorted(a for a in _list(record.get("aliases")) if isinstance(a, str)),
        "summary": summary if isinstance(summary, str) else "",
        "package": query.name,
        "ecosystem": query.ecosystem,
        "version": query.version,
        "severity": _severity(record),
        "cwe": cwe,
        "fixed": fixed,
        "upgrade_to": _upgrade_to(fixed, query.version),
        "url": OSV_VULN_URL + urllib.parse.quote(record_id, safe=""),
    }


def _preference(item: dict[str, Any]) -> tuple[int, int, str]:
    """Sort key choosing which advisory of an alias group is listed."""
    return (
        0 if item["severity"]["level"] != "unknown" else 1,
        0 if item["id"].startswith("GHSA-") else 1,
        item["id"],
    )


def _merge_aliases(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Lists each alias group of one package version once (AC01)."""
    by_id = {item["id"]: item for item in items}
    parent = {key: key for key in by_id}

    def root(key: str) -> str:
        while parent[key] != key:
            key = parent[key]
        return key

    for item in items:
        for alias in item["aliases"]:
            if alias in by_id:
                parent[root(alias)] = root(item["id"])
    groups: dict[str, list[dict[str, Any]]] = {}
    for key in sorted(by_id):
        groups.setdefault(root(key), []).append(by_id[key])
    merged: list[dict[str, Any]] = []
    for group in groups.values():
        group.sort(key=_preference)
        kept = group[0]
        names = {a for g in group for a in [g["id"], *g["aliases"]]} - {kept["id"]}
        kept["aliases"] = sorted(names)
        merged.append(kept)
    return sorted(merged, key=lambda a: a["id"])


# ---------------------------------------------------------------- OSV calls


def _http_fetch(method: str, path: str, body: object | None) -> object:
    """Calls the OSV API; the only code in specone that opens a network connection.

    Args:
        method: `GET` or `POST`.
        path: The path below `OSV_API`, starting with `/`.
        body: The JSON body, or None.

    Returns:
        The decoded JSON answer.

    Raises:
        ValueError: For a path that would leave `OSV_API`.
        OsvError: When the API cannot be reached or answers badly.
    """
    if not path.startswith("/") or "://" in path or ".." in path:
        raise ValueError(f"not an OSV API path: {path}")
    import urllib.error  # lazy: only network runs need it (speed, Q1)
    import urllib.request

    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(  # noqa: S310 (fixed https URL under OSV_API)
        OSV_API + path,
        data=data,
        method=method,
        headers={"User-Agent": f"specone/{__version__}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as answer:  # noqa: S310
            status = getattr(answer, "status", 200)
            raw = answer.read(MAX_BODY + 1)
    except urllib.error.HTTPError as err:
        raise OsvError(f"HTTP {err.code}") from err
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise OsvError(str(getattr(err, "reason", err)) or type(err).__name__) from err
    if status != 200:
        raise OsvError(f"HTTP {status}")
    if len(raw) > MAX_BODY:
        raise OsvError("answer too large")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as err:
        raise OsvError("unexpected answer") from err


http_fetch: Fetch = _http_fetch


def _unexpected() -> OsvError:
    """The error for an answer of the wrong shape."""
    return OsvError("unexpected answer")


def _query_body(query: Query, token: str | None) -> dict[str, Any]:
    """Builds one batch query item."""
    item: dict[str, Any] = {
        "package": {"name": query.name, "ecosystem": query.ecosystem},
        "version": query.version,
    }
    if token is not None:
        item["page_token"] = token
    return item


def _batch(
    fetch: Fetch, pending: Sequence[tuple[Query, str | None]]
) -> Iterator[tuple[Query, list[str], str | None]]:
    """Sends one `querybatch` call and yields the IDs and next token per query."""
    answer = fetch("POST", "/querybatch", {"queries": [_query_body(q, t) for q, t in pending]})
    results = _dict(answer).get("results")
    if not isinstance(results, list) or len(results) != len(pending):
        raise _unexpected()
    for (query, _token), result in zip(pending, results, strict=True):
        if not isinstance(result, dict):
            raise _unexpected()
        vulns = result.get("vulns", [])
        token = result.get("next_page_token")
        if not isinstance(vulns, list) or (token is not None and not isinstance(token, str)):
            raise _unexpected()
        ids: list[str] = []
        for vuln in vulns:
            vuln_id = _dict(vuln).get("id")
            if not isinstance(vuln_id, str) or not vuln_id:
                raise _unexpected()
            ids.append(vuln_id)
        yield query, ids, token or None


def lookup(
    queries: Sequence[Query], fetch: Fetch | None = None
) -> dict[Query, list[dict[str, Any]]]:
    """Finds the advisories of every package version in OSV (AC01).

    Args:
        queries: The package versions.
        fetch: The transport; default `http_fetch`.

    Returns:
        Each query mapped to its advisories (withdrawn records dropped, alias
        pairs listed once), sorted by ID.

    Raises:
        OsvError: When OSV cannot be reached or answers badly.
    """
    send = fetch if fetch is not None else http_fetch
    ids: dict[Query, list[str]] = {q: [] for q in queries}
    ordered = sorted(ids)
    for start in range(0, len(ordered), BATCH_MAX):
        pending: list[tuple[Query, str | None]] = [
            (q, None) for q in ordered[start : start + BATCH_MAX]
        ]
        seen: dict[Query, set[str]] = {}
        pages = 0
        while pending:
            pages += 1
            following: list[tuple[Query, str | None]] = []
            for query, found, token in _batch(send, pending):
                ids[query].extend(i for i in found if i not in ids[query])
                if token is not None:
                    if pages >= MAX_PAGES or token in seen.setdefault(query, set()):
                        raise _unexpected()  # endless or repeated page token
                    seen[query].add(token)
                    following.append((query, token))
            pending = following
    unique = sorted({i for found in ids.values() for i in found})

    def get(vuln_id: str) -> dict[str, Any]:
        record = send("GET", "/vulns/" + urllib.parse.quote(vuln_id, safe=""), None)
        if not isinstance(record, dict):
            raise _unexpected()
        return cast(dict[str, Any], record)

    from concurrent.futures import ThreadPoolExecutor  # lazy (speed, Q1)

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        records = dict(zip(unique, pool.map(get, unique), strict=True))
    out: dict[Query, list[dict[str, Any]]] = {}
    for query in queries:
        items = [
            advisory({**records[i], "id": i}, query)
            for i in sorted(ids[query])
            if not records[i].get("withdrawn")
        ]
        out[query] = _merge_aliases(items)
    return out


# ---------------------------------------------------------------- report


def today_utc() -> str:
    """Returns today's UTC date as `YYYY-MM-DD`."""
    return datetime.now(UTC).strftime("%Y-%m-%d")


def check_waivers(
    raw: object, n_findings: int, advisory_ids: Mapping[str, str] | None
) -> list[FieldError]:
    """Checks the waivers of the report input (AC02).

    Args:
        raw: The `waivers` value.
        n_findings: The number of code findings (`F1` .. `F<n>`).
        advisory_ids: Advisory IDs and aliases mapped to the listed advisory
            ID, or None before the lookup (advisory IDs are not checked yet).

    Returns:
        One error per failing field; `index` is the waiver's position.
    """
    if not isinstance(raw, list):
        return [FieldError(None, "waivers", "must be a list")]
    errors: list[FieldError] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            errors.append(FieldError(index, "waiver", "must be an object"))
            continue
        errors += [
            FieldError(index, f"waiver.{key}", "unknown field")
            for key in item
            if key not in WAIVER_FIELDS
        ]
        for name in ("by", "reason"):
            value = item.get(name)
            if not isinstance(value, str) or not value.strip():
                errors.append(FieldError(index, f"waiver.{name}", "must be a non-empty string"))
        target = _waiver_target(item.get("id"), n_findings, advisory_ids)
        if isinstance(target, FieldError):
            errors.append(FieldError(index, target.field, target.message))
        elif target is not None:
            if target in seen:
                errors.append(FieldError(index, "waiver.id", f"{target} is waived twice"))
            seen.add(target)
    return errors


def _waiver_target(
    value: object, n_findings: int, advisory_ids: Mapping[str, str] | None
) -> str | FieldError | None:
    """Resolves a waiver ID to `F<n>` or a listed advisory ID.

    Returns:
        The target ID, an error, or None for an advisory ID not checked yet.
    """
    if not isinstance(value, str) or not value.strip():
        return FieldError(None, "waiver.id", "must be a finding ID such as F1 or an advisory ID")
    match = findings.FINDING_ID_RE.match(value)
    if match:
        if not 1 <= int(match.group(1)) <= n_findings:
            return FieldError(None, "waiver.id", f"{value}: there are {n_findings} code finding(s)")
        return value
    if advisory_ids is None:
        return None
    if value not in advisory_ids:
        return FieldError(None, "waiver.id", f"{value} is not an advisory found by this audit")
    return advisory_ids[value]


def _slug(advisory_id: str) -> str:
    """Turns an advisory ID into a finding slug (lower-case, at most 64)."""
    slug = re.sub(r"[^a-z0-9]+", "-", advisory_id.lower()).strip("-")[: findings.SLUG_MAX]
    return slug.strip("-") or "advisory"


def advisory_findings(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Maps one advisory to stored findings, one per app manifest (AC02).

    Args:
        item: An advisory with `apps`.

    Returns:
        The findings with lens `dependencies`.
    """
    fixed = ", ".join(item["fixed"]) or "no fixed version"
    upgrade = item["upgrade_to"]
    label = f"{item['package']} {item['version']}"
    out: list[dict[str, Any]] = []
    for use in item["apps"]:
        out.append(
            {
                "id": item["id"],
                "lens": "dependencies",
                "severity": FINDING_SEVERITY[item["severity"]["level"]],
                "slug": _slug(item["id"]),
                "file": use["source"],
                "line": use["line"],
                "ac": None,
                "summary": f"{label}: {item['summary'] or item['id']}",
                "evidence": f"OSV {item['id']} affects {label}; fixed in {fixed}",
                "verified": False,
                "cwe": item["cwe"][0] if item["cwe"] else None,
                "fix": f"upgrade {item['package']} to {upgrade}"
                if upgrade
                else "no fixed version published",
                "status": "open",
                "waiver": None,
                "advisory": item,
            }
        )
    return out


def report(
    code: Sequence[dict[str, Any]],
    advisories: Sequence[dict[str, Any]],
    waivers: Sequence[dict[str, Any]],
    advisory_ids: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Builds the SARIF 2.1.0 report (AC02).

    Args:
        code: The checked code findings, in input order (`F1` first).
        advisories: The advisories with `apps`, in output order.
        waivers: The checked waivers.
        advisory_ids: Advisory IDs and aliases mapped to the listed ID.

    Returns:
        The SARIF log, built with the CLI-FINDINGS mapping.
    """
    ids = dict(advisory_ids or {})
    date = today_utc()
    waived: dict[str, dict[str, str]] = {}
    for waiver in waivers:
        target = waiver["id"] if findings.FINDING_ID_RE.match(waiver["id"]) else ids[waiver["id"]]
        waived[target] = {
            "by": cast(str, _masked(waiver["by"])),
            "reason": cast(str, _masked(waiver["reason"])),
            "at": date,
        }
    stored: list[dict[str, Any]] = []
    for number, item in enumerate(code, start=1):
        stored.append({"id": f"F{number}", **item, "status": "open", "waiver": None})
    for item in advisories:
        stored += advisory_findings(item)
    for finding in stored:
        if finding["id"] in waived:
            finding["status"] = "waived"
            finding["waiver"] = waived[finding["id"]]
    return findings.sarif_log(stored, run_properties={"source": "specone audit"})


# ---------------------------------------------------------------- command


def register(subparsers: Subparsers) -> None:
    """Registers `specone audit`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(
        subparsers,
        "audit",
        "check dependency versions against OSV; with --sarif, write the security report",
        needs_config=False,
    )
    parser.add_argument(
        "--sarif", metavar="PATH", help="write the SARIF 2.1.0 security report here (needs --input)"
    )
    parser.add_argument(
        "--input",
        metavar="FILE",
        help=(
            'with --sarif: JSON {"findings": [...], "waivers": [{"id": "F1", "by": "...", '
            '"reason": "..."}]} (`-` reads stdin); findings use the `specone findings add` '
            "format with lens security"
        ),
    )
    parser.set_defaults(run=run)


def _osv_error(err: OsvError) -> SpeconeError:
    """The user-facing error for an OSV failure (AC01)."""
    return SpeconeError(
        f"cannot reach the OSV database at {OSV_HOST} ({err}); check the network and run again"
    )


def _sarif_target(project: Project, raw: str) -> tuple[Path, str]:
    """Checks the `--sarif` path: inside the root and not a secret name.

    Returns:
        The absolute path and its root-relative POSIX form.

    Raises:
        SpeconeError: When the path is refused.
    """
    path = Path(os.path.normpath(os.path.join(os.getcwd(), raw))).resolve()
    root = project.root.resolve()
    if not path.is_relative_to(root) or path == root:
        raise SpeconeError(f"--sarif {raw}: must be a file inside the project root {root}")
    if is_secret(path.name):
        raise SpeconeError(f"--sarif {raw}: the name matches the secret denylist")
    rel = path.relative_to(root).as_posix()
    if _specone_owned(project, root, path):
        raise UsageError(f"--sarif {rel}: refusing to overwrite a specone file; pick another path")
    return path, rel


def _specone_owned(project: Project, root: Path, path: Path) -> bool:
    """Tells whether specone owns `path` (CLI-HARDENING-AC01).

    True for a spec file, a path under the specs folder or `.git/`, or under
    `.specone/` outside `.specone/reports/`.

    Parts compare case-folded, for case-insensitive file systems.
    """
    parts = tuple(part.casefold() for part in path.relative_to(root).parts)
    if parts[0] == ".git":
        return True
    if parts[0] == ".specone":
        return parts[:2] != (".specone", "reports") or len(parts) == 2
    specs = project.specs_dir.resolve()
    if specs == root:
        return parts[-1] in SPEC_FILE_NAMES
    spec_parts = tuple(part.casefold() for part in specs.relative_to(root).parts)
    return parts[: len(spec_parts)] == spec_parts


def _read_report_input(source: str) -> tuple[list[object], object]:
    """Reads the `--input` file: `{"findings", "waivers"}` or a bare list.

    Raises:
        SpeconeError: For a secret file name, an unreadable file or bad JSON.
    """
    text = findings.read_input(source)
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as err:
        raise SpeconeError(f"audit input: not valid JSON: {err}") from err
    if isinstance(data, list):
        return list(data), []
    if isinstance(data, dict) and isinstance(data.get("findings"), list):
        return list(data["findings"]), data.get("waivers", [])
    raise SpeconeError("audit input: expected a list or an object with a `findings` list")


def packages(advisories: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Groups advisories by package version with one upgrade each (AC03).

    `upgrade_to` is the lowest listed fixed version that fixes every advisory
    of the package: the highest of their own `upgrade_to` values, compared by
    `version_key`; null when one advisory has none.

    Args:
        advisories: The advisories.

    Returns:
        One row per package version, sorted by name, ecosystem and version.
    """
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for item in advisories:
        key = (str(item["package"]), str(item["ecosystem"]), str(item["version"]))
        groups.setdefault(key, []).append(item)
    rows: list[dict[str, Any]] = []
    for (name, ecosystem, version), items in sorted(groups.items()):
        targets = [item.get("upgrade_to") for item in items]
        upgrade: str | None = None
        if all(isinstance(t, str) and version_key(t) is not None for t in targets):
            upgrade = max(cast(list[str], targets), key=_sort_key)
        rows.append(
            {
                "name": name,
                "ecosystem": ecosystem,
                "version": version,
                "advisories": sorted(str(item["id"]) for item in items),
                "upgrade_to": upgrade,
            }
        )
    return rows


def _payload(
    checked: int,
    advisories: list[dict[str, Any]],
    not_checkable: list[dict[str, Any]],
    detection: Detection | None,
    errors: Sequence[FieldError] = (),
    report_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Builds the `specone.audit/1` data."""
    return {
        "checked": checked,
        "advisories": advisories,
        "packages": packages(advisories),
        "not_checkable": not_checkable,
        "warnings": [w.to_dict() for w in detection.warnings] if detection else [],
        "errors": [e.to_dict() for e in errors],
        "report": report_info,
    }


def _error_result(errors: Sequence[FieldError]) -> Result:
    """The result for invalid report input: exit 1, nothing written."""
    lines = []
    for error in errors:
        kind = "waiver" if error.field.startswith("waiver") else "finding"
        where = "" if error.index is None else f" {error.index + 1}"
        field = error.field.removeprefix("waiver.")
        lines.append(f"{kind}{where}: {field}: {error.message}")
    lines.append("nothing was written")
    return Result(SCHEMA, _payload(0, [], [], None, errors), 1, "\n".join(lines))


def _indirect_checked(detection: Detection) -> bool:
    """Tells whether a Go `// indirect` module was queried (GO-AUDIT-AC01)."""
    return any(
        dep.ecosystem == "go"
        and dep.group == "indirect"
        and dep.resolved is not None
        and registry_version(dep.resolved)
        for app in detection.apps
        for dep in app.dependencies
    )


def _text(data: dict[str, Any], direct_only: bool) -> str:
    """Builds the text report; `direct_only` adds the direct-dependencies line."""
    lines = [
        f"{a['severity']['level']} {a['package']} {a['version']} {a['id']} "
        f"fixed: {', '.join(a['fixed']) or 'none'}"
        for a in data["advisories"]
    ]
    for dep in data["not_checkable"]:
        where = dep["source"] + (f":{dep['line']}" if dep["line"] else "")
        name = f"{dep['app']} {dep['name']} {dep['constraint']}"
        lines.append(f"not checkable: {name} ({where}): {dep['reason']}")
    lines += [
        f"upgrade {p['name']} {p['version']} to {p['upgrade_to']} (fixes {len(p['advisories'])})"
        for p in data["packages"]
        if p["upgrade_to"] and len(p["advisories"]) > 1
    ]
    lines.append(
        f"checked {data['checked']} dependency version(s), {len(data['advisories'])} advisory(ies)"
    )
    if direct_only:
        lines.append("checked direct dependencies only")
    if data["checked"]:
        lines.append(
            f"sent {data['checked']} package name(s) and version(s) to api.osv.dev "
            "(nothing else leaves this machine)"
        )
    lines += [f"warning: {w['code']}: {w['message']}" for w in data["warnings"]]
    info = data["report"]
    if info:
        lines.append(
            f"report: {info['path']} ({info['results']} result(s): {info['code_findings']} code "
            f"finding(s), {info['advisories']} advisory finding(s), {info['waived']} waived)"
        )
    return "\n".join(lines)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone audit`.

    Args:
        args: The parsed arguments (`sarif`, `input`).
        project: The project.

    Returns:
        The `specone.audit/1` result: exit 0 with or without advisories; exit 1
        for invalid report input (nothing written).

    Raises:
        UsageError: For `--sarif` without `--input` or the reverse.
        SpeconeError: When OSV cannot be reached, or for a refused path.
    """
    if (args.sarif is None) != (args.input is None):
        raise UsageError("--sarif and --input go together")
    code: list[dict[str, Any]] = []
    raw_waivers: object = []
    target: tuple[Path, str] | None = None
    if args.sarif is not None:
        target = _sarif_target(project, args.sarif)
        items, raw_waivers = _read_report_input(args.input)
        code, errors = findings.check_findings(items, lens="security", ac_ids=())
        if not errors:  # findings name real files and lines (owner plan C.3)
            errors = findings.check_locations(project.root, code)
        errors += check_waivers(raw_waivers, len(items), None)
        if errors:
            return _error_result(errors)
    refs = apps_from_config(project.config) if project.has_config else None
    detection = detect(project.root, refs)
    queries, not_checkable = collect(detection)
    try:
        found = lookup(list(queries))
    except OsvError as err:
        raise _osv_error(err) from err
    advisories: list[dict[str, Any]] = []
    for query, items_found in found.items():
        for item in items_found:
            advisories.append({**item, "apps": queries[query]})
    advisories.sort(key=lambda a: (LEVELS.index(a["severity"]["level"]), a["package"], a["id"]))
    report_info: dict[str, Any] | None = None
    if target is not None:
        ids: dict[str, str] = {}
        for item in advisories:
            ids[item["id"]] = item["id"]
            for alias in item["aliases"]:
                ids.setdefault(alias, item["id"])
        errors = check_waivers(raw_waivers, len(code), ids)
        if errors:
            return _error_result(errors)
        waivers = cast(list[dict[str, Any]], raw_waivers)
        log = report(code, advisories, waivers, ids)
        path, rel = target
        write_json_atomic(path, log)
        results = log["runs"][0]["results"]
        report_info = {
            "path": rel,
            "results": len(results),
            "code_findings": len(code),
            "advisories": len(results) - len(code),
            "waived": sum(1 for r in results if "suppressions" in r),
        }
    data = _payload(len(queries), advisories, not_checkable, detection, (), report_info)
    return Result(SCHEMA, data, 0, _text(data, not _indirect_checked(detection)))
