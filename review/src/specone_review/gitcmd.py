"""`git` as a subprocess: fetch, merge base, diff and reading objects.

Only reads history and objects; never checks out, so no hooks or
attribute filters run (FORK-SECURITY-AC05).
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from pathlib import Path

from specone_review.errors import ReviewError
from specone_review.specone_cli import (
    BytesRunner,
    Runner,
    subprocess_bytes_runner,
    subprocess_runner,
)

TIMEOUT_S = 300.0
BLOB_BATCH_BYTES = 64 * 1024 * 1024
"""Most blob bytes one `git cat-file --batch` call is asked for (REVIEW-HARDEN-AC07)."""
_SHA = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


class Git:
    """A git repository on disk."""

    def __init__(
        self,
        repo: Path,
        runner: Runner = subprocess_runner,
        bytes_runner: BytesRunner = subprocess_bytes_runner,
    ) -> None:
        """Creates the wrapper.

        Args:
            repo: The repository's work tree.
            runner: Runs git; tests use `tests/support/fake_git.py`.
            bytes_runner: Runs git with bytes in and out (`cat-file --batch`).
        """
        self.repo = repo
        self._runner = runner
        self._bytes_runner = bytes_runner

    def _git(self, *args: str) -> str:
        # Paths are printed unquoted (bytes as UTF-8), whatever the user config.
        argv = ["git", "-c", "core.quotePath=false", *args]
        done = self._runner(argv, cwd=self.repo, timeout=TIMEOUT_S)
        if done.returncode != 0:
            raise ReviewError(f"git {args[0]} failed: {done.stderr.strip()}")
        return done.stdout

    def fetch(self, *refs: str) -> None:
        """Fetches commits from `origin`; each ref must be a commit SHA.

        Raises:
            ReviewError: A ref is not a SHA (it could be a git option, AC05).
        """
        for ref in refs:
            if not _SHA.fullmatch(ref):
                raise ReviewError("git fetch: a ref is not a commit SHA")
        self._git("fetch", "--no-tags", "--quiet", "origin", *refs)

    def merge_base(self, a: str, b: str) -> str:
        """Returns the merge base of two commits."""
        return self._git("merge-base", a, b).strip()

    def is_ancestor(self, a: str, b: str) -> bool:
        """Whether `a` is `b` or an ancestor of it (`git merge-base --is-ancestor`).

        Raises:
            ReviewError: git failed for another reason (exit code not 0 or 1),
                for example because `a` is not a known commit.
        """
        argv = ["git", "-c", "core.quotePath=false", "merge-base", "--is-ancestor", a, b]
        done = self._runner(argv, cwd=self.repo, timeout=TIMEOUT_S)
        if done.returncode not in (0, 1):
            raise ReviewError(f"git merge-base failed: {done.stderr.strip()}")
        return done.returncode == 0

    def diff(self, a: str, b: str) -> str:
        """Returns the unified diff from `a` to `b`, without external tools.

        `--text` keeps the pull request's own `.gitattributes` (`-diff`,
        `binary`) from removing a file's hunks (SECRET-LIST-AC07); bytes that
        are not UTF-8 are replaced; `parse_diff` treats a file with a NUL
        in its first 8000 bytes as binary, as git does, and leaves out only
        the hunks that hold a later NUL, with a note.

        Raises:
            ReviewError: git failed.
        """
        argv = ["git", "-c", "core.quotePath=false", "diff", "--no-color", "--no-ext-diff"]
        argv += ["--no-textconv", "--text", "--src-prefix=a/", "--dst-prefix=b/", "-U3", "-M"]
        code, out = self._bytes_runner([*argv, a, b], cwd=self.repo, timeout=TIMEOUT_S, stdin=b"")
        if code != 0:
            raise ReviewError("git diff failed")
        return out.decode("utf-8", errors="replace")

    def tree(self, sha: str) -> Iterator[tuple[str, str, str]]:
        """Yields (mode, object SHA, path) for every entry of a commit's tree."""
        for record in self._git("ls-tree", "-r", "-z", sha).split("\0"):
            if record:
                meta, path = record.split("\t", 1)
                mode, _kind, object_sha = meta.split()
                yield mode, object_sha, path

    def blobs(self, shas: Sequence[str]) -> Iterator[bytes]:
        """Yields the content of each blob, in order (`git cat-file --batch`).

        Sizes come first from `--batch-check`; then each `--batch` call asks
        for blobs whose sizes sum to at most `BLOB_BATCH_BYTES` (a blob
        larger alone gets its own call), so a big tree is never held in
        memory at once (REVIEW-HARDEN-AC07).

        Raises:
            ReviewError: git failed, or a reply is not `<sha> blob <size>`
                (a missing object, for one): the error names the object.
        """
        if not shas:
            return
        sizes = [size for size, _data in self._cat(shas, check=True)]
        batch: list[str] = []
        total = 0
        for sha, size in zip(shas, sizes, strict=True):
            if batch and total + size > BLOB_BATCH_BYTES:
                yield from (data for _size, data in self._cat(batch, check=False))
                batch, total = [], 0
            batch.append(sha)
            total += size
        if batch:
            yield from (data for _size, data in self._cat(batch, check=False))

    def _cat(self, shas: Sequence[str], *, check: bool) -> Iterator[tuple[int, bytes]]:
        """Runs `git cat-file --batch-check` (sizes) or `--batch` (contents) for `shas`."""
        mode = "--batch-check" if check else "--batch"
        code, out = self._bytes_runner(
            ["git", "cat-file", mode],
            cwd=self.repo,
            timeout=TIMEOUT_S,
            stdin=("\n".join(shas) + "\n").encode(),
        )
        if code != 0:
            raise ReviewError("git cat-file failed")
        at = 0
        for sha in shas:
            end = out.find(b"\n", at)
            header = out[at:end].split() if end >= 0 else []
            if (
                len(header) != 3
                or header[0] != sha.encode()
                or header[1] != b"blob"
                or not header[2].isdigit()
            ):
                raise ReviewError(f"git cat-file: object {sha} is not a readable blob")
            size = int(header[2])
            if check:
                yield size, b""
                at = end + 1
                continue
            data = out[end + 1 : end + 1 + size]
            if len(data) != size:
                raise ReviewError(f"git cat-file: object {sha} was cut short")
            yield size, data
            at = end + 1 + size + 1
