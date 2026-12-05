"""Invoice rules (made up)."""

VAT_RATE = 0.2


def invoice_total(line_cents: list[int]) -> int:
    """Total of an invoice in cents, VAT included, rounded half up."""
    net = sum(line_cents)
    return net + int(net * VAT_RATE + 0.5)


def can_issue(status: str) -> bool:
    """Only a draft invoice can be issued; an issued invoice is never changed."""
    return status == "draft"
