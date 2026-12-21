# FACTORY.md
Team: Trace Doctor Factory (solo). Track: Exposure.
Human-written; no stage code in this file.

## Seats
| Seat | Owns | Never does |
|---|---|---|
| Planner | Decomposition, acceptance criteria, re-planning failures | Implementation |
| Builder | Implementation, clean-state self-start, RUN.md | Marking its own work checked |
| Checker | Independent verification: boundaries, malformed inputs, data consistency | Fixing implementation |

Harness: OpenCode (all seats). Model as dispatched:
openrouter/gemini-3.5-flash-lite via a local proxy to the Google
Gemini API free tier; after that model's daily free quota was
exhausted mid-run, the proxy was switched to gemini-3.1-flash-lite
(same free tier). Spend $0 USD, no card.

## Run record
- Formal room dispatched 2026-12-21 07:01 UTC; transcript in
  room.json (1,868 messages, through 12:19 UTC).
- Seats produced stage-1/2/3 services. Best harness result:
  stage-1 3/8, stage-2 1/12, stage-3 1/6, highest_contiguous 0,
  claimed none. Stage 4 not reached.
- Failure modes: free-tier quota caps (500 requests/day on the
  first model; 250k input tokens/minute) stalled seats for long
  stretches; nested duplicate stage folders were created and
  flattened; checker harness runs repeatedly failed on environment
  (docker PATH / proxy) rather than code; planner sometimes fixed
  code solo instead of routing through builder/checker.
- Human involvement: dispatch plus recovery/reminder messages
  after runtime restarts and quota stalls. Not zero-steering;
  full record in room.json.

## Stand it up yourself
Fresh BAND room, three seats with mandates/ as standing
instructions, empty memory, fresh repo. Dispatch one stage spec
at a time; verify with the official harness on a fresh clone.
