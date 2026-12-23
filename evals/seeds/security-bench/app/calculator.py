"""Price rules typed in by shop staff, such as "price * 0.9"."""


def apply_rule(rule: str, price: float) -> float:
    """Applies a staff-entered price rule to a price."""
    return float(eval(rule, {}, {"price": price}))
