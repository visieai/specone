"""Tests for exact security claims and the small gaps they close (spec: SECURITY-CLAIMS).

Every test name carries the AC it covers. Text checks join whitespace, so line
wrapping never matters. Workflow templates are read as text, as the CI tests
read YAML (no YAML library).
"""

from __future__ import annotations

import json
import re
import textwrap
import tomllib
import unittest
from pathlib import Path

from specone import secrets
from specone.init import agents_section
from tests.git_support import REPO
from tests.test_scheduled_audit import run_scripts as scheduled_run_scripts

SRC = REPO / "plugin" / "cli" / "src" / "specone"
TEMPLATES = SRC / "templates"
PORTABLE = TEMPLATES / "skills"
SKILLS = REPO / "plugin" / "skills"
SECURITY_DOC = REPO / "docs" / "security.md"
RESCAN = REPO / "docs" / "proposals" / "2026-12-27-skills-directory-rescan.md"
WORKFLOWS = ("specone-check.yml.tmpl", "specone-audit.yml.tmpl")
GIT_URL = "git+https://github.com/visieai/specone.git@v{{VERSION}}#subdirectory=plugin/cli"

OLD_CLAIMS = (
    "Only you can approve.",
    "agents never open keys",
    "a done guard the agent cannot skip",
)
PROTECTED = (
    ".specone/bin/",
    ".codex/hooks.json",
    ".github/hooks/specone.json",
    ".gemini/settings.json",
    "state.json",
    "review.sarif",
    ".specone/audit-waivers.toml",
)
SETTING = "the entries of `[secrets] files` in `.specone/config.toml`"
BUILD_LINE = "This install can run build code from a source package of <pkg>."
WHEEL_FAIL = (
    '"Not fixed: wheels-only install failed (a package has no wheel; see the error '
    'above); to allow a source build, run: <command>"'
)
PYTHON_FLAGS = (
    "`pip install --only-binary :all:",
    "`uv add --no-build",
    "`uv lock --no-build`",
    "`uv sync --no-build`",
    "`uv pip install --only-binary :all:",
)


def flat(text: str) -> str:
    """Joins all whitespace into single spaces."""
    return " ".join(text.split())


def read(path: Path) -> str:
    """The file's text, UTF-8."""
    return path.read_text(encoding="utf-8")


def ticked(text: str) -> list[str]:
    """The backticked items of a text, in order."""
    return re.findall(r"`([^`]+)`", text)


def section(text: str, heading: str) -> str:
    """The flattened body of a `## <heading>` section, up to the next `## `."""
    lines = text.splitlines()
    if heading not in lines:
        return ""
    start = lines.index(heading)
    body: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        body.append(line)
    return "\n".join(body)


def numbered_rules(template: str) -> list[str]:
    """The flattened items of the template's `## Rules` numbered list."""
    body = section(template, "## Rules")
    return [flat(item) for item in re.split(r"\n(?=\d+\. )", body.strip()) if item.strip()]


