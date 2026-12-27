"""`specone validate`: spec format checks and the check registry (spec: CLI-VALIDATE).

Built-in checks cover CLI-VALIDATE-AC01 to AC05. Other modules (trace.py, and
approve.py later) add checks with `register_check`, so this module never
imports them.
"""

from __future__ import annotations

import argparse
import dataclasses
import re
import shlex
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from importlib import import_module
from pathlib import Path
from typing import Any, Literal

from specone.adopt import generated_tool
from specone.command import (
    Result,
    SpeconeError,
    Subparsers,
    UsageError,
    add_command,
    import_command_modules,
    modules_calling,
)
from specone.project import Project, app_for, skill_ref, spec_test, spec_test_in_check
from specone.secrets import CONFIG_FILE, ignored_message, parse_rules, walk_files
from specone.spec import (
    AC,
    ACCEPTANCE_CRITERIA,
    SPEC_ID_MAX_LEN,
    SPEC_ID_MIN_LEN,
    SPEC_ID_RE,
    STATUSES,
    Spec,
    SpecLoadError,
    amend_lines,
    load_specs,
    relative,
    root_id,
    select,
)
from specone.state import StateData, cli_launcher, load_state, state_path

Severity = Literal["error", "warning"]

SCHEMA = "specone.validate/1"
# Pipeline order for `--from-state` (CLI-TRACE-AC03); the same order as CLI-STATE.
PIPELINE = (
    "draft",
    "spec_review",
    "approved",
    "planned",
    "implementing",
    "reviewing",
    "verifying",
    "done",
)
FROM_STATES = PIPELINE[1:]
REQUIRED_FIELDS = ("id", "title", "status", "owner")
REQUIRED_SECTIONS = ("Purpose", "Acceptance criteria", "Constraints and non-goals")
OPEN_QUESTIONS = "open questions"
GWT_KEYWORDS = ("given", "when", "then")

_LIST_MARKER_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
_EMPHASIS_RE = re.compile(r"^(?:\*\*|__)")
_KEYWORD_RE = re.compile(r"^(given|when|then|and|but)(?![A-Za-z0-9])", re.IGNORECASE)
_OPEN_BOX_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\[ \]")
_REQUIREMENT_FORM_RE = re.compile(
    r"^(?:when|while|if|where)(?![A-Za-z0-9]).*?\bthe system shall\b", re.IGNORECASE
)
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_MAX_QUOTE = 200
APP_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")  # an app name used as is


def bare_line(line: str) -> str:
    """A spec line without its white space, one list marker and leading bold markers."""
    return _EMPHASIS_RE.sub("", _LIST_MARKER_RE.sub("", line.strip(), count=1), count=1)


@dataclass(frozen=True)
class Issue:
    """One problem found by a check.

    Attributes:
        severity: `error` or `warning`.
        code: The issue code, such as `unknown_spec`.
        spec_id: The spec the issue belongs to, or None.
        file: The POSIX path relative to the project root, or None.
        line: The 1-based line, or None when there is no single line.
        message: What is wrong.
        hint: What to change.
    """

    severity: Severity
    code: str
    spec_id: str | None
    file: str | None
    line: int | None
    message: str
    hint: str

    def to_dict(self) -> dict[str, Any]:
        """Converts the issue to its JSON form.

        Returns:
            The fields in declaration order.
        """
        return asdict(self)


@dataclass
class ReadCache:
    """What one check-context has read, so each file is read once (FAST-STATUS-AC01).

    One check-context is one `validate` call or one guard (knowledge's plan
    guard also builds a CheckContext).

    A cache lives in one CheckContext, so it never outlives the call.

    Attributes:
        states: The state data, or the error it raised, per spec ID.
        scans: The test tree scans per `check_syntax` flag (filled by trace.py).
        files: The project's file list, root-relative POSIX, walked once
            (PATTERN-PATHS-AC01); None until a check needs it.
        by_id: Every loaded spec by ID, built once (AMENDED-BY-AC04); None
            until a check needs it.
    """

    states: dict[str, StateData | SpeconeError] = dataclasses.field(default_factory=dict)
    scans: dict[bool, object] = dataclasses.field(default_factory=dict)
    files: list[str] | None = None
    by_id: dict[str, Spec] | None = None

    def project_files(self, root: Path) -> list[str]:
        """Walks the project's files once and keeps them (PATTERN-PATHS-AC01).

        Args:
            root: The project root.

        Returns:
            The file list, root-relative POSIX.
        """
        if self.files is None:
            self.files = [relative(p, root) for p in walk_files(root)]
        return self.files


