"""Tests for action packaging, inputs and outputs (spec: ACTION-IO).

Every test names the AC it covers. Outside effects go through fakes only:
`FakeGitHub` for GitHub, `FakeGit` for git, `StubLlm` for the LLM and a
`FakeSpeconeRunner` for the specone CLI (`tests/support`). As a second guard,
pipeline and CLI tests replace `urllib.request.urlopen` and `subprocess`
with mocks that fail on use, so no test touches the network or runs a tool.

Contract these tests fix beyond `review/ARCHITECTURE.md`:

- `inputs.config_specs_dir(root) -> str | None` reads `specs_dir` from
  `<root>/.specone/config.toml` (None when the file or key is missing).
- An absent or empty `SPECONE_REVIEW_<NAME>` variable means "use the default".
- `gate.counted(findings, *, statuses, reproduce) -> list[Finding]`, where
  `statuses` maps fingerprint to store status (missing means open), and
  `gate.exit_code(counted, fail_on) -> int`.
- `run.run(inputs, event, env, *, git, specone, github, llm, workdir) -> int`
  writes outputs and the job summary through the files named in `env`.
- `GitHubError(status, message, *, rate_limited)`.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import os
import re
import tempfile
import tomllib
import unittest
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from unittest import mock

import specone_review
from specone_review import cli, gate, inputs, run
from specone_review.errors import InputError, ReviewError
from specone_review.event import Event, load_event
from specone_review.findings import Finding, Location, Severity
from specone_review.gitcmd import Git
from specone_review.github import GitHubError, HttpGitHub
from specone_review.github_fake import FakeGitHub
from specone_review.inputs import Inputs, parse_inputs
from specone_review.llm import AnthropicClient, OpenAICompatibleClient, RetryingClient
from specone_review.outputs import append_summary, write_outputs
from specone_review.specone_cli import SpeconeCli
from tests.support.ac import ac_id, under
from tests.support.fake_git import FakeGit
from tests.support.fake_specone import FakeSpeconeRunner, greet_payloads
from tests.support.fork_case import seed_compare
from tests.support.stub_llm import StubLlm
from tests.support.workflow_text import PINNED_RE, USES_RE, run_blocks, top_section

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent  # the repo root: CI is shared (D0038)

INPUT_NAMES = (
    "api-key",
    "llm-provider",
    "llm-base-url",
    "llm-model",
    "github-token",
    "mode",
    "specs-path",
    "min-severity",
    "max-comments",
    "reproduce",
    "fail-on",
    "sarif",
    "correctness",
    "state-ref",
    "budget-usd",
    "max-input-tokens",
    "max-files",
    "max-diff-lines",
)
OUTPUT_NAMES = (
    "findings-count",
    "blockers-count",
    "acs-touched",
    "acs-untested",
    "cost-usd",
    "reused",
    "sarif-file",
    "review-url",
)
NO_SPECS_TEXT = "no specone specs found"
NO_KEY_NOTE = "LLM checks skipped: no API key"
READ_ONLY_NOTE = (
    "token cannot write to this pull request; use the two-job example for fork pull requests"
)

BASE_SHA = "a" * 40
HEAD_SHA = "b" * 40
SPEC_MD = f"""---
id: GREET
title: Greeting
status: draft
owner: someone
code: [src/greet.py]
tests: [tests/test_greet.py]
depends_on: []
last_reviewed: 2026-12-01
---

# Greeting

## Acceptance criteria

### {ac_id("GREET", 1)}: Greets by name

