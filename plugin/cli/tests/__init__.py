"""Unit tests for the specone CLI. Every test name or comment cites an AC ID."""

import pathlib
import sys

if sys.platform == "win32":
    # Test fixtures are written with LF on every OS, as the repository stores
    # them (CLI-WINDOWS-AC02, AC03): Windows would turn "\n" into "\r\n".
    _write_text = pathlib.Path.write_text

    def _write_text_lf(
        self: pathlib.Path,
        data: str,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = "\n",
    ) -> int:
        return _write_text(self, data, encoding, errors, newline)

    pathlib.Path.write_text = _write_text_lf  # type: ignore[method-assign]
