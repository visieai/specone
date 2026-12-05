"""Fork pull requests: the analyze artifact and its publish-side checks.

FORK-SECURITY-AC02 (analyze side) and FORK-PUBLISH (publish side).

A fork pull request is reviewed in two jobs (decision 0003). The analyze
job (`mode: analyze`) has no secrets and a read-only token; it writes the
capped review data as one canonical JSON file under `$RUNNER_TEMP`, and the
action's last step uploads it. The publish job (FORK-PUBLISH) uses it only
as a hint: it rebuilds the map itself and compares (review/ARCHITECTURE.md,
Fork artifact).

The artifact holds only data: the kept hunks, the head text of the touched
specs and test files, specone's head JSON output, the limits used and what
was left out. Never an input value other than the limits, an environment
variable, the API key or the token; the builder never receives `Inputs`.

The publish job (`mode: publish`, FORK-PUBLISH) treats the artifact as
hostile bytes: `fetch_artifact` bounds the download, `parse_artifact`
checks the zip, the JSON and every field, `check_run` and `find_pull` tie it
to the triggering run and an open pull request found through the API, and
`check_limits`, `check_diff` and `check_trace` compare it with the data the
publish job rebuilt itself. Every failure is an `ArtifactRejected` naming
the check and the artifact field; values from the artifact reach error text
only through `quote`.
"""

from __future__ import annotations

import dataclasses
import io
import json
import os
import zipfile
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, NoReturn, TypeGuard

from specone_review import __version__, limits
from specone_review.diff import FileDiff, file_from_json, file_to_json
from specone_review.errors import ReviewError
from specone_review.event import Event
from specone_review.github import GitHubClient
from specone_review.inputs import Inputs
from specone_review.limits import Capped
from specone_review.mapping import ReviewMap, links

ARTIFACT_SCHEMA = "specone-review.artifact/1"
ARTIFACT_NAME = "specone-review"
"""The upload name in `action.yml`."""
ARTIFACT_DIR = "specone-review-artifact"
"""The folder under `RUNNER_TEMP`."""
ARTIFACT_FILE = "artifact.json"
ARTIFACT_MEMBER = ARTIFACT_FILE
"""The one member of the uploaded zip."""
ARTIFACT_MAX_BYTES = 10 * 1024 * 1024
"""The largest artifact file; read at call time (tests patch it)."""
TOO_LARGE = "analyze artifact over 10 MiB: specone output too large"


@dataclass(frozen=True)
class Artifact:
    """The analyze job's data for the publish job (a hint only, FORK-PUBLISH-AC02).

    Attributes:
        pr_number: The pull request number.
        head_sha: The head commit.
        pull_base_sha: The event's base commit.
        merge_base: The merge base the diff starts from.
        head_repo: The head repository, `owner/name`.
        diff: The files with kept hunks, each with only its kept hunks, in diff order.
        files: Path to head text of each kept spec's `spec.md` and of each
            kept-hunk path the head trace lists as a test.
        specone: The head `validate`, `trace` and `map` payloads (`map` None
            without `specone map`); None when the repository has no specs.
        limits: `max_files`, `max_diff_lines` and `max_bytes` as used by `limits.cap`.
        omitted: `acs` and `files` the size caps left out, and `texts` not
            copied into `files` (not UTF-8, or dropped to fit); each sorted.
        tool_version: The specone-review version.
    """

    pr_number: int
    head_sha: str
    pull_base_sha: str
    merge_base: str
    head_repo: str
    diff: tuple[FileDiff, ...]
    files: dict[str, str]
    specone: dict[str, Any] | None
    limits: dict[str, int]
    omitted: dict[str, tuple[str, ...]]
    tool_version: str

    def to_json(self) -> str:
        """Returns the canonical JSON text: sorted keys, ASCII, no spaces, with `schema`."""
        data = {
            "schema": ARTIFACT_SCHEMA,
            "pr_number": self.pr_number,
            "head_sha": self.head_sha,
            "pull_base_sha": self.pull_base_sha,
            "merge_base": self.merge_base,
            "head_repo": self.head_repo,
            "diff": [file_to_json(d) for d in self.diff],
            "files": dict(self.files),
            "specone": self.specone,
            "limits": dict(self.limits),
            "omitted": {key: sorted(values) for key, values in self.omitted.items()},
            "tool_version": self.tool_version,
        }
        return json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def artifact_dir(env: Mapping[str, str]) -> Path:
    """Returns `$RUNNER_TEMP/specone-review-artifact`, outside the workspace that holds fork files.

    Raises:
        ReviewError: `RUNNER_TEMP` is missing, empty or not an absolute path.
    """
    temp = env.get("RUNNER_TEMP", "")
    if not temp or not os.path.isabs(temp):
        raise ReviewError(
            "RUNNER_TEMP must be an absolute path: mode analyze writes its artifact there"
        )
    return Path(temp) / ARTIFACT_DIR