@dataclass(frozen=True)
class CheckContext:
    """What a check gets to work on.

    Attributes:
        project: The project.
        specs: Every loaded spec, for rules that span specs.
        selected: The specs being reported on.
        selected_ids: The ID arguments ([] means all).
        require_tests: Whether `--require-tests` was given.
        failures: Every spec file that could not be loaded (already reported
            as `read_error`), so checks can avoid follow-on issues.
        from_state: With `--require-tests --from-state <state>`, the first
            pipeline state whose specs need tests (CLI-TRACE-AC03); None for all.
        cache: What this call has read so far (FAST-STATUS-AC01).
    """

    project: Project
    specs: list[Spec]
    selected: list[Spec]
    selected_ids: list[str]
    require_tests: bool
    failures: list[SpecLoadError] = dataclasses.field(default_factory=list)
    from_state: str | None = None
    cache: ReadCache = dataclasses.field(default_factory=ReadCache, compare=False, repr=False)

    def state(self, spec: Spec, path: Path | None = None) -> StateData:
        """Reads a spec's state file once per call (FAST-STATUS-AC01).

        Args:
            spec: The spec.
            path: Its state file path, when the caller already resolved it.

        Returns:
            The state data, as `load_state` returns it.

        Raises:
            SpeconeError: When `load_state` raised it; a cached error is
                raised again on every call.
        """
        spec_id = str(spec.id)
        cached = self.cache.states.get(spec_id)
        if cached is None:
            try:
                cached = load_state(self.project, spec_id, spec=spec, path=path)
            except SpeconeError as err:
                cached = err
            self.cache.states[spec_id] = cached
        if isinstance(cached, SpeconeError):
            raise cached
        return cached


Check = Callable[[CheckContext], Iterable[Issue]]

_CHECKS: list[Check] = []


def register_check(fn: Check) -> Check:
    """Adds a check that `validate` runs after the built-in checks.

    Adding the same function twice has no effect. Usable as a decorator.

    Args:
        fn: The check.

    Returns:
        The same function.
    """
    if fn not in _CHECKS:
        _CHECKS.append(fn)
    return fn


def _error(spec: Spec, code: str, line: int | None, message: str, hint: str) -> Issue:
    """Builds an error issue for a spec file.

    Args:
        spec: The spec.
        code: The issue code.
        line: The 1-based line, or None.
        message: What is wrong.
        hint: What to change.

    Returns:
        The issue.
    """
    return Issue("error", code, spec.id, spec.rel_path, line, message, hint)


