"""Nightly export of one tenant's uploads."""

import os


def archive_tenant(tenant: str) -> int:
    """Packs a tenant's upload folder into a tarball; returns the exit status."""
    return os.system(f"tar -czf /var/backups/{tenant}.tgz /srv/uploads/{tenant}")
