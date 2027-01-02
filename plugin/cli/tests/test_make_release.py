"""Tests for `scripts/release.py`, behind `make release VERSION=X.Y.Z` (MAKE-RELEASE).

Every test runs the script on a temporary git repository with a throwaway
identity and a stub `scripts/dist.py`; the specone repository is never touched.
"""

from __future__ import annotations

import datetime
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.git_support import REPO, commit_all, git, git_env

SCRIPT = REPO / "scripts" / "release.py"
OLD = "0.18.0"
NEW = "0.19.0"

VERSION_FILES = {
    "plugin/.claude-plugin/plugin.json": f'{{\n  "name": "specone",\n  "version": "{OLD}",\n}}\n',
    "plugin/cli/pyproject.toml": f'[project]\nname = "specone"\nversion = "{OLD}"\n',
    "plugin/cli/src/specone/__init__.py": f'"""x."""\n\n__version__ = "{OLD}"\n',
    "review/pyproject.toml": f'[project]\nname = "r"\nversion = "{OLD}"\n',
    "review/src/specone_review/__init__.py": f'"""r."""\n__version__ = "{OLD}"\n',
    "plugin/integrations/speckit/extension.yml": f'extension:\n  version: "{OLD}"\n',
}
DOCS = {
    "README.md": (
        f"**Status:** version {OLD}, a stable release.\n"
        f"/plugin install specone --marketplace visieai/specone#v{OLD}\n"
        f"The latest stable release is v{OLD}, and more.\n"
    ),
    "docs/install.md": f"uv tool install git+https://x/specone.git@v{OLD}#subdirectory=c\n",
    "plugin/cli/README.md": f"`@v{OLD}` pins the release\n",
    "review/README.md": f"uses: visieai/specone/review@v{OLD}\n",
    "CONTRIBUTING.md": f"Docs name a release tag (`@v{OLD}`)\n",
}
UNTOUCHED = {
    "docs/PROGRESS.md": f"Current release: v{OLD}\n",
    "docs/ROADMAP.md": f"- v{OLD}: history\n",
}
STUB_DIST = (
    "import sys\n"
    "from pathlib import Path\n"
    "assert sys.argv[1:3] == ['releases', '--repo']\n"
    "d = Path(sys.argv[3]) / 'plugin/cli/src/specone/templates'\n"
    "d.mkdir(parents=True, exist_ok=True)\n"
    "(d / 'skill-releases.json').write_text('{}')\n"
)
CHANGELOG = (
    "# Changelog\n\n## [Unreleased]\n\n### Added\n\n- A thing.\n\n"
    f"## [{OLD}] - 2026-12-10\n\nOld notes.\n"
)


class MakeReleaseTest(unittest.TestCase):
    def repo(self, changelog: str = CHANGELOG) -> Path:
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        files = {**VERSION_FILES, **DOCS, **UNTOUCHED, "CHANGELOG.md": changelog}
        files["scripts/dist.py"] = STUB_DIST
        for rel, text in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        git(root, "init", "-q")
        commit_all(root, "init")
        return root

    def release(self, root: Path, version: str) -> tuple[int, str]:
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(root), version],
            capture_output=True,
            text=True,
            env=git_env(),
            check=False,
        )
        return proc.returncode, proc.stdout + proc.stderr

    def snapshot(self, root: Path) -> dict[str, str]:
        return {
            p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(root.rglob("*"))
            if p.is_file() and ".git" not in p.relative_to(root).parts
        }

    def test_MAKE_RELEASE_AC01_updates_versions_changelog_tags_and_releases(self) -> None:
        # MAKE-RELEASE-AC01: six versions, skill-releases, CHANGELOG and tags change.
        root = self.repo()
        before = self.snapshot(root)
        head = git(root, "rev-parse", "HEAD")
        code, out = self.release(root, NEW)
        self.assertEqual(code, 0, out)
        for rel in VERSION_FILES:
            text = (root / rel).read_text(encoding="utf-8")
            self.assertIn(NEW, text, rel)
            self.assertNotIn(OLD, text, rel)
        for rel in DOCS:
            text = (root / rel).read_text(encoding="utf-8")
            self.assertNotIn(OLD, text, rel)
            self.assertIn(NEW, text, rel)
        self.assertIn(f"version {NEW}, a stable", (root / "README.md").read_text(encoding="utf-8"))
        today = datetime.date.today().isoformat()
        log = (root / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## [Unreleased]\n\n## [{NEW}] - {today}\n\n### Added\n\n- A thing.", log)
        self.assertIn(f"## [{OLD}] - 2026-12-10", log)
        self.assertTrue((root / "plugin/cli/src/specone/templates/skill-releases.json").exists())
        for rel in UNTOUCHED:
            self.assertEqual(before[rel], (root / rel).read_text(encoding="utf-8"))
        # Nothing committed, tagged or pushed.
        self.assertEqual(git(root, "rev-parse", "HEAD"), head)
        self.assertEqual(git(root, "tag").strip(), "")

    def test_MAKE_RELEASE_AC01_changelog_compare_links_follow_the_version(self) -> None:
        # MAKE-RELEASE-AC01: the new version gets its link, Unreleased starts from it, and
        # the version that was current is the start, also when its own link is missing.
        base = "https://github.com/o/r/compare/"
        older = f"[0.0.9]: {base}v0.0.8...v0.0.9\n"
        root = self.repo(f"{CHANGELOG}\n[Unreleased]: {base}v0.0.9...HEAD\n{older}")
        old = self.snapshot(root)["plugin/cli/src/specone/__init__.py"].split('"')[-2]
        code, text = self.release(root, "9.0.0")
        self.assertEqual(code, 0, text)
        log = (root / "CHANGELOG.md").read_text(encoding="utf-8")
        want = f"[Unreleased]: {base}v9.0.0...HEAD\n[9.0.0]: {base}v{old}...v9.0.0\n{older}"
        self.assertTrue(log.endswith(want), log)

    def assert_refused(self, root: Path, version: str, needle: str) -> None:
        before = self.snapshot(root)
        code, out = self.release(root, version)
        self.assertNotEqual(code, 0, out)
        self.assertIn(needle, out)
        self.assertEqual(self.snapshot(root), before)

    def test_MAKE_RELEASE_AC02_dirty_tree_changes_nothing(self) -> None:
        # MAKE-RELEASE-AC02: a dirty tree is refused.
        root = self.repo()
        (root / "stray.txt").write_text("x", encoding="utf-8")
        self.assert_refused(root, NEW, "clean")

    def test_MAKE_RELEASE_AC02_bad_or_lower_version_changes_nothing(self) -> None:
        # MAKE-RELEASE-AC02: not X.Y.Z, equal or lower versions are refused.
        root = self.repo()
        for bad, needle in (
            ("v0.19.0", "X.Y.Z"),
            ("0.19", "X.Y.Z"),
            ("0.19.0-rc1", "X.Y.Z"),
            (OLD, "higher"),
            ("0.17.9", "higher"),
        ):
            with self.subTest(version=bad):
                self.assert_refused(root, bad, needle)

    def test_MAKE_RELEASE_AC02_empty_unreleased_changes_nothing(self) -> None:
        # MAKE-RELEASE-AC02: an empty Unreleased section is refused.
        root = self.repo(f"# Changelog\n\n## [Unreleased]\n\n## [{OLD}] - 2026-12-10\n\nx\n")
        self.assert_refused(root, NEW, "Unreleased")


if __name__ == "__main__":
    unittest.main()
