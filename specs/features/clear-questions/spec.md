---
id: CLEAR-QUESTIONS
title: Questions say what to reply, and one yes accepts every recommendation
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [SKILL-SPEC, SKILL-FIX, SKILL-SECURE, SKILL-INIT, INSTALL-ANY-TOOL]
last_reviewed: 2026-12-24
---

# Questions say what to reply, and one yes accepts every recommendation

## Purpose

The skills ask up to 4 numbered questions in one message, each ending with `Suggested: <answer>`, but never say what to type to accept. In a real `/specone:security` run the user replied `1`, which could mean "question 1", "yes to question 1" or "fix only F1", so the agent had to ask again. This spec makes every fixed-option question say which replies it takes: in Claude Code a fixed-option choice is clicked in the AskUserQuestion picker; in other tools the questions are lettered and one `yes` accepts every recommendation. A safe default is stated, not asked.

## Users and scenarios

- A Claude Code user picks "Fix the suggested set (Recommended)" with one click.
- A Codex, Copilot or headless (`claude -p`) user replies `yes` once to accept every recommendation in a message, or answers one question by letter (`A: F1 F3`).
- A user who replies something the question did not offer is asked once more, with the accepted replies listed.

## Requirements

- When a skill asks a fixed-option question and the AskUserQuestion tool is present, the system shall ask it with that tool, the recommended option first and labeled "(Recommended)".
- When the AskUserQuestion tool is not present, the system shall label each question with a letter (A, B, ...), list the replies it accepts and its recommended answer, and end a message with several questions with "Reply `yes` to accept every recommendation, or answer each by letter".
- When a reply mixes `yes` with answers by letter, the system shall take the lettered answers and the recommendation for every other question.
- When a choice has a safe default that needs no new dependency, the system shall state the default and go on, without asking.
- When a reply matches none of the accepted replies, the system shall ask once more, listing the accepted replies, and never guess.
- When a skill asks an open question, the system shall end it with its recommended answer, unless it has nothing to base one on.

## Acceptance criteria

### CLEAR-QUESTIONS-AC01: Fixed-option choices use the picker in Claude Code

- **Given** the skills `spec`, `fix`, `security` and `init`, the internal step skills they load (`implement`, `plan`, `review`, `verify`, `done`) and their parts (for example `spec/new-spec.md`, `spec/review-and-approval.md`, `verify/failures.md`)
- **When** a skill asks a fixed-option question (yes/no, or a pick such as security step 5 "Which should I fix?")
- **Then** the question rule at the top of each listed SKILL.md and part file says: when the AskUserQuestion tool is present, ask with that tool.
- **And** each picker question has 2 to 4 options, the recommended option first with "(Recommended)" at the end of its label.
- **And** at most 4 questions go in one AskUserQuestion call; the rest go in the next call.
- **And** a pick with 0 items is not asked; the skill says "Nothing to fix." and goes on.
- **And** a pick with 1 item is a yes/no question.
- **And** a pick with 2 to 4 items is one multi-select picker, one option per item, each suggested item marked "(Recommended)"; picking none is typed as `none` under "Other".
- **And** a pick with more than 4 items offers sets; for "Which should I fix?" they are "Fix the suggested set (Recommended)", "Only critical, high and unknown", "Choose items" and "None".
- **And** a set that is empty or the same as an earlier option is left out; when the suggested set is empty, "None" is the recommended option.
- **And** "Choose items" is followed by one text question that lists the IDs.
- **And** text typed under the picker's "Other" is read like a text reply (AC03).
- **And** a picker that is dismissed, errors or is denied is asked once as lettered text (AC02).
- **And** open questions (what the feature should do, a version the owner types) stay text.
- **And** a question with no recommendation (a major upgrade) has no option marked "(Recommended)".

### CLEAR-QUESTIONS-AC02: Without the picker, lettered questions with stated replies

- **Given** the same skill files and their portable copies `specone-*` under `plugin/cli/src/specone/templates/skills` (built by `make skills`)
- **When** a fixed-option question is asked without the AskUserQuestion tool (headless, Codex, Copilot or another tool)
- **Then** each question starts with a letter `A.`, `B.`, ..., never a number, so it is never read as a finding ID such as `F1` or a list position.
- **And** each question names the replies it accepts (such as `yes`, `no`, IDs like `F1 F3`, `none`).
- **And** each question ends with `Recommended: <answer>`, or with "No recommended answer" when it has none.
- **And** a message with more than one question ends with "Reply `yes` to accept every recommendation, or answer each by letter (`A: F1`, `B: no`)."
- **And** a message with one question has no such closing line.
- **And** at most 4 questions go in one message; the rest wait for the next message, where the letters start again at A.
- **And** no skill file ends a question with `Suggested:`.
- **And** each portable copy equals the plugin skill as `make skills` renders it.

### CLEAR-QUESTIONS-AC03: How a reply is read

