"""Action inputs: parsing, defaults and checks (ACTION-IO-AC02, AC03).

`action.yml` passes each input as `SPECONE_REVIEW_<NAME>` (upper case, `-` to
`_`). An absent or empty variable means "use the default".
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Literal, cast

from specone_review.errors import InputError, ReviewError
from specone_review.findings import Severity
from specone_review.workspace import head_file

MAX_CONFIG_BYTES = 1_000_000

Provider = Literal["anthropic", "openai"]
Mode = Literal["both", "analyze", "publish"]

PROVIDERS = ("anthropic", "openai")
MODES = ("both", "analyze", "publish")
SEVERITIES = ("blocker", "major", "minor", "nit")
BOOLEANS = ("true", "false")
BASE_URLS = {"anthropic": "https://api.anthropic.com", "openai": "https://api.openai.com/v1"}
DEFAULT_SPECS_PATH = "specs/features"
# Refs that hold branches, tags or pull requests: the store must never move them.
RESERVED_REFS = ("refs/heads/", "refs/tags/", "refs/pull/", "refs/remotes/")
_BAD_REF_RE = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]|\.\.|@\{|//|/\.|\.lock(/|$)|[./]$")

DEFAULTS = {
    "llm-provider": "anthropic",
    "mode": "both",
    "min-severity": "major",
    "max-comments": "10",
    "reproduce": "2",
    "fail-on": "blocker",
    "sarif": "true",
    "correctness": "false",
    "state-ref": "refs/specone-review/state",
    "budget-usd": "1.00",
    "max-input-tokens": "200000",
    "max-files": "300",
    "max-diff-lines": "5000",
}


@dataclass(frozen=True)
class Inputs:
    """Every action input, checked and with defaults applied (ACTION-IO-AC02).

    `repr` leaves out the API key and the GitHub token, so a log line or
    traceback that prints the inputs shows neither.
    """

    api_key: str = field(repr=False)
    llm_provider: Provider
    llm_base_url: str
    llm_model: str | None
    github_token: str = field(repr=False)
    mode: Mode
    specs_path: str
    min_severity: Severity
    max_comments: int
    reproduce: Literal[1, 2]
    fail_on: Severity | None  # None means "never"
    sarif: bool
    correctness: bool
    state_ref: str
    budget_usd: Decimal
    max_input_tokens: int
    max_files: int
    max_diff_lines: int


def env_name(name: str) -> str:
    """Returns the environment variable that carries input `name`."""
    return "SPECONE_REVIEW_" + name.upper().replace("-", "_")


def config_specs_dir(root: Path) -> str | None:
    """Returns `specs_dir` from `<root>/.specone/config.toml`, or None when unset.

    Raises:
        ReviewError: The file is not UTF-8 text or not valid TOML.
    """
    folder = root / ".specone"
    path = folder / "config.toml"
    # Pull request content: never through a symlink, never from outside the
    # checkout, never a huge file (AC05, ACTION-HARDENING-AC01).
    if (
        folder.is_symlink()
        or path.is_symlink()
        or head_file(root, ".specone/config.toml") is None
        or path.stat().st_size > MAX_CONFIG_BYTES
    ):
        return None
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:  # ACTION-HARDENING-AC02
        raise ReviewError(".specone/config.toml is not UTF-8 text") from None
    except tomllib.TOMLDecodeError as err:
        raise ReviewError(f".specone/config.toml is not valid TOML: {err}") from None
    value = config.get("specs_dir")
    return value if isinstance(value, str) and value else None


MAX_DIGITS = 9


def _invalid(name: str, value: str, allowed: str) -> InputError:
    return InputError(f"invalid input `{name}`: {value!r}; allowed: {allowed}")


def _choice(name: str, value: str, choices: tuple[str, ...]) -> str:
    if value not in choices:
        raise _invalid(name, value, ", ".join(choices))
    return value


def _integer(name: str, value: str, minimum: int) -> int:
    allowed = f"a whole number of at least {minimum}"
    # INPUT-ROBUST-AC09: no real limit needs more than 9 digits, and int() refuses
    # strings over 4,300 digits with a ValueError.
    if not (value.isascii() and value.isdigit()) or len(value) > MAX_DIGITS:
        raise _invalid(name, value, allowed)
    number = int(value)
    if number < minimum:
        raise _invalid(name, value, allowed)
    return number


def _budget(name: str, value: str) -> Decimal:
    allowed = "an amount in US dollars of at least 0, such as 1.00"
    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise _invalid(name, value, allowed) from None
    if not amount.is_finite() or amount < 0:
        raise _invalid(name, value, allowed)
    return amount


def _relative_path(name: str, value: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or PureWindowsPath(value).drive or "\\" in value or ".." in path.parts:
        raise _invalid(name, value, "a repository-relative path using `/`, without `..`")
    return value


def _state_ref(name: str, value: str) -> str:
    """Checks `state-ref`: a valid git ref name under `refs/`, not a branch, tag or PR ref."""
    reserved = ", ".join(RESERVED_REFS)
    allowed = f"a git ref name under refs/, such as refs/specone-review/state, not under {reserved}"
    if (
        not value.startswith("refs/")
        or value.startswith(RESERVED_REFS)
        or _BAD_REF_RE.search(value)
    ):
        raise _invalid(name, value, allowed)
    return value


def parse_inputs(env: Mapping[str, str], config_specs_dir: str | None) -> Inputs:
    """Reads, checks and completes the action inputs.

    Args:
        env: The process environment.
        config_specs_dir: `specs_dir` from `.specone/config.toml`, if set.

    Returns:
        The inputs.

    Raises:
        InputError: An input is invalid; the message names it and the
            allowed values (ACTION-IO-AC03).
    """

    def get(name: str) -> str:
        return env.get(env_name(name), "").strip() or DEFAULTS.get(name, "")

    provider = cast(Provider, _choice("llm-provider", get("llm-provider"), PROVIDERS))
    mode = cast(Mode, _choice("mode", get("mode"), MODES))
    base_url = get("llm-base-url") or BASE_URLS[provider]
    if not base_url.startswith("https://"):
        raise _invalid("llm-base-url", base_url, "an https:// URL")
    model = get("llm-model") or None
    # Without a key, `mode: both` makes no LLM call, so it needs no model
    # (ACTION-IO-AC07); with a key, or in `mode: publish`, it is required (AC02).
    no_llm = mode == "analyze" or (mode == "both" and not get("api-key"))
    if model is None and not no_llm:
        raise InputError(f"input `llm-model` is required in mode {mode}; set it to a model name")
    fail_on = _choice("fail-on", get("fail-on"), (*SEVERITIES, "never"))
    state_ref = _state_ref("state-ref", get("state-ref"))
    return Inputs(
        api_key=get("api-key"),
        llm_provider=provider,
        llm_base_url=base_url.rstrip("/"),
        llm_model=model,
        github_token=get("github-token"),
        mode=mode,
        specs_path=_relative_path(
            "specs-path", get("specs-path") or config_specs_dir or DEFAULT_SPECS_PATH
        ),
        min_severity=Severity.parse(_choice("min-severity", get("min-severity"), SEVERITIES)),
        max_comments=_integer("max-comments", get("max-comments"), 0),
        reproduce=cast(Literal[1, 2], int(_choice("reproduce", get("reproduce"), ("1", "2")))),
        fail_on=None if fail_on == "never" else Severity.parse(fail_on),
        sarif=_choice("sarif", get("sarif"), BOOLEANS) == "true",
        correctness=_choice("correctness", get("correctness"), BOOLEANS) == "true",
        state_ref=state_ref,
        budget_usd=_budget("budget-usd", get("budget-usd")),
        max_input_tokens=_integer("max-input-tokens", get("max-input-tokens"), 1),
        max_files=_integer("max-files", get("max-files"), 1),
        max_diff_lines=_integer("max-diff-lines", get("max-diff-lines"), 1),
    )
