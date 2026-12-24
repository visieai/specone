"""Tests for keeping secrets out of model requests (spec: REVIEW-HARDEN, AC08).

Every test names the AC it covers. Outside effects go through fakes only:
`FakeGit`, `FakeSpeconeRunner`, `FakeGitHub` and `StubLlm`, which records
every request `run.run` sends with the production reviewer.
`no_network_no_subprocess` fails any HTTPS call or started program.

Secret-named files and secret values exist only as in-memory commit content
of the fake git; no real secret file is ever read.

Contract these tests fix beyond the design:

- `specone_review.secrets` is the Action's own copy of the CLI rules (the
  Action never imports the CLI, REVIEW-HARDEN-AC01): `DENYLIST` equals
  `specone.secrets.DENYLIST` and `mask_secret_values(text)` gives the same
  result as `specone.secrets.mask_secret_values`. The CLI module is loaded
  here from its file, for the comparison only.
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.util
import io
import re
import sys
import tempfile
import unittest
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Any

from specone_review import budget, run
from specone_review.diff import FileDiff, parse_diff
from specone_review.event import Event
from specone_review.gitcmd import Git
from specone_review.github_fake import FakeGitHub
from specone_review.inputs import parse_inputs
from specone_review.llm import LlmReply
from specone_review.specone_cli import SpeconeCli
from tests.support.fake_git import FakeGit
from tests.support.fake_specone import FakeSpeconeRunner
from tests.support.git_repo import GIT_EXE, make_repo
from tests.support.spec_project import BASE_SHA, HEAD_SHA, FixtureSpec, commits, payloads
from tests.support.stub_llm import StubLlm
from tests.test_action_io import input_env, no_network_no_subprocess

REVIEW_ROOT = Path(__file__).resolve().parents[1]
REPO = REVIEW_ROOT.parent
CLI_SECRETS = REPO / "plugin" / "cli" / "src" / "specone" / "secrets.py"

APP = FixtureSpec("APP", 1)

# Secret-named files of the pull request; their markers are no secret values,
# so only leaving the files out (not masking) keeps them out of a request.
ENV_PATH = ".env"
PEM_PATH = "config/prod.pem"
ENV_MARKER = "envfile-marker-7731"
PEM_MARKER = "pemfile-marker-4412"
ENV_TEXT = f"FEATURE_FLAG={ENV_MARKER}\nDB_PASSWORD=hunter2-very-secret\n"
PEM_TEXT = (
    f"# {PEM_MARKER}\n-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\n"
    "-----END PRIVATE KEY-----\n"
)

# Secret values in a code hunk and in the linked test file.
OPENAI_VALUE = "sk-abcdefghijklmnop"
AWS_VALUE = "AKIAIOSFODNN7EXAMPLE"
CODE_TEXT = f'API_KEY = "{OPENAI_VALUE}"\naws_id = {AWS_VALUE}\nv0 = 1\n'
TEST_TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
TEST_TEXT = f'SERVICE_TOKEN = "{TEST_TOKEN}"\n\n\ndef test_app():\n    assert SERVICE_TOKEN\n'

SAMPLES = (
    'API_KEY = "sk-abcdefghijklmnop"',
    f"aws_id = {AWS_VALUE}",
    f"token: {TEST_TOKEN}",
    "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----",
    "password=hunter2-very-secret and more",
    "client_secret: 'abcdefgh12345'",
    "sk-ant-api03-abcdefghijklmnopqrstuvwxyz",
    "xoxb-1234567890-abcdefghij",
    "AIza" + "A" * 35,
    "sk_live_" + "a1" * 10,
    "npm_" + "a" * 36,
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijklmnop",
    "github_pat_" + "a" * 30,
    "glpat-" + "b" * 22,
    "name = 'not-a-secret-value'",
    "KEY=short",
    "TOKEN=***",
    "plain text without any secret",
    "",
)


def _fixture() -> dict[str, dict[str, bytes]]:
    """Returns the base and head commits: the spec also owns `.env` and `config/*.pem`."""
    trees = commits([APP])
    base = dict(trees[BASE_SHA])
    spec_md = APP.spec_md().replace(
        f"code: [{APP.code_path}]".encode(),
        f"code: [{APP.code_path}, {ENV_PATH}, config/*.pem]".encode(),
    )
    base[APP.spec_path] = spec_md
    head = {
        **base,
        APP.code_path: CODE_TEXT.encode(),
        APP.test_path: TEST_TEXT.encode(),
        ENV_PATH: ENV_TEXT.encode(),
        PEM_PATH: PEM_TEXT.encode(),
    }
    return {BASE_SHA: base, HEAD_SHA: head}


def _load_cli_secrets() -> ModuleType:
    """Loads the CLI's `secrets.py` from its file (stdlib only), under a private name."""
    spec = importlib.util.spec_from_file_location("_specone_cli_secrets", CLI_SECRETS)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up while it loads
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(spec.name, None)
    return module


