# NFL draft values: results (Lane 312)

Run 2026-12-09 under the preregistration
[2026-12-09-nfl-draft-value-preregistration.md](2026-12-09-nfl-draft-value-preregistration.md) and its
amendments A1 to A3. Command: `python -m research.draftsim.value --task gates`, gates record version 1.
The numbers below are copied from
[2026-12-09-nfl-draft-value-results.json](2026-12-09-nfl-draft-value-results.json), which that run wrote.

Data: the lane's own copy of the dev store (players, nflverse games and roster weeks, draft picks)
plus nflverse snap counts and weekly stats for 2013 to 2026 in `nfl_player_seasons`, and Lane 311's
contracts, cap history, rookie scale, trades and pick ownership loaded by Lane 311's ingests from its
branch. Lane 311 is not yet on main, so these tables came from its branch, not from dev.

## Summary

| Gate | Result | Piece on fallback |
|---|---|---|
| 2.1 Value model, 14 positions | all pass | none |
| 2.2 Picks (board against slots) | not run: no archived board before a draft | the pick gate runs after the 2027 draft |
| 2.3 Trades, lopsided offers declined | 1.000, pass | |
| 2.3 Trades, real trades both accept | 0.009, fail (needs 0.80) | `trade:margin`, label "Computer teams may turn down some trades real teams made" |

The fallback the pack carries: `trade:margin` with the label above. No position is on its fallback
dollar line.

## 2.1 Value model

Leave one season out over target seasons 2015 to 2025, projection against last season's value.
"Pairs" counts (player, target season) rows across the folds.

| Position | Pairs | Model RMSE | Baseline RMSE | Folds won | Result |
|---|---:|---:|---:|---:|---|
| QB | 562 | 0.447 | 0.491 | 11 of 11 | pass |
| RB | 1147 | 0.222 | 0.254 | 11 of 11 | pass |
| WR | 1841 | 0.306 | 0.348 | 11 of 11 | pass |
| TE | 1084 | 0.277 | 0.312 | 11 of 11 | pass |
| OT | 1143 | 0.401 | 0.464 | 11 of 11 | pass |
| IOL | 1613 | 0.429 | 0.505 | 11 of 11 | pass |
| EDGE | 1308 | 0.305 | 0.346 | 11 of 11 | pass |
| IDL | 1392 | 0.265 | 0.310 | 11 of 11 | pass |
| LB | 2027 | 0.307 | 0.343 | 11 of 11 | pass |
| CB | 1748 | 0.387 | 0.452 | 11 of 11 | pass |
| S | 1286 | 0.341 | 0.397 | 11 of 11 | pass |
| K | 357 | 0.525 | 0.644 | 11 of 11 | pass |
| P | 356 | 0.439 | 0.484 | 11 of 11 | pass |
| LS | 335 | 0.118 | 0.129 | 9 of 11 | pass |

Ridge (penalty 1.0, standardised features, with means and scales in the JSON), fitted on targets 2014
to 2025:

| Position | Fit rows | Intercept | v1 | v2 | v3 | h1 | h2 | v1h1 | v1h2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| QB | 1116 | 0.358 | 0.353 | 0.084 | -0.004 | -0.042 | 0.011 | -0.006 | -0.008 |
| RB | 2469 | 0.153 | 0.166 | 0.020 | 0.009 | -0.016 | 0.002 | -0.043 | 0.023 |
| WR | 3448 | 0.261 | 0.282 | 0.051 | 0.006 | -0.031 | 0.008 | -0.060 | 0.018 |
| TE | 1973 | 0.237 | 0.233 | 0.031 | 0.031 | -0.050 | 0.030 | -0.019 | -0.024 |
| OT | 1867 | 0.385 | 0.246 | 0.065 | 0.008 | -0.059 | 0.002 | -0.037 | 0.025 |
| IOL | 2656 | 0.379 | 0.253 | 0.047 | 0.022 | -0.076 | 0.014 | -0.026 | -0.009 |
| EDGE | 2174 | 0.281 | 0.233 | 0.059 | 0.002 | -0.057 | 0.019 | -0.029 | -0.001 |
| IDL | 2289 | 0.248 | 0.221 | 0.062 | 0.023 | -0.036 | 0.012 | -0.042 | -0.005 |
| LB | 3893 | 0.259 | 0.221 | 0.050 | 0.007 | -0.051 | 0.018 | -0.036 | 0.016 |
| CB | 3203 | 0.283 | 0.218 | 0.044 | 0.023 | -0.057 | 0.011 | -0.023 | 0.009 |
| S | 2284 | 0.307 | 0.225 | 0.027 | 0.022 | -0.085 | 0.031 | -0.012 | 0.002 |
| K | 574 | 0.584 | 0.256 | 0.112 | -0.015 | 0.025 | -0.083 | -0.041 | 0.056 |
| P | 505 | 0.651 | 0.338 | 0.030 | 0.030 | -0.100 | 0.025 | 0.030 | -0.014 |
| LS | 482 | 0.276 | 0.097 | -0.003 | -0.007 | 0.018 | -0.042 | -0.003 | 0.007 |

