"""Tests for DOCS-SITE: the docs site on GitHub Pages, built with MkDocs Material.

Reads `mkdocs.yml`, the docs workflow, the requirements file and the docs as
plain text (no YAML or Markdown library); `mkdocs` never runs here. The
strict build itself runs in the docs workflow.
"""

from __future__ import annotations

import html
import re
import unicodedata
import unittest
from pathlib import Path

from tests.test_ci_tool_check import job_block, steps
from tests.test_smoke_docs import SCHEME, broken_links, link_targets, markdown_files

REPO = Path(__file__).resolve().parents[3]
DOCS = REPO / "docs"
MKDOCS = REPO / "mkdocs.yml"
WORKFLOW = REPO / ".github" / "workflows" / "docs.yml"
CI = REPO / ".github" / "workflows" / "ci.yml"
REQUIREMENTS = DOCS / "requirements.txt"
SITE = "https://visieai.github.io/specone/"
BLOB = "https://github.com/visieai/specone/blob/main/"
CHANGELOG_URL = BLOB + "CHANGELOG.md"
README_URL = "https://github.com/visieai/specone#readme"
SHA_PIN = re.compile(r"^\s*-?\s*uses:\s*([\w.-]+/[\w./-]+)@(\S+)(.*)$", re.MULTILINE)

# DOCS-SITE-TIDY-AC07 amends the DOCS-SITE-AC02 and DOCS-SITE-MORE-AC01 menu list to
# this one: (section, [(label, path)]); a top-level page is a one-entry section.
NAV = [
    ("Home", [("Home", "index.md")]),
    (
        "Get started",
        [
            ("Quick start", "quickstart.md"),
            ("Install", "install.md"),
            ("Concepts", "concepts.md"),
            ("Use cases", "USE_CASES.md"),
        ],
    ),
    (
        "Guide",
        [
            ("Build a feature", "build-a-feature.md"),
            ("Fix a bug", "fix-a-bug.md"),
            ("Existing projects", "existing-project.md"),
            ("Review pull requests", "review-pull-requests.md"),
            ("Project knowledge", "knowledge.md"),
            ("How it works", "guide.md"),
            ("Spec format", "spec-format.md"),
        ],
    ),
    (
        "Reference",
        [
            ("Commands", "commands.md"),
            ("JSON output", "cli-json.md"),
            ("Stability", "contract.md"),
            ("Changelog", CHANGELOG_URL),
        ],
    ),
    (
        "More",
        [
            ("Security", "security.md"),
            ("Troubleshooting", "troubleshooting.md"),
            ("FAQ", "faq.md"),
            ("Comparison", "comparison.md"),
        ],
    ),
]
EXCLUDED_FILES = {
    "README.md",
    "PROGRESS.md",
    "PROJECT_BRIEF.md",
    "ROADMAP.md",
    "pilot-notes.md",
    "requirements.txt",
}
EXCLUDED_DIRS = {"archive", "decisions", "history", "proposals", "research", "review"}


def paragraphs_below_title(text: str) -> list[str]:
    """The parts of a page below its title; the logo (a part of only images) is no paragraph."""
    body = text.split("\n", 1)[1] if text.startswith("#") else text
    parts = re.split(r"\n\s*\n", body)
    return [p for p in parts if re.sub(r"<img\s[^>]*>", "", p).strip()]


def read(path: Path) -> str:
    """Reads a file inside the test, so a missing file fails the test."""
    if not path.is_file():
        raise AssertionError(f"{path.relative_to(REPO)} is missing")
    return path.read_text(encoding="utf-8")


def block(text: str, key: str, indent: int = 0) -> list[str]:
    """Returns the lines indented under `key:` at `indent`, comments dropped."""
    lines = text.splitlines()
    pad = " " * indent
    for i, line in enumerate(lines):
        if re.match(rf"^{pad}{re.escape(key)}:", line):
            body: list[str] = []
            for rest in lines[i + 1 :]:
                if rest.strip() and len(rest) - len(rest.lstrip()) <= indent:
                    break
                if rest.strip() and not rest.lstrip().startswith("#"):
                    body.append(rest)
            return body
    return []


def top_value(text: str, key: str) -> str | None:
    """Returns the value of a top-level `key: value` line, comment dropped."""
    match = re.search(rf"(?m)^{re.escape(key)}:[ \t]*(.*?)\s*(#.*)?$", text)
    return match.group(1).strip().strip("\"'") if match else None


