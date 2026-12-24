"""Tests for the third guard round of the v0.32 final audit (HUMAN-ONLY, SECRET-GUARD).

Every test name carries the AC it covers. The hook runs in process on a
small project in a temporary folder (a config, one spec with its proof file).
"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path

STATE = "specs/features/login/state.json"


class Project(unittest.TestCase):
    """A temporary project: `.specone/config.toml`, one spec, ordinary folders."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        spec = self.root / "specs/features/login"
        spec.mkdir(parents=True)
        (spec / "spec.md").write_text("# s\n")
        (spec / "state.json").write_text("{}\n")
        (self.root / ".specone").mkdir()
        (self.root / ".specone/config.toml").write_text('[project]\nname = "p"\n')
        for name in ("src/app", "build", "dist", "docs"):
            (self.root / name).mkdir(parents=True)

    def reason(self, command: str) -> str:
        from specone.guard import hook_main

        data = {
            "hook_event_name": "PreToolUse",
            "cwd": str(self.root),
            "tool_name": "Bash",
            "tool_input": {"command": command},
        }
        out = io.StringIO()
        self.assertEqual(hook_main(io.StringIO(json.dumps(data)), out), 0)
        text = out.getvalue()
        return json.loads(text)["hookSpecificOutput"]["permissionDecisionReason"] if text else ""

    def refused(self, commands: list[str], word: str) -> None:
        for command in commands:
            self.assertIn(word, self.reason(command), command)

    def allowed(self, commands: list[str]) -> None:
        for command in commands:
            self.assertEqual(self.reason(command), "", command)


class FalsePositiveTest(Project):
    """Everyday commands near the changed code stay allowed."""

    def test_HUMAN_ONLY_AC02_force_after_double_dash_belongs_to_the_inner_command(self) -> None:
        self.allowed(
            [
                "specone testrun LOGIN --phase green -- npm test -- --force",
                "specone testrun LOGIN --kind red -- pip install --force-reinstall x",
                "specone testrun LOGIN --kind green -- make test 2>&1",
            ]
        )
        self.refused(["specone testrun LOGIN --force -- npm test"], "--force")

    def test_SECRET_GUARD_AC03_star_globs_at_the_root_are_allowed(self) -> None:
        self.allowed(["rm -rf ./*", "rm *", "mv * build/", "rm -rf **", "cp -r * dist/"])
        self.assertIn("[secrets]", self.reason("rm -rf .*"))
        self.assertIn("[secrets]", self.reason("rm -rf .spec*"))

    def test_HUMAN_ONLY_AC02_double_star_globs_are_allowed(self) -> None:
        self.allowed(
            [
                "rm -f src/**/*.json",
                "sed -i '' s/a/b/ **/*.toml",
                "rm -rf tests/**/__pycache__",
                "sed -i 's/a/b/' src/**/*.json docs/*.md",
            ]
        )
        self.refused(["rm -f specs/**/*.json", "rm -f spec?/*/*/state.json"], "holds the approval")

    def test_HUMAN_ONLY_AC02_everyday_commands_are_allowed(self) -> None:
        self.allowed(
            [
                "make test 2>&1 | tail -5",
                "npm test >&2",
                "if [ -f dist/x ]; then rm dist/x; fi",
                "for f in src/*.py; do echo $f; done",
                "{ echo a; echo b; } > build/out.txt",
                "! grep -q x docs/a.md",
                "echo a#b c # specone approve LOGIN",
                "echo done # then cp x " + STATE,
                "cat <<<'specone approve LOGIN'",
                "echo $((1<<3))",
                "cd -- src && rm -f state.json",
                "cat <<'EOF'\n$(specone approve LOGIN)\nEOF",
                "git commit -m \"$(cat <<'EOF'\n"
                "fix: the owner runs specone approve; it's theirs\nEOF\n)\"",
                "cat <<EOF > build/notes.md\nOwner: run specone approve LOGIN\nEOF",
                'echo "$(pwd)/build/state.json" > build/x && cp a $(pwd)/build/state.json',
            ]
        )


