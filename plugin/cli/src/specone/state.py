"""Pipeline state machine and `specone state` (spec: CLI-STATE).

Owns the state file `<specs_dir>/<spec folder>/state.json` (D0045), the
transition table, the lock (in the local `.specone/state/` folder), the
atomic write and `apply_move`, the one function every move goes through.
Guards that need other modules (approval, findings, plan, red/green, done)
are registered with `register_guard` by those modules at import time;
this module never imports them.
"""

from __future__ import annotations

import argparse
import contextlib
import itertools
import json
import math
import os
import sys
import time
from collections.abc import Callable, Collection, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from specone import secrets
from specone.command import (
    Result,
    SpeconeError,
    Subparsers,
    UsageError,
    add_command,
    global_flags,
    import_command_modules,
)
from specone.project import Project, skill_ref
from specone.secrets import is_regular_file, read_bounded, read_text_bounded
from specone.spec import (
    MAX_SPEC_BYTES,
    SPEC_ID_RE,
    Spec,
    SpecLoadError,
    decode_text,
    load_specs,
    parse_spec,
    relative,
    select,
)

STATE_DIR = Path(".specone") / "state"
STATE_FILE = "state.json"
SCHEMA_VERSION = 1
STATES = (
    "draft",
    "spec_review",
    "approved",
    "planned",
    "implementing",
    "reviewing",
    "verifying",
    "done",
    "blocked",
    "cancelled",
)
ACTIVE = frozenset(STATES) - {"blocked", "cancelled", "done"}

CANCELLED_CLI = 'specone new <NEW-ID> --title "<title>"'
LANES = ("full", "quick")
_PIPELINE = (
    "draft",
    "spec_review",
    "approved",
    "planned",
    "implementing",
    "reviewing",
    "verifying",
    "done",
)
FORWARD: frozenset[tuple[str, str]] = frozenset(itertools.pairwise(_PIPELINE))
QUICK_FORWARD: frozenset[tuple[str, str]] = frozenset(
    {("approved", "implementing"), ("implementing", "verifying")}
)
BACKWARD: frozenset[tuple[str, str]] = frozenset(
    {("spec_review", "draft")}
    | {
        (s, "spec_review")
        for s in ("approved", "planned", "implementing", "reviewing", "verifying")
    }
    | {("reviewing", "implementing"), ("verifying", "implementing")}
    | {("implementing", "planned"), ("done", "draft")}
)
QUICK_BACKWARD: frozenset[tuple[str, str]] = frozenset(
    {("implementing", "approved"), ("verifying", "approved")}
)

AMEND_PATH: frozenset[tuple[str, str]] = frozenset({("approved", "verifying")})

StateData = dict[str, Any]


@dataclass(frozen=True)
class Refusal:
    "."







    code: str
    message: str
    forceable: bool

    def to_dict(self) -> dict[str, Any]:
        "."




        return {"code": self.code, "message": self.message, "forceable": self.forceable}


@dataclass(frozen=True)
class Move:
    "."










    project: Project
    spec: Spec
    state: StateData
    frm: str
    to: str
    via: str


Guard = Callable[[Move], Iterable[Refusal]]
_GUARDS: list[Guard] = []


def register_guard(fn: Guard) -> Guard:
    "."







    if fn not in _GUARDS:
        _GUARDS.append(fn)
    return fn


@dataclass(frozen=True)
class MoveResult:
    "."















    moved: bool
    frm: str
    to: str
    rework: bool
    forced: bool
    refusals: list[Refusal] = field(default_factory=list)
    allowed: list[str] = field(default_factory=list)
    state: StateData = field(default_factory=dict)
    no_behavior_change: bool = False


def now_iso() -> str:
    "."




    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def approve_hint(spec_id: str, purpose: str = "") -> str:
    "."









    return f'`specone approve {spec_id}`{purpose} (`--by "<name>"` for another name)'


LAUNCHER = ".specone/bin/specone"


