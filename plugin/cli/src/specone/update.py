"""Tells the user when a newer specone release is out (UPDATE-NOTICE).

Only `specone next` calls `check`. It asks GitHub at most once a day, waits at
most 2 seconds, sends no project or user data and stays silent on any failure.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from specone import __version__

URL = "https://api.github.com/repos/visieai/specone/releases/latest"
TIMEOUT_S = 2
# The whole request, DNS and a slow-drip body included (review F1).
DEADLINE_S: float = TIMEOUT_S
MAX_AGE_S = 24 * 3600
MAX_RESPONSE_BYTES = 1024 * 1024
_TAG_RE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")
_REPO = "https://github.com/visieai/specone.git"


def enabled(config: dict[str, Any]) -> bool:
    """Whether the check may run (UPDATE-NOTICE-AC02).

    Args:
        config: The project config.

    Returns:
        False when `SPECONE_NO_UPDATE_CHECK` is set (not `0`), `CI` is set (not
        `false`) or `[updates] check = false`; else True.
    """
    off = os.environ.get("SPECONE_NO_UPDATE_CHECK", "")
    ci = os.environ.get("CI", "")
    updates = config.get("updates")
    if off and off != "0":
        return False
    if ci and ci != "false":
        return False
    return not (isinstance(updates, dict) and updates.get("check") is False)


def parse(version: object) -> tuple[int, int, int] | None:
    """Reads `X.Y.Z` (with an optional `v`) as three numbers, else None."""
    if not isinstance(version, str):
        return None
    match = _TAG_RE.fullmatch(version.strip())
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def cache_file() -> Path:
    """The cache file in the user cache folder (UPDATE-NOTICE constraints)."""
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        base = Path(os.environ["LOCALAPPDATA"])
    elif os.environ.get("XDG_CACHE_HOME"):
        base = Path(os.environ["XDG_CACHE_HOME"])
    else:
        base = Path.home() / ".cache"
    return base / "specone" / "latest-release.json"


def _read_cache(path: Path, now: float) -> tuple[bool, str | None]:
    """Returns (fresh, latest); a broken, old or future cache is not fresh."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        checked = float(data["checked_at"])
    except (OSError, ValueError, TypeError, KeyError):
        return False, None
    if not 0 <= now - checked < MAX_AGE_S:
        return False, None
    latest = data.get("latest")
    return True, latest if isinstance(latest, str) else None


