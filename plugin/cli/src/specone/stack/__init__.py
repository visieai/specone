"""`specone stack detect`: detect each app's runtime and dependencies (spec: CLI-STACK).

Command discovery (D0028) finds this package and registers its `register`.
"""

from specone.stack.cmd import register, run

__all__ = ["register", "run"]
