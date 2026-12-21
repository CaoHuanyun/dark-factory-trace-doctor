# Three free seats, no steering: a planner/builder/checker factory

Dark Factory Hackathon submission by team **Trace Doctor Factory**
(solo entrant; hub registration Approved). Deadline:
2026-12-22 01:00 CST (2026-12-21 17:00 UTC).

> **Honest status — read before judging this repo.** As of the last
> verified check (2026-12-21 18:53 CST) the formal Exposure run had
> **not passed stage 1**: best harness result stage-1 3/8, stage-2
> 1/12, stage-3 1/6, `highest_contiguous` = 0. This repo makes **no
> claim that Exposure was built**. `room.json` and `usage.json` were
> still missing at assembly time and are listed as missing below —
> they have not been fabricated. `stage-1/` is the seats' own work
> copied byte-identical from their working tree (they had not
> committed it); no stage code was hand-written or edited by a human.

## What this is

A three-seat BAND factory — planner, builder, and an independent
checker probing boundaries and data consistency — proven end-to-end on
the toy track at $0 USD on free models, then dispatched hands-off at
the formal Exposure track. Generic mandates, clean-container checks,
zero human steering after dispatch. Humans write only this README,
`FACTORY.md`, `LICENSE`, and `MISSING-FILES.md`.

## How to read this repo

| Path | What it is | Status |
|---|---|---|
| `README.md` | This file: team, track, reading guide | Present |
| `FACTORY.md` | Seat design, costs, failure handling | Present |
| `mandates/planner.md` | Planner seat mandate (Harness/Model/Provider header) | Present, verbatim as dispatched |
| `mandates/builder.md` | Builder seat mandate | Present, verbatim as dispatched |
| `mandates/checker.md` | Checker seat mandate | Present, verbatim as dispatched |
| `room.json` | Full download of the formal BAND room, unchanged | **MISSING at assembly — pending export by the seats / room owner; not fabricated** |
| `usage.json` | Harness usage output | **MISSING at assembly — pending `python -m harness usage ...`; OpenCode seat costs are reported in `FACTORY.md`** |
| `stage-1/` | Seats' service (Dockerfile + RUN.md + `server.py`) | Present as byte-identical copy of the seats' uncommitted working tree; **stage-1 harness best 3/8, not passed**; never hand-written, never copied from scaffold/toy |
| `stage-2/` … `stage-4/` | Only if reached and evidenced | Not included; not passed |
| `LICENSE` | MIT, copyright Trace Doctor Factory | Present |
| `MISSING-FILES.md` | Exact list of what is missing and why | Present; remove only when the missing files land |
| `.gitignore` | Keys/env/pycache exclusions | Present |

## Stage reached

**0 contiguous stages passed.** Best harness-evidenced results at last
verified check (2026-12-21 18:53 CST): stage-1 3/8, stage-2 1/12,
stage-3 1/6, `highest_contiguous` = 0. Stage 1 has never passed.
Claim only what a harness run evidences (suite pass ≥ half per suite
up to the claimed stage); update this line only from a harness report.

## Reproduce / verify

1. Clone this repo fresh (logged-out clone must work — it is public).
2. Follow `stage-1/RUN.md` in a clean container; builds must not
   fetch at build time beyond documented third-party dependencies.
3. Run the official harness check/run against the fresh clone and
   compare with the results recorded in `FACTORY.md` (expect stage-1
   to fail at assembly-time state: best 3/8).

## Costs

Model spend so far: **$0 USD** (free tiers only). See `FACTORY.md`
for per-seat model, tokens/time (not recorded — stated as such), and
failure handling.
