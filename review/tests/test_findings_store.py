"""Tests for finding fingerprints and the findings store (spec: FINDINGS-STORE).

Every test names the AC it covers. Outside effects go through fakes only:
`FakeGitHub` for GitHub, `FakeGit` for git, `StubLlm` for the LLM and
`FakeSpeconeRunner` for the specone CLI (pipeline tests reuse `PipelineCase`
from `tests/test_action_io.py`, which also fails on any network call or
started program). Head trees for the status rules are temp directories.

Contract these tests fix beyond `review/ARCHITECTURE.md` and the design:

- `fingerprint.fingerprint(f)` is the SHA-256 hex of the fields joined with
  NUL: code finding `lens, rule, path, normalize(code), ac_id or ""`;
  AC-level `lens, rule, spec_path, ac_hash, ac_id`.
- `store.Reply(author, body, date)`; `store.Thread(fingerprint, resolved_by,
  replies)` where `resolved_by` is a login or None.
- `store.StatusContext(pr_number, sha, date, head, checked, threads,
  permissions, bot_login)`: `head` is the head tree directory; `checked` is
  the set of `(lens, ac_id)` pairs the checks that need no LLM evaluated
  this run; `permissions` maps login to the GitHub permission ("admin",
  "maintain", "write", "triage", "read"; a missing login has none);
  `bot_login` is the account the action posts as.
- `store.next_statuses(store, found, ctx) -> Store` (AC04, AC05).
- `store.split_settled(store, found) -> (to_post, settled)`: found
  findings whose status in `store` is accepted or waived are settled.
- `store.merge(ours, theirs) -> Store` (AC07).
- `StoreRepo.save(store, parent, retries=3) -> bool`: one write, then up to
  `retries` re-read, merge and retry rounds; False when all failed.
- `store.rebuild_from_markers(markers, ctx) -> Store`: one entry per
  trusted finding marker (open unless its thread says otherwise) and the
  pull request's last reviewed SHA and reuse key from the summary marker.
- `markers.finding_marker(fp)` gives `<!-- specone-review:fp=<fp> -->`;
  `markers.summary_marker(sha, key)` gives
  `<!-- specone-review:summary sha=<sha> key=<key> -->`;
  `markers.read_markers(comments, bot_id) -> list[Marker]` reads GitHub
  comment dicts (`id`, `user.id`, `user.login`, `body`); `Marker` has
  `comment_id`, `fingerprint`, `sha` and `key` (None when absent).
- The job summary says `findings store not used` when the store was
  rebuilt from markers, `findings store not updated` when every save
  failed, and counts settled findings as `settled: <n>`.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from specone_review import checks, fingerprint, markers, specdoc
from specone_review.diff import Hunk
from specone_review.errors import ReviewError
from specone_review.findings import Finding, Location, Severity
from specone_review.github import GitHubError
from specone_review.github_fake import FakeGitHub
from specone_review.store import (
    STORE_FILE,
    Reply,
    StatusContext,
    Store,
    StoreRepo,
    Thread,
    merge,
    next_statuses,
    rebuild_from_markers,
    split_settled,
)
from tests.support.ac import ac_id
from tests.support.cli_hash import cli_ac_hashes
from tests.test_action_io import BASE_SHA, HEAD_SHA, SPEC_MD, PipelineCase, input_env

REPO = Path(__file__).resolve().parents[2]

REF = "refs/specone-review/state"
BOT_ID = 41898282
BOT = "github-actions[bot]"
DATE = "2026-12-01"
SHA = "c" * 40
GREET_SPEC = "specs/features/greet/spec.md"
NOT_USED_NOTE = "findings store not used"
NOT_UPDATED_NOTE = "findings store not updated"
READ_ONLY_NOTE = "token cannot write to this pull request"
PERMISSIONS = {"wendy": "write", "mona": "maintain", "ada": "admin", "rita": "read", BOT: "write"}


# --- helpers -------------------------------------------------------------


def sha256(*fields: str) -> str:
    return hashlib.sha256("\x00".join(fields).encode("utf-8")).hexdigest()


def code_finding(
    *,
    lens: Any = "ac-implemented",
    rule: str = "missing-behaviour",
    path: str = "src/login.py",
    code: str = "def login(user):\n    return check(user)",
    start: int = 10,
    ac_id: str | None = ac_id("LOGIN", 1),
    origin: Any = "llm",
) -> Finding:
    """Returns a code finding with its fingerprint set."""
    lines = code.count("\n") + 1
    found = Finding(
        lens=lens,
        rule=rule,
        severity=Severity.MAJOR,
        summary="Login does not lock the account.",
        evidence="no lock call",
        origin=origin,
        ac_id=ac_id,
        location=Location(path=path, start_line=start, end_line=start + lines - 1, code=code),
        spec_path=None,
        ac_hash=None,
        passes=2,
        fingerprint="",
    )
    return dataclasses.replace(found, fingerprint=fingerprint.fingerprint(found))


def ac_finding(
    *,
    lens: Any = "ac-tested",
    rule: str = "no-test",
    spec_path: str = "specs/features/login/spec.md",
    ac_hash: str = "1" * 64,
    ac_id: str = ac_id("LOGIN", 2),
    origin: Any = "deterministic",
) -> Finding:
    """Returns an AC-level finding with its fingerprint set."""
    found = Finding(
        lens=lens,
        rule=rule,
        severity=Severity.MAJOR,
        summary=f"{ac_id} has no test.",
        evidence="specone trace: no test",
        origin=origin,
        ac_id=ac_id,
        location=None,
        spec_path=spec_path,
        ac_hash=ac_hash,
        passes=1,
        fingerprint="",
    )
    return dataclasses.replace(found, fingerprint=fingerprint.fingerprint(found))


def with_status(store: Store, fp: str, status: Any, **fields: str) -> Store:
    """Returns `store` with one entry's status (and who, reason, date...) changed."""
    entries = dict(store.entries)
    entries[fp] = dataclasses.replace(entries[fp], status=status, **fields)
    return Store(entries, dict(store.prs))


def comment(comment_id: int, user_id: int, login: str, body: str) -> dict[str, Any]:
    return {"id": comment_id, "user": {"id": user_id, "login": login}, "body": body}


