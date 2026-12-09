"""The LLM seam: request and reply types, the `LlmClient` protocol and retries.

`post_json` is the one HTTPS helper the provider clients use; it bounds each
call with a 120 s socket timeout and turns every failure into `LlmError`.
`RetryingClient` retries 5xx, 429 and timeouts (PARTIAL-RUNS-AC01).
`AnthropicClient` and `OpenAICompatibleClient` map the providers' replies
to `LlmReply` (COST-NOISE-AC06) and send `system`, then `prefix`, then
`user` (COST-NOISE-AC05). Tests use `tests/support/stub_llm.py` or inject
`post`.
"""

from __future__ import annotations

import http.client
import json
import math
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

LLM_TIMEOUT_S = 120.0
"""Seconds to wait for a reply before the call counts as failed (PARTIAL-RUNS-AC01)."""
RETRY_DELAYS_S = (2.0, 4.0, 8.0)
"""Waits before the 1st, 2nd and 3rd retry; a longer `retry-after` wins."""
MAX_RETRY_AFTER_S = 300.0
"""The longest wait before a retry, whatever `retry-after` says (PARTIAL-RUNS-AC01)."""

_T = TypeVar("_T")


@dataclass(frozen=True)
class LlmRequest:
    """One LLM call: fixed instructions, a cacheable prefix and the data for one AC."""

    system: str
    prefix: str
    user: str
    max_tokens: int


@dataclass(frozen=True)
class LlmReply:
    """The model's text and the token counts it reported.

    Attributes:
        text: The reply text.
        input_tokens: Input tokens charged at the base input price.
        output_tokens: Output tokens.
        cached_input_tokens: Input tokens read from the prompt cache.
        cache_write_input_tokens: Input tokens written to the prompt cache
            (COST-NOISE-AC06). Anthropic: `cache_creation_input_tokens`;
            OpenAI-compatible providers report none.
    """

    text: str
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    cache_write_input_tokens: int = 0


class LlmError(Exception):
    """An LLM call failed.

    Attributes:
        status: The HTTP status; None when no reply came (timeout, network).
        retry_after: The provider's `retry-after` in seconds, or None.
    """

    def __init__(self, status: int | None, retry_after: float | None) -> None:
        """Creates the error."""
        super().__init__(f"LLM call failed: {status if status is not None else 'no reply'}")
        self.status = status
        self.retry_after = retry_after

    @property
    def retryable(self) -> bool:
        """Whether the call may be retried: no reply, 429 or 5xx."""
        return self.status is None or self.status == 429 or self.status >= 500


class LlmClient(Protocol):
    """An LLM provider."""

    def count_input_tokens(self, request: LlmRequest) -> int:
        """Returns the input tokens `request` would use."""

    def complete(self, request: LlmRequest) -> LlmReply:
        """Sends `request` and returns the reply."""


def _seconds(value: str | None) -> float | None:
    """Returns a `retry-after` header as seconds.

    None when absent, not a number, not finite or negative, so an odd value
    never reaches `sleep`.
    """
    try:
        seconds = float(value) if value is not None else None
    except ValueError:
        return None
    return seconds if seconds is not None and math.isfinite(seconds) and seconds >= 0 else None


