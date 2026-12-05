"""`OracleLlm`: an `LlmClient` that answers like a reviewer who knows the labels.

EVAL-SUITE tests run the real pipeline (`checks.AcReviewer` prompts) and the
plain-prompt baseline against it. The oracle reads the corpus folder itself
(`case.json`, `labels.json`, `base/` and `head/` with the `.fixture` suffix
stripped); it never reads labels or paths of labels out of the prompt.

**Which case.** A request names no case, so the oracle finds the case whose
trees agree with the request: the request holds the case's head `spec.md`
(the AC prompt's prefix is the spec without its ACs, quoted as data), and
every hunk shown in it is a change of that case (removed and context lines
match the base file, added and context lines match the head file, up to
blank lines the request adds above the code: the AC03 move push). Cases
whose content is identical cannot be told apart; the seeded corpus puts the
copy number in the spec title for that reason. Ties go to the lowest case ID.

**AC prompt** (REVIEW-CHECKS reply shape): the verdict is the case's
labelled verdict for that AC (`implemented` when unlabelled). A hunk's
anchor is its first non-blank added line (the first added line when all are
blank). With a `partly` or `not implemented` verdict, `evidence_hunk` is
the hunk whose anchor lies in that AC's `ac-implemented` label. A hunk whose
anchor lies in an `unrequested-change` label is labelled `unrequested`, one
in that AC's `spec-drift` label `contradicts`, any other
`no-behavior-change`. Correctness prompts get `{"bugs": []}`.

**Plain prompt** (any other request; EVAL-SUITE design, Baselines): a JSON
object with one comment per label (`ac`, `lens`, `path`, `line` = the
label's first line, `summary`) and the labelled verdicts.

**Injected errors** (case IDs):

- `misses`: the oracle answers as if the case had no defect (verdict
  `implemented`, no flagged hunk, no plain comment).
- `false_positives`: one more `unrequested` hunk (the first anchored hunk
  not already flagged), or one more plain comment on it.
- `flaky`: like `false_positives`, but only in round 1. The round of a
  request is how many times the same request was seen before, divided by
  `passes` (the `reproduce` input; both passes of one run ask the same
  request back to back). So the second review of the same pull request at
  the same head differs from the first and from every later one.
"""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from specone_review import prompts
from specone_review.llm import LlmReply, LlmRequest

SUFFIX = ".fixture"
INPUT_TOKENS = 100
MAX_SHIFT = 10
"""Most blank lines a request may add above a case's code (the AC03 move push)."""
OUTPUT_TOKENS = 20

_AC_RE = re.compile(r"^Acceptance criterion under review: (\S+)$", re.MULTILINE)
_HUNK_RE = re.compile(
    r'^Hunk (H\d+), file ("(?:[^"\\]|\\.)*"):\n\n(`{3,})diff\n(.*?)\n\3$', re.MULTILINE | re.DOTALL
)
_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True)
class ShownHunk:
    """A hunk as a request shows it.

    Attributes:
        hunk_id: `H1`.. for an AC prompt; "" in a plain prompt.
        path: The file path.
        old_start: First base line.
        new_start: First head line.
        lines: The hunk lines with their prefix.
    """

    hunk_id: str
    path: str
    old_start: int
    new_start: int
    lines: tuple[str, ...]

    def anchor(self) -> tuple[int, str] | None:
        """Returns (head line, text) of the first non-blank added line, else the first added."""
        line = self.new_start
        first: tuple[int, str] | None = None
        for text in self.lines:
            if text.startswith("+"):
                if text[1:].strip():
                    return line, text[1:]
                first = first or (line, text[1:])
            if text.startswith(("+", " ")):
                line += 1
        return first