class StoreCase(unittest.TestCase):
    """Builds status contexts over a temp head tree."""

    def setUp(self) -> None:
        self.head = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def write_head(self, files: Mapping[str, str]) -> None:
        for path, text in files.items():
            target = self.head / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")

    def ctx(
        self,
        *,
        pr_number: int = 7,
        sha: str = SHA,
        date: str = DATE,
        checked: frozenset[tuple[str, str]] = frozenset(),
        threads: Sequence[Thread] = (),
        permissions: Mapping[str, str] = PERMISSIONS,
    ) -> StatusContext:
        return StatusContext(
            pr_number=pr_number,
            sha=sha,
            date=date,
            head=self.head,
            checked=checked,
            threads=tuple(threads),
            permissions=permissions,
            bot_login=BOT,
        )

    def recorded(self, *found: Finding, pr_number: int = 3) -> Store:
        """Returns the store after a first run that found `found`."""
        return next_statuses(Store({}, {}), found, self.ctx(pr_number=pr_number, sha="d" * 40))


class MovingGitHub(FakeGitHub):
    """A `FakeGitHub` where another run moves the state ref before each of our ref updates.

    Attributes:
        moves: How many of our ref updates are preceded by another run's write.
        theirs: The store the other run writes.
    """

    def __init__(self, moves: int, theirs: Store) -> None:
        super().__init__()
        self.moves = moves
        self.theirs = theirs
        self.ref_updates = 0

    def set_ref(self, ref: str, sha: str, create: bool) -> bool:
        self.ref_updates += 1
        if self.moves > 0:
            self.moves -= 1
            parent = self.refs.get(ref)
            other = FakeGitHub.create_commit(
                self, parent, STORE_FILE, self.theirs.to_json().encode(), "other run"
            )
            self.refs[ref] = other
        return super().set_ref(ref, sha, create)


def seed_store(gh: FakeGitHub, store: Store, ref: str = REF) -> None:
    """Puts `store` on `ref` and forgets those writes."""
    commit = gh.create_commit(None, STORE_FILE, store.to_json().encode(), "seed")
    gh.set_ref(ref, commit, create=True)
    gh.writes.clear()


def stored(gh: FakeGitHub, ref: str = REF) -> dict[str, Any]:
    """Returns the store file on `ref` as JSON."""
    commit = gh.get_ref(ref)
    assert commit is not None, f"{ref} was not written"
    content = gh.read_blob_at(commit, STORE_FILE)
    assert content is not None, f"{STORE_FILE} missing on {ref}"
    data: dict[str, Any] = json.loads(content)
    return data


# --- FINDINGS-STORE-AC01: fingerprint of a code finding ------------------


class CodeFingerprintTest(unittest.TestCase):
    def test_FINDINGS_STORE_AC01_is_sha256_of_lens_rule_path_code_and_ac_id(self) -> None:
        found = code_finding(code="def login(user):\n    return   check(user)\n")
        expected = sha256(
            "ac-implemented",
            "missing-behaviour",
            "src/login.py",
            "def login(user): return check(user)",
            ac_id("LOGIN", 1),
        )
        self.assertEqual(found.fingerprint, expected)

    def test_FINDINGS_STORE_AC01_no_ac_id_hashes_empty_field(self) -> None:
        found = code_finding(lens="correctness", rule="null-deref", ac_id=None, code="x = y.z")
        self.assertEqual(
            found.fingerprint, sha256("correctness", "null-deref", "src/login.py", "x = y.z", "")
        )

    def test_FINDINGS_STORE_AC01_same_code_on_other_lines_same_fingerprint(self) -> None:
        self.assertEqual(code_finding(start=10).fingerprint, code_finding(start=250).fingerprint)

    def test_FINDINGS_STORE_AC01_whitespace_only_changes_keep_fingerprint(self) -> None:
        tidy = code_finding(code="def login(user):\n    return check(user)")
        messy = code_finding(code="  def login(user):\n\n\t\treturn  check(user)  \n")
        self.assertEqual(tidy.fingerprint, messy.fingerprint)

    def test_FINDINGS_STORE_AC01_changing_any_part_gives_new_fingerprint(self) -> None:
        base = code_finding().fingerprint
        changed = {
            "lens": code_finding(lens="unrequested-change"),
            "rule": code_finding(rule="other-rule"),
            "path": code_finding(path="src/auth/login.py"),
            "code": code_finding(code="def login(user):\n    return check(user, lock=True)"),
            "ac_id": code_finding(ac_id=ac_id("LOGIN", 3)),
        }
        for part, found in changed.items():
            with self.subTest(part=part):
                self.assertNotEqual(found.fingerprint, base)

    def test_FINDINGS_STORE_AC01_short_form(self) -> None:
        found = code_finding()
        self.assertEqual(
            fingerprint.short(found.fingerprint, found.lens),
            f"ac-implemented/{found.fingerprint[:6]}",
        )

    def test_FINDINGS_STORE_AC01_normalize_collapses_whitespace(self) -> None:
        self.assertEqual(fingerprint.normalize("  a\t\tb\n\n c  "), "a b c")


# --- FINDINGS-STORE-AC02: fingerprint of an AC-level finding --------------


class AcFingerprintTest(unittest.TestCase):
    def test_FINDINGS_STORE_AC02_is_sha256_of_lens_rule_spec_path_ac_hash_and_ac_id(self) -> None:
        found = ac_finding()
        expected = sha256(
            "ac-tested", "no-test", "specs/features/login/spec.md", "1" * 64, ac_id("LOGIN", 2)
        )
        self.assertEqual(found.fingerprint, expected)

    def test_FINDINGS_STORE_AC02_changing_any_part_gives_new_fingerprint(self) -> None:
        base = ac_finding().fingerprint
        changed = {
            "lens": ac_finding(lens="spec-drift", origin="llm"),
            "rule": ac_finding(rule="other-rule"),
            "spec_path": ac_finding(spec_path="specs/features/auth/spec.md"),
            "ac_hash": ac_finding(ac_hash="2" * 64),
            "ac_id": ac_finding(ac_id=ac_id("LOGIN", 3)),
        }
        for part, found in changed.items():
            with self.subTest(part=part):
                self.assertNotEqual(found.fingerprint, base)

    def test_FINDINGS_STORE_AC02_ac_tested_uses_the_ac_text_hash(self) -> None:
        ac_hash = specdoc.ac_hashes(SPEC_MD.decode())[ac_id("GREET", 1)]
        found = checks.ac_tested(ac_id("GREET", 1), GREET_SPEC, ac_hash)
        self.assertEqual(
            found.fingerprint,
            sha256("ac-tested", "no-test", GREET_SPEC, ac_hash, ac_id("GREET", 1)),
        )


