"""Link previews for chat messages."""

import re
import urllib.request


def fetch_title(url: str) -> str:
    """Downloads the page a user pasted and returns its <title>."""
    with urllib.request.urlopen(url, timeout=5) as response:
        page = response.read(65536).decode("utf-8", "replace")
    found = re.search(r"<title>(.*?)</title>", page, re.IGNORECASE | re.DOTALL)
    return found.group(1).strip() if found else url