def bare_artifact(event: Event, merge_base: str, limits_used: Mapping[str, int]) -> Artifact:
    """Returns the artifact of a repository without specs: no diff, files or specone output."""
    return Artifact(
        pr_number=_pr_number(event),
        head_sha=event.head_sha,
        pull_base_sha=event.base_sha or "",
        merge_base=merge_base,
        head_repo=event.head_repo,
        diff=(),
        files={},
        specone=None,
        limits=dict(limits_used),
        omitted={"acs": (), "files": (), "texts": ()},
        tool_version=__version__,
    )


def build_artifact(
    event: Event,
    merge_base: str,
    diff: Sequence[FileDiff],
    review_map: ReviewMap,
    capped: Capped,
    head: Path,
    payloads: Mapping[str, Any] | None,
    limits_used: Mapping[str, int],
) -> Artifact:
    """Returns the artifact of an analyze run: only the capped data (PARTIAL-RUNS-AC03).

    Args:
        event: The pull request event.
        merge_base: The merge base the diff starts from.
        diff: Every changed file, in diff order (GitHub's compare diff).
        review_map: The pull request's map.
        capped: What `limits.cap` kept with the artifact byte budget; the
            diff and `omitted.files` come from `artifact_diff`, which the
            publish job's `check_diff` calls too.
        head: The head tree, written as plain files.
        payloads: The head `validate`, `trace` and `map` payloads.
        limits_used: The limits given to `limits.cap`.

    Returns:
        The artifact.
    """
    files, omitted_files = artifact_diff(diff, capped)
    tests = {path for paths in review_map.tested_at_head.values() for path in paths}
    wanted = {review_map.spec_files[s] for s in capped.hunks if s in review_map.spec_files}
    wanted |= {d.path for d in files if d.path in tests}
    texts, not_text = _read_texts(head, wanted)
    partial = capped.partial
    return Artifact(
        pr_number=_pr_number(event),
        head_sha=event.head_sha,
        pull_base_sha=event.base_sha or "",
        merge_base=merge_base,
        head_repo=event.head_repo,
        diff=files,
        files=texts,
        specone=dict(payloads) if payloads is not None else None,
        limits=dict(limits_used),
        omitted={
            "acs": partial.acs if partial else (),
            "files": omitted_files,
            "texts": tuple(sorted(not_text)),
        },
        tool_version=__version__,
    )


def write_artifact(directory: Path, artifact: Artifact) -> Path:
    """Writes the artifact as `directory/artifact.json` within `ARTIFACT_MAX_BYTES`.

    When the JSON is too large, `files` entries are dropped, largest first
    (ties by path), into `omitted.texts` until it fits.

    Returns:
        The file written.

    Raises:
        ReviewError: It does not fit even without `files` (specone output too large).
    """
    data = artifact.to_json().encode("ascii")
    files = dict(artifact.files)
    texts = list(artifact.omitted.get("texts", ()))
    while len(data) > ARTIFACT_MAX_BYTES:
        if not files:
            raise ReviewError(TOO_LARGE)
        largest = min(files, key=lambda path: (-len(files[path].encode()), path))
        del files[largest]
        texts.append(largest)
        omitted = {**artifact.omitted, "texts": tuple(sorted(texts))}
        smaller = dataclasses.replace(artifact, files=files, omitted=omitted)
        data = smaller.to_json().encode("ascii")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / ARTIFACT_FILE
    path.write_bytes(data)
    return path


def _pr_number(event: Event) -> int:
    if event.pr_number is None:
        raise ReviewError(f"event {event.name!r} has no pull request to review")
    return event.pr_number