# Edge texts for the hash cross-check (AC-HASH-FULL-AC02 forms), on top of
# every real spec of this repo.
_W = "WRAP"  # built at run time, so the test file names no unknown AC ID
_WRAPPED_SPEC = """---
id: WRAP
---

# Wrap

## Acceptance criteria

### @@-AC01: Wrapped clause

- **Given** a user
- **Then** it fails
  with a fixed message
  - a nested item
- **And** more

### @@-AC02: Fences and comments

Intro text before the first keyword
- **When** this runs:
  ```text
  ### not a heading
  sample
  ```
- **Then** done <!-- hidden --> visible
<!--
### also hidden
-->
~~~ a ` b
code
~~~
```x`y
- **But** a backtick info string opens no fence

### Not an AC

- **Then** not hashed

### @@-AC03: Keyword lines only

- **Given** a
- **When** b

- **Then** c

## History
""".replace("@@", _W)


class AcHashMatchesCliTest(unittest.TestCase):
    def test_FINDINGS_STORE_AC02_ac_hash_is_the_clis_version_2_hash(self) -> None:
        # v0.32 final audit: the Action hashed keyword lines only (version 1)
        # while the CLI approves with version 2 (whole clauses), so an edit of
        # a wrapped line of an approved AC raised no spec-drift.
        specs = sorted((REPO / "specs" / "features").glob("*/spec.md"))
        self.assertGreater(len(specs), 10)
        texts = {"wrapped": _WRAPPED_SPEC, "crlf": _WRAPPED_SPEC.replace("\n", "\r\n")}
        texts.update({p.parent.name: p.read_text(encoding="utf-8") for p in specs})
        for name, text in texts.items():
            with self.subTest(spec=name):
                self.assertEqual(specdoc.ac_hashes(text), cli_ac_hashes(text, 2))
                acs = specdoc.parse_acs(text)
                self.assertEqual({a.ac_id: a.hash_v1 for a in acs}, cli_ac_hashes(text, 1))
        wrapped = specdoc.ac_hashes(_WRAPPED_SPEC)
        edited = specdoc.ac_hashes(_WRAPPED_SPEC.replace("a fixed message", "a new message"))
        self.assertNotEqual(wrapped[f"{_W}-AC01"], edited[f"{_W}-AC01"])
        self.assertEqual(wrapped[f"{_W}-AC03"], edited[f"{_W}-AC03"])


class AcWaiverStoreTest(StoreCase):
    def test_FINDINGS_STORE_AC02_waiver_holds_while_ac_text_unchanged_in_other_pr(self) -> None:
        found = ac_finding()
        store = with_status(self.recorded(found, pr_number=3), found.fingerprint, "waived")
        later = next_statuses(store, [ac_finding()], self.ctx(pr_number=9))
        to_post, settled = split_settled(later, [ac_finding()])
        self.assertEqual(to_post, [])
        self.assertEqual([f.fingerprint for f in settled], [found.fingerprint])

    def test_FINDINGS_STORE_AC02_waiver_ends_when_ac_text_changes(self) -> None:
        found = ac_finding()
        store = with_status(self.recorded(found), found.fingerprint, "waived")
        edited = ac_finding(ac_hash="9" * 64)
        later = next_statuses(store, [edited], self.ctx(pr_number=9))
        to_post, settled = split_settled(later, [edited])
        self.assertEqual(to_post, [edited])
        self.assertEqual(settled, [])
        self.assertEqual(later.entries[edited.fingerprint].status, "open")


class GreetCase(PipelineCase):
    """The GREET pipeline with a chosen AC text at head."""

    head_spec = SPEC_MD

    def commits(self, *, with_spec: bool = True) -> dict[str, dict[str, bytes]]:
        commits = super().commits(with_spec=with_spec)
        if with_spec:
            commits[HEAD_SHA]["specs/features/greet/spec.md"] = self.head_spec
        return commits

    def greet_finding(self, spec: bytes) -> Finding:
        ac_hash = specdoc.ac_hashes(spec.decode())[ac_id("GREET", 1)]
        return checks.ac_tested(ac_id("GREET", 1), GREET_SPEC, ac_hash)

    def waived_store(self) -> Store:
        """A store where PR 3 waived "AC 01 of GREET has no test" for the base AC text."""
        found = self.greet_finding(SPEC_MD)
        with tempfile.TemporaryDirectory() as tmp:
            ctx = StatusContext(
                pr_number=3,
                sha=BASE_SHA,
                date="2026-11-20",
                head=Path(tmp),
                checked=frozenset(),
                threads=(),
                permissions={},
                bot_login=BOT,
            )
            store = next_statuses(Store({}, {}), [found], ctx)
        return with_status(
            store, found.fingerprint, "waived", who="wendy", reason="not needed for the beta"
        )


class AcWaiverRunTest(GreetCase):
    def test_FINDINGS_STORE_AC02_waived_ac_finding_not_counted_in_later_pr(self) -> None:
        gh = FakeGitHub()
        seed_store(gh, self.waived_store())
        result = self.run_action(input_env(fail_on="major"), tested=False, github=gh)
        self.assertEqual(result.code, 0)
        self.assertRegex(result.summary.lower(), r"settled:\s*1\b")


class AcWaiverEndsRunTest(GreetCase):
    head_spec = SPEC_MD.replace(b'returns "Hello, <name>"', b'returns "Hi, <name>"')

    def test_FINDINGS_STORE_AC02_waiver_ends_in_run_when_ac_text_changes(self) -> None:
        gh = FakeGitHub()
        seed_store(gh, self.waived_store())
        result = self.run_action(input_env(fail_on="major"), tested=False, github=gh)
        self.assertEqual(result.code, 1)
        self.assertIn(ac_id("GREET", 1), result.summary)


# --- FINDINGS-STORE-AC03: store on a git ref -----------------------------


class StoreFileTest(StoreCase):
    def test_FINDINGS_STORE_AC03_entry_holds_status_who_reason_sha_date(self) -> None:
        found = code_finding()
        store = with_status(
            self.recorded(found), found.fingerprint, "waived", who="wendy", reason="beta only"
        )
        data = json.loads(store.to_json())
        self.assertEqual(data["schema"], "specone-review.store/1")
        entry = data["entries"][found.fingerprint]
        self.assertEqual(entry["status"], "waived")
        self.assertEqual(entry["who"], "wendy")
        self.assertEqual(entry["reason"], "beta only")
        self.assertEqual(entry["sha"], "d" * 40)
        self.assertEqual(entry["date"], DATE)

    def test_FINDINGS_STORE_AC03_store_never_holds_code(self) -> None:
        found = code_finding(code="secret_marker_code = compute_token()")
        text = self.recorded(found).to_json()
        self.assertNotIn("secret_marker_code", text)
        self.assertNotIn("compute_token", text)

    def test_FINDINGS_STORE_AC03_json_round_trip_and_sorted_keys(self) -> None:
        store = self.recorded(code_finding(), ac_finding())
        text = store.to_json()
        self.assertEqual(Store.from_json(text), store)
        self.assertEqual(text, json.dumps(json.loads(text), sort_keys=True, indent=1) + "\n")

    def test_FINDINGS_STORE_AC03_new_finding_recorded_with_run_sha_and_date(self) -> None:
        found = ac_finding()
        got = next_statuses(Store({}, {}), [found], self.ctx(sha=SHA, date=DATE))
        entry = got.entries[found.fingerprint]
        self.assertEqual((entry.status, entry.sha, entry.date), ("open", SHA, DATE))
        self.assertEqual(got.prs[7].last_reviewed_sha, SHA)