The age terms carry the decline: `h1` (years past 27) is negative at every position but K, P and LS,
and `v1h1` is negative at every position but P, so a good player's value fades faster after 27.

## Value to dollars

Share of the cap per unit of projected value, veteran contracts signed in the three league years
before the draft (2023 to 2025 for the live pack). The fallback line uses last season's value in
place of the projection and is used only for a position that fails 2.1 (none does).

| Position | a | b | Floor | Contracts | Pooled | Fallback a | Fallback b |
|---|---:|---:|---:|---:|---|---:|---:|
| QB | -0.0118 | 0.1582 | 0.0011 | 294 | no | -0.0043 | 0.1380 |
| RB | -0.0007 | 0.0531 | 0.0009 | 651 | no | 0.0007 | 0.0361 |
| WR | -0.0034 | 0.0770 | 0.0009 | 1115 | no | -0.0001 | 0.0479 |
| TE | -0.0014 | 0.0485 | 0.0009 | 474 | no | 0.0005 | 0.0340 |
| OT | -0.0080 | 0.0746 | 0.0009 | 493 | no | -0.0001 | 0.0523 |
| IOL | -0.0048 | 0.0459 | 0.0009 | 618 | no | 0.0015 | 0.0249 |
| EDGE | -0.0094 | 0.1004 | 0.0009 | 590 | no | -0.0014 | 0.0638 |
| IDL | -0.0051 | 0.0788 | 0.0009 | 886 | no | -0.0018 | 0.0504 |
| LB | -0.0003 | 0.0324 | 0.0010 | 721 | no | 0.0021 | 0.0208 |
| CB | -0.0035 | 0.0505 | 0.0009 | 968 | no | 0.0011 | 0.0300 |
| S | -0.0027 | 0.0422 | 0.0009 | 575 | no | 0.0016 | 0.0216 |
| K | -0.0028 | 0.0156 | 0.0009 | 149 | no | 0.0015 | 0.0061 |
| P | 0.0010 | 0.0070 | 0.0011 | 84 | no | 0.0025 | 0.0034 |
| LS | 0.0015 | 0.0102 | 0.0012 | 105 | no | 0.0019 | 0.0078 |

QB's slope is the steepest (a QB at V = 1.0 is worth about 14.6% of the cap), and the specialists'
slopes are about one tenth of it.

## Prospect curve

`V = c + s x log(slot)` per position and season after the draft (k = 0 is the rookie season), fitted
on drafts 2013 to 2021. K, P and LS have too few picks and share their group's (specialists) fit.

| Position | Picks | k=0 (c, s) | k=1 (c, s) | k=2 (c, s) | k=3 (c, s) | k=4 (c, s) |
|---|---:|---|---|---|---|---|
| QB | 102 | 0.70, -0.124 | 1.21, -0.224 | 1.06, -0.199 | 0.96, -0.170 | 0.79, -0.145 |
| RB | 205 | 1.24, -0.216 | 1.23, -0.211 | 1.21, -0.209 | 1.14, -0.198 | 0.99, -0.177 |
| WR | 289 | 1.21, -0.207 | 1.45, -0.244 | 1.45, -0.250 | 1.27, -0.220 | 1.25, -0.215 |
| TE | 124 | 1.20, -0.207 | 1.26, -0.207 | 1.35, -0.218 | 1.42, -0.234 | 1.56, -0.275 |
| OT | 153 | 1.13, -0.190 | 1.23, -0.192 | 1.13, -0.168 | 0.99, -0.143 | 0.96, -0.146 |
| IOL | 223 | 1.56, -0.265 | 1.43, -0.220 | 1.40, -0.220 | 1.50, -0.237 | 1.34, -0.207 |
| EDGE | 271 | 0.84, -0.141 | 0.97, -0.155 | 0.92, -0.146 | 1.03, -0.167 | 1.16, -0.195 |
| IDL | 199 | 0.91, -0.155 | 1.17, -0.197 | 1.34, -0.227 | 1.26, -0.214 | 1.32, -0.236 |
| LB | 217 | 1.25, -0.218 | 1.40, -0.239 | 1.40, -0.240 | 1.32, -0.223 | 1.11, -0.182 |
| CB | 334 | 1.29, -0.224 | 1.36, -0.230 | 1.24, -0.201 | 0.90, -0.139 | 1.14, -0.193 |
| S | 128 | 1.51, -0.258 | 1.68, -0.263 | 1.33, -0.204 | 1.44, -0.222 | 1.29, -0.206 |
| K | 16 | 1.95, -0.265 | 1.21, -0.133 | 1.90, -0.237 | 2.17, -0.317 | 2.31, -0.345 |
| P | 16 | 1.95, -0.265 | 1.21, -0.133 | 1.90, -0.237 | 2.17, -0.317 | 2.31, -0.345 |
| LS | 8 | 1.95, -0.265 | 1.21, -0.133 | 1.90, -0.237 | 2.17, -0.317 | 2.31, -0.345 |

