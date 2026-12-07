"""Tests for the Spec Kit extension (spec: HOST-SPECKIT, AC01 to AC04).

The extension in `plugin/integrations/speckit/` holds no logic: its command
file tells the agent to run `specone adopt`, `specone validate --require-tests`
and `specone trace` through the project launcher and to report the result.
The unit tests check the manifest against the Spec Kit 1.4.5 extension rules
(`docs/extensions/api.md`, `developing.md`) and the command text; the
integration tests run that exact CLI sequence on a temporary Spec Kit-shaped
project with a real `specone init` from this checkout. Adopted AC IDs are built
from parts (`adopt_support.ac_id`), never written literally (HOST-SPECKIT
design, Risks). No test calls the network; the `specify` test runs only when
the Spec Kit CLI is installed and `SPECONE_HOST_TESTS=1` is set.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from specone import __version__
from tests.adopt_support import ac_id
from tests.git_support import REPO, copy_specone
from tests.schema_check import check, load_schema

EXT = REPO / "plugin" / "integrations" / "speckit"
MANIFEST = EXT / "extension.yml"
COMMAND = EXT / "commands" / "verify.md"
README = EXT / "README.md"
SPEC = REPO / "specs" / "features" / "host-speckit" / "spec.md"
SEED = REPO / "evals" / "seeds" / "speckit-user-auth"
FEATURE = "specs/003-user-auth"
SK = "SK003-USER-AUTH"
LAUNCHER = ".specone/bin/specone"
ADOPT_FILES = {".specone/adopted.json", "specs/features/sk003-user-auth/spec.md"}
SPECKIT_VERSION = "1.4.5"
ID_RE = re.compile(r"^[a-z0-9-]+$")
COMMAND_RE = re.compile(r"^speckit\.[a-z0-9-]+\.[a-z0-9-]+$")
PEP440_RE = re.compile(r"^v?\d+(\.\d+)*((a|b|rc)\d+)?(\.post\d+)?(\.dev\d+)?$")


# --- a small YAML subset reader (block mappings, `- ` lists, scalars) ---------


def _scalar(text: str) -> Any:
    """Reads one YAML scalar of the subset the manifest is written in.

    Args:
        text: The value text after `key:`.

    Returns:
        A str, bool, None or a list of str (flow list `[a, b]`).
    """
    text = text.strip()
    if text.startswith('"') and text.endswith('"') and len(text) >= 2:
        return text[1:-1]
    if text.startswith("[") and text.endswith("]"):
        return [_scalar(part) for part in text[1:-1].split(",") if part.strip()]
    return {"true": True, "false": False, "null": None, "": None}.get(text, text)


def _lines(text: str) -> list[tuple[int, str]]:
    """Returns the meaningful lines of a YAML text with their indentation.

    Args:
        text: The YAML text.

    Returns:
        `(indent, content)` pairs without blank and comment lines.
    """
    found = []
    for raw in text.splitlines():
        stripped = raw if '"' in raw else raw.split(" #", 1)[0].rstrip()
        if stripped.strip() and not stripped.lstrip().startswith("#"):
            found.append((len(stripped) - len(stripped.lstrip()), stripped.strip()))
    return found


def _block(lines: list[tuple[int, str]], start: int, indent: int) -> tuple[Any, int]:
    """Reads a mapping or list block that starts at `start`.

    Args:
        lines: The output of `_lines`.
        start: The first line of the block.
        indent: The block's indentation.

    Returns:
        The value and the index of the first line after the block.
    """
    if lines[start][1].startswith("- "):
        items: list[Any] = []
        i = start
        while i < len(lines) and lines[i][0] == indent and lines[i][1].startswith("- "):
            rest = lines[i][1][2:]
            if ":" in rest and not rest.startswith('"'):
                sub = [(indent + 2, rest), *lines[i + 1 :]]
                value, used = _block(sub, 0, indent + 2)
                items.append(value)
                i += used
            else:
                items.append(_scalar(rest))
                i += 1
        return items, i
    mapping: dict[str, Any] = {}
    i = start
    while i < len(lines) and lines[i][0] == indent:
        key, _, rest = lines[i][1].partition(":")
        if rest.strip():
            mapping[key.strip()] = _scalar(rest)
            i += 1
        elif i + 1 < len(lines) and lines[i + 1][0] > indent:
            mapping[key.strip()], i = _block(lines, i + 1, lines[i + 1][0])
        else:
            mapping[key.strip()] = None
            i += 1
    return mapping, i


def read_yaml(text: str) -> Any:
    """Reads the YAML subset used by the extension files.

    Args:
        text: The YAML text.

    Returns:
        The parsed value.
    """
    lines = _lines(text)
    return _block(lines, 0, lines[0][0])[0] if lines else {}


def frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Splits a command file into its frontmatter and body.

    Args:
        text: The command file text.

    Returns:
        The parsed frontmatter and the body.
    """
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    assert match, "command file has no frontmatter"
    data = read_yaml(match.group(1))
    assert isinstance(data, dict)
    return data, match.group(2)


