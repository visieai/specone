# 0020: Zero-friction install: one plugin install, or pull it into the repo

- Status: accepted (requirement); exact mechanics verified against official
  docs in Step 1.4; item 6 resolved by 0028; the "Pull into the repo" command
  partly superseded by 0029 (`git submodule add -b dist ...`)
- Date: 2026-11-30
- Decided by: product owner ("easy to use as plugins or skills; people just
  install or pull this into their repo")

## Decision
1. **Target:** from nothing to the first `/fspec:spec` in under 5 minutes and
   at most 3 commands. The only prerequisite is Python 3.11+ (D0001). This is
   tested by an eval in Step 1.4.
2. **No separate CLI install.** The CLI ships inside the plugin / skills
   bundle, so installing the plugin or pulling the repo also brings the CLI.
   `fspec init` writes `.fspec/bin/fspec` pointing at it (D0007).
3. **Supported ways to get fspec:**

| Way | For | Commands (exact syntax confirmed in 1.4) |
|---|---|---|
| Claude Code plugin | Claude Code users | `/plugin marketplace add <fspec repo>`, `/plugin install fspec@fspec`, `/fspec:init` |
| Pull into the repo | Any AI tool, or teams that want it versioned with their code | `git submodule add <fspec repo> tools/fspec` (or a plain copy), then `tools/fspec/fspec init`, which also links the skills into the folders the team's AI tools read |
| Package (later) | Everyone, once stable | `pipx install fspec` or `uvx fspec init` (Phase 3) |

4. **`fspec init --tools <list>`** places (links or copies) the portable
   skills where each tool looks for them, for example Claude Code's
   project skills folder and the folder other Agent Skills tools use. The
   exact folders are taken from each tool's official docs in 1.4.
5. **Updating** is one command: plugin update, `git submodule update
   --remote`, or package upgrade.
6. **Layout consequence:** the plugin root must contain everything a user
   needs, including the CLI. Step 1.4 decides between (a) making the repo
   root the plugin root, or (b) moving the CLI inside `plugin/`, based on
   what the official plugin docs say about files outside the plugin folder.

## Consequences
- The README starts with the install commands.
- The install eval runs on a clean fixture project in CI where possible.