def cli_launcher(project: Project) -> str:
    "."












    if not (project.root / LAUNCHER).is_file():
        return "specone"
    try:
        depth = len(Path.cwd().resolve().relative_to(project.root.resolve()).parts)
    except (OSError, ValueError):
        depth = 0
    return "../" * depth + LAUNCHER


def find_spec(
    project: Project,
    arg: str,
    loaded: tuple[list[Spec], list[SpecLoadError]] | None = None,
) -> Spec:
    "."
















    specs, failures = loaded if loaded is not None else load_specs(project)
    found, broken, _unknown = select(specs, failures, [arg])
    if found:
        spec = found[0]
        if spec.id is None:
            raise SpeconeError(f"spec {spec.rel_path} has no id")
        try:
            check_id(spec.id)
        except SpeconeError as err:
            raise SpeconeError(f"{spec.rel_path}: {err}") from err
        _refuse_duplicate(project, spec, specs)
        return spec
    if broken:
        raise SpeconeError(f"cannot read {broken[0].rel_path}: {broken[0].message}")
    known = ", ".join(sorted(s.id for s in specs if s.id is not None)) or "none"
    raise SpeconeError(f"unknown spec: {arg}; known IDs: {known}")


def spec_warnings(
    project: Project, specs: list[Spec], failures: list[SpecLoadError]
) -> tuple[list[Spec], list[dict[str, Any]]]:
    "."











    broken = [(failure.rel_path, failure.message) for failure in failures]
    good: list[Spec] = []
    for spec in specs:
        if spec.id is None:
            broken.append((spec.rel_path, "no id"))
        elif not SPEC_ID_RE.fullmatch(spec.id):
            broken.append((spec.rel_path, f"invalid spec id {spec.id!r}"))
        else:
            good.append(spec)
    warnings: list[dict[str, Any]] = [
        {"code": "spec_unreadable", "file": rel, "message": f"{cause}; run specone validate"}
        for rel, cause in sorted(broken)
    ]
    by_id: dict[str, list[Spec]] = {}
    for spec in good:
        by_id.setdefault(cast(str, spec.id), []).append(spec)
    for spec_id, same in sorted(by_id.items()):
        if len(same) > 1:
            folders = [relative(s.path.parent, project.root) for s in same]
            message = (
                f"spec ID {spec_id} is in more than one spec: {', '.join(folders)}; "
                "give each a unique id"
            )
            warnings.append({"code": "spec_id_duplicate", "folders": folders, "message": message})
    return good, warnings


def warning_lines(warnings: list[dict[str, Any]]) -> list[str]:
    "."



    from specone.validate import escape

    return [
        escape(
            f"warning: {w['file']}: {w['message']}" if "file" in w else f"warning: {w['message']}"
        )
        for w in warnings
    ]


def _refuse_duplicate(project: Project, spec: Spec, specs: list[Spec]) -> None:
    "."




    same = [other for other in specs if other.id == spec.id]
    if len(same) > 1:
        folders = ", ".join(relative(other.path.parent, project.root) for other in same)
        raise SpeconeError(
            f"spec ID {spec.id} is in more than one spec: {folders}; give each a unique id"
        )


def check_id(spec_id: str) -> str:
    "."













    if not SPEC_ID_RE.fullmatch(spec_id):
        raise SpeconeError(f"invalid spec id {spec_id!r}; run specone validate")
    return spec_id


def spec_folder(project: Project, spec_id: str, *, spec: Spec | None = None) -> Path:
    "."


















    guess = project.specs_dir / check_id(spec_id).lower()
    folder = guess
    known = (
        spec is not None
        and spec.id == spec_id
        and not guess.is_symlink()
        and spec.path == guess / "spec.md"
    )
    if not known and _folder_id(project, guess) != spec_id:
        specs, _failures = load_specs(project)
        folder = next((s.path.parent for s in specs if s.id == spec_id), guess)
    if not secrets.real_path(folder).is_relative_to(secrets.real_path(project.root)):
        rel = relative(folder, project.root)
        raise SpeconeError(f"{rel} leads outside the project (a symlink)")
    return folder


