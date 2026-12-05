---
description: "Check that every acceptance scenario of the current feature has a test (specone). Read-only."
scripts:
  sh: ../../scripts/bash/check-prerequisites.sh --json --paths-only
  ps: ../../scripts/powershell/check-prerequisites.ps1 -Json -PathsOnly
  py: ../../scripts/python/check_prerequisites.py --json --paths-only
---

# specone: prove the feature's acceptance scenarios

Report which acceptance scenarios of the current Spec Kit feature have no
test. The specone CLI does all checking; you run it and report its JSON.
Do not edit code, tests, specs or Spec Kit files to close a gap. Do not run
tests or any other command than the ones below; only report. The CLI itself
writes only specone's own `.specone/adopted.json` and the generated spec.

## 1. Find the feature folder

In this order: the folder given in `$ARGUMENTS`; else the `FEATURE_DIR`
that `/speckit.implement` already resolved in this session; else run
`{SCRIPT}` and take `FEATURE_DIR` from its JSON. Never guess a feature
folder: if none is found, say so, ask for the folder and stop.

## 2. Find specone

Use the project launcher `.specone/bin/specone` (on Windows:
`python .specone/bin/specone`). If that file does not exist, or a call below
exits 2, stop the check and report:

- "specone is not set up in this project", with the CLI's message
  (`error.error` from its JSON, or its stderr) when there is one;
- the fix: `tools/specone/specone init` (specone as a submodule in `tools/specone`);
- that the feature is neither proven nor unproven.

End the command normally, so `/speckit.implement` goes on to its report.

## 3. Run the checks

Run these, in this order, from the project root:

1. `.specone/bin/specone adopt '<FEATURE_DIR>' --json` (the path in single quotes). Take the spec ID `<ID>`
   from `adopt.specs[].id` and keep each AC's `adopt.specs[].acs[].id` and
   scenario text `adopt.specs[].acs[].text`. If it exits 1 and
   `error.error` names `--app` (a project with two or more apps), ask the
   user which of the apps it lists the feature belongs to, then run this
   step again as `.specone/bin/specone adopt '<FEATURE_DIR>' --app <name> --json`.
   On any other exit 1, report `error.error` like step 2 and stop.
2. `.specone/bin/specone validate --require-tests <ID> --json`. Exit 1 of
   validate means gaps, not a broken tool.
3. `.specone/bin/specone trace <ID> --json`.

## 4. Report

Use only the JSON; never read the tests to judge them.

- For each issue whose `validate.issues[].code` is `untested_ac`: the AC ID
  (from `validate.issues[].message`) and its scenario text from the adopt
  output (else the generated spec at `validate.issues[].file` and
  `validate.issues[].line`). Then: "Not proven: N of M acceptance scenarios
  have no test."
- With no validate error: "Proven: every acceptance scenario is traced to a
  test", with each AC's `trace.specs[].acs[].tests[].file` and
  `trace.specs[].acs[].tests[].line`.
- Other validate errors: list each `validate.issues[].message` as given.

End with at most one line naming the fix (add a test that names <AC ID>)
and the CI checks `.specone/bin/specone adopt --check` and
`specone validate --require-tests`.