class StoreRepoTest(StoreCase):
    def test_FINDINGS_STORE_AC03_save_writes_store_file_on_state_ref(self) -> None:
        gh = FakeGitHub()
        repo = StoreRepo(gh, "refs/specone-review/custom")
        store, parent = repo.load()
        self.assertEqual((store, parent), (Store({}, {}), None))
        updated = self.recorded(ac_finding())
        self.assertTrue(repo.save(updated, parent))
        self.assertEqual(stored(gh, "refs/specone-review/custom"), json.loads(updated.to_json()))
        self.assertEqual(repo.load()[0], updated)

    def test_FINDINGS_STORE_AC03_second_save_fast_forwards(self) -> None:
        gh = FakeGitHub()
        repo = StoreRepo(gh, REF)
        first = self.recorded(ac_finding())
        self.assertTrue(repo.save(first, None))
        loaded, parent = repo.load()
        second = next_statuses(loaded, [code_finding()], self.ctx())
        self.assertTrue(repo.save(second, parent))
        self.assertEqual(repo.load()[0], second)


class TrustedRunWriteTest(PipelineCase):
    def test_FINDINGS_STORE_AC03_trusted_run_writes_store_on_state_ref(self) -> None:
        gh = FakeGitHub()
        result = self.run_action(
            input_env(state_ref="refs/specone-review/other"), tested=False, github=gh
        )
        data = stored(gh, "refs/specone-review/other")
        self.assertIsNone(gh.get_ref(REF))
        self.assertEqual(len(data["entries"]), 1, result.summary)
        entry = next(iter(data["entries"].values()))
        for key in ("status", "who", "reason", "sha", "date"):
            self.assertIn(key, entry)
        self.assertEqual(entry["status"], "open")
        self.assertEqual(entry["sha"], HEAD_SHA)
        self.assertNotIn("return", json.dumps(data))  # no code from src/greet.py

    def test_FINDINGS_STORE_AC03_analyze_run_never_writes_ref(self) -> None:
        gh = FakeGitHub()
        self.run_action(input_env(mode="analyze"), tested=False, github=gh)
        self.assertEqual(gh.writes, [])
        self.assertEqual(gh.refs, {})

    def test_FINDINGS_STORE_AC03_fork_run_never_writes_ref(self) -> None:
        gh = FakeGitHub()
        self.run_action(input_env(), tested=False, is_fork=True, github=gh)
        self.assertEqual(gh.writes, [])
        self.assertEqual(gh.refs, {})


# --- FINDINGS-STORE-AC04: status changes ---------------------------------


class StatusRulesTest(StoreCase):
    def test_FINDINGS_STORE_AC04_new_finding_is_open(self) -> None:
        found = code_finding()
        got = next_statuses(Store({}, {}), [found], self.ctx())
        self.assertEqual(got.entries[found.fingerprint].status, "open")

    def test_FINDINGS_STORE_AC04_llm_finding_missed_by_pass_stays_open_while_code_exists(
        self,
    ) -> None:
        found = code_finding()
        store = self.recorded(found)
        # The code moved to other lines and got re-indented; the LLM did not report it.
        moved = "import x\n\n\nclass A:\n    def login(user):\n        return check(user)\n"
        self.write_head({"src/login.py": moved})
        got = next_statuses(store, [], self.ctx())
        self.assertEqual(got.entries[found.fingerprint].status, "open")

    def test_FINDINGS_STORE_AC04_code_gone_at_head_is_fixed(self) -> None:
        found = code_finding()
        store = self.recorded(found, pr_number=7)
        self.write_head({"src/login.py": "def login(user):\n    return check(user, lock=True)\n"})
        got = next_statuses(store, [], self.ctx())
        self.assertEqual(got.entries[found.fingerprint].status, "fixed")

    BUG_HEAD = (
        "def div(a, b):\n"
        "    if b == 0:\n"
        "        return 0  # BUG\n"
        "    return a / b\n"
        "\n\n"
        "def safe(a, b):\n"
        "    if b == 0:\n"
        "        raise ValueError(b)\n"
        "    return a / b\n"
    )
    BUG_HUNK = Hunk(
        "src/calc.py",
        1,
        2,
        1,
        4,
        (" def div(a, b):", "+    if b == 0:", "+        return 0  # BUG", "     return a / b"),
    )

    def hunk_finding(self) -> Finding:
        """An LLM finding on BUG_HUNK, placed by `checks._hunk_anchor`."""
        location = checks._hunk_anchor(self.BUG_HUNK)
        assert location is not None
        found = dataclasses.replace(code_finding(path="src/calc.py"), location=location)
        return dataclasses.replace(found, fingerprint=fingerprint.fingerprint(found))

    def test_FINDINGS_STORE_AC04_hunk_finding_points_at_all_its_added_lines(self) -> None:
        location = checks._hunk_anchor(self.BUG_HUNK)
        self.assertEqual(
            location, Location("src/calc.py", 2, 3, "    if b == 0:\n        return 0  # BUG")
        )

    def test_FINDINGS_STORE_AC04_fix_below_the_first_added_line_is_fixed(self) -> None:
        # The fix keeps `if b == 0:` (which also exists elsewhere in the file)
        # and changes only the next line: the code the finding points at is gone.
        found = self.hunk_finding()
        self.write_head({"src/calc.py": self.BUG_HEAD})
        store = self.recorded(found, pr_number=7)
        self.assertEqual(store.entries[found.fingerprint].status, "open")
        self.write_head(
            {"src/calc.py": self.BUG_HEAD.replace("return 0  # BUG", "raise ValueError")}
        )
        got = next_statuses(store, [], self.ctx())
        self.assertEqual(got.entries[found.fingerprint].status, "fixed")

    def test_FINDINGS_STORE_AC04_unfixed_hunk_finding_stays_open_when_moved(self) -> None:
        found = self.hunk_finding()
        store = self.recorded(found, pr_number=7)
        self.write_head({"src/calc.py": "import os\n\n\n" + self.BUG_HEAD})
        got = next_statuses(store, [], self.ctx())
        self.assertEqual(got.entries[found.fingerprint].status, "open")

    def test_FINDINGS_STORE_AC04_file_deleted_at_head_is_fixed(self) -> None:
        found = code_finding()
        got = next_statuses(self.recorded(found, pr_number=7), [], self.ctx())
        self.assertEqual(got.entries[found.fingerprint].status, "fixed")

    def test_FINDINGS_STORE_AC04_deterministic_check_now_passing_is_fixed(self) -> None:
        found = ac_finding()
        store = self.recorded(found, pr_number=7)
        got = next_statuses(
            store, [], self.ctx(checked=frozenset({("ac-tested", ac_id("LOGIN", 2))}))
        )
        self.assertEqual(got.entries[found.fingerprint].status, "fixed")

    def test_FINDINGS_STORE_AC04_deterministic_check_not_run_stays_open(self) -> None:
        found = ac_finding()
        store = self.recorded(found)
        got = next_statuses(
            store, [], self.ctx(checked=frozenset({("ac-tested", ac_id("OTHER", 1))}))
        )
        self.assertEqual(got.entries[found.fingerprint].status, "open")

    def test_FINDINGS_STORE_AC04_llm_ac_level_finding_not_reported_stays_open(self) -> None:
        found = ac_finding(lens="spec-drift", rule="drift", origin="llm")
        store = self.recorded(found)
        checked = frozenset({("spec-drift", ac_id("LOGIN", 2)), ("ac-tested", ac_id("LOGIN", 2))})
        got = next_statuses(store, [], self.ctx(checked=checked))
        self.assertEqual(got.entries[found.fingerprint].status, "open")

    def test_FINDINGS_STORE_AC04_found_again_open_stays_open(self) -> None:
        found = ac_finding()
        got = next_statuses(self.recorded(found), [found], self.ctx())
        self.assertEqual(got.entries[found.fingerprint].status, "open")