def _folder_id(project: Project, folder: Path) -> str | None:
    "."
    path = folder / "spec.md"
    if folder.is_symlink() or not is_regular_file(path):
        return None
    try:
        data = read_bounded(path, MAX_SPEC_BYTES)
        return parse_spec(decode_text(data), path, project.root).id
    except (OSError, UnicodeDecodeError):
        return None


def state_path(project: Project, spec_id: str, *, spec: Spec | None = None) -> Path:
    "."












    return record_file(project, spec_id, STATE_FILE, spec=spec)


def lost_state(project: Project, spec_id: str, *, spec: Spec | None = None) -> bool:
    "."
















    if state_path(project, spec_id, spec=spec).exists():
        return False
    for name in ("metrics.json", "pr.md", "changes"):
        if record_file(project, spec_id, name, spec=spec).exists():
            return True
    sarif = record_file(project, spec_id, "review.sarif", spec=spec)
    if sarif.exists() and spec is not None:
        from specone.findings import open_blockers

        if not open_blockers(spec):
            return True
    return False


def record_file(project: Project, spec_id: str, name: str, *, spec: Spec | None = None) -> Path:
    "."
















    path = spec_folder(project, spec_id, spec=spec) / name
    if path.is_symlink():
        raise SpeconeError(f"{relative(path, project.root)} is a symlink; remove it")
    return path


def local_file(project: Project, name: str) -> Path:
    "."











    return runtime_dir(project, STATE_DIR) / name


def runtime_dir(project: Project, rel: Path) -> Path:
    "."














    path = project.root / rel
    if not secrets.real_path(path).is_relative_to(secrets.real_path(project.root)):
        raise SpeconeError(f"{rel.as_posix()} leads outside the project (a symlink); remove it")
    return path


def default_state(spec_id: str) -> StateData:
    "."







    return {
        "schema_version": SCHEMA_VERSION,
        "id": spec_id,
        "state": "draft",
        "lane": "full",
        "approval": None,
        "blocked_from": None,
        "question": None,
        "runs": [],
        "history": [],
    }


def is_baseline_only(state: StateData) -> bool:
    "."










    approval = state.get("approval")
    return (
        state.get("state") == "draft"
        and not state.get("history")
        and isinstance(approval, dict)
        and approval.get("baseline") is True
    )


def load_state(
    project: Project, spec_id: str, *, spec: Spec | None = None, path: Path | None = None
) -> StateData:
    "."
















    if path is None:
        path = state_path(project, spec_id, spec=spec)
    rel = relative(path, project.root)
    try:
        text = read_text_bounded(path)
    except FileNotFoundError:
        return default_state(spec_id)
    except secrets.TooLargeError as err:
        raise SpeconeError(too_large("state", rel)) from err
    except (OSError, UnicodeDecodeError) as err:
        raise SpeconeError(f"state file {rel}: cannot read it: {err}") from err
    try:
        data = loads_finite(text)
    except (ValueError, RecursionError) as err:
        raise SpeconeError(f"state file {rel}: not valid JSON: {err}") from err
    if not isinstance(data, dict):
        raise SpeconeError(f"state file {rel}: not a JSON object")
    version = data.get("schema_version")
    if isinstance(version, bool) or version != SCHEMA_VERSION:
        raise SpeconeError(
            f"state file {rel}: schema_version {version!r} is not supported (expected 1)"
        )
    state = {**default_state(spec_id), **data}
    if state["state"] == "po_review":
        raise SpeconeError(
            f"state file {rel}: state 'po_review' is from specone before 0.6; "
            f"run {skill_ref(project, 'init')}, or `specone init` in a terminal, "
            "to update it"
        )
    if state["state"] not in STATES:
        raise SpeconeError(f"state file {rel}: unknown state {state['state']!r}")
    if state["lane"] not in LANES:
        raise SpeconeError(f"state file {rel}: unknown lane {state['lane']!r}")
    if not isinstance(state["runs"], list) or not isinstance(state["history"], list):
        raise SpeconeError(f"state file {rel}: runs and history must be lists")
    if not all(isinstance(item, dict) for item in [*state["runs"], *state["history"]]):
        raise SpeconeError(f"state file {rel}: every runs and history item must be an object")
    return state


