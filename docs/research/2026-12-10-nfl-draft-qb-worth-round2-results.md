# NFL draft values: quarterback worth, round 2 (results)

Run once on dev (`localhost:5432/commish`) on 2026-12-10 by
`python -m research.draftsim.value --task qb-worth-round2`, after the preregistration
([2026-12-10-nfl-draft-qb-worth-round2-preregistration.md](2026-12-10-nfl-draft-qb-worth-round2-preregistration.md),
amendment A1) was committed. Every number: [2026-12-10-nfl-draft-qb-worth-round2-results.json](2026-12-10-nfl-draft-qb-worth-round2-results.json).

**Outcome: neither candidate passes. The current QB model stays.** No `draftsim/gates` version was
published (dev stays at v6), and the 2027 pack reads as it did: Herbert 16.3 points of 2027 worth, -117.6
to a receiving club.

## Part A: who owns a sack

Seasons 2013 to 2025, QBs with at least 200 dropbacks in both seasons of a pair. 2,000 bootstrap
resamples, seed 327, 95% intervals.

| Pairs | n | Players or clubs | r | 95% interval |
|---|---|---|---|---|
| QB, moved clubs | 48 | 29 QBs | 0.302 | 0.008 to 0.553 |
| QB, stayed | 264 | 70 QBs | 0.495 | 0.354 to 0.605 |
| Club, QB changed | 148 | 32 clubs | 0.204 | 0.050 to 0.343 |
| Club, QB kept | 236 | 32 clubs | 0.451 | 0.340 to 0.541 |

`w = 0.302 / (0.302 + 0.204) = 0.597`, fixed at **0.60**. Its bootstrap interval runs the whole clipped
range, 0.2 to 0.8: 48 mover pairs cannot settle the split. On our data a QB carries a little more of his
sack rate across a move than a club carries across a change of QB, so sacks are shared, the passer's
side somewhat larger, which is what published work says. The founder's question gets a measured answer
(about 60/40 toward the passer) with a wide interval.

## The gate (QB, leave one season out, 2015 to 2025, 562 player-seasons each)

| Model | Pooled RMSE | Own `V[T-1]` baseline | Ratio | Folds won vs current | Lower ratio | Verdict |
|---|---|---|---|---|---|---|
| Current (round 1) | 0.4466 | 0.4914 | 0.909 | | | stays |
| Candidate 1, full | 0.4155 | 0.4442 | 0.935 | 10 of 11 | no | **fails** |
| Candidate 2, availability and partial season | 0.4503 | 0.4914 | 0.916 | 5 of 11 | (not required) | **fails** |

Per fold (model RMSE, 2015 to 2025):

| Model | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Current | 0.508 | 0.364 | 0.493 | 0.381 | 0.509 | 0.434 | 0.475 | 0.440 | 0.453 | 0.364 | 0.472 |
| Candidate 1 | 0.400 | 0.365 | 0.443 | 0.372 | 0.463 | 0.415 | 0.460 | 0.390 | 0.453 | 0.356 | 0.438 |
| Candidate 2 | 0.491 | 0.392 | 0.491 | 0.408 | 0.484 | 0.443 | 0.483 | 0.433 | 0.460 | 0.403 | 0.461 |
| `V[T-1]`, round 1's V | 0.557 | 0.424 | 0.536 | 0.418 | 0.566 | 0.455 | 0.518 | 0.469 | 0.508 | 0.419 | 0.516 |
| `V[T-1]`, Candidate 1's V | 0.459 | 0.342 | 0.461 | 0.350 | 0.546 | 0.456 | 0.497 | 0.389 | 0.495 | 0.371 | 0.471 |

**What failed.**

- **Candidate 1** meets the brief's two conditions (lower pooled RMSE, 10 of 11 folds) and fails the
  preregistered third: its RMSE over its own persistence baseline is 0.935 against the current model's
  0.909. Its `V` is a quieter target: persistence alone scores 0.444 on it against 0.491 on round 1's `V`,
  so most of its lower RMSE is the target's narrower spread, not a better projection. Against its own
  baseline it wins 8 of 11 folds where the current model wins 11 of 11.
