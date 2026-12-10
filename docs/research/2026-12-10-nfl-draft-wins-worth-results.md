# NFL draft values: worth in wins, results (Lane 331)

Preregistration: `2026-12-10-nfl-draft-wins-worth-preregistration.md` (lock 981249889, amendment A1 2c7159b9e).
JSON: `2026-12-10-nfl-draft-wins-worth-results.json`. Dev pack `2027-20261210T1657Z`.

**Verdict: gates 1, 2, 3, 4 and 5 fail; gate 6 passes. Nothing ships.**

## 2.1 Wins per V

Club-seasons 2016 to 2025 (320; the store's games start in 2016). Target: point differential per game.
Points to wins `β` = 0.02844 win share per point a game; `G` = 17.

- Pooled: intercept -28.27, slope 1.4849 points a game per V.
- Position model (λ 100): held-out RMSE **3.666** against the pooled model's **3.865**, so the position model
  ships. It wins 9 of 10 folds (2022 the exception: 3.221 vs 3.167).

| Position | c (pts/game per V) | Wins per V | Replacement V | Replacement rows |
|---|---:|---:|---:|---:|
| QB | 2.602 | 1.258 | 0.460 | 38 |
| RB | 1.515 | 0.733 | 0.409 | 148 |
| WR | 1.356 | 0.656 | 0.436 | 297 |
| TE | 1.788 | 0.865 | 0.433 | 174 |
| OT | 1.070 | 0.517 | 0.548 | 145 |
| IOL | 1.346 | 0.650 | 0.623 | 257 |
| EDGE | 0.965 | 0.467 | 0.342 | 147 |
| IDL | 1.067 | 0.516 | 0.363 | 219 |
| LB | 1.573 | 0.760 | 0.511 | 276 |
| CB | 2.002 | 0.968 | 0.511 | 347 |
| S | 1.368 | 0.661 | 0.552 | 216 |
| K | 1.408 | 0.681 | 0.761 | 136 |
| P | 1.355 | 0.655 | 0.843 | 123 |
| LS | 1.517 | 0.733 | 0.377 | 91 |

No position pooled its replacement level (every one has at least 20 rows). QB is steepest; EDGE is the lowest.

## 2.3 Dollars per win

| Season | Spend above a minimum roster | Starters' WAR | Dollars per win | Share of cap |
|---|---:|---:|---:|---:|
| 2016 | $4.21B | 178.1 | $23.6M | 0.1521 |
| 2017 | $4.55B | 179.6 | $25.4M | 0.1519 |
| 2018 | $4.88B | 178.0 | $27.4M | 0.1541 |
| 2019 | $5.26B | 174.5 | $30.1M | 0.1581 |
| 2020 | $5.35B | 165.7 | $32.3M | 0.1618 |
| 2021 | $4.79B | 167.7 | $28.6M | 0.1547 |
| 2022 | $5.44B | 175.3 | $31.1M | 0.1497 |
| 2023 | $5.87B | 174.6 | $33.6M | 0.1507 |
| 2024 | $6.85B | 171.4 | $40.0M | 0.1560 |
| 2025 | $7.57B | 167.6 | $45.1M | 0.1607 |

`d` (mean of 2023 to 2025) = **0.15578** of the cap per win.

## 2.5 The free-agency share

**φ = 0.1085.** ESPN signings dated April 1 to September 30, 2016 to 2025: 8,775 read, 6,922 matched to a store
contract. Veteran dollars $1.65B against $15.19B of April 1 cap space (per season in the JSON).

## Gates

1. **FAIL.** Current reference: m0 2.75, real both-accept 0.0118, lopsided declined 0.955. Rule: real 0.000 (lower
   than the current reference), lopsided 1.000 at m0 6.0 (the grid's top, not found). The fallback rule applies (both
   under 0.80) and fails on the real rate. On the wins scale most current picks carry a neutral value at or below 0,
   so the rule run could draw only 22 lopsided offers over eleven drafts (200 a draft in the current run).
2. **FAIL.** Receivers accept 0 of 7, senders 2 of 7 (current reference: 1 and 6).
3. **FAIL** (3a, 3c). 3a: Allen, Burrow and Mahomes to the QB-needy club (Arizona) all cost none of 8 picks, receiving
   values -48.6, -33.8 and -107.9. 3b passes trivially (none to Green Bay). 3c: Karlaftis (KC) to Chicago (strong) none,
   to Baltimore (weak) none, so the weak club's cost does not exist.
4. **FAIL.** Second QB by round 3 after a first-round one 17.5% (want under 5%); all-rounds QB 16.0 a draft
   (history 10.08, +59%), EDGE 30.0 (+26%), K 0, P 0; Chargers at No. 1 hear an offer in 0 of 200 sessions.
   Passing: first-round QBs 3.46 a draft (band 2.35 to 3.92), Jets QB need, live need parity.
5. **FAIL on the real pack.** Fails: the three need gates above, `TestOffersReachTheMember` (round 2 21%, rounds 3 to
   7 0%), `TestSpecialistsMatchHistory` (K 0, P 0). Passes: `TestStartersAreNotGivenAway` (Las Vegas wants 12.6 more
   for Crosby, Houston 13.8 more for Collins), `TestFirstPickTakesTheBoardsFirst` (Smith 93.3%),
   `TestFirstRoundQuarterbacksMatchHistory` (3.46). On pack-small: `go test ./...`, golangci-lint (0 issues),
   check-gen, re-recorded fixtures and the 53 web draft tests pass.
6. **PASS.** Top ten by league-year worth: Prescott 66.4, Purdy 56.7, Allen 55.0, Lawrence 54.4, Goff 52.0,
   McBride (TE) 51.0, Mahomes 50.9, Burrow 48.0, Stroud 47.9, Love 44.7 (nine QBs). No K, P or LS in the top 100.

## Anchor cases (firsts; a 2028 first's mean neutral value is 4.98 points on this scale)

| Case | Neutral receiving | Holder loss | Cost | Receiver reservation |
|---|---:|---:|---|---:|
| Herbert to NYJ | -154.8 | | none | 0.00 |
| Herbert to HOU (top-8 club) | -154.8 | | none | 0.00 |
| Allen to ARI | -58.9 | 41.0 | none | 0.00 |
| Burrow to ARI | -53.8 | 28.4 | none | 0.00 |
| Mahomes to ARI | -117.7 | 22.0 | none | 0.00 |
| Karlaftis to CHI (strong) | 1.4 | 24.9 | none | 0.00 |
| Karlaftis to BAL (weak) | 1.4 | 24.9 | none | 0.27 |

**Herbert's neutral value: -154.8.** His 2027 worth is 0: his projected V sits under the QB replacement level.

The seven real QB trades' picks, in 2028-first equivalents on the current scale (the rule scale's picks are worth
about nothing, so its counts read near 0 or negative): Bradford 1.18, Wentz 2021 1.57, Stafford 2.15, Wilson 4.06,
Wentz 2022 2.13, Watson 3.95, Rodgers 3.06.

## Why it fails

1. **Stars still come out at about their cap number.** Allen's 2027 worth is 55.0 against a $56M cap number,
   Mahomes 50.9 against $90M. Measured by the club-season regression, a top quarterback is about 1.4 wins above a
   near-minimum starter, and a win costs 15.6% of the cap, so his worth lands where his pay does. Clubs pay stars
   about what this regression says they win; the surplus the founder's anchors assume does not show up in it.
2. **Picks lose their value.** A prospect's worth reads the wins line at his slot's mean realised V. Most slots'
   mean V sits near replacement, so the line's floor at 0 leaves first-round slots with little worth over their
   rookie cap and later slots at 0 (slot 32's surplus is negative in four seasons). With picks near zero, no
   package of picks clears anything (gates 1 to 3), the computer stops offering after round 2, and K and P
   prospects are never taken (gate 4).
3. The free-agency share (0.1085) makes a holder value his starter more, as intended (Crosby and Collins stay put),
   but it cannot create a zone of agreement when the receiver's own value is negative.

A next round would need a prospect's worth taken as the expectation of the wins line over his slot's spread of V
(the upside that makes picks valuable), not the line at the mean, and a look at whether the club-season
regression understates stars (V's quality clip at 2.0 caps the best quarterbacks).
