"""Path globs with specone's rules (specone CLI-TRACE, CLI-MAP).

`*`, `?` and `[...]` match within one path segment (`fnmatch` rules, case
sensitive); a `**` segment matches any number of folders, and a trailing
`**` matches at least one more segment.
"""

from __future__ import annotations

import fnmatch
from functools import cache


def match(pattern: str, path: str) -> bool:
    """Tells whether a POSIX path relative to the root matches a glob.

    Args:
        pattern: The glob, such as `src/**/*.py`.
        path: The path, such as `src/a/b.py`.

    Returns:
        True when the whole path matches.
    """
    globs = tuple(pattern.split("/"))
    parts = tuple(path.split("/"))

    @cache
    def at(i: int, j: int) -> bool:
        if i == len(globs):
            return j == len(parts)
        if globs[i] == "**":
            if i == len(globs) - 1:
                return j < len(parts)
            return any(at(i + 1, k) for k in range(j, len(parts) + 1))
        return j < len(parts) and fnmatch.fnmatchcase(parts[j], globs[i]) and at(i + 1, j + 1)

    return at(0, 0)