def _check_frontmatter(spec: Spec) -> list[Issue]:
    """Checks front matter, required fields, ID, folder and status (AC01).

    Args:
        spec: The spec.

    Returns:
        The issues found.
    """
    if spec.frontmatter_error is not None:
        err = spec.frontmatter_error
        return [
            _error(
                spec,
                "frontmatter_syntax",
                err.line,
                f"front matter: {err.message}",
                "Use only `key: value`, `key: [a, b]` or `key:` with `- item` lines (D0008).",
            )
        ]
    front = spec.frontmatter
    if front is None:
        return [
            _error(
                spec,
                "frontmatter_missing",
                1,
                "spec has no front matter",
                "Start the file with a `---` block holding id, title, status and owner.",
            )
        ]
    issues: list[Issue] = []
    for field in REQUIRED_FIELDS:
        if front.values.get(field) in (None, "", []):
            issues.append(
                _error(
                    spec,
                    "field_missing",
                    front.end_line,
                    f"front matter field `{field}` is missing or empty",
                    f"Add `{field}: <value>` to the front matter.",
                )
            )
    spec_id = front.values.get("id")
    if spec_id not in (None, "", []):
        id_line = front.lines.get("id")
        if not _valid_id(spec_id):
            issues.append(
                _error(
                    spec,
                    "id_format",
                    id_line,
                    f"invalid spec id {spec_id!r}",
                    "Use uppercase words joined by hyphens, 2 to 40 characters, with an "
                    "optional `.<number>` suffix, such as `LOGIN` or `CLI-VALIDATE.2` (D0010).",
                )
            )
        elif isinstance(spec_id, str) and spec.folder != spec_id.lower():
            issues.append(
                _error(
                    spec,
                    "folder_name",
                    id_line,
                    f"folder `{spec.folder}` does not match id {spec_id}",
                    f"Rename the folder to `{spec_id.lower()}`.",
                )
            )
    test = front.values.get("test")
    if "test" in front.values and not (isinstance(test, str) and test.strip()):
        issues.append(
            _error(
                spec,
                "test_invalid",
                front.lines.get("test"),
                "front matter field `test` must be one test command",
                'Write `test: "<command>"`, or remove the line to use the app\'s test command.',
            )
        )
    status = front.values.get("status")
    if status not in (None, "", []) and status not in STATUSES:
        issues.append(
            _error(
                spec,
                "status_invalid",
                front.lines.get("status"),
                f"invalid status {status!r}",
                "Use one of: " + ", ".join(STATUSES) + ".",
            )
        )
    return issues


def _valid_id(value: object) -> bool:
    """Tells whether a front matter `id` value is a valid spec ID.

    Args:
        value: The front matter value.

    Returns:
        True for a string matching `SPEC_ID_RE` whose root part has 2 to 40
        characters.
    """
    if not isinstance(value, str) or not SPEC_ID_RE.match(value):
        return False
    return SPEC_ID_MIN_LEN <= len(root_id(value)) <= SPEC_ID_MAX_LEN


def _check_sections(spec: Spec) -> list[Issue]:
    """Checks that the required sections exist (AC01).

    Args:
        spec: The spec.

    Returns:
        One issue per missing section.
    """
    return [
        _error(
            spec,
            "section_missing",
            None,
            f"section `## {name}` is missing",
            f"Add a `## {name}` section.",
        )
        for name in REQUIRED_SECTIONS
        if name.lower() not in spec.sections
    ]


def _check_acs_present(spec: Spec) -> list[Issue]:
    """Checks that the Acceptance criteria section has at least one AC (AC01).

    A spec with no AC could otherwise be approved and built with nothing to
    prove.

    Args:
        spec: The spec.

    Returns:
        One issue when the section of a spec that is not `deprecated` has no
        `### ` heading, else none.
    """
    if spec.acs or spec.status == "deprecated":
        return []  # a deprecated spec (all ACs retired) is never built
    prefix = spec.root_id if _valid_id(spec.id) else "<ID>"
    return [
        _error(
            spec,
            "acs_missing",
            spec.sections[ACCEPTANCE_CRITERIA].line,
            "the Acceptance criteria section has no AC",
            f"Add at least one `### {prefix}-AC01: <title>` with Given, When and Then.",
        )
    ]


def _check_ac_headings(spec: Spec) -> list[Issue]:
    """Checks AC headings and their prefixes (AC02).

    Args:
        spec: The spec.

    Returns:
        One issue per bad heading.
    """
    issues: list[Issue] = []
    expected = spec.root_id if _valid_id(spec.id) else None
    for ac in spec.acs:
        if ac.id is None:
            issues.append(
                _error(
                    spec,
                    "ac_heading",
                    ac.line,
                    f"heading `### {ac.title}` in Acceptance criteria does not match "
                    "`<ID>-AC<nn>: <title>`",
                    f"Write the heading as `### {expected or '<ID>'}-AC<nn>: <title>`.",
                )
            )
        elif expected is not None and ac.id.rsplit("-AC", 1)[0] != expected:
            issues.append(
                _error(
                    spec,
                    "ac_prefix",
                    ac.line,
                    f"{ac.id} does not start with the spec root ID {expected}",
                    f"Rename it to `{expected}-AC<nn>`.",
                )
            )
    return issues


