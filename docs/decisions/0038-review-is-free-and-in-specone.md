# 0038: The review Action is free and lives in the specone repo

- Status: accepted; changes D0033 items 2-3 (paid product, separate repo)
  and D0037 item 2
- Date: 2026-12-02
- Decided by: product owner ("review is also make free and add one
  specone"; motivation: "simple and faster development")

## Decision
1. The spec-aware PR review Action (was fspec-review) is free, under the
   same license as specone; users bring their own LLM API key.
   **Future (not now):** paid extra capabilities, such as review by our own
   hosted model, may come later as a separate paid part (owner, 2026-12-02:
   "future plan is add more capabilites like review from our model that
   part is paid for now dont need it"). Build nothing for it now; keep the
   free Action's code free of paid hooks.
2. It moves into the specone repo as the folder `review/`, with its own
   `action.yml`. Users write `uses: visieai/specone/review@<tag>`.
   Its specs go to `specs/features/` beside the others, and its decisions
   are kept as a record under `docs/decisions/review/`.
3. One repo means one CI, one `make check`, one CHANGELOG and one release.
   The review code keeps calling the specone CLI through its JSON output,
   the same contract any user has.
4. The old folder `/Users/mamun/fspec-review` stays on disk untouched until
   the owner deletes it; it is no longer developed.