def _no_constant(_name: str) -> object:
    "."
    raise ValueError("a number that is not finite")


def _finite_float(text: str) -> float:
    "."
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("a number that is not finite")
    return value


def loads_finite(text: str) -> Any:
    "."





    return json.loads(text, parse_constant=_no_constant, parse_float=_finite_float)


def allowed_moves(state: StateData) -> list[str]:
    "."







    current = state["state"]
    if current == "cancelled":
        return []
    if current == "done":
        return ["draft"]
    if current == "blocked":

        origin = state.get("blocked_from")
        return [s for s in STATES if s in (origin, "spec_review") and s in ACTIVE] + ["cancelled"]
    pairs = FORWARD | BACKWARD | AMEND_PATH
    if state.get("lane") == "quick":
        pairs = pairs | QUICK_FORWARD | QUICK_BACKWARD
    targets = {to for frm, to in pairs if frm == current} | {"blocked", "cancelled"}
    return [s for s in STATES if s in targets]


def is_rework(frm: str, to: str, blocked_from: str | None = None) -> bool:
    "."











    if frm == "blocked":
        if blocked_from not in _PIPELINE or to not in _PIPELINE:
            return False
        return _PIPELINE.index(to) < _PIPELINE.index(blocked_from)
    return (frm, to) in BACKWARD or (frm, to) in QUICK_BACKWARD


@contextlib.contextmanager
def locked(path: Path, *, wait: bool = True) -> Iterator[None]:
    "."
















    lock_path = path.with_name(path.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_RDWR | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(lock_path, flags, 0o644)
    except OSError as err:
        raise SpeconeError(f"cannot open the lock file {lock_path.name}: {err}") from err
    with os.fdopen(fd, "a+b") as handle:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            mode = msvcrt.LK_LOCK if wait else msvcrt.LK_NBLCK
            while True:
                try:
                    msvcrt.locking(handle.fileno(), mode, 1)
                    break
                except OSError as err:
                    if not wait:
                        raise SpeconeError(f"the lock file {lock_path.name} is busy") from err
                    time.sleep(0.05)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
            except OSError as err:
                raise SpeconeError(f"cannot take the lock file {lock_path.name}: {err}") from err
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _read_umask() -> int:
    "."
    mask = os.umask(0)
    os.umask(mask)
    return mask





_UMASK = _read_umask()


def write_text_atomic(
    path: Path,
    text: str,
    *,
    mode: int | None = None,
    check: Callable[[], None] | None = None,
) -> None:
    "."











    import tempfile

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())

        os.chmod(tmp, 0o666 & ~_UMASK if mode is None else mode)
        if check is not None:
            check()
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise



BOUNDED_FILES = frozenset({STATE_FILE, "metrics.json"})


def too_large(kind: str, rel: str) -> str:
    "."








    return (
        f"{kind} file {rel}: too large to read (over {secrets.MAX_TEXT_BYTES:,} bytes); "
        f"restore its last committed copy with git (`git checkout -- {rel}`); "
        "agents never edit this file"
    )


def write_json_atomic(path: Path, data: object) -> None:
    "."









    text = json.dumps(data, indent=2, allow_nan=False) + "\n"
    if path.name in BOUNDED_FILES:
        size = len(text.encode("utf-8", "surrogateescape"))
        if size > secrets.MAX_TEXT_BYTES:
            raise SpeconeError(
                f"{path.parent.name}/{path.name}: the write would make it {size:,} bytes; "
                f"the limit is {secrets.MAX_TEXT_BYTES:,} bytes; nothing was written"
            )
    write_text_atomic(path, text)


def update_state(project: Project, spec_id: str, fn: Callable[[StateData], None]) -> StateData:
    "."









    path = state_path(project, spec_id)
    with locked(local_file(project, f"{spec_id}.json")):
        state = load_state(project, spec_id)
        fn(state)
        write_json_atomic(path, state)
    return state


