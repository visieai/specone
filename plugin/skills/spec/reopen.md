<!-- Part of the specone:spec skill; read only when SKILL.md sends you here. -->

## Reopen (`/specone:spec <ID>`)

An ID resumes the spec where it is, or reopens it for a change.

1. Run `specone state get <ID> --json`. If it prints `specone.error/1` (an
   unknown ID): say no spec with that ID exists, change no file, and
   offer to start a new spec with that ID in one line, for example "No spec
   with the ID NOPE exists; nothing was changed. Start a new spec with the
   ID NOPE? Suggested: yes." Wait for the answer. On yes, ask for the idea
   ("What should NOPE do? Suggested: <a guess from the ID>") and run **New
   spec** with that ID. On no, go to **Finish**.
2. **Resume** by the state, when the user asked for no change:
   - `approved` to `verifying`, or `blocked`: run **Build**.
   - `spec_review` with `review-request.md` next to `spec.md`: it waits for a
     developer; say so in one line and go to **Finish**.
   - `spec_review` without that file: its review is still to do; go straight
     to **Review and approval**.
   - `draft`: run `specone validate <ID> --json` first and show its errors,
     then go on with step 4.
   - `done`: ask "What should change? Suggested: <a guess from the
     request>", then step 3.
   - `cancelled`: make no move. Run `specone context <ID> --json`, show the
     state and its `allowed_next` moves, and go to **Finish**.
3. **Reopen for a change** (the user asks for one, or a step returns
   `next: "spec"`). Move it by its state, before any edit (the history then
   shows the reopen before the change):
   - `done`: `specone state set <ID> draft --by specone --note "reopened" --json`.
   - `approved`, `planned`, `implementing`, `reviewing`, `verifying`:
     `specone state set <ID> spec_review --by specone --note "reopened" --json`.
     The CLI clears the approval.
   - `draft`, `spec_review`: leave it.
   - `blocked`, `cancelled`: make no move; as in step 2.

   If a move is refused, show each `refusals[].message` and go to
   **Finish**. Never edit the state file.
4. Edit the spec, then run steps 6 to 8 of **New spec** (validate, lane
   and size, move to review; a spec already in `spec_review` stays) and all
   of **Review and approval**. `specone approve` is required again. A spec
   reopened from `done` reports `approval_stale` until the move to
   `spec_review`: expected; do not edit to fix it.