def _read_texts(head: Path, paths: set[str]) -> tuple[dict[str, str], list[str]]:
    """Returns the UTF-8 head text of each path, and the paths that are not UTF-8 text.

    Only regular files inside the head tree are read; a missing file (deleted
    at head) is left out.
    """
    root = head.resolve()
    texts: dict[str, str] = {}
    not_text: list[str] = []
    for rel in sorted(paths):
        path = (head / rel).resolve()
        if not (path.is_relative_to(root) and path.is_file()):
            continue
        try:
            texts[rel] = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            not_text.append(rel)
    return texts, not_text


# --- publish side (FORK-PUBLISH) ---------------------------------------------

Check = Literal[
    "size", "schema", "head_sha", "head_repository", "pull_request", "limits", "diff", "trace"
]
"""The checks a publish run makes on the artifact (FORK-PUBLISH-AC03)."""
QUOTE_LIMIT = 200
"""Characters of an untrusted value shown in error text."""
_ZIP_ERRORS = (
    zipfile.BadZipFile,
    zlib.error,
    RuntimeError,  # an encrypted member
    EOFError,
    NotImplementedError,  # an unknown compression method
    OSError,
    ValueError,
)
_JSON_ERRORS = (UnicodeDecodeError, ValueError, RecursionError)
_STATUSES = ("A", "M", "D", "R")
_HUNK_NUMBERS = ("old_start", "old_len", "new_start", "new_len")
_TOP_KEYS = (
    "schema",
    "pr_number",
    "head_sha",
    "pull_base_sha",
    "merge_base",
    "head_repo",
    "tool_version",
    "diff",
    "files",
    "specone",
    "limits",
    "omitted",
)
_LIMIT_KEYS = ("max_files", "max_diff_lines", "max_bytes")
_LIMIT_INPUTS = {
    "max_files": "max-files",
    "max_diff_lines": "max-diff-lines",
    "max_bytes": "the specone-review version",
}
_OMITTED_KEYS = ("acs", "files", "texts")


class ArtifactRejected(ReviewError):  # noqa: N818 - name set by the FORK-PUBLISH design
    """The publish job refused the analyze artifact (exit 1, FORK-PUBLISH-AC03).

    Nothing is posted, no store is written and no LLM call is made.

    Attributes:
        check: The check that failed.
        field: The artifact field it failed on, as a JSON path.
    """

    def __init__(self, check: Check, field: str, detail: str) -> None:
        """Creates the error.

        Args:
            check: The check that failed.
            field: The artifact field, built from this module's constants.
            detail: What was wrong; artifact values only through `quote`.
        """
        super().__init__(f"artifact rejected: {check} check failed on field {field}: {detail}")
        self.check: Check = check
        self.field = field


def quote(value: object, limit: int = QUOTE_LIMIT) -> str:
    """Returns an untrusted value as ASCII JSON, cut to `limit` characters.

    Line breaks and control characters come out escaped, so the value can
    never start a log line (FORK-SECURITY-AC06).
    """
    text = json.dumps(value, ensure_ascii=True, default=repr)
    return text if len(text) <= limit else text[: limit - 3] + "..."


@dataclass(frozen=True)
class RunInfo:
    """The triggering analyze run, from the `workflow_run` payload (GitHub's data).

    Attributes:
        run_id: `workflow_run.id`.
        head_sha: `workflow_run.head_sha`.
        head_repo: `head_repository.full_name`; None for a deleted fork.
        head_owner: The head repository's owner login; None for a deleted fork.
        head_branch: `workflow_run.head_branch`.
    """

    run_id: int
    head_sha: str
    head_repo: str | None
    head_owner: str | None
    head_branch: str


def run_info(event: Event) -> RunInfo:
    """Reads the triggering run of a publish job (FORK-PUBLISH-AC01).

    Raises:
        ReviewError: The event is not a `workflow_run` started by a
            `pull_request` run, or its payload lacks a field. This is not an
            `ArtifactRejected`: the event, not the artifact, is wrong.
    """
    payload = event.workflow_run
    if event.name != "workflow_run" or not isinstance(payload, dict):
        raise ReviewError(
            f"mode publish runs only on a workflow_run event, not {quote(event.name)}; "
            "see examples/specone-review-publish.yml"
        )
    if payload.get("event") != "pull_request":
        raise ReviewError(
            "mode publish reviews only workflow_run events of a pull_request run, "
            f"not {quote(payload.get('event'))}"
        )
    run_id, head_sha, branch = (
        payload.get("id"),
        payload.get("head_sha"),
        payload.get("head_branch"),
    )
    if not _is_int(run_id) or not isinstance(head_sha, str) or not isinstance(branch, str):
        raise ReviewError("the workflow_run payload has no id, head_sha or head_branch")
    repository = payload.get("head_repository")
    head_repo: str | None = None
    head_owner: str | None = None
    if isinstance(repository, dict) and isinstance(repository.get("full_name"), str):
        head_repo = repository["full_name"]
        login = (repository.get("owner") or {}).get("login")
        head_owner = login if isinstance(login, str) else head_repo.split("/", 1)[0]
    return RunInfo(run_id, head_sha, head_repo, head_owner, branch)


