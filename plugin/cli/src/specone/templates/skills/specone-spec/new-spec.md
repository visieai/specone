<!-- Part of the specone:spec skill; read only when SKILL.md sends you here. -->

## New spec

Ask every question as [questions.md](questions.md) says: with the
AskUserQuestion tool when it is present, else as lettered text.

Write no file until the user has answered the last question (the
brainstorm pick included). Ask every question yourself, in this session.

1. **Knowledge.** Pick the app: the only `[[apps]]` row in
   `.specone/config.toml`, or the one the idea names (ask when it is
   unclear). Read these files, and nothing else before drafting (with the
   Read tool):
   - `.specone/config.toml`
   - `.specone/knowledge/apps/<app>/product.md`
   - `.specone/knowledge/apps/<app>/stack.md` (written by `specone stack
     detect`)
   - `.specone/knowledge/apps/<app>/domain.md`
   - `.specone/knowledge/apps/<app>/architecture.md`, only when the idea
     names a component
   - `.specone/knowledge/common/conventions.md`
   - when `[knowledge] mode = "apps"`, the files in
     `.specone/knowledge/apps/<app>/modules/` whose name matches the idea.

   For a `frontend-web` app (its `stack.md` kind), run
   `specone stack detect --app <app> --json`. When it reports
   `ui_test_runner_missing`, ask one question in the next batch, instead of
   proposing a test command: "<app> has no UI test runner. Add Vitest with
   Testing Library for components and Playwright for end-to-end tests?
   Recommended: yes" (the last line: questions.md); install nothing unless the owner says yes in this
   session. After a yes, install them with the app's package manager and
   set the test command with `specone stack detect --app <app>
   --test-command "<command>" --json`, adding `--replace` for
   `test_command_not_found` (it replaces the `test` line init wrote);
   never edit the config by hand. If its output has
   `test_command.action` `kept` (a `test` line was already set and
   `--replace` was not given), tell the user the command was kept and
   which one is in use (`test_command.command`).

   Use their terms in questions and in the draft. If the idea contradicts
   a fact in one of these files, ask about it as its own question that
   names the file, for example: "`domain.md` says todos have no due dates;
   the idea needs them. Add due dates in this spec? Recommended: yes." (the last line:
   questions.md). Never
   keep a contradiction silently.
2. **Brainstorm (only when chosen).** Show 2 or 3 options, numbered. For
   each: one line on what it is, then its trade-offs. Mark exactly one with
   `Recommended:` and say why (the last line: questions.md). Ask the user to pick one or mix them, with
   a recommended answer (in Claude Code one picker question, the
   recommended option first; a mix is typed under "Other"), in the same batch as step 3's questions. Wait for
   the answer.
3. **Ask only what is missing.** The spec needs: who uses it, what
   triggers it, the visible result, failure cases, limits, and what is out
   of scope. Do not ask what the idea or the knowledge files already
   answer. Do not ask what the code shows. Ask only when the answer changes an AC
   and there is no safe default. A detail with an obvious default is not a question: write the default
   into the draft, list it under Constraints and non-goals, and show it in
   the summary of step 7. An idea that names who, what and the visible
   result is clear.
   - In Codex, ask one batch of blocking questions. State safe defaults
     without asking for confirmation. If nothing is missing, ask nothing.
   - End every question with `Recommended: <answer>`, or "No recommended
     answer", and the reply with its `Next:` line (questions.md).
   - Ask independent questions together, at most 4 in one message,
     lettered.
   - Ask a question that depends on an earlier answer only in a later
     message, after that answer.
   - If the idea and the knowledge files answer everything, ask at most
     one question.
   - Keep a list of every question you ask, word for word, for step 4.
4. **Create the spec.** Choose an ID (uppercase words joined by hyphens,
   short, from the idea) and a short title. Run
   `specone new <ID> --title - --app <app> --json` (stdin: <title>). If it is refused
   (ID taken or invalid), show why and pick another ID.
   Right after it succeeds, record every question asked so far, in order,
   one call each: `specone metrics add <ID> --question - --json` (stdin: <text>).
   Record each later question the same way.
