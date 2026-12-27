"""`specone owner`: the owner's own steps, with their words on stdin (spec: OWNER-COMMANDS).

The plugin skills `/specone:approve` and `/specone:waive` pass the owner's
words through a quoted heredoc, so no shell reads them. This module splits
them on whitespace, checks them, and runs the matching CLI command
(`specone approve`, `specone findings waive` with a reason type, WAIVE-ONE-AC01,
or `specone audit waive` for an advisory, WAIVER-HUMAN-AC03) through its own
parser and run function, then adds the next step of the spec it acted on
(OWNER-NEXT), in the plugin form `/specone:<name>`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from typing import cast

from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command
from specone.project import Project, load_project

# The owner's slash command per action; the guard and `specone next` name these too.
SLASH = {"approve": "/specone:approve", "waive": "/specone:waive"}
# WAIVE-ONE-AC01: the reason types, in the order the usage names them.
WAIVER_TYPES = ("false-positive", "accepted-risk", "wont-fix")
USAGES = {
    "approve": f"{SLASH['approve']} [<ID>...] [--pr <N>] [--baseline]",
    "waive": f"{SLASH['waive']} <ID> <finding>... <{'|'.join(WAIVER_TYPES)}> <reason>",
}
# WAIVER-HUMAN-AC03: `/specone:waive` also stores an advisory waiver.
ADVISORY_USAGE = f"{SLASH['waive']} <advisory ID> <reason>"
# A placeholder left in the words, such as `<reason>` or `<their reason>`.
_DELEGATED = "SPECONE_OWNER_DELEGATED"
_PLACEHOLDER_RE = re.compile(r"<[^<>\s][^<>]*>")
_WORD_RE = re.compile(r"\S+")
_ADVISORY_WAIVE_RE = re.compile(r"\s*(\S+)(?:\s+(.*))?", re.DOTALL)
# OWNER-NEXT-AC02: a step written for other tools, shown as the plugin command.
_SKILL_FORM_RE = re.compile(r"(?<![\w-])the skill specone-(\w[\w-]*)")


def register(subparsers: Subparsers) -> None:
    """Registers `specone owner approve|waive` (words on stdin).

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(
        subparsers,
        "owner",
        "run an owner step with the words on stdin (the /specone:approve and "
        "/specone:waive skills; human-only)",
        # FLOW-TRIM-AC01: run() checks the config, so --exit-zero covers that refusal.
        needs_config=False,
    )
    parser.add_argument("action", metavar="ACTION", help="approve or waive")
    parser.add_argument(
        "--exit-zero",
        action="store_true",
        help="exit 0 on a refusal and show `refused (exit <N>)` and the next step (the skills)",
    )
    parser.set_defaults(run=run)


def _bad(action: str, problem: str) -> UsageError:
    """A usage error that shows the slash command's usage (AC01); `waive` shows both forms."""
    usage = f"{USAGES['waive']} or {ADVISORY_USAGE}" if action == "waive" else USAGES[action]
    return UsageError(f"{problem}; usage: {usage}")


def _plain(action: str, word: str, what: str) -> str:
    """Checks one ID or finding word: no option, no placeholder."""
    if word.startswith("-"):
        raise _bad(action, f"unknown option {word!r}")
    if _PLACEHOLDER_RE.search(word):
        raise _bad(action, f"replace the placeholder {word!r} with the {what}")
    return word


def approve_argv(words: str) -> list[str]:
    """Builds `specone approve [<ID>...] [--pr <N>] [--baseline]` from the owner's words."""
    ids: list[str] = []
    pr: str | None = None
    baseline = False
    tokens = words.split()
    index = 0
    while index < len(tokens):
        word = tokens[index]
        if word == "--pr" and pr is None:
            if index + 1 >= len(tokens):
                raise _bad("approve", "--pr needs a pull request number")
            pr = tokens[index + 1]
            index += 2
            continue
        if word == "--baseline" and not baseline:  # LEGACY-BASELINE-AC07
            baseline = True
            index += 1
            continue
        # OWNER-COMMANDS-AC01: several IDs, as `specone approve` takes them (CLI-APPROVE-AC06).
        ids.append(_plain("approve", word, "spec ID"))
        index += 1
    argv = ["approve", *ids, *(["--baseline"] if baseline else [])]
    return argv + ([f"--pr={pr}"] if pr is not None else [])