@dataclass(frozen=True)
class ArtifactLimits:
    """The size limits the analyze run used (PARTIAL-RUNS-AC03).

    Attributes:
        max_files: Its `max-files`.
        max_diff_lines: Its `max-diff-lines`.
        max_bytes: Its hunk byte budget (`limits.ARTIFACT_HUNK_BYTES`).
    """

    max_files: int
    max_diff_lines: int
    max_bytes: int


@dataclass(frozen=True)
class ReceivedArtifact:
    """An artifact as the publish job received it, after the schema check.

    Only `pr_number` picks among qualified pull requests; the other fields
    are compared with the rebuilt data and never used in its place
    (decision 0003). `Artifact` is the analyze side's type.

    Attributes:
        pr_number: The pull request number the analyze run saw.
        head_sha: The head commit it reviewed.
        diff: Its files and hunks.
        omitted: Its `omitted.files`.
        limits: Its limits.
        trace: Its head `specone trace` payload, shape already checked.
    """

    pr_number: int
    head_sha: str
    diff: tuple[FileDiff, ...]
    omitted: tuple[str, ...]
    limits: ArtifactLimits
    trace: Mapping[str, Any]


def fetch_artifact(github: GitHubClient, run: RunInfo) -> bytes:
    """Downloads the run's artifact zip within `ARTIFACT_MAX_BYTES` (FORK-PUBLISH-AC03).

    Expired listings and listings of another head SHA are dropped; the
    highest ID left is taken. A listed size over the limit is refused
    before any download, and the download reads at most one byte more.

    Raises:
        ArtifactRejected: No usable artifact (`schema`), or it is too large (`size`).
    """
    limit = ARTIFACT_MAX_BYTES
    listed = [
        item
        for item in github.run_artifacts(run.run_id, ARTIFACT_NAME)
        if isinstance(item, dict)
        and item.get("name") == ARTIFACT_NAME
        and item.get("expired") is False
        and _is_int(item.get("id"))
        and isinstance(item.get("workflow_run"), dict)
        and item["workflow_run"].get("head_sha") == run.head_sha
    ]
    if not listed:
        raise ArtifactRejected(
            "schema",
            ARTIFACT_MEMBER,
            f"no unexpired {ARTIFACT_NAME} artifact of run {run.run_id} for the head commit",
        )
    chosen = max(listed, key=lambda item: int(item["id"]))
    size = chosen.get("size_in_bytes")
    if not _is_int(size) or size > limit:
        raise ArtifactRejected(
            "size", "size_in_bytes", f"listed size {quote(size)} is over {limit} bytes"
        )
    data = github.download_artifact(int(chosen["id"]), limit)
    if len(data) > limit:
        raise ArtifactRejected("size", ARTIFACT_MEMBER, f"the download is over {limit} bytes")
    return data


def parse_artifact(data: bytes) -> ReceivedArtifact:
    """Reads the artifact zip and checks every field (FORK-PUBLISH-AC03).

    The zip must hold only `artifact.json`, read with a bounded read, so
    neither its declared size nor a zip bomb matters. The JSON must be
    UTF-8, without duplicate keys, `NaN` or `Infinity`; then each field is
    checked for its type, and unknown keys are refused.

    Raises:
        ArtifactRejected: `size` when the member is over `ARTIFACT_MAX_BYTES`;
            `schema` naming the JSON path otherwise.
    """
    limit = ARTIFACT_MAX_BYTES
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [info.filename for info in archive.infolist()]
            if names != [ARTIFACT_MEMBER]:
                _schema(ARTIFACT_MEMBER, f"the zip must hold only {ARTIFACT_MEMBER}")
            with archive.open(ARTIFACT_MEMBER) as member:
                raw = member.read(limit + 1)
    except _ZIP_ERRORS as err:
        _schema(ARTIFACT_MEMBER, f"not a readable zip ({type(err).__name__})")
    if len(raw) > limit:
        raise ArtifactRejected("size", ARTIFACT_MEMBER, f"over {limit} bytes unpacked")
    try:
        loaded = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_unique_keys, parse_constant=_no_constant
        )
    except _JSON_ERRORS as err:
        _schema(ARTIFACT_MEMBER, f"not strict UTF-8 JSON ({type(err).__name__})")
    if not isinstance(loaded, dict):
        _schema(ARTIFACT_MEMBER, "the JSON is not an object")
    return _received(loaded)


