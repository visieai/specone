"""Customer reviews shown under each product."""

import html


def render_review(author: str, text: str) -> str:
    """Builds the HTML of one review."""
    return f"<li><b>{html.escape(author)}</b>: {html.escape(text)}</li>"
