# Fix the picked items

Read by `/specone:security` step 6 only when something was picked. Ask by
`${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md`: the AskUserQuestion tool when it is present,
else lettered text.

Here `${CLAUDE_PLUGIN_ROOT}` is `../..` from this file's folder.

"This step" is step 6, and step numbers are those of `SKILL.md`.

Run `git status --porcelain`. With uncommitted changes, ask: "There are
uncommitted changes; please commit or stash them. Done? Recommended: yes" (`` Next: `yes` ``); start no fix while it
is not clean. After each reply, run `git status --porcelain` again:
never take a reply as proof the tree is clean; still dirty, wait and ask
again. On "no", make no fix and go to step 8 (report) and step 9. When
the commit or stash changed a file a plan item names, or a manifest or
lockfile (run `specone audit --json` again), the plan is stale: show a
fresh complete plan ([triage.md](triage.md)) and act only on its yes.
Record the start branch (`git branch --show-current`).

- **Code finding** that a local test can reproduce or that changes
  behavior: switch to the start branch and load `specone:fix` (in other
  tools `specone-fix`; without a Skill tool, read that skill file and
  follow it) with the finding as the bug: `file:line`, summary, CWE,
  secrets masked, and the rules "test locally only, never contact a
  running system; change only what this finding needs; report a related
  problem as a new finding". Skip the fix flow's Finish. Fix findings
  with the same owning spec in one fix-flow run on that spec, one AC
  each. After each finding show `F<n>: <status>` and the picked IDs left,
  and after an approval reply go on with the next one. A "stop" at a
  finding ends only that finding.
- **No fixed version:** a picked `packages[]` row (one package version)
  where every picked advisory has `upgrade_to: null`. Say "no fixed
  version published" for each (for a Go `stdlib` row, "no fixed Go version
  published") and ask one question for the row, naming its advisory IDs
  and every app in `apps[].app`. Its choices are words, never option
  letters: `replace` "Replace or remove <package>", `mitigate` "Mitigate
  in code" and `waive` "Waive". In Claude Code it is one picker question
  with those 3 options, none marked "(Recommended)"; elsewhere a lettered
  question with the replies `replace`, `mitigate` and `waive`, ending "No
  recommended answer". A bare `yes` never answers it; an unclear reply
  gets the CLEAR-QUESTIONS-AC03 re-ask, and after a second one the row
  stays `Not fixed: waiting for your choice`. Ask these after the
  clean-tree check and before the first fix-flow run, up to 4 per message;
  on a clean-tree "no", ask none: each such advisory is an open item. For
  a row with `transitive: true` and a non-empty `via`, `replace` reads
  "Replace or remove the parent that pulls it in (<via>)" (with `via: []`
  it names the package); for a Go `stdlib` row `replace` is not offered:
  `mitigate` and `waive` only. A row where some picked advisories have an
  `upgrade_to` keeps only the upgrade or "which advisory" question below;
  its picked advisories left unfixed, also those with `upgrade_to: null`,
  are open items. An advisory with `upgrade_to: null` is never in the
  upgrade plan, and nothing is installed for it in step 6. Carry out each
  choice as [upgrades.md](upgrades.md) "No fixed version choices" says.
- **Audit branch.** When the code findings are done, switch to the start
  branch and, only when at least one picked item is an untested finding
  or an upgrade, run `git switch -c fix/secure-<YYYYMMDD>` (add `-2`, `-3`
  when it exists). There, never commit or push; the changes stay
  uncommitted for the user. Fix each picked finding that no local test
  can reproduce and that changes no behavior (deploy, CI, server config,
  docs) directly, with `Untested: <reason>` in its `fix` text, then the
  picked dependency upgrades below.
- **Scope of a fix:** Change only what that finding needs. Never change
  the behavior of other routes, endpoints or files that no picked finding
  names, even to make them safer: a related problem you see while fixing
  becomes a new finding in the report, not an extra fix.
- Never pick a choice that is the owner's: an unanswered choice leaves
  that item `Not fixed: waiting for your choice`.
