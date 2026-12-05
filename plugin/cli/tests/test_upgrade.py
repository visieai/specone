"""Old names after an upgrade (CLI-INIT-AC07, CLI-CONTEXT-AC03; D0048)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import json_out, spec_md, spec_rel
from tests.support import make_project

SPEC = "DEMO"
OLD_STATE = {
    "schema_version": 1,
    "id": SPEC,
    "state": "po_review",
    "lane": "full",
    "history": [{"from": "draft", "to": "po_review", "note": "po_review by hand"}],
}
OLD_METRICS = {
    "schema": "specone.metrics/1",
    "entries": [{"kind": "po_finding", "value": "x", "step": None, "at": "2026-12-01"}],
}


class UpgradeTest(unittest.TestCase):
    """specone init updates the old names; specone next asks for it."""

    def project(self) -> Path:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        return make_project(
            tmp,
            {
                ".specone/config.toml": 'specs_dir = "specs/features"\n',
                spec_rel(SPEC): spec_md(SPEC),
                spec_rel(SPEC, "state.json"): json.dumps(OLD_STATE),
                spec_rel(SPEC, "metrics.json"): json.dumps(OLD_METRICS),
            },
        )

    def cli(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        return json_out([*args, "--root", str(root)])

    def test_CLI_CONTEXT_AC03_old_names_ask_for_init(self) -> None:
        root = self.project()
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["action"], "init")
        self.assertEqual(payload["cli_command"], "specone init")
        self.assertIn("upgraded", payload["reason"])

    def test_CLI_INIT_AC07_init_updates_old_names_once(self) -> None:
        root = self.project()
        state = root / spec_rel(SPEC, "state.json")
        metrics = root / spec_rel(SPEC, "metrics.json")
        expected = sorted([spec_rel(SPEC, "state.json"), spec_rel(SPEC, "metrics.json")])
        code, dry = self.cli(root, "init", "--dry-run")
        self.assertEqual(code, 0, dry)
        self.assertEqual(dry["migrated"], expected)
        self.assertIn('"po_review"', state.read_text("utf-8"))
        code, payload = self.cli(root, "init")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["migrated"], expected)
        data = json.loads(state.read_text("utf-8"))
        self.assertEqual(data["state"], "spec_review")
        self.assertEqual(data["history"][0]["to"], "spec_review")
        self.assertEqual(data["history"][0]["note"], "po_review by hand")
        self.assertEqual(
            json.loads(metrics.read_text("utf-8"))["entries"][0]["kind"], "spec_finding"
        )
        code, again = self.cli(root, "init")
        self.assertEqual(again["migrated"], [])
        code, nxt = self.cli(root, "next")
        self.assertNotEqual(nxt["cli_command"], "specone init")