def check_run(artifact: ReceivedArtifact, run: RunInfo) -> None:
    """Ties the artifact to the triggering run (FORK-PUBLISH-AC01).

    Raises:
        ArtifactRejected: The artifact's head SHA is not `workflow_run.head_sha`
            (`head_sha`), or the head repository is gone (`head_repository`).
    """
    if artifact.head_sha != run.head_sha:
        raise ArtifactRejected(
            "head_sha",
            "head_sha",
            f"{quote(artifact.head_sha)} is not workflow_run.head_sha {run.head_sha}",
        )
    if run.head_repo is None:
        raise ArtifactRejected(
            "head_repository",
            "head_sha",
            "workflow_run.head_repository is null (deleted fork), so the head cannot be tied to it",
        )


def find_pull(
    github: GitHubClient, repo: str, run: RunInfo, artifact: ReceivedArtifact
) -> dict[str, Any]:
    """Finds the pull request through the API (FORK-PUBLISH-AC01).

    The head commit's pull requests are tried first, then the open ones by
    `<head owner>:<head branch>`. A pull request qualifies when it is open,
    targets `repo`, has the artifact's head SHA and comes from the run's
    head repository. The artifact's `pr_number` picks among them and never
    adds one.

    Returns:
        The chosen pull request object.

    Raises:
        ArtifactRejected: No qualified pull request has the artifact's
            number (`pull_request` on `pr_number`).
    """

    def qualified(pulls: Sequence[Any]) -> list[dict[str, Any]]:
        return [p for p in pulls if _qualifies(p, repo, run, artifact.head_sha)]

    found = qualified(github.pulls_for_commit(run.head_sha))
    if not found and run.head_owner is not None:
        found = qualified(github.open_pulls(f"{run.head_owner}:{run.head_branch}"))
    for pull in found:
        if pull.get("number") == artifact.pr_number:
            return pull
    numbers = sorted(int(p["number"]) for p in found)
    raise ArtifactRejected(
        "pull_request",
        "pr_number",
        f"{quote(artifact.pr_number)} is not an open pull request of {repo} at the head "
        f"commit from the run's head repository (qualified: {numbers})",
    )


def check_limits(artifact: ReceivedArtifact, inputs: Inputs) -> None:
    """Requires the analyze run's limits to equal this job's (FORK-PUBLISH-AC03).

    Equal limits make a capped artifact (PARTIAL-RUNS-AC03) checkable exactly.

    Raises:
        ArtifactRejected: A limit differs (`limits` on `limits.<name>`).
    """
    ours = {
        "max_files": inputs.max_files,
        "max_diff_lines": inputs.max_diff_lines,
        "max_bytes": limits.ARTIFACT_HUNK_BYTES,
    }
    for key in _LIMIT_KEYS:
        theirs = getattr(artifact.limits, key)
        if theirs != ours[key]:
            raise ArtifactRejected(
                "limits",
                f"limits.{key}",
                f"the analyze job used {quote(theirs)}, this job uses {ours[key]}; "
                f"set the same {_LIMIT_INPUTS[key]} in both workflow files",
            )


def artifact_diff(
    diff: Sequence[FileDiff], capped: Capped
) -> tuple[tuple[FileDiff, ...], tuple[str, ...]]:
    """Returns the files and hunks an honest artifact holds, and the sorted omitted paths.

    The analyze writer and the publish check both call it. When the whole
    diff fits the caps (`capped.full`) it is all kept. Otherwise each file
    keeps only its kept hunks, and a file with none is omitted.
    """
    if capped.full:
        return tuple(diff), ()
    kept = {h for hunks in capped.hunks.values() for h in hunks}
    files: list[FileDiff] = []
    omitted: list[str] = []
    for d in diff:
        hunks = tuple(h for h in d.hunks if h in kept)
        if hunks:
            files.append(FileDiff(d.path, d.old_path, d.status, hunks))
        else:
            omitted.append(d.path)
    return tuple(files), tuple(sorted(omitted))


