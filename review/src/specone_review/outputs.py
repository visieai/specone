"""Step outputs and the job summary (ACTION-IO-AC04, AC06).

Both go to the files GitHub names in `GITHUB_OUTPUT` and
`GITHUB_STEP_SUMMARY`; when a variable is unset (a local run) nothing is
written.
"""

from __future__ import annotations

import secrets
from collections.abc import Mapping


def write_outputs(env: Mapping[str, str], values: Mapping[str, str]) -> None:
    """Appends each output to `GITHUB_OUTPUT`; multi-line values use a delimiter."""
    path = env.get("GITHUB_OUTPUT")
    if not path:
        return
    lines: list[str] = []
    for name, value in values.items():
        if "\n" in value or "\r" in value:
            delimiter = f"ghadelimiter_{secrets.token_hex(16)}"
            lines += [f"{name}<<{delimiter}", value, delimiter]
        else:
            lines.append(f"{name}={value}")
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


def append_summary(env: Mapping[str, str], markdown: str) -> None:
    """Appends markdown to the job summary in `GITHUB_STEP_SUMMARY`."""
    path = env.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(markdown if markdown.endswith("\n") else markdown + "\n")