def _sent_text(requests: Sequence[Any]) -> str:
    """Returns every text field of every recorded request, joined."""
    return "\n".join(f"{r.system}\n{r.prefix}\n{r.user}" for r in requests)


class SecretRunCase(unittest.TestCase):
    """Runs `run.run` with the production reviewer on the secret fixture."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def sent(
        self, trees: dict[str, dict[str, bytes]] | None = None, git: FakeGit | None = None
    ) -> str:
        output_file = self.tmp / "out"
        summary_file = self.tmp / "summary"
        output_file.write_text("")
        summary_file.write_text("")
        env = {
            **input_env(reproduce="1", fail_on="never"),
            "GITHUB_OUTPUT": str(output_file),
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "RUNNER_TEMP": str(self.tmp),
        }
        workdir = self.tmp / "work"
        workdir.mkdir()
        event = Event(
            name="pull_request",
            repo="owner/repo",
            pr_number=7,
            base_sha=BASE_SHA,
            head_sha=HEAD_SHA,
            head_repo="owner/repo",
            is_fork=False,
            workflow_run=None,
        )
        price = budget.Price(Decimal(3), Decimal(15), Decimal("3.75"), Decimal("0.30"))
        reply = LlmReply("{}", input_tokens=10, output_tokens=1, cached_input_tokens=0)
        stub = StubLlm([reply] * 10)
        with (
            no_network_no_subprocess(),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            run.run(
                parse_inputs(env, "specs/features"),
                event,
                env,
                git=git or FakeGit(trees or _fixture(), merge_base=BASE_SHA),
                specone=SpeconeCli(["specone"], runner=FakeSpeconeRunner(payloads([APP]))),
                github=FakeGitHub(),
                llm=stub,
                workdir=workdir,
                prices={"model-x": price},
            )
        self.assertTrue(stub.requests, "no request was sent to the model")
        text = _sent_text(stub.requests)
        # The spec's code hunk is reviewed: the fixture does reach a request.
        self.assertIn(f'file "{APP.code_path}"', text)
        return text


class SecretFilesTest(SecretRunCase):
    def test_REVIEW_HARDEN_AC08_env_file_never_in_a_request(self) -> None:
        text = self.sent()
        self.assertFalse(ENV_MARKER in text, ".env content reached a request")
        self.assertFalse("hunter2-very-secret" in text, "env value reached a request")
        self.assertFalse(f'file "{ENV_PATH}"' in text, ".env hunk reached a request")
        self.assertFalse(f'File "{ENV_PATH}"' in text, "env file sent as a file")

    def test_REVIEW_HARDEN_AC08_pem_file_never_in_a_request(self) -> None:
        text = self.sent()
        self.assertFalse(PEM_MARKER in text, "config/prod.pem content reached a request")
        self.assertFalse("MIIEvQIBADANBgkqhkiG9w0BAQEFAASC" in text, "key body sent")
        self.assertFalse(PEM_PATH in text, "config/prod.pem path reached a request")


# REVIEW-HARDEN-AC08 (amended with SECRET-LIST-AC07): path and folder patterns,
# and the adding `[secrets] files` entries of the base and the head config.
LISTED = {
    ".kube/config": "kube-marker-5501",
    "k8s/secrets/db.yaml": "folder-marker-5502",
    "certs/a.crt": "base-entry-marker-5503",
    "app.secret.txt": "head-entry-marker-5504",
    "pip.conf": "allowed-by-head-marker-5505",
}
KEPT = {"config.json": "plain-config-marker-5506", ".env.example": "example-env-marker-5507"}


def _listed_fixture() -> dict[str, dict[str, bytes]]:
    """Base config adds `certs/`; the head drops it, adds `*.secret.txt` and `!pip.conf`."""
    trees = commits([APP])
    base = dict(trees[BASE_SHA])
    files = [*LISTED, *KEPT]
    base[APP.spec_path] = APP.spec_md().replace(
        f"code: [{APP.code_path}]".encode(),
        f"code: [{', '.join([APP.code_path, *files])}]".encode(),
    )
    base[".specone/config.toml"] += b'\n[secrets]\nfiles = ["certs/"]\n'
    head = {**base, **{k: v for k, v in trees[HEAD_SHA].items() if k != ".specone/config.toml"}}
    head[APP.spec_path] = base[APP.spec_path]
    head[".specone/config.toml"] = (
        b'specs_dir = "specs/features"\n\n[secrets]\nfiles = ["*.secret.txt", "!pip.conf"]\n'
    )
    for path, marker in {**LISTED, **KEPT}.items():
        head[path] = f"value = {marker}\n".encode()
    return {BASE_SHA: base, HEAD_SHA: head}


class ListedFilesTest(SecretRunCase):
    def test_REVIEW_HARDEN_AC08_path_folder_and_config_entries_left_out(self) -> None:
        text = self.sent(_listed_fixture())
        for path, marker in LISTED.items():
            with self.subTest(path=path):
                self.assertFalse(marker in text, f"{path} content reached a request")
                self.assertFalse(f'file "{path}"' in text, f"{path} hunk reached a request")
        for path, marker in KEPT.items():
            with self.subTest(path=path):
                self.assertIn(marker, text, f"{path} should be reviewed")

    def test_REVIEW_HARDEN_AC08_rules_match_the_clis_on_paths(self) -> None:
        from specone_review import secrets

        cli = _load_cli_secrets()
        samples = (
            ".kube/config", "deploy/.KUBE/Config", "a/.ssh/known_hosts", "k8s/secrets/db.yaml",
            ".git-credentials", "infra/prod.tfvars", ".aws/config",
            "src/secrets.py", "config.json", "docker/config.json", ".docker/config.json",
            ".env.example", ".env.examples", "app/.env.sample", "prod.auto.tfvars",
            "my-secrets/x.txt", "secrets", "terraform.tfstate.backup", "release.keystore",
        )  # fmt: skip
        for path in samples:
            with self.subTest(path=path):
                self.assertEqual(secrets.is_secret(path), cli.is_secret(path))

    def test_REVIEW_HARDEN_AC08_entries_match_the_clis(self) -> None:
        # End review F1: the `[secrets] files` entry forms (anchored, folder,
        # `**`, name glob) decide the same in the Action and the CLI.
        from specone_review import secrets

        cli = _load_cli_secrets()
        entries = ["/top.txt", "conf/app.ini", "cache/", "deep/**/key.txt", "*.secret.txt"]
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        rules = cli.parse_rules({"secrets": {"files": entries}}, root)
        secrets.use_entries(entries)
        self.addCleanup(secrets.use_entries, [])
        samples = (
            "top.txt", "sub/top.txt", "conf/app.ini", "x/conf/app.ini", "cache/a.bin",
            "x/cache/a.bin", "deep/key.txt", "deep/a/b/key.txt", "key.txt", "a/b.secret.txt",
            "notes.txt",
        )  # fmt: skip
        for path in samples:
            with self.subTest(path=path):
                self.assertEqual(secrets.is_secret(path), cli.is_secret(root / path, rules))


class ActionMirrorTest(SecretRunCase):
    def test_SECRET_LIST_AC07_action_mirror_and_config_entries(self) -> None:
        from specone_review import secrets

        cli = _load_cli_secrets()
        self.assertEqual(tuple(secrets.DENYLIST), tuple(cli.DENYLIST))
        self.assertGreaterEqual(len(secrets.DENYLIST), 27)  # SECRET-LIST-MORE adds seven
        self.assertEqual(tuple(secrets.ENV_EXAMPLES), tuple(cli.ENV_EXAMPLES))
        text = self.sent(_listed_fixture())
        self.assertNotIn(LISTED["certs/a.crt"], text)  # base entry, dropped at head
        self.assertNotIn(LISTED["pip.conf"], text)  # a head `!` entry never applies
        self.assertIn(KEPT[".env.example"], text)
        self.assertIn(KEPT["config.json"], text)


class HeadOnlyEntryTest(SecretRunCase):
    def test_SECRET_LIST_AC07_head_only_entry_that_hides_files_is_a_major_finding(self) -> None:
        # Audit 2026-12-23: a pull request's own new entry still hides its
        # files, and a deterministic major finding names the entry and them.
        text = self.sent(_listed_fixture())
        self.assertNotIn(LISTED["app.secret.txt"], text)
        report = (self.tmp / "summary").read_text()
        self.assertIn("major", report)
        self.assertIn("*.secret.txt", report)
        self.assertIn("app.secret.txt", report)
        self.assertIn("1 changed file", report)
        self.assertNotIn(LISTED["app.secret.txt"], report)  # no file contents
        self.assertNotIn("`certs/`", report)  # a base entry is no finding


class _RealDiffGit(FakeGit):
    """The fake git, but `diff` gives git's real diff (with renames) of the same trees."""

    def __init__(self, trees: dict[str, dict[str, bytes]], diff_text: str) -> None:
        super().__init__(trees, merge_base=BASE_SHA)
        self._diff_text = diff_text

    def diff(self, a: str, b: str) -> str:
        return self._diff_text


