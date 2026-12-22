# Questions

Read by this skill for every question it asks the user. Follow it as if it
were written there. Every specone skill that asks has the same file.

## Picker (Claude Code)

- When the AskUserQuestion tool is present, ask every fixed-option question
  (yes/no, or a pick of listed items) with that tool. Open questions (what
  the feature should do, a version the owner types) stay text.
- Each question has 2 to 4 options. Put the recommended option first, with
  "(Recommended)" at the end of its label. A question with no recommended
  answer (a major upgrade) marks no option "(Recommended)".
- At most 4 questions go in one AskUserQuestion call; the rest go in the
  next call.
- A pick of listed items:
  - 0 items: do not ask; say "Nothing to fix." and go on.
  - 1 item: a yes/no question.
  - 2 to 4 items: one multi-select question, one option per item; mark each
    suggested item "(Recommended)". Picking none is typed as `none` under
    "Other".
  - More than 4 items: offer sets, the suggested set first and
    "(Recommended)", then "Choose items" and "None" (the step names them).
    Leave out a set that is empty or the same as an earlier option; when
    the suggested set is empty, "None" is the recommended option. After
    "Choose items", ask one text question that lists the IDs.
- Text typed under "Other" is read like a text reply (Reading a reply).
- A picker that is dismissed, errors or is denied: ask it once more as
  lettered text.

## Lettered text (without the picker)

In every other tool, headless runs included:

- Start each question with a letter, `A.`, `B.`, ..., never a number, so a
  reply is never read as a finding ID such as `F1` or a list position.
- Name the replies each question accepts, such as `yes`, `no`, IDs like
  `F1 F3`, `none`.
- End each question with `Recommended: <answer>`, or with "No recommended
  answer" when it has none.
- At most 4 questions in one message; the rest wait for the next message,
  where the letters start again at A.
- A message with more than one question ends with: "Reply `yes` to accept
  every recommendation, or answer each by letter (`A: F1`, `B: no`)." A
  message with one question has no such line.

For example:

```text
A. Push `feat/todo-export` and open a PR? Replies: `yes`, `no`. Recommended: yes
B. Which should I fix? Replies: IDs like `F1 F3`, `none`. Recommended: F1 F2

Reply `yes` to accept every recommendation, or answer each by letter (`A: F1`, `B: no`).
```

## Reading a reply

- Read a reply only against the stated replies of the latest message, with
  case ignored.
- A bare `yes`, `y` or `ok` takes the recommendation of every question in
  that message, and of no other message. It never answers a question with
  no recommended answer: that one stays open, and `B: yes` answers it.
- `yes` with lettered answers (`yes, B: no`) takes the lettered answers and
  the recommendation for every other question.
- Lettered answers alone (`A: yes B: no`) answer only those questions; ask
  the unanswered ones again.
- With one question, a bare accepted reply (`no`, `F1 F3`) answers it.
  With more than one question, any bare reply other than `yes`, `y` or
  `ok` (such as `no` or `F1 F3`) is unclear.
- IDs may be split by spaces, commas or `and`; a range `F1-F5` means every
  listed ID in it.
- Keep the valid parts of a reply; re-ask only the unclear questions.
- Unclear is also a letter answered twice (`A: yes A: no`), or a reply such
  as `1`, a letter that was not asked, or an ID not in the list. Ask once
  more, short, repeating the accepted replies. Never guess.
- After a second unclear reply the question stays unanswered: its item
  stays `Not fixed: waiting for your choice` where the skill has that rule;
  otherwise stop and end with the one `Next:` step (D0023).

## Safe defaults

- A choice with a safe default that needs no new dependency (such as a
  missing test command: `<interpreter> -m unittest`, `node --test`) is
  stated, not asked: say "I'll use `<default>`; say no to change it." and
  go on.
- When that statement shares a message with lettered questions, it gets
  its own letter with the replies `ok` (Recommended) and `change`; a bare
  `yes` accepts it. In Claude Code it is one more picker question in the
  same AskUserQuestion call: "Use `<default>` for tests?" with "Yes
  (Recommended)" and "Change it".
- A `no` (or `change`) asks for the value as an open question.
- With no safe default (no interpreter found, a new dependency needed), ask
  as before. A choice that installs anything, pushes, approves, waives or
  changes a version is always asked.

## Free text and owner steps

- A waiver reason is typed by the user and used word for word: no letter,
  no picker, no recommendation. Ask it by ID: "Why not fix <id>? Type the
  reason."; the user answers `<ID>: <reason>`, and one reason may cover a
  group they name.
- A bare `yes` or an empty reason is never a reason: re-ask once as above;
  after a second one the item stays `Not fixed: waiting for your choice`.
- A human-only step (`approve`, `waive`, `accept`) is shown as the one
  `Next:` line with the owner command, never as a picker option.
- Record each question the skill counts with
  `specone metrics add <ID> --question - --json` before the message that
  asks it, a re-ask included.
