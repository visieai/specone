<!-- Part of the specone:spec skill; read only when SKILL.md sends you here. -->

## Reopen (`/specone:spec <ID>`)

Ask every question as [questions.md](questions.md) says: with the
AskUserQuestion tool when it is present, else as lettered text.

An ID resumes the spec where it is, or reopens it for a change.

1. Run `specone state get <ID> --json`. If it prints `specone.error/1` (an
   unknown ID): say no spec with that ID exists, change no file, and
   offer to start a new spec with that ID in one line, for example "No spec
   with the ID NOPE exists; nothing was changed. Start a new spec with the
   ID NOPE? Recommended: yes." Wait for the answer. On yes, ask for the idea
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
   `next: "spec"`). By its state:
   - `approved` to `verifying`, or `done`: edit the ACs, run
     `specone validate <ID> --json` and fix its errors (at most 3 rounds),
     then run `specone amend <ID> --note - --json` (stdin: the reason). It adds the
     History line and moves the spec to `spec_review` (`done` through
     `draft`); the CLI clears the approval. Add `--source <SRC>` only when
     the AC edit describes behavior that spec SRC already built and proved,
     as SRC's spec names in its "Amends" line; never for a fix or a new
     behavior. After approval such a spec goes straight to `verifying`
     with SRC's proof. If `--source` is refused, amend without it.
     Never show `specone amend` to
     the user; show the changed ACs. If it fails, show its `error`
     and go to **Finish**.
   - `draft`, `spec_review`: leave it. Edit the spec.
   - `blocked`, `cancelled`: make no move; as in step 2.

   Never edit the state file.
4. Run steps 6 to 8 of **New spec** (validate, lane and size, move to
   review; a spec already in `spec_review` stays) and all of **Review and
   approval**. `specone approve` is required again.
