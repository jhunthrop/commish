# NFL draft values: contract worth and the position premium (results, Lane 332)

Preregistration: `docs/research/2026-12-10-nfl-draft-contract-worth-preregistration.md` (commit eb04d6a2c, before any
fit or gate number). Numbers in `2026-12-10-nfl-draft-contract-worth-results.json`. Dev pack 2027-20261210T1734Z.

**Verdict: does not ship.** Gate 1 passes (fallback), gate 2 fails, gate 3 fails (3a, 3c), gates 4, 5 and 6 pass.

## Contract worth (section 2)

561 veterans in the pack carry `trade_worth_by_season`. Season-0 ratio of blended to model worth, median (10th to 90th
percentile): QB 1.24 (0.68 to 4.91), RB 1.36, WR 1.46, TE 1.16, OT 1.47, IOL 1.60, EDGE 1.64, IDL 1.44, LB 1.49,
CB 1.66, S 1.89, K 1.62, P 1.40, LS 1.28. The contract read lifts most veterans: the model's worth sits below what
the league pays.

- Moved most up (model to blended, season 0): Herbert 16.3 to 58.5, Hurts 18.6 to 58.5, Jackson 21.1 to 58.2, Watson
  20.7 to 54.1, Mayfield 19.4 to 49.0, Parsons 9.8 to 39.3, Garrett 9.1 to 31.2, Witherspoon 6.6 to 28.7.
- Moved most down: Steele (OT) 28.0 to 15.5, Karlaftis 40.8 to 29.7, Flournoy 18.6 to 8.1.
- Anchors: Allen 60.4 to 62.6, Burrow 55.1 to 72.3, Mahomes 57.2 to 66.2. The QB age ratio barely bites (the QB
  ridge's hinge terms are small at their level), so with the cap's growth their blended worth rises over the horizon.

## The premium `p[pos]` (section 3)

41 trades selected, 40 priced (Chubb to Miami, 2022-11-01, unpriced: a pick more than two drafts out).

| Position | n | median p_i | p |
|---|---:|---:|---:|
| QB | 7 | 3.401 | 2.4006 |
| OT | 3 | 2.734 | 1.6502 |
| IDL | 3 | 1.295 | 1.1106 |
| EDGE | 10 | 1.052 | 1.0347 |
| WR | 14 | 0.706 | 0.7834 |
| CB | 2 | 1.150 | 1.0 (under 3) |
| RB | 1 | 1.192 | 1.0 (under 3) |
| TE, IOL, LB, S, K, P, LS | 0 | | 1.0 |

Every priced trade (date, receiver from sender, position, p_i, picks given in firsts): 2016-03-09 MIA from PHI CB
Maxwell 1.27 (1.34); 2016-03-15 ARI from NE EDGE C. Jones 10.0 clip (0.74); 2016-09-03 MIN from PHI QB Bradford 10.0
clip (1.18); 2017-10-31 SEA from HOU OT D. Brown 4.191 (1.02); 2018-03-14 CIN from BUF OT Glenn 1.889 (1.54);
2018-04-04 LA from NE WR Cooks 0.623 (1.15); 2018-09-01 CHI from LV EDGE Mack 0.63 (2.22); 2019-03-13 CLE from NYG WR
Beckham 1.809 (1.79); 2019-03-13 SF from KC EDGE Ford 1.209 (0.74); 2019-04-23 KC from SEA EDGE Clark 0.996 (2.28);
2019-09-01 HOU from MIA WR Stills 6.136 (2.16); 2019-10-22 NE from ATL WR Sanu 3.951 (0.72); 2020-03-16 IND from SF
IDL Buckner 1.295 (1.33); 2020-03-16 BUF from MIN WR Diggs 1.403 (1.58); 2020-03-16 ARI from HOU WR Hopkins 0.388
(1.23); 2020-04-09 HOU from LA WR Cooks 0.692 (0.77); 2020-08-30 MIN from JAX EDGE Ngakoue 1.685 (0.83); 2021-03-17 IND
from PHI QB Wentz 3.401 (1.57); 2021-03-18 LA from DET QB Stafford 10.0 clip (2.15); 2021-06-09 TEN from ATL WR J.
Jones 0.72 (0.86); 2021-11-02 LA from DEN EDGE Miller 10.0 clip (1.16); 2022-03-08 DEN from SEA QB Wilson 1.569
(4.06); 2022-03-09 WAS from IND QB Wentz 10.0 clip (2.13); 2022-03-10 LAC from CHI EDGE Mack 1.108 (0.87); 2022-03-17
LV from GB WR Adams 0.611 (1.84); 2022-03-18 CLE from HOU QB Watson 0.498 (3.95); 2022-03-23 MIA from KC WR Hill 0.736
(2.34); 2022-04-28 PHI from TEN WR Brown 0.439 (1.63); 2022-10-20 SF from CAR RB McCaffrey 1.192 (1.48); 2023-03-10 CHI
from CAR WR Moore 0.431 (2.23); 2023-04-24 NYJ from GB QB Rodgers 1.529 (3.06); 2023-10-30 SEA from NYG IDL L.
Williams 0.825 (0.73); 2023-10-31 CHI from WAS EDGE Sweat 0.898 (0.63); 2024-03-13 NYG from CAR EDGE Burns 0.824
(1.34); 2024-04-03 HOU from BUF WR Diggs 0.459 (0.64); 2025-03-09 PIT from SEA WR Metcalf 0.781 (0.97); 2025-03-10 WAS
from HOU OT Tunsil 2.734 (1.55); 2025-08-28 GB from DAL EDGE Parsons 0.857 (1.59); 2025-11-04 IND from NYJ CB Gardner
1.029 (1.71); 2025-11-04 DAL from NYJ IDL Q. Williams 1.611 (1.34). "10.0 clip" marks a balance flat or falling in
p (the receiver also sent a player at the position, or the player adds nothing over the median club).

## Gates

1. **PASS (fallback).** Both real rates under 0.80: rule 0.0178, current 0.0118 (not lower); lopsided declined 0.955;
   m0 2.75 in both.
2. **FAIL.** Receivers accept 0 of 7, senders 1 of 7 (current reference: 1 and 6). Receivers' own-frame gains run
   -32 to -122: the trade-date packs read the incoming QB at `p x` his upgrade less his whole new cap.
3. **FAIL.** 3a: Allen, Burrow and Mahomes to Indianapolis all cost none of 8 picks (holder loss 407 to 425 points,
   16 to 17 firsts, against Indianapolis's reservation of 5.39 firsts). 3b passes (none to the top-8 club, the
   Chargers). 3c fails: Will Anderson Jr. (the top edge by trade worth) costs none to Chicago (strong) and none to
   the Chargers (weak; holder loss 92.6, reservation 1.93 firsts). 3d passes: Herbert to the Jets costs none, and the
   Jets' reservation is 7.87 firsts (their own frame values him at 240.1, the Chargers' loss is 305.9).
