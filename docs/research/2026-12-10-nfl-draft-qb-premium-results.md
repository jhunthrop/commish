# NFL draft values: the veteran quarterback premium (results, Lane 328)

Run 2026-12-10 on dev (`localhost:5432/commish`) under
[the preregistration](2026-12-10-nfl-draft-qb-premium-preregistration.md), committed before any price was
read. Command: `python -m research.draftsim.value --task qb-premium`. Numbers are copied from
[the results JSON](2026-12-10-nfl-draft-qb-premium-results.json). Gates 2 and 3 read the engine
(`api/internal/nfldraft/qb_premium_test.go`) on dev pack `2027-20261210T1526Z`.

## Verdict: nothing ships

| | Result |
|---|---|
| Trades priced | 7 of 7 (none unpriced) |
| `q*` | 2.456 |
| 80% interval | 0.768 to 3.313 |
| Shipped `q` | **1.0** (the lower end rounds to 0.7, and the floor is 1.0) |
| Gate 1, real trades | pass (identical at `q` = 1: real 0.012, lopsided 0.955, m0 2.75) |
| Gate 2, first-round QBs | **fail**: 4.26 a draft against 2.35 to 3.92, the same with the premium at 1 |
| Gate 3, cases | reported |

The conservative rule ships `q = 1.0`, no premium, and gate 2 fails on a condition the premium does not touch.
No `draftsim/gates` record was published. Packs keep reading no premium.

## Part A: each trade

`A` is the receiving club's neutral balance with veteran quarterbacks' worth at zero, `B` what each unit of
`q` adds, both in points at the trade date's pack. "Picks given" is the neutral value of the picks the
receiver gave.

| Trade | Date | Quarterback, to | A | B | Balance at q = 1 | Picks given | q_i |
|---|---|---|---:|---:|---:|---:|---:|
| 1170 | 2016-09-03 | Bradford, MIN | -34.8 | 19.9 | -14.9 | 12.6 | 1.751 |
| 1538 | 2021-03-17 | Wentz, IND | -61.4 | 13.1 | -48.3 | 16.3 | 4.704 |
| 1537 | 2021-03-18 | Stafford, LA | 1.1 | -21.9 | -20.7 | 22.3 | 0 (B below 0) |
| 1630 | 2022-03-08 | Wilson, DEN | -79.3 | 29.9 | -49.4 | 50.5 | 2.654 |
| 1631 | 2022-03-09 | Wentz, WAS | -45.9 | 18.7 | -27.2 | 26.5 | 2.456 |
| 1639 | 2022-03-18 | Watson, CLE | -52.0 | 15.7 | -36.3 | 49.2 | 3.313 |
| 1736 | 2023-04-24 | Rodgers, NYJ | -29.8 | 38.8 | 9.0 | 44.1 | 0.768 |

- Stafford's trade sent Goff, also a veteran quarterback, whose worth in the 2021 pack exceeds Stafford's.
  A larger premium makes it worse for the Rams, so `q_i` is 0 by the preregistered rule.
- Rodgers' trade is already even at `q` = 1. The Jets also received pick 15 back, and Rodgers' 2023 Jets
  deal (signed after the trade, the preregistered limitation) lowers his cost.
- **Sensitivity, not a gate:** without conditional assets, five trades give `q*` 1.751, interval 0.406 to
  2.346, shipped `q` 1.0.

Bootstrap: 10,000 resamples, seed 20261210. With seven trades the median is the fourth, and a resample of
seven reaches the two low trades (0 and 0.768) often enough to put the 10th percentile at 0.768.

## Gate 1: round 3's trade gate

Same packs, offers and seed, once with `q` = 1 and once with the shipped `q`. With `q` = 1.0 the two runs are
the same: m0 2.75, test drafts 2021 to 2025 real both-accept 0.012, lopsided declined 0.955. Pass, trivially.

## Gate 2: position counts

