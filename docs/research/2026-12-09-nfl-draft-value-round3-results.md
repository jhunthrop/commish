# NFL draft values, round 3: results (Lane 312)

Run once on 2026-12-09 under [the round 3 preregistration](2026-12-09-nfl-draft-value-round3-preregistration.md),
`python -m research.draftsim.value --task gates-round3`, on the same `lane312_r2` database as round 2. The
numbers are copied from [2026-12-09-nfl-draft-value-round3-results.json](2026-12-09-nfl-draft-value-round3-results.json).
The test drafts 2021 to 2025 had already been seen by rounds 1 and 2.

## Verdict: fail. The `trade:margin` fallback stays

| | Needed | Test drafts 2021 to 2025 |
|---|---:|---:|
| Real trades, both sides accept | 0.80 | 0.006, fail |
| Lopsided offers declined | 0.95 | 0.950, pass |

m0 = 2.5 is the first grid value at which the fit drafts' lopsided offers (2015 to 2020, all six built)
are declined at least 95% of the time. No gates record was published. The pack keeps round 1's record,
with m0 = 0 and the fallback "Computer teams may turn down some trades real teams made". The contracts
§2 amendment committed with this round says that, under that fallback, the engine uses `slot_value`.
There is no round 4 today.

## Per draft, at m0 = 2.5

| Draft | Set | Trades | Dropped | Both accept | Lopsided declined |
|---|---|---:|---:|---:|---:|
| 2015 | fit | 24 | 0 | 0.000 | 0.840 |
| 2016 | fit | 26 | 0 | 0.000 | 0.980 |
| 2017 | fit | 38 | 0 | 0.000 | 0.975 |
| 2018 | fit | 38 | 0 | 0.000 | 0.995 |
| 2019 | fit | 41 | 0 | 0.000 | 0.940 |
| 2020 | fit | 29 | 1 | 0.000 | 0.970 |
| 2021 | test | 30 | 1 | 0.000 | 0.955 |
| 2022 | test | 30 | 0 | 0.000 | 0.975 |
| 2023 | test | 45 | 0 | 0.022 | 0.960 |
| 2024 | test | 29 | 0 | 0.000 | 0.930 |
| 2025 | test | 35 | 0 | 0.000 | 0.930 |

## The pick-rule values

Real trades carried 2,026 current picks, counting the sent and received sides each time. In 81.7% of them
the team's pick-rule value was above the pick's slot value, and the median difference was 1.1 points.
That is about a fifth of round 2's received-only premium (5.4 points).

## Diagnostics (not a gate), on the test drafts

49.1% of real trades are positive-sum across the two teams' frames. Round 1 had 34% and round 2 had
98.8%. With a constant margin, which may go below zero in this sweep only:

| Margin | Real both accept | Lopsided declined |
|---:|---:|---:|
| 0 | 0.089 | 0.860 |
| -1 | 0.249 | 0.762 |
| -2 | 0.479 | 0.625 |
| -3 | 0.645 | 0.488 |
| -4 | 0.728 | 0.373 |
| -5 | 0.781 | 0.295 |
| -6 | 0.822 | 0.240 |
| -8 | 0.899 | 0.150 |
| -10 | 0.929 | 0.118 |

Symmetry closed the hole round 2 left. Lopsided offers are declined again (0.86 at a margin of 0). But it
also took back most of round 2's lift for real trades: a team values the pick it sends by the same rule
as the pick it gets, so a swap of current picks is again close to zero-sum. Every round so far shows the
same trade-off. A rule that values both sides of a trade the same way leaves real trades near even, and
the accept rule then needs each side's gain to clear a margin of at least 0. A rule that favours what is
received lifts lopsided offers along with real trades.

Real draft-window trades, valued by any of the three frames, look like small losses for one side. A
frame that passes both gates would need information that tells the two apart. One example is a team's
private view of a prospect that the board does not carry, which the store does not hold. Another is a
cost of standing still, such as the value of the prospect a team would otherwise be left with.
Choosing between these is not a refit this lane may make after seeing the results. The 2027 draft's
trades will be the fresh check for whatever is ruled next.