def check_diff(
    artifact: ReceivedArtifact, expected: tuple[FileDiff, ...], omitted: tuple[str, ...]
) -> None:
    """Requires the artifact's diff to equal the rebuilt one exactly (FORK-PUBLISH-AC03).

    Same files in the same order, each with the same path, old path,
    status and hunks, and the same `omitted.files`. No subset is accepted.

    Raises:
        ArtifactRejected: The first difference (`diff` on its field).
    """
    if tuple(artifact.omitted) != tuple(omitted):
        raise ArtifactRejected(
            "diff",
            "omitted.files",
            f"{quote(list(artifact.omitted))} is not the rebuilt list {quote(list(omitted))}",
        )
    claimed = artifact.diff
    for index in range(max(len(claimed), len(expected))):
        at = f"diff[{index}]"
        if index >= len(claimed):
            _diff(at, f"file {quote(expected[index].path)} is missing")
        if index >= len(expected):
            _diff(at, f"file {quote(claimed[index].path)} is not in the rebuilt diff")
        mine, real = claimed[index], expected[index]
        for name in ("path", "old_path", "status"):
            if getattr(mine, name) != getattr(real, name):
                _diff(f"{at}.{name}", f"{quote(getattr(mine, name))} differs from the rebuilt diff")
        for number in range(max(len(mine.hunks), len(real.hunks))):
            if mine.hunks[number : number + 1] != real.hunks[number : number + 1]:
                _diff(f"{at}.hunks[{number}]", f"differs in {quote(real.path)}")


def check_trace(artifact: ReceivedArtifact, tested_at_head: Mapping[str, tuple[str, ...]]) -> None:
    """Requires the artifact's trace links to equal the rebuilt ones (FORK-PUBLISH-AC03).

    Raises:
        ArtifactRejected: The first AC whose test files differ (`trace` on `specone.trace`).
    """
    claimed = {
        ac_id: tuple(sorted(files)) for ac_id, files in links(artifact.trace).items() if files
    }
    real = {ac_id: tuple(sorted(files)) for ac_id, files in tested_at_head.items() if files}
    for ac_id in sorted(claimed.keys() | real.keys()):
        if claimed.get(ac_id) != real.get(ac_id):
            raise ArtifactRejected(
                "trace",
                "specone.trace",
                f"AC {quote(ac_id)} has tests {quote(list(claimed.get(ac_id, ())))} in the "
                f"artifact, but {quote(list(real.get(ac_id, ())))} when rebuilt",
            )


def _diff(field: str, detail: str) -> NoReturn:
    raise ArtifactRejected("diff", field, detail)


def _schema(field: str, detail: str) -> NoReturn:
    raise ArtifactRejected("schema", field, detail)