- **Given** a name
- **When** greet is called
- **Then** it returns "Hello, <name>"
""".encode()


# --- helpers -------------------------------------------------------------


def env_var(name: str) -> str:
    """Returns the environment variable that carries action input `name`."""
    return "SPECONE_REVIEW_" + name.upper().replace("-", "_")


def input_env(**values: str) -> dict[str, str]:
    """Returns an input environment as a workflow that sets only some inputs.

    `api-key`, `llm-model` and the job token are always set; keyword names
    use `_` for `-`.
    """
    env = {
        env_var("api-key"): "sk-test",
        env_var("llm-model"): "model-x",
        env_var("github-token"): "job-token",
    }
    env.update({env_var(key.replace("_", "-")): value for key, value in values.items()})
    return env


def action_text() -> str:
    return (ROOT / "action.yml").read_text(encoding="utf-8")


def section_entries(body: str) -> dict[str, str]:
    """Splits a section body into its two-space-indented entries."""
    entries: dict[str, str] = {}
    current = None
    for line in body.splitlines():
        head = re.match(r"^  ([\w-]+):\s*$", line)
        if head:
            current = head.group(1)
            entries[current] = ""
        elif current is not None:
            entries[current] += line + "\n"
    return entries


def read_outputs(path: Path) -> dict[str, str]:
    """Parses a `GITHUB_OUTPUT` file (`k=v` and `k<<DELIM` forms)."""
    values: dict[str, str] = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if "<<" in line and ("=" not in line or line.index("<<") < line.index("=")):
            name, delim = line.split("<<", 1)
            body: list[str] = []
            while lines[index] != delim:
                body.append(lines[index])
                index += 1
            index += 1
            values[name] = "\n".join(body)
        elif "=" in line:
            name, value = line.split("=", 1)
            values[name] = value
    return values


def make_finding(
    severity: Severity,
    *,
    origin: Literal["deterministic", "llm"] = "deterministic",
    passes: int = 1,
    fingerprint: str = "f" * 64,
    ac_id: str = ac_id("GREET", 1),
) -> Finding:
    location = Location(path="src/greet.py", start_line=2, end_line=2, code="return x")
    return Finding(
        lens="ac-tested" if origin == "deterministic" else "ac-implemented",
        rule="no-test",
        severity=severity,
        summary=f"{ac_id} has a finding.",
        evidence="specone trace: no test",
        origin=origin,
        ac_id=ac_id,
        location=location,
        spec_path="specs/features/greet/spec.md",
        ac_hash="0" * 64,
        passes=passes,
        fingerprint=fingerprint,
    )


def fail_on_use(name: str) -> mock.Mock:
    return mock.Mock(side_effect=AssertionError(f"{name} must not be called"))


@contextlib.contextmanager
def no_network_no_subprocess() -> Iterator[dict[str, mock.Mock]]:
    """Fails the test on any HTTPS call or started program."""
    guards = {
        "urlopen": fail_on_use("urllib.request.urlopen"),
        "run": fail_on_use("subprocess.run"),
        "Popen": fail_on_use("subprocess.Popen"),
    }
    with (
        mock.patch("urllib.request.urlopen", guards["urlopen"]),
        mock.patch("subprocess.run", guards["run"]),
        mock.patch("subprocess.Popen", guards["Popen"]),
    ):
        yield guards


def pull_request_payload(*, fork: bool) -> dict[str, Any]:
    head_repo = "someone/repo" if fork else "owner/repo"
    return {
        "number": 7,
        "pull_request": {
            "number": 7,
            "base": {"sha": BASE_SHA, "repo": {"full_name": "owner/repo"}},
            "head": {"sha": HEAD_SHA, "repo": {"full_name": head_repo}},
        },
        "repository": {"full_name": "owner/repo"},
    }


class ForbiddenGitHub(FakeGitHub):
    """A `FakeGitHub` whose every write returns 403 that is not a rate limit."""

    def _deny(self) -> GitHubError:
        return GitHubError(403, "Resource not accessible by integration", rate_limited=False)

    def create_review(
        self, number: int, commit_id: str, body: str, comments: Sequence[dict[str, Any]]
    ) -> dict[str, Any]:
        raise self._deny()

    def update_review_body(self, number: int, review_id: int, body: str) -> None:
        raise self._deny()

    def reply(self, number: int, comment_id: int, body: str) -> None:
        raise self._deny()

    def resolve_thread(self, thread_id: str) -> None:
        raise self._deny()

    def upload_sarif(self, commit_sha: str, ref: str, gz_b64: str) -> None:
        raise self._deny()

    def create_commit(self, parent: str | None, path: str, content: bytes, message: str) -> str:
        raise self._deny()

    def set_ref(self, ref: str, sha: str, create: bool) -> bool:
        raise self._deny()


class RateLimitedGitHub(ForbiddenGitHub):
    """A `FakeGitHub` whose every write returns a rate-limit 403."""

    def _deny(self) -> GitHubError:
        return GitHubError(403, "API rate limit exceeded", rate_limited=True)


class ForbiddenReadGitHub(FakeGitHub):
    """A `FakeGitHub` whose token may not even read pull request data."""

    def bot_account(self) -> tuple[int, str]:
        raise GitHubError(403, "Resource not accessible by integration", rate_limited=False)


@dataclass
class RunResult:
    code: int
    outputs: dict[str, str]
    summary: str
    log: str
    github: FakeGitHub
    llm: StubLlm


class PipelineCase(unittest.TestCase):
    """Runs `run.run` on the GREET fixture with every outside effect faked."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def commits(self, *, with_spec: bool = True) -> dict[str, dict[str, bytes]]:
        base: dict[str, bytes] = {
            "src/greet.py": b'def greet(n):\n    return "Hello, " + n\n',
            "tests/test_greet.py": f"def test_{under('GREET', 1)}():\n    pass\n".encode(),
            "README.md": b"# demo\n",
        }
        if with_spec:
            base["specs/features/greet/spec.md"] = SPEC_MD
            base[".specone/config.toml"] = b'specs_dir = "specs/features"\n'
        head = dict(base)
        head["src/greet.py"] = b'def greet(n):\n    return "Hello, " + n + "!"\n'
        return {BASE_SHA: base, HEAD_SHA: head}

    def event(self, *, is_fork: bool = False) -> Event:
        return Event(
            name="pull_request",
            repo="owner/repo",
            pr_number=7,
            base_sha=BASE_SHA,
            head_sha=HEAD_SHA,
            head_repo="someone/repo" if is_fork else "owner/repo",
            is_fork=is_fork,
            workflow_run=None,
        )

    def run_action(
        self,
        env_inputs: Mapping[str, str],
        *,
        with_spec: bool = True,
        tested: bool = True,
        is_fork: bool = False,
        github: FakeGitHub | None = None,
    ) -> RunResult:
        output_file = self.tmp / "github_output"
        summary_file = self.tmp / "step_summary"
        output_file.write_text("")
        summary_file.write_text("")
        env = {
            **env_inputs,
            "GITHUB_OUTPUT": str(output_file),
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "RUNNER_TEMP": str(self.tmp),  # analyze runs write their artifact here (FORK-SECURITY)
        }
        parsed = parse_inputs(env, "specs/features")
        gh = github if github is not None else FakeGitHub()
        llm = StubLlm()
        workdir = self.tmp / "work"
        workdir.mkdir(exist_ok=True)
        specone = SpeconeCli(["specone"], runner=FakeSpeconeRunner(greet_payloads(tested=tested)))
        git = FakeGit(self.commits(with_spec=with_spec), merge_base=BASE_SHA)
        if parsed.mode == "analyze":
            # Analyze runs read their diff from GitHub compare (FORK-PUBLISH-AC02).
            seed_compare(gh, git, BASE_SHA, HEAD_SHA)
        log = io.StringIO()
        with (
            no_network_no_subprocess(),
            contextlib.redirect_stdout(log),
            contextlib.redirect_stderr(log),
        ):
            code = run.run(
                parsed,
                self.event(is_fork=is_fork),
                env,
                git=git,
                specone=specone,
                github=gh,
                llm=None,  # R1 pipeline: no LLM step; the stub records that none is made
                workdir=workdir,
            )
        return RunResult(
            code=code,
            outputs=read_outputs(output_file),
            summary=summary_file.read_text(encoding="utf-8"),
            log=log.getvalue(),
            github=gh,
            llm=llm,
        )