def waive_argv(words: str, is_spec: Callable[[str], bool] = lambda _word: True) -> list[str]:
    """Builds `specone findings waive <ID> <finding>... --type <type> --reason <reason>`.

    The findings are the words between the spec ID and the first word that
    is a reason type, exactly as written (WAIVE-ONE-AC01). When the first
    word is not a spec ID but an advisory ID or a check ID, builds
    `specone audit waive <ID> --reason <reason>` (WAIVER-HUMAN-AC03,
    SECURITY-CHECKS-AC05).
    The reason is the rest of the words exactly as typed; its line breaks
    (with the spaces around them) become one space.

    Args:
        words: The owner's words.
        is_spec: Tells whether a word names a spec of the project.
    """
    from specone.audit import ADVISORY_ID_RE
    from specone.audit_checks import CHECK_ID_RE

    first = _ADVISORY_WAIVE_RE.fullmatch(words)
    if first is None:
        raise _bad("waive", "the spec ID, the findings, a reason type and a reason are needed")
    if not is_spec(_plain("waive", first.group(1), "spec ID")):
        # SECURITY-CHECKS-AC05: a check ID is waived as an advisory is.
        if not ADVISORY_ID_RE.fullmatch(first.group(1)) and not CHECK_ID_RE.fullmatch(
            first.group(1)
        ):
            raise _bad(
                "waive", f"{first.group(1)!r} is neither a spec ID, an advisory ID nor a check ID"
            )
        return ["audit", "waive", first.group(1), f"--reason={_reason(first.group(2))}"]
    found = list(_WORD_RE.finditer(words))
    kind = next((m for m in found[1:] if m.group(0) in WAIVER_TYPES), None)
    if kind is None:
        raise _bad("waive", f"name a reason type: {', '.join(WAIVER_TYPES)}")
    findings = [
        _plain("waive", m.group(0), "finding ID") for m in found[1:] if m.end() <= kind.start()
    ]
    if not findings:
        raise _bad("waive", "name at least one finding before the reason type")
    reason = _reason(words[kind.end() :])
    spec_id = found[0].group(0)
    return [
        "findings", "waive", spec_id, *findings, f"--type={kind.group(0)}", f"--reason={reason}"
    ]  # fmt: skip


def _reason(rest: str | None) -> str:
    """The typed reason with line breaks joined by one space, checked (AC01)."""
    reason = " ".join(line.strip() for line in (rest or "").splitlines() if line.strip())
    if not reason:
        raise _bad("waive", "the reason must not be empty")
    if reason.startswith("--"):  # an option such as `--reason`; "-1 day" is text
        raise _bad("waive", f"unknown option {reason.split()[0]!r}")
    if found := _PLACEHOLDER_RE.search(reason):
        raise _bad("waive", f"replace the placeholder {found.group(0)!r} with your reason")
    return reason


def accept_removed(words: str) -> UsageError:
    """The refusal of the removed `owner accept`, naming the waive command (WAIVE-ONE-AC03)."""
    typed = words.split()
    spec_id = typed[0] if typed else "<ID>"
    found = " ".join(typed[1:]) or "<finding>..."
    return UsageError(
        "this command was removed; type "
        f"`{SLASH['waive']} {spec_id} {found} accepted-risk <reason>`"
    )


BUILDERS: dict[str, Callable[[str], list[str]]] = {
    "approve": approve_argv,
    "waive": waive_argv,
}