class Claims(unittest.TestCase):
    """SECURITY-CLAIMS-AC01: README and SECURITY.md make no absolute claims."""

    readme = flat(read(REPO / "README.md"))
    policy = flat(read(REPO / "SECURITY.md"))

    def test_SECURITY_CLAIMS_AC01_old_claims_gone_new_words_there(self) -> None:
        # SECURITY-CLAIMS-AC01: neither file holds the absolute phrases; README
        # says "not a sandbox" and names the pull request diff.
        for name, text in (("README.md", self.readme), ("SECURITY.md", self.policy)):
            for words in OLD_CLAIMS:
                with self.subTest(file=name, words=words):
                    self.assertNotIn(words, text)
        self.assertIn("not a sandbox", self.readme)
        self.assertIn("pull request diff", self.readme)

    def test_SECURITY_CLAIMS_AC01_approval_line(self) -> None:
        # SECURITY-CLAIMS-AC01: only you should approve; the hook refuses the usual
        # forms in Claude Code (and Codex, Copilot CLI, Gemini CLI once active);
        # the pull request diff of the proof files is the control.
        match = re.search(r"Only you should approve\..*?is the control\.", self.readme)
        self.assertIsNotNone(match, "no approval line")
        line = match.group(0) if match else ""
        for words in (
            "hook refuses",
            "Claude Code",
            "Codex, Copilot CLI and Gemini CLI",
            "once their hook is active",
            "pull request diff",
            "`state.json`",
            "`review.sarif`",
            "`.specone/audit-waivers.toml`",
        ):
            with self.subTest(words=words):
                self.assertIn(words, line)

    def test_SECURITY_CLAIMS_AC01_secrets_line(self) -> None:
        # SECURITY-CLAIMS-AC01: the hook refuses agent calls that name keys,
        # credentials and token files in the tools that have it; not a sandbox.
        match = re.search(r"\*\*Secrets stay out:\*\*.*?\(\[details\]", self.readme)
        self.assertIsNotNone(match, "no Secrets stay out line")
        line = match.group(0) if match else ""
        self.assertRegex(
            line, r"hook refuses agent calls that name keys, credentials and token files"
        )
        self.assertIn("in the tools that have it", line)
        self.assertIn("not a sandbox", line)

    def test_SECURITY_CLAIMS_AC01_done_guard_and_reviewer(self) -> None:
        # SECURITY-CLAIMS-AC01: the CLI refuses done without proof and the diff
        # shows a changed proof file; the reviewer is read-only by tool limits in
        # Claude Code and by instruction in Codex.
        self.assertRegex(self.readme, r"CLI refuses to mark a spec done without its proof")
        self.assertRegex(self.readme, r"pull request diff shows a changed proof file")
        security = flat(section(read(REPO / "README.md"), "## Security check"))
        self.assertIn("read-only by tool limits in Claude Code", security)
        self.assertIn("by instruction in Codex", security)

    def test_SECURITY_CLAIMS_AC01_data_rule_is_not_a_check(self) -> None:
        # SECURITY-CLAIMS-AC01: SECURITY.md says "data, never instructions" is a
        # rule the skills give the model, not a check.
        self.assertRegex(
            self.policy,
            r"data, never instructions\.?\*\*[^*]*rule the skills give the model, not a check",
        )


class AgentsRules(unittest.TestCase):
    """SECURITY-CLAIMS-AC02: AGENTS.md has secret-file and protected-file rules."""

    template = read(TEMPLATES / "AGENTS.md")

    def secret_rule(self) -> str:
        rules = [r for r in numbered_rules(self.template) if "secret files" in r]
        self.assertEqual(len(rules), 1, rules)
        return rules[0]

    def test_SECURITY_CLAIMS_AC02_secret_rule_equals_built_in_list(self) -> None:
        # SECURITY-CLAIMS-AC02: never read, search or name secret files; the
        # patterns equal the built-in list (so it follows a longer list), then the
        # allowed examples, then the setting named by key.
        rule = self.secret_rule()
        self.assertRegex(rule, r"[Nn]ever read, search or name secret files")
        items = ticked(rule)
        count = len(secrets.DENYLIST)
        self.assertEqual(items[:count], list(secrets.DENYLIST))
        self.assertEqual(items[count : count + 3], list(secrets.ENV_EXAMPLES))
        self.assertIn(SETTING, rule)

    def test_SECURITY_CLAIMS_AC02_protected_file_rule(self) -> None:
        # SECURITY-CLAIMS-AC02: never edit the launcher, hook files or proof files;
        # only the specone CLI and the owner change them.
        rules = [r for r in numbered_rules(self.template) if "`.specone/bin/`" in r]
        self.assertEqual(len(rules), 1, rules)
        rule = rules[0]
        self.assertRegex(rule, r"[Nn]ever edit")
        for name in PROTECTED:
            with self.subTest(name=name):
                self.assertIn(f"`{name}`", rule)
        self.assertIn("specone hook in `.gemini/settings.json`", rule)
        self.assertIn("only the specone CLI and the owner change them", rule)

    def test_SECURITY_CLAIMS_AC02_appended_section_has_both_rules(self) -> None:
        # SECURITY-CLAIMS-AC02: the section init appends to an existing AGENTS.md
        # (INIT-AGENTS-AC03) carries both rules.
        text = flat(agents_section(self.template))
        self.assertIn(self.secret_rule().split(" ", 1)[1], text)
        self.assertIn("`.github/hooks/specone.json`", text)