def create_state(project: Project, spec_id: str, *, by: str) -> StateData:
    "."









    state = default_state(spec_id)
    state["history"] = [
        {
            "from": None,
            "to": "draft",
            "at": now_iso(),
            "by": by,
            "note": "created",
            "rework": False,
            "forced": False,
        }
    ]
    path = state_path(project, spec_id)
    with locked(local_file(project, f"{spec_id}.json")):
        write_json_atomic(path, state)
    return state


def apply_move(
    project: Project,
    spec: Spec,
    to: str,
    *,
    by: str,
    note: str = "",
    force: bool = False,
    question: str | None = None,
    via: str = "state",
    check_guards: bool = True,
    mutate: Callable[[StateData], None] | None = None,
    waive: Collection[str] = (),
    no_behavior_change: bool = False,
) -> MoveResult:
    "."




















    spec_id = cast(str, spec.id)
    path = state_path(project, spec_id)
    with locked(local_file(project, f"{spec_id}.json")):
        state = load_state(project, spec_id)
        frm = state["state"]
        allowed = allowed_moves(state)
        rework = is_rework(frm, to, state.get("blocked_from"))
        if to not in allowed:
            refusal = Refusal(
                "not_allowed",
                f"cannot move {spec_id} from {frm} to {to}; allowed: "
                f"{', '.join(allowed) or 'none'}",
                False,
            )
            return MoveResult(
                False, frm, to, rework, False, [refusal], allowed, state, no_behavior_change
            )
        refusals: list[Refusal] = []
        if check_guards:


            import_command_modules()
            move = Move(project, spec, state, frm, to, via)
            for guard in list(_GUARDS):
                refusals.extend(guard(move))
            refusals = [r for r in refusals if r.code not in waive]
            if no_behavior_change:
                refusals.extend(_green_refusal(project, spec, state))
            refusals.sort(key=lambda r: r.code)
            if any(not (force and r.forceable) for r in refusals):
                return MoveResult(
                    False, frm, to, rework, False, refusals, allowed, state, no_behavior_change
                )
        forced = force and bool(refusals)
        state["history"].append(
            {
                "from": frm,
                "to": to,
                "at": now_iso(),
                "by": secrets.mask_secret_values(by),
                "note": secrets.mask_secret_values(note),
                "rework": rework,
                "forced": forced,
                **({"no_behavior_change": True} if no_behavior_change else {}),
            }
        )
        state["state"] = to
        if to == "blocked":
            state["blocked_from"] = frm
            state["question"] = secrets.mask_secret_values(question)
        elif frm == "blocked":
            state["blocked_from"] = None
            state["question"] = None
        if to == "spec_review":

            approval = state.get("approval")
            if isinstance(approval, dict) and isinstance(approval.get("ac_hashes"), dict):
                state["previous_ac_hashes"] = approval["ac_hashes"]

                if "hash_version" in approval:
                    state["previous_hash_version"] = approval["hash_version"]
                else:
                    state.pop("previous_hash_version", None)
            state["approval"] = None
        if mutate is not None:
            mutate(state)
        write_json_atomic(path, state)
    return MoveResult(
        True, frm, to, rework, forced, refusals, allowed_moves(state), state, no_behavior_change
    )


def parse_time(value: object) -> datetime | None:
    "."
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def is_verify_failure(item: dict[str, Any]) -> bool:
    "."







    return (
        item.get("from") == "verifying"
        and item.get("to") == "implementing"
        and str(item.get("note") or "").startswith("verify failed:")
    )


def asked_at(project: Project, state: StateData, step: str) -> datetime | None:
    "."














    from specone.metrics import load_metrics

    asked: datetime | None = None
    for entry in load_metrics(project, str(state["id"]))["entries"]:
        if entry.get("kind") == "question" and entry.get("step") == step:
            when = parse_time(entry.get("at"))
            if when is not None and (asked is None or when > asked):
                asked = when
    return asked


def _rounds_after(
    state: StateData, cutoff: datetime | None, is_round: Callable[[dict[str, Any]], bool]
) -> int:
    "."
    history = [h for h in state.get("history", []) if isinstance(h, dict)]
    start = 0
    for index, item in enumerate(history):
        if item.get("to") == "approved":
            start = index + 1
    count = 0
    for item in history[start:]:
        if not is_round(item):
            continue
        when = parse_time(item.get("at"))
        if cutoff is not None and (when is None or when <= cutoff):
            continue
        count += 1
    return count


