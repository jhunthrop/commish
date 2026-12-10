# NFL draft values: veterans valued by their contract, a position premium from real trades (preregistration, Lane 332)

**Written:** 2026-12-10, before any fit of `p[pos]`, before any blended worth was computed and before any gate
number of this round was read. No code of the contract worth or the premium fit existed when this was written.
Lane 329's upgrade rule (commit 2df54f6cc on `lane-329-upgrade-value`) was cherry-picked onto this branch
before it, unchanged; nothing of it was run.
**The lock:** the commit that adds this file. Every fit, gate and result of this round comes after it. An
amendment is a dated note below that never loosens a gate after a number was read.
**Results:** `docs/research/2026-12-10-nfl-draft-contract-worth-results.md` and its JSON, reporting every number
named here whether it passes or not.

Everything not named here is the value preregistration's (2026-12-09), its amendments, rounds 2 and 3, the
re-sign rounds, Lanes 322 and 324 (contracts §1 and §2) and Lane 329's preregistration (on its branch),
unchanged, except where this file replaces a piece.

## 1. Why (founder, 2026-12-10)

After four failed rounds (Lanes 327, 328, 329, 331), the founder approved this approach for veteran trade
values: **the contract is the read on quality.** The on-field measure `V` cannot separate an elite QB from a
decent one, so a veteran's worth is read mostly from what the league pays him. Trade value is the upgrade over
a club's starters at every position (Lane 329's rule). Elite QBs (Allen, Burrow, Mahomes) should cost "4+
firsts"; Herbert "would garner multiple first round picks". The draft side (prospects, slot values, the pick
rule, need, grades of picks) does not change.

## 2. Contract worth (veterans only)

A **veteran** is a player whose contract in force (the pack's `rostered` contract) is a veteran contract by
§1.5 of the value preregistration (`build.is_veteran`: signed after his draft year, or, undrafted, after his
first season in the store). Every other player (rookie deals) keeps his model worth.

For a veteran, in each horizon season `s` of the pack:

1. **Market read.** `m[s] = (APY / cap[year_signed]) x cap[s] / 1e6` points, `APY` and `year_signed` of his
   contract in force, `cap[year_signed]` the known league cap of that year (`caps_known`), `cap[s]` the pack's
   cap (known or projected, as today).
2. **Age.** `age[s] = f(L, a_s) / f(L, a_0)`, where `f(L, a)` is his position's projection ridge (§1.4, the
   same fit the pack's projections use) evaluated at `V[t-1] = V[t-2] = V[t-3] = L` and age `a`, floored at 0;
   `L` his projected `V` in the pack's first season (`v_hat[0]`, his level); `a_s` his age in season `s` (the
   pack's age at its first season plus `s`); `a_0` his age in the season his contract was signed (the pack's
   age less `draft_year - year_signed`). The ridge's hinges at 27 and 31 and their products with `V[t-1]` are the
   only terms that differ between the two, so the ratio is the age curve with `V` held at his level.
3. **Blend.** `worth[s] = a x m[s] x age[s] + (1 - a) x model_worth[s]`, `a = 0.75`, rounded to 3 decimals.

**Adjustments beyond the brief (named now):**
- `age[s]` is clipped to `[0, 1]`: ageing never raises a contract's read above what he signed for.
- `age[s] = 1` when his age is unknown, his position has no ridge, or `f(L, a_0) <= 0`.
- A veteran whose `year_signed` has no known cap, or whose `APY <= 0`, keeps his model worth.
- Pending free agents (Lane 318) are read the same way from the contract that just ended, since it is the last
  read on quality the league gave; they enter only the clubs' holdings (they are not tradeable).
- `failed_positions` (the share-line fallback) change nothing here: the model worth in the blend is whatever the
  pack's model worth is.