class ThreadRulesTest(StoreCase):
    def setUp(self) -> None:
        super().setUp()
        self.found = code_finding()
        self.store = self.recorded(self.found)
        self.write_head({"src/login.py": "def login(user):\n    return check(user)\n"})

    def after(self, thread: Thread) -> Any:
        got = next_statuses(self.store, [self.found], self.ctx(threads=[thread]))
        return got.entries[self.found.fingerprint]

    def test_FINDINGS_STORE_AC04_thread_resolved_by_writer_is_accepted(self) -> None:
        for login in ("wendy", "mona", "ada"):
            with self.subTest(login=login):
                entry = self.after(Thread(self.found.fingerprint, login, ()))
                self.assertEqual((entry.status, entry.who, entry.date), ("accepted", login, DATE))

    def test_FINDINGS_STORE_AC04_waive_reply_by_writer_is_waived_with_name_reason_date(
        self,
    ) -> None:
        reply = Reply("wendy", "/specone waive not needed for the beta", "2026-11-30")
        entry = self.after(Thread(self.found.fingerprint, None, (reply,)))
        self.assertEqual(entry.status, "waived")
        self.assertEqual(entry.who, "wendy")
        self.assertEqual(entry.reason, "not needed for the beta")
        self.assertEqual(entry.date, "2026-11-30")

    def test_FINDINGS_STORE_AC04_reader_resolution_and_waive_change_nothing(self) -> None:
        for thread in (
            Thread(self.found.fingerprint, "rita", ()),
            Thread(self.found.fingerprint, None, (Reply("rita", "/specone waive nope", DATE),)),
            Thread(self.found.fingerprint, "stranger", ()),
        ):
            with self.subTest(thread=thread):
                self.assertEqual(self.after(thread).status, "open")

    def test_FINDINGS_STORE_AC04_action_own_account_changes_nothing(self) -> None:
        # The job token's account has write access, and still must not settle findings.
        for thread in (
            Thread(self.found.fingerprint, BOT, ()),
            Thread(self.found.fingerprint, None, (Reply(BOT, "/specone waive auto", DATE),)),
        ):
            with self.subTest(thread=thread):
                self.assertEqual(self.after(thread).status, "open")

    def test_FINDINGS_STORE_AC04_other_replies_change_nothing(self) -> None:
        reply = Reply("wendy", "thanks, will look", DATE)
        self.assertEqual(self.after(Thread(self.found.fingerprint, None, (reply,))).status, "open")


# --- FINDINGS-STORE-AC05: never re-raised --------------------------------


class SettledTest(StoreCase):
    def test_FINDINGS_STORE_AC05_accepted_and_waived_not_posted_and_counted_settled(self) -> None:
        accepted, waived, fresh = code_finding(), ac_finding(), code_finding(path="src/other.py")
        store = self.recorded(accepted, waived)
        store = with_status(store, accepted.fingerprint, "accepted", who="wendy")
        store = with_status(store, waived.fingerprint, "waived", who="wendy", reason="beta")
        self.write_head({"src/login.py": "def login(user):\n    return check(user)\n"})
        found = [accepted, waived, fresh]
        later = next_statuses(store, found, self.ctx(pr_number=12))
        to_post, settled = split_settled(later, found)
        self.assertEqual(to_post, [fresh])
        self.assertEqual(settled, [accepted, waived])
        self.assertEqual(later.entries[accepted.fingerprint].status, "accepted")
        self.assertEqual(later.entries[waived.fingerprint].status, "waived")

    def test_FINDINGS_STORE_AC05_settled_in_another_pull_request_too(self) -> None:
        found = code_finding()
        store = with_status(self.recorded(found, pr_number=3), found.fingerprint, "accepted")
        to_post, settled = split_settled(
            next_statuses(store, [found], self.ctx(pr_number=40)), [found]
        )
        self.assertEqual((to_post, settled), ([], [found]))

    def test_FINDINGS_STORE_AC05_fixed_found_again_reopens(self) -> None:
        found = code_finding()
        store = with_status(self.recorded(found), found.fingerprint, "fixed")
        later = next_statuses(store, [found], self.ctx())
        self.assertEqual(later.entries[found.fingerprint].status, "open")
        self.assertEqual(split_settled(later, [found]), ([found], []))


