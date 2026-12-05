"""`StubLlm`: a scripted stand-in for `LlmClient` that records each request.

It is typed structurally, so it needs nothing from `specone_review.llm` and
fits the `LlmClient` protocol: `count_input_tokens` and `complete` take any
request. A reply that is an exception is raised instead of returned.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

Tokens = int | Sequence[int] | Callable[[Any], int]
"""What `count_input_tokens` returns: one count, one per call in order, or a function."""


class StubLlm:
    """Returns scripted replies in order and records every request.

    Attributes:
        requests: Every request passed to `complete`, in call order.
        counted: Every request passed to `count_input_tokens`.
    """

    def __init__(self, replies: Sequence[Any] = (), tokens: Tokens = 100) -> None:
        """Creates the stub.

        Args:
            replies: Replies (or exceptions to raise) for each `complete` call.
            tokens: What `count_input_tokens` returns: the same count for every
                request, a sequence giving the count of each call in order, or
                a function of the request.
        """
        self._replies = list(replies)
        self._tokens = tokens
        self._counts = list(tokens) if isinstance(tokens, Sequence) else []
        self.requests: list[Any] = []
        self.counted: list[Any] = []

    @property
    def calls(self) -> int:
        """Number of calls of any kind made to the stub."""
        return len(self.requests) + len(self.counted)

    def count_input_tokens(self, request: Any) -> int:
        """Records the request and returns its configured token count."""
        self.counted.append(request)
        if isinstance(self._tokens, int):
            return self._tokens
        if callable(self._tokens):
            return self._tokens(request)
        if not self._counts:
            raise AssertionError("StubLlm: unexpected token count")
        return self._counts.pop(0)

    def complete(self, request: Any) -> Any:
        """Records the request and returns (or raises) the next scripted reply."""
        self.requests.append(request)
        if not self._replies:
            raise AssertionError("StubLlm: unexpected LLM call")
        reply = self._replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply
