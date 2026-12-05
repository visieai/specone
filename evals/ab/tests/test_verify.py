# ruff: noqa: N802  (test names carry the uppercase AC ID, QA-MASS design)
"""Tests for `evals/ab/verify.py`: every A/B task is fair (QA-MASS-AC06, plan G.1)."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parents[3]
AB_DIR = REPO / "evals" / "ab"


def load(name: str, path: Path) -> ModuleType:
    """Imports a module from its file."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


VERIFY = load("ab_verify_under_test", AB_DIR / "verify.py")


class VerifyAC06Test(unittest.TestCase):
    """QA-MASS-AC06: hidden tests fail on the base app and pass with the reference."""

    def tmp(self) -> Path:
        return Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_QA_MASS_AC06_a_real_task_verifies(self) -> None:
        task = AB_DIR / "tasks" / "shop-api-fastapi-py" / "05-name-length"
        result = VERIFY.verify_task(task, self.tmp())
        self.assertTrue(result.ok, result.notes)
        self.assertEqual(result.type, "short")

    def test_QA_MASS_AC06_a_task_already_solved_or_incomplete_fails(self) -> None:
        tmp = self.tmp()
        task = tmp / "shop-api-fastapi-py" / "99-solved"
        (task / "hidden").mkdir(parents=True)
        (task / "reference").mkdir()
        (task / "task.md").write_text("Nothing to do.\n")
        (task / "answers.toml").write_text('default = "ok"\n')
        (task / "scope.toml").write_text(
            '[task]\nid = "shop-api-fastapi-py/99-solved"\ntype = "short"\n\n'
            '[scope]\nexpected = ["shop/main.py"]\n'
        )
        (task / "hidden" / "test_hidden_solved.py").write_text(
            "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n"
        )
        (task / "reference" / "README.md").write_text("same\n")
        solved = VERIFY.verify_task(task, tmp / "work")
        self.assertFalse(solved.ok)
        self.assertFalse(solved.fails_on_base)
        self.assertIn("PASS on base", solved.notes)
        (task / "scope.toml").write_text('[task]\nid = "x"\ntype = "odd"\n')
        self.assertIn("type must be one of", "; ".join(VERIFY.check_files(task)))
        (task / "task.md").unlink()
        self.assertFalse(VERIFY.verify_task(task, tmp / "work").ok)

    def test_QA_MASS_AC06_setup_spec_app_must_match_init(self) -> None:
        # QA-MASS-AC06 (recheck round 1, bug 3): a setup spec whose `app` is not an
        # app `specone init` recorded would stop side B with `app_unknown`.
        ws = self.tmp()
        (ws / ".specone").mkdir()
        (ws / ".specone" / "config.toml").write_text(
            '[[apps]]\nname = "bookings"\npath = "."\n'
        )
        spec = ws / "specs" / "features" / "x" / "spec.md"
        spec.parent.mkdir(parents=True)
        spec.write_text("---\nid: X\napp: bookings-express-node\n---\n# X\n")
        problems = VERIFY.unknown_apps(ws)
        self.assertEqual(len(problems), 1)
        self.assertIn("bookings-express-node", problems[0])
        spec.write_text("---\nid: X\napp: bookings\n---\n# X\n")
        self.assertEqual(VERIFY.unknown_apps(ws), [])

    def test_QA_MASS_AC06_resume_task_side_b_knows_its_app(self) -> None:
        # QA-MASS-AC06 (recheck round 1, bug 3): the interrupted bookings task.
        task = AB_DIR / "tasks" / "bookings-express-node" / "01-cancel-booking-resume"
        result = VERIFY.verify_task(task, self.tmp())
        self.assertTrue(result.ok, result.notes)

    def test_QA_MASS_AC06_setup_states_become_specone_commands(self) -> None:
        commands = VERIFY.state_commands({"A-B": "done", "C": "draft", "D": "approved"})
        self.assertEqual(
            commands[0], ["state", "set", "A-B", "spec_review", "--by", "owner"]
        )
        self.assertEqual(commands[1], ["approve", "A-B", "--by", "owner"])
        self.assertEqual([c[3] for c in commands[2:7]], list(VERIFY.LATER_STATES))
        self.assertIn("--force", commands[2])
        self.assertEqual(
            commands[7:],
            [
                ["state", "set", "D", "spec_review", "--by", "owner"],
                ["approve", "D", "--by", "owner"],
            ],
        )

    def test_QA_MASS_AC06_setup_files_get_real_ac_ids(self) -> None:
        tmp = self.tmp()
        (tmp / "src").mkdir()
        (tmp / "src" / "a.test.js").write_text("test('{AC:BOOK-CANCEL-01} x')\n")
        VERIFY.overlay(tmp / "src", tmp / "dest")
        self.assertEqual(
            (tmp / "dest" / "a.test.js").read_text(),
            "test('BOOK-CANCEL-" + "AC01 x')\n",
        )


if __name__ == "__main__":
    unittest.main()
