"""Advisory worktree ownership. Only an explicit takeover replaces another owner."""

from __future__ import annotations

import json
import math
import os
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from specone.command import SpeconeError
from specone.project import Project
from specone.secrets import git_text, mask_secret_values, real_path
from specone.spec import SPEC_ID_RE
from specone.state import load_state, locked, now_iso, state_path, write_json_atomic


class Claims:
    """Resolve the Git location once per command, including multi-spec status."""

    def __init__(self, project: Project) -> None:
        """Locate repository metadata and read the stall threshold."""
        self.project = project
        self.root = project.root
        common = git_text(self.root, "rev-parse", "--git-common-dir")
        self.directory = self.root / common / "specone" / "claims" if common else None
        self.branch = ""
        settings = project.config.get("agents")
        hours = settings.get("stall_hours") if isinstance(settings, dict) else None
        self.hours = (
            hours
            if isinstance(hours, (int, float))
            and not isinstance(hours, bool)
            and 0 < hours < math.inf
            else 6
        )

    def _path(self, spec_id: str) -> Path | None:
        if not self.directory or not SPEC_ID_RE.fullmatch(spec_id):
            return None
        path = self.directory / (spec_id + ".json")
        if any(p.is_symlink() for p in (path.parent.parent, path.parent, path)):
            return None
        return path

    def _finished(self, spec_id: str, folder: str) -> bool:
        """Tell whether the spec is done or cancelled in `folder` (CLAIM-DONE).

        The folder comes from a record, so only the spec's state file is read there.

        Args:
            spec_id: The spec ID.
            folder: The project root that builds the spec. This project's state
                decides when the folder or its state file is missing.

        Returns:
            True when finished; False also for a state that cannot be read.
        """
        try:
            project, path = self.project, state_path(self.project, spec_id)
            root = Path(folder)
            there = root / path.relative_to(self.root)
            try:
                os.lstat(there)
            except (FileNotFoundError, NotADirectoryError):
                pass
            else:
                if not real_path(there).is_relative_to(real_path(root)):
                    return False
                project, path = replace(project, root=root), there
            return load_state(project, spec_id, path=path)["state"] in ("done", "cancelled")
        except (OSError, SpeconeError, ValueError, RecursionError):
            return False

    def read(self, spec_id: str) -> dict[str, Any]:
        """Read a snapshot and derive freshness and `finished` without rewriting it."""
        try:
            path = self._path(spec_id)
            if not path or not path.is_file() or path.stat().st_size > 1_000_000:
                return {}
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("history"), list):
                return {}
            if not all(isinstance(data.get(k), str) for k in ("folder", "branch", "tool", "at")):
                return {}
            if any(
                not isinstance(item, dict)
                or not all(
                    isinstance(item.get(k), str)
                    for k in ("folder", "branch", "tool", "at", "handed_over_at")
                )
                for item in data["history"]
            ):
                return {}
            age = datetime.now(UTC) - datetime.fromisoformat(data["at"])
            data["stalled"] = age.total_seconds() / 3600 > self.hours
            if not data.get("finished") and self._finished(spec_id, data["folder"]):
                data["finished"] = True  # CLAIM-DONE-AC01: left open by an older version
            return data
        except (OSError, ValueError, TypeError, OverflowError, RecursionError):
            return {}

    def elsewhere(self, claim: dict[str, Any]) -> bool:
        """Compare both the working folder and the branch."""
        if not self.branch:
            self.branch = git_text(self.root, "symbolic-ref", "--short", "HEAD") or "detached"
        return bool(claim and (claim["folder"] != str(self.root) or claim["branch"] != self.branch))

    def record(
        self, spec_id: str, tool: str, *, takeover: bool = False, finish: bool = False
    ) -> dict[str, Any]:
        """Serialize competing writers and keep the previous owner's activity intact."""
        try:
            path = self._path(spec_id)
            if not path or (finish and not path.exists()):
                return {}
            if not finish and self._finished(spec_id, str(self.root)):
                return {}  # CLAIM-DONE-AC01: a finished spec has no build
            with locked(path):
                old = self.read(spec_id)
                if finish:  # FIX-BATCH-FOUR-AC01: done or cancelled from any folder or branch
                    if old:
                        write_json_atomic(path, {**old, "finished": True})
                    return {}
                if self.elsewhere(old) and not old.get("finished") and not takeover:
                    return old
                history = old.get("history", [])
                stamp = now_iso()
                if takeover and old and not old.get("finished"):
                    history = [
                        *history,
                        {k: old[k] for k in ("folder", "branch", "tool", "at")}
                        | {"handed_over_at": stamp},
                    ]
                data = {
                    "folder": str(self.root),
                    "branch": self.branch,
                    "tool": mask_secret_values(tool or "unknown"),
                    "at": stamp,
                    "history": history,
                }
                write_json_atomic(path, data)
                return {**data, "stalled": False}
        except (OSError, SpeconeError, ValueError, RecursionError):
            return {}

    def move(self, spec_id: str) -> None:
        """After `specone branch` switched this folder, the claim names its new branch.

        Only an open claim of this folder moves; with no claim none is made
        (FIX-BATCH-FOUR-AC01).
        """
        try:
            path = self._path(spec_id)
            if not path or not path.exists():
                return
            with locked(path):
                old = self.read(spec_id)
                if not old or old.get("finished") or old["folder"] != str(self.root):
                    return
                self.branch = git_text(self.root, "symbolic-ref", "--short", "HEAD") or "detached"
                old.pop("stalled", None)
                write_json_atomic(path, {**old, "branch": self.branch})
        except (OSError, SpeconeError, ValueError, RecursionError):
            return

    def describe(self, spec_id: str, data: dict[str, Any], claim: dict[str, Any]) -> str:
        """Attach the optional structured fields and return a terminal-safe message."""
        if not claim or claim.get("finished"):
            return ""
        data["claim"] = claim
        message = describe_owner(claim)
        if self.elsewhere(claim):
            message = (
                f"build_elsewhere: {message}. Wait or run specone handoff {spec_id} --takeover"
            )
            # INPUT-ROBUST-AC02: keep the spec warnings next already holds.
            data["warnings"] = [
                *data.get("warnings", []),
                {"code": "build_elsewhere", "message": message},
            ]
        return message


def describe_owner(claim: dict[str, Any]) -> str:
    """Render owner information on one safe line."""
    label = "stalled" if claim.get("stalled") else "active"
    message = f"{label}: {claim['tool']} in {claim['folder']} ({claim['branch']}), "
    message += f"last activity {claim['at']}"
    return "".join(c if c.isprintable() else "?" for c in message)