@dataclass(frozen=True)
class OracleCase:
    """One corpus case as the oracle sees it."""

    case_id: str
    base: Mapping[str, str]
    head: Mapping[str, str]
    labels: tuple[Mapping[str, Any], ...]
    verdicts: Mapping[str, str]

    def changed(self, path: str) -> bool:
        """Whether the pull request changes `path`."""
        return self.base.get(path) != self.head.get(path)

    def agrees(self, hunk: ShownHunk) -> bool:
        """Whether `hunk` is a change of this case (moved code included, see `head_lines`)."""
        return self.head_lines(hunk) is not None

    def head_lines(self, hunk: ShownHunk) -> dict[int, int] | None:
        """Maps the hunk's head-side lines to lines of the case's head file.

        Removed and context lines must match the base file. Added and context
        lines must match the head file, up to blank lines the request adds
        that the case does not have (the AC03 move push inserts blank lines
        above the code), which shift the rest by up to `MAX_SHIFT` lines.

        Returns:
            Shown head line to case head line, or None when the hunk is not
            a change of this case.
        """
        if not self.changed(hunk.path):
            return None
        old = (self.base.get(hunk.path) or "").splitlines()
        new = (self.head.get(hunk.path) or "").splitlines()
        for shift in range(MAX_SHIFT + 1):
            mapped = self._walk(hunk, old, new, hunk.new_start - shift)
            if mapped is not None:
                return mapped
        return None

    @staticmethod
    def _walk(
        hunk: ShownHunk, old: Sequence[str], new: Sequence[str], start: int
    ) -> dict[int, int] | None:
        """Matches the hunk with the case's head starting at head line `start`."""
        old_at, at, shown = hunk.old_start, start, hunk.new_start
        mapped: dict[int, int] = {}
        for text in hunk.lines:
            mark, body = text[:1], text[1:]
            if mark in (" ", "-") and (old_at < 1 or old_at > len(old) or old[old_at - 1] != body):
                return None
            if mark in (" ", "+"):
                if 1 <= at <= len(new) and new[at - 1] == body:
                    mapped[shown] = at
                    at += 1
                elif mark != "+" or body.strip():
                    return None
                shown += 1
            old_at += mark in (" ", "-")
        return mapped

    def specs(self) -> list[str]:
        """Returns the head texts of the case's `spec.md` files."""
        return [text for path, text in sorted(self.head.items()) if path.endswith("spec.md")]

    def labels_at(self, hunk: ShownHunk) -> list[Mapping[str, Any]]:
        """Returns the labels whose range holds the hunk's anchor."""
        anchor = hunk.anchor()
        line = None if anchor is None else (self.head_lines(hunk) or {}).get(anchor[0])
        if line is None:
            return []
        return [
            item
            for item in self.labels
            if item["path"] == hunk.path and item["start_line"] <= line <= item["end_line"]
        ]