- **Given** a message with lettered questions
- **When** the user replies
- **Then** the skill rule reads it only against the stated replies of the latest message, with case ignored.
- **And** a bare `yes`, `y`, `ok` or `recommended` takes the recommendation of every question in that message and of no other message.
- **And** `yes` with lettered answers (`yes, B: no`) takes the lettered answers and the recommendation for the rest.
- **And** lettered answers alone (`A: yes B: no`) answer only those questions; the unanswered ones are asked again.
- **And** a question with no recommended answer (a major upgrade) is never answered by a bare `yes` and stays open; `B: yes` answers it.
- **And** with one question, a bare accepted reply (`no`, `F1 F3`) answers it.
- **And** with more than one question, any bare reply other than `yes`, `y`, `ok` or `recommended` (such as `no` or `F1 F3`) is unclear.
- **And** IDs may be split by spaces, commas or `and`; a range `F1-F5` means every listed ID in it.
- **And** valid parts of a reply are kept; only the unclear questions are re-asked.
- **And** a letter answered twice (`A: yes A: no`) is unclear.
- **And** an unclear reply (such as `1`, a letter that was not asked, or an ID not in the list) gets one short re-ask that repeats the accepted replies.
- **And** after a second unclear reply that question stays unanswered and the skill never guesses: its item stays `Not fixed: waiting for your choice` where the skill has that rule; otherwise the skill stops and ends with the one `Next:` step (D0023).

### CLEAR-QUESTIONS-AC04: A safe default is stated, not asked

- **Given** a choice with a safe default that needs no new dependency, such as a missing test command in `security` step 1 or `init` (`<interpreter> -m unittest`, `node --test`)
- **When** the skill reaches it
- **Then** it says "I'll use `<default>`; say no to change it." and goes on.
- **And** it writes the default right away with `specone stack detect --app <name> --test-command "<default>" --json`.
- **And** when that statement shares a message with lettered questions, it gets its own letter with the replies `ok` (Recommended) and `change`, and a bare `yes` accepts it.
- **And** in Claude Code it is one more picker question in the same AskUserQuestion call: "Use `<default>` for tests?" with "Yes (Recommended)" and "Change it".
- **And** a `no` (or `change`) asks for the command as an open question and writes it with `--replace`.
- **And** when the skill has no safe default (no interpreter found, a new dependency needed), it asks as before.
- **And** a choice that installs anything, pushes, approves, waives or changes a version is always asked.

### CLEAR-QUESTIONS-AC05: Free text and owner commands stay as they are

- **Given** the same skill files
- **When** the skill needs a waiver reason or a human-only step (`approve`, `waive`)
- **Then** a waiver reason is still typed by the user and used word for word, with no letter, picker or recommendation.
- **And** each waiver question names its ID ("Why not fix <id>? Type false-positive, accepted-risk or wont-fix, then the reason."), and the user answers as `<ID>: <type> <reason>` (WAIVE-ONE-AC05); one reason may cover a named group.
- **And** a bare `yes` or an empty reason never counts as a reason: it gets the AC03 re-ask, and after a second one the item stays `Not fixed: waiting for your choice`.
- **And** a human-only step is still shown as the one `Next:` line with the owner command, never as a picker option.
- **And** each question the skills count is still recorded with `specone metrics add <ID> --question - --json` before the message that asks it, a re-ask included.

### CLEAR-QUESTIONS-AC06: An open question also has a recommended answer

- **Given** the same skill files and their portable copies as AC02
- **When** a skill asks an open question (a typed answer, such as what a feature should do, a version or a test command)
- **Then** the question rule says the open question ends with `Recommended: <answer>`, the answer the skill would pick from what it read.
- **And** it ends with "No recommended answer" only when the skill has nothing to base an answer on.
- **And** a bare `yes`, `y`, `ok` or `recommended` takes that recommendation, as in AC03.
- **And** any other reply is the user's own answer, used word for word.
- **And** a waiver reason (AC05) stays a typed reason with no recommendation.

## Constraints and non-goals