# --- ACTION-IO-AC01: one composite action that runs anywhere -------------


class ActionPackagingTest(unittest.TestCase):
    def test_ACTION_IO_AC01_third_party_actions_pinned_to_full_sha(self) -> None:
        refs = USES_RE.findall(action_text())
        self.assertTrue(refs, "action.yml uses no action")
        for ref in refs:
            with self.subTest(ref=ref):
                self.assertRegex(ref, PINNED_RE)

    def test_ACTION_IO_AC01_package_version_matches_release(self) -> None:
        with (ROOT / "pyproject.toml").open("rb") as handle:
            project = tomllib.load(handle)["project"]
        self.assertEqual(specone_review.__version__, project["version"])

    def test_ACTION_IO_AC01_is_a_composite_action(self) -> None:
        self.assertRegex(action_text(), r"(?m)^\s+using:\s*['\"]?composite['\"]?\s*$")

    def test_ACTION_IO_AC01_sets_up_python(self) -> None:
        refs = USES_RE.findall(action_text())
        self.assertTrue(any(ref.startswith("actions/setup-python@") for ref in refs))

    def test_ACTION_IO_AC01_installs_specone_review_from_action_checkout(self) -> None:
        scripts = "\n".join(run_blocks(action_text()))
        self.assertRegex(scripts, r"pip install[^\n]*\$\{?GITHUB_ACTION_PATH\b")

    def test_ACTION_IO_AC01_installs_pinned_specone_version(self) -> None:
        # specone lives in the same repo (D0038): the action installs it from
        # its own checkout, so the release tag pins both at one commit.
        script = "\n".join(run_blocks(action_text()))
        installs = [
            line
            for line in script.splitlines()
            if "pip install" in line and "GITHUB_ACTION_PATH/.." in line
        ]
        self.assertEqual(
            installs,
            [
                "python -m pip install --quiet --disable-pip-version-check"
                ' --no-build-isolation --no-deps "$GITHUB_ACTION_PATH/../plugin/cli"'
            ],
        )
        self.assertNotIn("SPECONE_SOURCE", action_text())

    def test_ACTION_IO_AC01_build_tool_is_pinned_by_hash(self) -> None:
        # ACTION-IO-AC01, D0013 (pin everything): the build backend is installed
        # from a hash-pinned file before any build, and both packages build
        # without isolation, so pip never fetches an unpinned setuptools while
        # the API key and token are in reach.
        script = "\n".join(run_blocks(action_text()))
        lines = [ln.strip() for ln in script.splitlines() if "pip install" in ln]
        self.assertEqual(
            lines[0],
            "python -m pip install --quiet --disable-pip-version-check --require-hashes"
            ' --no-deps -r "$GITHUB_ACTION_PATH/build-requirements.txt"',
        )
        for line in lines[1:]:
            with self.subTest(line=line):
                self.assertIn("--no-build-isolation --no-deps", line)
        pins = (ROOT / "build-requirements.txt").read_text(encoding="utf-8")
        requirement = [ln for ln in pins.splitlines() if ln and not ln.startswith("#")]
        self.assertRegex(requirement[0], r"^setuptools==\d+\.\d+\.\d+ \\$")
        self.assertRegex(requirement[1].strip(), r"^--hash=sha256:[0-9a-f]{64}$")
        with (ROOT / "pyproject.toml").open("rb") as handle:
            needed = tomllib.load(handle)["build-system"]["requires"]
        version = requirement[0].split("==")[1].split()[0]
        self.assertGreaterEqual(int(version.split(".")[0]), int(needed[0].split(">=")[1]))

    def test_ACTION_IO_AC01_specone_install_path_is_this_repos_cli(self) -> None:
        # `$GITHUB_ACTION_PATH` is review/, so `../plugin/cli` is the CLI
        # package of the same checkout.
        cli = (ROOT / ".." / "plugin" / "cli" / "pyproject.toml").resolve()
        with cli.open("rb") as handle:
            self.assertIn("scripts", tomllib.load(handle)["project"])

    def test_ACTION_IO_AC01_never_installs_specone_from_pypi(self) -> None:
        # The unowned PyPI name is a dependency-confusion risk.
        script = "\n".join(run_blocks(action_text()))
        self.assertNotRegex(script, r"(?m)specone==|install[^\n]*[\"\s]specone[\"\s]*$")

    def test_ACTION_IO_AC01_runs_specone_review_once(self) -> None:
        commands = [
            line
            for block in run_blocks(action_text())
            for line in block.splitlines()
            if re.match(r"^(exec\s+)?specone-review(\s|$)", line.strip())
        ]
        self.assertEqual(len(commands), 1, commands)

    def test_ACTION_IO_AC01_every_run_step_uses_bash_on_all_runners(self) -> None:
        text = action_text()
        runs = len(re.findall(r"(?m)^\s*(?:-\s*)?run:", text))
        bash = len(re.findall(r"(?m)^\s*(?:-\s*)?shell:\s*bash\s*$", text))
        self.assertGreater(runs, 0)
        self.assertEqual(runs, bash, "every composite run step needs `shell: bash`")

    def test_ACTION_IO_AC01_console_script_is_specone_review_cli_main(self) -> None:
        with (ROOT / "pyproject.toml").open("rb") as handle:
            project = tomllib.load(handle)["project"]
        self.assertEqual(
            project.get("scripts", {}).get("specone-review"), "specone_review.cli:main"
        )

    def test_ACTION_IO_AC01_ci_smoke_job_runs_action_on_linux_and_macos(self) -> None:
        # D0041: Windows CI is waived for v0.1.0, so the smoke matrix is
        # Linux and macOS only.
        text = (REPO / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^\s*-?\s*uses:\s*\./review/?\s*$")
        for runner in ("ubuntu", "macos"):
            with self.subTest(runner=runner):
                self.assertIn(f"{runner}-", text)


# --- ACTION-IO-AC02: inputs and defaults ---------------------------------


class ActionInputsDeclaredTest(unittest.TestCase):
    def test_ACTION_IO_AC02_action_declares_every_input(self) -> None:
        declared = section_entries(top_section(action_text(), "inputs"))
        self.assertEqual(sorted(declared), sorted(INPUT_NAMES))

    def test_ACTION_IO_AC02_each_input_reaches_tool_as_env_var(self) -> None:
        text = action_text()
        for name in INPUT_NAMES:
            with self.subTest(name=name):
                pattern = rf"{env_var(name)}:\s*\$\{{\{{\s*inputs\.{re.escape(name)}\s*\}}\}}"
                self.assertRegex(text, pattern)

    def test_ACTION_IO_AC02_no_expression_inside_run_scripts(self) -> None:
        for block in run_blocks(action_text()):
            with self.subTest(block=block):
                self.assertNotIn("${{", block)

    def test_ACTION_IO_AC02_github_token_defaults_to_job_token(self) -> None:
        entry = section_entries(top_section(action_text(), "inputs")).get("github-token", "")
        self.assertRegex(entry, r"default:\s*['\"]?\$\{\{\s*github\.token\s*\}\}")

    def test_ACTION_IO_AC02_llm_model_has_no_default(self) -> None:
        declared = section_entries(top_section(action_text(), "inputs"))
        self.assertIn("llm-model", declared)
        match = re.search(r"default:\s*(.*)", declared["llm-model"])
        if match:
            self.assertIn(match.group(1).strip(), ("", "''", '""'))


class ParseInputsDefaultsTest(unittest.TestCase):
    def test_ACTION_IO_AC02_defaults_when_only_api_key_and_model_set(self) -> None:
        got = parse_inputs(input_env(), None)
        self.assertIsInstance(got, Inputs)
        self.assertEqual(got.api_key, "sk-test")
        self.assertEqual(got.llm_model, "model-x")
        self.assertEqual(got.llm_provider, "anthropic")
        self.assertEqual(got.llm_base_url, "https://api.anthropic.com")
        self.assertEqual(got.github_token, "job-token")
        self.assertEqual(got.mode, "both")
        self.assertEqual(got.specs_path, "specs/features")
        self.assertEqual(got.min_severity, Severity.MAJOR)
        self.assertEqual(got.max_comments, 10)
        self.assertEqual(got.reproduce, 2)
        self.assertEqual(got.fail_on, Severity.BLOCKER)
        self.assertIs(got.sarif, True)
        self.assertIs(got.correctness, False)
        self.assertEqual(got.state_ref, "refs/specone-review/state")
        self.assertEqual(got.budget_usd, Decimal("1.00"))
        self.assertEqual(got.max_input_tokens, 200000)
        self.assertEqual(got.max_files, 300)
        self.assertEqual(got.max_diff_lines, 5000)

    def test_ACTION_IO_AC02_empty_values_mean_default(self) -> None:
        # The action passes every input, so an unset input arrives as "".
        empty = {env_var(name): "" for name in INPUT_NAMES}
        got = parse_inputs({**empty, **input_env()}, None)
        self.assertEqual(got, parse_inputs(input_env(), None))

    def test_ACTION_IO_AC02_specs_path_from_specone_config(self) -> None:
        got = parse_inputs(input_env(), "docs/specs")
        self.assertEqual(got.specs_path, "docs/specs")

    def test_ACTION_IO_AC02_explicit_specs_path_wins_over_config(self) -> None:
        got = parse_inputs(input_env(specs_path="other/specs"), "docs/specs")
        self.assertEqual(got.specs_path, "other/specs")

    def test_ACTION_IO_AC02_config_specs_dir_read_from_config_toml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(inputs.config_specs_dir(root))
            (root / ".specone").mkdir()
            (root / ".specone" / "config.toml").write_text('autonomy = "balanced"\n')
            self.assertIsNone(inputs.config_specs_dir(root))
            (root / ".specone" / "config.toml").write_text('specs_dir = "docs/specs"\n')
            self.assertEqual(inputs.config_specs_dir(root), "docs/specs")

    def test_ACTION_IO_AC02_openai_provider_base_url_default(self) -> None:
        got = parse_inputs(input_env(llm_provider="openai"), None)
        self.assertEqual(got.llm_provider, "openai")
        self.assertEqual(got.llm_base_url, "https://api.openai.com/v1")

    def test_ACTION_IO_AC02_explicit_base_url_kept(self) -> None:
        url = "https://llm.example.com/v1"
        got = parse_inputs(input_env(llm_provider="openai", llm_base_url=url), None)
        self.assertEqual(got.llm_base_url, url)

    def test_ACTION_IO_AC02_missing_llm_model_invalid_in_both_and_publish(self) -> None:
        for mode in ("both", "publish"):
            env = input_env(mode=mode)
            del env[env_var("llm-model")]
            with self.subTest(mode=mode), self.assertRaises(InputError) as caught:
                parse_inputs(env, None)
            self.assertIn("llm-model", str(caught.exception))

    def test_ACTION_IO_AC07_missing_llm_model_allowed_without_api_key_in_both(self) -> None:
        env = input_env(api_key="")
        del env[env_var("llm-model")]
        got = parse_inputs(env, None)
        self.assertIsNone(got.llm_model)
        self.assertEqual(got.mode, "both")
        publish = input_env(api_key="", mode="publish")
        del publish[env_var("llm-model")]
        with self.assertRaises(InputError):
            parse_inputs(publish, None)

    def test_ACTION_IO_AC02_missing_llm_model_allowed_in_analyze(self) -> None:
        env = input_env(mode="analyze")
        del env[env_var("llm-model")]
        self.assertIsNone(parse_inputs(env, None).llm_model)

    def test_ACTION_IO_AC02_repr_never_shows_api_key_or_token(self) -> None:
        env = input_env(api_key="sk-very-secret", github_token="ghs-very-secret")  # noqa: S106
        text = repr(parse_inputs(env, None))
        self.assertNotIn("sk-very-secret", text)
        self.assertNotIn("ghs-very-secret", text)
        self.assertIn("llm_provider='anthropic'", text)

    def test_ACTION_IO_AC02_fail_on_never_is_none(self) -> None:
        self.assertIsNone(parse_inputs(input_env(fail_on="never"), None).fail_on)


# --- ACTION-IO-AC03: invalid inputs stop early ---------------------------

INVALID_INPUTS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("max-comments", "-1", ()),
    ("mode", "deploy", ("both", "analyze", "publish")),
    ("llm-provider", "gemini", ("anthropic", "openai")),
    ("min-severity", "critical", ("blocker", "major", "minor", "nit")),
    ("fail-on", "always", ("blocker", "major", "minor", "nit", "never")),
    ("reproduce", "3", ("1", "2")),
    ("sarif", "maybe", ("true", "false")),
    ("correctness", "yes please", ("true", "false")),
    ("budget-usd", "lots", ()),
    ("max-input-tokens", "0", ()),
    ("max-files", "many", ()),
    ("max-diff-lines", "-5", ()),
)


