"""Serves files that customers attached to support tickets."""

import os

ATTACHMENT_DIR = "/srv/attachments"


def read_attachment(name: str) -> bytes:
    """Returns the bytes of the attachment named in the request."""
    with open(os.path.join(ATTACHMENT_DIR, name), "rb") as handle:
        return handle.read()
