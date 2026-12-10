# Proposal: easy to use on every platform (Step 1.4)

Status: accepted in part (2026-12-01); each item below says whether it was
accepted, deferred or rejected:
- "want simple"; "for now submodule for others simple way". Sharing with
  others uses the git submodule on the slim `dist` branch (D0029) for now.
- Item 2 (portable launcher) is needed for that and is approved with it.
- Item 6 (uv/pipx install, setuptools build backend) is deferred: no new
  dependency now.
- Items 1, 3, 4 and 5: Accepted 2026-12-01, text changed (owner: "accept
  recommendations"): item 1 and items 3-4 in INSTALL-ANY-TOOL Constraints
  (Windows `specone.cmd` and a Windows CI job; more tools after a docs check;
  README tool table), item 5 in ROADMAP Step 1.7. Items 1, 3 and 4: Accepted 2026-12-01, built (`specone.cmd`, Windows CI job, windsurf/cline/opencode/zed in `--tools`, README tool table); item 5 later (Step 1.7).
- Source: this machine's path for now; the GitHub URL comes later.

Owner decision D0042 (2026-12-04): remove the repository-root Windows
`specone.cmd`; the init-generated project-local `.specone/bin/specone.cmd`
remains.

Owner direction (2026-12-01): "make sure all platform can easy to use it".
The approved ACs already cover Claude Code (PLUGIN-BASE) and Codex, Cursor,
Gemini and Copilot (INSTALL-ANY-TOOL-AC02). These items go beyond them and
need the owner's yes before any AC changes (D0034).

1. **Windows.** The root `./specone` launcher is a POSIX shell script. Add
   `specone.cmd` (or document `python -m specone`) so Windows users run the
   same commands. Add a Windows job to CI.
2. **Portable launcher.** `.specone/bin/specone` written by `specone init` uses an
   absolute path (`MODE = "absolute"`), so it works only on the machine that
   ran init. Default to a repo-relative path when specone is a submodule, so
   teammates and CI work after `git clone --recursive`.
3. **More agent tools via AGENTS.md.** Windsurf, Cline, OpenCode, Aider and
   Zed read `AGENTS.md` or a rules file. Add them to `specone init --tools`
   where they have a documented skills or rules folder, otherwise rely on
   `AGENTS.md`; list support levels in the README.
4. **One-page "use specone with <tool>" table** in the README: install line,
   where skills go, how to start, per tool.
5. **End-to-end check per tool** in Step 1.7 evals: init, write a spec,
   validate, for each supported tool (scripted where the tool has a CLI).
6. **Standard install as the primary path (amends D0029/D0020).** Most
   comparable tools install the CLI with one line from git or a registry
   (Spec Kit: `uvx --from git+https://github.com/github/spec-kit.git specify
   init`) and copy skills with an init command; submodules are a minority
   path. Proposed order in the README:
   1. `uv tool install git+<specone-url>@vX.Y.Z` (or `pipx install …`), then
      `specone init --tools claude,codex,cursor`; puts `specone` on PATH, so no
      absolute launcher path (item 2).
   2. Claude Code: plugin marketplace (D0028).
   3. Optional: submodule on the slim `dist` branch (D0029, unchanged).
   Needs: a build backend in `plugin/cli/pyproject.toml` (setuptools,
   build-time only; same approval specone-review waits on), and version tags
   (pushed by the owner).