## Pick persistence and the cap

rho 0.371, residual 8.62 slots, seasons 2016 to 2025, cap growth 1.0782. `rho` is the correlation of a team's win percentage with its next season's, and the residual is the
spread of next season's rank around the rank regressed toward the middle by `rho`.

Cap by league year (2022 to 2026 known from Lane 311's table, then the median growth over ten years,
leaving out 2021 and 2022):

| Season | Cap ($M) |
|---|---:|
| 2022 | 211.0 |
| 2023 | 228.4 |
| 2024 | 259.8 |
| 2025 | 286.3 |
| 2026 | 314.1 |
| 2027 | 338.7 |
| 2028 | 365.1 |
| 2029 | 393.7 |
| 2030 | 424.4 |

A trial pack of the 2024 draft priced slot 1 at 51.7 points, slot 32 at 18.7 and slot 224 at 0.7
(points are $1M of surplus over the rookie scale, in each season's own cap dollars).

## 2.3 Trades

Ten past drafts, each priced from a pack rebuilt as of its April 1. Window trades are dated April 15
to May 5 and include a pick in that draft. A trade is dropped when one of its assets cannot be priced
(a player with no contract in the pack). There were 200 lopsided offers per draft with seed 20261209.

| Draft | Trades | Dropped | Both accept | Lopsided offers | Lopsided declined |
|---|---:|---:|---:|---:|---:|
| 2016 | 26 | 0 | 0.000 | 200 | 1.000 |
| 2017 | 38 | 0 | 0.000 | 200 | 1.000 |
| 2018 | 38 | 0 | 0.026 | 200 | 1.000 |
| 2019 | 41 | 0 | 0.000 | 200 | 1.000 |
| 2020 | 29 | 1 | 0.000 | 200 | 1.000 |
| 2021 | 30 | 1 | 0.067 | 200 | 1.000 |
| 2022 | 30 | 0 | 0.000 | 200 | 1.000 |
| 2023 | 45 | 0 | 0.000 | 200 | 1.000 |
| 2024 | 29 | 0 | 0.000 | 200 | 1.000 |
| 2025 | 35 | 0 | 0.000 | 200 | 1.000 |

Overall: m0 = 0.0 (the lowest value on the grid, and it already declines every lopsided offer). Real
both-accept 0.009 (3 of 341), lopsided declined 1.000. The real-trade half of 2.3 fails.

### Why it fails, and what it means (diagnostic, not a gate)

Contracts section 2 has a team accept only when its own gain is above its margin, and the margin is
at least 0. In the value frame, a real draft-window trade is close to even: the median neutral gap is
1.7 points. Each side's need and weights move its gain by about that much, so in most real trades one
side comes out a little behind. Across the two frames, 34% of real trades are positive-sum, so no
margin of 0 or more can have both sides accept more than about a third of them. The run printed this
sweep with a constant margin allowed below zero, which the contract does not allow:

| Margin | Real both accept | Lopsided declined |
|---:|---:|---:|
| 0 | 0.009 | 1.000 |
| -1 | 0.328 | 0.906 |
| -2 | 0.543 | 0.648 |
| -3 | 0.674 | 0.384 |
| -4 | 0.760 | 0.185 |
| -5 | 0.818 | 0.090 |
| -6 | 0.859 | 0.042 |
| -8 | 0.906 | 0.011 |
| -10 | 0.935 | 0.003 |

No single margin passes both halves: the 80% real rate needs about -5, where lopsided declines are
only 9%. Real teams accept trades the value frame calls small losses, so the gap between real trades
and lopsided offers is about who gains and the size of the loss, not just its sign. That is a design
question for the spec (for example, a tolerance that scales with the size of the trade, or a
team-specific taste term). It is not a refit this lane may make after seeing the results. Per the spec,
the pack ships with m0 = 0 and the `trade:margin` fallback label, so the engine's computer teams turn
down most trades a real team would have made, and they never accept a lopsided one.

## 2.2 Picks

The gate compares the consensus board's rank to the slot a player went. The store has no board
archived before a past draft (Lane 311 skipped both board sources), so 2.2 cannot run. It runs on the
2027 draft against the board the pack carries.