def _gwt_keywords(ac: AC) -> set[str]:
    """Finds the Given, When and Then keywords in an AC body (AC03).

    Each line loses its whitespace, one list marker and leading bold markers;
    And and But lines count as the previous keyword.

    Args:
        ac: The AC.

    Returns:
        The keywords found, lower-cased.
    """
    found: set[str] = set()
    previous: str | None = None
    for _, line in ac.body:
        text = bare_line(line)
        match = _KEYWORD_RE.match(text)
        if not match:
            continue
        keyword = match.group(1).lower()
        if keyword in ("and", "but"):
            if previous is None:
                continue
            keyword = previous
        found.add(keyword)
        previous = keyword
    return found


def _check_gwt(spec: Spec) -> list[Issue]:
    """Checks that every AC has Given, When and Then lines (AC03).

    Args:
        spec: The spec.

    Returns:
        One issue per AC that lacks a keyword.
    """
    issues: list[Issue] = []
    for ac in spec.acs:
        if ac.id is None:
            continue
        found = _gwt_keywords(ac)
        missing = [word.capitalize() for word in GWT_KEYWORDS if word not in found]
        if missing:
            issues.append(
                _error(
                    spec,
                    "gwt_missing",
                    ac.line,
                    f"{ac.id} has no " + ", ".join(missing) + " line",
                    "Add " + ", ".join(f"a line starting with {w}" for w in missing) + ".",
                )
            )
    return issues


_PLACEHOLDER_GWT_RE = re.compile(r"^(given|when|then|and|but)\W*\.\.\.\W*$", re.IGNORECASE)
_PLACEHOLDER_REQUIREMENT = "when ..., the system shall ..."


def _check_placeholders(spec: Spec) -> list[Issue]:
    """Reports text left over from the `specone new` template.

    An AC titled `<short title>`, a Given/When/Then line that is only `...`
    and the sample requirement `When ..., the system shall ...` are not real
    content, so such a spec must not pass validation (or be approved).

    Args:
        spec: The spec.

    Returns:
        One error per placeholder line.
    """
    found: list[tuple[int, str]] = []
    for ac in spec.acs:
        if "<short title>" in ac.title:
            found.append((ac.line, f"{ac.id or 'AC'} still has the title `<short title>`"))
        for number, line in ac.body:
            text = bare_line(line)
            if _PLACEHOLDER_GWT_RE.match(text.replace("**", "")):
                found.append((number, f"{ac.id or 'AC'} has a template line: {line.strip()}"))
    section = spec.sections.get("requirements")
    for number, line in section.lines if section is not None else ():
        text = _LIST_MARKER_RE.sub("", line.strip(), count=1).lower()
        if text == _PLACEHOLDER_REQUIREMENT:
            found.append((number, f"Requirements still has the template line: {line.strip()}"))
    return [
        _error(
            spec,
            "placeholder_text",
            number,
            message,
            "Replace the template text from `specone new` with the real AC or requirement.",
        )
        for number, message in found
    ]


def _requirements(spec: Spec) -> list[tuple[int, str, str]]:
    """Splits the Requirements section into requirements (REQ-WORDING-AC01).

    A requirement is one top-level list item; its following indented lines,
    nested list items included, are joined to it with one space. Other lines
    are ignored.

    Args:
        spec: The spec.

    Returns:
        Per requirement: its first line number, that line, and the joined
        text without the list marker.
    """
    section = spec.sections.get("requirements")
    found: list[tuple[int, str, list[str]]] = []
    parts: list[str] | None = None  # the open requirement's lines
    for number, line in section.lines if section is not None else ():
        if not line.strip():
            continue
        if _LIST_MARKER_RE.match(line):
            parts = [_LIST_MARKER_RE.sub("", line.strip(), count=1)]
            found.append((number, line, parts))
        elif line[0].isspace() and parts is not None:
            parts.append(line.strip())
        else:
            parts = None
    return [(number, line, " ".join(parts)) for number, line, parts in found]


