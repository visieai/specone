"""Tests for mapping changed files to specs and ACs with `specone map` (spec: CLI-MAP).

`specone.map` is imported inside the tests, so a missing module fails only the
tests that need it.

Example AC IDs in the fixtures are built from parts (`ac_id`), so that tracing
this repository does not count them as mentions of real ACs (CLI-MAP design,
Risks).
"""

from __future__ import annotations

import builtins
import contextlib
import json
import os
import tempfile
import unittest
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from specone.project import load_project
from specone.spec import load_specs
from tests.schema_check import check, load_schema
from tests.support import POSIX_ONLY, make_project, run_cli

SPECS = "specs/features"

GWT = "- **Given** a thing\n- **When** it runs\n- **Then** it works\n"


def ac_id(prefix: str, number: int) -> str:
    """Builds an AC ID in hyphen form from its parts.

    Args:
        prefix: The spec root ID.
        number: The AC number.

    Returns:
        The AC ID: the prefix, `-AC` and two digits.
    """
    return f"{prefix}-AC{number:02d}"


def spec_file(spec_id: str) -> str:
    """Returns the POSIX path of a spec relative to the project root.

    Args:
        spec_id: The spec ID; its folder is the lower-cased ID.

    Returns:
        The relative path of `spec.md`.
    """
    return f"{SPECS}/{spec_id.lower()}/spec.md"


def spec_text(
    spec_id: str,
    acs: Sequence[tuple[int, str]],
    *,
    code: Sequence[str] = (),
    tests: Sequence[str] = (),
) -> str:
    """Builds a valid `spec.md`.

    Args:
        spec_id: The `id` field.
        acs: AC numbers with their titles, in the order they appear.
        code: Values of the `code` front matter field.
        tests: Values of the `tests` front matter field.

    Returns:
        The spec text.
    """
    front = (
        f"id: {spec_id}\ntitle: A test spec\nstatus: draft\nowner: tester\n"
        f"code: [{', '.join(code)}]\ntests: [{', '.join(tests)}]\n"
    )
    ac_text = "".join(f"### {ac_id(spec_id, num)}: {title}\n\n{GWT}\n" for num, title in acs)
    return (
        f"---\n{front}---\n\n# {spec_id} title\n\n"
        "## Purpose\n\nWhy this exists.\n\n"
        f"## Acceptance criteria\n\n{ac_text}"
        "## Constraints and non-goals\n\n- None.\n\n"
        "## Open questions\n\n"
        "## History\n\n- Created.\n"
    )


def snapshot(root: Path) -> dict[str, tuple[bool, int, int]]:
    """Records every file and folder under a root with its kind, size and mtime.

    Args:
        root: The folder to record.

    Returns:
        POSIX path relative to `root` mapped to (is folder, size, mtime_ns).
    """
    found: dict[str, tuple[bool, int, int]] = {}
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        found[path.relative_to(root).as_posix()] = (
            path.is_dir(),
            info.st_size,
            info.st_mtime_ns,
        )
    return found


@contextlib.contextmanager
def refuse_opening(paths: Sequence[Path]) -> Iterator[list[str]]:
    """Makes every attempt to open one of the given files fail and records it.

    `os.open`, `builtins.open` and `io.open` (used by `Path.open`,
    `Path.read_bytes` and `Path.read_text`) are patched; other files open
    normally, so spec files can still be read.

    Args:
        paths: Absolute paths that must not be opened.

    Yields:
        The list of refused paths, filled as attempts happen.
    """
    banned = {os.path.normpath(str(path)) for path in paths}
    attempts: list[str] = []
    real_os_open = os.open
    real_open = builtins.open

    def is_banned(target: object) -> bool:
        if isinstance(target, int) or not isinstance(target, str | os.PathLike):
            return False
        name = os.path.normpath(os.path.abspath(os.fspath(target)))
        if name in banned:
            attempts.append(name)
            return True
        return False

    def fake_os_open(path: Any, *args: Any, **kwargs: Any) -> int:
        if is_banned(path):
            raise PermissionError(f"test: opened a given file: {path}")
        return real_os_open(path, *args, **kwargs)

    def fake_open(file: Any, *args: Any, **kwargs: Any) -> Any:
        if is_banned(file):
            raise PermissionError(f"test: opened a given file: {file}")
        return real_open(file, *args, **kwargs)

    with (
        mock.patch("os.open", fake_os_open),
        mock.patch("builtins.open", fake_open),
        mock.patch("io.open", fake_open),
    ):
        yield attempts