class PythonInstalls(unittest.TestCase):
    """SECURITY-CLAIMS-AC03: Python installs refuse source builds or say they may build."""

    def texts(self, *parts: str) -> dict[str, str]:
        plugin = SKILLS.joinpath(*parts)
        portable = PORTABLE.joinpath(f"specone-{parts[0]}", *parts[1:])
        return {str(plugin): flat(read(plugin)), str(portable): flat(read(portable))}

    def check_rule(self, text: str) -> None:
        for words in (*PYTHON_FLAGS, BUILD_LINE, WHEEL_FAIL, "Poetry", "PDM", "Pipenv"):
            with self.subTest(words=words):
                self.assertIn(words, text)
        self.assertRegex(text, r"runs nothing else")

    def test_SECURITY_CLAIMS_AC03_security_python_install_part(self) -> None:
        # SECURITY-CLAIMS-AC03: the security skill's upgrade steps and its
        # portable copy have the same Python install rule.
        parts = {}
        for path, text in self.texts("security", "upgrades.md").items():
            with self.subTest(file=path):
                self.check_rule(text)
                self.assertIn("then `uv lock --no-build`", text)
            parts[path] = flat(section(read(Path(path)), "## Python install"))
        self.assertEqual(len(set(parts.values())), 1, "plugin and portable copies differ")
        for path, text in self.texts("security", "SKILL.md").items():
            # SECURITY-SKILL-SPLIT-AC02: the fix step's details are in `fix.md`.
            fix = Path(path).with_name("fix.md")
            if fix.is_file():
                text += " " + flat(read(fix))
            with self.subTest(file=path):
                self.assertRegex(text, r"\*\*Python install:\*\*[^*]*\"Python install\"")

    def test_SECURITY_CLAIMS_AC03_fix_skill_python_rule(self) -> None:
        # SECURITY-CLAIMS-AC03: the fix skill's upgrade fix uses the same rule,
        # in the plugin skill and its portable copy.
        for path, text in self.texts("fix", "SKILL.md").items():
            with self.subTest(file=path):
                self.check_rule(text)
                self.assertNotIn("Python and Go installs do not change", text)


