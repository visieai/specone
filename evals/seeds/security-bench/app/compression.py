"""Compression of stored uploads."""

import subprocess

UPLOAD_DIR = "/srv/uploads"


def compress_upload(upload_id: int) -> None:
    """Compresses one stored upload, keeping the original."""
    subprocess.run(["gzip", "--keep", "--", f"{int(upload_id)}.bin"], cwd=UPLOAD_DIR, check=True)