4. **PASS.** Every need gate on the pack: parity 0.0005, second QB by round 3 0.0% live, first-round QBs 3.89 a draft
   (history 3.13), every position count in band, K 2.00 and P 2.00.
5. **PASS on the real pack** (`go test ./internal/nfldraft` with the pack: every test but `TestRecordedAnswers`, which
   reads pack-small and passed once the fixtures were re-recorded). Crosby for a sixth: Las Vegas wants 35.3 more;
   Collins: Houston wants 12.2 more; LAC at No. 1 takes Jeremiah Smith in 91.8%; offers at No. 1 in 196 of 200;
   specialists K 2.00, P 2.00, LS 0. On pack-small: `go test ./...` passes, golangci-lint on nfldraft 0 issues,
   fixtures re-recorded, 53 web draft tests pass.
6. **PASS.** No veteran's neutral receiving value is below minus his remaining cap; Herbert's neutral value is
   41.7. Top 20: Lawrence 211.1, Prescott 182.7, Burrow 174.1, Purdy 173.1, Love 170.7, Allen 150.9, Goff 145.2,
   Mahomes 140.9, Jalen Carter 75.9, Stafford 69.5, Hurts 63.7, Darnell Wright 49.6, Will Anderson Jr. 43.0, Herbert
   41.7, Sewell 40.9, Quinnen Williams 36.4, Trent Williams 35.5, Tyler Smith 31.3, Hutchinson 29.5, Simmons 27.7.
   Bottom 10: Lane Johnson -40.7, Darnold -39.0, Willis -36.8, A.J. Brown -35.6, Pierce -34.2, Hines-Allen -32.4,
   Metcalf -29.9, Sutton -29.3, McLaurin -28.3, Hendrickson -27.4.

## The alternative `p[QB]` (section 5)

Not used. After gate 3 was read, and before gates 1, 2, 4, 5 and 6 were read, it was clear that 3c fails for every
`p[QB]` (the edge case involves no quarterback, no pick value and no margin that `p[QB]` reaches), and section 5 lets
the alternative ship only if gate 3 passes in full. Its interval `[p_fit, 10]` would also have held no root: at
`p_fit` Indianapolis already values each QB near 400 points, far above 4.5 of its firsts.

## Anchor cases in firsts (a 2028 first is 25.49 neutral points)

| Case | Neutral value | Holder loss | Receiver's gain | Cost | Receiver's reservation |
|---|---:|---:|---:|---|---:|
| Herbert to NYJ | 41.7 | 305.9 | 240.1 | none | 7.87 |
| Herbert to SF (top-8 club) | 41.7 | 305.9 | -147.2 | none | 0 |
| Allen to IND | 150.9 | 412.3 | 398.3 | none | 5.39 |
| Burrow to IND | 174.1 | 407.1 | 402.3 | none | 5.39 |
| Mahomes to IND | 140.9 | 424.8 | 392.9 | none | 5.39 |
| Anderson to CHI (strong edge) | 43.0 | 92.6 | 10.7 | none | 0.51 |
| Anderson to LAC (weak edge) | 43.0 | 92.6 | 54.7 | none | 1.93 |

The real QB trades' picks, neutral, in firsts: Bradford 1.18, Wentz 2021 1.57, Stafford 2.15, Wilson 4.06, Wentz 2022
2.13, Watson 3.95, Rodgers 3.06.

## Why it fails

The contract read and the premium fix the receiving side: a QB-needy club now values Allen at about 16 firsts and
Herbert at about 9. The holding side reads the same `p x U` loss, and the free-agency share takes back nine tenths of
the draft-year cap saving, so holders lose 12 to 17 firsts and no club's eight picks reach that. Gate 2 fails the
other way: as of their dates, the receivers' frames read the QBs they took as losses. A next round would need the
holder's loss and the receiver's gain to stop moving together, which is a change to the rule, not to `p`.