def pins(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """Requirement lines (continuations joined, comments dropped) as (pin, hashes)."""
    joined = re.sub(r"\\\s*\n\s*", " ", text)
    rows = []
    for line in joined.splitlines():
        line = line.split("#", 1)[0] if line.lstrip().startswith("#") else line
        words = line.split()
        if not words:
            continue
        hashes = tuple(sorted(w.split("=", 1)[1] for w in words[1:] if w.startswith("--hash=")))
        rows.append((words[0], hashes))
    return rows


def heredoc(script: str) -> tuple[str, str]:
    """The file a quoted heredoc writes and its body, from a run script."""
    match = re.search(r"cat > (\S+) <<'(\w+)'\n(.*?)\n\2\n", script, re.S)
    if not match:
        return "", ""
    return match.group(1), match.group(3) + "\n"


def run_scripts(text: str) -> list[str]:
    """Every `run:` script of a workflow, dedented (`blocks` of test_scheduled_audit)."""
    return [textwrap.dedent(script) + "\n" for script in scheduled_run_scripts(text)]


class WorkflowInstall(unittest.TestCase):
    """SECURITY-CLAIMS-AC04: workflows init writes install specone with pinned build tools."""

    build = read(REPO / "review" / "build-requirements.txt")

    def install_script(self, name: str) -> str:
        scripts = [s for s in run_scripts(read(TEMPLATES / name)) if "pip install" in s]
        self.assertEqual(len(scripts), 1, scripts)
        return scripts[0]

    def test_SECURITY_CLAIMS_AC04_pins_from_build_requirements(self) -> None:
        # SECURITY-CLAIMS-AC04: a heredoc writes the pins and hashes of
        # review/build-requirements.txt; nothing is fetched to get them.
        want = pins(self.build)
        self.assertTrue(want)
        for name in WORKFLOWS:
            with self.subTest(template=name):
                script = self.install_script(name)
                path, body = heredoc(script)
                self.assertTrue(path, script)
                self.assertEqual(pins(body), want)
                self.assertNotRegex(script, r"\b(curl|wget)\b|https://raw\.")

    def test_SECURITY_CLAIMS_AC04_install_order_and_flags(self) -> None:
        # SECURITY-CLAIMS-AC04: hash-pinned backend first, then specone with
        # --no-build-isolation --no-deps from the v<version> tag.
        for name in WORKFLOWS:
            with self.subTest(template=name):
                script = self.install_script(name)
                path, _body = heredoc(script)
                first = f"pip install --require-hashes --no-deps -r {path}"
                second = f'pip install --no-build-isolation --no-deps "{GIT_URL}"'
                lines = [flat(ln) for ln in script.splitlines()]
                self.assertIn(first, lines)
                self.assertIn(second, lines)
                self.assertLess(lines.index(first), lines.index(second))
                self.assertEqual(sum("pip install" in ln for ln in lines), 2)

    def test_SECURITY_CLAIMS_AC04_setuptools_meets_build_system(self) -> None:
        # SECURITY-CLAIMS-AC04: the pinned setuptools meets build-system.requires.
        data = tomllib.loads(read(REPO / "plugin" / "cli" / "pyproject.toml"))
        floors = {}
        for req in data["build-system"]["requires"]:
            name, _sep, floor = req.partition(">=")
            floors[name.strip()] = tuple(int(p) for p in floor.split("."))
        pinned = {pin.split("==")[0]: pin.split("==")[1] for pin, _h in pins(self.build)}
        self.assertIn("setuptools", floors)
        version = tuple(int(p) for p in pinned["setuptools"].split("."))
        self.assertGreaterEqual(version, floors["setuptools"])

    def test_SECURITY_CLAIMS_AC04_no_expression_in_run(self) -> None:
        # SECURITY-CLAIMS-AC04: no ${{ }} expression in any run: script.
        for name in WORKFLOWS:
            for script in run_scripts(read(TEMPLATES / name)):
                with self.subTest(template=name, script=script[:40]):
                    self.assertNotIn("${{", script)


class KnownGaps(unittest.TestCase):
    """SECURITY-CLAIMS-AC05: docs/security.md lists every known gap."""

    doc = read(SECURITY_DOC)
    gaps = section(doc, "## Known gaps")

    def test_SECURITY_CLAIMS_AC05_each_gap_named(self) -> None:
        # SECURITY-CLAIMS-AC05: one line each for the listed gaps.
        text = flat(self.gaps)
        for pattern in (
            r"Codex reviewer roles are read-only by instruction only",
            r"approver's name is self-asserted \(`--by` or (the )?git name\)",
            r"`approve --pr` with branch protection",
            r"no hook rely on instructions",
            r"[Pp]ackage installs wait for the owner's yes by instruction only",
            r"guard is best effort on command text",
            r"[Tt]est commands in the spec and (the )?config run as trusted code",
            r"prompt suggestion for owner commands still needs the owner to accept it",
        ):
            with self.subTest(pattern=pattern):
                self.assertRegex(text, pattern)

    def test_SECURITY_CLAIMS_AC05_release_attestation(self) -> None:
        # SECURITY-CLAIMS-AC05: what the attestation covers, how to check a
        # dist-v<version> tag, and that admins can bypass the tag ruleset.
        text = flat(self.doc)
        self.assertRegex(text, r"attestation covers (only )?the release tarball")
        self.assertIn("`dist-v<version>`", text)
        self.assertIn("gh attestation verify", text)
        self.assertIn("git archive", text)
        self.assertRegex(text, r"[Rr]epository admins can bypass the tag ruleset")

    def test_SECURITY_CLAIMS_AC05_sandbox_snippet_covers_built_in_list(self) -> None:
        # SECURITY-CLAIMS-AC05: a valid JSON sandbox.filesystem.denyRead snippet
        # whose entries cover every built-in pattern.
        blocks = re.findall(r"```json\n(.*?)\n```", self.gaps, re.S)
        snippets = [b for b in blocks if "denyRead" in b]
        self.assertEqual(len(snippets), 1, blocks)
        data = json.loads(snippets[0])
        entries = data["sandbox"]["filesystem"]["denyRead"]
        for pattern in secrets.DENYLIST:
            with self.subTest(pattern=pattern):
                self.assertIn("./**/" + pattern.rstrip("/"), entries)


class SkillScanners(unittest.TestCase):
    """SECURITY-CLAIMS-AC06: a note for skill scanners, and a draft rescan request."""

    def test_SECURITY_CLAIMS_AC06_scanner_note(self) -> None:
        # SECURITY-CLAIMS-AC06: the "reads SSH private keys" finding, the graded
        # version, `accept`, `help` twice, Node and Python installs.
        text = flat(section(read(SECURITY_DOC), "## Skill scanners"))
        for pattern in (
            r"reads SSH private keys",
            r"Never open secret files",
            r"forbids reading them",
            r"enforced by the guard in Claude Code",
            r"graded v0\.31\.0",
            r"`accept` was removed in v0\.32\.0",
            r"`help` appears twice",
            r"Node installs skip install scripts since v0\.32\.0",
            r"Python installs",
            r"#known-gaps|wheels",
        ):
            with self.subTest(pattern=pattern):
                self.assertRegex(text, pattern)

    def test_SECURITY_CLAIMS_AC06_draft_rescan_request(self) -> None:
        # SECURITY-CLAIMS-AC06: a rescan request text marked "DRAFT, not sent".
        self.assertTrue(RESCAN.is_file(), f"missing {RESCAN.name}")
        text = read(RESCAN)
        self.assertIn("DRAFT, not sent", text)
        self.assertIn("v0.31.0", text)

    def test_SECURITY_CLAIMS_AC06_secret_list_unchanged(self) -> None:
        # SECURITY-CLAIMS-AC06: the shared block still names the key files, and
        # every skill and agent with the rule still names them.
        spec = read(REPO / "specs" / "features" / "plugin-base" / "spec.md")
        block = spec.split("```text shared:secret-files", 1)[1].split("```", 1)[0]
        for name in ("`id_rsa*`", "`id_ed25519*`", "`.ssh/`"):
            with self.subTest(name=name):
                self.assertIn(name, block)
        paths = [*SKILLS.glob("*/SKILL.md"), *(REPO / "plugin" / "agents").glob("*.md")]
        found = 0
        for path in sorted(paths):
            text = flat(read(path))
            if "Never open secret files" in text or "Never read secret files" in text:
                found += 1
                for name in ("`id_rsa*`", "`id_ed25519*`", "files under `.ssh/`"):
                    with self.subTest(file=path.name, name=name):
                        self.assertIn(name, text)
        self.assertGreater(found, 10)


if __name__ == "__main__":
    unittest.main()
