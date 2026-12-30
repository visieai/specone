<!-- Part of the specone:spec skill; read only when SKILL.md sends you here. -->

## Reopen (`/specone:spec <ID>`)

Ask every question as [questions.md](questions.md) says: with the
AskUserQuestion tool when it is present, else as lettered text.

An ID resumes the spec where it is, or reopens it for a change.

1. Run `specone state get <ID> --json`. If it prints `specone.error/1` (an
   unknown ID): say no spec with that ID exists, change no file, and
   offer to start a new spec with that ID in one line, for example "No spec
   with the ID NOPE exists; nothing was changed. Start a new spec with the
   ID NOPE? Recommended: yes.", ending with `` Next: `yes` ``. Wait for the answer. On yes, ask for the idea
   ("What should NOPE do? For example: <a guess from the ID>") and run **New
   spec** with that ID. On no, go to **Finish**.
2. **Resume** by the state, when the user asked for no change:
   - `approved` to `verifying`, or `blocked`: run **Build**.
   - `spec_review` with `review-request.md` next to `spec.md`: it waits for a
     developer; say so in one line and go to **Finish**.
   - `spec_review` without that file: its review is still to do; go straight
     to **Review and approval**.
   - `draft`: run `specone validate <ID> --json` first and show its errors,
     then go on with step 4.
   - `done`: ask "What should change? For example: <a guess from the
     request>", then step 3.
   - `cancelled`: make no move. Run `specone context <ID> --json`, show the
     state and its `allowed_next` moves, and go to **Finish**.
3. **Reopen for a change** (the user asks for one, or a step returns
   `next: "spec"`). To validate, run `specone validate <ID> --json` and
   fix its errors (at most 3 rounds). By its state:
   - When the hand-over is a spec-sync "change the spec" answer, for a spec
     in `verifying` or in `blocked` with `blocked_from` `verifying`: edit
     the ACs, validate as above, and run
     `specone amend <ID> --source <ID> --note -` (stdin: the reason). When it
     exits 1 with "amend without --source to rebuild", run it once more
     without `--source`; on any other error show its `error` and go to
     **Finish**.
   - When the hand-over is a review "fix it and name it" answer (a finding
     whose fix adds a behavior no AC names): add the behavior to that AC
     (or the new AC), validate as above, and run
     `specone amend <ID> --note -` (stdin: the finding ID and the
     behavior). After the owner's approval the fix is built
     test-first under the amended AC.
   - `approved` to `verifying`, or `done`: edit the ACs, run
     `specone validate <ID> --json` and fix its errors (at most 3 rounds),
     then run `specone amend <ID> --note - --json` (stdin: the reason). It adds the
     History line and moves the spec to `spec_review` (`done` through
     `draft`); the CLI clears the approval. Never show `specone amend` to
     the user; show the changed ACs. If it fails, show its `error`
     and go to **Finish**.
   - Any other reopen of a spec `blocked` from an amendable state
     (`approved` to `verifying`): as the `approved` to `verifying` case.
   - `draft`, `spec_review`: leave it. Edit the spec.
   - Other `blocked`, `cancelled`: make no move; as in step 2.

   When the change makes an approved AC of another spec A work
   differently, do not edit A's AC text, amend or move A. Add one line to
   A's History: `- <today>: Amended by <ID>: <A-ACnn>: <what changed>. AC
   text unchanged.`

   Never edit the state file.
4. Run steps 6 to 8 of **New spec** (validate, lane and size, move to
   review; a spec already in `spec_review` stays) and all of **Review and
   approval**. `specone approve` is required again.
