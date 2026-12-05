"""Builds fixture AC IDs from their parts (review/ARCHITECTURE.md, tests).

Fixture specs such as LOGIN or GREET exist only inside tests. Writing their
AC IDs as literals would make `specone validate` read them as citations of ACs
no spec defines, so tests build them with these helpers instead.
"""

from __future__ import annotations


def ac_id(prefix: str, number: int) -> str:
    """Builds an AC ID in hyphen form from its parts.

    Args:
        prefix: The spec root ID.
        number: The AC number.

    Returns:
        The AC ID: the prefix, `-AC` and two digits.
    """
    return f"{prefix}-AC{number:02d}"


def under(prefix: str, number: int) -> str:
    """Builds an AC ID in underscore form, as test names cite it.

    Args:
        prefix: The spec root ID (hyphens allowed).
        number: The AC number.

    Returns:
        The AC ID with every hyphen replaced by an underscore.
    """
    return ac_id(prefix, number).replace("-", "_")