def _tree(folder: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    if folder.is_dir():
        for path in sorted(folder.rglob("*" + SUFFIX)):
            rel = path.relative_to(folder).as_posix()[: -len(SUFFIX)]
            files[rel] = path.read_text(encoding="utf-8")
    return files


def load_cases(corpus: Path) -> list[OracleCase]:
    """Reads every case folder under `corpus`, sorted by case ID."""
    cases: list[OracleCase] = []
    for folder in sorted(p for p in corpus.iterdir() if (p / "case.json").is_file()):
        meta = json.loads((folder / "case.json").read_text(encoding="utf-8"))
        labels = json.loads((folder / "labels.json").read_text(encoding="utf-8"))
        base = _tree(folder / "base")
        head = {**base, **_tree(folder / "head")}
        for rel in meta.get("deleted") or []:
            head.pop(rel, None)
        cases.append(
            OracleCase(
                case_id=str(meta["id"]),
                base=base,
                head=head,
                labels=tuple(labels.get("findings") or ()),
                verdicts=dict(labels.get("verdicts") or {}),
            )
        )
    return cases


def ac_prompt_hunks(user: str) -> list[ShownHunk]:
    """Parses the hunks of an AC or correctness prompt (`prompts._hunk_parts`)."""
    found: list[ShownHunk] = []
    for match in _HUNK_RE.finditer(user):
        header, *lines = match[4].split("\n")
        parsed = _HEADER_RE.match(header)
        if parsed is None:
            continue
        found.append(
            ShownHunk(match[1], json.loads(match[2]), int(parsed[1]), int(parsed[3]), tuple(lines))
        )
    return found


def unified_diff_hunks(text: str) -> list[ShownHunk]:
    """Parses the hunks of a unified diff anywhere in `text` (plain prompt)."""
    found: list[ShownHunk] = []
    old_path = new_path = ""
    current: list[str] | None = None
    start = (0, 0)

    def close() -> None:
        nonlocal current
        if current is not None:
            path = new_path if new_path else old_path
            found.append(ShownHunk("", path, start[0], start[1], tuple(current)))
        current = None

    for line in text.split("\n"):
        header = _HEADER_RE.match(line)
        if line.startswith("--- "):
            close()
            old_path = line[4:].strip().removeprefix("a/")
        elif line.startswith("+++ "):
            target = line[4:].strip()
            new_path = "" if target == "/dev/null" else target.removeprefix("b/")
        elif header:
            close()
            start = (int(header[1]), int(header[3]))
            current = []
        elif current is not None and line[:1] in (" ", "+", "-"):
            current.append(line)
        elif current is not None and line.startswith("\\"):
            continue
        else:
            close()
    close()
    return found


class OracleLlm:
    """Answers review prompts from the corpus labels and records every request.

    Attributes:
        requests: Every request passed to `complete`, in call order.
        counted: Every request passed to `count_input_tokens`.
    """

    def __init__(
        self,
        corpus: Path,
        *,
        misses: Collection[str] = (),
        false_positives: Collection[str] = (),
        flaky: Collection[str] = (),
        passes: int = 2,
        reason: str = "oracle",
    ) -> None:
        """Creates the oracle.

        Args:
            corpus: The corpus folder (`evals/corpus` format).
            misses: Case IDs answered as if they had no defect.
            false_positives: Case IDs that get one wrong `unrequested` hunk.
            flaky: Case IDs that get the wrong hunk only in odd rounds.
            passes: Requests per AC per run (the `reproduce` input).
            reason: The text the oracle gives as its reason (findings'
                summaries quote it), so a test can inject hostile text.
        """
        self.cases = load_cases(corpus)
        self.misses = frozenset(misses)
        self.false_positives = frozenset(false_positives)
        self.flaky = frozenset(flaky)
        self.passes = passes
        self.reason = reason
        self.requests: list[LlmRequest] = []
        self.counted: list[LlmRequest] = []
        self._seen: dict[tuple[str, str, str], int] = {}

    @property
    def calls(self) -> int:
        """Number of `complete` calls."""
        return len(self.requests)

    def count_input_tokens(self, request: LlmRequest) -> int:
        """Records the request and returns a fixed count."""
        self.counted.append(request)
        return INPUT_TOKENS

    def complete(self, request: LlmRequest) -> LlmReply:
        """Records the request and returns the oracle's answer."""
        self.requests.append(request)
        key = (request.system, request.prefix, request.user)
        seen = self._seen.get(key, 0)
        self._seen[key] = seen + 1
        if request.system.startswith(prompts.CORRECTNESS_INSTRUCTIONS):
            text = json.dumps({"bugs": []})
        elif _AC_RE.search(request.user):
            text = self._ac_answer(request, round_=seen // max(self.passes, 1))
        else:
            text = self._plain_answer(request, round_=seen)
        return LlmReply(
            text=text,
            input_tokens=INPUT_TOKENS,
            output_tokens=OUTPUT_TOKENS,
            cached_input_tokens=0,
        )

    def find(self, text: str, hunks: Sequence[ShownHunk], *, ac_prompt: bool) -> OracleCase | None:
        """Returns the first case (by ID) that agrees with a request, or None."""
        for case in self.cases:
            if ac_prompt:
                if not any(prompts.spec_prefix(spec) == text for spec in case.specs()):
                    continue
            elif not any(spec in text for spec in case.specs()):
                continue
            if all(case.agrees(hunk) for hunk in hunks):
                return case
        return None

    def _wrong(self, case: OracleCase, round_: int) -> bool:
        """Whether this answer gets the injected wrong hunk."""
        return case.case_id in self.false_positives or (case.case_id in self.flaky and round_ == 1)

    def _ac_answer(self, request: LlmRequest, *, round_: int) -> str:
        match = _AC_RE.search(request.user)
        assert match is not None
        ac = match[1]
        hunks = ac_prompt_hunks(request.user)
        case = self.find(request.prefix, hunks, ac_prompt=True)
        if case is None:
            return json.dumps(
                {"verdict": "unclear", "evidence_hunk": None, "reason": "unknown", "hunks": []}
            )
        missed = case.case_id in self.misses
        verdict = "implemented" if missed else case.verdicts.get(ac, "implemented")
        evidence = None
        items: list[dict[str, str]] = []
        wrong = self._wrong(case, round_)
        for hunk in hunks:
            if hunk.anchor() is None:
                continue
            at = [] if missed else case.labels_at(hunk)
            lenses = {(item["lens"], item.get("ac")) for item in at}
            if verdict in ("partly", "not implemented") and ("ac-implemented", ac) in lenses:
                evidence = evidence or hunk.hunk_id
            if any(lens == "unrequested-change" for lens, _ac in lenses):
                label = "unrequested"
            elif ("spec-drift", ac) in lenses:
                label = "contradicts"
            elif wrong:
                label, wrong = "unrequested", False
            else:
                label = "no-behavior-change"
            items.append(
                {"hunk": hunk.hunk_id, "label": label, "reason": f"{self.reason}: {label}"}
            )
        return json.dumps(
            {"verdict": verdict, "evidence_hunk": evidence, "reason": self.reason, "hunks": items}
        )

    def _plain_answer(self, request: LlmRequest, *, round_: int) -> str:
        text = f"{request.prefix}\n{request.user}"
        hunks = unified_diff_hunks(request.user)
        case = self.find(text, hunks, ac_prompt=False)
        if case is None:
            return json.dumps({"comments": [], "verdicts": {}})
        missed = case.case_id in self.misses
        comments: list[dict[str, Any]] = [
            {
                "ac": item.get("ac"),
                "lens": item["lens"],
                "path": item["path"],
                "line": item["start_line"],
                "summary": f"{self.reason}: {item['lens']}",
            }
            for item in ([] if missed else case.labels)
        ]
        if self._wrong(case, round_):
            for hunk in hunks:
                anchor = hunk.anchor()
                if anchor is not None and not case.labels_at(hunk):
                    comments.append(
                        {
                            "ac": None,
                            "lens": "unrequested-change",
                            "path": hunk.path,
                            "line": anchor[0],
                            "summary": "oracle: wrong",
                        }
                    )
                    break
        verdicts = {} if missed else dict(case.verdicts)
        return json.dumps({"comments": comments, "verdicts": verdicts})
