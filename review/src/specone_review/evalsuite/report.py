"""The published report, `docs/research/eval-results.md` (EVAL-SUITE-AC05, AC06).

`render` is pure and deterministic. It prints numbers, fixed words, case
IDs and version strings that pass a strict pattern, never model or
PR-Agent text: a value that fails its pattern prints as "n/a".
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from specone_review.evalsuite.corpus import CASE_ID_RE, DEFECT_KINDS

WINS_HEADING: Final = "Where a baseline wins"
PRIMARY: Final = "specone-review"
NA: Final = "n/a"
VERSION_RE: Final = re.compile(r"^[0-9A-Za-z.+-]{1,40}$")
NAME_RE: Final = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._:/@+-]{0,99}$")
DATE_RE: Final = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SHA256_RE: Final = re.compile(r"^[0-9a-f]{64}$")
REASON_RE: Final = re.compile(r"^[0-9A-Za-z ,.;:()=/%+_-]{1,300}$")


def _safe(value: Any, pattern: re.Pattern[str]) -> str:
    return value if isinstance(value, str) and pattern.match(value) else NA


def _dict(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    return None


def _usd(value: Any) -> Decimal | None:
    if not isinstance(value, str | int | float) or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return None
    return amount if amount.is_finite() else None


def _count(value: Any) -> str:
    return str(value) if isinstance(value, int) and not isinstance(value, bool) else NA


def _ratio(value: Any) -> str:
    number = _number(value)
    return NA if number is None else f"{number:.2f}"


def _money(value: Any) -> str:
    amount = _usd(value)
    return NA if amount is None else f"{amount:.4f}"


def _systems(results: Mapping[str, Any]) -> list[str]:
    """Returns the system names to print: specone-review first, then the rest sorted."""
    names = [n for n in _dict(results.get("systems")) if isinstance(n, str)]
    safe = sorted(n for n in names if NAME_RE.match(n) and n != PRIMARY)
    return ([PRIMARY] if PRIMARY in names else []) + safe


def _metrics(summary: Mapping[str, Any], agreement: Any) -> dict[str, tuple[str, float | None]]:
    """Returns metric name to (printed value, comparable value where higher is better)."""
    recall = _dict(summary.get("recall"))
    rows: dict[str, tuple[str, float | None]] = {
        "precision": (_ratio(summary.get("precision")), _number(summary.get("precision")))
    }
    for kind in DEFECT_KINDS:
        rows[f"recall {kind}"] = (_ratio(recall.get(kind)), _number(recall.get(kind)))
    rows["verdict accuracy"] = (
        _ratio(summary.get("verdict_accuracy")),
        _number(summary.get("verdict_accuracy")),
    )
    rows["agreement"] = (_ratio(agreement), _number(agreement))
    rows["comments per PR"] = (
        _ratio(summary.get("comments_per_pr")),
        _number(summary.get("comments_per_pr")),
    )
    cost = _usd(summary.get("cost_per_pr_usd"))
    rows["cost per PR (USD)"] = (
        _money(summary.get("cost_per_pr_usd")),
        None if cost is None else -float(cost),
    )
    seconds = _number(summary.get("seconds_per_pr"))
    rows["seconds per PR"] = (_ratio(seconds), None if seconds is None else -seconds)
    return rows


NOT_COMPARED: Final = ("comments per PR",)


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return lines


def _metric_table(results: Mapping[str, Any], names: Sequence[str], key: str) -> list[str]:
    systems = _dict(results.get("systems"))
    columns = {
        name: _metrics(_dict(_dict(systems[name]).get(key)), _dict(systems[name]).get("agreement"))
        for name in names
    }
    metric_names = list(next(iter(columns.values())).keys()) if columns else []
    if key == "location":
        metric_names = [m for m in metric_names if m == "precision" or m.startswith("recall")]
    return _table(
        ["metric", *names], [[m, *(columns[n][m][0] for n in names)] for m in metric_names]
    )


def _wins(results: Mapping[str, Any], names: Sequence[str]) -> list[str]:
    systems = _dict(results.get("systems"))
    if PRIMARY not in names:
        return ["none"]
    ours_all = _dict(systems[PRIMARY])
    mine = _metrics(_dict(ours_all.get("summary")), ours_all.get("agreement"))
    lines: list[str] = []
    for name in names:
        if name == PRIMARY:
            continue
        other = _dict(systems[name])
        runs = other.get("runs")
        if not isinstance(runs, list) or not any(_dict(_dict(r).get("outcomes")) for r in runs):
            continue  # a baseline that never ran (the spend cap) wins nothing
        summary = _dict(other.get("summary"))
        posted = sum(v for v in _dict(summary.get("comments")).values() if isinstance(v, int))
        theirs = _metrics(summary, other.get("agreement"))
        for metric, (shown, value) in theirs.items():
            ours = mine[metric][1]
            if metric in NOT_COMPARED or value is None or ours is None or value <= ours:
                continue
            if metric == "precision" and not posted:
                continue  # posting nothing is not more precise
            lines.append(f"- {metric}: {name} {shown}, {PRIMARY} {mine[metric][0]}")
    return lines or ["none"]


def _stability(results: Mapping[str, Any]) -> list[str]:
    stable = _dict(_dict(_dict(results.get("systems")).get(PRIMARY)).get("stability"))
    total = _number(stable.get("re_raised"))
    lines = [f"Total re-raised findings: {NA if total is None else int(total)}", ""]
    rows = []
    cases = stable.get("cases")
    for item in cases if isinstance(cases, list) else []:
        entry = _dict(item)
        lost = entry.get("moved_lost")

        def count(key: str, entry: Mapping[str, Any] = entry) -> str:
            value = _number(entry.get(key))
            return NA if value is None else str(int(value))

        waiver = (
            "no waiver tested"
            if entry.get("waived") is None
            else ("posted again" if entry.get("waived_posted") is True else "settled")
        )
        rows.append(
            [
                _safe(entry.get("case_id"), CASE_ID_RE),
                count("second_llm_calls"),
                count("second_new_comments"),
                count("unrelated_new_comments"),
                str(len(lost)) if isinstance(lost, list) else NA,
                waiver,
                count("re_raised"),
            ]
        )
    header = [
        "case",
        "LLM calls, same head",
        "new comments, same head",
        "new comments, unrelated push",
        "lost after move",
        "waiver",
        "re-raised",
    ]
    return lines + _table(header, rows)


def render(results: Mapping[str, Any]) -> str:
    """Returns the report for `results` (the `results.json` values)."""
    names = _systems(results)
    versions = _dict(results.get("versions"))
    corpus = _dict(results.get("corpus"))
    gate = _dict(results.get("gate"))
    size = corpus.get("size")
    lines = ["# specone-review evaluation results", ""]
    if results.get("complete") is not True:
        lines += ["**This run is incomplete:** the spend cap stopped it before every review.", ""]
    lines += [
        "## Run",
        "",
        *_table(
            ["item", "value"],
            [
                ["date", _safe(results.get("date"), DATE_RE)],
                ["provider", _safe(results.get("provider"), NAME_RE)],
                ["model", _safe(results.get("model"), NAME_RE)],
                ["corpus size", _count(size)],
                ["corpus SHA-256", _safe(corpus.get("sha256"), SHA256_RE)],
                ["runs per system (K)", _count(results.get("k"))],
                *(
                    [f"version {name}", _safe(versions[name], VERSION_RE)]
                    for name in sorted(n for n in versions if NAME_RE.match(str(n)))
                ),
            ],
        ),
        "",
        "## Quality (median of K runs, matched against the labels)",
        "",
        *_metric_table(results, names, "summary"),
        "",
        "## Location only (same file, overlapping lines; AC and lens ignored)",
        "",
        *_metric_table(results, names, "location"),
        "",
        f"## Stability with reuse on ({PRIMARY})",
        "",
        *_stability(results),
        "",
        "## Gate",
        "",
        f"Result: {'passed' if gate.get('passed') is True else 'failed'}",
        "",
    ]
    reasons = gate.get("reasons")
    for reason in reasons if isinstance(reasons, list) else []:
        lines.append(f"- {_safe(reason, REASON_RE)}")
    lines += ["", f"## {WINS_HEADING}", "", *_wins(results, names), ""]
    return "\n".join(lines)