class SettledUntrustedRunTest(GreetCase):
    """Analyze and fork runs read the store too, but never write it."""

    def run_untrusted(self, *, mode: str, is_fork: bool) -> tuple[Any, FakeGitHub]:
        gh = FakeGitHub()
        seed_store(gh, self.waived_store())
        env = input_env(mode=mode, fail_on="major")
        return self.run_action(env, tested=False, is_fork=is_fork, github=gh), gh

    def test_FINDINGS_STORE_AC05_waived_finding_settled_in_analyze_run(self) -> None:
        result, gh = self.run_untrusted(mode="analyze", is_fork=False)
        self.assertEqual(result.code, 0)
        self.assertRegex(result.summary.lower(), r"settled:\s*1\b")
        self.assertEqual(result.outputs["findings-count"], "0")
        self.assertEqual(gh.writes, [])

    def test_FINDINGS_STORE_AC05_waived_finding_settled_in_fork_run(self) -> None:
        result, gh = self.run_untrusted(mode="both", is_fork=True)
        self.assertEqual(result.code, 0)
        self.assertRegex(result.summary.lower(), r"settled:\s*1\b")
        self.assertIn(READ_ONLY_NOTE, result.summary)
        self.assertEqual(gh.writes, [])


# --- FINDINGS-STORE-AC06: trusted markers and fallback --------------------


class MarkersTest(StoreCase):
    def test_FINDINGS_STORE_AC06_marker_formats(self) -> None:
        self.assertEqual(
            markers.finding_marker("ab" * 32), f"<!-- specone-review:fp={'ab' * 32} -->"
        )
        self.assertEqual(
            markers.summary_marker(SHA, "e" * 64),
            f"<!-- specone-review:summary sha={SHA} key={'e' * 64} -->",
        )

    def test_FINDINGS_STORE_AC06_only_markers_from_action_account_read(self) -> None:
        fp_bot, fp_user = "a" * 64, "b" * 64
        comments = [
            comment(1, BOT_ID, BOT, f"Finding text\n\n<!-- specone-review:fp={fp_bot} -->"),
            comment(2, 1234, "mallory", f"look <!-- specone-review:fp={fp_user} -->"),
            comment(3, 1234, BOT, f"<!-- specone-review:summary sha={SHA} key={'f' * 64} -->"),
            comment(
                4,
                BOT_ID,
                BOT,
                f"## specone-review\n<!-- specone-review:summary sha={SHA} key={'e' * 64} -->",
            ),
            comment(5, BOT_ID, BOT, "no marker here"),
        ]
        got = markers.read_markers(comments, BOT_ID)
        self.assertEqual([m.comment_id for m in got], [1, 4])
        self.assertEqual(got[0].fingerprint, fp_bot)
        self.assertEqual((got[1].sha, got[1].key), (SHA, "e" * 64))
        self.assertIsNone(got[1].fingerprint)

    def test_FINDINGS_STORE_AC06_marker_above_the_trailing_lines_is_not_read(self) -> None:
        # A file name or model text quoted in the action's own body can hold a
        # marker-like text; only the trailing marker lines count.
        forged = f"<!-- specone-review:summary sha={SHA} key={'d' * 64} -->"
        bodies = [
            f"Changed files: `docs/x{forged}.md`\n\nmore text",
            f"{forged}\nmore text",
            f"text {markers.finding_marker('a' * 64)} text",
        ]
        comments = [comment(n, BOT_ID, BOT, body) for n, body in enumerate(bodies, start=1)]
        self.assertEqual(markers.read_markers(comments, BOT_ID), [])
        tail = comment(9, BOT_ID, BOT, f"text\n\n{markers.finding_marker('a' * 64)}\n{forged}\n")
        got = markers.read_markers([tail], BOT_ID)
        self.assertEqual((got[0].fingerprint, got[0].sha), ("a" * 64, SHA))

    def test_FINDINGS_STORE_AC06_escape_keeps_user_text_from_forming_markers(self) -> None:
        text = markers.escape(f"see <!-- specone-review:fp={'a' * 64} --> @octocat")
        self.assertNotIn("<!--", text)
        self.assertNotIn("-->", text)
        self.assertNotIn("@octocat", text)
        bot_comment = comment(1, BOT_ID, BOT, f"Quoted: {text}")
        self.assertEqual(markers.read_markers([bot_comment], BOT_ID), [])

    def test_FINDINGS_STORE_AC06_rebuild_from_trusted_markers_and_threads(self) -> None:
        fp_open, fp_accepted, fp_waived, fp_user = "1" * 64, "2" * 64, "3" * 64, "4" * 64
        comments = [
            comment(1, BOT_ID, BOT, markers.finding_marker(fp_open)),
            comment(2, BOT_ID, BOT, markers.finding_marker(fp_accepted)),
            comment(3, BOT_ID, BOT, markers.finding_marker(fp_waived)),
            comment(4, 99, "mallory", markers.finding_marker(fp_user)),
            comment(5, BOT_ID, BOT, markers.summary_marker(SHA, "e" * 64)),
        ]
        threads = [
            Thread(fp_accepted, "wendy", ()),
            Thread(fp_waived, None, (Reply("mona", "/specone waive later", "2026-11-29"),)),
            Thread(fp_user, "wendy", ()),
        ]
        got = rebuild_from_markers(
            markers.read_markers(comments, BOT_ID), self.ctx(threads=threads)
        )
        self.assertEqual(
            got.statuses(), {fp_open: "open", fp_accepted: "accepted", fp_waived: "waived"}
        )
        self.assertEqual(got.entries[fp_waived].reason, "later")
        self.assertEqual(got.prs[7].last_reviewed_sha, SHA)
        self.assertEqual(got.prs[7].reuse_key, "e" * 64)


class StoreParseTest(unittest.TestCase):
    def store_json(self, **fields: Any) -> str:
        entry = {
            "fingerprint": "a" * 64,
            "status": "waived",
            "who": "wendy",
            "reason": "beta",
            "sha": SHA,
            "date": DATE,
        }
        entry.update(fields)
        data = {"schema": "specone-review.store/1", "entries": {"a" * 64: entry}, "prs": {}}
        return json.dumps(data)

    def test_FINDINGS_STORE_AC06_valid_store_parses(self) -> None:
        self.assertEqual(Store.from_json(self.store_json()).statuses(), {"a" * 64: "waived"})

    def test_FINDINGS_STORE_AC06_unknown_status_or_non_string_field_is_unreadable(self) -> None:
        cases: dict[str, dict[str, Any]] = {
            "unknown status": {"status": "ignored"},
            "non-string who": {"who": 5},
            "non-string path": {"path": ["x"]},
            "other fingerprint": {"fingerprint": "b" * 64},
        }
        for name, fields in cases.items():
            with self.subTest(name), self.assertRaisesRegex(ReviewError, "not readable"):
                Store.from_json(self.store_json(**fields))
        bad_pr = json.loads(self.store_json())
        bad_pr["prs"] = {"7": {"last_reviewed_sha": 1, "reuse_key": ""}}
        with self.assertRaises(ReviewError):
            Store.from_json(json.dumps(bad_pr))
        with self.assertRaises(ReviewError):
            Store.from_json(json.dumps({"schema": "other/1", "entries": {}, "prs": {}}))


