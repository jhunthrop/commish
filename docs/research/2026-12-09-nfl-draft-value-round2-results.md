# NFL draft values, round 2: results (Lane 312)

Run 2026-12-09 under [the round 2 preregistration](2026-12-09-nfl-draft-value-round2-preregistration.md)
and its amendment R2-A1, with `python -m research.draftsim.value --task gates-round2`. The numbers are
copied from [2026-12-09-nfl-draft-value-round2-results.json](2026-12-09-nfl-draft-value-round2-results.json).
The void first execution (R2-A1, a units error) is kept as
[2026-12-09-nfl-draft-value-round2-void-run.json](2026-12-09-nfl-draft-value-round2-void-run.json) and is not
a result.

Data: the lane's database `lane312_r2` on the test server. It was rebuilt at the merged schema (revision
0029), loaded by Lane 311's ingests from main on 2026-12-09, with the league cap derived as in the last
section below. The round 1 gates record was copied in unchanged.

## Verdict: fail. The `trade:margin` fallback stays

| | Needed | Test drafts 2021 to 2025 |
|---|---:|---:|
| Real trades, both sides accept | 0.80 | 0.426, fail |
| Lopsided offers declined | 0.95 | 0.623, fail |

m0 was not found. No grid value up to 6 had the fit drafts (2015 to 2020, all six built) decline 95% of
their lopsided offers, so m0 is 6, as preregistered. No gates record was published, so the pack keeps
round 1's record: m0 = 0 and the fallback "Computer teams may turn down some trades real teams made".

## Per draft, at m0 = 6

| Draft | Set | Trades | Dropped | Both accept | Lopsided declined |
|---|---|---:|---:|---:|---:|
| 2015 | fit | 24 | 0 | 0.375 | 0.700 |
| 2016 | fit | 26 | 0 | 0.269 | 0.775 |
| 2017 | fit | 38 | 0 | 0.263 | 0.800 |
| 2018 | fit | 38 | 0 | 0.289 | 0.690 |
| 2019 | fit | 41 | 0 | 0.366 | 0.720 |
| 2020 | fit | 29 | 1 | 0.276 | 0.710 |
| 2021 | test | 30 | 1 | 0.367 | 0.605 |
| 2022 | test | 30 | 0 | 0.300 | 0.745 |
| 2023 | test | 45 | 0 | 0.467 | 0.585 |
| 2024 | test | 29 | 0 | 0.483 | 0.565 |
| 2025 | test | 35 | 0 | 0.486 | 0.615 |

## The premium

Real trades received 1,013 current picks. In 99.6% of them the receiving team's target value was above
the pick's slot value, and the median premium was 5.4 points ($5.4M of weighted surplus).

## Diagnostics (not a gate), on the test drafts

Across the two teams' frames, 98.8% of real trades are positive-sum, against 34% in round 1. The
premium does what the ruling expected for real trades. With a constant margin, which may go below zero
in this sweep only:

| Margin | Real both accept | Lopsided declined |
|---:|---:|---:|
| 0 | 0.905 | 0.293 |
| -1 | 0.941 | 0.245 |
| -2 | 0.959 | 0.156 |
| -3 | 0.970 | 0.091 |
| -4 | 0.970 | 0.037 |
| -5 | 0.970 | 0.012 |
| -6 | 0.970 | 0.004 |
| -8 | 0.970 | 0.000 |
| -10 | 0.976 | 0.000 |

Round 1 had the opposite problem: lopsided offers were declined, and real trades were not accepted.
Round 2 accepts real trades at 0.905 with a margin of 0, but the same premium reaches the lopsided
offers, whose losers mostly receive current picks too, and they now accept 71% of them. The premium is
nearly universal, not specific to a target, for two reasons:

1. **It is a best case, not an expectation.** The maximum over every prospect placed at the slot or later
   picks the best position to this team at its best available place, and need raises it further. The
   slot value is the average over the positions actually taken at that slot.
2. **It counts a season the slot value does not.** The target counts prospect worth for seasons k = 0 to 4
   as preregistered, but `slot_value` counts zero after the four rookie seasons. So the target has a
   fifth season of worth with no rookie cap against it.

Both follow from the preregistered definition, not from a coding error. A third round would need a
target that is specific to a trade-up: for example, valuing the pick at the prospect the team expects
to take there (the next placed prospect at its top-need position), over the same four seasons as the
slot value, and applying the same lens to the picks it sends. Lopsided offers would then gain nothing
from a premium they are not built around. That is for the coordinator to rule on. This round may not
refit after seeing its result.

## The league cap (coordinator item 3)

`research/draftsim/cap_league.py` derives each season's cap from the contract lines. A line's
`cap_number / cap_percent` is its club's adjusted cap, rollover included. Each candidate below is
compared with the league's announced caps 2013 to 2025. The announced figures appear only in this check
and never in code.

| Derivation | Mean abs. error | Worst |
|---|---:|---:|
| median over all lines (Lane 311's first) | 2.81% | 5.43% |
| clubs' medians, 0th percentile (the smallest club) | 1.99% | 9.90% |
| clubs' medians, 10th percentile, lines of 3% or more (Lane 311's merged rule) | 0.60% | 1.65% |
| clubs' medians, 15th percentile, lines of 3% or more | 0.52% | 1.67% |
| **clubs' medians, 15th percentile, lines of 5% or more (adopted)** | **0.50%** | **1.23%** |
| clubs' medians, 50th percentile | 2.84% | 5.27% |

The grid covered line floors of 1, 3 and 5% and percentiles 0, 0.05, 0.1, 0.15, 0.2, 0.25 and 0.5. The
adopted rule's error by season, in percent of the announced cap:

| 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| +0.1 | -0.7 | +0.3 | +0.1 | -0.0 | +0.4 | +1.2 | +0.6 | +1.2 | -0.3 | -0.7 | +0.3 | +0.6 |

The 2 to 3% excess the coordinator saw came from the first derivation, the median over all lines. The
rule merged to main had already cut that to 0.60%. The adopted rule derives $281.0M for 2025 and
$302.9M for 2026. The choice of floor and percentile was made on the same 13 seasons it is scored on,
and with two parameters on a small grid, the gain over the merged rule is within noise.