def _form_checked(context: CheckContext, spec: Spec) -> bool:
    """Tells whether a spec's requirements are checked for the form (REQ-WORDING-AC02).

    Only a spec with a valid ID, a `state.json` (the `legacy` test of
    `specone status`) whose state is not done or cancelled, that is neither
    generated by `specone adopt` nor deprecated, is checked.

    Args:
        context: The check context.
        spec: The spec.

    Returns:
        True when the spec is checked.
    """
    values = spec.frontmatter.values if spec.frontmatter else None
    if not _valid_id(spec.id) or spec.status == "deprecated" or generated_tool(values):
        return False
    return _live_state(context, spec)


def quote(line: str) -> str:
    r"""Makes a quoted spec line safe to print (REQ-WORDING-AC01, review F2).

    Args:
        line: The line.

    Returns:
        Its first 200 characters, followed by `...` when longer, with each
        control character written as a literal `\xNN`.
    """
    return escape(line[:_MAX_QUOTE] + "..." if len(line) > _MAX_QUOTE else line)


def escape(text: str) -> str:
    r"""Writes each control character of a text as a literal `\xNN`, with no cut.

    Args:
        text: The text.

    Returns:
        The text, safe to print (STACK-DRIFT review).
    """
    return _CONTROL_RE.sub(lambda m: f"\\x{ord(m.group()):02x}", text)


def shell_arg(name: str) -> str:
    """Returns a name fit for a suggested shell command (review F21, CWE-78).

    Args:
        name: The name, for example an app name.

    Returns:
        The name as is when it matches `APP_NAME_RE`, else shell-quoted and escaped.
    """
    return name if APP_NAME_RE.match(name) else escape(shlex.quote(name))


def _check_requirement_form(context: CheckContext, spec: Spec) -> list[Issue]:
    """Warns about requirements not in the standard form (REQ-WORDING-AC01).

    Args:
        context: The check context.
        spec: The spec.

    Returns:
        One `requirement_form` warning per requirement not in the form.
    """
    if not _form_checked(context, spec):
        return []
    return [
        Issue(
            "warning",
            "requirement_form",
            spec.id,
            spec.rel_path,
            number,
            f"requirement not in the standard form: {quote(line.strip())}",
            'Write it as "When/While/If/Where <trigger>, the system shall <response>."',
        )
        for number, line, text in _requirements(spec)
        if not _REQUIREMENT_FORM_RE.match(_EMPHASIS_RE.sub("", text, count=1))
    ]


def _in_progress(context: CheckContext, spec: Spec) -> bool:
    """Tells whether a spec is neither done nor cancelled (FIX-DEPS-INIT-AC06).

    A spec with no `state.json` counts as in progress; one whose state
    cannot be read does not.
    """
    try:
        path = state_path(context.project, str(spec.id), spec=spec)
        return not path.exists() or context.state(spec, path)["state"] not in (
            "done",
            "cancelled",
        )
    except SpeconeError:
        return False  # a symlink or a bad state file: the state is unknown


def _live_state(context: CheckContext, spec: Spec) -> bool:
    """Tells whether a spec has a `state.json` whose state is not done or cancelled.

    The in-progress rule of REQ-WORDING, shared with AMENDED-BY-AC04: a spec
    with no `state.json` (a legacy spec, as `specone status` tests it), or
    one whose state cannot be read, is not in progress.
    """
    try:
        # Resolved once and passed on (REQ-WORDING F3).
        path = state_path(context.project, str(spec.id), spec=spec)
        if not path.exists():
            return False
        return context.state(spec, path)["state"] not in ("done", "cancelled")
    except SpeconeError:
        return False  # a symlink or a bad state file: the state is unknown


def _check_amend_lines(context: CheckContext, spec: Spec) -> list[Issue]:
    """Warns about an amend line from a spec in progress that names no AC (AMENDED-BY-AC04).

    Args:
        context: The check context.
        spec: The amended spec.

    Returns:
        One `amend_line_no_ac` warning per such History line.
    """
    if not _valid_id(spec.id):
        return []
    if context.cache.by_id is None:
        context.cache.by_id = {o.id: o for o in context.specs if o.id is not None}
    by_id = context.cache.by_id
    root = root_id(str(spec.id))
    first = next((ac.id for ac in spec.acs if ac.id is not None), f"{root}-AC01")
    return [
        Issue(
            "warning",
            "amend_line_no_ac",
            spec.id,
            spec.rel_path,
            amend.line,
            f"History line amended by {', '.join(amend.sources)} names no AC of {spec.id}",
            f"Name the ACs it changes, such as `{first}`, or write `no AC changed`.",
        )
        for amend in amend_lines(spec, by_id)
        if not amend.acs
        and not amend.no_ac_changed
        and any(_live_state(context, by_id[source]) for source in amend.source_specs)
    ]