**Where it lives (call).** The blended worth is a new optional per-player field, `trade_worth_by_season`, on
`players[]` and `pending_free_agents[]`. It is read only by the trade valuation (the upgrade rule: club holdings,
the neutral club, a player's value, his re-sign value). `worth_by_season` stays the model worth, so need, the
pick rule, windows, team strength, future pick values and the sheet do not move (the draft side does not
change). Absent, the engine reads `worth_by_season`.

**Reported:** the blend's effect: per position the count of veterans and the median and 10th/90th percentile of
`worth[0] / model_worth[0]`, and the 20 players moved most up and most down in points (season 0).

## 3. The position premium `p[pos]`

`p[pos]` multiplies worth at the position inside the upgrade rule (section 4). It is measured on real trades.

1. **Trades.** Every trade in the store (`research.nfl_trades`) dated 2016-01-01 to 2025-12-31 between exactly
   two clubs, in which a club received a player on a veteran contract (as of the trade year, `qb_trades`'
   reading generalized to every position) and gave at least one first- or second-round pick of the current or a
   later draft. Conditional assets count as the store records them, and a pick recorded as the player drafted
   with it is read back as that pick (Lane 328's calls, unchanged). Lane 328's seven QB trades are the QB rows
   of this list by construction. A trade in which both clubs qualify gives one row per receiving club.
2. **Its position.** The position (pack position) of the veteran the receiving club took; when it took veterans
   at more than one position, the position of the one with the largest APY.
3. **Pricing.** Each trade is priced in a pack as of its date (`gate_core` with the live lens, as Lane 328 and
   329 did), every asset in; an asset that cannot be priced (a pick more than two drafts out, a player not in
   the pack) leaves the trade unpriced, listed.
4. **Per trade.** `p_i` is the multiplier at the trade's position that sets the receiving club's **neutral
   balance** to zero: its gain in the neutral frame (section 4, the median club) from what it received less
   what it sent, under section 4's rule with section 2's worth, every other position's premium held at 1. `B(p)`
   is read on a grid `p = 0, 0.001, ..., 10`; `p_i` is the first grid value where `B(p) >= 0`; 0 when `B(0) >=
   0`; 10 when no grid value reaches 0 (the clip `[0, 10]`, named).
5. **Per position.** With `n` priced trades at the position and `med` the median of their `p_i`:
   `p[pos] = 1 + (med - 1) x n / (n + 5)`; `p[pos] = 1` when `n < 3`. Rounded to 4 decimals.
6. **Reported:** every trade (date, clubs, assets, position, `B(0)`, `B(1)`, `p_i`), the table of `p` with `n`
   and `med`.

The trades are priced once with the live pack's lens; `p` is a property of the store, held by every past pack
in gates 1 and 2 (as amendment A3 holds the curve). The pack carries it as `position_premium` (optional; absent
reads 1 everywhere), replacing Lane 329's `upgrade_rate_by_position`, whose `r[pos]` fit is deleted.

## 4. The upgrade rule (Lane 329) on `p[pos] x worth`

Lane 329's rule (its preregistration sections 2.1 to 2.4, `upgrade.go`, `frame.py`) with these changes:

- **Worth** in every holding, upgrade and re-sign term is `trade_worth_by_season` (section 2) where the player
  has it, else `worth_by_season` (rookie deals, prospects drafted in a session).
- **The premium applies to every holding at the position** (call: veterans, rookie deals and drafted prospects
  alike, so a club's starters and the player it reads are on one scale). Since `T_s(p x H) = p x T_s(H)`, this
  is Lane 329's `r[pos]` slot with `r = p`. It never touches a pick's value.
- **Receiving:** `Σ_s w_s (p x U_s - (cap_s - prorated_bonus_s) / 1e6)` over his contract seasons, plus his
  re-sign value.
- **Holding:** `Σ_s w_s (p x U_s - c_s x cap_s / 1e6)` with `c_0 = free_agency_share` and `c_s = 1` for later
  seasons, plus his re-sign value; dead money as today (`w_0 x` every remaining prorated bonus, against the
  sender). `free_agency_share = 0.1085` (Lane 331's fit from ESPN's dated signings, 2016 to 2025, reused as a
  constant; the pack carries it as `free_agency_share`, optional, absent reads 1).
- **Neutral frame:** a club of league-median starters (Lane 329 2.4), its holdings read from section 2's worth.
- **Re-sign value:** `Σ_{s in resign.seasons} w_s x probability x max(0, p x U_s - expected_apy / 1e6)`.

The Go engine and the Python reference implement the same rule; parity is checked on hand cases in both.

## 5. The founder's anchors: a check, and one alternative fixed now

The anchors are gate 3's 3a, 3b and Herbert. If the trade-fit `p[QB]` leaves any of them outside its band, a
single alternative is used for gates 1, 2, 4, 5 and 6, and only after this check is written down in the results
(and before gate 2 or 5 is read; gate 3 is read first, section 6's order):

- **Alternative `p[QB]`:** the value at which the median over Allen, Burrow and Mahomes of `R_i / F_i` equals 4.5,
  where `R_i` is the QB-needy club's (3a's club) gain in its own frame from receiving the player alone
  (`frameGain(its frame, [player], [])`) and `F_i` the mean value, in that club's own frame, of the first-round
  picks it holds in the 2027, 2028 and 2029 drafts. Solved by bisection on `[p_fit, 10]` to 0.001, rounded to 4
  decimals; every other position keeps its trade-fit `p`.
- It ships only if **every** gate (1 to 6, gate 3 in full) passes with it. If the trade-fit `p` passes every
  gate, the alternative is not used.

## 6. Gates (all must pass to ship), read in this order: fit, 3, then 1, 2, 4, 5, 6

Shipping means: the branch is ready to merge with the pack carrying `position_premium`, `free_agency_share` and
`trade_worth_by_season`.

**Gate 1, draft-window trades.** Lane 329's gate 1 harness on round 3 (`upgrade_gate`: past packs as of April 1
with the live lens, fit drafts 2015 to 2020, test drafts 2021 to 2025, m0 from the fit drafts' lopsided offers,
the same offers in both runs), the current Python reference against the rule (each past pack's own holdings
with section 2's worth, its median club, the live `p` and `free_agency_share`). Pass when the rule's real
both-accept rate is at least 0.80 and its lopsided declined rate at least 0.95; if both models' real rates are
under 0.80, instead: the rule's real rate is not lower than the current reference's in the same run and its
lopsided declined rate is at least 0.95.

**Gate 2, seven veteran QB trades.** Lane 329's gate 2 harness (each trade priced as of its date, team frames
with round 3's pick values where the board exists, margins from gate 1's rule-run m0 and prior neutral
overpayments) under the rule. Pass: receivers accept in at least 5 of 7 and senders in at least 5 of 7.

**Gate 3, anchors,** on the engine with the dev pack this branch builds (Lane 329's `tradeCost` search: the
fewest of the receiving club's picks, this draft and the next two, at most 8, then the least neutral value, that
the holder's `decide` accepts and the receiver's frame gain beats its margin, session seed 1; counted in firsts,
neutral value over the mean neutral value of a 2028 first; "none" when no set clears). Clubs as Lane 329 defined
them (the QB-needy club, the top-8 club, the strong and weak edge clubs). Worth in the clubs' starters is
section 2's worth.
- **3a.** Allen, Burrow and Mahomes to the QB-needy club: the median of the three costs is 3.5 to 6 firsts
  (none counts as infinite).
- **3b.** Each of them to the top-8 club costs at least twice his 3a cost, or none.
- **3c.** The top edge rusher (by league-year held trade worth) to the strong edge club costs none or at most half
  what he costs the weak edge club, and the weak club's cost exists.
- **3d.** Herbert to the Jets costs at least 2 firsts; or none while the Jets' reservation (the most neutral
  value of up to 8 of their picks their own frame would give) is at least 2 firsts.

**Gate 4, position counts.** Every need gate in `need_gates_test.go` passes on that pack.

**Gate 5, engine suite on the real pack.** `NFLDRAFT_PACK=<pack> go test ./internal/nfldraft` passes in full,
including `TestStartersAreNotGivenAway` (Crosby, Collins), `TestFirstPickTakesTheBoardsFirst` (at least 85%),
`TestFirstRoundQuarterbacksMatchHistory`, the offers at No. 1, the specialists and the grades panel. On
pack-small: `go test ./...`, golangci-lint, re-recorded fixtures and the web draft tests pass.

**Gate 6, sanity** on that pack.
- No veteran's neutral receiving value is below minus his remaining cap (the sum of his horizon cap numbers in
  points).
- Herbert's neutral receiving value is positive.
- Reported: the top 20 veterans by neutral value and the bottom 10.

## 7. Reported, not gated

The blend's effect (section 2); the `p` table with counts; every priced trade; anchor cases in firsts: Herbert to
the Jets and to the top-8 club, Allen, Burrow, Mahomes, the top edge rusher to the strong and to the weak edge
club, beside the real trades' costs in firsts (picks given, neutral, over a first's mean); the top and bottom
lists.
