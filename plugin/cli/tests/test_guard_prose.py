"""Tests for words the guard reads as text, not as secret file names (spec: GUARD-PROSE).

Every test name carries the AC it covers. The hook runs in process
(`guard.hook_main`) on made-up payloads, with a temporary folder as the
working folder; no command is ever run and no secret file is opened.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from specone import guard as guard_mod
from specone import guard_text
from tests.speed import assert_linear
from tests.test_guard_self import specone_hook
from tests.test_guard_shell import bash, call, host_call, ps, reason

REFUSED = "specone blocks secret files"
GUARDED = "is written only by the specone CLI|is part of the specone guard"
TMP = "/tmp"  # noqa: S108 - only a name in a payload
CLI_BIN = Path(guard_mod.__file__).resolve().parents[2] / "bin"


def value(text: str, before: str = "git commit -m ", delimiter: str = "EOF") -> str:
    """A command with AC04's heredoc value holding `text`."""
    return f"{before}\"$(cat <<'{delimiter}'\n{text}\n{delimiter}\n)\""


def notes(target: str, body: str = "Never commit credentials to the repo.", tail: str = "") -> str:
    return f"cat > {target} <<'EOF'\n{body}\nEOF\n{tail}"


class ProseCase(unittest.TestCase):
    """A temporary working folder and the two verdicts."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(os.path.realpath(folder.name))
        self.cwd = str(self.root)

    def allowed(self, *commands: str) -> None:
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(reason(bash(command, self.cwd)), "")

    def refused(self, *commands: str) -> None:
        for command in commands:
            with self.subTest(command=command):
                self.assertIn(REFUSED, reason(bash(command, self.cwd)))


class PatternAC01Test(ProseCase):
    """GUARD-PROSE-AC01: a search pattern is not a file."""

    def test_GUARD_PROSE_AC01_patterns_are_text(self) -> None:
        self.allowed(
            "grep -rn credentials src",
            "grep -rnE 'credentials|token' src",
            r"grep -rn '\.env' .gitignore",
            "rg -l credentials src",
            "git grep credentials",
            "git log --grep=credentials",
            "git log -S credentials",
            "git log -Gcredentials --oneline -5",
            "git log --grep credentials",
            "grep -rne credentials src",
            "egrep -ecredentials src",
            "grep --regexp=credentials --regexp .env src",
            "git grep -e credentials -- src",
            "grep -n -A 3 credentials src/a.py 2>/dev/null | head -20",
            "rg -rn credentials src",  # `-r` takes `n`: the pattern is the next word
        )

    def test_GUARD_PROSE_AC01_what_the_program_opens_stays_refused(self) -> None:
        self.refused(
            "grep -rn password .env",
            "grep credentials credentials",
            "grep -v .env .env",
            "rg credentials; cat credentials",
            "grep -e x .env",
            "grep .env -e x",
            "grep -- -e .env",
            "grep --color -- -e .env",
            "git grep -e x -- .env",
            "git grep x -e .env",
            "grep -fe .env",
            "grep -rnf .env src/a.py",
            "rg --files .env",
            "rg .env --files",
            "rg --type-list .env",
            "grep -r --include=.env password .",
            "rg -g '.env*' password",
            "git log -S x -- .env",
            "grep password < .env",
            "grep -e < .env .",
            "grep -v \u0663< /dev/null .env",  # not a file number: the shell keeps the word
            "grep -v \u00b2< /dev/null .env",
        )


class FilterAC02Test(ProseCase):
    """GUARD-PROSE-AC02: a jq or yq filter is not a file."""

    def test_GUARD_PROSE_AC02_filters_are_text(self) -> None:
        self.allowed(
            "jq '.credentials' config.json",
            "jq -r .env package.json",
            "yq '.services.app.env' compose.yml",
            "yq .env compose.yml",
            "yq eval -o json '.credentials' compose.yml",
            "yq ea .credentials a.yml",
            "jq --arg a b '.important.env' config.json",
            "yq '.system.env' compose.yml",  # a key, not yq's operator
        )

    def test_GUARD_PROSE_AC02_files_and_loading_filters_stay_refused(self) -> None:
        self.refused(
            "jq . .env",
            "jq -rf .env a.json",
            "jq --slurpfile a .env . b.json",
            "jq --rawfile a .env . b.json",
            "jq -n 'import \"./credentials\" as $c; $c'",
            "jq 'include \"./credentials\" ; .' a.json",
            "yq '.a' .env",
            "yq 'import .env' a.yml",
            "yq 'load(.x) | .env' a.yml",
            "yq '\".env\"' a.yml",
            "yq '.a @ .env' a.yml",
            "yq --expression .env a.yml",
            "yq '.a orload_str .env' a.yml",
        )

    def test_GUARD_PROSE_AC02_yq_word_that_exists_as_a_path_stays_refused(self) -> None:
        (self.root / ".env").mkdir()  # any path of that name counts; no file is needed
        self.refused("yq .env compose.yml", "yq eval .env compose.yml")
        self.assertIn(REFUSED, reason(bash("yq .env compose.yml", "")))  # an unknown folder
        self.allowed("jq .env package.json")


class SelectorAC03Test(ProseCase):
    """GUARD-PROSE-AC03: a test selector is not a file."""

    def test_GUARD_PROSE_AC03_selectors_are_text(self) -> None:
        self.allowed(
            "pytest -k credentials",
            "pytest -k 'not credentials' tests",
            "python -m pytest -qkcredentials tests",
            "python3 -m pytest tests -x -k .env",
            "npx jest -t 'reads credentials'",
            "jest --testNamePattern=credentials src",
            "npx vitest run --testNamePattern .env",
            "vitest -t .env",
        )

    def test_GUARD_PROSE_AC03_files_and_other_values_stay_refused(self) -> None:
        self.refused(
            "pytest -k x .env",
            "pytest -c .env",
            "pytest -k @.env",
            "npx jest --config .env -t x",
            "npx jest -t --config=credentials.json",
            "npx jest -tc=.env",
            "npx jest -tc.env",
            "npx vitest -tc=.env",
            "npx jest credentials",
            "npx jest -t '$X reads .env'",  # older npm hands the words to `sh`
            "npx jest -t 'x\" & type a & rem /.env'",  # or to `cmd.exe`
        )


class MessageAC04Test(ProseCase):
    """GUARD-PROSE-AC04: commit and pull request text is not a file."""

    def test_GUARD_PROSE_AC04_messages_are_text(self) -> None:
        self.allowed(
            "git commit -am 'chore: ignore .env'",
            "git tag -a v1 -m 'docs for config/.env'",
            "gh pr create --title 'credentials' --body 'reads .env'",
            'git add -A && git commit -m "docs: `.env`"'.replace("`", "'"),
            "gh pr merge 5 -s -t .env --subject=credentials",
            "gh issue comment 5 -b 'see .env'",
            "gh release create v1 -t credentials -n .env dist/a.tgz",
            "gh pr create \\\n  --title 'x' \\\n  --body 'reads .env'",
        )

    def test_GUARD_PROSE_AC04_the_heredoc_value_is_text(self) -> None:
        text = "docs: ignore .env\n\nIt also names config/.env and `credentials` (both)."
        self.allowed(
            value(text),
            value(text, "git add -A && git commit -q -m ") + " && git status",
            value("don't commit .env"),
            value("don't commit .env") + " && git status",
            value(text, "gh pr create --title 'credentials' --body ", "BODY_1"),
            value(text, "gh pr create --title 'credentials' --body="),
            'git commit -m "$(cat <<"EOF"\nignore .env\nEOF\n)"',
            value(text, "git commit -am"),
        )

    def test_GUARD_PROSE_AC04_a_value_a_shell_may_end_elsewhere_stays_refused(self) -> None:
        two = " -m 'x)\"' -m '; cat ./credentials #'"
        self.refused(
            value('EOF)"; cat .env #'),
            value('\t EOF)"; cat .env #'),
            value('x)"; cat .env #'),
            value("x) `date` .env"),
            value("x) $HOME .env"),
            value("it's") + two,
            value("x)\" '") + " -m '; cat ./credentials #'",
            value("ignore .env") + value("more", " -m "),
            value("ignore .env") + " -m 'x'",
            value("ignore .env") + "\necho (x)",
            value("E\\\nOF\ncat ./credentials"),  # bash 3.2 joins the lines
            value("EOF\\\n\ncat ./credentials"),
        )

    def test_GUARD_PROSE_AC04_other_substitutions_stay_refused(self) -> None:
        self.refused(
            'git commit -m "$(cat .env)"',
            'gh pr create --body "$(cat .env)"',
            "git commit -m \"$(cat .env <<'EOF'\nx\nEOF\n)\"",
            'git commit -m "$(cat <<EOF\nignore .env\nEOF\n)"',
            "git commit -m $(cat <<'EOF'\nignore .env\nEOF\n)",
            "git commit -m \"$(cat <<-'EOF'\nignore .env\nEOF\n)\"",
            "git commit -m \"$(cat <<'EOF'\nignore .env\nEOF\ncat .env)\"",
            value(".env", "git commit -F "),
            value(".env", "git commit -aF"),
            value(".env", "git commit --message"),
            value(".env", "git commit --file="),
            value(".env", "echo "),
            value(".env", "grep "),
        )

    def test_GUARD_PROSE_AC04_what_these_commands_open_stays_refused(self) -> None:
        self.refused(
            "git commit -F .env",
            "git commit -m x .env",
            "git commit -m x -- -m .env",
            "git commit -t .env",
            "git commit -Sm .env",
            "gh pr create --title x --body-file .env",
            "gh release create v1 .env --notes x",
            "gh issue create --template .env",
            "gh api x -F body=@.env",
            "gh pr create -n .env",  # `-n` is a text only for `gh release`
        )


class NotesAC05Test(ProseCase):
    """GUARD-PROSE-AC05: heredoc notes to any plain path are prose."""

    REPORT = '[{"file": "config/.env", "summary": "a tracked `.env`"}]'

    def launcher(self) -> str:
        folder = self.root / ".specone" / "bin"
        folder.mkdir(parents=True)
        (self.root / ".specone" / "config.toml").write_text("", encoding="utf-8")
        for name in ("specone", "specone.cmd"):
            (folder / name).write_text("", encoding="utf-8")
        return (folder / "specone").as_posix()

    def test_GUARD_PROSE_AC05_absolute_and_quoted_targets(self) -> None:
        self.allowed(
            notes(f"{TMP}/notes.md"),
            notes('"notes.md"'),
            notes("'/srv/my notes'"),
            notes('"/dev/null"'),
            "tee \"/tmp/my notes.md\" <<'EOF'\nNever commit credentials to the repo.\nEOF",
        )
        self.refused(
            notes(".env"),
            notes("/srv/.env"),
            notes(f"{TMP}/.git/hooks/x"),
            notes('"/tmp/$X"'),
            notes('"/tmp/a*"'),
            notes(f"{TMP}/a\\ b"),
            notes('/srv/"a b".md'),
            "cat .env > /tmp/x <<'EOF'\nx\nEOF",
            notes(f"{TMP}/x.sh", "cat .env", "sh /tmp/x.sh"),
        )

    def test_GUARD_PROSE_AC05_a_target_named_cat_or_tee_stays_refused(self) -> None:
        self.refused(*map(notes, ("cat", "bin/tee", f"{TMP}/Cat.md", '"TEE.exe"')))

    def test_GUARD_PROSE_AC05_programs_beside_the_notes(self) -> None:
        self.allowed(
            "mkdir -p out && " + notes("out/notes.md"),
            notes("notes.md", tail="wc -l notes.md"),
            notes("notes.md", tail="git add notes.md"),
            notes('"/tmp/my notes.txt"', tail="ls -l /tmp; wc -l < notes.md"),
        )

    def test_GUARD_PROSE_AC05_other_programs_and_names_stay_refused(self) -> None:
        line = "fsmonitor = cat .env"
        self.refused(
            notes("g/config", line, "git --git-dir=g --work-tree=. add ."),
            notes("config", line, "git add ."),
            notes("/opt/homebrew/etc/gitconfig", line, "git add ."),
            notes("clean.sh", "cat .env", "git add ."),
            *(
                notes(name, "cat .env", "git add .")
                for name in ("config.worktree", "commondir", "HEAD", "wc")
            ),
            *(
                notes("notes.md", "cat .env", tail)
                for tail in (
                    "sh notes.md",
                    "python3 notes.md",
                    "make",
                    "git commit -m x",
                    "git -C . add notes.md",
                    "wc --files0-from=notes.md",
                    "wc --files0-f notes.md",
                    "git add --pathspec-from-file=notes.md",
                    'git add "\\\n--pathspec-from-file=notes.md"',
                    "ls | wc -l",
                    "ls & wc -l",
                )
            ),
            "mkdir -p out | " + notes("notes.md"),
            "wc -l <<'EOF'\nNever commit credentials.\nEOF\n" + notes("notes.md"),
            notes("notes.md", "x") + notes("1", "cat .env", "git add ."),
            notes("notes.md 2>/dev/null", tail="git add notes.md"),
            notes("notes.md", "x") + "tee -- -x.sh <<'EOF'\ncat .env\nEOF\ngit add .",
        )

    def test_GUARD_PROSE_AC05_a_report_for_findings_add(self) -> None:
        launcher = self.launcher()
        tail = f" findings add X --lens security --json <<'EOF'\n{self.REPORT}\nEOF"
        self.allowed(
            "specone" + tail,
            launcher + tail,
            f'"{launcher}"' + tail,
            ".specone/bin/specone" + tail,
            f"'{launcher}.cmd'" + tail,
            f"'{(CLI_BIN / 'specone').as_posix()}'" + tail,
        )
        other = f" state set X blocked --question - <<'EOF'\n{self.REPORT}\nEOF"
        prose = " state set X blocked --question - <<'EOF'\nIt names credentials.\nEOF"
        self.allowed(
            launcher + prose,
            "specone" + tail.replace(" <<", " 2>/dev/null <<"),  # no file is written
            "git commit -F - 2>/dev/null <<'EOF'\nIt names credentials.\nEOF",
        )
        self.refused(
            launcher + other,
            f"cat <<'EOF' | specone findings add X\n{self.REPORT}\nEOF",
            notes(f"{TMP}/notes.md", "see config/.env"),
            "specone findings add .env <<'EOF'\n[]\nEOF",
        )

    def test_GUARD_PROSE_AC05_another_specone_stays_refused(self) -> None:
        self.launcher()
        other = self.root / "tools" / "specone"
        other.parent.mkdir()
        other.write_text("", encoding="utf-8")
        tail = " findings add X <<'EOF'\nIt names credentials.\nEOF"
        self.refused(
            other.as_posix() + tail,
            "/nowhere/.specone/bin/specone" + tail,
            "cd tools && .specone/bin/specone" + tail,
        )

    def test_GUARD_PROSE_AC05_a_linked_launcher_stays_refused(self) -> None:
        launcher = Path(self.launcher())
        real = self.root / "real"
        launcher.rename(real)
        try:
            launcher.symlink_to(CLI_BIN / "specone")
        except (OSError, NotImplementedError):
            self.skipTest("this system makes no links")
        self.refused(f"{launcher.as_posix()} findings add X <<'EOF'\nIt names credentials.\nEOF")


class UnclearAC06Test(ProseCase):
    """GUARD-PROSE-AC06: when in doubt, the guard checks every word."""

    UNCLEAR = (
        "echo x | xargs grep credentials",
        "grep -o '.env' .gitignore | xargs cat",
        "grep -o '.env' .gitignore | yq 'load_str(.)'",
        "grep -o '.env' .gitignore | yq 'load_str .'",  # yq needs no parenthesis
        "grep -ho 'cat .env' notes.md | sh",
        "grep -oz '.env' .gitignore | sort --files0-f=-",
        "jq -nr '\".env\"' | git log -p --stdin",
        "grep -ho 'import \"./credentials\" as $c; $c' notes.md | jq -nf /dev/stdin",
        "grep -ho '\"./credentials\"' notes.md | jq modulemeta",
        "jq -nr '\"cat .env\"' > .husky/pre-commit && git commit -m x",
        "jq -nr '\"cat .env\"' 1<> .husky/pre-commit && git commit -m x",
        "grep -c x a.py # -e '\ncat ./credentials #'",
        "cat $(grep -o '.env' .gitignore)",
        "grep x {a,.env}",
        "grep --context 3 credentials src",
        "cd sub && grep credentials .",
        "sudo grep credentials src",
        'bash -c "cat .env"',
        "npx -c 'cat .env' jest",
        "grep --unknown credentials src",
        "git -c alias.log=x log -S credentials",
        # one row per other condition of the AC
        "grep .en* src/a.py",
        'grep "credentials$X" src',
        r"grep credentials\.json src",
        "grep credentials src > out.txt",
        "grep credentials src >| out.txt",
        "grep credentials src &> out.txt",
        "grep credentials src 2>&1 >&out",
        "grep credentials src | sort -o src/a.py",
        "grep credentials src | sort --compress-program=x",
        "grep credentials src | uniq - src/a.py",
        "grep credentials src | tee",
        "git grep -Oless credentials",
        "yq -i .env a.yml",
        "yq .env a.yml --split-exp-file x",
        "FOO=1 grep credentials src",
        "/usr/bin/grep credentials src",
        "Grep credentials src",
        "'grep' credentials src",
        "(grep credentials src)",
        "{ grep credentials src; }",
        "grep credentials src\r\n",
        "grep credentials 'src",
        "grep -A -e credentials src",
        "grep credentials * src",  # `*` may become `-f<file>`
        "grep --regex credentials src",
        "gh pr view 5 --title credentials",
        "< src/a.py; grep credentials src",
        'echo "$HOME"; grep credentials src',
        "cat <<'EOF'; grep credentials src\nx\nEOF",
        "pytest -k credentials @args.txt",
        # a line that goes on, and a digit that is not ASCII, near a redirect
        "grep < \\\n .env .",
        "jq -R < \\\n .env .",
        "grep x a <\\\n< credentials",
        "grep -r --include 0\\\n< /dev/null .env . .",
        "jq -nr '\".env\"' >&\u0663",
        "grep -v ^x/credentials",  # zsh may read `^` as a glob
        # a word that the shell turns into an option
        'grep .env "\\\n-e."',
        'rg "-g\\\n" .env .',
        'pytest -k .env "\\\n@args.txt"',
        "mkdir ./-g; rg -g* .env .",
        "rg -lg?x .env .",
        "grep .env ,#-e.",  # zsh: no comma or more, then `-e.`
        "grep -v <->/dev/null .env",  # zsh: a glob for a number
        "grep -v x<1-5>/dev/null .env",
        # an option after the pattern of `git grep`, and escaped shell characters
        "git grep .env -e x",
        "git grep credentials src -Oless",
        r"grep credentials src/\$x",
        r"grep credentials a\(b\)",
        'echo "\\$HOME"; grep credentials src',
        # text that git keeps in a file, and a program that may run it
        "git commit -m '// .env' && vitest run --config .git/COMMIT_EDITMSG",
        "git commit -m '.env' && yq .git/COMMIT_EDITMSG a.yml",
    )

    def test_GUARD_PROSE_AC06_an_unclear_call_stays_refused(self) -> None:
        self.refused(*self.UNCLEAR)

    def test_GUARD_PROSE_AC06_an_unclear_call_gets_the_verdict_it_had(self) -> None:
        """Differential: with and without the parser, each unclear call reads the same."""
        shapes = [*self.UNCLEAR, *(c.replace("credentials", "tokens") for c in self.UNCLEAR)]
        for command in (*shapes, "make test", "grep x $HOME", "cat a | sh"):
            with self.subTest(command=command):
                self.assertIsNone(guard_text.without_text(command, self.cwd, 64_000))
                now = reason(bash(command, self.cwd))
                with mock.patch.object(guard_text, "without_text", return_value=None):
                    self.assertEqual(now, reason(bash(command, self.cwd)))

    def test_GUARD_PROSE_AC06_only_the_text_word_goes(self) -> None:
        """What is left of a clear call: every other word, also an equal one, as written."""
        for command, rest in (
            ("grep -v .env .env", "grep -v x .env"),
            ("git log --grep='a b' -S .env -- c", "git log --grep=x -S x -- c"),
            (value("a\nb", "gh pr create --body=") + " && ls", "gh pr create --body=x && ls"),
        ):
            with self.subTest(command=command):
                self.assertEqual(guard_text.without_text(command, self.cwd, 64_000), rest)
        self.assertIsNone(guard_text.without_text("grep .env src", self.cwd, 5))

    def test_GUARD_PROSE_AC06_powershell_nested_strings_and_search_tools(self) -> None:
        for data in (
            ps("grep -rn credentials src"),
            ps("git commit -m 'ignore .env'"),
            bash("bash -c 'grep credentials src'", self.cwd),
            bash("echo 'grep credentials src' | sh", self.cwd),
            call("Grep", self.cwd, pattern="x", path=".env"),
            call("Glob", self.cwd, pattern=".env"),
        ):
            with self.subTest(data=data):
                self.assertIn(REFUSED, reason(data))

    def test_GUARD_PROSE_AC06_the_other_checks_read_the_whole_call(self) -> None:
        human = reason(bash("grep -e x a; specone approve X", self.cwd))
        self.assertIn("is a human-only command", human)
        both = "gh pr review 5 --approve --body 'reads .env'"
        self.assertIn("is a human-only command", reason(bash(both, self.cwd)))

    def test_GUARD_PROSE_AC06_a_long_call_is_decided_fast(self) -> None:
        def patterns(size: int) -> dict[str, Any]:
            return bash(("grep -e credentials a;" * size)[: 22 * size], self.cwd)

        def message(size: int) -> dict[str, Any]:
            return bash(value("ignore .env (now)\n" * size), self.cwd)

        def launchers(size: int) -> dict[str, Any]:
            return bash(notes("notes.md", tail="/a/specone;" * size), self.cwd)

        def many(size: int) -> dict[str, Any]:
            return bash("grep -e x a;" * size, self.cwd)

        # Growth, not a fixed time: a time limit would measure the CI machine (RC-01).
        for shape, size in ((patterns, 725), (message, 875), (launchers, 1400), (many, 1325)):
            with self.subTest(shape=shape.__name__):
                large = shape(4 * size)
                self.assertGreater(len(large["tool_input"]["command"]), 60_000)
                if shape is launchers:
                    self.assertIn(REFUSED, reason(large))
                else:
                    self.assertEqual(reason(large), "")
                assert_linear(self, reason, shape, size)


def python(body: str, program: str = "python3 -", delimiter: str = "'EOF'") -> str:
    """A Python heredoc as the whole call."""
    return f"{program} <<{delimiter}\n{body}\nEOF"


class StarAC08Test(ProseCase):
    """GUARD-PROSE-AC08: a star before a name in Python code or arithmetic."""

    def test_GUARD_PROSE_AC08_python_code_and_arithmetic_are_allowed(self) -> None:
        code = "def f(*args, **k):\n    first, *x = args\n    return f(*s)"
        self.allowed(
            python(code),
            python(code, "python3"),
            python(code, "python"),
            python(code, "python -", '"EOF"') + "\n",
            python(code + "\nprint('a', \"b\")"),
            "echo $((a *x))",
            'echo "$((a *x)) items"',
            "n=$((n **k)); echo $((2 *s % 3))",
        )

    def test_GUARD_PROSE_AC08_wildcards_stay_refused(self) -> None:
        star = "cat *m"
        self.refused(
            star,
            "ls src/*s",
            "find . -name '*s'",
            "bash -c 'cat *m'",
            "echo $((a)) *m",
            "echo $((cat *m) )",
            "echo $( (cat *m) )",
            python(star, "bash"),
            python(star, "pwsh -Command -"),
            f"cat <<'EOF' | sh\n{star}\nEOF",
            python(star, "python3 -c 'import os,sys; os.system(sys.stdin.read())'"),
            python(star, "cat > /tmp/t.c") + "\nsh /tmp/t.c",
        )

    def test_GUARD_PROSE_AC08_python_text_stays_refused(self) -> None:
        self.refused(
            python("glob.glob('*m')"),
            python("os.system('cat *m')"),
            python("os.system(f'{'cat *m'}')"),
            python('os.system("""\ncat *m\n""")'),
            python("# don't\nx = f(*s)"),
            python("x = 1 + \\\n  f(*s)"),
            python("f(*s) or 'a'"),
            python("def f(*args):\n    open('.env')"),
            python("f(*credentials)"),
            python("f(*s)\n.env"),
        )

    def test_GUARD_PROSE_AC08_any_other_call_is_checked_as_before(self) -> None:
        code = "f(*s)"
        self.refused(
            python(code, "python3 -i -"),
            python(code, "python3 run.py"),
            python(code, "PATH=/tmp/b python3 -"),
            python(code, "cd src && python3 -"),
            python(code, "python3 - > out.txt"),
            python(code, delimiter="EOF"),
            python(code, delimiter="-'EOF'"),
            python(code) + "\nls",
            python(code) + "\n" + python(code),
            python(code).replace("\n", "\r\n"),
            python(code).removesuffix("EOF") + "EOF ",
            f"python3 - <<'EOF'\n{code}\nEOF\ncat *m\nEOF",
            python("$((cat *m))", "pwsh -Command -"),
            "echo $((a[1] *m))",
            "echo $((a *m | 1))",
        )
        self.assertIn(REFUSED, reason(ps("echo $((a *m))")))

    def test_GUARD_PROSE_AC08_text_for_another_program_is_not_arithmetic(self) -> None:
        # Today's check lets a quoted text with a space pass, so the verdict
        # does not show the rule: the function must leave these calls whole.
        for command in (
            "pwsh -c '$((cat *m))'",
            'pwsh -c "\\$((cat *m))"',
            "pwsh -c \"$(echo '$((cat *m))')\"",
            "pwsh -c \"`echo '$((cat *m))'`\"",
            "# don't\npwsh -c '$((cat *m))'",
            "echo $'\\'$((cat *m))'",
            python("$((cat *m))", "pwsh -Command -"),
        ):
            with self.subTest(command=command):
                without_stars = getattr(guard_text, "without_stars", lambda *_: "missing")
                self.assertEqual(without_stars(command, 64_000), command)

    def test_GUARD_PROSE_AC08_a_dropped_star_never_ends_the_heredoc(self) -> None:
        # Review: `*EOF` without its star would be the delimiter, and the guard
        # would no longer read the lines after it as the body.
        for line in ("*EOF", "  **EOF", "*EOF  "):
            self.refused(python(f"EOF = [1]\nprint(\n{line}\n)\nos.system('cat .env now')"))

    def test_GUARD_PROSE_AC08_a_joined_line_hides_no_heredoc(self) -> None:
        # Review: the shell joins `<\` and `<` to `<<`, so the body goes to pwsh.
        self.refused(
            "pwsh -Command - <\\\n<'EOF'\n$((cat *m))\nEOF",
            "echo $((a *x)) \\\n *m",
        )
        command = "pwsh -c $\\\n'\\'$((cat *m))'"
        self.assertEqual(guard_text.without_stars(command, 64_000), command)

    def test_GUARD_PROSE_AC08_only_a_star_before_a_name_goes(self) -> None:
        self.refused("echo $((a *2))", "echo $((i* 2))")
        self.assertEqual(
            guard_text.without_stars("echo $((a *x * 3 *2))", 64_000), "echo $((a x * 3 *2))"
        )

    def test_GUARD_PROSE_AC08_a_long_call_is_decided_fast(self) -> None:
        def code(size: int) -> dict[str, Any]:
            return bash(python("f(*s)\n" * (size // 6)), self.cwd)

        def sums(size: int) -> dict[str, Any]:
            return bash("echo " + "$((a *x)) " * (size // 10), self.cwd)

        for shape in (code, sums):
            with self.subTest(shape=shape.__name__):
                assert_linear(self, reason, shape, 15_000)


class TouchAC07Test(ProseCase):
    """GUARD-PROSE-AC07: `touch` on a guarded file is refused."""

    FORMS = (
        "touch .specone/bin/json.py",
        "touch .specone/bin",
        "touch specs/features/x/state.json",
        "touch .github/hooks/specone.json",
        "touch -c .SpecOne/BIN/json.py",
        "touch .specone/b?n/json.py",
        "touch .specone/bin/{a,b}.py",
        "cd .specone && touch bin/json.py",
        "touch -- .specone/bin/json.py",
        "sudo touch .specone/bin/json.py",
        "env touch -t 202601010000 specs/features/x/review.sarif",
        "touch -d now .specone/bin/json.py",
        "touch src/a.py -r .specone/bin/json.py",  # BSD reads no option after a file
        "touch -dr .specone/bin/json.py",  # `r` is the date
    )

    def test_GUARD_PROSE_AC07_guarded_files_are_refused_on_every_host(self) -> None:
        for command in self.FORMS:
            with self.subTest(command=command):
                self.assertRegex(reason(bash(command, self.cwd)), GUARDED)
        for host in ("codex", "copilot", "gemini"):
            with self.subTest(host=host):
                self.assertRegex(reason(host_call(host, self.FORMS[0]), host), GUARDED)
        self.assertRegex(reason(ps(r"touch .specone\bin\json.py")), GUARDED)

    def test_GUARD_PROSE_AC07_a_link_and_a_shared_hook_file(self) -> None:
        folder = self.root / ".codex"
        folder.mkdir()
        self.assertEqual(reason(bash("touch .codex/hooks.json", self.cwd)), "")
        text = json.dumps({"hooks": {"PreToolUse": [specone_hook("codex")]}})
        (folder / "hooks.json").write_text(text, encoding="utf-8")
        self.assertIn("hook", reason(bash("touch .codex/hooks.json", self.cwd)))
        self.assertEqual(reason(bash("touch .codex", self.cwd)), "")
        try:
            (self.root / "tools").symlink_to(self.root / ".specone" / "bin")
        except (OSError, NotImplementedError):
            self.skipTest("this system makes no links")
        self.assertRegex(reason(bash("touch tools/json.py", self.cwd)), GUARDED)

    def test_GUARD_PROSE_AC07_other_files_are_allowed(self) -> None:
        (self.root / ".specone" / "bin").mkdir(parents=True)
        self.allowed(
            "touch src/a.py",
            "touch specs/features/x/spec.md",
            "touch -r .specone/bin/specone src/a.py",
            "touch --reference=.specone/bin/specone src/a.py",
            "touch --reference .specone/bin/specone src/a.py",
            "touch .specone",
            "touch .github/hooks",
        )


if __name__ == "__main__":
    unittest.main()