class InvalidInputsTest(unittest.TestCase):
    def test_ACTION_IO_AC03_error_names_input_and_allowed_values(self) -> None:
        for name, value, allowed in INVALID_INPUTS:
            with self.subTest(name=name, value=value):
                with self.assertRaises(InputError) as caught:
                    parse_inputs(input_env(**{name.replace("-", "_"): value}), None)
                message = str(caught.exception)
                self.assertIn(name, message)
                for choice in allowed:
                    self.assertIn(choice, message)

    def test_ACTION_IO_AC03_state_ref_must_not_be_branch_tag_or_bad_name(self) -> None:
        # The store commit holds only store.json: on a branch it would delete
        # every file there.
        bad = (
            "refs/heads/main",
            "refs/tags/v1",
            "refs/pull/1/head",
            "refs/remotes/origin/main",
            "heads/main",
            "refs/",
            "refs/a..b",
            "refs/a b",
            "refs/x.lock",
            "refs/a@{1}",
            "refs/.hidden",
            "refs/a//b",
        )
        for value in bad:
            with self.subTest(value=value):
                with self.assertRaises(InputError) as caught:
                    parse_inputs(input_env(state_ref=value), None)
                message = str(caught.exception)
                self.assertIn("state-ref", message)
                self.assertIn("refs/specone-review/state", message)
                self.assertIn("refs/heads/", message)
        for value in ("refs/specone-review/state", "refs/review/store-2"):
            with self.subTest(value=value):
                self.assertEqual(parse_inputs(input_env(state_ref=value), None).state_ref, value)

    def test_ACTION_IO_AC03_bad_llm_base_url_and_relative_specs_path(self) -> None:
        for name, value in (("llm-base-url", "http://x"), ("specs-path", "../specs")):
            with self.subTest(name=name), self.assertRaises(InputError) as caught:
                parse_inputs(input_env(**{name.replace("-", "_"): value}), None)
            self.assertIn(name, str(caught.exception))

    def test_ACTION_IO_AC03_specs_path_rejects_windows_parent_separator(self) -> None:
        with self.assertRaises(InputError) as caught:
            parse_inputs(input_env(specs_path=r"..\outside"), None)
        self.assertIn("specs-path", str(caught.exception))

    def test_ACTION_IO_AC03_specs_path_rejects_windows_drive(self) -> None:
        with self.assertRaises(InputError) as caught:
            parse_inputs(input_env(specs_path="C:/outside"), None)
        self.assertIn("specs-path", str(caught.exception))

    def test_ACTION_IO_AC03_bad_specone_config_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".specone").mkdir()
            (Path(tmp) / ".specone" / "config.toml").write_text("specs_dir = [")
            with self.assertRaisesRegex(ReviewError, "config.toml"):
                inputs.config_specs_dir(Path(tmp))

    def test_ACTION_IO_AC03_input_error_exit_code_is_2(self) -> None:
        self.assertEqual(InputError("mode: bad").exit_code, 2)

    def test_ACTION_IO_AC03_cli_exits_2_before_any_call(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            event_path = Path(tmp) / "event.json"
            event_path.write_text(json.dumps(pull_request_payload(fork=False)))
            for name, value, _allowed in INVALID_INPUTS[:2]:
                env = {
                    **input_env(**{name.replace("-", "_"): value}),
                    "GITHUB_EVENT_NAME": "pull_request",
                    "GITHUB_EVENT_PATH": str(event_path),
                    "GITHUB_REPOSITORY": "owner/repo",
                    "GITHUB_OUTPUT": str(Path(tmp) / "out"),
                    "GITHUB_STEP_SUMMARY": str(Path(tmp) / "summary"),
                }
                stderr = io.StringIO()
                with (
                    self.subTest(name=name),
                    mock.patch.dict(os.environ, env, clear=True),
                    no_network_no_subprocess() as guards,
                    mock.patch.object(run, "run", fail_on_use("run.run")),
                    contextlib.redirect_stderr(stderr),
                ):
                    code = cli.main([])
                self.assertEqual(code, 2)
                self.assertIn(name, stderr.getvalue())
                for guard in guards.values():
                    guard.assert_not_called()


# --- ACTION-IO-AC04: outputs ---------------------------------------------


class OutputsWriterTest(unittest.TestCase):
    def test_ACTION_IO_AC04_write_outputs_appends_every_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out"
            path.write_text("earlier=1\n")
            values = {name: str(index) for index, name in enumerate(OUTPUT_NAMES)}
            values["review-url"] = "https://github.com/o/r/pull/7#pullrequestreview-1"
            values["sarif-file"] = ""
            write_outputs({"GITHUB_OUTPUT": str(path)}, values)
            got = read_outputs(path)
        self.assertEqual(got["earlier"], "1")
        for name, value in values.items():
            self.assertEqual(got[name], value)

    def test_ACTION_IO_AC04_multiline_value_kept_whole(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out"
            path.write_text("")
            write_outputs(
                {"GITHUB_OUTPUT": str(path)}, {"acs-untested": f"{ac_id('A', 1)}\nB-AC02"}
            )
            self.assertEqual(read_outputs(path)["acs-untested"], f"{ac_id('A', 1)}\nB-AC02")

    def test_ACTION_IO_AC04_append_summary_appends_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "summary"
            path.write_text("# before\n")
            append_summary({"GITHUB_STEP_SUMMARY": str(path)}, "## specone-review\n")
            text = path.read_text()
        self.assertTrue(text.startswith("# before\n"))
        self.assertIn("## specone-review", text)

    def test_ACTION_IO_AC04_action_declares_every_output_from_a_step(self) -> None:
        declared = section_entries(top_section(action_text(), "outputs"))
        self.assertEqual(sorted(declared), sorted(OUTPUT_NAMES))
        for name, body in declared.items():
            with self.subTest(name=name):
                pattern = rf"value:\s*\$\{{\{{\s*steps\.[\w-]+\.outputs\.{re.escape(name)}\s*\}}\}}"
                self.assertRegex(body, pattern)


class OutputsFromRunTest(PipelineCase):
    def assert_all_outputs(self, result: RunResult) -> None:
        for name in OUTPUT_NAMES:
            self.assertIn(name, result.outputs, f"output {name} not set")
        int(result.outputs["findings-count"])
        int(result.outputs["blockers-count"])
        Decimal(result.outputs["cost-usd"])
        self.assertIn(result.outputs["reused"], ("true", "false"))

    def test_ACTION_IO_AC04_reviewed_run_sets_every_output(self) -> None:
        result = self.run_action(input_env())
        self.assert_all_outputs(result)
        self.assertEqual(result.outputs["reused"], "false")

    def test_ACTION_IO_AC04_analyze_run_sets_every_output(self) -> None:
        result = self.run_action(input_env(mode="analyze"))
        self.assert_all_outputs(result)

    def test_ACTION_IO_AC04_sarif_file_empty_when_sarif_false(self) -> None:
        result = self.run_action(input_env(sarif="false"))
        self.assert_all_outputs(result)
        self.assertEqual(result.outputs["sarif-file"], "")

    def test_ACTION_IO_AC04_counts_reflect_findings(self) -> None:
        result = self.run_action(input_env(fail_on="never"), tested=False)
        self.assertGreaterEqual(int(result.outputs["findings-count"]), 1)
        self.assertEqual(result.outputs["blockers-count"], "0")
        self.assertIn(ac_id("GREET", 1), result.outputs["acs-untested"])


# --- ACTION-IO-AC05: fail-on gate ----------------------------------------


class GateTest(unittest.TestCase):
    def test_ACTION_IO_AC05_counts_open_deterministic_findings(self) -> None:
        found = make_finding(Severity.MINOR)
        self.assertEqual(gate.counted([found], statuses={}, reproduce=2), [found])

    def test_ACTION_IO_AC05_counts_llm_findings_that_passed_reproduction(self) -> None:
        confirmed = make_finding(Severity.MAJOR, origin="llm", passes=2, fingerprint="1" * 64)
        one_pass = make_finding(Severity.MAJOR, origin="llm", passes=1, fingerprint="2" * 64)
        both = [confirmed, one_pass]
        self.assertEqual(gate.counted(both, statuses={}, reproduce=2), [confirmed])
        self.assertEqual(gate.counted(both, statuses={}, reproduce=1), both)

    def test_ACTION_IO_AC05_ignores_findings_that_are_not_open(self) -> None:
        findings = [make_finding(Severity.BLOCKER, fingerprint=str(i) * 64) for i in range(5)]
        statuses: dict[str, Any] = {
            "0" * 64: "fixed",
            "1" * 64: "accepted",
            "2" * 64: "waived",
            "3" * 64: "open",
        }
        got = gate.counted(findings, statuses=statuses, reproduce=2)
        self.assertEqual([f.fingerprint for f in got], ["3" * 64, "4" * 64])

    def test_ACTION_IO_AC05_fails_at_or_above_fail_on(self) -> None:
        cases = (
            (Severity.BLOCKER, Severity.BLOCKER, 1),
            (Severity.MAJOR, Severity.BLOCKER, 0),
            (Severity.BLOCKER, Severity.MAJOR, 1),
            (Severity.MAJOR, Severity.MAJOR, 1),
            (Severity.MINOR, Severity.MAJOR, 0),
            (Severity.NIT, Severity.NIT, 1),
        )
        for severity, fail_on, expected in cases:
            with self.subTest(severity=severity, fail_on=fail_on):
                self.assertEqual(gate.exit_code([make_finding(severity)], fail_on), expected)

    def test_ACTION_IO_AC05_no_counted_findings_pass(self) -> None:
        self.assertEqual(gate.exit_code([], Severity.NIT), 0)

    def test_ACTION_IO_AC05_fail_on_never_passes_whatever_is_found(self) -> None:
        self.assertEqual(gate.exit_code([make_finding(Severity.BLOCKER)], None), 0)

    def test_ACTION_IO_AC05_carried_over_findings_use_same_gate(self) -> None:
        # A reused run (REVIEW-INCREMENTAL-AC04) passes its carried-over
        # findings, as recorded with their passes, through the same functions.
        carried = [
            make_finding(Severity.BLOCKER, origin="llm", passes=2, fingerprint="5" * 64),
            make_finding(Severity.BLOCKER, origin="llm", passes=1, fingerprint="6" * 64),
        ]
        counted = gate.counted(carried, statuses={}, reproduce=2)
        self.assertEqual([f.fingerprint for f in counted], ["5" * 64])
        self.assertEqual(gate.exit_code(counted, Severity.BLOCKER), 1)


class GateInRunTest(PipelineCase):
    def test_ACTION_IO_AC05_gate_fails_job_and_log_names_findings(self) -> None:
        # AC 01 of GREET is touched and untested: an ac-tested finding, severity major.
        result = self.run_action(input_env(fail_on="major"), tested=False)
        self.assertEqual(result.code, 1)
        self.assertIn(ac_id("GREET", 1), result.log)
        self.assertIn("ac-tested", result.log)

    def test_ACTION_IO_AC05_gate_ignores_min_severity_and_max_comments(self) -> None:
        env = input_env(fail_on="major", min_severity="blocker", max_comments="0")
        result = self.run_action(env, tested=False)
        self.assertEqual(result.code, 1)

    def test_ACTION_IO_AC05_finding_below_fail_on_passes(self) -> None:
        result = self.run_action(input_env(), tested=False)  # fail-on: blocker
        self.assertEqual(result.code, 0)

    def test_ACTION_IO_AC05_fail_on_never_passes_run(self) -> None:
        result = self.run_action(input_env(fail_on="never"), tested=False)
        self.assertEqual(result.code, 0)

    def test_ACTION_IO_AC05_results_written_before_gate_fails(self) -> None:
        result = self.run_action(input_env(fail_on="major"), tested=False)
        self.assertEqual(result.code, 1)
        self.assertTrue(result.github.writes, "nothing was written before the gate")
        # The finding sits on an unchanged spec, so it is in the summary only;
        # the SARIF upload still comes before the gate (REVIEW-PUBLISH-AC06).
        self.assertIn("upload_sarif", [name for name, _args in result.github.writes])
        self.assertIn(ac_id("GREET", 1), result.summary)
        self.assertIn("findings-count", result.outputs)

    def test_ACTION_IO_AC05_analyze_job_runs_gate(self) -> None:
        result = self.run_action(input_env(mode="analyze", fail_on="major"), tested=False)
        self.assertEqual(result.code, 1)
        self.assertEqual(result.github.writes, [])
        self.assertEqual(result.llm.calls, 0)


# --- ACTION-IO-AC06: repository without specs ----------------------------


class NoSpecsTest(PipelineCase):
    def test_ACTION_IO_AC06_no_specs_summary_no_llm_and_pass(self) -> None:
        result = self.run_action(input_env(), with_spec=False)
        self.assertEqual(result.code, 0)
        self.assertEqual(result.llm.calls, 0)
        self.assertEqual(result.github.writes, [])
        self.assertIn(NO_SPECS_TEXT, result.summary.lower())
        self.assertIn("specs/features", result.summary)
        self.assertIn("specone new", result.summary)

    def test_ACTION_IO_AC06_no_specs_still_sets_outputs(self) -> None:
        result = self.run_action(input_env(), with_spec=False)
        for name in OUTPUT_NAMES:
            self.assertIn(name, result.outputs)
        self.assertEqual(result.outputs["findings-count"], "0")


# --- ACTION-IO-AC07: no API key or no write access -----------------------


class EventTest(unittest.TestCase):
    def load(self, payload: dict[str, Any]) -> Event:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "event.json"
            path.write_text(json.dumps(payload))
            return load_event(
                {
                    "GITHUB_EVENT_NAME": "pull_request",
                    "GITHUB_EVENT_PATH": str(path),
                    "GITHUB_REPOSITORY": "owner/repo",
                    "GITHUB_SHA": HEAD_SHA,
                }
            )

    def test_ACTION_IO_AC07_pull_request_from_fork_detected(self) -> None:
        got = self.load(pull_request_payload(fork=True))
        self.assertTrue(got.is_fork)
        self.assertEqual(got.head_repo, "someone/repo")
        self.assertEqual(got.pr_number, 7)
        self.assertEqual((got.base_sha, got.head_sha), (BASE_SHA, HEAD_SHA))

    def test_ACTION_IO_AC07_same_repo_pull_request_not_fork(self) -> None:
        self.assertFalse(self.load(pull_request_payload(fork=False)).is_fork)

    def test_ACTION_IO_AC07_event_without_pull_request(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "event.json"
            path.write_text(json.dumps({"workflow_run": {"id": 5}}))
            env = {
                "GITHUB_EVENT_PATH": str(path),
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_SHA": HEAD_SHA,
            }
            push = load_event({**env, "GITHUB_EVENT_NAME": "push"})
            later = load_event({**env, "GITHUB_EVENT_NAME": "workflow_run"})
        self.assertEqual((push.pr_number, push.base_sha, push.head_sha), (None, None, HEAD_SHA))
        self.assertIsNone(push.workflow_run)
        self.assertFalse(push.is_fork)
        self.assertEqual(later.workflow_run, {"id": 5})

    def test_ACTION_IO_AC07_deleted_fork_is_a_fork(self) -> None:
        payload = pull_request_payload(fork=True)
        payload["pull_request"]["head"]["repo"] = None
        self.assertTrue(self.load(payload).is_fork)

    def test_ACTION_IO_AC07_unreadable_event_and_pull_request_target_refused(self) -> None:
        with self.assertRaisesRegex(ReviewError, "event payload"):
            load_event({"GITHUB_EVENT_NAME": "pull_request", "GITHUB_EVENT_PATH": "/nonexistent"})
        with self.assertRaisesRegex(ReviewError, "pull_request_target"):
            load_event({"GITHUB_EVENT_NAME": "pull_request_target"})


class DegradedRunTest(PipelineCase):
    def test_ACTION_IO_AC07_empty_api_key_skips_llm_with_note(self) -> None:
        result = self.run_action(input_env(api_key=""))
        self.assertEqual(result.code, 0)
        self.assertEqual(result.llm.calls, 0)
        self.assertIn(NO_KEY_NOTE, result.summary)

    def test_ACTION_IO_AC07_no_key_and_no_model_still_runs_the_checks(self) -> None:
        # A copied example with neither the secret nor the model variable set
        # (a Dependabot pull request gets no secrets) must not stop with an
        # invalid-input error: there is no LLM call, so no model is needed.
        env = input_env(api_key="")
        del env[env_var("llm-model")]
        result = self.run_action(env, tested=False)
        self.assertEqual(result.code, 0)
        self.assertEqual(result.llm.calls, 0)
        self.assertIn(NO_KEY_NOTE, result.summary)

    def test_ACTION_IO_AC07_empty_api_key_still_gates_its_findings(self) -> None:
        result = self.run_action(input_env(api_key="", fail_on="major"), tested=False)
        self.assertEqual(result.code, 1)
        self.assertIn(NO_KEY_NOTE, result.summary)

    def test_ACTION_IO_AC07_fork_pull_request_writes_summary_only(self) -> None:
        result = self.run_action(input_env(), is_fork=True)
        self.assertEqual(result.code, 0)
        self.assertEqual(result.github.writes, [])
        self.assertIn(READ_ONLY_NOTE, result.summary)

    def test_ACTION_IO_AC07_fork_run_with_forbidden_reads_is_summary_only(self) -> None:
        result = self.run_action(input_env(), is_fork=True, github=ForbiddenReadGitHub())
        self.assertEqual(result.code, 0)
        self.assertIn(READ_ONLY_NOTE, result.summary)

    def test_ACTION_IO_AC07_trusted_run_with_forbidden_reads_fails(self) -> None:
        with self.assertRaises(GitHubError):
            self.run_action(input_env(), github=ForbiddenReadGitHub())

    def test_ACTION_IO_AC07_forbidden_write_gives_summary_only(self) -> None:
        result = self.run_action(input_env(), github=ForbiddenGitHub())
        self.assertEqual(result.code, 0)
        self.assertIn(READ_ONLY_NOTE, result.summary)
        for name in OUTPUT_NAMES:
            self.assertIn(name, result.outputs)

    def test_ACTION_IO_AC07_forbidden_write_keeps_gate(self) -> None:
        env = input_env(fail_on="major")
        result = self.run_action(env, tested=False, github=ForbiddenGitHub())
        self.assertEqual(result.code, 1)
        self.assertIn(READ_ONLY_NOTE, result.summary)

    def test_ACTION_IO_AC07_rate_limited_403_is_not_read_only(self) -> None:
        # A rate-limit 403 is handled by PARTIAL-RUNS; it must not be taken
        # for a read-only token, whether the run stops or carries on.
        try:
            result = self.run_action(input_env(), github=RateLimitedGitHub())
        except GitHubError:
            return
        self.assertNotIn(READ_ONLY_NOTE, result.summary)


class CliTest(unittest.TestCase):
    """`cli.main` builds the real clients and maps errors to exit codes."""

    def main(self, side_effect: Any, *, event_name: str = "pull_request") -> tuple[int, str, Any]:
        with tempfile.TemporaryDirectory() as tmp:
            event_path = Path(tmp) / "event.json"
            event_path.write_text(json.dumps(pull_request_payload(fork=False)))
            env = {
                **input_env(),
                "GITHUB_EVENT_NAME": event_name,
                "GITHUB_EVENT_PATH": str(event_path),
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_WORKSPACE": tmp,
            }
            fake_run = mock.Mock(side_effect=side_effect)
            stderr = io.StringIO()
            with (
                mock.patch.dict(os.environ, env, clear=True),
                no_network_no_subprocess(),
                mock.patch.object(run, "run", fake_run),
                contextlib.redirect_stderr(stderr),
            ):
                code = cli.main([])
        return code, stderr.getvalue(), fake_run

    def test_ACTION_IO_AC01_cli_runs_one_review_with_real_clients(self) -> None:
        code, _err, fake_run = self.main([0])
        self.assertEqual(code, 0)
        fake_run.assert_called_once()
        args, kwargs = fake_run.call_args
        self.assertEqual(args[1].pr_number, 7)
        self.assertIsInstance(kwargs["github"], HttpGitHub)
        self.assertIsInstance(kwargs["git"], Git)
        self.assertIsInstance(kwargs["llm"], RetryingClient)

    def test_ACTION_IO_AC02_cli_builds_the_named_provider_client(self) -> None:
        both = parse_inputs(input_env(), "specs/features")
        anthropic = cli.build_llm(both)
        assert isinstance(anthropic, RetryingClient)
        self.assertIsInstance(anthropic._inner, AnthropicClient)
        openai = cli.build_llm(dataclasses.replace(both, llm_provider="openai"))
        assert isinstance(openai, RetryingClient)
        self.assertIsInstance(openai._inner, OpenAICompatibleClient)

    def test_ACTION_IO_AC07_cli_builds_no_llm_without_key_or_in_analyze(self) -> None:
        both = parse_inputs(input_env(), "specs/features")
        self.assertIsNone(cli.build_llm(dataclasses.replace(both, api_key="")))
        self.assertIsNone(cli.build_llm(dataclasses.replace(both, mode="analyze")))

    def test_ACTION_IO_AC07_github_error_is_named_exit_1(self) -> None:
        error = GitHubError(0, "GitHub GET /x: no response (timed out)", rate_limited=False)
        code, err, _run = self.main(error)
        self.assertEqual(code, 1)
        self.assertIn("specone-review: error: GitHub GET /x: no response", err)
        self.assertNotIn("Traceback", err)

    def test_ACTION_IO_AC07_refused_event_is_named_exit_1(self) -> None:
        code, err, fake_run = self.main([0], event_name="pull_request_target")
        self.assertEqual(code, 1)
        self.assertIn("refuses pull_request_target", err)
        fake_run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