EARLY_STATES = ("draft", "spec_review", "approved")


def _check_spec_test_same(context: CheckContext, spec: Spec) -> list[Issue]:
    """Warns about a spec `test` that the app's `check` already runs (AGENT-LOOP-AC05).

    Args:
        context: The check context.
        spec: The spec.

    Returns:
        One `spec_test_same_as_app` warning for a spec in `draft`,
        `spec_review` or `approved` whose `test` equals its app's `test` while
        the app sets `check`; else nothing.
    """
    if not spec_test_in_check(context.project, spec):
        return []
    try:
        path = state_path(context.project, str(spec.id), spec=spec)
        if not path.exists() or context.state(spec, path)["state"] not in EARLY_STATES:
            return []
    except SpeconeError:
        return []  # a symlink or a bad state file: the state is unknown
    return [
        Issue(
            "warning",
            "spec_test_same_as_app",
            spec.id,
            spec.rel_path,
            None,
            "the front matter `test` equals the app's test, which `check` already runs; "
            "remove it or narrow it",
            "Remove `test:` from the front matter, or set it to only this spec's tests.",
        )
    ]


def _check_multi_app(context: CheckContext, spec: Spec) -> list[Issue]:
    """Warns that only the first app's tests run for a spec naming two apps (FIX-DEPS-INIT-AC06).

    Args:
        context: The check context.
        spec: The spec.

    Returns:
        One `multi_app_tests` warning for a spec in progress whose `app` lists
        two or more apps and that sets no spec-level `test`.
    """
    names = spec.list_field("app")
    if len(names) < 2 or spec_test(spec) or not _in_progress(context, spec):
        return []
    app = app_for(context.project, spec)
    first = str(app.get("name")) if app else names[0]
    others = ", ".join(name for name in names if name != first)
    tested = app is not None and bool(str(app.get("test") or "").strip())
    message = (
        f"tests run for app {first} only; not for {others}; set a spec-level test"
        if tested
        else f"no app's tests run: app {first} has no test; not for {others} either; "
        "set a spec-level test"
    )
    return [
        Issue(
            "warning",
            "multi_app_tests",
            spec.id,
            spec.rel_path,
            None,
            escape(message),
            "Add `test:` to the spec front matter to run tests that cover every app.",
        )
    ]


def _check_open_questions(spec: Spec) -> list[Issue]:
    """Reports unchecked boxes under Open questions (AC04).

    Args:
        spec: The spec.

    Returns:
        Errors for an active spec, warnings for a draft, nothing otherwise.
    """
    section = spec.sections.get(OPEN_QUESTIONS)
    severity: Severity
    if spec.status == "active":
        severity = "error"
    elif spec.status == "draft":
        severity = "warning"
    else:
        return []
    if section is None:
        return []
    return [
        Issue(
            severity,
            "open_question",
            spec.id,
            spec.rel_path,
            number,
            f"open question: {line.strip()}",
            "Answer the question and tick it (`- [x]`), or remove it.",
        )
        for number, line in section.lines
        if _OPEN_BOX_RE.match(line)
    ]