def _parse(action: str, argv: list[str]) -> argparse.Namespace:
    """Parses argv with the CLI command's own parser, so its checks and defaults apply."""
    from specone import approve, audit, findings  # the commands' own register functions
    from specone.cli import _Parser

    parser = _Parser(prog="specone")
    subparsers = cast(Subparsers, parser.add_subparsers(dest="command", parser_class=_Parser))
    approve.register(subparsers)
    audit.register(subparsers)
    findings.register(subparsers)
    try:
        return parser.parse_args(argv)
    except UsageError as err:
        raise _bad(action, str(err)) from err


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone owner <action>`, with `--exit-zero` applied last (FLOW-TRIM-AC01).

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The owner step's result; with `--exit-zero` a refusal exits 0, its
        text followed by `refused (exit <N>)` and the next step, its payload
        by `exit_code` N.

    Raises:
        SpeconeError: A refusal without `--exit-zero`.
    """
    exit_zero = bool(getattr(args, "exit_zero", False))
    acted: list[str] = []
    try:
        if not project.has_config:
            load_project(getattr(args, "root", None))  # raises the no-config refusal
        result = _run(args, project, acted)
    except SpeconeError as err:
        if not exit_zero:
            raise
        error = {"error": str(err)}
        result = Result("specone.error/1", error, err.exit_code, f"specone: error: {err}")
    if not exit_zero or result.exit_code == 0:
        return result
    # OWNER-NEXT-AC01: a refusal shows the next step of the same spec.
    shown = _shown(_next_step(project, acted))
    lines = [result.text, f"refused (exit {result.exit_code})"]
    if shown:
        lines.append(f"Next: {shown}")
    data = {**result.data, "ok": False, "exit_code": result.exit_code}
    return Result(result.schema, data, 0, "\n".join(lines))


def _next_step(project: Project, acted: list[str]) -> dict[str, object]:
    """The next step of the first acted-on spec that shows a command (OWNER-NEXT-AC01).

    Args:
        project: The project.
        acted: The spec IDs the owner step acted on, in typed order.

    Returns:
        That spec's `specone next <ID>` step; when none shows a command (or
        none can be read), the project's step as `specone next` gives it.
    """
    from specone.context import run_next

    # UPDATE-NOTICE-AC02: only `specone next` itself checks for a newer release.
    for spec_id in acted:
        try:
            step: dict[str, object] = run_next(
                argparse.Namespace(id=spec_id, update=False), project
            ).data
        except SpeconeError:
            continue
        if _shown(step):
            return step
    project_step: dict[str, object] = run_next(
        argparse.Namespace(id=None, update=False), project
    ).data
    return project_step


def _acted_ids(data: dict[str, object]) -> list[str]:
    """The spec IDs in an inner result, in typed order (OWNER-NEXT-AC01).

    `data.results[].id` for several IDs, skipping those refused as
    `unknown_spec`; else `data.id` (the picked spec when no ID was typed).
    """
    results = data.get("results")
    if isinstance(results, list):
        ids = []
        for entry in results:
            refusals = entry.get("refusals") or []
            if any(r.get("code") == "unknown_spec" for r in refusals):
                continue
            if isinstance(entry.get("id"), str):
                ids.append(entry["id"])
        return ids
    spec_id = data.get("id")
    return [spec_id] if isinstance(spec_id, str) else []


def _typed_ids(argv: list[str]) -> list[str]:
    """The spec IDs the owner typed, from the inner argv (OWNER-NEXT-AC01)."""
    if argv[0] == "approve":
        return [word for word in argv[1:] if not word.startswith("--")]
    if argv[0] == "audit":
        return []  # WAIVER-HUMAN-AC03: an advisory waiver acts on no spec
    return [argv[2]]  # findings waive <ID> ...


def _too_old(output: str) -> bool:
    """Whether a launcher's output says it has no `owner` command (text or JSON error)."""
    return "invalid choice" in output and "owner" in output


def _shown(step: dict[str, object]) -> str | None:
    """The command of the next step shown to the owner (OWNER-COMMANDS-AC04).

    A step written for other tools (`the skill specone-<name> ...`) is shown
    as the plugin command `/specone:<name> ...` (OWNER-NEXT-AC02).
    """
    # OWNER-COMMANDS-AC04: an open blocker keeps the build command, not the waive.
    owner_step = None if step.get("action") == "fix blockers" else step.get("owner_command")
    shown = owner_step or step.get("command") or step.get("cli_command")
    return _SKILL_FORM_RE.sub(r"/specone:\1", str(shown)) if shown else None


def _run(args: argparse.Namespace, project: Project, acted: list[str]) -> Result:
    """Runs `specone owner <action>` (OWNER-COMMANDS-AC01).

    Args:
        args: The parsed arguments.
        project: The project.
        acted: Filled with the spec IDs the inner command acted on
            (OWNER-NEXT-AC01); left empty when it did not run.

    Returns:
        The CLI command's result; on success its text is followed by the next step.

    Raises:
        UsageError: For an unknown action or words the slash command does not take.
    """
    action = args.action
    if action == "accept":  # WAIVE-ONE-AC03: removed, before any launcher runs it
        raise accept_removed(sys.stdin.read())
    if action not in BUILDERS:
        usages = "; ".join(USAGES.values())
        raise UsageError(f"unknown owner action {action!r}; usage: {usages}")
    words = sys.stdin.read()
    if delegated := _delegate(project, action, words, bool(getattr(args, "json", False))):
        return delegated
    if action == "waive":  # WAIVER-HUMAN-AC03: a spec ID first, else an advisory ID
        argv = waive_argv(words, lambda word: _is_spec(project, word))
    else:
        argv = BUILDERS[action](words)
    inner = _parse(action, argv)
    try:
        result: Result = inner.run(inner, project)
    except UsageError:
        raise  # the inner command did not run: the project's step, as today
    except SpeconeError:
        acted.extend(_typed_ids(argv))  # OWNER-NEXT-AC01: a refusal with no result
        raise
    acted.extend(_acted_ids(result.data))
    if result.exit_code != 0:
        return result
    step = _next_step(project, acted)
    shown = _shown(step)
    lines = [result.text, str(step.get("reason") or "")]
    if shown:
        lines.append(f"Next: {shown}")
    return Result(result.schema, result.data, result.exit_code, "\n".join(lines))


def _is_spec(project: Project, word: str) -> bool:
    """Tells whether a word names a spec of the project, as `findings waive` finds it.

    A matching spec that cannot be read still counts, so `findings waive`
    reports it instead of the word being read as an advisory ID.
    """
    from specone.spec import load_specs, select

    specs, failures = load_specs(project)
    found, broken, _unknown = select(specs, failures, [word])
    return bool(found or broken)


def _delegate(project: Project, action: str, words: str, want_json: bool) -> Result | None:
    """Runs the owner step with the project's launcher when it exists (owner decision 2026-12-22).

    The launcher runs the specone version the project chose. A launcher whose
    specone has no `owner` command, or this process when it is the launcher's
    own run, falls back to this CLI.
    """
    launcher = project.root / ".specone" / "bin" / "specone"
    # Windows cannot start the launcher's shell script directly; this CLI runs it.
    if os.name == "nt" or os.environ.get(_DELEGATED) or not launcher.is_file():
        return None
    env = dict(os.environ, **{_DELEGATED: "1"})
    done = subprocess.run(  # noqa: S603 (fixed argv; the words go on stdin)
        [str(launcher), "owner", action, *(["--json"] if want_json else [])],
        input=words,
        capture_output=True,
        text=True,
        cwd=project.root,
        env=env,
        check=False,
    )
    if done.returncode == 2 and _too_old(done.stdout + done.stderr):
        return None
    text = (done.stdout + done.stderr).rstrip()
    if want_json:
        # OWNER-COMMANDS-AC01: the launcher's payload is the command's own, unchanged.
        try:
            payload = json.loads(done.stdout)
        except ValueError:
            payload = None
        if isinstance(payload, dict) and isinstance(payload.get("schema"), str):
            data = {k: v for k, v in payload.items() if k not in ("schema", "ok")}
            return Result(payload["schema"], data, done.returncode, text)
        # No payload from the launcher: report it as an error, never as a schema of its own.
        message = f"{launcher} printed no JSON payload" + (f": {text}" if text else "")
        return Result("specone.error/1", {"error": message}, done.returncode or 1, text)
    return Result("specone.owner/1", {"delegated": str(launcher)}, done.returncode, text)