- **Candidate 2** projects worse: pooled 0.4503 against 0.4466, 5 of 11 folds. Per-game `V` from short
  seasons is noisy, and the games-share feature does not pay that back on complete seasons. Its
  partial-season shrink never fires in the gate (every target's `T-1` is complete), so this is a verdict
  on the availability split only.

The partial-season check was not run: `k` was fixed at 6 (no week-level value rows; preregistration).

## The cases: 2027 `V_hat` and worth in points

Before is the current model (what the pack ships). No candidate passed, so the after columns are
diagnostics, not shipped: Candidate 1 (the lower pooled RMSE, as preregistered for the case table), and
Candidate 2 beside it because it holds `V` fixed and isolates the missed-games and partial-season part.
Each column uses its own dollar line, refitted on its own `V_hat`.

| QB | V_hat now | worth now | C1 V_hat | C1 worth | C2 V_hat | C2 worth |
|---|---|---|---|---|---|---|
| Justin Herbert | 0.402 | 16.3 | 0.562 | 21.1 | 0.670 | 25.5 |
| Lamar Jackson | 0.500 | 21.1 | 0.454 | 16.5 | 0.663 | 25.2 |
| Jalen Hurts | 0.450 | 18.6 | 0.554 | 20.7 | 0.654 | 24.8 |
| Josh Allen | 1.308 | 60.4 | 0.929 | 36.5 | 1.118 | 44.0 |
| Joe Burrow | 1.199 | 55.1 | 0.948 | 37.3 | 1.076 | 42.3 |
| Patrick Mahomes | 1.244 | 57.2 | 1.022 | 40.4 | 1.121 | 44.2 |
| Dak Prescott | 1.483 | 68.9 | 1.108 | 44.0 | 1.198 | 47.4 |
| Jordan Love | 1.149 | 52.6 | 1.022 | 40.4 | 1.113 | 43.8 |
| Trevor Lawrence | 1.298 | 59.9 | 0.989 | 39.1 | 1.097 | 43.2 |
| C.J. Stroud | 1.198 | 55.0 | 1.012 | 40.0 | 1.077 | 42.4 |
| Malik Willis | 0.410 | 16.7 | 0.443 | 16.1 | 0.560 | 20.9 |

The five whose worth moves most (outside the named eleven):

| Under Candidate 1 | now | C1 | | Under Candidate 2 | now | C2 |
|---|---|---|---|---|---|---|
| Drake Maye | 51.5 | 31.9 | | Jared Goff | 58.0 | 43.3 |
| Jared Goff | 58.0 | 39.0 | | Jameis Winston | 12.2 | 26.2 |
| Brock Purdy | 61.6 | 44.2 | | Daniel Jones | 14.6 | 27.7 |
| Daniel Jones | 14.6 | 29.0 | | Carson Wentz | 1.4 | 13.7 |
| Aaron Rodgers | 15.6 | 27.9 | | Brock Purdy | 61.6 | 50.1 |

Neither candidate lifts Herbert far: 16.3 becomes 21.1 (C1) or 25.5 (C2), still well under a 58.3 cap
number. Both pull the top of the position down more than they lift him: the top QBs' `V_hat` falls and
each column's dollar line is refitted on it, so they lose 11 to 25 points each.

## The dev pack

`python -m research.draftsim --task pack --draft-year 2027` on dev, gates v6 (current QB model): pack
`2027-20261210T1509Z`, 1,299 players, 499 prospects, fallbacks `trade:margin`, `resign:interim`.
Justin Herbert: worth by season 16.3, 14.3, 14.2, 13.3, 12.2. To a receiving club, in the neutral frame
(middle window, need 1, cap number less the prorated bonus that stays behind, re-sign rights worth 0):
**-117.6**. Unchanged from the reading the founder asked about.

## Store change

`nfl_player_seasons.stats` gains `sack_yards_lost`. Dev was re-read 2013 to 2026 (2026 still reads 13
games, as of the 2026-12-09 nflverse files). Production needs the same re-read before any pack or gate
reads Candidate 1's quality; while the record says `qb_worth = 0`, nothing reads the new stat.
