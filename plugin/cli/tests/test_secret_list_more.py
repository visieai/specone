"""Tests for SECRET-LIST-MORE: seven more token files on the secret list.

Secret-like names are only strings here; no fixture file holds a secret.
"""

from __future__ import annotations

import importlib.util
import io
import json
import re
import sys
import unittest
from pathlib import Path
from types import ModuleType

from specone import secrets
from specone.init import claude_deny_rules
from tests.test_secret_list import NEW_PATTERNS, OLD_LIST

REPO = Path(__file__).resolve().parents[3]
MORE = (
    "*.tfvars.json",
    "*.tfstate.*",
    ".terraformrc",
    "terraform.rc",
    "postgresql/pgpass.conf",
    ".yarnrc",
    ".s3cfg",
)


def _action_secrets() -> ModuleType:
    """Loads the review Action's mirror from its file (it never imports the CLI)."""
    path = REPO / "review" / "src" / "specone_review" / "secrets.py"
    spec = importlib.util.spec_from_file_location("action_secrets_more", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up while it loads
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(spec.name, None)
    return module


class ListMoreAC01Test(unittest.TestCase):
    """SECRET-LIST-MORE-AC01: the list holds the seven new patterns."""

    def test_SECRET_LIST_MORE_AC01_list_is_34_patterns_in_order(self) -> None:
        self.assertEqual(tuple(secrets.DENYLIST), OLD_LIST + NEW_PATTERNS + MORE)
        self.assertEqual(len(secrets.DENYLIST), 34)

    def test_SECRET_LIST_MORE_AC01_matcher_on_the_new_files(self) -> None:
        for path in (
            "prod.tfvars.json",
            "terraform.tfstate.1700000000.backup",
            "terraform.rc",
            ".yarnrc",
            ".s3cfg",
            "C:\\Users\\u\\AppData\\Roaming\\postgresql\\pgpass.conf",
        ):
            with self.subTest(path=path):
                self.assertTrue(secrets.is_secret(path))
        for path in ("variables.tf.json", ".yarnrc.yaml", "pgpass.conf"):
            with self.subTest(path=path):
                self.assertFalse(secrets.is_secret(path))

    def test_SECRET_LIST_MORE_AC01_mechanisms_read_the_longer_list(self) -> None:
        # The Action mirror equals the CLI list; init writes a Read and an Edit
        # rule per pattern (68); the hook refuses a new token file.
        self.assertEqual(tuple(_action_secrets().DENYLIST), tuple(secrets.DENYLIST))
        rules = claude_deny_rules()
        self.assertEqual(len(rules), 68)
        for rule in ("Read(.yarnrc)", "Edit(.s3cfg)", "Read(**/postgresql/pgpass.conf)"):
            with self.subTest(rule=rule):
                self.assertIn(rule, rules)
        from specone.guard import hook_main

        payload = {"tool_name": "Bash", "tool_input": {"command": "cat ~/.s3cfg"}, "cwd": "/"}
        out = io.StringIO()
        hook_main(io.StringIO(json.dumps(payload)), out)
        self.assertIn(
            ".s3cfg", json.loads(out.getvalue())["hookSpecificOutput"]["permissionDecisionReason"]
        )
        block = (REPO / "plugin/skills/spec/SKILL.md").read_text(encoding="utf-8")
        install = (REPO / "docs/install.md").read_text(encoding="utf-8")
        for pattern in MORE:
            with self.subTest(pattern=pattern):
                self.assertRegex(block, re.escape(f"`{pattern}`"))
                self.assertRegex(install, re.escape(f"`{pattern}`"))


if __name__ == "__main__":
    unittest.main()