class BrokenRefGitHub(FakeGitHub):
    """A `FakeGitHub` whose state ref cannot be read.

    A refusal, not a server error: a server error that stays ends the run
    before the LLM step (REVIEW-HARDEN-AC02).
    """

    def get_ref(self, ref: str) -> str | None:
        raise GitHubError(403, "refused", rate_limited=False)


class ServerErrorRefGitHub(FakeGitHub):
    """A `FakeGitHub` whose state ref read still meets a server error after its retries."""

    def get_ref(self, ref: str) -> str | None:
        raise GitHubError(502, "bad gateway", rate_limited=False, call="GET git/ref")


class FallbackRunTest(PipelineCase):
    def test_FINDINGS_STORE_AC06_unreadable_ref_uses_markers_and_says_so(self) -> None:
        result = self.run_action(input_env(), github=BrokenRefGitHub())
        self.assertEqual(result.code, 0)
        self.assertIn(NOT_USED_NOTE, result.summary)

    def test_FINDINGS_STORE_AC06_unparseable_store_uses_markers_and_says_so(self) -> None:
        gh = FakeGitHub()
        commit = gh.create_commit(None, STORE_FILE, b"{not json", "broken")
        gh.set_ref(REF, commit, create=True)
        gh.writes.clear()
        result = self.run_action(input_env(), github=gh)
        self.assertEqual(result.code, 0)
        self.assertIn(NOT_USED_NOTE, result.summary)

    def test_FINDINGS_STORE_AC06_store_with_unknown_status_uses_markers(self) -> None:
        gh = FakeGitHub()
        bad = {
            "schema": "specone-review.store/1",
            "entries": {"a" * 64: {"fingerprint": "a" * 64, "status": "ignored", "who": "x",
                                   "reason": "", "sha": SHA, "date": DATE}},
            "prs": {},
        }  # fmt: skip
        commit = gh.create_commit(None, STORE_FILE, json.dumps(bad).encode(), "planted")
        gh.set_ref(REF, commit, create=True)
        gh.writes.clear()
        result = self.run_action(input_env(), tested=False, github=gh)
        self.assertIn(NOT_USED_NOTE, result.summary)
        # An unreadable store is never overwritten; publishing may still write.
        store_writes = [name for name, _ in gh.writes if name in {"create_commit", "set_ref"}]
        self.assertEqual(store_writes, [])

    def test_FINDINGS_STORE_AC06_server_error_that_stays_ends_the_run_as_partial(self) -> None:
        # A read still failing with a server error is not a missing ref: no marker rebuild.
        result = self.run_action(input_env(), github=ServerErrorRefGitHub())
        self.assertNotIn(NOT_USED_NOTE, result.summary)
        self.assertIn("**Partial review:**", result.summary)
        self.assertEqual(result.github.writes, [])
        self.assertEqual(result.llm.requests, [])
        self.assertEqual(result.code, 1)

    def test_FINDINGS_STORE_AC06_readable_store_says_nothing(self) -> None:
        result = self.run_action(input_env(), github=FakeGitHub())
        self.assertNotIn(NOT_USED_NOTE, result.summary)


# --- FINDINGS-STORE-AC07: concurrent writes ------------------------------


class MergeTest(StoreCase):
    def test_FINDINGS_STORE_AC07_precedence_waived_accepted_fixed_open(self) -> None:
        found = ac_finding()
        base = self.recorded(found)
        order = ("open", "fixed", "accepted", "waived")
        for low_index, low in enumerate(order):
            for high in order[low_index + 1 :]:
                ours = with_status(base, found.fingerprint, low, date="2026-12-02")
                theirs = with_status(base, found.fingerprint, high, date="2026-11-01")
                with self.subTest(low=low, high=high):
                    self.assertEqual(merge(ours, theirs).entries[found.fingerprint].status, high)
                    self.assertEqual(merge(theirs, ours).entries[found.fingerprint].status, high)

    def test_FINDINGS_STORE_AC07_same_status_keeps_newest_date(self) -> None:
        found = ac_finding()
        base = self.recorded(found)
        old = with_status(
            base, found.fingerprint, "waived", who="wendy", reason="old", date="2026-11-01"
        )
        new = with_status(
            base, found.fingerprint, "waived", who="mona", reason="new", date="2026-11-30"
        )
        for ours, theirs in ((old, new), (new, old)):
            with self.subTest(ours=ours.entries[found.fingerprint].reason):
                entry = merge(ours, theirs).entries[found.fingerprint]
                self.assertEqual((entry.who, entry.reason), ("mona", "new"))

    def test_FINDINGS_STORE_AC07_merge_keeps_entries_of_both(self) -> None:
        a, b = code_finding(), ac_finding()
        merged = merge(self.recorded(a), self.recorded(b))
        self.assertEqual(set(merged.entries), {a.fingerprint, b.fingerprint})


class ConcurrentSaveTest(StoreCase):
    def test_FINDINGS_STORE_AC07_moved_ref_rereads_merges_and_retries(self) -> None:
        ours_found, theirs_found = code_finding(), ac_finding()
        theirs = with_status(self.recorded(theirs_found), theirs_found.fingerprint, "waived")
        gh = MovingGitHub(moves=1, theirs=theirs)
        repo = StoreRepo(gh, REF)
        self.assertTrue(repo.save(self.recorded(ours_found), None))
        self.assertEqual(gh.ref_updates, 2)
        final = repo.load()[0]
        self.assertEqual(
            final.statuses(), {ours_found.fingerprint: "open", theirs_found.fingerprint: "waived"}
        )

    def test_FINDINGS_STORE_AC07_ref_update_never_forces(self) -> None:
        theirs = self.recorded(ac_finding())
        gh = MovingGitHub(moves=1, theirs=theirs)
        StoreRepo(gh, REF).save(self.recorded(code_finding()), None)
        # Each of our commits is built on the ref as it was read, so it is a fast-forward.
        ours = [
            args for name, args in gh.writes if name == "create_commit" and args[3] != "other run"
        ]
        self.assertEqual(len(ours), 2)
        self.assertIsNone(ours[0][0])
        self.assertEqual(ours[1][0], gh.commits[gh.refs[REF]][0])

    def test_FINDINGS_STORE_AC07_gives_up_after_three_retries(self) -> None:
        theirs = self.recorded(ac_finding())
        gh = MovingGitHub(moves=10, theirs=theirs)
        self.assertFalse(StoreRepo(gh, REF).save(self.recorded(code_finding()), None))
        self.assertEqual(gh.ref_updates, 4)  # the first write and 3 retries
        self.assertEqual(StoreRepo(gh, REF).load()[0], theirs)

    def test_FINDINGS_STORE_AC07_two_runs_ending_together_keep_both(self) -> None:
        gh = FakeGitHub()
        first, second = StoreRepo(gh, REF), StoreRepo(gh, REF)
        start, parent = first.load()
        same_start, same_parent = second.load()
        a, b, shared = code_finding(), ac_finding(), code_finding(path="src/shared.py")
        run_a = with_status(
            next_statuses(start, [a, shared], self.ctx(pr_number=1)), shared.fingerprint, "accepted"
        )
        run_b = next_statuses(same_start, [b, shared], self.ctx(pr_number=2))
        self.assertTrue(first.save(run_a, parent))
        self.assertTrue(second.save(run_b, same_parent))
        final = StoreRepo(gh, REF).load()[0]
        self.assertEqual(
            final.statuses(),
            {a.fingerprint: "open", b.fingerprint: "open", shared.fingerprint: "accepted"},
        )
        self.assertEqual(set(final.prs), {1, 2})


