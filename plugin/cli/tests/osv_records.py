"""Made-up OSV records and a fake OSV transport for the CLI-AUDIT tests.

Every record here is invented: the IDs are shaped like real ones but point
to nothing, and no record holds a real secret (D0019). Nothing in this file
touches the network.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Mapping, Sequence
from typing import Any

LODASH_ID = "GHSA-aaaa-bbbb-cccc"
LODASH_CVE = "CVE-2099-0001"
REQUESTS_PYSEC = "PYSEC-2099-1"
REQUESTS_GHSA = "GHSA-dddd-eeee-ffff"
WITHDRAWN_ID = "GHSA-wwww-wwww-wwww"
UNRATED_ID = "PYSEC-2099-2"
MODERATE_ID = "GHSA-mmmm-mmmm-mmmm"

CVSS_CRITICAL = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"  # 9.8


def _affected(
    ecosystem: str, name: str, fixed: Sequence[str], kind: str = "ECOSYSTEM"
) -> dict[str, Any]:
    """Builds one `affected` entry with an `introduced: 0` range.

    Args:
        ecosystem: The OSV ecosystem.
        name: The package name.
        fixed: The `fixed` events.
        kind: The range type.

    Returns:
        The entry.
    """
    events: list[dict[str, str]] = [{"introduced": "0"}]
    events += [{"fixed": f} for f in fixed]
    return {
        "package": {"ecosystem": ecosystem, "name": name},
        "ranges": [{"type": kind, "events": events}],
    }


RECORDS: dict[str, dict[str, Any]] = {
    LODASH_ID: {
        "id": LODASH_ID,
        "summary": "Prototype pollution in lodash",
        "aliases": [LODASH_CVE],
        "database_specific": {"severity": "HIGH", "cwe_ids": ["CWE-1321"]},
        "severity": [{"type": "CVSS_V3", "score": CVSS_CRITICAL}],
        "affected": [
            {
                "package": {"ecosystem": "npm", "name": "lodash"},
                "ranges": [
                    {
                        "type": "SEMVER",
                        "events": [{"introduced": "0"}, {"fixed": "4.17.21"}],
                    },
                    {
                        "type": "GIT",
                        "repo": "https://example.invalid/lodash",
                        "events": [{"introduced": "0"}, {"fixed": "abc123"}],
                    },
                ],
            },
            _affected("npm", "lodash-es", ["4.17.30"]),
        ],
    },
    REQUESTS_PYSEC: {
        "id": REQUESTS_PYSEC,
        "summary": "requests leaks a header",
        "aliases": [REQUESTS_GHSA],
        "affected": [_affected("PyPI", "requests", ["2.20.0"])],
    },
    REQUESTS_GHSA: {
        "id": REQUESTS_GHSA,
        "summary": "requests leaks a header",
        "aliases": [REQUESTS_PYSEC],
        "severity": [{"type": "CVSS_V3", "score": CVSS_CRITICAL}],
        "affected": [_affected("PyPI", "Requests", ["2.20.0", "3.0.0a1"])],
    },
    WITHDRAWN_ID: {
        "id": WITHDRAWN_ID,
        "withdrawn": "2099-01-01T00:00:00Z",
        "summary": "Withdrawn",
        "affected": [_affected("PyPI", "requests", ["2.30.0"])],
    },
    UNRATED_ID: {
        "id": UNRATED_ID,
        "affected": [_affected("PyPI", "requests", ["2.0.0", "2.25.1"])],
    },
    MODERATE_ID: {
        "id": MODERATE_ID,
        "summary": "Moderate issue",
        "database_specific": {"severity": "MODERATE"},
        "affected": [_affected("npm", "lodash", ["5.0.0"])],
    },
}

# Which IDs the batch query answers for each (ecosystem, name, version).
DEFAULT_HITS: dict[tuple[str, str, str], list[str]] = {
    ("npm", "lodash", "4.17.20"): [LODASH_ID, MODERATE_ID],
    ("PyPI", "requests", "2.19.0"): [REQUESTS_PYSEC, REQUESTS_GHSA, WITHDRAWN_ID, UNRATED_ID],
}


class FakeOsv:
    """A fake `fetch` for `specone.audit.lookup`; records every call.

    Attributes:
        hits: IDs per `(ecosystem, name, version)`.
        records: Full records by ID.
        calls: `(method, path, body)` of every call, in order.
        page_size: When set, a query answers at most this many IDs per page.
    """

    def __init__(
        self,
        hits: Mapping[tuple[str, str, str], list[str]] | None = None,
        records: Mapping[str, dict[str, Any]] | None = None,
        page_size: int | None = None,
        answer: Callable[[str, str, object], object] | None = None,
    ) -> None:
        """Creates the fake.

        Args:
            hits: IDs per query key (default `DEFAULT_HITS`).
            records: Records by ID (default `RECORDS`).
            page_size: Page size for `next_page_token`, or None.
            answer: Replaces the whole answer when given.
        """
        self.hits = dict(DEFAULT_HITS if hits is None else hits)
        self.records = copy.deepcopy(dict(RECORDS if records is None else records))
        self.page_size = page_size
        self.answer = answer
        self.calls: list[tuple[str, str, object]] = []

    def __call__(self, method: str, path: str, body: object | None) -> object:
        """Answers one call like the OSV API."""
        self.calls.append((method, path, copy.deepcopy(body)))
        if self.answer is not None:
            return self.answer(method, path, body)
        if method == "POST" and path == "/querybatch":
            assert isinstance(body, dict)
            results = []
            for query in body["queries"]:
                package = query["package"]
                key = (package["ecosystem"], package["name"], query["version"])
                ids = self.hits.get(key, [])
                start = int(query.get("page_token", "0"))
                end = len(ids) if self.page_size is None else start + self.page_size
                result: dict[str, Any] = {
                    "vulns": [{"id": i, "modified": "2099-01-01T00:00:00Z"} for i in ids[start:end]]
                }
                if end < len(ids):
                    result["next_page_token"] = str(end)
                results.append(result)
            return {"results": results}
        if method == "GET" and path.startswith("/vulns/"):
            return copy.deepcopy(self.records[path.removeprefix("/vulns/")])
        raise AssertionError(f"unexpected call {method} {path}")

    def batch_calls(self) -> list[object]:
        """Returns the bodies of the batch calls."""
        return [body for method, path, body in self.calls if path == "/querybatch"]

    def vuln_calls(self) -> list[str]:
        """Returns the paths of the record calls."""
        return [path for method, path, _body in self.calls if path.startswith("/vulns/")]