class FdRedirectTest(Project):
    """HUMAN-ONLY-AC01: a `2>&1` or `>&2` does not split the command."""

    def test_HUMAN_ONLY_AC01_fd_dup_redirects_do_not_split(self) -> None:
        self.refused(
            ["specone 2>&1 approve LOGIN", "specone >&2 approve LOGIN", "specone 1<&0 approve X"],
            "`approve`",
        )
        self.refused(["specone state set LOGIN done 2>&1 --force"], "`--force`")


class HeredocTest(Project):
    """HUMAN-ONLY-AC01: only a real heredoc hides its body; bash runs `$(...)` in unquoted ones."""

    def test_HUMAN_ONLY_AC01_non_heredocs_do_not_hide_later_lines(self) -> None:
        self.refused(
            [
                "cat <<<x\nspecone approve LOGIN",
                "echo '<<EOF'\nspecone approve LOGIN\nEOF",
                'echo "<<EOF"\nspecone approve LOGIN\nEOF',
                "echo x # <<EOF\nspecone approve LOGIN\nEOF",
                "echo $((1<<X))\nspecone approve LOGIN\nX",
                "echo \\<<EOF\nspecone approve LOGIN\nEOF",
                "cat <<EOF-1\nx\nEOF-1\nspecone approve LOGIN",
                "cat <<EOF.x\nx\nEOF.x\nspecone approve LOGIN",
                'cat <<E"O"F\nx\nEOF\nspecone approve LOGIN',
            ],
            "`approve`",
        )

    def test_HUMAN_ONLY_AC01_unquoted_heredoc_substitutions_are_checked(self) -> None:
        self.refused(
            [
                "cat <<EOF\n$(specone approve LOGIN)\nEOF",
                "cat <<EOF\n`specone approve LOGIN`\nEOF",
                "cat <<-EOF\n\t$(specone approve LOGIN)\n\tEOF",
                "cat <<'A' <<B\nx\nA\n$(specone approve LOGIN)\nB",
                "cat <<EOF\nit's $(specone approve LOGIN)\nEOF",
            ],
            "`approve`",
        )

    def test_HUMAN_ONLY_AC06_unquoted_heredoc_substitution_write_is_refused(self) -> None:
        self.refused([f"cat <<EOF\n$(echo x > {STATE})\nEOF"], "state.json")


class CommentTest(Project):
    """HUMAN-ONLY-AC01, AC06: a `#` inside a word is not a comment."""

    def test_HUMAN_ONLY_AC01_hash_inside_a_word_is_not_a_comment(self) -> None:
        self.refused(["X=a#b specone approve LOGIN"], "`approve`")

    def test_HUMAN_ONLY_AC06_hash_inside_a_word_does_not_hide_a_write(self) -> None:
        self.refused([f"echo a#b > {STATE}"], "state.json")


class KeywordTest(Project):
    """HUMAN-ONLY-AC06: a write after a shell keyword or grouping is found."""

    def test_HUMAN_ONLY_AC06_writes_after_keywords_are_refused(self) -> None:
        self.refused(
            [
                f"if true; then cp x {STATE}; fi",
                f"{{ rm {STATE}; }}",
                f"! rm {STATE}",
                f"for f in a; do tee {STATE}; done",
                f"while false; do mv x {STATE}; done",
                f"if true; then :; else rm -f {STATE}; fi",
            ],
            "state.json",
        )

    def test_HUMAN_ONLY_AC01_force_after_keywords_is_refused(self) -> None:
        self.refused(["if true; then specone state set LOGIN done --force; fi"], "`--force`")


class FolderChangeTest(Project):
    """HUMAN-ONLY-AC06: `cd --`, `cd -P` and `builtin cd` are followed; `$(pwd)` is the folder."""

    def test_HUMAN_ONLY_AC06_cd_forms_are_followed(self) -> None:
        self.refused(
            [
                "cd -- specs/features/login && rm -f state.json",
                "cd -P specs/features/login && rm -f state.json",
                "builtin cd specs/features/login && rm -f state.json",
            ],
            "state.json",
        )

    def test_HUMAN_ONLY_AC06_unquoted_pwd_target_is_refused(self) -> None:
        self.refused(
            [f"echo x > $(pwd)/{STATE}", f"cp a `pwd`/{STATE}", f'echo x > "$(pwd)"/{STATE}'],
            "state.json",
        )


if __name__ == "__main__":
    unittest.main()