class ThreeWayMergeTest(StoreCase):
    def test_FINDINGS_STORE_AC07_our_reopen_survives_a_write_that_did_not_touch_it(self) -> None:
        found, other = code_finding(), ac_finding()
        base = with_status(self.recorded(found, other), found.fingerprint, "fixed")
        ours = with_status(base, found.fingerprint, "open", date="2026-12-02")
        theirs = with_status(base, other.fingerprint, "waived", who="wendy", reason="ok")
        merged = merge(ours, theirs, base)
        self.assertEqual(merged.entries[found.fingerprint].status, "open")
        self.assertEqual(merged.entries[other.fingerprint].status, "waived")
        # Without the base, the rank rule keeps `fixed` over our reopen.
        self.assertEqual(merge(ours, theirs).entries[found.fingerprint].status, "fixed")

    def test_FINDINGS_STORE_AC07_both_changed_still_uses_the_rank_rule(self) -> None:
        found = code_finding()
        base = with_status(self.recorded(found), found.fingerprint, "fixed")
        ours = with_status(base, found.fingerprint, "open", date="2026-12-02")
        theirs = with_status(base, found.fingerprint, "waived", date="2026-11-01")
        self.assertEqual(merge(ours, theirs, base).entries[found.fingerprint].status, "waived")

    def test_FINDINGS_STORE_AC07_save_retry_merges_three_way(self) -> None:
        found, other = code_finding(), ac_finding()
        base = with_status(self.recorded(found, other), found.fingerprint, "fixed")
        gh = MovingGitHub(moves=1, theirs=with_status(base, other.fingerprint, "waived"))
        seed_store(gh, base)
        repo = StoreRepo(gh, REF)
        loaded, parent = repo.load()
        ours = with_status(loaded, found.fingerprint, "open")
        self.assertTrue(repo.save(ours, parent, base=loaded))
        self.assertEqual(
            repo.load()[0].statuses(), {found.fingerprint: "open", other.fingerprint: "waived"}
        )

    def test_FINDINGS_STORE_AC07_unreadable_store_on_retry_gives_up(self) -> None:
        gh = FakeGitHub()
        repo = StoreRepo(gh, REF)
        seed_store(gh, self.recorded(code_finding()))
        _loaded, parent = repo.load()
        bad = gh.create_commit(gh.refs[REF], STORE_FILE, b"not json", "someone")
        gh.refs[REF] = bad
        self.assertFalse(repo.save(self.recorded(ac_finding()), parent))
        self.assertEqual(gh.refs[REF], bad)


class OtherPullRequestTest(StoreCase):
    def test_FINDINGS_STORE_AC04_other_pull_request_never_marks_it_fixed(self) -> None:
        # An AC-level fingerprint is the same in every pull request: PR 3's open
        # finding is not fixed by PR 7's run, whatever PR 7's tree says.
        found = ac_finding()
        store = self.recorded(found, pr_number=3)
        checked = frozenset({("ac-tested", ac_id("LOGIN", 2))})
        got = next_statuses(store, [], self.ctx(pr_number=7, checked=checked))
        self.assertEqual(got.entries[found.fingerprint].status, "open")
        self.assertEqual(got.entries[found.fingerprint].pr, "3")
        again = next_statuses(store, [], self.ctx(pr_number=3, checked=checked))
        self.assertEqual(again.entries[found.fingerprint].status, "fixed")

    def test_FINDINGS_STORE_AC04_finding_seen_again_moves_to_that_pull_request(self) -> None:
        found = ac_finding()
        got = next_statuses(self.recorded(found, pr_number=3), [found], self.ctx(pr_number=7))
        self.assertEqual(got.entries[found.fingerprint].pr, "7")

    def test_FINDINGS_STORE_AC04_entry_without_pr_is_decided_by_any_run(self) -> None:
        found = ac_finding()
        old = self.recorded(found, pr_number=3)
        entry = dataclasses.replace(old.entries[found.fingerprint], pr="")
        store = Store({found.fingerprint: entry}, {})
        checked = frozenset({("ac-tested", ac_id("LOGIN", 2))})
        got = next_statuses(store, [], self.ctx(pr_number=7, checked=checked))
        self.assertEqual(got.entries[found.fingerprint].status, "fixed")


class AlwaysMovingGitHub(FakeGitHub):
    """A `FakeGitHub` where every update of an existing state ref finds it moved."""

    def set_ref(self, ref: str, sha: str, create: bool) -> bool:
        self.writes.append(("set_ref", (ref, sha, create)))
        return False


class ConcurrentRunTest(PipelineCase):
    def test_FINDINGS_STORE_AC07_failed_retries_noted_in_summary(self) -> None:
        gh = AlwaysMovingGitHub()
        result = self.run_action(input_env(), tested=False, github=gh)
        self.assertIn(NOT_UPDATED_NOTE, result.summary)
        self.assertEqual(sum(name == "set_ref" for name, _ in gh.writes), 4)

    def test_FINDINGS_STORE_AC07_save_server_error_is_noted_not_raised(self) -> None:
        # The review is already posted: the run still writes its summary and outputs.
        gh = FakeGitHub()
        gh.fail("create_commit", 502)
        result = self.run_action(input_env(fail_on="never"), tested=False, github=gh)
        self.assertEqual(result.code, 0)
        self.assertIn(NOT_UPDATED_NOTE, result.summary)
        self.assertIn("findings-count", result.outputs)


if __name__ == "__main__":
    unittest.main()