def _write_cache(path: Path, now: float, latest: str | None) -> bool:
    """Writes the cache atomically; False on any failure (UPDATE-NOTICE-AC01)."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=".latest-", suffix=".tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump({"checked_at": now, "latest": latest}, out)
        os.replace(tmp, path)
    except OSError:
        return False
    return True


def _fetch() -> str | None:
    """Asks GitHub for the latest release; None on any failure."""
    request = urllib.request.Request(URL, headers={"User-Agent": f"specone/{__version__}"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310 (fixed https URL)
            body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            return None
        data = json.loads(body.decode("utf-8"))
    except Exception:  # UPDATE-NOTICE-AC01: any failure is silent
        return None
    tag = data.get("tag_name") if isinstance(data, dict) else None
    return tag if isinstance(tag, str) else None


def latest_release(now: float | None = None) -> str | None:
    """The latest release tag, from a cache younger than a day or one request.

    None when there is no cache folder (no home folder) or the cache cannot be
    written (UPDATE-NOTICE-AC01: any failure shows no notice).
    """
    now = time.time() if now is None else now
    try:
        path = cache_file()
    except (RuntimeError, OSError, KeyError):
        return None
    fresh, latest = _read_cache(path, now)
    if fresh:
        return latest
    latest = _fetch_within(DEADLINE_S)
    return latest if _write_cache(path, now, latest) else None


def _fetch_within(seconds: float) -> str | None:
    """`_fetch` stopped after `seconds` in all (UPDATE-NOTICE-AC01, review F1).

    The socket timeout bounds each read, not the name lookup or a body that
    trickles in, so the request runs in a daemon thread and is left behind,
    as a failure, when the time is up.
    """
    found: list[str | None] = []
    worker = threading.Thread(target=lambda: found.append(_fetch()), daemon=True)
    worker.start()
    worker.join(seconds)
    return found[0] if found else None


def in_plugin(cli: Path, env: Mapping[str, str]) -> bool:
    """Tells whether a CLI runs from an installed Claude Code plugin.

    Shared by `init` (launcher choice) and the update notice.

    Plugins are copied to `<plugins root>/cache/<marketplace>/<plugin>/<version>/`;
    the root is `~/.claude/plugins` unless `CLAUDE_CODE_PLUGIN_CACHE_DIR` moves
    it (code.claude.com plugins loading reference, read 2026-12-01).
    `CLAUDE_PLUGIN_ROOT` is not set in the Bash tool, so the cache layout
    itself is checked too: the version folder holds a specone manifest.

    Args:
        cli: The resolved `cli/bin/specone` path.
        env: The environment.

    Returns:
        True for a plugin install, False for a checkout or a copy.
    """
    if "/.claude/plugins/" in cli.as_posix():
        return True
    for name in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_CODE_PLUGIN_CACHE_DIR"):
        value = env.get(name)
        if value and cli.is_relative_to(Path(value).resolve()):
            return True
    parents = cli.parents
    if len(parents) < 6 or parents[5].name != "cache" or parents[3].name != "specone":
        return False
    try:
        manifest = json.loads((parents[2] / ".claude-plugin" / "plugin.json").read_bytes())
    except (OSError, ValueError):
        return False
    return isinstance(manifest, dict) and manifest.get("name") == "specone"


def _in_checkout(where: Path, root: Path) -> bool:
    """Tells whether specone runs from a copy in the project (UPDATE-NOTICE-AC04).

    The copy keeps the repo layout `<folder>/plugin/cli/src/specone`, which
    `.specone/bin/specone` runs; a venv install has `site-packages/specone`.
    """
    parts = where.parts
    return where.is_relative_to(root) and parts[-4:] == ("plugin", "cli", "src", "specone")


def _submodule_path(root: Path) -> str | None:
    """The specone submodule folder, relative to the project root.

    Found only in `.gitmodules`, the way `init` finds it; else None (not a
    submodule install, UPDATE-NOTICE-AC04).
    """
    from specone.init import SUBMODULE_CLI, submodule_cli  # init imports this module

    cli = submodule_cli(root)
    if cli is not None:
        folder = cli.parents[len(SUBMODULE_CLI) - 1]
        return folder.relative_to(root.resolve()).as_posix()
    return None


def notice_text(latest: str, current: str, where: Path, root: Path) -> str:
    """The notice line for the install type (UPDATE-NOTICE-AC04).

    Args:
        latest: The newer version, `X.Y.Z`.
        current: The running version.
        where: The folder of the running specone package.
        root: The project root.

    Returns:
        `specone <latest> is out (you have <current>). Update: <how>`.
    """
    cli = where.parent.parent / "bin" / "specone"
    if in_plugin(cli, os.environ):
        how = (
            "`claude plugin marketplace update specone`, then "
            "`claude plugin update specone@specone` (`--scope project` for a project install), "
            "restart, then `/specone:init` "
            "(pinned `#dist-v...` install: `claude plugin marketplace remove specone`, "
            "then `/plugin install specone --marketplace visieai/specone#dist`)"
        )
    elif _in_checkout(where, root) and (path := _submodule_path(root)):
        how = (
            f"`git submodule update --remote {path}`, "
            "then `.specone/bin/specone init` (docs/install.md)"
        )
    else:
        how = (
            f'`uv tool install --force "git+{_REPO}@v{latest}#subdirectory=plugin/cli"`, '
            "then `specone init` (pipx and `@dist`: docs/install.md)"
        )
    return f"specone {latest} is out (you have {current}). Update: {how}"


def check(config: dict[str, Any], root: Path) -> dict[str, str] | None:
    """The `update` field of `specone next` (UPDATE-NOTICE-AC03).

    Args:
        config: The project config.
        root: The project root.

    Returns:
        `{current, latest, text}` when a higher release is out, else None.
    """
    if not enabled(config):
        return None
    tag = latest_release()
    new, now = parse(tag), parse(__version__)
    if new is None or now is None or new <= now:
        return None
    latest = ".".join(map(str, new))
    text = notice_text(latest, __version__, Path(__file__).resolve().parent, root)
    return {"current": __version__, "latest": latest, "text": text}