def manifest() -> dict[str, Any]:
    """Reads `extension.yml`.

    Returns:
        The manifest as a dict.
    """
    data = read_yaml(MANIFEST.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def command_body() -> str:
    """Returns the body of `commands/verify.md` with lines joined.

    Returns:
        The body text, whitespace runs collapsed to one space.
    """
    return " ".join(frontmatter(COMMAND.read_text(encoding="utf-8"))[1].split())


# --- unit: manifest (AC01) ----------------------------------------------------


class ReaderTest(unittest.TestCase):
    """HOST-SPECKIT-AC01: the YAML subset reader the manifest tests rely on."""

    def test_HOST_SPECKIT_AC01_reader_reads_the_subset(self) -> None:
        text = (
            "# comment\n"
            'a: "x"\n'
            "b:\n"
            "  c: true\n"
            "  d: false\n"
            "  e: null\n"
            '  f: [one, "two"]\n'
            "  g:\n"
            '    - name: "n"\n'
            "      file: f.md\n"
            "    - plain\n"
            "h:\n"
        )
        self.assertEqual(
            read_yaml(text),
            {
                "a": "x",
                "b": {
                    "c": True,
                    "d": False,
                    "e": None,
                    "f": ["one", "two"],
                    "g": [{"name": "n", "file": "f.md"}, "plain"],
                },
                "h": None,
            },
        )
        self.assertEqual(read_yaml("# only\n"), {})


class ManifestTest(unittest.TestCase):
    """HOST-SPECKIT-AC01: the manifest follows Spec Kit's extension rules."""

    def test_HOST_SPECKIT_AC01_folder_has_manifest_readme_and_command(self) -> None:
        for path in (MANIFEST, README, COMMAND):
            with self.subTest(path=path.name):
                self.assertTrue(path.is_file(), f"missing {path.relative_to(REPO)}")
        names = sorted(p.relative_to(EXT).as_posix() for p in EXT.rglob("*") if p.is_file())
        self.assertEqual(names, ["README.md", "commands/verify.md", "extension.yml"])

    def test_HOST_SPECKIT_AC01_manifest_schema_and_extension_fields(self) -> None:
        data = manifest()
        self.assertEqual(data["schema_version"], "1.0")
        self.assertIn('schema_version: "1.0"', MANIFEST.read_text(encoding="utf-8"))
        ext = data["extension"]
        self.assertEqual(ext["id"], "specone")
        self.assertRegex(ext["id"], ID_RE)
        self.assertTrue(ext["name"])
        self.assertRegex(ext["version"], PEP440_RE)
        self.assertEqual(ext["version"], __version__)
        self.assertTrue(0 < len(ext["description"]) < 200)
        self.assertEqual(ext["effect"], "read-only")
        for key in ("config", "templates", "scripts"):
            self.assertNotIn(key, data["provides"])
        self.assertNotIn("tools", data["requires"])

    def test_HOST_SPECKIT_AC01_one_command_namespaced_with_existing_file(self) -> None:
        commands = manifest()["provides"]["commands"]
        self.assertEqual(len(commands), 1)
        (cmd,) = commands
        self.assertEqual(cmd["name"], "speckit.specone.verify")
        self.assertRegex(cmd["name"], COMMAND_RE)
        self.assertEqual(cmd["name"].split(".")[1], manifest()["extension"]["id"])
        self.assertEqual(cmd["file"], "commands/verify.md")
        self.assertTrue((EXT / cmd["file"]).is_file())
        self.assertTrue(cmd["description"])

    def test_HOST_SPECKIT_AC01_one_mandatory_after_implement_hook(self) -> None:
        hooks = manifest()["hooks"]
        self.assertEqual(list(hooks), ["after_implement"])
        hook = hooks["after_implement"]
        self.assertIsInstance(hook, dict)
        self.assertEqual(hook["command"], "speckit.specone.verify")
        self.assertIs(hook["optional"], False)
        self.assertTrue(hook["description"])
        self.assertNotIn("condition", hook)
        self.assertNotIn("prompt", hook)

    def test_HOST_SPECKIT_AC01_speckit_version_names_rules_version(self) -> None:
        self.assertEqual(manifest()["requires"]["speckit_version"], f">={SPECKIT_VERSION}")
        design = (SPEC.parent / "design.md").read_text(encoding="utf-8")
        self.assertIn(f"v{SPECKIT_VERSION}", design)
        self.assertIn("Spec Kit 1.4.x", SPEC.read_text(encoding="utf-8"))

    def test_HOST_SPECKIT_AC01_command_scripts_use_core_paths_only(self) -> None:
        meta, body = frontmatter(COMMAND.read_text(encoding="utf-8"))
        self.assertTrue(meta["description"])
        scripts = meta["scripts"]
        self.assertEqual(
            scripts,
            {
                "sh": "../../scripts/bash/check-prerequisites.sh --json --paths-only",
                "ps": "../../scripts/powershell/check-prerequisites.ps1 -Json -PathsOnly",
                "py": "../../scripts/python/check_prerequisites.py --json --paths-only",
            },
        )
        self.assertIn("{SCRIPT}", body)

    def test_HOST_SPECKIT_AC01_readme_gives_install_update_and_windows(self) -> None:
        text = " ".join(README.read_text(encoding="utf-8").split())
        for needle in (
            "git submodule add -b dist",
            "tools/specone/specone init",
            "specify extension add --dev tools/specone/plugin/integrations/speckit",
            "--force",
            "read-only",
            "python .specone/bin/specone",
            "speckit_found",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_HOST_SPECKIT_AC01_specify_extension_add_dev_registers_hook(self) -> None:
        specify = shutil.which("specify")
        if specify is None or os.environ.get("SPECONE_HOST_TESTS") != "1":
            self.skipTest(
                "needs the Spec Kit CLI `specify` (specify-cli 1.4.5) and SPECONE_HOST_TESTS=1"
            )
        with temp_dir() as tmp:
            for args in (
                ["init", "--here", "--integration", "claude", "--script", "sh", "--force"],
                ["extension", "add", "--dev", str(EXT)],
            ):
                proc = subprocess.run(
                    [specify, *args], cwd=tmp, capture_output=True, text=True, check=False
                )
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            config = (tmp / ".specify" / "extensions.yml").read_text(encoding="utf-8")
            self.assertRegex(config, r"(?m)^\s*-\s*specone\s*$|installed:.*specone")
            self.assertRegex(config, r"after_implement:\s*\n\s*-\s*extension:\s*specone")
            self.assertRegex(config, r"command:\s*speckit\.specone\.verify")
            self.assertRegex(config, r"enabled:\s*true")
            self.assertRegex(config, r"optional:\s*false")
            self.assertTrue((tmp / ".specify/extensions/specone/extension.yml").is_file())


# --- unit: command text (AC02 to AC04) ---------------------------------------


def _field_exists(schema: dict[str, Any], path: str) -> bool:
    """Checks that a dotted field path (`a[].b`) exists in a JSON schema.

    Args:
        schema: The loaded schema.
        path: The field path, `[]` marking an array item.

    Returns:
        True when every part is a declared property.
    """
    node: dict[str, Any] = schema
    for part in path.split("."):
        is_list = part.endswith("[]")
        props = node.get("properties", {})
        name = part[:-2] if is_list else part
        if name not in props:
            return False
        node = props[name]
        if is_list:
            node = node.get("items", {})
    return True


class CommandTextTest(unittest.TestCase):
    """HOST-SPECKIT-AC02 to AC04: what `commands/verify.md` tells the agent."""

    def test_HOST_SPECKIT_AC02_command_is_short(self) -> None:
        self.assertLess(len(COMMAND.read_text(encoding="utf-8").splitlines()), 80)

    def test_HOST_SPECKIT_AC02_command_runs_launcher_adopt_validate_trace_in_order(self) -> None:
        body = command_body()
        calls = [
            f"{LAUNCHER} adopt '<FEATURE_DIR>' --json",
            f"{LAUNCHER} validate --require-tests <ID> --json",
            f"{LAUNCHER} trace <ID> --json",
        ]
        positions = [body.find(call) for call in calls]
        self.assertNotIn(-1, positions, positions)
        self.assertEqual(positions, sorted(positions))
        self.assertIn(f"python {LAUNCHER}", body)
        self.assertNotIn("--from-state", body)
        # Bare `specone` is named only as the CI check, never as a command to run here.
        self.assertIsNone(re.search(r"`specone (adopt|trace)", body))
        self.assertEqual(body.count("`specone validate"), 1)

    def test_HOST_SPECKIT_AC02_two_apps_asks_app_and_ci_check(self) -> None:
        # HOST-SPECKIT-AC02 (Constraints, ADOPT-AC06, ADOPT-AC07): adopt asking for
        # --app makes the command ask which app and run adopt again with it; the
        # last line names the CI check `adopt --check`.
        body = " ".join(command_body().split())
        self.assertIn("names `--app`", body)
        self.assertIn("ask the user which of the apps it lists", body)
        self.assertIn(f"{LAUNCHER} adopt '<FEATURE_DIR>' --app <name> --json", body)
        self.assertIn(f"{LAUNCHER} adopt --check", body)
        self.assertLess(len(COMMAND.read_text(encoding="utf-8").splitlines()), 80)

    def test_HOST_SPECKIT_AC02_command_resolves_feature_without_guessing(self) -> None:
        body = command_body()
        order = [body.find("$ARGUMENTS"), body.find("FEATURE_DIR"), body.find("{SCRIPT}")]
        self.assertNotIn(-1, order)
        self.assertEqual(order, sorted(order))
        self.assertIn("Never guess a feature folder", body)

    def test_HOST_SPECKIT_AC02_command_reports_scenario_text_and_not_proven(self) -> None:
        body = command_body()
        for needle in (
            "untested_ac",
            "`adopt.specs[].acs[].text`",
            "Not proven: N of M acceptance scenarios have no test.",
            "Proven: every acceptance scenario is traced to a test",
            "add a test that names <AC ID>",
            "specone validate --require-tests",
            "Exit 1 of validate means gaps",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, body)

    def test_HOST_SPECKIT_AC02_command_names_only_adopt_schema_fields(self) -> None:
        body = command_body()
        named = re.findall(
            r"`(adopt|validate|trace|error)\.([a-z_]+(?:\[\])?(?:\.[a-z_]+(?:\[\])?)*)`", body
        )
        self.assertGreaterEqual({tool for tool, _ in named}, {"adopt", "validate", "trace"})
        for tool, path in named:
            with self.subTest(field=f"{tool}.{path}"):
                self.assertTrue(_field_exists(load_schema(f"{tool}-1"), path))
        self.assertFalse(_field_exists(load_schema("adopt-1"), "specs[].acs[].scenario"))

    def test_HOST_SPECKIT_AC03_command_handles_missing_launcher_and_exit_2(self) -> None:
        body = command_body()
        for needle in (
            "specone is not set up in this project",
            "tools/specone/specone init",
            "exits 2",
            "does not exist",
            "`error.error`",
            "neither proven nor unproven",
            "End the command normally",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, body)

    def test_HOST_SPECKIT_AC04_command_forbids_edits_and_other_commands(self) -> None:
        body = command_body()
        for needle in (
            "Do not edit code, tests, specs or Spec Kit files",
            "Do not run tests or any other command",
            "only report",
            ".specone/adopted.json",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, body)

    def test_HOST_SPECKIT_AC04_paths_only_script_flags_are_read_only(self) -> None:
        meta, body = frontmatter(COMMAND.read_text(encoding="utf-8"))
        for runtime, line in meta["scripts"].items():
            with self.subTest(runtime=runtime):
                self.assertTrue(line.endswith(("--paths-only", "-PathsOnly")))
                self.assertNotIn("persist", line.lower())
        self.assertNotIn("feature.json", body)


# --- integration: the CLI sequence (AC02 to AC04) ----------------------------


@contextlib.contextmanager
def temp_dir() -> Iterator[Path]:
    """Yields a resolved temporary folder that is removed afterwards.

    Yields:
        The folder.
    """
    with tempfile.TemporaryDirectory() as raw:
        yield Path(raw).resolve()


def clean_env() -> dict[str, str]:
    """Returns `os.environ` without specone, plugin and PYTHONPATH variables.

    Returns:
        The environment for subprocess calls.
    """
    drop = {"SPECONE_CLI", "CLAUDE_PLUGIN_ROOT", "CLAUDE_CONFIG_DIR", "PYTHONPATH"}
    return {k: v for k, v in os.environ.items() if k not in drop}


def run_py(script: Path, args: list[str], cwd: Path) -> tuple[int, str, str]:
    """Runs a Python script the way the command file runs the launcher on Windows.

    Args:
        script: The script (`python <script>` also works for the sh/Python launcher).
        args: The arguments.
        cwd: The working folder.

    Returns:
        The exit code, stdout and stderr.
    """
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        cwd=cwd,
        env=clean_env(),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def speckit_project(tmp: Path) -> Path:
    """Builds a Spec Kit project with specone as a submodule-shaped `tools/specone`.

    `specone init` runs from that copy, so `.specone/bin/specone` exists.

    Args:
        tmp: An empty folder.

    Returns:
        The project root.
    """
    root = tmp / "proj"
    shutil.copytree(SEED, root)
    (root / ".specify" / "feature.json").write_text(
        json.dumps({"feature_directory": FEATURE}) + "\n", encoding="utf-8"
    )
    copy_specone(root / "tools" / "specone")
    cli = root / "tools" / "specone" / "plugin" / "cli" / "bin" / "specone"
    code, out, err = run_py(cli, ["--root", str(root), "init", "--json"], root)
    assert code == 0, out + err
    return root


def write_tests(root: Path, numbers: list[int]) -> None:
    """Writes a test file that mentions the adopted AC IDs of `numbers`.

    Args:
        root: The project root.
        numbers: The AC numbers to mention.
    """
    lines = [f"def test_{n}() -> None:  # {ac_id(SK, n)}\n    pass\n" for n in numbers]
    (root / "tests").mkdir(exist_ok=True)
    (root / "tests" / "test_auth.py").write_text("\n".join(lines), encoding="utf-8")


def hashes(root: Path) -> dict[str, str]:
    """Hashes every file of the project except the specone submodule copy.

    Runtime lock files (`.specone/**/*.lock`, git-ignored by the `.specone/.gitignore`
    that `specone init` writes) are left out: they are not project content.

    Args:
        root: The project root.

    Returns:
        Root-relative POSIX path to SHA-256.
    """
    found = {}
    for path in root.rglob("*"):
        rel = path.relative_to(root).as_posix()
        runtime = rel.startswith(".specone/") and rel.endswith(".lock")
        if path.is_file() and not rel.startswith("tools/") and not runtime:
            found[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def sequence(root: Path) -> list[tuple[int, Any]]:
    """Runs the command file's CLI sequence: adopt, then validate and trace.

    Args:
        root: The project root.

    Returns:
        `(exit code, parsed JSON)` for adopt, validate and trace.
    """
    launcher = root / LAUNCHER
    code, out, err = run_py(launcher, ["adopt", FEATURE, "--json"], root)
    assert code == 0, out + err
    adopted = json.loads(out)
    spec_id = adopted["specs"][0]["id"]
    results: list[tuple[int, Any]] = [(code, adopted)]
    for args in (["validate", "--require-tests", spec_id], ["trace", spec_id]):
        code, out, err = run_py(launcher, [*args, "--json"], root)
        results.append((code, json.loads(out)))
    return results


class SequenceTest(unittest.TestCase):
    """HOST-SPECKIT-AC02 to AC04: the CLI sequence on a temporary Spec Kit project."""

    def test_HOST_SPECKIT_AC02_sequence_two_of_three_tested_reports_untested(self) -> None:
        with temp_dir() as tmp:
            root = speckit_project(tmp)
            write_tests(root, [1, 2])
            (a_code, adopted), (v_code, valid), (t_code, trace) = sequence(root)
            check(adopted, load_schema("adopt-1"))
            check(valid, load_schema("validate-1"))
            check(trace, load_schema("trace-1"))
            self.assertEqual((a_code, v_code, t_code), (0, 1, 0), (valid, trace))
            spec = adopted["specs"][0]
            self.assertEqual(spec["id"], SK)
            self.assertEqual(len(spec["acs"]), 3)
            untested = [i for i in valid["issues"] if i["code"] == "untested_ac"]
            self.assertEqual(len(untested), 1)
            self.assertIn(ac_id(SK, 3), untested[0]["message"])
            third = next(a for a in spec["acs"] if a["id"] == ac_id(SK, 3))
            self.assertIn("**Given** a signed-in user", third["text"])
            acs = trace["specs"][0]["acs"]
            tested = [a for a in acs if a["tests"]]
            self.assertEqual([a["id"] for a in tested], [ac_id(SK, 1), ac_id(SK, 2)])
            for item in tested:
                self.assertEqual(item["tests"][0]["file"], "tests/test_auth.py")
                self.assertGreaterEqual(item["tests"][0]["line"], 1)

    def test_HOST_SPECKIT_AC02_sequence_all_tested_validate_exits_0(self) -> None:
        with temp_dir() as tmp:
            root = speckit_project(tmp)
            write_tests(root, [1, 2, 3])
            (_, _), (v_code, valid), (_, trace) = sequence(root)
            self.assertEqual(v_code, 0, valid)
            self.assertTrue(valid["ok"])
            self.assertEqual(trace["specs"][0]["tested"], trace["specs"][0]["total"])

    def test_HOST_SPECKIT_AC03_launcher_with_gone_cli_exits_2_with_error(self) -> None:
        with temp_dir() as tmp:
            root = speckit_project(tmp)
            shutil.rmtree(root / "tools")
            before = hashes(root)
            code, out, err = run_py(root / LAUNCHER, ["adopt", FEATURE, "--json"], root)
            self.assertEqual(code, 2, out + err)
            payload = json.loads(out)
            check(payload, load_schema("error-1"))
            self.assertIn("git submodule update --init", payload["error"])
            code, out, err = run_py(root / LAUNCHER, ["adopt", FEATURE], root)
            self.assertEqual(code, 2)
            self.assertIn("git submodule update --init", out + err)
            self.assertEqual(hashes(root), before)

    def test_HOST_SPECKIT_AC04_sequence_writes_only_adopt_files(self) -> None:
        with temp_dir() as tmp:
            root = speckit_project(tmp)
            write_tests(root, [1, 2])
            before = hashes(root)
            sequence(root)
            after = hashes(root)
            changed = {p for p in set(before) | set(after) if before.get(p) != after.get(p)}
            self.assertEqual(changed, ADOPT_FILES)
            sequence(root)
            self.assertEqual(hashes(root), after)


if __name__ == "__main__":
    unittest.main()