def nav_entries(text: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """Reads `nav:` as (section, [(label, path)]) in order (DOCS-SITE-TIDY-AC07).

    `- T: path` at the top is a one-entry section labeled T; `- T:` starts a
    section whose items are `- Label: path` (or a bare `- path`, labeled "").
    """
    items: list[tuple[str, list[tuple[str, str]]]] = []
    for line in block(text, "nav"):
        top = re.match(r"^  - ([^:]+):\s*(\S*)\s*$", line)
        child = re.match(r"^\s{4,}- (?:([^:]+?):\s+)?(\S+)\s*$", line)
        if top:
            title = top.group(1).strip()
            items.append((title, [(title, top.group(2))] if top.group(2) else []))
        elif child and items:
            items[-1][1].append(((child.group(1) or "").strip(), child.group(2)))
        else:
            raise AssertionError(f"unexpected nav line: {line!r}")
    return items


def nav(text: str) -> list[tuple[str, list[str]]]:
    """Reads `nav:` as (title, [paths]) in order, labels dropped."""
    return [(title, [path for _, path in kids]) for title, kids in nav_entries(text)]


def nav_pages() -> list[str]:
    """The relative page paths of the menu, in order."""
    return [p for _, paths in nav(read(MKDOCS)) for p in paths if not SCHEME.match(p)]


def excluded(path: str) -> bool:
    """True when a docs-relative path is left out by the AC02 `exclude_docs` list."""
    parts = path.split("/")
    return (len(parts) == 1 and parts[0] in EXCLUDED_FILES) or parts[0] in EXCLUDED_DIRS


def slugify(heading: str) -> str:
    """Builds a heading id the way Python-Markdown's `toc` does (MkDocs default)."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)  # link -> its text
    text = re.sub(r"<[^>]+>", "", text.replace("`", "").replace("*", ""))
    text = html.unescape(text)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^\w\s-]", "", text).strip().lower()
    return re.sub(r"[-\s]+", "-", text)


def anchors(path: Path) -> set[str]:
    """Returns the heading ids of a page, with `_1`, `_2` for repeats, fences skipped."""
    ids: set[str] = set()
    fence = None
    for line in read(path).splitlines():
        mark = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if mark:
            fence = None if fence and mark.group(1)[0] == fence else (fence or mark.group(1)[0])
            continue
        heading = re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
        if fence or not heading:
            continue
        base = slug = slugify(heading.group(1))
        n = 0
        while slug in ids:
            n += 1
            slug = f"{base}_{n}"
        ids.add(slug)
    return ids


def link_problems(page: str) -> list[str]:
    """Lists the relative links of a docs page that the strict build rejects.

    A relative link must name a non-excluded file under docs/, and its anchor
    must name a heading of the target page (DOCS-SITE-AC03).
    """
    source = DOCS / page
    problems: list[str] = []
    for target in link_targets(read(source)):
        if SCHEME.match(target.strip()):
            continue
        path, _, anchor = target.strip().partition("#")
        resolved = (source.parent / path).resolve() if path else source.resolve()
        try:
            rel = resolved.relative_to(DOCS.resolve()).as_posix()
        except ValueError:
            problems.append(f"{page}: {target} leaves docs/")
            continue
        if not resolved.is_file() or excluded(rel):
            problems.append(f"{page}: {target} is not a site file")
        elif anchor and rel.endswith(".md") and anchor not in anchors(resolved):
            problems.append(f"{page}: {target} names no heading")
    return problems


class MkdocsConfigTest(unittest.TestCase):
    """DOCS-SITE-AC01: mkdocs.yml builds docs/ with the Material theme."""

    def setUp(self) -> None:
        self.text = read(MKDOCS)

    def test_DOCS_SITE_AC01_site_keys(self) -> None:
        # DOCS-SITE-AC01: site name, URL, repo and docs folder.
        self.assertEqual(top_value(self.text, "site_name"), "specone")
        self.assertEqual(top_value(self.text, "site_url"), SITE)
        self.assertEqual(top_value(self.text, "repo_url"), "https://github.com/visieai/specone")
        self.assertEqual(top_value(self.text, "docs_dir"), "docs")

    def test_DOCS_SITE_AC01_material_theme_toggle_copy_and_no_fonts(self) -> None:
        # DOCS-SITE-AC01: theme name, two palettes that toggle, features, font: false.
        theme = "\n".join(block(self.text, "theme"))
        self.assertRegex(theme, r"(?m)^  name: material\s*$")
        self.assertRegex(theme, r"(?m)^  font: false\s*(#.*)?$")
        palette = "\n".join(block(self.text, "palette", 2))
        entries = re.split(r"(?m)^    - ", palette)[1:]
        self.assertEqual(len(entries), 2, palette)
        schemes = [re.search(r"scheme:\s*(\S+)", e).group(1) for e in entries]  # type: ignore[union-attr]
        self.assertEqual(schemes, ["default", "slate"])
        for entry in entries:
            self.assertRegex(entry, r"toggle:\s*\n\s+icon:")
        features = [ln.strip() for ln in block(self.text, "features", 2)]
        self.assertIn("- content.code.copy", features)
        self.assertIn("- navigation.sections", features)

    def test_DOCS_SITE_AC01_strict_anchors_search_only_and_no_other_host(self) -> None:
        # DOCS-SITE-AC01: anchors warn, only the search plugin, no custom domain.
        validation = "\n".join(block(self.text, "validation"))
        self.assertRegex(validation, r"(?m)^  anchors: warn\s*$")
        self.assertEqual([ln.strip() for ln in block(self.text, "plugins")], ["- search"])
        self.assertFalse((DOCS / "CNAME").exists())
        hosts = set(re.findall(r"https?://([^/\s\"']+)", self.text))
        self.assertLessEqual(hosts, {"visieai.github.io", "github.com"}, hosts)


class MenuTest(unittest.TestCase):
    """DOCS-SITE-AC02: the menu shows the user pages; internal docs are left out."""

    def setUp(self) -> None:
        self.text = read(MKDOCS)

    def test_DOCS_SITE_AC02_menu_order_and_files_exist(self) -> None:
        # DOCS-SITE-AC02: the exact menu, and every relative path is a file in docs/.
        # DOCS-SITE-TIDY-AC07: the menu, labels and paths, is the amended NAV list above.
        self.assertEqual(nav_entries(self.text), NAV)
        for page in nav_pages():
            with self.subTest(page=page):
                self.assertTrue((DOCS / page).is_file())

    def test_DOCS_SITE_AC02_exclude_docs_anchored_list(self) -> None:
        # DOCS-SITE-AC02: anchored patterns, so only the top-level entry matches.
        patterns = {ln.strip() for ln in block(self.text, "exclude_docs")}
        expected = {f"/{f}" for f in EXCLUDED_FILES} | {f"/{d}/" for d in EXCLUDED_DIRS}
        self.assertEqual(patterns, expected)

    def test_DOCS_SITE_AC02_index_is_short_and_links_every_page(self) -> None:
        # DOCS-SITE-AC02: index.md <= 40 non-empty lines. DOCS-SITE-TIDY-AC06 amends
        # "links every other menu page" to: links Quick start, Install, Commands, the
        # pages of the "Choose a task" table and the README; the sidebar lists the rest.
        text = read(DOCS / "index.md")
        self.assertLessEqual(len([ln for ln in text.splitlines() if ln.strip()]), 40)
        targets = {t.split("#")[0] for t in link_targets(text)}
        for page in ("quickstart.md", "install.md", "commands.md"):
            with self.subTest(page=page):
                self.assertIn(page, targets)
        self.assertIn(README_URL, targets | set(link_targets(text)))

    def test_DOCS_SITE_AC02_index_repeats_no_readme_heading(self) -> None:
        # DOCS-SITE-AC02: README.md stays the one source for the overview.
        def headings(t: str) -> set[str]:
            return {ln[3:].strip().lower() for ln in t.splitlines() if ln.startswith("## ")}

        shared = headings(read(DOCS / "index.md")) & headings(read(REPO / "README.md"))
        self.assertEqual(shared, set())


class SiteLinksTest(unittest.TestCase):
    """DOCS-SITE-AC03: site pages have no link the strict build rejects."""

    def test_DOCS_SITE_AC03_relative_links_stay_in_the_site(self) -> None:
        # DOCS-SITE-AC03: a relative link names a non-excluded file under docs/,
        # and its anchor names a heading of the target page.
        problems = [p for page in nav_pages() for p in link_problems(page)]
        self.assertEqual(problems, [])

    def test_DOCS_SITE_AC03_outside_links_are_absolute_github_urls(self) -> None:
        # DOCS-SITE-AC03: the AC's examples became blob/main URLs, anchors kept.
        guide = set(link_targets(read(DOCS / "guide.md")))
        self.assertIn(BLOB + "README.md#quick-start", guide)
        self.assertIn(BLOB + "review/README.md", guide)

    def test_DOCS_SITE_AC03_repo_relative_links_still_resolve(self) -> None:
        # DOCS-SITE-AC03: the SMOKE-DOCS link check still passes for tracked Markdown.
        self.assertEqual(broken_links(REPO, markdown_files(REPO)), [])


class DocsWorkflowTest(unittest.TestCase):
    """DOCS-SITE-AC04: the docs workflow builds on pull requests and deploys from main."""

    def setUp(self) -> None:
        self.text = read(WORKFLOW)

    def test_DOCS_SITE_AC04_triggers(self) -> None:
        # DOCS-SITE-AC04: PR and push to main with the paths, plus workflow_dispatch.
        on = block(self.text, "on")
        joined = "\n".join(on)
        self.assertRegex(joined, r"(?m)^  workflow_dispatch:\s*$")
        for event in ("pull_request", "push"):
            with self.subTest(event=event):
                body = "\n".join(block(joined, event, 2))
                self.assertRegex(body, r"branches:\s*\[main\]")
                paths = {ln.strip()[2:].strip("\"'") for ln in block(body, "paths", 4)}
                self.assertEqual(paths, {"docs/**", "mkdocs.yml", ".github/workflows/docs.yml"})

    def test_DOCS_SITE_AC04_read_only_top_and_build_job(self) -> None:
        # DOCS-SITE-AC04: top-level contents: read only; build installs, builds strict, uploads.
        self.assertEqual([ln.strip() for ln in block(self.text, "permissions")], ["contents: read"])
        items = steps(job_block(self.text, "build"))
        runs = " ".join(" ".join(s) for s in items)
        self.assertIn("pip install --require-hashes -r docs/requirements.txt", runs)
        self.assertIn("mkdocs build --strict", runs)
        upload = [s for s in items if any("actions/upload-pages-artifact@" in k for k in s)]
        self.assertEqual(len(upload), 1)
        self.assertRegex(" ".join(upload[0]), r"path:\s*site/?(\s|$)")

    def test_DOCS_SITE_AC04_deploy_job_only_from_main(self) -> None:
        # DOCS-SITE-AC04: needs build, no PR, main only, Pages permissions and environment.
        deploy = "\n".join(job_block(self.text, "deploy"))
        self.assertRegex(deploy, r"(?m)^    needs: build\s*$")
        cond = re.search(r"(?m)^    if:\s*(.+)$", deploy).group(1)  # type: ignore[union-attr]
        self.assertIn("github.event_name != 'pull_request'", cond)
        self.assertIn("github.ref == 'refs/heads/main'", cond)
        self.assertIn("&&", cond)
        perms = sorted(ln.strip() for ln in block(deploy, "permissions", 4))
        self.assertEqual(perms, ["id-token: write", "pages: write"])
        env = "\n".join(block(deploy, "environment", 4))
        self.assertRegex(env, r"name: github-pages")
        self.assertIn("url: ${{ steps.deployment.outputs.page_url }}", env)
        items = steps(job_block(self.text, "deploy"))
        step = [s for s in items if any("actions/deploy-pages@" in k for k in s)]
        self.assertEqual(len(step), 1)
        self.assertRegex(" ".join(step[0]), r"id: deployment\b")

    def test_DOCS_SITE_AC04_concurrency_never_cancels(self) -> None:
        # DOCS-SITE-AC04: a deploy is never cut off halfway. The group is on
        # the deploy job (review F2): a pull-request build shares no group with
        # a deploy, so it never replaces a waiting deploy from main.
        self.assertEqual(block(self.text, "concurrency"), [], "concurrency is workflow-wide")
        deploy = "\n".join(job_block(self.text, "deploy"))
        conc = [ln.strip() for ln in block(deploy, "concurrency", 4)]
        self.assertEqual(sorted(conc), ["cancel-in-progress: false", "group: pages"])
        self.assertEqual(block("\n".join(job_block(self.text, "build")), "concurrency", 4), [])

    def test_DOCS_SITE_AC04_actions_pinned_like_ci(self) -> None:
        # DOCS-SITE-AC04: 40-char SHAs with # vX.Y.Z; checkout/setup-python as in ci.yml.
        ci = {name: ref for name, ref, _ in SHA_PIN.findall(read(CI))}
        pins = SHA_PIN.findall(self.text)
        self.assertTrue(pins)
        for name, ref, comment in pins:
            with self.subTest(action=name):
                self.assertRegex(ref, r"^[0-9a-f]{40}$")
                self.assertRegex(comment, r"^ # v\d+\.\d+\.\d+$")
                if name in ("actions/checkout", "actions/setup-python"):
                    self.assertEqual(ref, ci[name])
        names = {name for name, _, _ in pins}
        self.assertLessEqual({"actions/checkout", "actions/setup-python"}, names)


class RequirementsTest(unittest.TestCase):
    """DOCS-SITE-AC05: one pinned, hashed requirements file, watched by Dependabot."""

    def test_DOCS_SITE_AC05_every_package_pinned_and_hashed(self) -> None:
        # DOCS-SITE-AC05: == pins, a sha256 per package, the header names spec and date.
        text = read(REQUIREMENTS)
        header = " ".join(ln for ln in text.splitlines() if ln.startswith("#"))
        for word in ("DOCS-SITE", "2026-12-24", "docs workflow"):
            self.assertIn(word, header)
        entries = re.split(r"(?m)^(?=[A-Za-z0-9])", re.sub(r"(?m)^#.*\n", "", text))
        entries = [e for e in entries if e.strip()]
        # One exact version, not a named one: a Dependabot update needs no new approval.
        material = [e.split()[0] for e in entries if re.match(r"mkdocs-material(?![\w.-])", e)]
        self.assertEqual(len(material), 1, material)
        self.assertRegex(material[0], r"^mkdocs-material==\d+(\.\d+)+$")
        for entry in entries:
            with self.subTest(entry=entry.split()[0]):
                self.assertRegex(entry.split()[0], r"^[A-Za-z0-9._-]+==[\w.]+$")
                self.assertRegex(entry, r"--hash=sha256:[0-9a-f]{64}")
        names = {e.split("==")[0].lower() for e in entries}
        self.assertLessEqual({"mkdocs", "pymdown-extensions", "pygments"}, names)

    def test_DOCS_SITE_AC05_no_other_file_installs_mkdocs(self) -> None:
        # DOCS-SITE-AC05: dev requirements, Makefile, pyproject files and ci.yml stay clean.
        files = [REPO / "requirements-dev.txt", REPO / "Makefile", CI]
        files += sorted(p for p in REPO.rglob("pyproject.toml") if ".git" not in p.parts)
        for path in files:
            with self.subTest(file=str(path.relative_to(REPO))):
                self.assertNotIn("mkdocs", read(path).lower())

    def test_DOCS_SITE_AC05_dependabot_watches_docs(self) -> None:
        # DOCS-SITE-AC05: a pip entry for /docs, same schedule and cooldown as the root one.
        text = read(REPO / ".github" / "dependabot.yml")
        pips = [e for e in re.split(r"(?m)^  - ", text)[1:] if "package-ecosystem: pip" in e]
        by_dir = {re.search(r'directory:\s*"([^"]+)"', e).group(1): e for e in pips}  # type: ignore[union-attr]
        self.assertIn("/docs", by_dir)
        self.assertIn("/", by_dir)
        for entry in (by_dir["/"], by_dir["/docs"]):
            self.assertRegex(entry, r"(?m)^      interval: weekly\s*$")
            self.assertRegex(entry, r"(?m)^      default-days: 14\b")


class SiteLinkedTest(unittest.TestCase):
    """DOCS-SITE-AC06: README and docs link to the site; CONTRIBUTING says how to turn Pages on."""

    def test_DOCS_SITE_AC06_readme_and_docs_index_link_the_site(self) -> None:
        # DOCS-SITE-AC06: both READMEs link to the site URL.
        for path in (REPO / "README.md", DOCS / "README.md"):
            with self.subTest(file=str(path.relative_to(REPO))):
                self.assertIn(SITE, link_targets(read(path)))

    def test_DOCS_SITE_AC06_contributing_pages_note(self) -> None:
        # DOCS-SITE-AC06: Pages source once, a manual first run, built from docs/ by docs.yml.
        text = " ".join(read(REPO / "CONTRIBUTING.md").split())
        start = text.find("Maintainer workflow")
        self.assertGreaterEqual(start, 0)
        notes = text[start:]
        self.assertRegex(notes, r"Settings → Pages → Source.{0,40}\"GitHub Actions\"")
        self.assertRegex(notes, r"(?i)once")
        self.assertRegex(notes, r"(?i)by hand.{0,80}first deploy|first deploy.{0,80}by hand")
        self.assertIn(".github/workflows/docs.yml", notes)
        self.assertRegex(notes, r"(?i)never on the site")


if __name__ == "__main__":
    unittest.main()
