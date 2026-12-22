# 0039: Install with uv (or pipx) from git; setuptools builds the package

- Status: accepted; changes D0007 (build backend chosen at publish time);
  item 5 (PyPI later) is overridden by D0049 (specone is not published on PyPI)
- Date: 2026-12-02
- Decided by: product owner ("well do that", after the lead recommended
  `uv tool install` from git first, pipx second, setuptools as the build
  backend; motivation: simple, standard, faster development)

## Decision
1. The default install is one command, no PyPI needed while the repo is
   private:
   `uv tool install "git+https://github.com/visieai/specone.git#subdirectory=plugin/cli"`.
   `pipx install` with the same URL is the documented alternative. A tag
   pins a version (`...specone.git@v0.1.0#subdirectory=plugin/cli`).
2. `plugin/cli/pyproject.toml` gets a PEP 517 `[build-system]` with
   setuptools. setuptools is a build-time tool only: specone keeps no
   runtime dependencies (D0001, D0003).
3. The package includes its templates and starter knowledge files, and has
   its own README inside `plugin/cli`.
4. The git submodule on the `dist` branch stays, for teams that want the
   version pinned inside their project.
5. Publishing to PyPI (`uv tool install specone`) waits until the repo goes
   public and needs the owner's approval.
