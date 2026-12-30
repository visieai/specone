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
import ssl
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from specone import __version__

URL = "https://api.github.com/repos/visieai/specone/releases/latest"
TIMEOUT_S = 2

DEADLINE_S: float = TIMEOUT_S
MAX_AGE_S = 24 * 3600
RETRY_S = 4 * 3600
MAX_RESPONSE_BYTES = 1024 * 1024
_TAG_RE = re.compile(r"v?(\d{1,9})\.(\d{1,9})\.(\d{1,9})")

CAUSES = {
    "certificate": "certificate problem",
    "network": "network problem",
    "github-limit": "GitHub limit",
    "other": "other problem",
}
FAILED_DAYS = 3
QUIET_DAYS = 7


def enabled(config: dict[str, Any]) -> bool:
    "."




    off = os.environ.get("SPECONE_NO_UPDATE_CHECK") or "0"
    ci = os.environ.get("CI") or "false"
    updates = config.get("updates")
    stopped = isinstance(updates, dict) and updates.get("check") is False
    return off == "0" and ci == "false" and not stopped


def parse(version: object) -> tuple[int, int, int] | None:
    "."
    if not isinstance(version, str):
        return None
    match = _TAG_RE.fullmatch(version.strip())
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def cache_file() -> Path:
    "."
    local = os.environ.get("LOCALAPPDATA") if os.name == "nt" else None
    base = local or os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "specone" / "latest-release.json"


@dataclass(frozen=True)
class _Cache:
    "."

    checked_at: float
    latest: str | None
    failed_days: int = 0
    failed_on: datetime.date | None = None
    cause: str | None = None
    shown_on: datetime.date | None = None

    def fresh(self, now: float) -> bool:
        "."
        return now - self.checked_at < (RETRY_S if self.latest is None else MAX_AGE_S)


def _day(now: float) -> datetime.date:
    "."
    return datetime.datetime.fromtimestamp(now, datetime.UTC).date()


def _past_day(value: object, today: datetime.date) -> datetime.date | None:
    "."
    try:
        day = datetime.date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return day if day is not None and day <= today else None


def _read_cache(path: Path, now: float) -> _Cache | None:
    "."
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
    "."
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=".latest-", suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                json.dump(vars(cache), out, default=str)
            os.replace(tmp, path)
        except OSError:
            os.unlink(tmp)
            return False
    except OSError:
        return False
    return True


def _cause(error: BaseException) -> str:
    "."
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
    "."
    request = urllib.request.Request(URL, headers={"User-Agent": f"specone/{__version__}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            return None, "other"
        data = json.loads(body.decode("utf-8"))
    except Exception as error:
        return None, _cause(error)
    tag = data.get("tag_name") if isinstance(data, dict) else None
    return (tag, "") if isinstance(tag, str) else (None, "other")


def fetch_latest(seconds: float, timeout: float = TIMEOUT_S) -> tuple[str | None, str]:
    "."





    found: list[tuple[str | None, str]] = []
    worker = threading.Thread(target=lambda: found.append(_fetch(timeout)), daemon=True)
    worker.start()
    worker.join(seconds)
    return found[0] if found else (None, "network")


def _checked(now: float) -> tuple[Path, _Cache] | None:
    "."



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
    "."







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
    "."



    parts = where.parts
    return where.is_relative_to(root) and parts[-4:] == ("plugin", "cli", "src", "specone")


def _launcher_mode(root: Path) -> str | None:
    "."
    from specone.init import LAUNCHER_PATH, MODE_RE, _json_value

    try:
        return _json_value(MODE_RE, (root / LAUNCHER_PATH).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None


def notice_text(latest: str, current: str, where: Path, root: Path) -> str:
    "."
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
    "."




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
    "."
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

    return {
        "current": __version__,
        "latest": __version__,
        "text": text,
        "check_failed": cache.cause,
    }