def post_json(url: str, headers: Mapping[str, str], body: Mapping[str, Any]) -> Any:
    """POSTs a JSON body and returns the parsed JSON reply.

    Args:
        url: The HTTPS endpoint.
        headers: Extra headers (the auth header among them).
        body: The JSON body.

    Returns:
        The parsed reply.

    Every header in `headers` (the key among them) is an unredirected
    header: if the endpoint redirects, urllib sends none of them to the new
    location, and a redirected reply is refused (FORK-SECURITY-AC06).

    Raises:
        LlmError: An HTTP error status, a timeout, a network error (a reset
            or cut-off connection included), a redirect, or a reply that is
            not JSON.
    """
    request = urllib.request.Request(  # noqa: S310 - https URL from the llm-base-url input
        url,
        data=json.dumps(body).encode(),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    for name, value in headers.items():
        request.add_unredirected_header(name, value)
    try:
        with urllib.request.urlopen(request, timeout=LLM_TIMEOUT_S) as response:  # noqa: S310
            if getattr(response, "url", url) != url:
                raise _malformed()
            return json.loads(response.read() or b"null")
    except urllib.error.HTTPError as err:
        retry_after = err.headers.get("retry-after")
        err.close()
        raise LlmError(err.code, _seconds(retry_after)) from None
    except (OSError, ValueError, http.client.HTTPException):
        # URLError and TimeoutError are OSErrors; a reset or closed connection
        # during `read()` is one too, or an `IncompleteRead`/`BadStatusLine`
        # (HTTPException). JSONDecodeError is a ValueError.
        raise LlmError(None, None) from None


Post = Callable[[str, Mapping[str, str], Mapping[str, Any]], Any]
"""POSTs a JSON body and returns the parsed reply (`post_json`; injected in tests)."""

ANTHROPIC_VERSION = "2026-10-21"
"""The `anthropic-version` header sent with every Anthropic call."""


def _malformed() -> LlmError:
    """Returns the error for a reply that lacks the documented fields (not retried)."""
    return LlmError(200, None)


def _count(data: Mapping[str, Any], key: str) -> int:
    """Returns a non-negative integer token count from a usage object (0 when absent)."""
    value = data.get(key) or 0
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise _malformed()
    return value


class AnthropicClient:
    """`LlmClient` for the Anthropic Messages API.

    `POST {base}/v1/messages` with `system`, then one user message whose
    first block is the prefix with `cache_control` and whose second block is
    the user text. The count comes from `/v1/messages/count_tokens`. Token
    mapping (COST-NOISE-AC06): `input_tokens`, `cache_creation_input_tokens`,
    `cache_read_input_tokens`, `output_tokens`.
    """

    def __init__(self, api_key: str, base_url: str, model: str, post: Post = post_json) -> None:
        """Creates the client.

        Args:
            api_key: The `api-key` input; sent only in the `x-api-key` header.
            base_url: The `llm-base-url` input, without a trailing slash.
            model: The `llm-model` input.
            post: The HTTPS helper.
        """
        self._headers = {"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION}
        self._base = base_url.rstrip("/")
        self._model = model
        self._post = post

    def body(self, request: LlmRequest) -> dict[str, Any]:
        """Returns the JSON body of `count_tokens`: model, system, then prefix, then user."""
        content: list[dict[str, Any]] = []
        if request.prefix:
            content.append(
                {"type": "text", "text": request.prefix, "cache_control": {"type": "ephemeral"}}
            )
        content.append({"type": "text", "text": request.user})
        return {
            "model": self._model,
            "system": [{"type": "text", "text": request.system}],
            "messages": [{"role": "user", "content": content}],
        }

    def count_input_tokens(self, request: LlmRequest) -> int:
        """Returns the input tokens `request` would use (`count_tokens`)."""
        data = self._post(
            f"{self._base}/v1/messages/count_tokens", self._headers, self.body(request)
        )
        if not isinstance(data, dict):
            raise _malformed()
        return _count(data, "input_tokens")

    def complete(self, request: LlmRequest) -> LlmReply:
        """Sends `request` and returns the text blocks of the reply and its usage."""
        body = {"model": self._model, "max_tokens": request.max_tokens, **self.body(request)}
        data = self._post(f"{self._base}/v1/messages", self._headers, body)
        if not isinstance(data, dict) or not isinstance(data.get("content"), list):
            raise _malformed()
        usage = data.get("usage")
        if not isinstance(usage, dict):
            raise _malformed()
        text = "".join(
            str(block.get("text", ""))
            for block in data["content"]
            if isinstance(block, dict) and block.get("type") == "text"
        )
        return LlmReply(
            text=text,
            input_tokens=_count(usage, "input_tokens"),
            output_tokens=_count(usage, "output_tokens"),
            cached_input_tokens=_count(usage, "cache_read_input_tokens"),
            cache_write_input_tokens=_count(usage, "cache_creation_input_tokens"),
        )


class OpenAICompatibleClient:
    """`LlmClient` for an OpenAI-compatible Chat Completions endpoint.

    `POST {base}/chat/completions` with a system message, then one user
    message: the prefix, then the user text. There is no count endpoint, so
    the count is the UTF-8 byte length of the request, a safe upper bound.
    Token mapping (COST-NOISE-AC06): `prompt_tokens - cached_tokens`, 0,
    `prompt_tokens_details.cached_tokens`, `completion_tokens`.
    """

    def __init__(self, api_key: str, base_url: str, model: str, post: Post = post_json) -> None:
        """Creates the client.

        Args:
            api_key: The `api-key` input; sent only in the `Authorization` header.
            base_url: The `llm-base-url` input, without a trailing slash.
            model: The `llm-model` input.
            post: The HTTPS helper.
        """
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._base = base_url.rstrip("/")
        self._model = model
        self._post = post

    def body(self, request: LlmRequest) -> dict[str, Any]:
        """Returns the JSON body: system message, then prefix and user in one user message."""
        user = f"{request.prefix}\n\n{request.user}" if request.prefix else request.user
        return {
            "model": self._model,
            "max_tokens": request.max_tokens,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": user},
            ],
        }

    def count_input_tokens(self, request: LlmRequest) -> int:
        """Returns the UTF-8 byte length of the request's text (a token is at least one byte)."""
        return len((request.system + request.prefix + request.user).encode())

    def complete(self, request: LlmRequest) -> LlmReply:
        """Sends `request` and returns the first choice's text and the usage."""
        data = self._post(f"{self._base}/chat/completions", self._headers, self.body(request))
        try:
            text = data["choices"][0]["message"]["content"] or ""
            usage = data["usage"]
            details = usage.get("prompt_tokens_details") or {}
        except (KeyError, IndexError, TypeError, AttributeError):
            raise _malformed() from None
        if not isinstance(text, str) or not isinstance(details, dict):
            raise _malformed()
        prompt = _count(usage, "prompt_tokens")
        cached = min(_count(details, "cached_tokens"), prompt)
        return LlmReply(
            text=text,
            input_tokens=prompt - cached,
            output_tokens=_count(usage, "completion_tokens"),
            cached_input_tokens=cached,
        )


class RetryingClient:
    """Wraps an `LlmClient`: retries a retryable `LlmError` up to 3 times.

    Waits 2, 4 and 8 seconds, or the provider's `retry-after` when longer,
    never more than 300 seconds; after the 3rd retry the last error is
    raised. Other errors are raised at once (PARTIAL-RUNS-AC01).
    """

    def __init__(self, inner: LlmClient, sleep: Callable[[float], None] = time.sleep) -> None:
        """Creates the wrapper.

        Args:
            inner: The provider client.
            sleep: Waits the given seconds (injected in tests).
        """
        self._inner = inner
        self._sleep = sleep

    def _retry(self, call: Callable[[], _T]) -> _T:
        for delay in RETRY_DELAYS_S:
            try:
                return call()
            except LlmError as err:
                if not err.retryable:
                    raise
                self._sleep(min(max(delay, err.retry_after or 0.0), MAX_RETRY_AFTER_S))
        return call()

    def count_input_tokens(self, request: LlmRequest) -> int:
        """Returns the input tokens `request` would use, with retries."""
        return self._retry(lambda: self._inner.count_input_tokens(request))

    def complete(self, request: LlmRequest) -> LlmReply:
        """Sends `request` and returns the reply, with retries."""
        return self._retry(lambda: self._inner.complete(request))