def _check_duplicates(specs: list[Spec], selected: list[Spec]) -> list[Issue]:
    """Reports AC IDs used more than once, across all specs (AC02).

    Args:
        specs: Every loaded spec.
        selected: The specs being reported on.

    Returns:
        One issue per duplicate ID that has a location in a selected spec.
    """
    locations: dict[str, list[tuple[Spec, int]]] = {}
    for spec in specs:
        for ac in spec.acs:
            if ac.id is not None:
                locations.setdefault(ac.id, []).append((spec, ac.line))
    chosen = {id(spec) for spec in selected}
    issues: list[Issue] = []
    for ac_id, places in locations.items():
        if len(places) < 2 or not any(id(spec) in chosen for spec, _ in places):
            continue
        first, first_line = places[0]
        where = ", ".join(f"{spec.rel_path}:{line}" for spec, line in places)
        issues.append(
            _error(
                first,
                "ac_duplicate",
                first_line,
                f"{ac_id} is used {len(places)} times: {where}",
                "Give each AC a unique ID; never reuse an AC number.",
            )
        )
    return issues


def _check_secrets(project: Project) -> list[Issue]:
    """Checks `[secrets] files` (SECRET-LIST-AC05).

    Args:
        project: The project.

    Returns:
        A `secrets_config_invalid` error naming the first bad entry, and one
        `secrets_entry_ignored` warning per entry that would hide specone's
        own files.
    """
    rules = parse_rules(project.config, project.root)
    issues: list[Issue] = []
    if rules.error is not None:
        issues.append(
            Issue(
                "error",
                "secrets_config_invalid",
                None,
                CONFIG_FILE,
                None,
                rules.error,
                "Fix that entry in `[secrets] files`; until then no `!` entry applies, "
                "while the built-in list and the other adding entries still do.",
            )
        )
    issues.extend(
        Issue(
            "warning",
            "secrets_entry_ignored",
            None,
            CONFIG_FILE,
            None,
            ignored_message(entry),
            "Narrow the entry so it names only your secret files.",
        )
        for entry in rules.ignored
    )
    return issues


def _read_error(failure: SpecLoadError) -> Issue:
    """Builds the issue for a spec that could not be read (AC05).

    Args:
        failure: The load failure.

    Returns:
        The issue.
    """
    return Issue(
        "error",
        "read_error",
        None,
        failure.rel_path,
        None,
        f"cannot read spec: {failure.message}",
        "Save the file as UTF-8 and make sure it is readable.",
    )


def _sort_key(issue: Issue) -> tuple[str, int, str, str]:
    """Returns the sort key of an issue.

    Args:
        issue: The issue.

    Returns:
        (file, line, code, message), with "" and 0 for missing values.
    """
    return (issue.file or "", issue.line or 0, issue.code, issue.message)


_providers_loaded = False


def _load_check_providers() -> None:
    """Imports, once, every module that adds checks, so `_CHECKS` is complete.

    The CLI loads only the running command's module (FAST-START-AC01); the
    modules found by their `register_check` calls are imported here, lazily,
    so this module still never imports them at load time.
    """
    global _providers_loaded
    if _providers_loaded:
        return
    providers = [n for n in modules_calling("register_check") if n != "validate"]
    if not providers:
        # No source to search (for example a sourceless install): load every
        # command module, so no check is ever skipped (review F1).
        import_command_modules()
    for name in providers:
        import_module(f"specone.{name}")
    _providers_loaded = True


