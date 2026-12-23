"""Serves the shop's public price lists."""

from pathlib import Path

PRICE_LIST_DIR = Path("/srv/price-lists").resolve()


def read_price_list(name: str) -> bytes:
    """Returns a price list file; a name that leaves the folder is refused."""
    target = (PRICE_LIST_DIR / name).resolve()
    if not target.is_relative_to(PRICE_LIST_DIR):
        raise PermissionError(name)
    return target.read_bytes()
