# Three free seats: a planner/builder/checker factory

Dark Factory Hackathon submission by team **Trace Doctor Factory**
(solo entrant). Track: Exposure. Model spend: **$0 USD** (free tiers).

## What this is
A three-seat BAND factory — planner, builder, and an independent
checker probing boundaries and data consistency — first proven
end-to-end on the toy track, then dispatched at the formal Exposure
track. Generic mandates (no task details), clean-container checks.
No stage code was hand-written by a human; humans wrote only
README.md and FACTORY.md.

## Honest result
Best official-harness run (2026-12-21): stage-1 3/8, stage-2 1/12,
stage-3 1/6; highest contiguous stage 0, claimed stage none.
The factory produced all three stage services autonomously but did
not pass the harness. Free-tier quota exhaustion (daily request cap
and per-minute token cap) repeatedly stalled the seats; the human
sent recovery/reminder messages after runtime restarts, so this run
was not zero-steering — see room.json for the full transcript.

## Layout
- `FACTORY.md` — seat design, costs, failure handling
- `mandates/` — generic seat mandates as dispatched
- `room.json` — full formal-room transcript (1,868 messages)
- `usage.json` — usage record
- `stage-1/`, `stage-2/`, `stage-3/` — seat-built services
  (Dockerfile + RUN.md + server.py each)
- `LICENSE` — MIT