200 computer drafts of the dev pack. First-round quarterbacks a draft: 4.26 with the pack's premium (1.0),
4.26 with it set to 1, and 4.26 at the diagnostic `q*` of 2.456. History is 3.133 (47 in 2012 to 2026), and
the band is 2.35 to 3.92. **Fail**, and the premium is not the cause: it never enters the pick rule, so the
count does not move. The existing all-rounds position gate on the same pack passes (quarterbacks 10.88 a
draft against history's 10.08, +8%):

| Group | Need fixed | Live | History |
|---|---:|---:|---:|
| QB | 10.55 | 10.88 | 10.08 |
| RB | 19.18 | 19.43 | 18.95 |
| WR | 27.45 | 25.86 | 28.47 |
| TE | 13.00 | 13.00 | 12.84 |
| OL | 35.31 | 35.71 | 38.44 |
| EDGE | 27.72 | 24.29 | 23.90 |
| IDL | 18.59 | 19.17 | 21.06 |
| LB | 16.90 | 20.35 | 20.88 |
| DB | 51.32 | 51.31 | 45.43 |
| K, P, LS | 1.99, 1.99, 0.00 | 2.00, 2.00, 0.00 | Lane 319 bounds |

## Gate 3: cases

From the dev pack. "Before" is the premium at 1, which is also the shipped `q`. "At q*" is a diagnostic at
2.456 and is not shipped. Worth is 2027's. Neutral is the engine's neutral receiving value. Cost is the
smallest set of the receiving club's own picks that leaves the player's club even in the neutral frame,
searched up to eight picks. The receiving club is the earliest pick's holder other than the player's club:
Miami (No. 2) for Herbert, the Chargers (No. 1) for the rest.

| Player | Worth | Neutral | Cost | Worth at q* | Neutral at q* | Cost at q* |
|---|---:|---:|---|---:|---:|---|
| Herbert (LAC) | 16.3 | -117.2 | No. 2 | 40.0 | -58.0 | Miami's 2028 and 2029 firsts |
| Allen (BUF) | 60.4 | 9.6 | none of 8 picks | 148.2 | 276.4 | none of 8 picks |
| Burrow (CIN) | 55.1 | 22.0 | 7 picks (No. 1, 2028 first, No. 34, 2028 second, 2029 first, No. 65, No. 98) | 135.2 | 274.3 | none of 8 picks |
| Mahomes (KC) | 57.2 | -45.6 | none of 8 picks | 140.6 | 205.8 | none of 8 picks |
| Jackson (BAL) | 21.1 | -47.7 | No. 1 | 51.8 | 24.2 | No. 1, No. 65 |
| Hurts (PHI) | 18.6 | -102.0 | No. 1 | 45.8 | -31.2 | No. 1 |
| Prescott (DAL) | 68.8 | 92.8 | none of 8 picks | 169.1 | 433.7 | none of 8 picks |
| Love (GB) | 52.6 | 25.3 | 6 picks (No. 1, 2028 first, No. 34, 2029 first, No. 65, 2028 third) | 129.2 | 240.2 | none of 8 picks |
| Lawrence (JAX) | 59.9 | 23.0 | 8 picks (No. 1, 2028 first, No. 34, 2028 second, 2029 first, No. 65, 2028 third, No. 98) | 147.1 | 303.0 | none of 8 picks |
| Stroud (HOU), rookie deal | 55.0 | 27.6 | No. 1 | 55.0 | 27.6 | No. 1 (no premium) |
| Murray | not under contract in the pack | | | | | |
| Willis (MIA) | 16.7 | 0.4 | No. 1 | 41.0 | 79.0 | No. 1, 2028 first |

The cost is set by the holding club's loss, not by the neutral receiving value: a starter's holding value is
floored at his on-field loss over his backup (Lane 322), so Herbert costs a top pick even while his neutral
receiving value is -117. At `q*` the premium lifts the top quarterbacks past any eight picks a club holds.

**The real trades' costs** (the picks the receiver gave, neutral value at the trade date): Bradford 12.6
(a 2017 first and a 2018 fourth), Wentz 2021 16.3 (a third and a conditional first), Stafford 22.3 (two firsts
and a third, plus Goff), Wilson 50.5 (two firsts, two seconds, a fifth, plus three players), Wentz 2022 26.5
(conditional seconds and a third, swaps back), Watson 49.2 (three firsts, a third, two fourths), Rodgers 44.1
(a first, a second, a sixth and a conditional first, with pick 15 and a fifth back).

## What it means

The measured premium is real in the middle (`q*` 2.46: five of seven trades need more than 1.7) but not
certain at the conservative end, because two of the seven trades need none. The rule the founder was promised
ships the lower end, and seven trades cannot hold that end above 1. A ruling to ship `q*` itself, or a larger
trade set (for example trades before 2016, or other quarterback trades with third-round picks), would be a
new preregistered round. Gate 2's first-round quarterback count is high on the current pack, before any
premium, and needs its own look.