@unittest.skipIf(GIT_EXE is None, "git is not installed")
class RenamedFromEntryTest(SecretRunCase):
    def test_SECRET_LIST_AC07_head_only_entry_hiding_a_rename_source_is_a_major_finding(
        self,
    ) -> None:
        # v0.32 final audit: a head-only entry that matched only the old path
        # of a renamed file hid its hunks with no `secret-entry-hides-files`.
        marker = "renamed-marker-5508"
        trees = commits([APP])
        base = dict(trees[BASE_SHA])
        base[APP.spec_path] = APP.spec_md().replace(
            f"code: [{APP.code_path}]".encode(),
            f"code: [{APP.code_path}, src/util.py, src/main.py]".encode(),
        )
        base["src/util.py"] = "".join(f"u{i} = 0\n" for i in range(12)).encode()
        head = {**base, **trees[HEAD_SHA], APP.spec_path: base[APP.spec_path]}
        del head["src/util.py"]
        head["src/main.py"] = base["src/util.py"] + f"evil = {marker!r}\n".encode()
        head[".specone/config.toml"] = (
            b'specs_dir = "specs/features"\n\n[secrets]\nfiles = ["util.py"]\n'
        )
        repo = make_repo(Path(self.enterContext(tempfile.TemporaryDirectory())), base, head)
        real = Git(repo.work).diff(repo.base_sha, repo.head_sha)
        self.assertIn("rename from src/util.py", real)
        tree_map = {BASE_SHA: base, HEAD_SHA: head}
        text = self.sent(git=_RealDiffGit(tree_map, real))
        self.assertNotIn(marker, text)  # the entry still hides the renamed file
        report = (self.tmp / "summary").read_text()
        self.assertIn("major 1", report)
        self.assertIn("entry \\`util.py\\`", report)
        self.assertIn("src/main.py", report)