- **Dependency advisory:** propose the CLI's `upgrade_to`, never a version
  you picked. Read the major flag from the CLI, never work it out:
  `packages[].upgrade_major` for a package row, `advisories[].upgrade_major`
  for one advisory. First check each npm, pnpm or yarn version as
  [upgrades.md](upgrades.md) "Deprecated version" says: a deprecated one is
  never a plan row. Ask in this order: the upgrade plan, then the "which
  advisory" questions, then each transitive question, up to 4 per message,
  then each deprecated direct upgrade alone, then each major upgrade alone. **Upgrade plan.** One plan holds every
  picked upgrade whose `upgrade_major` is not `true` (`false` or `null`) on
  a direct package: a table with app, package, from, to and advisory IDs,
  one row per `packages[]` row (package version) per app, the app taken from
  the advisories' `apps[].app`. A package with several advisories uses
  `packages[].upgrade_to`. An unknown-severity upgrade is in it like a high
  one. With one non-major upgrade the plan has one row; with only major
  upgrades there is no plan question. An advisory with `upgrade_to: null` is
  not in the plan: say "no fixed version published" and offer no upgrade
  (**No fixed version**, above). A package whose `packages[].upgrade_to` is
  null is not in the plan: say that no listed version fixes all of its
  advisories and ask which advisory's `upgrade_to` to install (Recommended:
  the most severe one's, unless a choice is deprecated), asked after the plan. Say once, above the table,
  that these may skip the 14-day release-age rule only because they fix the
  listed advisories. Ask one question, "Install this upgrade plan?", with
  the replies `yes` (recommended), `no` and `yes except <package> ...`,
  ending with `Recommended: yes` and `` Next: `yes` ``. In Claude Code the picker offers "Install
  all (Recommended)", "Skip some" (followed by one text question listing the
  packages) and "None". A stdlib row is one row of the upgrade plan per
  app, with the package "Go standard library (stdlib)" and the command
  `go get toolchain@go<upgrade_to>`; the 14-day release-age note does not
  apply to it (see [upgrades.md](upgrades.md) "Go standard library"). A
  stdlib row whose `go_stdlib` items have directive `config` is not in the
  upgrade plan and no command is run for it.
  An excepted name not in the plan gets the
  CLEAR-QUESTIONS-AC03 re-ask; excepting every row counts as `no`. On `no`,
  or for an excepted package, nothing is installed and its advisory stays an
  open item with its fix command (step 9). Run the plan's installs one by
  one in table order; when one fails, its error is shown and the remaining
  rows still run, and its advisory stays an open item with "Not fixed:
  install failed" and its fix command. A transitive row keeps its own
  question (**Transitive package**, below) in the CLEAR-QUESTIONS format and
  is not in the plan. **Major upgrade:** each upgrade with `upgrade_major`
  `true` is asked after the plan and after all other upgrade questions
  (every transitive question), in its own message, never in a batch:
  "Upgrade <package> to <upgrade_to>? It may skip the 14-day release-age
  rule only because it fixes <advisory ID>. This is a major-version upgrade
  that may break the project. Check its release notes or changelog first."
  End it with "No recommended answer". As lettered text it starts with its
  letter: "A. Upgrade <package> to <upgrade_to>?". A bare `yes` never
  answers it: say that the reply is `A: yes` or `A: no`, and end with
  `` Next: `A: ` ``. After a yes only: Node, the Node
  install (below) with `<v>` the `upgrade_to`, for example
  `npm install --ignore-scripts <pkg>@<v>`; Python, change the pin on the
  manifest line the CLI names (`advisories[].apps[].source`, `line`), then
  run the detected manager's install; Go, `go get <module>@<upgrade_to>`,
  then `go mod tidy`. Install nothing else.
- **Transitive package:** a row with `transitive: true` is pulled in by
  the names in `via`; it is never installed as a new direct dependency.
  Ask and fix it as [upgrades.md](upgrades.md) "Transitive package" says.
- **Node install:** every npm, pnpm or yarn command of this step skips
  install scripts; take the commands, the yarn version check and the
  rebuild line from [upgrades.md](upgrades.md) "Node install".
- **Python install:** every pip or uv command of this step refuses source
  builds; take the commands, the build-code line for Poetry, PDM and
  Pipenv, and the failure text from [upgrades.md](upgrades.md) "Python install".