def _is_failed_verify_run(run: object) -> bool:
    "."
    return (
        isinstance(run, dict)
        and run.get("phase") == "verify"
        and "proven_by" not in run
        and (run.get("timed_out") is True or run.get("exit_code") != 0)
    )


def failed_verify_stays(state: StateData) -> list[tuple[int, datetime | None]]:
    "."

















    history = state.get("history", [])
    runs = [
        r
        for r in state.get("runs", [])
        if _is_failed_verify_run(r)
        and isinstance(r.get("move_index"), int)
        and not isinstance(r.get("move_index"), bool)
    ]
    bounds: list[tuple[int, int]] = []
    start = -1
    for index, item in enumerate(history):
        if not isinstance(item, dict):
            continue
        if item.get("from") == "verifying":
            bounds.append((start, index))
            start = index
        if item.get("to") == "verifying":
            start = index
    last = history[-1] if history else None
    if isinstance(last, dict) and last.get("to") == "verifying":
        bounds.append((len(history) - 1, len(history)))
    stays: list[tuple[int, datetime | None]] = []
    for begin, end in bounds:
        times = [parse_time(r.get("started_at")) for r in runs if begin < r["move_index"] <= end]
        if end < len(history) and is_verify_failure(history[end]):
            times.append(parse_time(history[end].get("at")))
        if times:
            known = [t for t in times if t is not None]
            stays.append((end, max(known) if known else None))
    return stays


def verify_rounds(project: Project, state: StateData) -> int:
    "."















    history = state.get("history", [])
    approved = max(
        (i for i, h in enumerate(history) if isinstance(h, dict) and h.get("to") == "approved"),
        default=-1,
    )
    cutoff = asked_at(project, state, "verify")
    return sum(
        1
        for end, when in failed_verify_stays(state)
        if end > approved and (cutoff is None or (when is not None and when > cutoff))
    )


REVIEW_ROUND_LIMIT = 3
"""Fix rounds of one review loop before the owner is asked (REVIEW-LOOP)."""


def review_fix_rounds(project: Project, state: StateData) -> int:
    "."















    return _rounds_after(state, asked_at(project, state, "review"), _is_review_fix)


def _is_review_fix(item: dict[str, Any]) -> bool:
    return item.get("from") == "reviewing" and item.get("to") == "implementing"


@register_guard
def _review_round_guard(move: Move) -> list[Refusal]:
    "."







    if move.frm != "reviewing" or move.to != "implementing":
        return []


    if _rounds_after(move.state, None, _is_review_fix) < REVIEW_ROUND_LIMIT:
        return []
    unread = ""
    try:
        if review_fix_rounds(move.project, move.state) < REVIEW_ROUND_LIMIT:
            return []
    except SpeconeError as exc:
        unread = f" (metrics.json cannot be read: {exc})"
    return [
        Refusal(
            "review_round_limit",
            f"the end review already sent the spec back for fixes {REVIEW_ROUND_LIMIT} "
            "rounds; ask the owner what to do and record the question with "
            f"`specone metrics add {move.spec.id} --question - --step review --json`{unread}",
            True,
        )
    ]


def shown_run(run: Any) -> Any:
    "."







    if not isinstance(run, dict):
        return run
    passed = run.get("exit_code") == 0 and run.get("matched") is True
    if not passed or run.get("timed_out"):
        return run
    return {**run, "output_tail": ""}


def state_payload(state: StateData) -> dict[str, Any]:
    "."








    shown = {key: value for key, value in state.items() if key != "schema_version"}
    runs = state["runs"]
    earlier = [{**run, "output_tail": ""} for run in runs[:-1]]
    return {**shown, "runs": [*earlier, *(shown_run(run) for run in runs[-1:])]}


def register(subparsers: Subparsers) -> None:
    "."




    parser = add_command(subparsers, "state", "read or change a spec's pipeline state")
    actions = parser.add_subparsers(dest="state_action", metavar="<action>", required=True)
    get = actions.add_parser("get", parents=[global_flags()], help="print a spec's state")
    get.add_argument("id", metavar="ID", help="spec ID or folder name")
    actions.add_parser("list", parents=[global_flags()], help="print every spec's state")
    move = actions.add_parser("set", parents=[global_flags()], help="move a spec")
    move.add_argument("id", metavar="ID", help="spec ID or folder name")
    move.add_argument("target", metavar="state", choices=STATES, help="target state")
    move.add_argument("--by", default="specone", help="who moves it (default: specone)")
    move.add_argument("--note", default="", help="why it moves (`-` reads stdin)")
    move.add_argument(
        "--question", default=None, help="the open question (blocked only; `-` reads stdin)"
    )
    move.add_argument(
        "--force",
        action="store_true",
        help="move even when refused, if every refusal is forceable (needs --note)",
    )
    move.add_argument(
        "--no-behavior-change",
        action="store_true",
        help="leave implementing after a fix that changes no behavior: waives only the "
        "red/green guard, needs a passing green run and --note",
    )

    merge = actions.add_parser(
        "merge", parents=[global_flags()], help="merge driver for state.json (git runs it)"
    )
    for name, text in (("base", "%%O"), ("ours", "%%A"), ("theirs", "%%B"), ("path", "%%P")):
        merge.add_argument(name, metavar=name.upper(), help=f"git's {text}")
    merge.set_defaults(needs_config=False, config_errors_ok=True)
    parser.set_defaults(run=run)


def run(args: argparse.Namespace, project: Project) -> Result:
    "."












    action = args.state_action
    if action == "merge":
        from specone.state_merge import run_merge

        return run_merge(args)
    if action == "list":
        specs, _failures = load_specs(project)
        entries = [state_payload(load_state(project, s.id)) for s in specs if s.id is not None]
        text = "\n".join(f"{e['id']}: {e['state']} ({e['lane']})" for e in entries)
        return Result("specone.state-list/1", {"specs": entries}, 0, text or "no specs")
    spec = find_spec(project, args.id)
    spec_id = cast(str, spec.id)
    if action == "get":
        loaded = load_state(project, spec_id)
        payload = {
            **state_payload(loaded),
            "verify_rounds": verify_rounds(project, loaded),
            "review_fix_rounds": review_fix_rounds(project, loaded),
        }
        text = f"{spec_id}: {payload['state']} ({payload['lane']})"
        if payload["state"] == "blocked":
            text += f"\nblocked from {payload['blocked_from']}: {payload['question']}"
        return Result("specone.state/1", payload, 0, text)
    return _run_set(args, project, spec)


def _run_set(args: argparse.Namespace, project: Project, spec: Spec) -> Result:
    "."













    target: str = args.target
    if target == "blocked" and not (args.question or "").strip():
        raise UsageError("moving to blocked needs --question")
    if target != "blocked" and args.question is not None:
        raise UsageError("--question is only allowed when moving to blocked")
    if args.force and not args.note.strip():
        raise UsageError("--force needs --note to say why")
    state = load_state(project, cast(str, spec.id))
    if args.no_behavior_change:
        _check_no_behavior_change(args, state)
    if state["state"] == "blocked" and target == "blocked":
        spec_id = cast(str, spec.id)
        raise UsageError(
            f"{spec_id} is already blocked; answer its question with "
            f"`specone state set {spec_id} <state> --note -`"
        )
    if state["state"] == "blocked" and not args.note.strip():

        raise UsageError("leaving blocked needs --note with the answer to the question")
    if target == "approved" and state["state"] != "blocked":

        message = f"use {approve_hint(cast(str, spec.id), ' to approve')}"
        hint = Refusal("use_approve", message, False)
        refused = MoveResult(
            False, state["state"], target, False, False, [hint], allowed_moves(state), state
        )
        return move_result(project, cast(str, spec.id), refused)
    mutate = None
    if (state["state"], target) in AMEND_PATH:
        from specone.shared_proof import amend_mutate

        mutate = amend_mutate(project, spec)
    outcome = apply_move(
        project,
        spec,
        target,
        by=args.by,
        note=args.note,
        force=args.force,
        question=args.question,
        mutate=mutate,
        waive=("red_green_missing",) if args.no_behavior_change else (),
        no_behavior_change=args.no_behavior_change,
    )
    return move_result(project, cast(str, spec.id), outcome)


