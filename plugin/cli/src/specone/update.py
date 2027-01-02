"""Tells the user when a newer specone release is out (UPDATE-NOTICE).

Only `specone next` calls `check`. It asks GitHub at most once a day (4 hours
after a failure), waits at most 2 seconds and sends no project or user data.
`specone upgrade` uses `fetch_latest` too (UPGRADE-CMD).
"""

from __future__ import annotations

import datetime
import json
import os
import re
import tempfile
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from specone import __version__

URL = "https://api.github.com/repos/visieai/specone/releases/latest"
TIMEOUT_S = 2
# The whole request, DNS and a slow-drip body included (review F1).
DEADLINE_S: float = TIMEOUT_S
MAX_AGE_S = 24 * 3600
RETRY_S = 4 * 3600  # after a failed check
MAX_RESPONSE_BYTES = 1024 * 1024
_TAG_RE = re.compile(r"v?(\d{1,9})\.(\d{1,9})\.(\d{1,9})")
# UPDATE-NOTICE-AC05: the causes of a failed check and their fixed words.
CAUSES = {
    "certificate": "certificate problem",
    "network": "network problem",
    "github-limit": "GitHub limit",
    "other": "other problem",
}
FAILED_DAYS = 3
QUIET_DAYS = 7


def enabled(config: dict[str, Any]) -> bool:
    """Whether the check may run (UPDATE-NOTICE-AC02).

    Off when `SPECONE_NO_UPDATE_CHECK` is set (not `0`), `CI` is set (not
    `false`) or `[updates] check = false`.
    """
    off = os.environ.get("SPECONE_NO_UPDATE_CHECK") or "0"
    ci = os.environ.get("CI") or "false"
    updates = config.get("updates")
    stopped = isinstance(updates, dict) and updates.get("check") is False
    return off == "0" and ci == "false" and not stopped


def parse(version: object) -> tuple[int, int, int] | None:
    """Reads `X.Y.Z` (with an optional `v`) as three numbers, else None."""
    if not isinstance(version, str):
        return None
    match = _TAG_RE.fullmatch(version.strip())
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def cache_file() -> Path:
    """The cache file in the user cache folder (UPDATE-NOTICE constraints)."""
    local = os.environ.get("LOCALAPPDATA") if os.name == "nt" else None
    base = local or os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "specone" / "latest-release.json"


@dataclass(frozen=True)
class _Cache:
    """What the cache file holds (UPDATE-NOTICE-AC01, AC05)."""

    checked_at: float
    latest: str | None  # None after a failed check
    failed_days: int = 0  # since the last success
    failed_on: datetime.date | None = None  # the last of them
    cause: str | None = None  # a key of `CAUSES`
    shown_on: datetime.date | None = None  # when the failure line was last shown first

    def fresh(self, now: float) -> bool:
        """Whether no new request is due."""
        return now - self.checked_at < (RETRY_S if self.latest is None else MAX_AGE_S)


def _day(now: float) -> datetime.date:
    """The UTC date of a time."""
    return datetime.datetime.fromtimestamp(now, datetime.UTC).date()


def _past_day(value: object, today: datetime.date) -> datetime.date | None:
    """A stored date up to today; None for anything else."""
    try:
        day = datetime.date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return day if day is not None and day <= today else None


def _read_cache(path: Path, now: float) -> _Cache | None:
    """The cache, without its bad failure fields; None when broken or of the future."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        checked = float(data["checked_at"])
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return None
    if not checked <= now:
        return None
    latest, days, cause = data.get("latest"), data.get("failed_days"), data.get("cause")
    today = _day(now)
    return _Cache(
        checked,
        latest if isinstance(latest, str) else None,
        days if type(days) is int and days > 0 else 0,
        _past_day(data.get("failed_on"), today),
        cause if isinstance(cause, str) and cause in CAUSES else None,
        _past_day(data.get("shown_on"), today),
    )


def _write_cache(path: Path, cache: _Cache) -> bool:
    """Writes the cache atomically; False on any failure (UPDATE-NOTICE-AC01)."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=".latest-", suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                json.dump(vars(cache), out, default=str)  # a date as YYYY-MM-DD
            os.replace(tmp, path)
        except OSError:
            os.unlink(tmp)
            return False
    except OSError:
        return False
    return True


def _cause(error: BaseException) -> str:
    """The fixed cause of a failed request, by the error's type only (AC05)."""
    import ssl
    import urllib.error

    if isinstance(error, urllib.error.HTTPError):
        return "github-limit" if error.code in (403, 429) else "other"
    if isinstance(error, urllib.error.URLError) and isinstance(error.reason, BaseException):
        error = error.reason
    if isinstance(error, ssl.SSLCertVerificationError):
        return "certificate"
    if isinstance(error, OSError) and not isinstance(error, ssl.SSLError):
        return "network"
    return "other"


