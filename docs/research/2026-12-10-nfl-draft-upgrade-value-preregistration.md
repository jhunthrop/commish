# NFL draft values: trade value is the upgrade over the starters (preregistration, Lane 329)

**Written:** 2026-12-10, before any fit of `r[pos]` and before any gate number of this round was read. No code
of the rule existed when this was written.
**The lock:** the commit that adds this file. Every fit, gate and result of this round comes after it. An
amendment is a dated note below that never loosens a gate after a number was read.
**Results:** `docs/research/2026-12-10-nfl-draft-upgrade-value-results.md` and its JSON, reporting every number
named here whether it passes or not.

Everything not named here is the value preregistration's (2026-12-09), its amendments, rounds 2 and 3, the
re-sign rounds and Lanes 322 and 324 (contracts §1 and §2), unchanged.

## 1. Why (founder, 2026-12-10, a standing ruling)

"If I'm a team in need of a QB, I would trade almost anything to solve that position with a proven talent ...
That should be how we evaluate all positions in trade, actually. If I already have Micah Parsons, edge isn't
that valuable to me." Today a receiving club values a veteran at `need x worth - cap` (need 0.6 to 1.6), and a
holding club holds a starter at no less than his on-field loss, which never gives his cap number back. So
Allen, Mahomes and Prescott cost about ten firsts to pry loose (Lane 328) while a club deep at a position still
values a third starter there at two thirds of his worth.

## 2. The rule

### 2.1 A club's holdings

A club's holdings at a position, in each season `s` of the horizon, are one entry per player it holds there:
`held_s x worth_s`, where `held_s` is 1 in a season his contract covers that is not a void year, his re-sign
probability in a season of his `resign.seasons`, and 0 otherwise. Pending free agents count the same way (they
hold no contract, so only their re-sign seasons). This is the need rule's held worth (Lane 324), read over the
whole horizon instead of the first three seasons.

In the engine the holdings are the draft state's: the pack's players and pending free agents, less those
traded away in the session, plus those traded in, plus every prospect drafted by the club in the session (at
his `worth_by_season` in the seasons his rookie scale covers). The Python reference reads the pack's rosters
(the trade gate's packs have no session).

### 2.2 The starters' total and the upgrade

`T_s(H)` = the sum of the `k` largest entries of `H` in season `s`, `k = starterSlots[pos]` (QB 1, RB 1, WR 3,
TE 1, OT 2, IOL 3, EDGE 2, IDL 2, LB 2, CB 3, S 2, K 1, P 1, LS 1).

A player `x`'s **upgrade** to a club in season `s` is `U_s = T_s(H' ∪ {worth_s(x)}) - T_s(H')`, where `H'` is
the club's holdings without `x`. The same function serves both ways: a receiving club does not hold him
(`H' = H`, the gain when he joins), a holding club does (the loss when he leaves).

In a trade the on-field part is computed jointly per position, so two players at one position do not count
twice: with `H0` = the club's holdings plus any player it sends that it does not hold (the neutral club, 2.4),
the on-field gain is `Σ_pos r[pos] Σ_s w_s (T_s(H0 - sent + received) - T_s(H0))`, a player entering only in
the seasons his contract covers and not as a void year. For a single player this is exactly his `U_s`.

### 2.3 A player's value in a frame

`value = Σ_{contract seasons} w_s x (r[pos] x U_s - cost_s / 1e6) + resign`, where `cost_s` is
`cap_number - prorated_bonus` for a receiving club (the bonus stays behind) and `cap_number` for a holding
club, and dead money is charged as today (`w_0 x` every remaining prorated bonus, against the sender). This
replaces `need x worth` for veterans (Lane 322) and the on-field loss floor (`onFieldLoss`) everywhere: the
team frames, the neutral frame, the trade preview, the computer's offers and counters, and the grades.

**Re-sign value** (rule 5) follows the same upgrade: `resign = Σ_{s in resign.seasons} w_s x probability x
max(0, r[pos] x U_s - expected_apy / 1e6)`, `U_s` with his full `worth_s`.

**Need** no longer multiplies a veteran's value. It still drives the computer's pick rule and each current
pick's value (`pickValues`, picks are unchanged).

**Prospects (call).** The computer's pick rule keeps `depthFit` (Lane 324) unchanged. A prospect drafted in
the session is a player, so as a trade asset he is valued by 2.3 like any veteran.

### 2.4 The neutral frame

The neutral frame is a club with league-median starters at every position: in each season `s` and starter
slot `i = 1..k`, the median over the 32 clubs (the mean of the 16th and 17th) of each club's `i`-th largest
holding at the draft's start (0 when it holds fewer). Its weights stay the league's mean season weights. It is
the price shown in the trade screen. In it a player's upgrade is `T_s(M ∪ {x}) - T_s(M)`, receiving or
holding.

## 3. The price per position, `r[pos]`

Fit once per pack, from the pack's own pieces and the store, in `research/draftsim/value/upgrade.py`:

1. **Starter level.** `V*[pos]` = the median `V` (the value model's on-field value, preregistration 1.3) of
   starters at the position over every club-season 2013 to 2024, a club-season's starters being its `k` players
   at the position with the largest `V` that season. Its worth in points is
   `T[pos] = line[pos].share(V*[pos]) x cap[league year] / 1e6` with the pack's dollar lines (`lines_for`).
2. **Hits.** Every pick of the 2012 to 2022 drafts in `research.nfl_draft_picks` whose position maps to one of
   the pack's (`pack_position`). A pick **hits** when his largest `V` in his first three seasons (draft year
   `d`, `d+1`, `d+2`, those in the store; the 2012 class has only 2013 and 2014) is at least `V*[pos]`.
3. **Draft capital.** A pick's cost is `max(0, Σ_s w̄_s x slot_value[n]_s)` with the neutral weights `w̄` and
   the pack's `slot_value` at its overall number `n` (the last slot for a number past it).
4. **Per band** (rounds 1, 2, 3, 4 to 7): picks `n_b`, hit share `h_b`, mean cost `c_b`, reported. The
   position's draft cost per point is `C[pos] = Σ_b n_b c_b / (T[pos] x Σ_b n_b h_b)` (the capital spent there
   over the starter points found), and the league's `C̄ = Σ_pos Σ_b n_b c_b / Σ_pos (T[pos] x Σ_b n_b h_b)`.
