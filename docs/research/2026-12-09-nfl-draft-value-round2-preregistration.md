# NFL draft values, round 2: the target premium (preregistration)

Committed 2026-12-09, before any round 2 code ran and before any round 2 number was seen. Round 1 is
[2026-12-09-nfl-draft-value-preregistration.md](2026-12-09-nfl-draft-value-preregistration.md) with
amendments A1 to A3. Its results ([2026-12-09-nfl-draft-value-results.md](2026-12-09-nfl-draft-value-results.md))
stand as recorded. Its trade gate failed on real trades: both sides accepted 0.009, against 0.80 needed.

The coordinator's ruling keeps the accept rule as it is: a team accepts when gain > margin >= 0, because
a team does not knowingly lose value. The gap is in the model. A real trade-up is aimed at a target: the
team values the pick at what its best remaining prospect is worth to it, need included, not at the slot's
average. Round 2 adds that term and nothing else, then runs the same two gates once.

Everything not named here is round 1's, unchanged: the value model and its fits, the dollar lines, the
prospect curve and pick persistence (fitted as the live pack fits them, A3), needs, windows and weights,
the frame of contracts §2, the margins (A1), the lopsided offer generator, the windows of the trades,
the m0 grid, and the pack day of April 1.

## 1. The target premium (term a)

**Which picks it applies to.** A pick in the draft being judged (the current draft) that a team receives
in a trade. Picks the team sends keep their slot value. Future picks keep round 1's value on both sides.
The neutral frame has no target premium, so neutral values, overpayments and margins are round 1's.

**The board.** The class's pre-draft ranks in `prospect_board_ranks`, read as the pack reads its board:
each prospect's latest rank per source on or before the read day, averaged over sources and ranked
again as places 1, 2, 3 and on. Only prospects whose position maps to a pack position count. For a past
draft the read day is the draft's eve, the day the pre-draft ranks are dated. The store's only source
for past classes is `cfbd_predraft`, which covers the players who were drafted.

**Expected availability (fixed).** At overall slot `s`, the frame expects every prospect whose board
place is `s` or later to be available, and no prospect placed earlier than `s`.

**A prospect's worth.** As the pack's prospects: the prospect curve at his board place for his position,
priced on his position's dollar line, for seasons k = 0 to 4 of the horizon (`prospect_worth`).

**The pick's value to the receiving team.** For each available prospect p, the surplus by season is
`need[pos(p)] x worth_k(p) - rookie_cap_k(s)`, with k = 0 to 4. The rookie cap is the slot's own, the
same scale round 1 subtracts in `slot_value`. The team's weighted total is the sum over seasons of its
season weight times that surplus. The pick is worth the largest weighted total over the available
prospects. Need is the receiving team's, bounded to [0.6, 1.6] as in round 1.

**Where it enters.** In the receiving team's frame gain, in place of the pick's slot value. This applies
to real trades and to lopsided offers alike: when an offer's loser receives a current pick, its gain
uses the target value.

## 2. Other frame terms (term b): none

Round 1's diagnostics were the median neutral gap of 1.7 points, the 34% of real trades that are
positive-sum across the two teams' frames, and the constant-margin sweep (0.818 real against 0.090
lopsided at a margin of -5). They show that real trades are near zero-sum in round 1's frames. They also
show that no symmetric shift separates real trades from lopsided offers. A term can only help if it
gives real trades a gain that lopsided offers do not get. The target premium does that through a stated
mechanism, the trade-up for a player. Round 1's diagnostics do not point to a second mechanism, and a
second term fitted on six drafts would add a fork without a reason. Round 2 adds none.

## 3. Fit and test

- **Fit drafts 2015 to 2020.** If the store cannot build the 2015 pack (no priced trade, or the build
  raises), the fit drafts are 2016 to 2020, and the results say so.
- **Test drafts 2021 to 2025.**
- Each draft's pack is built as of its April 1, with its trades and offers as in round 1 and its board
  as in section 1.
- **m0** is the smallest grid value (0 to 6, step 0.25) at which the lopsided offers of the fit drafts
  are declined at least 95% of the time, all fit drafts pooled. Round 1 used the even drafts; round 2
  uses the fit drafts, because the split is now by time. When no grid value reaches 95%, m0 is 6 and
  the fit is recorded as not found.
- **The gates, on the test drafts with that m0:** both sides accept real trades at least 0.80 of the
  time, and lopsided offers are declined at least 0.95 of the time. Both must pass. Neither threshold
  is loosened.
- The lopsided offers use round 1's generator: 200 per draft from seed 20261209, drawn in draft order
  2015 to 2025 from one generator.

## 4. One run, and what follows

The gates run once: `python -m research.draftsim.value --task gates-round2`. If both pass, the pack
uses the target premium, and the `trade:margin` fallback is dropped from it. If either fails, the
fallback stays and the results report the diagnostics: the per-draft rates, the positive-sum share, and
the constant-margin sweep on the test drafts, computed after the gates and marked as not a gate.

## 5. What the results report

The fit drafts used, and for each draft the trades priced and dropped, the both-accept rate and the
lopsided decline rate. m0 and whether it was found. The two test rates and the verdict. How often a
real trade's receiving side had a target value above the slot value, and the median premium in points.
Results go to `docs/research/2026-12-09-nfl-draft-value-round2-results.md`.

## Amendments

**R2-A1 (2026-12-09, after a void execution, before the gate's run).** The first execution of
`--task gates-round2` ran code with a units error. `target.py` subtracted the slot's rookie cap in dollars
from a worth in points (1 point = $1M), so every target came out near -3.4 million points. In that
execution no target exceeded its slot value, and both sides accepted no real trade. It did not test the
term this document fixes, so it is void. Its output is kept as
[2026-12-09-nfl-draft-value-round2-void-run.json](2026-12-09-nfl-draft-value-round2-void-run.json). The fix
divides the rookie cap by the point, as `slot_surplus` does, and a unit test now checks the units. Nothing
else changes: the term, the availability rule, the drafts, the grid and the thresholds are as committed
above. The corrected code runs once, and that run is round 2's result.