def _fetch(timeout: float) -> tuple[str | None, str]:
    """Asks GitHub for the latest release: (tag, "") or (None, cause)."""
    import urllib.request  # slow to load, and most runs use the day's cache

    request = urllib.request.Request(URL, headers={"User-Agent": f"specone/{__version__}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (fixed https URL)
            body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            return None, "other"
        data = json.loads(body.decode("utf-8"))
    except Exception as error:  # UPDATE-NOTICE-AC01: never an error, only its cause
        return None, _cause(error)
    tag = data.get("tag_name") if isinstance(data, dict) else None
    return (tag, "") if isinstance(tag, str) else (None, "other")


def fetch_latest(seconds: float, timeout: float = TIMEOUT_S) -> tuple[str | None, str]:
    """`_fetch` stopped after `seconds` in all (UPDATE-NOTICE-AC01, review F1).

    The socket timeout does not bound the name lookup or a slow body, so it
    runs in a daemon thread, left behind when the time is up. Returns the
    release tag and "", or None and a key of `CAUSES`.
    """
    found: list[tuple[str | None, str]] = []
    worker = threading.Thread(target=lambda: found.append(_fetch(timeout)), daemon=True)
    worker.start()
    worker.join(seconds)
    return found[0] if found else (None, "network")


def _checked(now: float) -> tuple[Path, _Cache] | None:
    """The cache, after a new request when one is due (UPDATE-NOTICE-AC01).

    None when there is no home folder or the cache cannot be written.
    """
    try:
        path = cache_file()
    except (RuntimeError, OSError, KeyError):
        return None
    old = _read_cache(path, now)
    if old is not None and old.fresh(now):
        return path, old
    latest, cause = fetch_latest(DEADLINE_S)
    old = old or _Cache(now, None)
    new = _Cache(now, latest, shown_on=old.shown_on)
    if latest is None:
        today = _day(now)
        days = old.failed_days + (old.failed_on != today)
        new = replace(new, failed_days=days, failed_on=today, cause=cause)
    return (path, new) if _write_cache(path, new) else None


def in_plugin(cli: Path, env: Mapping[str, str]) -> bool:
    """Whether a CLI runs from an installed Claude Code plugin.

    `cli` is the resolved `cli/bin/specone` path. Plugins are copied to
    `<plugins root>/cache/<marketplace>/<plugin>/<version>/`; the root is
    `~/.claude/plugins` or `CLAUDE_CODE_PLUGIN_CACHE_DIR` (plugins loading
    reference, read 2026-12-01). `CLAUDE_PLUGIN_ROOT` is not set in the Bash
    tool, so the layout is checked too, with the specone manifest in it.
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
    """Whether specone runs from a repo copy in the project (UPDATE-NOTICE-AC04).

    `.specone/bin/specone` runs such a copy; a venv has `site-packages/specone`.
    """
    parts = where.parts
    return where.is_relative_to(root) and parts[-4:] == ("plugin", "cli", "src", "specone")


def _launcher_mode(root: Path) -> str | None:
    """The mode of the project's `.specone/bin/specone`, or None (UPDATE-NOTICE-AC04)."""
    from specone.init import LAUNCHER_PATH, MODE_RE, _json_value  # init imports this module

    try:
        return _json_value(MODE_RE, (root / LAUNCHER_PATH).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None


def notice_text(latest: str, current: str, where: Path, root: Path) -> str:
    """The notice line for the install type of the package in `where` (UPDATE-NOTICE-AC04)."""
    plugin = in_plugin(where.parent.parent / "bin" / "specone", os.environ)
    mode = _launcher_mode(root)
    if mode == "plugin" if plugin else mode == "relative" and _in_checkout(where, root):
        how = "`.specone/bin/specone upgrade`"
    elif plugin:
        how = (
            "`claude plugin marketplace update specone`, then "
            "`claude plugin update specone@specone` (`--scope project` for a project install), "
            "restart, then `/specone:init` (docs/install.md)"
        )
    else:
        how = "`specone upgrade`"
    return f"specone {latest} is out (you have {current}). Update: {how}"


def check(config: dict[str, Any], root: Path, now: float | None = None) -> dict[str, str] | None:
    """The `update` field of `specone next` (UPDATE-NOTICE-AC03, AC05).

    `{current, latest, text}` when a higher release is out, the same with
    `check_failed` when checks fail for days, else None.
    """
    if not enabled(config):
        return None
    now = time.time() if now is None else now
    checked = _checked(now)
    if checked is None:
        return None
    path, cache = checked
    if cache.latest is None:
        return _failure(path, cache, _day(now))
    new, running = parse(cache.latest), parse(__version__)
    if new is None or running is None or new <= running:
        return None
    latest = ".".join(map(str, new))
    text = notice_text(latest, __version__, Path(__file__).resolve().parent, root)
    return {"current": __version__, "latest": latest, "text": text}


def _failure(path: Path, cache: _Cache, today: datetime.date) -> dict[str, str] | None:
    """The line for repeated failures, on one day a week (UPDATE-NOTICE-AC05)."""
    if cache.cause is None or cache.failed_days < FAILED_DAYS:
        return None
    if cache.shown_on != today:
        if cache.shown_on is not None and (today - cache.shown_on).days < QUIET_DAYS:
            return None
        if not _write_cache(path, replace(cache, shown_on=today)):
            return None
    text = (
        f"specone could not check for updates ({CAUSES[cache.cause]}). Fix it: "
        "https://visieai.github.io/specone/install/#update-check-fails "
        "or turn it off: SPECONE_NO_UPDATE_CHECK=1"
    )
    # `latest` is a required string.
    return {
        "current": __version__,
        "latest": __version__,
        "text": text,
        "check_failed": cache.cause,
    }
