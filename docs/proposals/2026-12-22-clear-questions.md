# Proposal: clear questions, one word to accept (v0.32)

Status: accepted for v0.32 (owner, 2026-12-22).

Owner, 2026-12-22, after a `/specone:security` run: "after security test
specone can a good suggestion to user more understandable", then "what is
standard for this?"

## Problem

The skills batch up to 4 numbered questions in one message, each ending
with `Suggested: <answer>`. In a real security run the agent asked:

1. Which should I fix? Suggested: F1, F2, F3 and all four advisories
2. docs-site has no test command ... Should I set it to `python3 -m unittest`? Suggested: yes

The user answered `1`. That could mean "question 1", "yes to question 1"
or "fix only F1" (the findings are numbered too), so the agent had to ask
again. The skills show the suggested answer but never say what to type to
accept it.

Rule today: `plugin/skills/security/SKILL.md` ("Ask at most 4 questions
per message, each ending with `Suggested:`"; step 5 "Which should I fix?";
step 1 asks for a missing test command "in the same message as the step 5
question"). `/specone:spec` and `/specone:fix` batch questions the same way.

## What the standard tools do

- Spec Kit `/speckit.clarify`: one question at a time (at most 5), options
  A, B, C with one marked Recommended; reply with a letter, or `yes` to take
  the recommendation.
- Superpowers brainstorming: one question per message, multiple choice
  preferred.
- Claude Code's AskUserQuestion: a picker with 2 to 4 labeled options, the
  first marked "(Recommended)", plus "Other" for free text.
- CLI prompts (npm, gh, create-*): `(Y/n)`, Enter takes the default.

## Proposal

1. **Claude Code: use the picker.** A choice question uses AskUserQuestion,
   the recommended option first with "(Recommended)". Security step 5, for
   example: "Fix the suggested set (Recommended)", "Only blockers and
   majors", "Choose items", "None". Nothing to type, nothing to mix up.
2. **Other tools: letters and a stated reply.** Questions are labeled A, B
   (never 1, 2, so they never look like finding IDs). Each one lists the
   replies it takes (`yes`, IDs such as `F1 F3`, `none`). A message with
   several questions ends with "Reply `yes` to accept every recommendation,
   or answer each by letter (`A: F1`, `B: no`)."
3. **A safe default is a statement, not a question.** When a choice has a
   safe default that needs no new dependency (the test command above), say
   "I'll use `python3 -m unittest`; say no to change it" and go on.
4. **An unclear reply** is read against the stated replies only; anything
   else gets one short re-ask that repeats the accepted replies.
5. **No picker** (headless `claude -p`, or a tool without one): the skill
   asks the same question as lettered text with the same accepted replies.

Unchanged: free-text answers stay free text (a waiver reason is typed by
the user, word for word); the owner's own commands (`approve`, `waive`,
`accept`) keep the `Next: ! <cmd>` line.

## Impact

Skill wording only, in `spec`, `fix`, `security`, `init` and their portable
copies; no CLI change and no new dependency. Questions that the skills
count (`specone metrics add --question`) are counted the same way.

## Expected result

- One reply, `yes`, accepts every recommendation in a message.
- No reply needs a "which did you mean?" follow-up: questions are lettered
  and finding IDs (`F1`) can never be read as a question number.
- In Claude Code, a choice with fixed options is clicked, not typed.
- Measured by skill tests (every choice question names its accepted
  replies) and one eval on the security scenario above (within the lean
  eval budget of about 5 scenarios).

## Open for the spec

- Picker for all choice questions, or only the ones with fixed options
  (recommended: only fixed options; open questions stay text).
- Keep "at most 4 questions per message" with letters, or one at a time
  as Spec Kit does (recommended: keep the batch, since one `yes` accepts
  all of them).
