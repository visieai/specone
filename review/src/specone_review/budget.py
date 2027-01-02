"""Budget stops and the cost report (COST-NOISE-AC04, AC06).

`Meter` wraps an `LlmClient`. Before each call it computes the call's worst
case: input tokens (counted before the call) at the highest price an input
token can cost, plus the output cap `max_tokens` at the output price. It
makes the call only when the spend so far plus that worst case fits
`budget-usd` and the input tokens so far plus this call's fit
`max-input-tokens`; otherwise it raises `Stopped` and makes no call. After
a call it adds the reply's actual cost, from the provider's reported token
counts. That cost stays within the worst case as long as the provider
reports no more input tokens than were counted before the call. Anthropic's
count is documented as an estimate, so once a reply reports more input
than was counted, later worst cases scale the count up by the largest
ratio seen so far (`Meter`). The first call has no such history; the
guarantee rests on the count there.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from specone_review.errors import Stopped
from specone_review.llm import LlmClient, LlmReply, LlmRequest

_MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Price:
    """A model's prices in US dollars per million tokens.

    Attributes:
        input: Base input tokens.
        output: Output tokens.
        cache_write: Input tokens written to the prompt cache.
        cache_read: Input tokens read from the prompt cache.
    """

    input: Decimal
    output: Decimal
    cache_write: Decimal
    cache_read: Decimal

    @property
    def input_max(self) -> Decimal:
        """The highest price one input token can cost (design: Risks, cache-write price)."""
        return max(self.input, self.cache_write)


def _usd(input_: str, output: str, cache_write: str, cache_read: str) -> Price:
    """Builds a `Price` from four USD-per-million strings."""
    return Price(Decimal(input_), Decimal(output), Decimal(cache_write), Decimal(cache_read))


# Prices are data, copied from the official pages; re-check them each release.
# Checked 2027-01-02:
#   Anthropic: https://platform.claude.com/docs/en/about-claude/pricing
#     (base input, output, 5-minute cache write, cache hit; the action uses the
#     default 5-minute cache). Claude Haiku 5.5 is left out: its price depends
#     on prompt length (over 100,000 tokens costs more), which one row cannot hold.
#   OpenAI: https://developers.openai.com/api/docs/pricing
#     (Standard tier, short context up to 272K input tokens: input, output,
#     30-minute cache write, cached input). Longer prompts cost more; keep
#     `max-input-tokens` at or below 272000 for these models.
PRICES: Mapping[str, Price] = {
    "claude-fable-5-2": _usd("8", "40", "10", "0.20"),
    "claude-opus-5-6": _usd("4", "20", "5", "0.20"),
    "claude-sonnet-5-6": _usd("2", "10", "2.50", "0.10"),
    "claude-opus-5-5": _usd("4", "20", "5", "0.20"),
    "claude-sonnet-5-5": _usd("2", "10", "2.50", "0.10"),
    "gpt-6.3-astra": _usd("8", "40", "10", "0.40"),
    "gpt-6.2-astra": _usd("8", "40", "10", "0.40"),
    "gpt-6.2-sol": _usd("2", "10", "2.50", "0.10"),
    "gpt-6.1-terra": _usd("1", "5", "1.25", "0.05"),
    "gpt-6-luna": _usd("0.10", "0.50", "0.125", "0.01"),
}
"""Price table keyed by the `llm-model` input.

Filled at release from the providers' pricing pages and re-verified each
release (design: Risks, price table); never guessed. A model missing here
runs with only `max-input-tokens` enforced and its cost reported as unknown.
"""


def cost(reply: LlmReply, price: Price) -> Decimal:
    """Returns a reply's cost in US dollars from its reported token counts (AC06)."""
    per_million = (
        reply.input_tokens * price.input
        + reply.cache_write_input_tokens * price.cache_write
        + reply.cached_input_tokens * price.cache_read
        + reply.output_tokens * price.output
    )
    return per_million / _MILLION


@dataclass(frozen=True)
class CostReport:
    """What a run's LLM calls cost.

    Attributes:
        usd: Total cost in US dollars; None when the model has no price.
        input_tokens: Reported input tokens at the base price.
        cached_input_tokens: Reported input tokens read from the cache.
        cache_write_input_tokens: Reported input tokens written to the cache.
        output_tokens: Reported output tokens.
        calls: LLM calls made.
    """

    usd: Decimal | None
    input_tokens: int
    cached_input_tokens: int
    cache_write_input_tokens: int
    output_tokens: int
    calls: int


def format_usd(report: CostReport) -> str:
    """Returns the `cost-usd` output: 4 decimal places rounded half up.

    "0" when no call was made and "unknown" when the model has no price.
    """
    if report.calls == 0:
        return "0"
    if report.usd is None:
        return "unknown"
    return str(report.usd.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


class Meter:
    """An `LlmClient` that refuses a call over `budget-usd` or `max-input-tokens`."""

    def __init__(
        self, client: LlmClient, price: Price | None, budget_usd: Decimal, max_input_tokens: int
    ) -> None:
        """Creates the meter.

        Args:
            client: The client that makes the calls (`RetryingClient` in production).
            price: The model's price; None when the price table has no entry,
                so only `max_input_tokens` is enforced.
            budget_usd: The `budget-usd` input.
            max_input_tokens: The `max-input-tokens` input.
        """
        self._client = client
        self._price = price
        self._budget = budget_usd
        self._max_input = max_input_tokens
        self._spent = Decimal(0)
        self._sent = 0
        self._replies: list[LlmReply] = []
        self._ratio = Decimal(1)

    def count_input_tokens(self, request: LlmRequest) -> int:
        """Returns the input tokens `request` would use."""
        return self._client.count_input_tokens(request)

    def complete(self, request: LlmRequest) -> LlmReply:
        """Makes the call when both limits allow it and records its cost.

        Raises:
            Stopped: The call's worst case would pass `budget-usd` ("budget")
                or its input would pass `max-input-tokens` ("input_tokens");
                no call was made.
        """
        tokens = self._client.count_input_tokens(request)
        if self._price is not None:
            # A provider that reported more input than counted before may do so again.
            input_worst = (tokens * self._ratio).to_integral_value(rounding=ROUND_CEILING)
            worst = (
                input_worst * self._price.input_max + request.max_tokens * self._price.output
            ) / _MILLION
            if self._spent + worst > self._budget:
                raise Stopped("budget")
        if self._sent + tokens > self._max_input:
            raise Stopped("input_tokens")
        reply = self._client.complete(request)
        self._sent += tokens
        self._replies.append(reply)
        reported = reply.input_tokens + reply.cached_input_tokens + reply.cache_write_input_tokens
        if tokens > 0 and reported > tokens:
            self._ratio = max(self._ratio, Decimal(reported) / Decimal(tokens))
        if self._price is not None:
            self._spent += cost(reply, self._price)
        return reply

    def report(self) -> CostReport:
        """Returns the cost and token totals of the calls made so far."""
        return CostReport(
            usd=self._spent if self._price is not None else None,
            input_tokens=sum(r.input_tokens for r in self._replies),
            cached_input_tokens=sum(r.cached_input_tokens for r in self._replies),
            cache_write_input_tokens=sum(r.cache_write_input_tokens for r in self._replies),
            output_tokens=sum(r.output_tokens for r in self._replies),
            calls=len(self._replies),
        )