def _green_refusal(project: Project, spec: Spec, state: StateData) -> list[Refusal]:
    "."




    from specone.workflow import (
        MASKED_MISMATCH,
        configured_tests,
        green_missing_note,
        green_runs,
        masked_mismatch,
    )

    note = green_missing_note(project, spec, state)
    if note is None:
        return []
    message = (
        "record a passing green run first, with every feature file committed: "
        f"`specone testrun {spec.id} --phase green` with no `--cmd` (it runs the "
        "spec-scoped or the configured test command)"
    )
    if note:
        message += f"; {note}"
    if masked_mismatch(green_runs(state), configured_tests(project, spec)):
        message += f"; {MASKED_MISMATCH}"
    return [Refusal("green_missing", message, False)]


def _check_no_behavior_change(args: argparse.Namespace, state: StateData) -> None:
    "."





    if not args.note.strip():
        raise UsageError("--no-behavior-change needs --note to say what was fixed")
    if args.force:
        raise UsageError("--no-behavior-change cannot be used with --force")
    if state["state"] != "implementing" or args.target not in ("reviewing", "verifying"):
        raise UsageError(
            "--no-behavior-change is only for the move from implementing to reviewing or verifying"
        )


def refusal_step(project: Project, spec_id: str, state: StateData) -> str | None:
    "."







    from specone import context

    data = context.next_for_spec(project, find_spec(project, spec_id), state)
    if (project.root / LAUNCHER).is_file():
        data = context.with_launcher(data, cli_launcher(project))
    if context.human_step(data):
        owner = data.get("owner_command") or ""
        return f"you run: {owner if owner.startswith('/') else data['cli_command']}"
    command = data["cli_command"] or data["command"]
    return f"next: {command}" if command else None


def move_result(project: Project, spec_id: str, outcome: MoveResult) -> Result:
    "."









    data = {
        "id": spec_id,
        "from": outcome.frm,
        "to": outcome.to,
        "moved": outcome.moved,
        "rework": outcome.rework,
        "forced": outcome.forced,
        "no_behavior_change": outcome.no_behavior_change,
        "refusals": [r.to_dict() for r in outcome.refusals],
        "allowed": outcome.allowed,
        "state": state_payload(outcome.state),
    }
    if outcome.moved:
        lines = [f"{spec_id}: {outcome.frm} -> {outcome.to}"]
        if outcome.to in ("planned", "implementing", "done", "cancelled"):
            from specone.claims import Claims

            claims = Claims(project)
            claim = claims.record(
                spec_id,
                outcome.state["history"][-1]["by"],
                finish=outcome.to in ("done", "cancelled"),
            )
            if message := claims.describe(spec_id, data, claim):
                lines.append(message)
        lines += [f"forced past: {r.message}" for r in outcome.refusals]
    else:
        lines = [f"refused: {r.message}" for r in outcome.refusals]
        not_allowed = any(r.code == "not_allowed" for r in outcome.refusals)
        if not_allowed and outcome.frm == "cancelled":
            launcher = cli_launcher(project)
            lines.append(f"next: {launcher}{CANCELLED_CLI.removeprefix('specone')}")
        elif not_allowed and (step := refusal_step(project, spec_id, outcome.state)):
            lines.append(step)
        if not not_allowed and outcome.to not in outcome.allowed:
            moves = ", ".join(outcome.allowed) or "none"
            lines.append(f"allowed moves from {outcome.frm}: {moves}")
        if (
            outcome.refusals
            and all(r.forceable for r in outcome.refusals)
            and not outcome.no_behavior_change
        ):
            lines.append("to override: add --force --note <why>")
    return Result("specone.move/1", data, 0 if outcome.moved else 1, "\n".join(lines))
