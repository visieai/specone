# 0007: Distribute as a git submodule first, a package later

- Status: accepted; partly superseded by 0020 (plugin install from the
  marketplace, no submodule needed), 0028 (CLI inside `plugin/`, root
  `./fspec` launcher) and 0029 (submodules track the slim `-b dist` branch)
- Date: 2026-11-30
- Decided by: product owner

## Decision
Until fspec is stable, projects add this repository as a git submodule (for
example at `tools/fspec`) and install the Claude Code plugin from the
submodule's marketplace file. Once stable, the CLI is published as a
package.

`fspec init` writes a small launcher at `.fspec/bin/fspec` in the project.
Skills always call that launcher, so they work the same whether the CLI comes
from a submodule or, later, from an installed package.