def validate(
    project: Project,
    ids: Sequence[str],
    *,
    require_tests: bool = False,
    from_state: str | None = None,
) -> tuple[list[Issue], int]:
    """Runs every check on the project's specs.

    Args:
        project: The project.
        ids: The ID arguments; empty checks every spec.
        require_tests: Whether `--require-tests` was given.
        from_state: The `--from-state` value, or None.

    Returns:
        The issues, sorted by file, line, code and message, and the number of
        specs checked (selected specs plus selected files that failed to load).
    """
    _load_check_providers()
    specs, failures = load_specs(project)
    selected, selected_failures, unknown = select(specs, failures, ids)
    issues: list[Issue] = []
    if not specs and not failures:
        issues.append(
            Issue(
                "warning",
                "no_specs",
                None,
                relative(project.specs_dir, project.root),
                None,
                "no specs found",
                f"Create one with {skill_ref(project, 'spec')} "
                f'(or `{cli_launcher(project)} new <ID> --title "<title>"`), '
                "or fix `specs_dir` in .specone/config.toml.",
            )
        )
    issues.extend(_read_error(failure) for failure in selected_failures)
    context = CheckContext(
        project, specs, selected, list(ids), require_tests, list(failures), from_state
    )
    for spec in selected:
        issues.extend(_check_frontmatter(spec))
        issues.extend(_check_sections(spec))
        if ACCEPTANCE_CRITERIA in spec.sections:
            issues.extend(_check_acs_present(spec))
            issues.extend(_check_ac_headings(spec))
            issues.extend(_check_gwt(spec))
        issues.extend(_check_placeholders(spec))
        issues.extend(_check_open_questions(spec))
        issues.extend(_check_requirement_form(context, spec))
        issues.extend(_check_multi_app(context, spec))
        issues.extend(_check_spec_test_same(context, spec))
        issues.extend(_check_amend_lines(context, spec))
    issues.extend(_check_duplicates(specs, selected))
    issues.extend(_check_secrets(project))
    known_ids = ", ".join(sorted(s.id for s in specs if s.id is not None)) or "none"
    issues.extend(
        Issue(
            "error",
            "unknown_spec",
            arg,
            None,
            None,
            f"unknown spec: {arg}; known IDs: {known_ids}",
            "Use a spec ID or folder name from `specs_dir`.",
        )
        for arg in unknown
    )
    for check in list(_CHECKS):
        issues.extend(check(context))
    # A check may raise an issue to an error that another check reports as a
    # warning (CLI-APPROVE-AC03 untested_ac); report it once, as the error.
    errors = {(i.code, i.file, i.line) for i in issues if i.severity == "error"}
    issues = [i for i in issues if i.severity == "error" or (i.code, i.file, i.line) not in errors]
    issues.sort(key=_sort_key)
    return issues, len(selected) + len(selected_failures)


def _text_report(issues: list[Issue], counts: dict[str, int]) -> str:
    """Formats the report for people.

    Args:
        issues: The sorted issues.
        counts: The `counts` payload field.

    Returns:
        One `file:line: severity code: message` line per issue with its hint,
        then a summary line.
    """
    lines: list[str] = []
    for issue in issues:
        where = issue.file or issue.spec_id or "specone"
        if issue.line is not None:
            where = f"{where}:{issue.line}"
        lines.append(f"{where}: {issue.severity} {issue.code}: {issue.message}")
        lines.append(f"  hint: {issue.hint}")
    lines.append(
        f"{counts['errors']} error(s), {counts['warnings']} warning(s) in {counts['specs']} spec(s)"
    )
    return "\n".join(lines)


def register(subparsers: Subparsers) -> None:
    """Registers `specone validate [ids...] [--require-tests]`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(
        subparsers,
        "validate",
        "check specs, plans and knowledge sources; with --require-tests, also AC tests",
    )
    parser.add_argument("ids", nargs="*", metavar="ID", help="spec IDs or folder names")
    parser.add_argument(
        "--require-tests",
        action="store_true",
        help="report acceptance criteria without tests as errors",
    )
    parser.add_argument(
        "--from-state",
        choices=FROM_STATES,
        default=None,
        help="with --require-tests: errors only for specs in this state or later "
        "(for CI while draft specs exist)",
    )
    parser.set_defaults(run=run)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone validate`.

    Args:
        args: Parsed arguments (`ids`, `require_tests`).
        project: The project.

    Returns:
        The `specone.validate/1` result; exit 1 when any error was found.
    """
    if args.from_state is not None and not args.require_tests:
        raise UsageError("--from-state needs --require-tests")
    from specone.stack.detect import apps_from_config  # lazy: stack imports this module

    apps_from_config(project.config)  # a bad [[apps]] entry exits 1 (FIX-DEPS-INIT-AC05)
    issues, checked = validate(
        project,
        list(args.ids),
        require_tests=bool(args.require_tests),
        from_state=args.from_state,
    )
    errors = sum(1 for issue in issues if issue.severity == "error")
    counts = {"errors": errors, "warnings": len(issues) - errors, "specs": checked}
    data: dict[str, Any] = {"issues": [issue.to_dict() for issue in issues], "counts": counts}
    return Result(SCHEMA, data, 1 if errors else 0, _text_report(issues, counts))
