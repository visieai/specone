# 0035: Common knowledge ships inside fspec

- Status: accepted; supersedes the `fspec-knowledge-common` part of 0009;
  superseded in part by D0060 (item 2: no copy in `plugin/templates/`)
- Date: 2026-12-01
- Decided by: product owner ("fspec-knowledge-common isnt need to separate
  within code repo it can have")

## Problem
Common knowledge (conventions, security rules, dependency policy, review
checklist, lessons) lived in a separate repository, `fspec-knowledge-common`,
mounted in each project as a git submodule at `.fspec/knowledge/common`
(0009). That meant a second repository to host, a submodule step in every
project, a warning from `fspec init` when it was missing, and CI that had to
fetch submodules. Projects gained little: each project ends up adapting the
rules to its own code anyway.

## Decision
1. Common knowledge is no longer a separate repository or a submodule.
2. The starter files ship inside fspec at
   `plugin/templates/knowledge/common/` (`README.md`, `conventions.md`,
   `security.md`, `dependency-policy.md`, `review-checklist.md`,
   `lessons.md`). The CLI carries a packaged copy in
   `plugin/cli/src/fspec/templates/knowledge/common/`; a test keeps the two
   identical.
3. `fspec init` copies every missing starter file into the project's
   `.fspec/knowledge/common/` and never overwrites an existing file
   (CLI-INIT-AC04). The `common_missing` warning is gone.
4. Each project owns its copy: it edits the files and commits them with its
   code. `knowledge.common_path` in the config still points at the folder.
5. fspec's own repository keeps its copy in `.fspec/knowledge/common/` as
   plain files.

## Consequences
- 0009 keeps only "no remotes yet; nothing is pushed" for the `fspec`
  repository. The local `~/fspec-knowledge-common` repository is
  no longer used; the owner may delete it.
- The brief's Phase 3 idea "committing inside the common submodule" is
  replaced: approved common-knowledge updates are written to the project's
  own `.fspec/knowledge/common/` (Phase 3, roadmap).
- CI no longer fetches submodules.
- Sharing one set of rules across many projects is no longer built in; a
  team that wants it can copy files between projects or propose a sync
  feature later.