- Skill wording only, in `plugin/skills` and the portable copies generated by `make skills` (`scripts/dist.py skills`). No CLI change, no new dependency.
- The eval runners change with this spec (owner, v0.32 spec review): `evals/agent/runner.py` and `evals/ab/runner.py` answer lettered questions as `A: <answer>` lines, so eval runs do not stall on the AC03 re-ask. Their tests and the eval comments that name `Suggested:` (`evals/build/01-full-lane.toml`, `evals/build/02-quick-lane.toml`) change too.
- Settled at approval unless the owner says otherwise (v0.32 plan, Open choices): the picker only for fixed-option questions; keep "at most 4 questions per message".
- Settled in the v0.32 spec review: 2 to 4 items use one multi-select picker, sets only above 4 items (one click per item stays short); the accept words are `yes`, `y`, `ok` and `recommended` (owner decision 2026-12-22; Spec Kit's clarify step accepts `yes` or `recommended`); a longer list (`sure`, `all`) would make more replies ambiguous.
- AskUserQuestion is a Claude Code tool that skills may call unless a skill lists it in `disallowed-tools` (Claude Code docs, skills page). The docs do not say it works in `claude -p`, so every picker question has the lettered text form as its fallback.
- Only Claude Code's AskUserQuestion is used. Every other tool gets the lettered text form, even if it has its own question tool, because the portable copies stay one text for all tools (INSTALL-ANY-TOOL-AC06).
- Brainstorm options (SKILL-SPEC-AC02) use the picker with the recommended option first; mixing options is typed under "Other".
- Not covered: a `claude -p` run with no user to reply (it ends at the first question, as today); replies in another language than the stated replies (they get the AC03 re-ask).
- The `Next:` owner-command line and prompt suggestions are not changed (OWNER-COMMANDS, CLI-PROMPT-SUGGESTIONS).
- Amends SKILL-SPEC-AC01 and the SKILL-SPEC Requirement "each with a suggested answer" ("End every question with `Suggested: <answer>`" becomes AC01 to AC03), SKILL-SECURE-AC05 (the "Which should I fix?" question), AUDIT-MAJOR-AC02 (its "Which should I fix?" suggested set becomes the recommended set; the major question keeps no recommended answer), SKILL-INIT-AC01 and SKILL-INIT-AC05 (a missing test command is stated, not confirmed: AC04), FLOW-SHIP-AC02 and FLOW-SHIP-AC03 (the push and PR-check questions), SCHEDULED-AUDIT-AC04 (the weekly-check question), FRONTEND-READY-AC02 and SKILL-PLAN-AC03 (their questions end with `Recommended:`). Each gets a History line through `specone amend` and the owner's approval. The tests that pin `Suggested:` change with them.
- The README's "What a run looks like" example and `docs/guide.md` are updated to the new question form.
- Non-goal: one question per message (Spec Kit style); changing which questions are asked.

## Glossary

- **Fixed-option question**: a question whose answers are a known short list (yes/no, a pick of listed items); its opposite is an open question with a typed answer.
- **AskUserQuestion**: Claude Code's picker tool; 2 to 4 labeled options plus "Other" for free text.
- **Portable copy**: the `specone-<name>` skill folder that `make skills` renders for tools other than the Claude Code plugin.
- **Headless**: Claude Code run as `claude -p`, with replies sent by a script or a later `--resume`.
- **Recommended answer**: the answer the skill would pick; a bare `yes`, `y`, `ok` or `recommended` accepts it.
- **Finding ID**: `F1`, `F2`, ... from `/specone:security` step 5.
- **Re-ask**: one short repeat of a question that lists its accepted replies.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Picker for all choice questions or only fixed-option ones?: only fixed-option ones (v0.32 plan, Open choices).
- [x] Keep at most 4 questions per message?: yes, with letters (v0.32 plan, Open choices).
- [x] Can plugin skills call AskUserQuestion?: yes, unless a skill lists it in `disallowed-tools` (Claude Code docs, skills page); use it when the tool is present, else lettered text.
- [x] For a pick of 2 to 4 items, multi-select per item or sets?: multi-select, one option per item; sets only above 4 items (AC01).
- [x] Which accept words besides `yes`?: `y`, `ok` and `recommended` (AC03; `recommended` added by owner decision 2026-12-22).
- [x] Are the eval runners in scope?: yes, one Constraints line (Constraints).

## History

- 2026-12-22: Created (v0.32 plan item A1).
- 2026-12-22: Spec review applied: picker cases for 0, 1, 2 to 4 and more items; picker errors; partial and unclear replies; stated default written at once (amends SKILL-INIT-AC01, AC05); eval runners and docs/guide.md in scope; Then lines split.
- 2026-12-22: Amended (owner decision 2026-12-22): `recommended` is also an accept word, next to `yes`, `y` and `ok` (AC03).
- 2026-12-22: CLEAR-QUESTIONS-AC03 amended: Owner decision 2026-12-22: recommended is also an accept word
- 2026-12-23: AC01's second set is "Only critical, high and unknown", the standard severity words SECURITY-CLARITY-AC02 (owner-approved) gave the security skill (end review F6).
- 2026-12-23: CLEAR-QUESTIONS-AC01 amended: SECURITY-CLARITY-AC02 (owner-approved) changed the security skill's second set to Only critical, high and unknown (end review F6)
- 2026-12-23: CLEAR-QUESTIONS-AC05 amended: WAIVE-ONE: one waive command with a reason type; accept removed
- 2026-12-23: CLEAR-QUESTIONS-AC05 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-24: Done (full lane); change note changes/2026-12-24-clear-questions.md.
- 2026-12-24: CLEAR-QUESTIONS-AC06 amended: fix: open questions had no recommended answer (release eval init/01-confirm-stack questions check); owner rule: always a recommended answer (new AC06)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-clear-questions-2.md.
