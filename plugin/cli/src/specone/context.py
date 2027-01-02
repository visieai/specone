"""`specone context`, `specone next` and `specone handoff` (spec: CLI-CONTEXT).

`context` and `next` only read files. `handoff` writes one Markdown file,
`.specone/state/<ID>.handoff.md`.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import Any, TypeGuard, cast

from specone.adopt import PLANS_DIR, SPECIFY_DIR, generated_tool
from specone.adopt import adopt as run_adopt
from specone.approve import changed_acs, is_stale, only_waiting, open_questions
from specone.branch import is_fix
from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command
from specone.findings import open_blockers
from specone.frontmatter import FrontMatterError, parse_frontmatter
from specone.knowledge import is_patterns_file, matching_patterns
from specone.owner import SLASH
from specone.project import Project, app_for, skill_ref, spec_test_in_check
from specone.secrets import (
    COMMIT_RE,
    git,
    git_text,
    in_git_tree,
    is_regular_file,
    is_secret,
    read_bounded,
    read_only,
    walk_files,
)
from specone.spec import Spec, SpecLoadError, amended_by, load_specs, relative
from specone.state import (
    ACTIVE,
    CANCELLED_CLI,
    LAUNCHER,
    STATE_DIR,
    StateData,
    allowed_moves,
    cli_launcher,
    find_spec,
    is_baseline_only,
    load_state,
    locked,
    lost_state,
    now_iso,
    review_fix_rounds,
    runtime_dir,
    shown_run,
    spec_warnings,
    state_path,
    verify_rounds,
    warning_lines,
    write_text_atomic,
)
from specone.tools import not_feature_file, not_proof_file
from specone.trace import (
    DEFAULT_TEST_GLOBS,
    Glob,
    compile_glob,
    globs_overlap,
    is_test_file,
    scan_tests,
)
from specone.upgrade import migrate
from specone.validate import escape, shell_arg
from specone.workflow import (
    DIRTY_OTHER_TREE,
    DIRTY_UNKNOWN,
    Design,
    Task,
    app_check,
    config_int,
    load_design,
    plan_missing_acs,
    review_at_head,
    verify_passed,
    with_committed_tasks,
)

CONTEXT_SCHEMA = "specone.context/1"
CONTEXT_BRIEF_SCHEMA = "specone.context-brief/1"
NEXT_SCHEMA = "specone.next/1"
HANDOFF_SCHEMA = "specone.handoff/1"
DEFAULT_MAX_CONTEXT_TOKENS = 40000
DEFAULT_COMMON_PATH = ".specone/knowledge/common"
APPS_KNOWLEDGE_PATH = Path(".specone") / "knowledge" / "apps"
MODULES_DIR = "modules"



ROLE_KNOWLEDGE: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "plan": (("stack.md", "architecture.md", "conventions.md"), ()),
    "test": (("stack.md", "conventions.md"), ()),
    "implement": (("stack.md", "conventions.md"), ("lessons.md",)),
    "review": (("stack.md", "conventions.md"), ()),
}
MAX_FILE_BYTES = 1_000_000
IN_PROGRESS = ("planned", "implementing", "reviewing", "verifying")
_SAFE_ARG_RE = re.compile(r"^[A-Za-z0-9_./-]+$")
_BACKTICK_RE = re.compile(r"`([^`\s]+)`")


def tokens(text: str) -> int:
    "."







    return (len(text) + 3) // 4


def _inside(project: Project, path: Path) -> bool:
    "."








    try:
        return path.resolve().is_relative_to(project.root)
    except OSError:
        return False


def file_tokens(project: Project, path: Path, *, text: str | None = None) -> dict[str, Any] | None:
    "."















    full = path if path.is_absolute() else project.root / path
    if text is None:
        text = read_text(project, full)
    elif is_secret(full) or not _inside(project, full) or not is_regular_file(full):
        return None
    if text is None:
        return None
    return {"path": relative(full, project.root), "tokens": tokens(text)}


def read_text(project: Project, full: Path) -> str | None:
    "."









    if is_secret(full) or not _inside(project, full) or not is_regular_file(full):
        return None
    try:
        data = read_bounded(full, MAX_FILE_BYTES)[:MAX_FILE_BYTES]
    except OSError:
        return None
    return data.decode("utf-8", errors="replace")


STACK_DEPS = "stack-deps.md"


def _md_files(project: Project, folder: Path, skip: str | None = None) -> list[dict[str, Any]]:
    "."









    if not folder.is_dir() or not _inside(project, folder):
        return []

    paths = (p for p in walk_files(folder) if p.suffix == ".md" and p.name != STACK_DEPS)
    if skip is not None:
        paths = (p for p in paths if p.relative_to(folder).parts[0] != skip)
    rows = (file_tokens(project, p) for p in paths)
    return [row for row in rows if row is not None]


def knowledge_mode(project: Project) -> str:
    "."
    from specone import init

    return init.knowledge_mode(None, project.config)


def _module_globs(text: str) -> list[Glob] | None:
    "."








    try:
        front = parse_frontmatter(text)
    except FrontMatterError:
        return None
    paths = front.values.get("paths") if front else None
    if not isinstance(paths, list) or not paths:
        return None
    for entry in paths:
        posix = PurePosixPath(entry)
        if not entry or posix.is_absolute() or ".." in posix.parts:
            return None
    return [compile_glob(entry) for entry in paths]


def _folder_glob(project: Project, entry: str) -> str:
    "."




    if entry.endswith("/"):
        return f"{entry}**"
    full = project.root / entry
    if not any(c in entry for c in "*?[") and _inside(project, full) and full.is_dir():
        return f"{entry}/**"
    return entry


def module_files(
    project: Project, app: str, spec: Spec
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    "."











    entries = spec.list_field("code") + spec.list_field("tests")
    spec_globs = [compile_glob(_folder_glob(project, e)) for e in entries if e]
    return matching_modules(project, app, spec_globs)


def matching_modules(
    project: Project, app: str, wanted: list[Glob]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    "."










    spec_globs = wanted
    folder = project.root / APPS_KNOWLEDGE_PATH / app / MODULES_DIR
    if not spec_globs or not folder.is_dir() or not _inside(project, folder):
        return [], []
    rows: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    for path in walk_files(folder):
        if path.suffix != ".md":
            continue
        try:
            text = read_bounded(path, MAX_FILE_BYTES).decode("utf-8", errors="replace")
        except OSError:
            continue
        rel = relative(path, project.root)
        globs = _module_globs(text)
        if globs is None:
            message = f"{rel} has no valid `paths` list in its front matter; not loaded"
            warnings.append({"code": "module_paths_invalid", "file": rel, "message": message})
            continue
        if any(globs_overlap(m, s) for m in globs for s in spec_globs):
            row = file_tokens(project, path)
            if row is not None:
                rows.append(row)
    return rows, warnings


def _common_path(project: Project) -> str:
    "."
    table = project.config.get("knowledge")
    common = table.get("common_path") if isinstance(table, dict) else None
    return common if isinstance(common, str) else DEFAULT_COMMON_PATH


def _valid_app(app: str | None) -> TypeGuard[str]:
    "."
    return bool(app) and "/" not in str(app) and "\\" not in str(app) and app not in (".", "..")


def knowledge_folders(app: str | None) -> list[str]:
    "."







    return [(APPS_KNOWLEDGE_PATH / app).as_posix()] if _valid_app(app) else []


def knowledge_files(
    project: Project, app: str | None, spec: Spec | None = None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    "."












    table = project.config.get("knowledge")
    rows = _md_files(project, project.root / _common_path(project))
    warnings: list[dict[str, Any]] = []
    mode = table.get("mode") if isinstance(table, dict) else None
    if mode is not None and mode not in ("common", "apps"):
        message = (
            f"[knowledge] mode {mode!r} in .specone/config.toml is not common or apps; "
            "treated as common, so no module files are loaded"
        )
        warnings.append(
            {"code": "knowledge_mode_invalid", "file": ".specone/config.toml", "message": message}
        )
    if _valid_app(app):
        rows += _md_files(project, project.root / APPS_KNOWLEDGE_PATH / app, skip=MODULES_DIR)
        if spec is not None and knowledge_mode(project) == "apps":
            modules, module_warnings = module_files(project, app, spec)
            rows += modules
            warnings += module_warnings
    budget = table.get("file_token_budget") if isinstance(table, dict) else None
    budget = budget if isinstance(budget, int) and not isinstance(budget, bool) else 1500

    folders = [*knowledge_folders(app), PurePosixPath(_common_path(project)).as_posix()]
    for row in rows:
        if row is None or is_patterns_file(str(row["path"]), folders):
            continue
        if row["tokens"] > budget:
            message = (
                f"{row['path']} is {row['tokens']} tokens, over [knowledge] "
                f"file_token_budget = {budget}; shorten it"
            )
            warnings.append({"code": "file_over_budget", "file": row["path"], "message": message})
    return sorted(_dedupe(rows), key=lambda row: str(row["path"])), warnings


def _dedupe(rows: Iterable[dict[str, Any] | None]) -> list[dict[str, Any]]:
    "."







    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for row in rows:
        if row is not None and row["path"] not in seen:
            seen.add(row["path"])
            out.append(row)
    return out


def _app_entry(project: Project, spec: Spec) -> dict[str, Any] | None:
    "."









    app = app_for(project, spec)
    if app is None:
        return None

    def text(key: str, default: str | None = None) -> str | None:
        value = app.get(key)
        return value if isinstance(value, str) else default

    return {
        "name": text("name", ""),
        "path": text("path", "."),
        "test": text("test"),
        "lint": text("lint"),
        "typecheck": text("typecheck"),
        "check": app_check(project, spec),
        "spec_test_in_check": spec_test_in_check(project, spec),
    }


TEST_FOLDER_NAMES = frozenset({"tests", "test", "__tests__"})
HELPER_SKIPPED = frozenset({"node_modules", ".venv", "__pycache__"})


NAMED_TEST_GLOBS = [compile_glob(g) for g in DEFAULT_TEST_GLOBS if g != "**/tests/**/*.py"]




CODE_SUFFIXES = frozenset({".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".sh"})


def _test_helpers(project: Project, app_path: str, test_files: set[str]) -> list[str]:
    "."












    top = project.root if app_path in ("", ".") else project.root / app_path
    if not top.is_dir() or not _inside(project, top):
        return []
    found: list[str] = []
    for path in walk_files(top):
        rel = relative(path, project.root)
        parts = PurePosixPath(rel).parts
        if is_secret(path) or any(part in HELPER_SKIPPED or part.startswith(".") for part in parts):
            continue
        if path.name == "conftest.py" or (
            rel not in test_files
            and not is_test_file(rel, NAMED_TEST_GLOBS)
            and any(part in TEST_FOLDER_NAMES for part in parts[:-1])
        ):
            found.append(rel)
    return sorted(found)


def _is_fixture(rel: str) -> bool:
    "."







    posix = PurePosixPath(rel)
    return posix.name != "conftest.py" and posix.suffix not in CODE_SUFFIXES


def _names_fixture(texts: list[str], rel: str) -> bool:
    "."












    parts = PurePosixPath(rel).parts
    top = max(i for i, part in enumerate(parts[:-1]) if part in TEST_FOLDER_NAMES)
    inner = parts[top + 1 :]
    names = {parts[-1], "/".join(inner)}
    patterns = [rf"(?<![\w.-]){re.escape(n)}(?![\w-]|\.\w)" for n in names]
    patterns += [rf"(?<![\w.-]){re.escape(d)}/(?![\w./-])" for d in inner[:-1]]
    found = re.compile("|".join(patterns))
    return any(found.search(text) for text in texts)


def _read_texts(project: Project, paths: Iterable[str]) -> list[str]:
    "."








    texts = (read_text(project, project.root / rel) for rel in paths)
    return [text for text in texts if text is not None]


def task_paths(design: Design, task: Task, mentions: Iterable[Any]) -> list[str]:
    "."










    covers = set(task.covers)
    paths = _BACKTICK_RE.findall(task.text)
    paths += [path for path, acs in design.files if set(acs) & covers]
    paths += sorted({m.file for m in mentions if m.ac_id in covers})
    return paths


def _task_files(
    project: Project,
    design: Design,
    task: Task,
    mentions: Iterable[Any],
    app: dict[str, Any] | None,
    app_name: str | None,
) -> list[dict[str, Any]]:
    "."















    paths = task_paths(design, task, mentions)
    mentions = list(mentions)
    test_files = {m.file for m in mentions}
    helpers = _test_helpers(project, (app or {}).get("path") or ".", test_files)
    covers = set(task.covers)
    own_tests = sorted({m.file for m in mentions if m.ac_id in covers})



    plan_texts = [task.text, *(path for path, acs in design.files if set(acs) & covers)]
    texts = plan_texts + _read_texts(project, own_tests)
    fixtures = [h for h in helpers if _is_fixture(h)]
    if own_tests or any(_names_fixture(plan_texts, f) for f in fixtures):
        texts += _read_texts(project, (h for h in helpers if not _is_fixture(h)))
    paths += [h for h in helpers if not _is_fixture(h) or _names_fixture(texts, h)]
    rows = _dedupe(file_tokens(project, Path(p)) for p in paths if p)
    name = app_name or ((app or {}).get("name") or None)
    if name and "/" not in name and name not in (".", "..") and knowledge_mode(project) == "apps":
        globs = [compile_glob(str(row["path"])) for row in rows]
        modules, _warnings = matching_modules(project, name, globs)
        rows = _dedupe([*rows, *modules])
    return rows


def _role_keeps(role: str, path: str, app_folders: list[str], common: str) -> bool:
    "."















    names, app_names = ROLE_KNOWLEDGE[role]
    posix = PurePosixPath(path)
    holder = next((f for f in [*app_folders, common] if posix.is_relative_to(f)), None)
    folder_parts = posix.relative_to(holder).parts[:-1] if holder else posix.parts
    if role == "review":
        in_module = MODULES_DIR in posix.parts
    else:
        in_module = MODULES_DIR in folder_parts
        if in_module:
            return holder in app_folders and folder_parts[0] == MODULES_DIR
    if in_module or posix.name in names:
        return True
    return posix.name in app_names and posix.parent.as_posix() in app_folders


def build_context(
    project: Project,
    spec: Spec,
    task_id: str | None,
    loaded: tuple[list[Spec], list[SpecLoadError]] | None = None,
    role: str | None = None,
) -> dict[str, Any]:
    "."















    spec_id = cast(str, spec.id)
    state = load_state(project, spec_id)
    specs, _failures = loaded if loaded is not None else load_specs(project)
    mentions = scan_tests(project, specs).mentions
    trace: list[dict[str, Any]] = [
        {
            "id": ac.id,
            "title": ac.title,
            "tests": [{"file": m.file, "line": m.line} for m in mentions if m.ac_id == ac.id],
        }
        for ac in spec.acs
        if ac.id is not None
    ]
    amends = amended_by(spec, {s.id for s in specs if s.id is not None})
    app = _app_entry(project, spec)
    names = spec.list_field("app")
    app_name = names[0] if names else (app["name"] if app else None)
    knowledge, warnings = knowledge_files(project, app_name, spec)
    warnings = _unknown_app_warnings(project, spec, names) + warnings
    design = with_committed_tasks(project, spec, load_design(spec))
    task: dict[str, Any] | None = None
    if task_id is not None:
        found = next((t for t in design.tasks if t.id == task_id), None) if design else None
        if design is None or found is None:
            raise SpeconeError(f"no task {task_id} in design.md")
        task = {
            **found.to_dict(),
            "files": _task_files(project, design, found, mentions, app, app_name),
        }
        targets = [p for p in task_paths(design, found, mentions) if p]
    else:
        targets = [
            _folder_glob(project, e)
            for e in spec.list_field("code") + spec.list_field("tests")
            if e
        ]

    folders = knowledge_folders(app_name)
    patterns = matching_patterns(
        project,
        [str(row["path"]) for row in knowledge],
        [compile_glob(t) for t in targets],
        folders,
    )
    knowledge = [row for row in knowledge if not is_patterns_file(str(row["path"]), folders)]
    if role is not None:
        common = PurePosixPath(_common_path(project)).as_posix()
        knowledge = [
            row for row in knowledge if _role_keeps(role, str(row["path"]), folders, common)
        ]
    handoff_path = runtime_dir(project, STATE_DIR) / f"{spec_id}.handoff.md"
    handoff = file_tokens(project, handoff_path)
    files = _dedupe(
        [
            file_tokens(project, spec.path),
            file_tokens(project, design.path, text=design.text) if design else None,
            handoff,
            *knowledge,
            *(task["files"] if task else []),
        ]
    )
    files = [row for row in files if not is_patterns_file(str(row["path"]), folders)]
    estimated = sum(int(row["tokens"]) for row in files)
    estimated += sum(tokens(p.text) for p in patterns)
    budget = config_int(project, "agents", "max_context_tokens", DEFAULT_MAX_CONTEXT_TOKENS)
    runs = state["runs"]
    last_run = shown_run(runs[-1]) if runs else None
    design_tasks = [t.to_dict() for t in design.tasks] if design else []
    if role is not None:
        if role != "implement" and last_run is not None:
            last_run = {k: v for k, v in last_run.items() if k != "output_tail"}
        if role == "plan":
            for row in trace:
                row["tests"] = [{"file": t["file"]} for t in row["tests"]]
        if task is not None:
            design_tasks = [t for t in design_tasks if t["id"] == task_id]
    return {
        "id": spec_id,
        "role": role,
        "spec": {
            "file": spec.rel_path,
            "frontmatter": dict(spec.frontmatter.values) if spec.frontmatter else {},
            "acs": [
                {
                    "id": ac.id,
                    "title": ac.title,
                    "line": ac.line,
                    "amended_by": amends.get(ac.id, []),
                }
                for ac in spec.acs
                if ac.id is not None
            ],
            "open_questions": open_questions(spec),
        },
        "state": {
            "state": state["state"],
            "lane": state["lane"],
            "approval": state["approval"],
            "blocked_from": state["blocked_from"],
            "question": state["question"],
            "last_run": last_run,

            "change_type": "fix" if is_fix(state.get("history", [])) else "feature",
            "forced_moves": [
                {k: h.get(k) for k in ("from", "to", "by", "at", "note")}
                for h in state.get("history", [])
                if isinstance(h, dict) and h.get("forced") is True
            ],
        },
        "allowed_next": allowed_moves(state),
        "trace": trace,
        "app": app,
        "knowledge": knowledge,
        "design": None
        if design is None
        else {
            "file": design.rel_path,
            "tasks_done": design.done,
            "tasks_total": design.total,
            "tasks": design_tasks,
            "missing_acs": plan_missing_acs(spec, design),
            "files": [{"path": path, "acs": list(acs)} for path, acs in design.files],
        },
        "task": task,
        "patterns": [p.to_dict() for p in patterns],
        "handoff": handoff["path"] if handoff else None,
        "files": files,
        "estimated_tokens": estimated,
        "max_context_tokens": budget,
        "over_budget": estimated > budget,
        "warnings": warnings,
    }


def _step(
    spec_id: str | None,
    action: str,
    reason: str,
    command: str | None,
    cli: str | None = None,
    step: str | None = None,
    owner: str | None = None,
) -> dict[str, Any]:
    "."














    if cli is None and command is not None and command.startswith("specone "):
        cli = command
    return {
        "spec_id": spec_id,
        "action": action,
        "reason": " ".join(reason.split()),
        "command": command,
        "cli_command": cli,
        "step": step,
        "owner_command": owner,
    }


def owner_ref(project: Project, command: str, cli: str) -> str:
    "."






    copied = (project.root / ".claude" / "skills" / "specone-spec").is_dir()
    return f"! {cli}" if copied else command


def start_step(project: Project, spec: Spec, state: StateData) -> str | None:
    "."












    current = state["state"]
    quick = state["lane"] == "quick"
    if current == "approved":
        return "implement" if quick else "plan"
    if current in ("planned", "implementing"):
        return "implement"
    if current == "reviewing":
        return "review"
    if current != "verifying":
        return None
    reviewed, _why = review_at_head(project, spec)
    if quick and not reviewed:
        return "review"
    if verify_passed(project, spec, state) and reviewed:
        return "done"
    return "verify"


def _has_host(project: Project) -> bool:
    "."
    return (project.root / SPECIFY_DIR).is_dir() or (project.root / PLANS_DIR).is_dir()


def prove_step(project: Project, spec: Spec, tool: str) -> dict[str, Any]:
    "."










    spec_id = cast(str, spec.id)
    values = spec.frontmatter.values if spec.frontmatter else {}
    raw = values.get("source")
    source = raw if isinstance(raw, str) and _SAFE_ARG_RE.match(raw) else None
    adopt_cmd = f"specone adopt {source}" if source else "specone adopt"
    cli = f"{adopt_cmd} && specone validate --require-tests {spec_id}"
    if tool == "superpowers":
        name = "Superpowers"
        command = "/specone:status"
    else:
        name = "Spec Kit"
        command = "/speckit.specone.verify"
    if not _has_host(project):
        command = skill_ref(project, "status")
    return _step(
        spec_id,
        "prove",
        f"adopted from {name}, which owns its flow; prove its ACs with tests",
        command,
        cli,
    )


def next_for_spec(project: Project, spec: Spec, state: StateData) -> dict[str, Any]:
    "."









    spec_id = cast(str, spec.id)
    tool = generated_tool(spec.frontmatter.values if spec.frontmatter else None)
    if tool is not None:
        return prove_step(project, spec, tool)
    step = start_step(project, spec, state)
    current = state["state"]
    spec_command = f"{skill_ref(project, 'spec')} {spec_id}"
    build = spec_command
    approve = f"specone approve {spec_id}"
    bare = False
    to_review = f"specone state set {spec_id} spec_review"
    if current == "blocked":
        question = state.get("question") or "no question recorded"
        back = state.get("blocked_from") or "<state>"
        if is_stale(spec, state) and back not in ("draft", "spec_review"):
            back = "spec_review"
        return _step(
            spec_id,
            "answer blocked question",
            f"blocked: {question}",
            build,
            f"specone state set {spec_id} {back} --note <answer>",
        )
    if current in ACTIVE or current == "done":
        blockers = open_blockers(spec)
        if blockers:

            waive = f"specone findings waive {spec_id} {blockers[0]} --type <type> --reason <text>"
            return _step(
                spec_id,
                "fix blockers",
                f"open review blockers: {', '.join(blockers)}",
                build,
                waive,
                owner=owner_ref(
                    project, f"{SLASH['waive']} {spec_id} {blockers[0]} <type> <reason>", waive
                ),
            )
    if current not in ("spec_review", "draft", "cancelled") and is_stale(spec, state):
        changed = ", ".join(changed_acs(spec, state)) or "the ACs"
        if current == "done":


            return _step(
                spec_id,
                "re-approve",
                f"{changed} changed after approval; a done spec reopens through draft, "
                "then spec review and approval",
                f"specone state set {spec_id} draft",
            )

        return _step(
            spec_id,
            "re-approve",
            f"{changed} changed after approval; the spec must be approved again",
            spec_command,
            to_review,
        )
    if current == "spec_review":
        bare = only_waiting(project, spec_id)
        approve = "specone approve" if bare else approve

        slash = SLASH["approve"]
        owner = owner_ref(project, slash if bare else f"{slash} {spec_id}", approve)
        if (spec.path.parent / "review-request.md").exists():
            return _step(
                spec_id,
                "developer review",
                "the spec waits for a developer to review and approve it",
                approve,
                owner=owner,
            )

        return _step(
            spec_id,
            "approve",
            "the spec waits for review and approval",
            spec_command,
            approve,
            owner=owner,
        )
    if current == "draft":
        return _step(spec_id, "review spec", "the spec is a draft", spec_command, to_review)
    if current in IN_PROGRESS:
        reason = f"continue from {current}"
        if current == "verifying":
            if step == "review":
                reason = "continue from verifying: run the review (none is current)"
            else:
                reason = (
                    "continue from verifying: verify (tests, lint, typecheck and the spec check)"
                )
        return _step(
            spec_id,
            "build",
            reason,
            build,
            f"specone context {spec_id}",
            step,
        )
    if current == "approved":
        first = "implementing" if state["lane"] == "quick" else "planned"
        return _step(
            spec_id,
            "start build",
            "the spec is approved and not started",
            build,
            f"specone state set {spec_id} {first}",
            step,
        )
    if current == "done":
        return _step(spec_id, "done", "the spec is done", None)

    return _step(
        spec_id,
        "cancelled",
        "the spec is cancelled; start a new spec",
        f"{skill_ref(project, 'spec')} <idea>",
        CANCELLED_CLI,
    )


def _unconfirmed_stacks(project: Project) -> list[str]:
    "."
    folder = project.root / APPS_KNOWLEDGE_PATH
    found: list[str] = []
    for path in sorted(folder.glob("*/stack.md")) if folder.is_dir() else ():
        try:
            head = read_bounded(path, MAX_FILE_BYTES).decode("utf-8", errors="replace")
        except OSError:
            continue
        if "status: unconfirmed" in head:
            found.append(path.parent.name)
    return found



GROUPS: tuple[tuple[str, ...], ...] = (
    ("answer blocked question",),
    ("fix blockers",),
    ("developer review", "approve", "re-approve"),
    ("build",),
    ("review spec",),
    ("start build",),
)


def _adoption_stale(project: Project) -> bool:
    "."








    try:
        data = run_adopt(project, [], cwd=project.root, check=True)
    except SpeconeError:
        return True
    return any(row["action"] != "unchanged" for row in data["files"])


def _lost(project: Project, spec: Spec, step: dict[str, Any]) -> bool:
    "."









    if not lost_state(project, cast(str, spec.id), spec=spec):
        return False
    step["reason"] = "state.json missing"
    return True


def next_for_project(project: Project) -> dict[str, Any]:
    "."












    specs, warnings = spec_warnings(project, *load_specs(project))
    step = _project_step(project, specs)
    if warnings:
        step["warnings"] = warnings
    return step


def _project_step(project: Project, specs: list[Spec]) -> dict[str, Any]:
    "."
    old = migrate(project, write=False, specs=specs)
    if old:
        return _step(
            None,
            "init",
            f"specone was upgraded: {len(old)} spec record(s) still use names from "
            f"before 0.6; run {skill_ref(project, 'init')}, or `specone init` in a "
            "terminal, to update them",
            skill_ref(project, "init"),
            "specone init",
        )
    own = [
        s
        for s in specs
        if s.id is not None
        and generated_tool(s.frontmatter.values if s.frontmatter else None) is None
    ]
    steps = [
        step
        for s in own
        if (step := next_for_spec(project, s, state := load_state(project, cast(str, s.id))))[
            "action"
        ]
        == "fix blockers"
        or (
            state_path(project, cast(str, s.id), spec=s).exists()
            and not is_baseline_only(state)
        )
        or _lost(project, s, step)
    ]
    for group in GROUPS:
        for step in steps:
            if step["action"] in group:
                return step
    host = _has_host(project)
    tools = [
        tool
        for s in specs
        if (tool := generated_tool(s.frontmatter.values if s.frontmatter else None))
    ]
    if host and (not specs or _adoption_stale(project)):
        return _step(
            None,
            "adopt",
            "Spec Kit or Superpowers files found that are not adopted yet; adopt them "
            "so tests can prove their acceptance scenarios and plan tasks",
            "specone adopt",
        )
    if tools:
        spec_kit = host and tools[0] == "spec-kit"
        command = "/speckit.specone.verify" if spec_kit else skill_ref(project, "status")
        return _step(
            None,
            "prove",
            "the adopted specs are current; their host tools own the flow, so prove "
            "their ACs with tests",
            command,
            "specone validate --require-tests",
        )
    unconfirmed = _unconfirmed_stacks(project)
    if unconfirmed:

        app = f" --app {shell_arg(unconfirmed[0])}" if len(unconfirmed) == 1 else ""
        return _step(
            None,
            "init",
            f"review stack.md of {', '.join(escape(n) for n in unconfirmed)}, then confirm it",
            skill_ref(project, "init"),
            f"specone stack detect{app} --write --confirmed",
        )
    from specone.stack.detect import new_apps
    from specone.stack.files import list_files

    try:
        found = new_apps(project.root, project.config, list_files(project.root))
    except SpeconeError:
        found = None
    if found:
        return _step(
            None,
            "init",
            f"new app folders without an [[apps]] entry: "
            f"{', '.join(escape(r.path) for r in found)}; "
            "add them, then confirm each stack.md",
            skill_ref(project, "init"),
            "specone stack detect --write",
        )
    reason = "no specs yet; write the first one" if not own else "nothing to do"
    return _step(
        None,
        "spec",
        reason,
        f"{skill_ref(project, 'spec')} <idea>",
        'specone new <ID> --title "<title>"',
    )


def changed_files(
    project: Project, base: str | None, *, include_config: bool = False
) -> list[str] | None:
    "."











    prefix_raw = git(project.root, "rev-parse", "--show-prefix")
    if prefix_raw is None:
        return None
    prefix = os.fsdecode(prefix_raw).strip()
    found: set[str] = set()

    start = base if base and COMMIT_RE.fullmatch(base) else None
    args = ["diff", "--name-only", "-z", "--relative"]
    if include_config:
        args.append("--no-renames")
        start = start or "HEAD"
    if start:
        diff = git(project.root, *args, start)
        if diff is not None:
            found.update(os.fsdecode(raw) for raw in diff.split(b"\0") if raw)
    found.update(_status_paths(project, prefix) or set())
    specs = relative(project.specs_dir, project.root)
    skip = not_proof_file if include_config else not_feature_file
    return sorted(p for p in found if p and not skip(p, specs))


def secret_renames(
    project: Project, base: str | None, end: str | None = None, candidates: Iterable[str] = ()
) -> set[str]:
    "."


















    pairs: list[tuple[str, str]] = []
    checked: dict[str, str] = {}
    commits = [c for c in (base, end) if c and COMMIT_RE.fullmatch(c)]
    if base in commits:
        args = ["diff", "--raw", "--no-abbrev", "-z", "-M", "-C", "--find-copies-harder", "-l0"]
        args.append("--relative")
        args.append(base)
        if end in commits:
            args.append(end)
        out = git(project.root, *args)
        tokens = [os.fsdecode(raw) for raw in (out or b"").split(b"\0")]
        index = 0
        while index < len(tokens):
            meta = tokens[index].split()
            status = meta[4] if len(meta) >= 5 else ""
            if status[:1] in ("R", "C") and index + 2 < len(tokens):

                if not (status[:1] == "C" and meta[3] in EMPTY_BLOBS):
                    pairs.append((tokens[index + 1], tokens[index + 2]))
                index += 3
            else:
                index += 2
    prefix_raw = git(project.root, "rev-parse", "--show-prefix")
    prefix = os.fsdecode(prefix_raw).strip() if prefix_raw is not None else ""
    listing = git(project.root, "status", "--porcelain", "-z", "--untracked-files=all")
    entries = [os.fsdecode(raw) for raw in (listing or b"").split(b"\0")]
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) >= 4 and entry[0] in "RC" and index < len(entries):
            new, old = entry[3:], entries[index]
            index += 1


            inside = [p[len(prefix) :] if p.startswith(prefix) else p for p in (old, new)]
            pairs.append((inside[0], inside[1]))
            checked.update(zip(inside, (_match_path(prefix, p) for p in (old, new)), strict=True))
    found: set[str] = set()
    for old, new in pairs:
        if is_secret(checked.get(old, old)) or is_secret(checked.get(new, new)):
            found.update((old, new))
    found |= _secret_copies(project, [*commits, "HEAD"], list(candidates), end)
    return found



EMPTY_BLOBS = (
    "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
    "473a0f4c3be8a93681a267e3b1e9a7dcda1185436fe141f7749120a303721813",
)


def _project_path(prefix: str, path: str) -> str:
    "."
    return path[len(prefix) :] if prefix and path.startswith(prefix) else path


def _match_path(prefix: str, path: str) -> str:
    "."




    if not prefix or path.startswith(prefix):
        return path[len(prefix) :]
    return "../" + path


def _blob_ids(project: Project, chunk: list[str]) -> list[tuple[str, str]]:
    "."








    out = git(project.root, "hash-object", "--", *chunk)
    if out is None:
        each = [(path, git_text(project.root, "hash-object", "--", path)) for path in chunk]
        return [(path, text) for path, text in each if text is not None]
    return list(zip(chunk, os.fsdecode(out).split(), strict=False))


def _secret_copies(
    project: Project, trees: list[str], candidates: list[str], end: str | None
) -> set[str]:
    "."
    prefix_raw = git(project.root, "rev-parse", "--show-prefix")
    prefix = os.fsdecode(prefix_raw).strip() if prefix_raw is not None else ""
    blobs: dict[str, str] = {}
    for tree in trees:
        out = git(project.root, "ls-tree", "-r", "-z", "--full-tree", tree)
        for line in os.fsdecode(out or b"").split("\0"):
            meta, _, path = line.partition("\t")
            if path and is_secret(_match_path(prefix, path)) and meta.split()[1:2] == ["blob"]:
                blobs.setdefault(meta.split()[2], _project_path(prefix, path))
    staged = git(project.root, "ls-files", "-s", "-z")
    for line in os.fsdecode(staged or b"").split("\0"):
        meta, _, path = line.partition("\t")
        if path and is_secret(_match_path(prefix, path)) and len(meta.split()) >= 2:
            blobs.setdefault(meta.split()[1], _project_path(prefix, path))


    loose = git(project.root, "ls-files", "-z", "--others", "--exclude-standard")
    ignored = git(project.root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard")
    on_disk = sorted(
        {
            os.fsdecode(raw)
            for raw in ((loose or b"") + b"\0" + (ignored or b"")).split(b"\0")
            if raw and is_secret(os.fsdecode(raw))
        }
    )
    for start in range(0, len(on_disk), 200):
        for path, blob in _blob_ids(project, on_disk[start : start + 200]):
            blobs.setdefault(blob, path)
    for empty in EMPTY_BLOBS:
        blobs.pop(empty, None)
    if not blobs:
        return set()
    plain = [c for c in candidates if not is_secret(c)]
    found: set[str] = set()
    if end and COMMIT_RE.fullmatch(end):
        for path in plain:
            blob = git_text(project.root, "rev-parse", "-q", "--verify", f"{end}:./{path}") or ""
            if blob in blobs:
                found.update((path, blobs[blob]))
        return found
    on_disk = [c for c in plain if (project.root / c).is_file()]
    for start in range(0, len(on_disk), 200):
        for path, blob in _blob_ids(project, on_disk[start : start + 200]):
            if blob in blobs:
                found.update((path, blobs[blob]))
    return found


def uncommitted_files(project: Project) -> list[str] | None:
    "."
















    in_repo = in_git_tree(project.root)
    prefix_raw = git(project.root, "rev-parse", "--show-prefix")
    if prefix_raw is None:
        return [DIRTY_UNKNOWN] if in_repo else None
    prefix = os.fsdecode(prefix_raw).strip()
    top = git_text(project.root, "rev-parse", "--show-toplevel")
    if top is None:
        return [DIRTY_UNKNOWN]
    if not _same_folder(Path(top) / prefix, project):
        return [DIRTY_OTHER_TREE]
    found = _status_paths(project, prefix)
    flagged = git(project.root, "ls-files", "-v", "-z")
    if found is None or flagged is None:
        return [DIRTY_UNKNOWN]
    found.update(_changed_flagged(project, flagged))
    specs = relative(project.specs_dir, project.root)

    return sorted(p for p in found if p and not not_proof_file(p, specs))


def _same_folder(path: Path, project: Project) -> bool:
    "."
    try:
        return path.resolve() == project.root.resolve()
    except OSError:
        return False


def _changed_flagged(project: Project, listing: bytes) -> set[str]:
    "."











    paths = []
    missing: set[str] = set()
    sparse: bool | None = None
    for raw in listing.split(b"\0"):
        entry = os.fsdecode(raw)
        if not (len(entry) > 2 and (entry[0] == "S" or entry[0].islower())):
            continue
        path = entry[2:]
        if os.path.lexists(project.root / path):
            paths.append(path)
            continue
        if entry[0] == "S" and sparse is None:
            sparse = _sparse_checkout(project)
        if not (entry[0] == "S" and sparse):
            missing.add(path)
    if not paths:
        return missing
    hashes = git(project.root, "hash-object", "--", *paths)
    tree = git(project.root, "ls-tree", "-z", "HEAD", "--", *paths)
    if hashes is None or tree is None:
        return missing | set(paths)
    head: dict[str, str] = {}
    for raw in tree.split(b"\0"):
        meta, _, name = os.fsdecode(raw).partition("\t")
        if name:
            head[name] = meta.split(" ")[-1]
    current = os.fsdecode(hashes).split()
    if len(current) != len(paths):
        return missing | set(paths)
    return missing | {p for p, h in zip(paths, current, strict=True) if head.get(p) != h}


def _sparse_checkout(project: Project) -> bool:
    "."
    return git_text(project.root, "config", "--bool", "--get", "core.sparseCheckout") == "true"


def _status_paths(project: Project, prefix: str) -> set[str] | None:
    "."








    status = git(project.root, "status", "--porcelain", "-z", "--untracked-files=all")
    if status is None:
        return None
    found: set[str] = set()
    entries = [os.fsdecode(raw) for raw in status.split(b"\0")]
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        if set(entry[:2]) & set("RC"):


            index += 1
        path = entry[3:]
        if path.startswith(prefix):
            found.add(path[len(prefix) :])
    return found


def rename_origins(project: Project) -> set[str] | None:
    "."










    status = git(project.root, "status", "--porcelain", "-z", "--untracked-files=all")
    if status is None:
        return None
    prefix = git_text(project.root, "rev-parse", "--show-prefix") or ""
    entries = [os.fsdecode(raw) for raw in status.split(b"\0")]
    found: set[str] = set()
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4 or not (set(entry[:2]) & set("RC")):
            continue
        origin = entries[index] if index < len(entries) else ""
        index += 1
        if "R" in entry[:2] and origin.startswith(prefix):
            found.add(origin[len(prefix) :])
    return found


def _run_line(run: dict[str, Any] | None) -> str:
    "."







    return f"- {run_summary(run)}" if run is not None else "- none"


def run_summary(run: dict[str, Any]) -> str:
    "."








    code = "timed out" if run.get("timed_out") else run.get("exit_code")
    match = "matched" if run.get("matched") else "not matched"
    text = f"{run.get('phase')}, exit {code}, {match}, {run.get('started_at')}, "
    text += f"`{run.get('command')}`"
    if isinstance(run.get("proven_by"), str):
        text += f", proven by {run['proven_by']}"
    return text


def write_handoff(
    project: Project, spec: Spec, note: str, task_id: str | None = None
) -> dict[str, Any]:
    "."













    spec_id = cast(str, spec.id)
    state = load_state(project, spec_id)
    design = with_committed_tasks(project, spec, load_design(spec))
    runs = [r for r in state["runs"] if isinstance(r, dict)]
    last_run = runs[-1] if runs else None
    base = next(
        (r.get("commit") for r in reversed(runs) if r.get("phase") == "green" and r.get("matched")),
        None,
    )
    changed = changed_files(project, base if isinstance(base, str) else None)
    questions = open_questions(spec)
    next_task = design.next_task() if design else None
    current: Task | None = None
    if task_id is not None:
        current = next((t for t in design.tasks if t.id == task_id), None) if design else None
        if current is None:
            raise SpeconeError(f"no task {task_id} in design.md")

    lines = [
        f"# Handoff: {spec_id}",
        "",
        f"- Written: {now_iso()}",
        f"- Lane: {state['lane']}",
        f"- State: {state['state']}",
        "",
        "## Tasks",
    ]
    if design is None:
        lines.append("- no design.md")
    else:
        done_ids = ", ".join(t.id or t.text for t in design.tasks if t.done) or "none"
        lines.append(f"- Done: {design.done} of {design.total} ({done_ids})")
        lines.append(
            f"- Next: {next_task.id or ''} {next_task.text}".replace("  ", " ")
            if next_task
            else "- Next: none"
        )
    if current is not None:
        lines += ["", "## Current task", f"- {current.id} {current.text}"]
    lines += ["", "## Files changed since the last green run"]
    if changed is None:
        lines.append("- not a git repository")
    else:
        lines += [f"- {path}" for path in changed] or ["- none"]
    lines += ["", "## Last test run", _run_line(last_run), "", "## Open questions"]
    lines += [f"- {q}" for q in questions] or ["- none"]
    lines += ["", "## Note", note.strip(), ""]

    path = runtime_dir(project, STATE_DIR) / f"{spec_id}.handoff.md"
    with locked(path):
        write_text_atomic(path, "\n".join(lines))
    return {
        "id": spec_id,
        "file": relative(path, project.root),
        "lane": state["lane"],
        "state": state["state"],
        "tasks_done": design.done if design else None,
        "tasks_total": design.total if design else None,
        "next_task": next_task.to_dict() if next_task else None,
        "task": current.to_dict() if current else None,
        "changed_files": changed,
        "last_run": shown_run(last_run),
        "open_questions": questions,
        "note": note,
    }


def register(subparsers: Subparsers) -> None:
    "."




    parser = add_command(subparsers, "context", "everything a skill needs about one spec")
    parser.add_argument("id", metavar="ID", help="spec ID")
    parser.add_argument("--task", help="task number in design.md, for example 1.3")
    parser.add_argument(
        "--role", choices=list(ROLE_KNOWLEDGE), help="only the knowledge files that step uses"
    )
    parser.add_argument(
        "--brief", action="store_true", help="only the fields the main session reads"
    )
    parser.set_defaults(run=run_context)

    parser = add_command(subparsers, "next", "suggest the next step", needs_config=False)
    parser.add_argument("id", metavar="ID", nargs="?", help="spec ID (default: the whole project)")
    parser.set_defaults(run=run_next)

    parser = add_command(subparsers, "handoff", "write a handoff note for the next session")
    parser.add_argument("id", metavar="ID", help="spec ID")
    parser.add_argument("--takeover", action="store_true", help="take over the shared build")
    parser.add_argument("--by", default="unknown", help="tool taking over")
    parser.add_argument("--note", default="", help="where the work stopped (`-` reads stdin)")
    parser.add_argument("--task", help="the plan task the work stopped in, for example 1.3")
    parser.set_defaults(run=run_handoff)


def _unknown_app_warnings(project: Project, spec: Spec, names: list[str]) -> list[dict[str, Any]]:
    "."









    apps = project.config.get("apps")
    known = (
        [a["name"] for a in apps if isinstance(a, dict) and isinstance(a.get("name"), str)]
        if isinstance(apps, list)
        else []
    )
    return [
        {
            "code": "app_unknown",
            "file": spec.rel_path,
            "message": (
                f"app {name} is not in [[apps]] of .specone/config.toml "
                f"(known apps: {', '.join(known) or 'none'}), so its commands are not "
                "loaded; fix `app:` in the spec or add the app"
            ),
        }
        for name in names
        if name not in known
    ]


def _brief(project: Project, spec: Spec, data: dict[str, Any]) -> Result:
    "."









    state = load_state(project, cast(str, spec.id))
    design = data["design"]
    brief: dict[str, Any] = {
        "spec_id": data["id"],
        "state": data["state"]["state"],
        "lane": data["state"]["lane"],
        "question": data["state"]["question"],
        "verify_rounds": verify_rounds(project, state),
        "review_fix_rounds": review_fix_rounds(project, state),
        "step": next_for_spec(project, spec, state)["step"],
        "design": None
        if design is None
        else {
            "tasks_total": design["tasks_total"],
            "tasks_done": design["tasks_done"],
            "missing_acs": design["missing_acs"],
        },
    }
    task = data["task"]
    if task is not None:
        brief["task"] = {"id": task["id"], "done": task["done"], "covers": task["covers"]}
        brief["estimated_tokens"] = data["estimated_tokens"]
        brief["over_budget"] = data["over_budget"]
    text = []
    for key, value in brief.items():
        if key == "design" and value is not None:
            missing = ", ".join(value["missing_acs"]) or "none"
            value = (
                f"{value['tasks_done']} of {value['tasks_total']} tasks done; missing ACs {missing}"
            )
        elif key == "task":
            covers = ", ".join(value["covers"]) or "none"
            value = f"{value['id']} ({'done' if value['done'] else 'open'}); covers {covers}"
        elif value is None:
            value = "none"
        text.append(f"{key}: {' '.join(str(value).split())}")
    return Result(CONTEXT_BRIEF_SCHEMA, brief, 0, "\n".join(text))


def run_context(args: argparse.Namespace, project: Project) -> Result:
    "."








    loaded = load_specs(project)
    spec = find_spec(project, args.id, loaded)
    data = build_context(project, spec, args.task, loaded, args.role)
    if args.brief:
        return _brief(project, spec, data)
    text = [f"{data['id']}: {data['state']['state']} ({data['state']['lane']})"]
    text += [f"  {row['path']}  {row['tokens']} tokens" for row in data["files"]]
    text += [
        f"  {row['id']} amended by {', '.join(row['amended_by'])}"
        for row in data["spec"]["acs"]
        if row["amended_by"]
    ]
    text.append(
        f"estimated tokens: {data['estimated_tokens']} of {data['max_context_tokens']}"
        + (" (over budget)" if data["over_budget"] else "")
    )
    last_run = data["state"]["last_run"]
    if isinstance(last_run, dict):
        text.append(f"last run: {run_summary(last_run)}")
    text += [f"warning: {w['code']}: {w['message']}" for w in data["warnings"]]
    no_app = not any(w["code"] == "app_unknown" for w in data["warnings"])
    if no_app and data["app"] is None and len(project.config.get("apps") or []) > 1:
        text.append("warning: the spec names no app, so no app knowledge is loaded; set `app:`")
    return Result(CONTEXT_SCHEMA, data, 0, "\n".join(text))


def run_next(args: argparse.Namespace, project: Project) -> Result:
    "."








    with read_only():
        return _run_next(args, project)


def _run_next(args: argparse.Namespace, project: Project) -> Result:
    "."
    if not project.has_config:
        data = _step(
            None,
            "init",

            f"specone is not set up in {project.root}"
            + ("" if getattr(args, "root", None) is not None else " or any parent folder"),
            "/specone:spec <idea>",
            "specone init",
        )
    elif args.id is not None:
        spec = find_spec(project, args.id)

        migrate(project, write=False, specs=[spec])
        data = next_for_spec(project, spec, load_state(project, cast(str, spec.id)))
    else:
        data = next_for_project(project)
    if project.has_config and (project.root / LAUNCHER).is_file():
        data = with_launcher(data, cli_launcher(project))
    if project.has_config and _merge_driver_missing(project.root):

        message = (
            "the state.json merge driver is not set in this clone; "
            f"run `{cli_launcher(project)} init`"
        )
        data["warnings"] = [
            *data.get("warnings", []),
            {"code": "merge_driver_missing", "message": message},
        ]
    from specone import update



    want = getattr(args, "update", True)
    data["update"] = update.check(project.config, project.root) if want else None
    data["skills_outdated"] = skills_outdated(project)
    text = next_text(data)
    if data.get("warnings"):
        text = "\n".join([*warning_lines(data["warnings"]), text])
    for key in ("update", "skills_outdated"):
        if data[key] is not None:
            lines = text.split("\n")
            text = "\n".join([*lines[:-1], data[key]["text"], lines[-1]])
    command, cli = data["command"], data["cli_command"]
    skill = isinstance(command, str) and command.startswith(("/", "the skill "))
    if skill and cli and command != cli and not human_step(data) and sys.stdout.isatty():
        text += f"\n  in a terminal: {cli}"
    if sid := data.get("spec_id"):
        from specone.claims import Claims

        claims = Claims(project)
        if message := claims.describe(sid, data, claims.read(sid)):
            text += "\n" + message
    return Result(NEXT_SCHEMA, data, 0, text)



_DRIVER_SECTION_RE = re.compile(r'^\s*\[\s*(?i:merge)\s+"specone-state"\s*\]')
_SECTION_RE = re.compile(r"^\s*\[")
_DRIVER_KEY_RE = re.compile(r"^\s*driver\s*=", re.IGNORECASE)


def _merge_driver_missing(root: Path) -> bool:
    "."




    try:
        attrs = (root / ".gitattributes").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    rules = [line for line in attrs.splitlines() if not line.lstrip().startswith("#")]
    if not any("merge=specone-state" in line.split() for line in rules):
        return False
    config = _git_config_file(root)
    if config is None:
        return False
    try:
        lines = config.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return True
    inside = False
    for line in lines:
        if _SECTION_RE.match(line):
            inside = bool(_DRIVER_SECTION_RE.match(line))
        elif inside and _DRIVER_KEY_RE.match(line):
            return False
    return True


def _git_config_file(root: Path) -> Path | None:
    "."
    for folder in (root, *root.parents):
        dot = folder / ".git"
        if dot.is_dir():
            return dot / "config"
        if dot.is_file():
            try:
                first = dot.read_text(encoding="utf-8").strip()
            except (OSError, UnicodeDecodeError):
                return None
            if not first.startswith("gitdir:"):
                return None
            gitdir = folder / first.removeprefix("gitdir:").strip()
            try:
                common = (gitdir / "commondir").read_text(encoding="utf-8").strip()
            except (OSError, UnicodeDecodeError):
                return gitdir / "config"
            return gitdir / common / "config"
    return None


def skills_outdated(project: Project) -> dict[str, Any] | None:
    "."








    from specone import __version__, tools

    value = project.config.get("tools") if project.has_config else None
    if not isinstance(value, list):
        return None
    names = tools.order_tools([v for v in value if isinstance(v, str)])
    try:
        if "claude" in names and (project.root / ".claude" / "settings.json").is_file():
            from specone.init import claude_plugin_enabled

            if claude_plugin_enabled(project.root):
                names = [n for n in names if n != "claude"]
        count, folders = tools.outdated_copies(project.root, names, tools.portable_skills_dir())
    except (OSError, SpeconeError, ValueError):
        return None
    if not count:
        return None
    fix = f"`{cli_launcher(project)} init`"
    where = ", ".join(folders)
    if count == 1:
        text = f"1 specone skill copy in {where} is older than this specone ({__version__}):"
        text += f" update it with {fix}"
    else:
        text = f"{count} specone skill copies in {where} are older than this specone"
        text += f" ({__version__}): update them with {fix}"
    return {"count": count, "folders": folders, "text": text}


_BARE_SPECONE_RE = re.compile(r"(?<![\w./-])specone(?= [a-z])")


def with_launcher(data: Mapping[str, Any], launcher: str) -> dict[str, Any]:
    "."











    out = dict(data)
    for key in ("reason", "command", "cli_command", "owner_command"):
        value = out.get(key)
        if isinstance(value, str):
            out[key] = _BARE_SPECONE_RE.sub(launcher, value)
    return out


HUMAN_ONLY_ACTIONS = ("approve", "re-approve", "developer review")


def human_step(data: Mapping[str, Any]) -> bool:
    "."





    if not data["cli_command"] or data["action"] not in HUMAN_ONLY_ACTIONS:
        return False
    return data["action"] != "re-approve" or bool(data["command"] == data["cli_command"])


def next_text(data: Mapping[str, Any]) -> str:
    "."










    text = f"{data['action']}: {data['reason']}"
    if human_step(data):
        return f"{text}\n  you run: {data['cli_command']}"
    command = data["command"] or data["cli_command"]
    if command:
        text += f"\n  run: {command}"
    return text


def run_handoff(args: argparse.Namespace, project: Project) -> Result:
    "."











    if not args.takeover and not args.note.strip():
        raise UsageError("--note must not be empty")
    spec = find_spec(project, args.id)
    note = args.note
    if args.takeover:
        from specone.claims import Claims, describe_owner

        if args.task:
            design = load_design(spec)
            if not design or not any(t.id == args.task for t in design.tasks):
                raise SpeconeError(f"no task {args.task} in design.md")
        sid = cast(str, spec.id)
        claims = Claims(project)
        claim = claims.record(sid, args.by, takeover=True)
        summary = "No shared build record available."
        if claim:
            summary = "Takeover by " + describe_owner(claim)
            if claim["history"]:
                summary += "\nHanded over from " + describe_owner(claim["history"][-1])
        note = (note.strip() + "\n" + summary).strip()
    data = write_handoff(project, spec, note, args.task)
    if args.takeover and claim:
        data["claim"] = claim
    return Result(HANDOFF_SCHEMA, data, 0, f"wrote {data['file']}")
