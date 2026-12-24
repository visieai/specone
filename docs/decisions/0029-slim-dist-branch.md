# 0029: Projects track a slim `dist` branch when using fspec as a submodule

- Status: accepted; superseded in part by D0060 (the plugin ships only the templates a skill reads)
- Date: 2026-12-01
- Decided by: product owner

## Decision
`make dist` builds a `dist` branch that contains only what a project needs
at run time:

- `plugin/` (CLI under `plugin/cli/` without its tests, skills, agents,
  hooks, templates)
- the root `fspec` launcher
- `.claude-plugin/marketplace.json`, `LICENSE`, `README.md`

No docs, specs, evals, tests, CI files or dev tooling. Projects add it with:

```sh
git submodule add -b dist <fspec-url> tools/fspec
tools/fspec/fspec init
```

Rules:
- The `dist` branch is generated, never edited by hand; each `dist` commit
  names the `main` commit it was built from.
- Building it is local (`make dist`); publishing it (push) is always the
  owner's action, because fspec's tooling never pushes.
- The Claude Code plugin install already copies only `plugin/` (D0028); a
  package (`pipx install fspec`, Phase 3) contains only the package.
- Built in Phase 1 Step 1.4 together with the install paths (D0020).
