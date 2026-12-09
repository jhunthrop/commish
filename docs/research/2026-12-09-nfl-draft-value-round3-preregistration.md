# NFL draft values, round 3: the pick valued at its pick (preregistration)

Committed 2026-12-09, before any round 3 code ran. Rounds 1 and 2 are
[2026-12-09-nfl-draft-value-preregistration.md](2026-12-09-nfl-draft-value-preregistration.md) and
[2026-12-09-nfl-draft-value-round2-preregistration.md](2026-12-09-nfl-draft-value-round2-preregistration.md).
Both trade gates failed, and their results stand. Round 2's premium reached lopsided offers and real
trades alike, for two reasons. It was a best case over every prospect available, and it counted a fifth
season. It also applied only to the picks a team received. Round 3 follows the coordinator's ruling and
replaces that term. Round 3 runs once, and there is no round 4 today.

**The test drafts have been seen.** Rounds 1 and 2 were both judged on 2021 to 2025, and round 3's rule
was written with their diagnostics in hand. A pass on 2021 to 2025 is therefore weaker evidence than a
pass on a fresh holdout. The fresh check is the 2027 draft's trades, judged by the same gate after that
draft.

Everything not named here is round 2's, unchanged. That covers the value fits, dollar lines, curve and
persistence (A3), needs, windows, weights, margins (A1), neutral frame, lopsided offer generator, trade
windows, m0 grid, pack day, board (each class's pre-draft ranks read on the draft's eve, places 1, 2, 3
and on) and fit and test drafts.

## 1. The term

**Which picks.** Every pick in the draft being judged (a current pick) in a team's frame, whether the team
sends it or receives it. Future picks keep round 1's value. The neutral frame keeps slot values.

**Expected availability (fixed, no tuning).** At overall slot `s`, a prospect is available when his board
place is `s` or later.

**The team's pick rule at slot `s`** is design §8.1 without its noise. Among the available prospects, the
team takes the one with the highest `need[pos] x W(p)`. W(p) is the team's frame-weighted worth of the
prospect over the horizon's first four seasons, `sum over k = 0..3 of season_weights[k] x worth_k(p)`, with
`worth_k` as the pack prices prospects. A tie goes to the better (lower) board place.

**The pick's value to the team** is that prospect's surplus over the rookie scale at slot `s`, weighted:
`sum over k = 0..3 of season_weights[k] x (worth_k(p) - rookie_cap_k(s))`. That is the same four seasons
`slot_value` covers, with no fifth. Need chooses the prospect but does not multiply the value, as the
contract amendment below words it (picks count `surplus_s`, contracts §2). The value is the same whether
the team sends the pick or receives it.

## 2. Fit, test, gates

These are as in round 2. m0 is the smallest grid value (0 to 6, step 0.25) at which the lopsided offers
of the fit drafts 2015 to 2020, pooled, are declined at least 95% of the time. If none is, m0 is 6 and
the fit is recorded as not found. On the test drafts 2021 to 2025 at that m0, both sides must accept real
trades at least 0.80 of the time, and lopsided offers must be declined at least 0.95 of the time. Both
must pass, and neither threshold is loosened. The lopsided offers come from one generator, seed
20261209, with 200 per draft in draft order 2015 to 2025.

## 3. What follows

`python -m research.draftsim.value --task gates-round3` runs once. On a pass it publishes the next
`draftsim/gates` record with the pick rule on, round 3's m0 and no `trade:margin` fallback, and the pack
drops that fallback. On a failure it publishes nothing, the fallback stays, and the results report the
per-draft rates and, marked as not a gate, the positive-sum share and the constant-margin sweep on the
test drafts. They also report how the pick-rule value compares with the slot value (share above, median
difference) for the current picks in real trades. Results go to
`docs/research/2026-12-09-nfl-draft-value-round3-results.md`.

## 4. Contract amendment, in this round

Contracts §2 gains the coordinator's bullet, committed with this preregistration. A current-draft pick
in a team frame is valued at the prospect the team's pick rule would take at that slot, its surplus over
the rookie scale across the horizon's first four seasons. This applies to picks sent and received alike.
When the pack's fallbacks include `trade:margin`, the engine uses `slot_value` instead. Lane 313 stage B
implements it from main.
