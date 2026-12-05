"""`FakeGit`: an in-memory `Git` built from commits given as path-to-bytes maps.

It overrides the `Git` methods that read history (`fetch`, `merge_base`,
`is_ancestor`, `diff`, `tree`, `blobs`). Any other git command reaches a
runner that fails the test and names the argv, so an unexpected git call is
visible instead of touching a real repository.
"""

from __future__ import annotations

import difflib
import hashlib
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from specone_review.gitcmd import Git
from specone_review.specone_cli import Completed


def _refuse(argv: Sequence[str], *, cwd: Path, timeout: float) -> Completed:
    raise AssertionError(f"FakeGit: unexpected git command {list(argv)!r}")


def blob_sha(content: bytes) -> str:
    """Returns the git blob ID of `content`."""
    header = f"blob {len(content)}\0".encode()
    return hashlib.sha1(header + content, usedforsecurity=False).hexdigest()


class FakeGit(Git):
    """A `Git` whose commits live in memory.

    Attributes:
        fetched: Every ref passed to `fetch`.
    """

    def __init__(self, commits: Mapping[str, Mapping[str, bytes]], merge_base: str) -> None:
        """Creates the fake.

        Args:
            commits: Commit SHA to its files (POSIX path to content).
            merge_base: The SHA `merge_base` returns.
        """
        super().__init__(Path("/nonexistent-fake-repo"), runner=_refuse)
        self._commits = {sha: dict(files) for sha, files in commits.items()}
        self._merge_base = merge_base
        self._blobs = {
            blob_sha(data): data for files in self._commits.values() for data in files.values()
        }
        self.fetched: list[str] = []

    def fetch(self, *refs: str) -> None:
        """Records the refs; there is nothing to fetch."""
        self.fetched.extend(refs)

    def merge_base(self, a: str, b: str) -> str:
        """Returns the configured merge base."""
        return self._merge_base

    def is_ancestor(self, a: str, b: str) -> bool:
        """Returns True when `a` is the merge base or equal to `b`."""
        return a in (self._merge_base, b)

    def diff(self, a: str, b: str) -> str:
        """Returns a git-style unified diff between two commits."""
        old, new = self._commits[a], self._commits[b]
        parts: list[str] = []
        for path in sorted(set(old) | set(new)):
            if old.get(path) == new.get(path):
                continue
            before = old[path].decode().splitlines(keepends=True) if path in old else []
            after = new[path].decode().splitlines(keepends=True) if path in new else []
            parts.append(f"diff --git a/{path} b/{path}\n")
            if path not in old:
                parts.append("new file mode 100644\n")
            elif path not in new:
                parts.append("deleted file mode 100644\n")
            from_name = f"a/{path}" if path in old else "/dev/null"
            to_name = f"b/{path}" if path in new else "/dev/null"
            parts.extend(difflib.unified_diff(before, after, from_name, to_name, n=3))
        return "".join(parts)

    def tree(self, sha: str) -> Iterator[tuple[str, str, str]]:
        """Yields (mode, blob SHA, path) for each file of the commit."""
        for path, data in sorted(self._commits[sha].items()):
            yield "100644", blob_sha(data), path

    def blobs(self, shas: Sequence[str]) -> Iterator[bytes]:
        """Yields the content of each blob, in order."""
        for sha in shas:
            yield self._blobs[sha]
