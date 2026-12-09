# NFL draft: who each team re-signs, results (Lane 318)

Run once on 2026-12-09 under [the preregistration](2026-12-09-nfl-draft-resign-preregistration.md),
`python -m research.draftsim.value --task resign-gate`, on the dev store (`localhost:5432/commish`, migrated to
0029 and loaded that day). The numbers are copied from
[2026-12-09-nfl-draft-resign-results.json](2026-12-09-nfl-draft-resign-results.json). The verdict went into dev's
`draftsim/gates` version 2. Production gets it when the coordinator runs the same task there.

## Verdict: fail. The labeled fallback ships

| | Needed | Holdout, expiries 2022 to 2025 |
|---|---:|---:|
| Brier skill against the position base rate | at least 0.10 | 0.070, fail |
| Calibration slope | 0.8 to 1.2 | 0.956, pass |

The model is well calibrated but does not separate re-signings from departures well enough: Brier 0.2250 against
the base rates' 0.2419, on 2,820 holdout events (4,636 training events, 2013 to 2021). The pack runs on the
fallback, past rates by position x age band x worth tercile shrunk to the position's rate, and carries the label
"Re-signing odds use past rates by position, age and play" (piece `resign`). Not a gate: that fallback scores a
Brier skill of 0.045 and a slope of 0.905 on the same holdout.

## Events

7,456 events end from 2013 to 2025. About 44% are re-signed each year (2016 is the low, 32%).

| Expiry | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Events | 226 | 297 | 389 | 476 | 586 | 615 | 608 | 692 | 747 | 714 | 695 | 709 | 702 |
| Re-signed | 0.43 | 0.41 | 0.45 | 0.32 | 0.45 | 0.46 | 0.47 | 0.46 | 0.44 | 0.42 | 0.45 | 0.46 | 0.41 |

By deal on the whole set: veterans 0.43 (5,981), first-round rookie deals 0.50 (263), second round 0.43, rounds 3
and 4 0.38, rounds 5 to 7 0.35, undrafted deals 0.73 (223, mostly exclusive-rights tenders). Specialists are
re-signed most on the holdout (K 0.63, P 0.59, LS 0.77); linebackers and quarterbacks least (0.38).

The model's reads (standardized logistic coefficients): age lowers the odds, less steeply as he ages (age -2.34,
its square +1.84); worth raises them (+0.37); a dearer deal lowers them a little (-0.17) and seasons with the club
raise them a little (+0.10); the club's space barely matters (+0.01). Against quarterbacks on veteran deals, every
group but the specialists sits lower (-0.40 to -0.73; specialists +0.69), every rookie round sits lower (-0.63 to
-1.13) and undrafted deals sit higher (+0.72).

## The new deal's cost (an input, no gate)

On the 2,023 training re-signings, the new deal's APY share of the cap from position, worth and age has a holdout
mean absolute error of 0.0109 of the cap (1,231 holdout re-signings), about $3.6M at the projected 2027 cap. The
pack refits it on all 3,254 re-signings through 2025. Its floor is the smallest share in its training rows, which
is 0 (a few source rows carry no APY), so a fringe player's expected APY can read below the league minimum.

## What the pack does with it

See the lane report for the before and after need profiles of all 32 teams, the expiring players and the overlap
with PFF's needs. In the rebuilt 2027 dev pack, 1,271 players under contract carry `resign` and 721 pending free
agents are listed.
