# Questions

The rule for every question an asking skill asks. It ships once per skill
tree; each asking skill points to it.

- **Picker:** when the AskUserQuestion tool is present, ask each fixed-option question (yes/no, a pick of listed items) with it; open questions (what the feature should do, a version the owner types) stay text. Give 2 to 4 options, the recommended option first with "(Recommended)" at the end of its label; a question with no recommended answer (a major or deprecated upgrade) marks no option "(Recommended)". At most 4 questions per call; the rest go in the next call.
- **A pick of listed items:** 0 items: do not ask; say "Nothing to fix." and go on. 1 item: a yes/no question. 2 to 4 items: one multi-select question, one option per item, each suggested item marked "(Recommended)"; picking none is typed as `none` under "Other". More than 4 items: offer sets (the step names them), the suggested set first; leave out a set that is empty or the same as an earlier option; when the suggested set is empty, "None" is the recommended option; after "Choose items", ask one text question that lists the IDs.
- Text typed under "Other" is read like a text reply. A picker that is dismissed, errors or is denied: ask it once more as lettered text.
- **Lettered text** (without the picker, headless included): start each question with a letter `A.`, `B.`, ..., never a number, so a reply is never read as a finding ID such as `F1`. Name the replies it accepts (`yes`, `no`, IDs like `F1 F3`, `none`) and end it with `Recommended: <answer>`, or "No recommended answer" when it has none. At most 4 questions per message; the rest wait for the next message, where the letters start again at A. A message with more than one question ends with "Reply `yes` to accept every recommendation, or answer each by letter (`A: F1`, `B: no`)."; a message with one question has no such line.
- **Open questions:** an open question (a typed answer, such as what the feature should do, a version or a test command) ends with `Recommended: <answer>`, the answer you would pick from what you read, or "No recommended answer" only when you have nothing to base one on. A bare `yes`, `y`, `ok` or `recommended` takes that recommendation; any other reply is the user's own answer, used word for word. A waiver reason (below) has no recommendation.

## Reading a reply

- Read it only against the stated replies of the latest message, case ignored.
- A bare `yes`, `y`, `ok` or `recommended` takes the recommendation of every question in that message, and of no other message. It never answers a question with no recommended answer: that one stays open, and `B: yes` answers it.
- `yes` with lettered answers (`yes, B: no`) takes the lettered answers and the recommendation for the rest. Lettered answers alone (`A: yes B: no`) answer only those questions; ask the rest again.
- With one question, a bare accepted reply (`no`, `F1 F3`) answers it. With more than one, any bare reply other than `yes`, `y`, `ok` or `recommended` (such as `no` or `F1 F3`) is unclear.
- IDs may be split by spaces, commas or `and`; a range `F1-F5` means every listed ID in it.
- Unclear: `1`, a letter that was not asked, an ID not in the list, or a letter answered twice (`A: yes A: no`). Keep the valid parts and re-ask only the unclear questions, once, short, repeating their accepted replies. Never guess. After a second unclear reply the question stays unanswered: its item stays `Not fixed: waiting for your choice` where the skill has that rule; otherwise stop and end with the one `Next:` step (D0023).

## Safe defaults, free text and owner steps

- A choice with a safe default that needs no new dependency (a missing test command: `<interpreter> -m unittest`, `node --test`) is stated, not asked: say "I'll use `<default>`; say no to change it." and go on. Among lettered questions it gets its own letter with the replies `ok` (Recommended) and `change`, and a bare `yes` accepts it; in Claude Code it is one more picker question in the same call, "Use `<default>` for tests?", with "Yes (Recommended)" and "Change it". A `no` (or `change`) asks for the value as an open question.
- With no safe default (no interpreter found, a new dependency needed), ask. A choice that installs anything, pushes, approves, waives or changes a version is always asked.
- A waiver reason is typed by the user and used word for word: no letter, picker or recommendation (only the security skill's triage plan proposes a report-only reason). Ask it by ID, with the reason type in the same question, "Why not fix <id>? Type false-positive, accepted-risk or wont-fix, then the reason."; the user answers `<ID>: <type> <reason>` (`false-positive`: the finding is wrong; `accepted-risk`: it is real, and we accept the risk; `wont-fix`: it is real, and we will not fix it), and one type and reason may cover a group they name. A typed waiver in the security skill (a single step 5 item or the step 6 `waive` choice) takes no type: ask "Why not fix <id>? Type the reason." and the user answers `<ID>: <reason>`. A bare `yes` or an empty reason is no reason: re-ask once; after a second one the item stays `Not fixed: waiting for your choice`.
- Record each question the skill counts with `specone metrics add <ID> --question - --json` before the message that asks it, a re-ask included.

## The last line

- A reply that waits for the owner ends with `` Next: `<text>` ``: exactly what the owner types, which is a command, the recommended answer (such as `yes` or `F1 F3`), or an answer template with known values filled in and a single unfinished field at the end (`F2: ` or `/specone:fix `); never a `<placeholder>`. Say above a template what to append before submitting; an unfilled template never confirms a choice. Reply instructions go above that line. A lettered question's `Recommended:` answer is its `Next:` text.
- No `Next:` line only for a question asked in the picker (the picker is the input) or a reply that waits only for this skill's own running agents.

## Owner steps

- A human-only step (`approve`, `waive`) is shown as the one `Next:` line with the owner command, never as a picker option: in the Claude Code plugin `owner_command`; if this skill is named `specone-<name>`, `! ` followed by the exact `cli_command`, with this line right above the `Next:` line: "Copy only the command starting with `!` in the local Codex CLI or another tool with shell mode. Put no space before the `!`. In a terminal, drop the `!`."
- If the owner sends anything other than its result (the command as chat, "run it for me"), show the `Next:` line again, with the line about `!` when the command starts with `!`. Never offer, agree or ask to run `specone approve`, `specone findings waive` or `specone audit waive` for the owner.
- Before going on, re-read the target (state, findings or audit waiver) and require the expected change for the same ID and revision; a pasted command, a claim of success or `done` alone is not enough. When the target changed, show the fresh next step from `specone next --json`, not the old command.
