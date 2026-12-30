<!-- Part of the specone:spec skill; read only when SKILL.md sends you here. -->

## Review and approval

Ask every question as [questions.md](questions.md) says: with the
AskUserQuestion tool when it is present, else as lettered text.

End every question in this section with `Recommended: <answer>`. End the
reply with its `Next:` line (questions.md, The last line). These are
review decisions: record no `--question` metrics for them (findings are
recorded as `--spec-finding`).

1. **Spec review.** Run `specone state get <ID> --json` and read
   its `lane` (never guess it).
   - `quick` lane: skip this step (D0017); human approval still applies.
     Go to step 3.
   - `full` lane: run `specone context <ID> --json`. Codex: use the read-only
     `specone-spec-reviewer` with the inputs below when available and
     authorized. Otherwise follow its inline checklist. Outside Codex only:
     If this skill is named
     `specone-spec`, or no `specone:spec-reviewer` agent exists, do the review
     as in **Without subagents or hooks**. Otherwise start the read-only
     `specone:spec-reviewer` agent in a fresh context, with the model
     `[models] light` from `.specone/config.toml` (skip it when the value is
     `inherit` or missing; other tools ignore it). Give it only the spec
     ID, the path of `spec.md` (`spec.file`), the knowledge file paths
     (`knowledge[].path`) and the `spec.md` paths of the specs in
     `depends_on`: for each ID in `spec.frontmatter.depends_on`, take
     `spec.file` from `specone context <dep> --json`. Never pass the
     conversation. Its checklist lives only in its agent file.
   - Its result `blocked`: ask its `question`, then start a fresh agent with
     the answer. `handoff`: start one fresh agent with the same inputs plus
     its `notes`. Not this JSON: one fresh retry, then the review as in
     **Without subagents or hooks**.
   - It returns JSON with `findings` (`ac`, `check`, `problem`,
     `suggestion`) and `questions`. Record each finding once, before you
     show it: `specone metrics add <ID> --spec-finding -
     --json` (stdin: <check>: <problem>).
2. **Apply the findings.** You apply every finding whose suggestion is
   clear; the agent never edits. Then run `specone validate <ID> --json` and fix every error until
   `counts.errors` is 0. Show what you changed, one line per finding. Ask
   only the agent's `questions` and the findings that need the owner's
   choice, in one batch with the approval below.
3. **Open questions.** `specone approve` refuses a spec with an open `- [ ]`
   item. Ask about each one in the same batch, write the answer into the
   spec, and remove or tick the item. Validate again.
   In Codex, combine steps 3 and 4 into one approval summary. Include a
   link to the full spec, the goal, each AC ID and title, exclusions,
   defaults and required lane details. On the self route, show the approve
   step only after open questions are resolved; running it is the
   owner's explicit yes. Show only changes on
   follow-up, unless the owner requests the full list again.
4. **Who approves?** Read `reviewers.spec` in `.specone/config.toml`.
   `self`: take the self route below without asking who approves.
   `developer`: take the developer route without asking. Only when it is
   unset (or has another value), ask one question: "Approve it yourself, or
   send it to a developer?" Recommended: yourself (on the same line).
   - Self: name the lane, show the AC list (ID and title), then end with one
     `Next:` line with the approve step; ask no separate "Approve?"
     question. That step is the
     `owner_command` from `specone next <ID> --json`, or its `cli_command`
     when that is null. If this skill is named `specone-spec`, show `! ` followed by its
     `cli_command`, such as `! .specone/bin/specone approve` (with the spec ID
     only when more than one spec waits), to run from the prompt of a tool with
     shell mode, or without the `!` to run in a terminal, with the line about `!`
     right above the `Next:` line, as questions.md **Owner steps** says; when neither gives an approve command, build
     it with the launcher `.specone/bin/specone` (the approver name comes
     from `git config user.name`; add `--by "<name>"` only to approve under
     another name). The approval is the owner's act: never run `specone approve`
     yourself (the plugin's hook refuses it).
     **Codex approval handoff.** On the next turn of an active run, first check
     `specone next <ID> --json` for the same ID, even after an "already approved"
     message. Respect a stop, change request or read-only question. For
     `start build` or `build`, run the indicated `step` without a resume prompt.
     For `re-approve`, return to spec review. For `done`, report completion.
     Respect blockers and other decisions. Only repeat the approval command
     when the same revision still needs it.
     In Claude Code a successful approve command goes on with the build.
     Otherwise run `specone state get <ID> --json` on the owner's next message.
     A pasted command or "done" alone is not an approval. If still waiting
     for the same ID and revision, show each `refusals[].message`, explain it, and
     show the command again only for `approve`. Never pass `--force`, and never change the
     state another way. Once `approved`, go straight on with **Build**.
   - Developer: write `review-request.md` next to `spec.md` (D0004) with:
     the AC list to review, the open points, the rejected findings with
     the reason, and the command the developer runs to approve
     (in a terminal: `specone approve <ID>`). Leave the spec in `spec_review` and
     never run `specone approve` on this route. The developer's `specone
     approve` renames the file to `review-request.done.md`. When the team
     reviews on GitHub, the owner can instead run, in Claude Code, the
     plugin's approve command with `<ID> --pr <number>` (with copied skills
     or in other tools, in a terminal: `specone approve <ID> --pr
     <number>`) after a reviewer with write access approved the
     spec pull request. Never run `specone approve` yourself, with or
     without `--pr`, and never approve a pull request with `gh` (the
     plugin's hook refuses both). Go to **Finish**.

## Codex continuation

In Codex, load only the guidance needed for the current step. After
recorded approval, follow the lane through planning, test-first implementation,
review and verification without routine prompts. Omit optional design detail
in the quick lane. Stop for required decisions and seek fresh approval if
criteria change. Report check results and blockers briefly.
