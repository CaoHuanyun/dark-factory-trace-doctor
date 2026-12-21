# Missing files — honest assembly note

Assembled 2026-12-21 ~19:10 CST, deadline 2026-12-22 01:00 CST.
Last verified run status 2026-12-21 18:53 CST: stage-1 best 3/8,
`highest_contiguous` = 0, Exposure **not** passed, spend $0 USD.

Missing at assembly (not fabricated; remove this file only when
both land, and update README/FACTORY stage + evidence lines from
the harness report / exports at the same time):

- `room.json` — full formal BAND room export (scope=full, unchanged;
  scan for credentials first, rotate + `[REDACTED]` if one slipped
  in). Pending export by the seats / room owner.
- `usage.json` — output of `python -m harness usage ...`. Pending
  generation. Until then `FACTORY.md` Costs is the record:
  $0 USD free tier, per-seat tokens/time not recorded.

Present but with disclosed provenance:

- `stage-1/` — seats' own Dockerfile/RUN.md/`server.py`, copied
  byte-identical from their uncommitted working tree (seats had not
  committed). No human hand-writing or edits. Stage-1 not passed.
- `stage-2/`, `stage-3/` — not included: not passed, and the seats'
  tree had nested duplicates (`stage-2/stage-2/`,
  `stage-3/stage-3/stage-3/`) only the seats may resolve.
