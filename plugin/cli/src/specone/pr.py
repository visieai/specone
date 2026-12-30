"""`specone pr <ID>`: push a done spec's branch and open its PR (spec: FLOW-SHIP-AC02).

The skills run it only after the user's yes. Git and `gh` run with argument
lists, never through a shell, and never with `--force`. The PR title is the
first line of the spec's `pr.md`; the rest is the description.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

from specone import branch
from specone.command import Result, SpeconeError, Subparsers, add_command
from specone.project import Project
from specone.secrets import find_program, git, git_text, mask_secret_values, read_text_bounded
from specone.state import find_spec, load_state, local_file, write_text_atomic

SCHEMA = "specone.pr/1"
PR_FILE = "pr.md"


def register(subparsers: Subparsers) -> None:
    "."




    parser = add_command(
        subparsers, "pr", "push a done spec's branch and open its pull request (after a yes)"
    )
    parser.add_argument("id", metavar="ID", help="spec ID")
    parser.set_defaults(run=run)


def main_branch(root: Path) -> str:
    "."
    remote_head = git_text(root, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if remote_head and remote_head.startswith("origin/"):
        return remote_head.removeprefix("origin/")
    for name in ("main", "master"):
        if git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}") is not None:
            return name
    return "main"


def _manual(name: str, base: str, title: str, pr_file: str) -> list[str]:
    "."
    return [
        f"git push -u origin {shlex.quote(name)}",
        f"tail -n +2 {shlex.quote(pr_file)} | gh pr create --base {shlex.quote(base)} "
        f"--title {shlex.quote(title)} --body-file -",
    ]


def _call(argv: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    "."
    return subprocess.run(
        argv, cwd=root, capture_output=True, text=True, check=False
    )


def run(args: argparse.Namespace, project: Project) -> Result:
    "."









    root = project.root
    spec = find_spec(project, args.id)
    spec_id = str(spec.id)
    data: dict[str, Any] = {
        "id": spec_id,
        "branch": None,
        "base": None,
        "pushed": False,
        "created": False,
        "url": None,
        "error": None,
        "commands": [],
    }

    text = masked = ""

    def failed(error: str) -> Result:
        data["error"] = error
        lines = [error]
        if data["commands"] and masked != text:
            try:
                write_text_atomic(local_file(project, f"{spec_id}.pr.md"), masked)
            except (OSError, SpeconeError) as err:
                data["commands"] = [c for c in data["commands"] if "gh pr create" not in c]
                lines.append(f"cannot write the masked text for the pull request: {err}")
        if data["commands"]:
            lines += ["run these by hand:", *(f"  {c}" for c in data["commands"])]
        return Result(SCHEMA, data, 1, "\n".join(lines))

    state = load_state(project, spec_id).get("state")
    if state != "done":
        return failed(f"{spec_id} is {state}, not done; nothing was pushed")
    if git(root, "rev-parse", "--is-inside-work-tree") is None:
        return failed("specone pr needs a git repository; nothing was pushed")
    name = str(branch.run(argparse.Namespace(id=spec_id, dry_run=True), project).data["branch"])
    base = main_branch(root)
    current = git_text(root, "branch", "--show-current") or ""
    data.update(branch=name, base=base)
    if current != name or current == base:
        return failed(
            f"the current branch is {current or '(none)'}, not {spec_id}'s branch {name}; "
            f"run `specone branch {spec_id}` first; nothing was pushed"
        )
    pr_rel = (PurePosixPath(spec.rel_path).parent / PR_FILE).as_posix()
    try:
        text = read_text_bounded(root / pr_rel).replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError) as err:
        return failed(f"cannot read {pr_rel}: {err}; nothing was pushed")

    masked = str(mask_secret_values(text))
    title, _sep, body = masked.partition("\n")
    title = title.strip()
    by_hand = pr_rel if masked == text else f".specone/state/{spec_id}.pr.md"
    data["commands"] = _manual(name, base, title, by_hand)
    git_program = find_program("git")
    gh = find_program("gh")
    if gh is None or git_program is None:
        missing = "gh (GitHub's command line tool)" if gh is None else "git"
        return failed(f"{missing} is not installed; nothing was pushed")
    if git(root, "remote", "get-url", "origin") is None:
        return failed("this repository has no remote named origin; nothing was pushed")
    push = _call([git_program, "push", "-u", "origin", name], root)
    if push.returncode != 0:
        return failed((push.stderr + push.stdout).strip() or f"git push exited {push.returncode}")
    data["pushed"] = True
    data["commands"] = data["commands"][1:]
    listed = _call([gh, "pr", "list", "--head", name, "--state", "open", "--json", "url"], root)
    if listed.returncode != 0:
        return failed((listed.stderr + listed.stdout).strip() or "gh pr list failed")
    try:
        found = json.loads(listed.stdout or "[]")
    except ValueError:
        found = []
    urls = [i["url"] for i in found if isinstance(i, dict) and isinstance(i.get("url"), str)]
    if urls:
        data.update(url=urls[0], commands=[])
        return Result(SCHEMA, data, 0, f"pushed {name}; a pull request is open: {urls[0]}")
    handle, body_path = tempfile.mkstemp(prefix="specone-pr-", suffix=".md")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(body)
        argv = [gh, "pr", "create", "--base", base, "--title", title, "--body-file", body_path]
        created = _call(argv, root)
    finally:
        os.unlink(body_path)
    if created.returncode != 0:
        return failed((created.stderr + created.stdout).strip() or "gh pr create failed")
    url = created.stdout.strip().splitlines()[-1] if created.stdout.strip() else None
    data.update(created=True, url=url, commands=[])
    return Result(SCHEMA, data, 0, f"pushed {name}; opened the pull request: {url}")
