"""Line-based readers for workflow and action YAML (no YAML library: no new dependency).

They read the plain block style this repository writes: two-space indents,
`key: value` pairs, `- ` list items, full-line `#` comments. They are not
a YAML parser; a file in another style reads as missing keys, so a test
fails instead of passing by accident.
"""

from __future__ import annotations

import re

USES_RE = re.compile(r"^\s*-?\s*uses:\s*(\S+)", re.MULTILINE)
PINNED_RE = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
BLOCK_SCALARS = ("|", ">", "|-", ">-", "|+", ">+")


def top_section(text: str, key: str) -> str:
    """Returns the body of a top-level YAML key (lines up to the next one)."""
    match = re.search(rf"^{key}:\s*\n((?:[ \t#].*\n|\n)*)", text, re.MULTILINE)
    return match.group(1) if match else ""


def run_blocks(text: str) -> list[str]:
    """Returns the script text of every `run:` key in a workflow or action."""
    blocks: list[str] = []
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"^(\s*)(?:-\s*)?run:\s*(.*)$", line)
        if not match:
            continue
        indent, rest = len(match.group(1)), match.group(2).strip()
        if rest not in BLOCK_SCALARS:
            blocks.append(rest)
            continue
        body: list[str] = []
        for following in lines[index + 1 :]:
            if following.strip() and len(following) - len(following.lstrip()) <= indent:
                break
            body.append(following.strip())
        blocks.append("\n".join(body))
    return blocks


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _is_comment(line: str) -> bool:
    return line.lstrip().startswith("#")


def _content(lines: list[str]) -> list[str]:
    """Returns the lines that hold YAML content (no blank or comment lines)."""
    return [line for line in lines if line.strip() and not _is_comment(line)]


def strip_comment(value: str) -> str:
    """Returns a scalar without a trailing ` # comment` and surrounding quotes."""
    value = re.sub(r"\s+#.*$", "", value).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    return value


def child(text: str, key: str) -> tuple[str, str] | None:
    """Finds `key` among the shallowest keys of `text`.

    Args:
        text: A block of YAML lines (any common indent).
        key: The key to find.

    Returns:
        (inline value, body text of the deeper lines that follow it), or
        None when the key is not a direct child.
    """
    lines = text.splitlines()
    content = _content(lines)
    if not content:
        return None
    depth = min(_indent(line) for line in content)
    for index, line in enumerate(lines):
        if _is_comment(line) or _indent(line) != depth:
            continue
        match = re.match(rf"^ *(?:- )?{re.escape(key)}:(?:\s+(.*))?$", line)
        if not match:
            continue
        body: list[str] = []
        for following in lines[index + 1 :]:
            if following.strip() and not _is_comment(following) and _indent(following) <= depth:
                break
            body.append(following)
        return (match.group(1) or "").strip(), "\n".join(body)
    return None


def scalar(text: str, key: str) -> str | None:
    """Returns the value of a direct child key, joining a block scalar's lines."""
    found = child(text, key)
    if found is None:
        return None
    inline, body = found
    if inline in BLOCK_SCALARS:
        return " ".join(line.strip() for line in _content(body.splitlines()))
    return strip_comment(inline)


def mapping(text: str) -> dict[str, str]:
    """Returns the shallowest `key: value` pairs of a block; comments are left out."""
    content = _content(text.splitlines())
    if not content:
        return {}
    depth = min(_indent(line) for line in content)
    pairs: dict[str, str] = {}
    for line in content:
        match = re.match(r"^ *([\w.-]+):\s*(.*)$", line)
        if match and _indent(line) == depth:
            pairs[match.group(1)] = strip_comment(match.group(2))
    return pairs


def jobs(text: str) -> dict[str, str]:
    """Returns each job of a workflow: job name to the job's body text."""
    found = child(text, "jobs")
    if found is None:
        return {}
    body = found[1]
    content = _content(body.splitlines())
    if not content:
        return {}
    depth = min(_indent(line) for line in content)
    names = [
        match.group(1)
        for line in content
        if _indent(line) == depth and (match := re.match(r"^ *([\w-]+):\s*$", line))
    ]
    out: dict[str, str] = {}
    for name in names:
        job = child(body, name)
        if job is not None:
            out[name] = job[1]
    return out


def job_permissions(job: str) -> dict[str, str] | None:
    """Returns a job's `permissions:` entries (commented lines left out); None when absent."""
    found = child(job, "permissions")
    if found is None:
        return None
    inline, body = found
    if inline:
        return {"": strip_comment(inline)}
    return mapping(body)


def top_permissions(text: str) -> dict[str, str] | None:
    """Returns the workflow's top-level `permissions:` entries; None when absent."""
    return job_permissions(text)


def job_if(job: str) -> str:
    """Returns a job's `if:` expression with `${{ }}` removed and spaces collapsed."""
    value = scalar(job, "if") or ""
    value = value.strip()
    if value.startswith("${{") and value.endswith("}}"):
        value = value[3:-2]
    return " ".join(value.split())


def steps(job: str) -> list[str]:
    """Returns the body text of each step of a job or of `runs:`, in order."""
    found = child(job, "steps")
    if found is None:
        return []
    items: list[list[str]] = []
    depth: int | None = None
    for line in found[1].splitlines():
        if not line.strip():
            continue
        stripped = line.lstrip(" ")
        if stripped.startswith("- ") and (depth is None or _indent(line) == depth):
            depth = _indent(line)
            items.append([" " * (depth + 2) + stripped[2:]])
        elif items:
            items[-1].append(line)
    return ["\n".join(item) for item in items]


def step_with(step: str) -> dict[str, str]:
    """Returns a step's `with:` entries."""
    found = child(step, "with")
    return mapping(found[1]) if found is not None else {}


def comment_text(text: str) -> str:
    """Returns the text of every full-line comment, joined, with spaces collapsed."""
    parts = [line.strip()[1:] for line in text.splitlines() if _is_comment(line)]
    return " ".join(" ".join(parts).split())


def key_path(text: str, line_index: int) -> list[str]:
    """Returns the keys that enclose a line, outermost first, the line's own key last."""
    lines = text.splitlines()
    path: list[str] = []
    depth = _indent(lines[line_index]) + 1
    for line in reversed(lines[: line_index + 1]):
        if not line.strip() or _is_comment(line):
            continue
        if _indent(line) < depth:
            match = re.match(r"^ *(?:- )?([\w.-]+):", line)
            if match:
                path.append(match.group(1))
            depth = _indent(line)
            if depth == 0:
                break
    return list(reversed(path))
