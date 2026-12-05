# 0027: Bounded agents, handoff thresholds and file-based sync

- Status: accepted; amended 2026-12-01 (see Amendment); partly superseded
  by 0031 (item 1: one `design.md` task per fresh agent applies only when
  there is no host plan)
- Date: 2026-12-01
- Decided by: product owner ("when an agent gets too much context and
  starts to hallucinate, hand off to a new agent at a threshold, sync
  properly, faster and with fewer tokens")

## Context
Long agent sessions fill their context window; quality drops (missed
instructions, invented facts) and every extra turn re-reads the whole
history, which costs tokens. fspec already keeps all real progress in files
(spec, state, `design.md` tasks, test runs), so a fresh agent can continue
from disk at any point.

## Decision
1. **One bounded unit per agent.** Implementation runs one task of
   `design.md` per fresh agent (tests for a task, or code for a task).
   Review runs one lens per fresh agent. The orchestrator (main session)
   keeps only short structured summaries, never full transcripts.
2. **Thresholds** (config `[agents]`, defaults):
   - `max_context_tokens = 40000`: the estimated size (characters / 4) of
     the files a unit needs, computed by `fspec context`. A larger unit is
     split into smaller tasks before an agent starts.
   - `max_tool_calls = 60`: an agent that reaches it stops and returns
     `{"status": "handoff", ...}`.
   - `max_failed_attempts = 3`: repeated failures stop the agent and go to
     the user (already in SKILL-IMPLEMENT).
3. **Handoff protocol.** An agent that stops early returns
   `{"status": "handoff", "done": [...], "next": "...", "notes": "..."}`.
   The skill runs `fspec handoff <id> --note <text>`, which writes
   `.fspec/state/<id>.handoff.md` from state on disk: lane and state, tasks
   done and next, files changed since the last green run, last test run
   result, open questions, plus the agent's note. A fresh agent starts from
   `fspec context <id>` and that note only.
4. **Summaries are capped**: an agent's returned summary is at most about
   300 words; details live in files.

## Consequences
- Lower token use and less drift, at the cost of a few more agent starts.
- The same rule applies to fspec's own development workflows (one stage
  per agent, summaries passed forward, files as the source of truth).

## Amendment (2026-12-01, product owner, cleanup proposal item 31)

One return envelope for every fspec agent. Each agent's file shows it; the
skills that start agents expect exactly this:

```json
{"status": "ok" | "blocked" | "handoff",
 "summary": "<at most about 300 words>",
 "...": "the agent's own result fields, only with ok"}
```

- `"ok"` is the only success word (not `"done"`).
- `"blocked"` adds `"reason"` and `"question"` (and may add `"context"`).
  The skill asks the user and starts a fresh agent with the answer.
- `"handoff"` adds `"done": [...]`, `"next": "..."` and `"notes": "..."`
  (item 3 above), plus any partial result.