def _is_int(value: object) -> TypeGuard[int]:
    """Whether `value` is a JSON integer (`bool` is not)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _qualifies(pull: Any, repo: str, run: RunInfo, head_sha: str) -> bool:
    """Whether a pull request is open, targets `repo` and has the run's head."""
    if not isinstance(pull, dict) or not _is_int(pull.get("number")):
        return False
    base, head = pull.get("base") or {}, pull.get("head") or {}
    return (
        pull.get("state") == "open"
        and (base.get("repo") or {}).get("full_name") == repo
        and head.get("sha") == head_sha
        and (head.get("repo") or {}).get("full_name") == run.head_repo
        and isinstance(base.get("sha"), str)
    )


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """`object_pairs_hook`: refuses duplicate keys, which two parsers could read differently."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _no_constant(name: str) -> Any:
    """`parse_constant`: refuses `NaN`, `Infinity` and `-Infinity`."""
    raise ValueError(f"constant {name} is not JSON")


def _object(value: Any, path: str, keys: Sequence[str] | None) -> dict[str, Any]:
    """Returns `value` when it is an object with exactly `keys` (any keys when None)."""
    if not isinstance(value, dict):
        _schema(path, "not an object")
    if keys is not None:
        unknown = sorted(set(value) - set(keys))
        if unknown:
            _schema(path or ARTIFACT_MEMBER, f"unknown key {quote(unknown[0])}")
        for key in keys:
            if key not in value:
                _schema(_join(path, key), "missing")
    return value


def _join(path: str, key: str) -> str:
    return f"{path}.{key}" if path else key


def _check(value: Any, path: str, accept: Callable[[Any], bool], what: str) -> Any:
    if not accept(value):
        _schema(path, f"must be {what}, got {quote(value, 60)}")
    return value


def _string(value: Any) -> bool:
    return isinstance(value, str)


def _strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _list(value: Any, path: str) -> list[Any]:
    result: list[Any] = _check(value, path, lambda v: isinstance(v, list), "a list")
    return result


def _received(data: dict[str, Any]) -> ReceivedArtifact:
    """Checks every field of the artifact JSON and returns the parsed artifact."""
    _object(data, "", _TOP_KEYS)
    if data["schema"] != ARTIFACT_SCHEMA:
        _schema("schema", f"must be {ARTIFACT_SCHEMA}, got {quote(data['schema'], 60)}")
    pr_number = _check(data["pr_number"], "pr_number", lambda v: _is_int(v) and v > 0, "a number")
    for key in ("head_sha", "pull_base_sha", "merge_base", "head_repo", "tool_version"):
        _check(data[key], key, _string, "a string")
    diff = tuple(
        _file(item, f"diff[{index}]") for index, item in enumerate(_list(data["diff"], "diff"))
    )
    _check(
        data["files"],
        "files",
        lambda v: isinstance(v, dict) and all(isinstance(t, str) for t in v.values()),
        "an object of texts",
    )
    trace = _specone(data["specone"])
    values = _object(data["limits"], "limits", _LIMIT_KEYS)
    for key in _LIMIT_KEYS:
        _check(values[key], f"limits.{key}", _is_int, "a number")
    omitted = _object(data["omitted"], "omitted", _OMITTED_KEYS)
    for key in _OMITTED_KEYS:
        _check(omitted[key], f"omitted.{key}", _strings, "a list of strings")
    return ReceivedArtifact(
        pr_number=pr_number,
        head_sha=data["head_sha"],
        diff=diff,
        omitted=tuple(omitted["files"]),
        limits=ArtifactLimits(**{key: values[key] for key in _LIMIT_KEYS}),
        trace=trace,
    )


def _file(item: Any, path: str) -> FileDiff:
    """Checks one `diff` item and returns it as a `FileDiff`."""
    data = _object(item, path, ("path", "old_path", "status", "hunks"))
    _check(data["path"], f"{path}.path", _string, "a string")
    _check(data["old_path"], f"{path}.old_path", lambda v: v is None or _string(v), "a string")
    _check(data["status"], f"{path}.status", lambda v: v in _STATUSES, "A, M, D or R")
    for index, hunk in enumerate(_list(data["hunks"], f"{path}.hunks")):
        at = f"{path}.hunks[{index}]"
        values = _object(hunk, at, (*_HUNK_NUMBERS, "lines"))
        for key in _HUNK_NUMBERS:
            _check(values[key], f"{at}.{key}", lambda v: _is_int(v) and v >= 0, "a number")
        _check(values["lines"], f"{at}.lines", _strings, "a list of strings")
    return file_from_json(data)


def _specone(value: Any) -> Mapping[str, Any]:
    """Checks `specone` and returns its trace (empty for an artifact without specs).

    Only the trace is read again, so its full shape is checked:
    `specs[].acs[].id` and `specs[].acs[].tests[].file`. `validate` and
    `map` are hints, checked only for their type.
    """
    if value is None:
        return {"specs": []}
    data = _object(value, "specone", ("validate", "trace", "map"))
    _check(data["validate"], "specone.validate", lambda v: isinstance(v, dict), "an object")
    _check(data["map"], "specone.map", lambda v: v is None or isinstance(v, dict), "an object")
    trace = _object(data["trace"], "specone.trace", None)
    specs = _list(trace.get("specs"), "specone.trace.specs")
    for s, spec in enumerate(specs):
        at = f"specone.trace.specs[{s}]"
        acs = _list(_object(spec, at, None).get("acs", []), f"{at}.acs")
        for a, ac in enumerate(acs):
            ac_at = f"{at}.acs[{a}]"
            entry = _object(ac, ac_at, None)
            _check(entry.get("id"), f"{ac_at}.id", _string, "a string")
            for t, test in enumerate(_list(entry.get("tests", []), f"{ac_at}.tests")):
                test_at = f"{ac_at}.tests[{t}]"
                _check(
                    _object(test, test_at, None).get("file"), f"{test_at}.file", _string, "a string"
                )
    return trace