5. `raw[pos] = C[pos] / C̄`, clipped to [0.1, 10]; 1 for a position with no hit.
6. **Shrink (named):** `r[pos] = exp(H / (H + 20) x ln raw[pos])`, `H` the position's hits: a position with few
   hits goes toward 1, 20 hits halfway in logs.

The pack carries `upgrade_rate_by_position` (six decimals, optional, contracts §1 amendment). A pack without
it reads `r = 1` everywhere. **QB should come out steepest; that is reported, not a gate.** If it is not, the
results say so plainly.

## 4. Gates (all must pass to ship)

**Gate 1, draft-window trades.** Round 3's trade gate as run (`round3.py`: the past packs as of April 1 with the
live pack's curve and persistence, amendment A3, fit drafts 2015 to 2020, test drafts 2021 to 2025, m0 from the
fit drafts' lopsided offers, the same lopsided offers in both runs), once with the current Python reference
(the frame as it is today) and once with the rule (each past pack's own holdings and median club, and the live
2027 pack's `r`, held for every past pack as amendment A3 holds the curve).
- Pass when the rule's real trades both accept at least 0.80 and its lopsided offers are declined at least 0.95.
- **Fixed now:** if the current reference's real rate and the rule's are both under 0.80 (the current is
  0.012 on Lane 328's run), the gate is instead: the rule's real both-accept rate not lower than the current
  reference's in the same run, and its lopsided declined rate at least 0.95.

**Gate 2, veteran QB trades.** Lane 328's seven trades (its preregistration section 2, the list and the
conditional-assets call unchanged, `qb_trades.select_trades`), each priced in a pack as of its date
(`gate_core` with the live lens), every asset in. Each club's frame is its team frame with picks valued by
round 3's pick rule on that year's board when the trade's current-year picks are in a draft whose board the
store holds, else at slot value; it accepts when its gain beats its margin by gate 1's rule-run m0 and the
neutral overpayments of the trades priced before that draft (`margins`). Pass: the receiving club accepts in at
least 5 of 7 and the holding club accepts in at least 5 of 7. Both runs reported.

**Gate 3, the founder's anchors,** on the engine with a dev pack built by this branch. Clubs are read at the
draft's start. A **cost** is the fewest of the receiving club's picks (this draft's and the next two, at most
8), then the least neutral value, such that the holding club's `decide` says yes (its frame gain over its
margin, the neutral overpay check) and the receiving club's frame gain beats its margin; margins at session
seed 1. Cap legality is not checked. Costs are counted in **firsts**: the set's neutral value over the mean
neutral value of a 2028 first-round pick. "None" when no set of up to 8 clears both.
- **3a.** Allen, Burrow and Mahomes, each to the **QB-needy club** (the highest QB need at the start other than
  his club, ties to the smallest held QB worth): the median of the three costs is 3.5 to 6 firsts.
- **3b.** The same three to the **top-8 club** (the club holding the 8th-best starting QB by league-year held
  worth among the clubs other than his): each costs at least twice his 3a cost, or none.
- **3c.** The league's top edge rusher by league-year worth (Parsons when he is) to the **strong club** (both of
  its two starting edges in the top 16 of the 64 starting edges by league-year held worth, the largest such pair
  other than his club; if no club qualifies, the club with the largest pair, noted) and the **weak club** (both
  starting edges below the median of the 64, the smallest such pair other than his club): the strong club's cost
  is none or at most half the weak club's, and the weak club's cost exists.
- Reported beside each: the receiving club's reservation (the most neutral value of up to 8 of its picks its own
  frame would give, in firsts).

**Gate 4, position counts.** The draft's need gates in `need_gates_test.go` (all positions, all rounds) pass on
that pack.

**Gate 5, engine suite.** `go test ./...` and golangci-lint pass, the shared fixtures are re-recorded, and the
web draft tests pass.

## 5. Reported, not gated

The `r` table with counts per band; before (main's engine) and after for Herbert (to the Jets and to the top-8
club), Allen, Burrow, Mahomes, Prescott, Love, Lawrence, Jackson, Hurts, the top edge rusher and two other
non-QB stars (the top WR and the top CB by league-year worth): neutral receiving value and the gate-3 cost in
firsts to the QB-needy (or weak) club; the seven real QB trades' actual costs in firsts beside them.

## 6. Amendment 2026-12-10 (clarification, no gate loosened)

Written during the build, before any gate was read. In the joint on-field gain, a sent player counts at his
contract seasons only. His held entry is replaced by that vector so his re-sign seasons are not counted twice.
Those seasons go through the re-sign value term alone. Go and the Python reference both follow this.