5. **Write `spec.md`** in the file `specone new` created. Replace every
   template line and keep the History line.
   - Plain words, sentences under 25 words, terms in `## Glossary`.
   - Never copy real personal data (names, emails, phone numbers,
     addresses, account or customer IDs) into the spec; use made-up
     examples.
   - Purpose explains the feature to someone new to the project.
   - Each AC is `### <ID>-ACnn: <title>` with Given, When and Then lines.
     ACs describe what a user or caller can see, not how the code works.
   - For a UI feature, each AC states what a test can check: a click, a
     text shown, a state reached ("clicking Save shows 'Saved'"). Purely
     visual details (colour, spacing, fonts) go under Constraints and
     non-goals for human review, never into an AC.
   - One AC per behaviour. Differences between channels, variants or edge
     cases of the same behaviour go under that AC or into Constraints;
     a stated default in Constraints is better than a new AC.
   - For a spec that adds or changes a guard, a gate, a parser or a
     validator, name its fail-closed rules in the ACs: what happens on
     missing, empty, malformed or unknown input. Such input is refused or
     fails with a message naming it, never passed silently.
   - Use the terms and facts from the knowledge files.
   - Each rejected brainstorm option goes under Constraints and non-goals
     as `Rejected option: <option> (<reason>)`.
   - Anything still unknown goes under Open questions as `- [ ] ...`.
   - When this spec makes an approved AC of another spec A work
     differently, name it under Constraints and add one line to A's
     History: `- <today>: Amended by <ID>: <A-ACnn>: <what changed>. AC
     text unchanged.` Do not edit A's AC text, run `specone amend` on A
     or move A.
6. **Validate.** Run `specone validate <ID> --json`. Fix every error it
   reports and run it again until `counts.errors` is 0. A new draft has
   no tests yet, so sum up its `untested_ac` warnings in one line: "<n>
   ACs have no tests yet; that is expected until the build." Show every
   other warning. After 3 rounds that still have errors, show the
   remaining errors and go to **Finish**.
   In Codex, prepare the summary and lane details in step 7 silently.
   Present them once after review, with any corrections included.
7. **Lane and size.** Show one short summary of the draft: the `spec.md`
   path, each AC ID and title, each default you chose and the open
   questions. Read `[quick]` and `[size]` from `.specone/config.toml`
   (never from memory).
   - Pick `quick` when the draft fits all four `[quick]` limits, else
     `full`. Name each limit with its value and the draft's number, one
     line each:
     - `quick.max_acs` = <value>: the draft has <n> ACs.
     - `quick.max_apps` = <value>: <n> app(s).
     - `quick.max_files` = <value>: about <n> files (say it is your
       estimate).
     - `quick.allow_new_dependencies` = <value>: new dependency or not.

     Run `specone lane <ID> <lane> --json` with `--estimated-files <n>`
     (your own estimate of the code and test files to change). If it exits
     1, show only the limits in its `exceeded` list (limit, max, actual),
     say the spec stays in the full lane, and run
     `specone lane <ID> full --json`. The user can change the lane at
     approval.
   - Size: the `specone lane` result lists `exceeded_size` (limit, max,
     actual) for `size.max_acs`, `size.max_apps` and
     `size.max_estimated_files`; never count them yourself. Write one line per row, such as
     "`size.max_acs` = 7: the draft has 9 ACs" (say a file count is an
     estimate), and suggest splitting it by hand into separate specs. This
     is a warning only: approval is still possible; never split or refuse
     on your own.
8. **Move to review.** Run `specone state get <ID> --json`. If its `state`
   is already `spec_review`, skip the move. Otherwise run
   `specone state set <ID> spec_review --by specone --note "draft written" --json`;
   if it is refused, show its `refusals` and go to **Finish**. Then
   continue with **Review and approval**.