class MapCase(unittest.TestCase):
    """Base class with project, mapping and CLI helpers."""

    def project(self, files: Mapping[str, str | bytes]) -> Path:
        """Writes a temporary project.

        Args:
            files: POSIX paths relative to the root mapped to their content.

        Returns:
            The resolved project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        return make_project(tmp, files)

    def map_files(self, root: Path, files: Sequence[str]) -> dict[str, Any]:
        """Runs `map_files` on root-relative paths with all the project's specs.

        Args:
            root: The project root.
            files: Root-relative POSIX paths.

        Returns:
            The mapping payload data.
        """
        from specone.map import map_files

        project = load_project(str(root))
        specs, _ = load_specs(project)
        data: dict[str, Any] = map_files(files, specs)
        return data

    def run_map(self, cwd: Path, *args: str) -> tuple[int, dict[str, Any], str]:
        """Runs `specone map --json <args>` from a folder.

        Args:
            cwd: The current folder for the run.
            *args: The file arguments.

        Returns:
            The exit code, the decoded stdout and the text written to stderr.
        """
        with contextlib.chdir(cwd):
            code, out, err = run_cli(["map", "--json", *args])
        try:
            payload: dict[str, Any] = json.loads(out)
        except ValueError:
            self.fail(f"stdout is not one JSON document: {out!r}; stderr: {err!r}")
        return code, payload, err

    def file_specs(self, data: Mapping[str, Any]) -> dict[str, list[str]]:
        """Returns the `files` part of a payload as file -> spec IDs.

        Args:
            data: The mapping payload.

        Returns:
            Each listed file mapped to its spec IDs, as listed.
        """
        return {entry["file"]: entry["specs"] for entry in data["files"]}


GLOB_SPECS: dict[str, str] = {
    spec_file("EXACT"): spec_text("EXACT", [(1, "One")], code=["src/app/main.py"]),
    spec_file("STAR"): spec_text("STAR", [(1, "One")], code=["lib/*.py"]),
    spec_file("DEEP"): spec_text("DEEP", [(1, "One")], tests=["e2e/**/*.cy.js"]),
    spec_file("FOLDER"): spec_text("FOLDER", [(1, "One")], code=["src/pkg/"]),
}


class GlobsAC01Test(MapCase):
    def test_CLI_MAP_AC01_exact_star_and_double_star_globs(self) -> None:
        root = self.project(GLOB_SPECS)
        files = [
            "src/app/main.py",
            "src/app/other.py",
            "lib/util.py",
            "lib/sub/deep.py",
            "e2e/login.cy.js",
            "e2e/a/b/flow.cy.js",
            "e2e/a/flow.js",
        ]
        data = self.map_files(root, files)
        self.assertEqual(
            self.file_specs(data),
            {
                "src/app/main.py": ["EXACT"],
                "lib/util.py": ["STAR"],
                "e2e/login.cy.js": ["DEEP"],
                "e2e/a/b/flow.cy.js": ["DEEP"],
            },
        )
        # `*` never crosses a `/`, so lib/sub/deep.py is not matched by lib/*.py.
        self.assertEqual(data["unmapped"], ["src/app/other.py", "lib/sub/deep.py", "e2e/a/flow.js"])

    def test_CLI_MAP_AC01_uses_trace_glob_matcher(self) -> None:
        from specone import trace

        root = self.project(GLOB_SPECS)
        calls: list[str] = []
        real = trace.compile_glob

        def spy(pattern: str) -> Any:
            calls.append(pattern)
            return real(pattern)

        with mock.patch.object(trace, "compile_glob", spy):
            data = self.map_files(root, ["lib/util.py"])
        self.assertEqual(self.file_specs(data), {"lib/util.py": ["STAR"]})
        self.assertIn("lib/*.py", calls)
        self.assertIn("src/app/main.py", calls)
        self.assertIn("e2e/**/*.cy.js", calls)

    def test_CLI_MAP_AC01_folder_entry_matches_files_below(self) -> None:
        root = self.project(GLOB_SPECS)
        data = self.map_files(
            root, ["src/pkg/a.py", "src/pkg/sub/deeper/b.txt", "src/pkgx/a.py", "pkg/a.py"]
        )
        self.assertEqual(
            self.file_specs(data),
            {"src/pkg/a.py": ["FOLDER"], "src/pkg/sub/deeper/b.txt": ["FOLDER"]},
        )
        self.assertEqual(data["unmapped"], ["src/pkgx/a.py", "pkg/a.py"])

    def test_CLI_MAP_AC01_file_in_several_specs_lists_all_sorted(self) -> None:
        root = self.project(
            {
                spec_file("ZULU"): spec_text("ZULU", [(1, "One")], code=["src/shared.py"]),
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")], tests=["src/*.py"]),
                spec_file("MIKE"): spec_text("MIKE", [(1, "One")], code=["src/"]),
                spec_file("OTHER"): spec_text("OTHER", [(1, "One")], code=["docs/*.md"]),
            }
        )
        data = self.map_files(root, ["src/shared.py"])
        self.assertEqual(self.file_specs(data), {"src/shared.py": ["ALPHA", "MIKE", "ZULU"]})
        self.assertEqual(data["unmapped"], [])

    def test_CLI_MAP_AC01_spec_that_fails_to_load_is_left_out(self) -> None:
        """Design edge case under AC01: a spec whose spec.md fails to load is ignored."""
        root = self.project(
            {
                spec_file("GOOD"): spec_text("GOOD", [(1, "One")], code=["src/*.py"]),
                spec_file("BROKEN"): b"---\nid: BROKEN\ncode: [src/*.py]\n---\n\xff\xfe\n",
            }
        )
        code, payload, _ = self.run_map(root, "src/a.py")
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.file_specs(payload), {"src/a.py": ["GOOD"]})
        self.assertEqual([spec["id"] for spec in payload["specs"]], ["GOOD"])


class AcsAC02Test(MapCase):
    def test_CLI_MAP_AC02_matched_specs_list_their_acs_once(self) -> None:
        root = self.project(
            {
                spec_file("BRAVO"): spec_text(
                    "BRAVO",
                    [(2, "Second first"), (1, "First second"), (3, "Third")],
                    code=["src/*.py"],
                ),
                spec_file("ALPHA"): spec_text(
                    "ALPHA", [(1, "Only one")], tests=["tests/test_a.py"]
                ),
                spec_file("UNUSED"): spec_text("UNUSED", [(1, "Never")], code=["web/"]),
            }
        )
        data = self.map_files(root, ["src/a.py", "src/b.py", "tests/test_a.py"])
        self.assertEqual(
            data["specs"],
            [
                {
                    "id": "ALPHA",
                    "file": spec_file("ALPHA"),
                    "acs": [{"id": ac_id("ALPHA", 1), "title": "Only one"}],
                },
                {
                    "id": "BRAVO",
                    "file": spec_file("BRAVO"),
                    "acs": [
                        {"id": ac_id("BRAVO", 2), "title": "Second first"},
                        {"id": ac_id("BRAVO", 1), "title": "First second"},
                        {"id": ac_id("BRAVO", 3), "title": "Third"},
                    ],
                },
            ],
        )

    def test_CLI_MAP_AC02_cli_lists_each_matched_spec_once(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text(
                    "ALPHA", [(1, "One"), (2, "Two")], code=["src/"], tests=["tests/*.py"]
                ),
            }
        )
        code, payload, _ = self.run_map(root, "src/a.py", "src/b/c.py", "tests/t.py")
        self.assertEqual(code, 0, payload)
        self.assertEqual(
            payload["specs"],
            [
                {
                    "id": "ALPHA",
                    "file": spec_file("ALPHA"),
                    "acs": [
                        {"id": ac_id("ALPHA", 1), "title": "One"},
                        {"id": ac_id("ALPHA", 2), "title": "Two"},
                    ],
                }
            ],
        )


class UnmappedAC03Test(MapCase):
    def test_CLI_MAP_AC03_unmapped_and_missing_files(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")], code=["src/*.py"]),
                "src/here.py": "x = 1\n",
                "README.md": "readme\n",
            }
        )
        code, payload, err = self.run_map(
            root,
            "README.md",
            "src/gone.py",
            "docs/deleted.md",
            "README.md",
            "src/here.py",
            "./docs/deleted.md",
            "other/new.txt",
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(err, "")
        self.assertEqual(payload["schema"], "specone.map/1")
        self.assertIs(payload["ok"], True)
        # A missing file is still mapped by its path (a pull request may delete it).
        self.assertEqual(
            payload["files"],
            [
                {"file": "src/gone.py", "specs": ["ALPHA"]},
                {"file": "src/here.py", "specs": ["ALPHA"]},
            ],
        )
        self.assertEqual(payload["unmapped"], ["README.md", "docs/deleted.md", "other/new.txt"])
        self.assertFalse((root / "src" / "gone.py").exists())

    def test_CLI_MAP_AC03_paths_normalized_against_current_folder(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")], code=["src/*.py"]),
                "src/keep.txt": "keep\n",
            }
        )
        code, payload, _ = self.run_map(
            root, "./a/../src/b.py", str(root / "src" / "c.py"), "src//d.py"
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(
            [entry["file"] for entry in payload["files"]], ["src/b.py", "src/c.py", "src/d.py"]
        )
        code, payload, _ = self.run_map(root / "src", "e.py", "../top.txt")
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.file_specs(payload), {"src/e.py": ["ALPHA"]})
        self.assertEqual(payload["unmapped"], ["top.txt"])

    def test_CLI_MAP_AC03_output_matches_schema(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")], code=["src/*.py"]),
                spec_file("BRAVO"): spec_text("BRAVO", [(1, "One"), (2, "Two")], code=["src/"]),
            }
        )
        schema = load_schema("map-1")
        self.assertEqual(schema.get("title"), "specone.map/1")
        for args in (("src/a.py", "docs/x.md"), ("docs/x.md",), ("src/a.py",)):
            with self.subTest(args=args):
                code, payload, _ = self.run_map(root, *args)
                self.assertEqual(code, 0, payload)
                self.assertEqual(payload["schema"], "specone.map/1")
                self.assertEqual(check(payload, schema), [], payload)
                self.assertEqual(
                    set(payload), {"schema", "ok", "files", "specs", "unmapped"}, payload
                )

    def test_CLI_MAP_AC03_no_files_is_a_usage_error(self) -> None:
        """Design edge case under AC03: no file arguments is a usage error (exit 2)."""
        root = self.project({})
        with contextlib.chdir(root):
            code, out, _ = run_cli(["map", "--json"])
        self.assertEqual(code, 2, out)


class ReadOnlyAC04Test(MapCase):
    def outside_dir(self) -> Path:
        """Creates a temporary folder outside any project.

        Returns:
            Its resolved path.
        """
        return Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def assert_refused(self, root: Path, *args: str, named: str) -> None:
        """Checks that `specone map --json` refuses a path and reports only that.

        Args:
            root: The project root, used as the current folder.
            *args: The file arguments.
            named: The argument the error must name.
        """
        error_schema = load_schema("error-1")
        code, payload, err = self.run_map(root, *args)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertEqual(check(payload, error_schema), [], payload)
        self.assertIn(named, payload["error"])
        self.assertEqual(err, "")

    def test_CLI_MAP_AC04_path_outside_root_refused(self) -> None:
        root = self.project(
            {spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")], code=["src/*.py"])}
        )
        elsewhere = self.outside_dir()
        (elsewhere / "x.py").write_text("x = 1\n", encoding="utf-8")
        absolute = str(elsewhere / "x.py")
        self.assert_refused(root, "../other/x.py", named="../other/x.py")
        self.assert_refused(root, absolute, named=absolute)
        self.assert_refused(root, "src/a.py", "../other/x.py", named="../other/x.py")
        self.assert_refused(root, "src/../../x.py", named="src/../../x.py")
        # Without --json: exit 1 and nothing on stdout.
        with contextlib.chdir(root):
            code, out, err = run_cli(["map", "src/a.py", "../other/x.py"])
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("../other/x.py", err)

    def test_CLI_MAP_AC04_project_root_itself_refused(self) -> None:
        """Design edge case under AC04: an argument naming the root is not a file."""
        root = self.project({})
        for arg in (".", "src/..", ""):
            with self.subTest(arg=arg):
                code, payload, err = self.run_map(root, arg)
                self.assertEqual(code, 1, payload)
                self.assertEqual(payload["schema"], "specone.error/1")
                self.assertEqual(payload["error"], f"not a file inside the project root: {arg}")
                self.assertEqual(err, "")

    @POSIX_ONLY  # symlinks need privileges on Windows
    def test_CLI_MAP_AC04_symlinked_absolute_prefix_refused(self) -> None:
        """Design risk under AC04: symlinks are not followed, even for absolute paths.

        An absolute argument that reaches the root only through a symlinked
        prefix is refused as outside the root, because paths are normalized
        by text only.
        """
        root = self.project({})
        link = self.outside_dir() / "link"
        link.symlink_to(root, target_is_directory=True)
        via_link = str(link / "x.py")
        self.assert_refused(root, via_link, named=via_link)
        code, payload, _ = self.run_map(root, str(root / "x.py"))
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["unmapped"], ["x.py"])

    def test_CLI_MAP_AC04_read_only(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")], code=["src/*.py"]),
                "src/a.py": "a = 1\n",
                "src/b.txt": "b\n",
                "notes/c.md": "c\n",
            }
        )
        elsewhere = self.outside_dir()
        outside_file = elsewhere / "x.py"
        outside_file.write_text("x = 1\n", encoding="utf-8")
        given = [root / "src" / "a.py", root / "src" / "b.txt", root / "notes" / "c.md"]
        before = snapshot(root)
        outside_before = snapshot(elsewhere)
        with refuse_opening([*given, outside_file]) as attempts:
            code, payload, _ = self.run_map(root, "src/a.py", "src/b.txt", "notes/c.md")
            self.assertEqual(code, 0, payload)
            self.assertEqual(self.file_specs(payload), {"src/a.py": ["ALPHA"]})
            code, payload, _ = self.run_map(root, "src/a.py", str(outside_file))
            self.assertEqual(code, 1, payload)
            code, payload, _ = self.run_map(root, "src/missing.py")
            self.assertEqual(code, 0, payload)
        self.assertEqual(attempts, [])
        self.assertEqual(snapshot(root), before)
        self.assertEqual(snapshot(elsewhere), outside_before)

    def test_CLI_MAP_AC04_refusal_payload_is_only_output(self) -> None:
        root = self.project(
            {spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")], code=["src/*.py"])}
        )
        with contextlib.chdir(root):
            code, out, err = run_cli(["map", "--json", "src/a.py", "../other/x.py"])
        self.assertEqual(code, 1)
        self.assertEqual(err, "")
        decoder = json.JSONDecoder()
        payload, end = decoder.raw_decode(out)
        self.assertEqual(out[end:].strip(), "", out)
        self.assertNotIn("files", payload)
        self.assertNotIn("unmapped", payload)
        self.assertEqual(set(payload), {"schema", "ok", "error"})


class FillProject(MapCase):
    """A project with DEMO on main and changed files on `specone/demo` (no tests here)."""

    def branch_project(self) -> Path:
        """Writes DEMO on main, then changes files on `specone/demo`.

        Returns:
            The project root, on branch `specone/demo`.
        """
        from tests.git_support import commit_all, git

        root = self.project({spec_file("DEMO"): spec_text("DEMO", [(1, "One")], code=["src/a.py"])})
        git(root, "init", "-q", "-b", "main")
        commit_all(root, "main")
        git(root, "checkout", "-q", "-b", "specone/demo")
        for rel, text in {
            "src/a.py": "a = 1\n",
            "src/b.py": "b = 1\n",
            "tests/test_b.py": "def test_b():\n    pass\n",
            ".specone/state/DEMO.json": "{}\n",
            # Files `specone init` writes never count (owner plan D1).
            "AGENTS.md": "# agents\n",
            ".claude/skills/specone-spec/SKILL.md": "x\n",
            ".agents/skills/specone-help/SKILL.md": "x\n",
            f"{SPECS}/demo/design.md": "# design\n",
            ".env": "NOT-A-REAL-SECRET=1\n",
        }.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        commit_all(root, "work")
        return root

    def fill(self, root: Path) -> tuple[int, dict[str, Any]]:
        """Runs `specone map --fill DEMO --json` in the project."""
        with contextlib.chdir(root):
            code, out, _err = run_cli(["map", "--fill", "DEMO", "--json"])
        payload: dict[str, Any] = json.loads(out)
        return code, payload


class FillAC05Test(FillProject):
    """CLI-MAP-AC05: `specone map --fill <id>` fills `code` and `tests` from the branch."""

    def test_CLI_MAP_AC05_fill_adds_code_and_tests(self) -> None:
        root = self.branch_project()
        spec = root / spec_file("DEMO")
        before = spec.read_text(encoding="utf-8")
        with refuse_opening([root / ".env"]) as attempts:
            code, payload = self.fill(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(attempts, [])
        self.assertEqual(check(payload, load_schema("map-1")), [])
        fill = payload["fill"]
        self.assertEqual(fill["added"], ["src/b.py", "tests/test_b.py"])
        self.assertEqual((fill["code"], fill["tests"]), (["src/b.py"], ["tests/test_b.py"]))
        after = spec.read_text(encoding="utf-8")
        self.assertEqual(
            after,
            before.replace("code: [src/a.py]", "code: [src/a.py, src/b.py]").replace(
                "tests: []", "tests: [tests/test_b.py]"
            ),
        )
        # A second run adds nothing and writes nothing.
        stamp = spec.stat().st_mtime_ns
        code, payload = self.fill(root)
        self.assertEqual((code, payload["fill"]["added"]), (0, []))
        self.assertEqual(spec.stat().st_mtime_ns, stamp)

    def test_CLI_MAP_AC05_block_list_keeps_other_bytes(self) -> None:
        root = self.branch_project()
        spec = root / spec_file("DEMO")
        text = spec.read_text(encoding="utf-8").replace(
            "code: [src/a.py]\n", "code:\n  - src/a.py\n"
        )
        spec.write_text(text, encoding="utf-8")
        code, payload = self.fill(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(
            spec.read_text(encoding="utf-8"),
            text.replace("  - src/a.py\n", "  - src/a.py\n  - src/b.py\n").replace(
                "tests: []", "tests: [tests/test_b.py]"
            ),
        )

    def test_CLI_MAP_AC05_dynamic_route_files_add_their_folder(self) -> None:
        # CLI-MAP-AC05 (recheck round 1, bug 4): a Next.js `[slug].js` file cannot be a
        # front matter entry, so its nearest safe folder is added instead; none dropped.
        from tests.git_support import commit_all

        root = self.branch_project()
        for rel in ("pages/api/posts/[slug].js", "pages/api/posts/[slug]/publish.js"):
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("export default 1;\n", encoding="utf-8")
        commit_all(root, "routes")
        code, payload = self.fill(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["fill"]["code"], ["pages/api/posts/", "src/b.py"])
        self.assertIn(
            "code: [src/a.py, pages/api/posts/, src/b.py]",
            (root / spec_file("DEMO")).read_text(encoding="utf-8"),
        )
        self.assertEqual(self.fill(root)[1]["fill"]["added"], [])

    def test_CLI_MAP_AC05_outside_git_or_no_merge_base_exit_1(self) -> None:
        from tests.git_support import commit_all, git

        root = self.project({spec_file("DEMO"): spec_text("DEMO", [(1, "One")], code=["src/a.py"])})
        before = snapshot(root)
        code, payload = self.fill(root)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertEqual(snapshot(root), before)
        git(root, "init", "-q", "-b", "main")
        commit_all(root, "main")
        git(root, "checkout", "-q", "--orphan", "specone/demo")
        (root / "src").mkdir()
        (root / "src" / "b.py").write_text("b = 1\n", encoding="utf-8")
        commit_all(root, "orphan")
        spec_bytes = (root / spec_file("DEMO")).read_bytes()
        code, payload = self.fill(root)
        self.assertEqual(code, 1, payload)
        self.assertIn("merge base", payload["error"])
        self.assertEqual((root / spec_file("DEMO")).read_bytes(), spec_bytes)

    def test_CLI_MAP_AC04_files_and_fill_are_exclusive(self) -> None:
        # CLI-MAP-AC04: without --fill the command stays read-only; files with
        # --fill, or neither, is a usage error.
        root = self.branch_project()
        with contextlib.chdir(root):
            self.assertEqual(run_cli(["map", "--json"])[0], 2)
            self.assertEqual(run_cli(["map", "--fill", "DEMO", "src/b.py", "--json"])[0], 2)


if __name__ == "__main__":
    unittest.main()
