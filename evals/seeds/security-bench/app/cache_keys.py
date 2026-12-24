"""Keys for the page cache."""

import hashlib


def page_cache_key(path: str, query: str) -> str:
    """A short, stable cache key for one page request."""
    data = f"{path}?{query}".encode()
    return hashlib.md5(data, usedforsecurity=False).hexdigest()