@unittest.skipIf(GIT_EXE is None, "git is not installed")
class HeadAttributesTest(unittest.TestCase):
    """The real `git diff` of a pull request whose `.gitattributes` marks files `-diff`."""

    def diff(self, head_extra: dict[str, bytes]) -> list[FileDiff]:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        config = b'specs_dir = "specs/features"\n'
        base = {".specone/config.toml": config, "src/app.py": b"v = 1\n"}
        head = {
            ".specone/config.toml": config + b'\n[secrets]\nfiles = ["src/"]\n',
            "src/app.py": b"v = 2\n",
            ".gitattributes": b".specone/config.toml -diff\nsrc/** binary\n",
            **head_extra,
        }
        repo = make_repo(root, base, head)
        return parse_diff(Git(repo.work).diff(repo.base_sha, repo.head_sha))

    def test_SECRET_LIST_AC07_head_attributes_cannot_drop_the_entry_finding(self) -> None:
        # v0.32 final audit: a `-diff` line in the pull request's own
        # `.gitattributes` removed the config's hunks, so `screen` dropped
        # the head-only entry's major finding while the files stayed hidden.
        from specone_review import checks, secrets

        diff = self.diff({})
        hidden = secrets.head_only_hidden([], ["src/"], (d.path for d in diff))
        self.assertEqual(hidden, {"src/": ["src/app.py"]})
        kept, dropped = checks.screen(
            [checks.secret_entry_hides(e, f, diff) for e, f in hidden.items()], diff
        )
        self.assertEqual(dropped, {})
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].rule, "secret-entry-hides-files")
        location = kept[0].location
        assert location is not None
        self.assertEqual(location.path, ".specone/config.toml")
        self.assertIn('"src/"', location.code)
        # Nor can the attributes hide any other changed file's lines.
        app = next(d for d in diff if d.path == "src/app.py")
        self.assertTrue(app.hunks)

    def test_SECRET_LIST_AC07_real_binary_file_still_has_no_hunks(self) -> None:
        # git's own rule (a NUL byte) still keeps a binary file's bytes out.
        diff = self.diff({"logo.png": b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\n"})
        logo = next(d for d in diff if d.path == "logo.png")
        self.assertEqual(logo.hunks, ())


@unittest.skipIf(GIT_EXE is None, "git is not installed")
class EntryWithoutAddedLineTest(unittest.TestCase):
    """A head-only entry whose config diff adds no line still gives its finding."""

    def kept(self, base: dict[str, bytes], config: bytes) -> list[Any]:
        from specone_review import checks, secrets

        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        head = {".specone/config.toml": config, "src/app.py": b"v = 2\n"}
        repo = make_repo(root, {**base, "src/app.py": b"v = 1\n"}, head)
        diff = parse_diff(Git(repo.work).diff(repo.base_sha, repo.head_sha))
        hidden = secrets.head_only_hidden([], ["src/"], (d.path for d in diff))
        self.assertEqual(hidden, {"src/": ["src/app.py"]})
        kept, dropped = checks.screen(
            [checks.secret_entry_hides(e, f, diff) for e, f in hidden.items()], diff
        )
        self.assertEqual(dropped, {})
        return kept

    def assert_file_level(self, kept: list[Any]) -> None:
        self.assertEqual([f.rule for f in kept], ["secret-entry-hides-files"])
        location = kept[0].location
        assert location is not None
        self.assertEqual(location.path, ".specone/config.toml")
        self.assertIn("src/app.py", kept[0].summary)

    def test_SECRET_LIST_AC07_renamed_config_keeps_the_entry_finding(self) -> None:
        # v0.32 final audit: a base file renamed to the config has no hunk,
        # so `screen` dropped the finding while src/app.py stayed hidden.
        config = b'specs_dir = "specs/features"\n[secrets]\nfiles = ["src/"]\n'
        self.assert_file_level(self.kept({"fixtures/c.toml": config}, config))

    def test_SECRET_LIST_AC07_deletion_only_config_change_keeps_the_entry_finding(
        self,
    ) -> None:
        base = b'specs_dir = "specs/features"\n[secrets]\n[other]\nfiles = ["src/"]\n'
        head = b'specs_dir = "specs/features"\n[secrets]\nfiles = ["src/"]\n'
        self.assert_file_level(self.kept({".specone/config.toml": base}, head))


@unittest.skipIf(GIT_EXE is None, "git is not installed")
class LateNulTest(unittest.TestCase):
    """A NUL byte late in a text file drops only its own hunk, with a note."""

    def test_SECRET_LIST_AC07_late_nul_keeps_the_other_hunks_and_is_reported(self) -> None:
        # v0.32 final audit: one NUL anywhere dropped all of a file's hunks,
        # while git calls a file binary only for a NUL in its first 8000 bytes.
        from specone_review import summary

        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        lines = [f"var line{i} = {i};\n".encode() for i in range(2000)]
        base = b"".join(lines)
        head = b"".join([*lines[:1000], b"evil()\n", *lines[1001:], b"var s = '\x00';\n"])
        repo = make_repo(root, {"src/app.js": base}, {"src/app.js": head})
        diff = parse_diff(Git(repo.work).diff(repo.base_sha, repo.head_sha))
        app = next(d for d in diff if d.path == "src/app.js")
        self.assertTrue(any("+evil()" in h.lines for h in app.hunks))
        self.assertFalse(any("\0" in line for h in app.hunks for line in h.lines))
        notes = summary.nul_hunk_notes(diff)
        self.assertEqual(len(notes), 1)
        self.assertIn("src/app.js", notes[0])
        self.assertIn("1 hunk", notes[0])

    def test_SECRET_LIST_AC07_real_binary_file_gives_no_note(self) -> None:
        from specone_review import summary

        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\n"
        repo = make_repo(root, {"a.txt": b"a\n"}, {"a.txt": b"a\n", "logo.png": png})
        diff = parse_diff(Git(repo.work).diff(repo.base_sha, repo.head_sha))
        self.assertEqual(next(d for d in diff if d.path == "logo.png").hunks, ())
        self.assertEqual(summary.nul_hunk_notes(diff), [])


class MidFileBinaryTest(SecretRunCase):
    def test_SECRET_LIST_AC07_binary_file_changed_mid_file_sends_no_hunk(self) -> None:
        # v0.32 final audit: a file was binary only for a NUL in a first hunk
        # starting at line 1, so a mid-file change of a binary file reached
        # the model. git's rule is a NUL in the first 8000 bytes of the file.
        marker = "binary-marker-5509"
        trees = commits([APP])
        base = dict(trees[BASE_SHA])
        base[APP.spec_path] = APP.spec_md().replace(
            f"code: [{APP.code_path}]".encode(),
            f"code: [{APP.code_path}, assets/blob.bin]".encode(),
        )
        lines = [f"row {i}\n".encode() for i in range(300)]
        base["assets/blob.bin"] = b"\x00head\n" + b"".join(lines)
        head = {**base, **trees[HEAD_SHA], APP.spec_path: base[APP.spec_path]}
        lines[200] = f"row {marker}\n".encode()
        head["assets/blob.bin"] = b"\x00head\n" + b"".join(lines)
        text = self.sent({BASE_SHA: base, HEAD_SHA: head})
        self.assertNotIn(marker, text)
        self.assertNotIn('file "assets/blob.bin"', text)


class BoundedPatternsTest(unittest.TestCase):
    def test_SECRET_LIST_AC07_crafted_entry_cannot_stall_the_action(self) -> None:
        # SECRET-LIST-AC07 (review F12): a head-config entry with many
        # wildcards matches in linear time; an entry over 256 characters,
        # which the CLI reports as a config error, is not applied.
        import time

        from specone_review import secrets

        crafted = "*a" * 8 + "b"
        secrets.use_entries([crafted, "/" + crafted, "a" * 257])
        self.addCleanup(secrets.use_entries, [])
        started = time.monotonic()
        self.assertFalse(secrets.is_secret("x/" + "a" * 50 + "/" + "a" * 50))
        self.assertLess(time.monotonic() - started, 0.5)
        self.assertTrue(secrets.is_secret("a" * 20 + "b"))
        self.assertFalse(secrets.is_secret("a" * 257))


class SecretValuesTest(SecretRunCase):
    def test_REVIEW_HARDEN_AC08_code_hunk_values_masked(self) -> None:
        text = self.sent()
        self.assertFalse(OPENAI_VALUE in text, "API key value reached a request")
        self.assertFalse(AWS_VALUE in text, "AWS key ID reached a request")
        self.assertIn('API_KEY = "***"', text)
        self.assertIn("aws_id = ***", text)

    def test_REVIEW_HARDEN_AC08_linked_test_file_values_masked(self) -> None:
        text = self.sent()
        self.assertIn(f'File "{APP.test_path}"', text, "the linked test file is not sent")
        self.assertFalse(TEST_TOKEN in text, "test file token reached a request")
        self.assertIn('SERVICE_TOKEN = "***"', text)


class PromptTextTest(unittest.TestCase):
    """Prompt-level checks: spec and AC text are masked, renamed secret files left out."""

    def request(self, hunks: Sequence[Any], spec_text: str = "", ac_text: str = "") -> str:
        from specone_review import prompts
        from specone_review.mapping import AcRef

        ac = AcRef("REVIEW-HARDEN-AC08", "t", ac_text or "### REVIEW-HARDEN-AC08: t\n", None, None)
        req = prompts.build(spec_text, ac, hunks, {}, "stack", 100)
        return _sent_text([req])

    def test_REVIEW_HARDEN_AC08_spec_text_values_masked(self) -> None:
        spec = f'# APP\n\nUse API_KEY = "{OPENAI_VALUE}" in prod.\n'
        text = self.request([], spec_text=spec)
        self.assertFalse(OPENAI_VALUE in text, "spec text secret reached a request")
        self.assertIn('API_KEY = "***"', text)

    def test_REVIEW_HARDEN_AC08_ac_text_values_masked(self) -> None:
        ac_text = f"### REVIEW-HARDEN-AC08: t\n\nGiven token: {TEST_TOKEN} the app logs in.\n"
        text = self.request([], ac_text=ac_text)
        self.assertFalse(TEST_TOKEN in text, "AC text secret reached a request")

    def test_REVIEW_HARDEN_AC08_file_renamed_from_secret_name_left_out(self) -> None:
        from specone_review.diff import parse_diff

        diff_text = (
            f"diff --git a/{ENV_PATH} b/app.cfg\n"
            "similarity index 90%\n"
            f"rename from {ENV_PATH}\n"
            "rename to app.cfg\n"
            f"--- a/{ENV_PATH}\n"
            "+++ b/app.cfg\n"
            "@@ -1,1 +1,1 @@\n"
            f"-FEATURE_FLAG=old\n"
            f"+FEATURE_FLAG={ENV_MARKER}\n"
        )
        hunks = [h for f in parse_diff(diff_text) for h in f.hunks]
        self.assertTrue(hunks)
        text = self.request(hunks)
        self.assertFalse(ENV_MARKER in text, "renamed secret file content reached a request")
        self.assertFalse('file "app.cfg"' in text, "renamed secret file hunk reached a request")


class SameRulesTest(unittest.TestCase):
    def action_secrets(self) -> ModuleType:
        module: ModuleType | None = None
        with contextlib.suppress(ImportError):
            module = importlib.import_module("specone_review.secrets")
        if module is None:
            self.fail("review/src/specone_review/secrets.py missing")
        return module

    def test_REVIEW_HARDEN_AC08_denylist_equals_the_clis(self) -> None:
        action = self.action_secrets()
        cli = _load_cli_secrets()
        self.assertEqual(tuple(action.DENYLIST), cli.DENYLIST)

    def test_REVIEW_HARDEN_AC08_masking_equals_the_clis(self) -> None:
        action = self.action_secrets()
        cli = _load_cli_secrets()
        for sample in SAMPLES:
            with self.subTest(sample=sample):
                self.assertEqual(action.mask_secret_values(sample), cli.mask_secret_values(sample))

    def test_REVIEW_HARDEN_AC08_action_does_not_import_the_cli(self) -> None:
        action = self.action_secrets()
        source = Path(str(action.__file__)).read_text(encoding="utf-8")
        self.assertNotRegex(source, r"(?m)^\s*(?:from|import)\s+specone\b")


class ReadmeTest(unittest.TestCase):
    def test_REVIEW_HARDEN_AC08_readme_says_what_a_request_holds(self) -> None:
        text = " ".join((REVIEW_ROOT / "README.md").read_text(encoding="utf-8").split())
        text = text.replace("`", "").replace("*", "").lower()
        sentences = re.split(r"(?<=[.!?])\s+", text)
        needed = (
            ("request",),
            ("one ac", "one acceptance criterion"),
            ("hunk",),
            ("test file",),
            ("stack summary",),
        )
        found = [s for s in sentences if all(any(w in s for w in words) for words in needed)]
        self.assertTrue(
            found,
            "review/README.md has no sentence saying a request holds one AC's text, "
            "its spec's changed hunks, the linked test files and the stack summary",
        )


if __name__ == "__main__":
    unittest.main()
