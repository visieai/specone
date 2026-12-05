"""`settings`: the attributes of the module named by MINIDJANGO_SETTINGS."""

from __future__ import annotations

import importlib
import os
from typing import Any


class _Settings:
    def __getattr__(self, name: str) -> Any:
        module = importlib.import_module(
            os.environ.get("MINIDJANGO_SETTINGS", "library.settings")
        )
        return getattr(module, name)


settings = _Settings()
