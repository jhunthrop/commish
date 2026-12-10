# NFL draft values: the QB premium set to the founder's prices, sellers that sell, fifth-year options as rookie deals (preregistration, Lane 333)

**Written:** 2026-12-10, before any fit of `p[QB]`, before the seller grid was read and before any gate number of
this round was read. Lane 333 starts from `lane-332-contract-worth` (head 4dae0fe3c) and finishes it; the two
merge together or not at all. No code of this round existed when this was written.
**The lock:** the commit that adds this file. Every fit, gate and result of this round comes after it. An
amendment is a dated note at the end that never loosens a gate after a number was read.
**Results:** `docs/research/2026-12-10-nfl-draft-qb-prices-results.md` and its JSON, reporting every number named
here whether it passes or not.

Everything not named here is Lane 332's preregistration
(`2026-12-10-nfl-draft-contract-worth-preregistration.md`) and what it inherits, unchanged, except where this
file replaces a piece.

## 1. Why (founder, 2026-12-10)

Lane 332 has the Jets valuing Justin Herbert at 7.87 firsts. The founder: "the jets offer seems a bit high - I
think herbert is worth around 2-3 firsts right now." Elite QBs (Allen, Burrow, Mahomes) cost "4+ firsts", 4 to 6
the intended range. **The founder's prices are the calibration target for QBs.** They outrank the real-trade
fit of `p[QB]` (2.4006), which overshoots (Indianapolis would value Allen at about 16 firsts). Other positions
keep Lane 332's trade-fit `p`.

## 2. Fifth-year options are rookie deals

The §1.5 veteran test becomes a test per season. For a player under contract (`players[]`) whose contract in
force is a veteran contract by Lane 332 section 2 (`build.is_veteran`), a horizon season `s` is a **rookie
season** when he was a first-round pick (`draft_overall <= 32`, `resign_events.FIRST_ROUND_LAST`) and the season
is inside his original five-year term (`season < draft_year + 5`, the option season included). Every other
season of his is a **veteran season**.

- In a rookie season his trade worth is his model worth (no veteran blend) and no position premium applies.
- In a veteran season, Lane 332 section 2's blend and the premium apply, as before.
- The pack carries `veteran_by_season` (one boolean per horizon season) beside `trade_worth_by_season` on
  `players[]`. Absent with trade worth present, every season reads as a veteran season; absent trade worth,
  every season reads as a rookie season.
- Pending free agents keep Lane 332's reading (every season a veteran season): their re-sign is a new contract.
- The contract-level test is unchanged where it selects contracts: the dollar lines (`_priced`) and the trade
  selection (`qb_trades`). The draft side does not move.
- **Call, beyond the brief: the premium applies only to veteran seasons.** The brief says rookie seasons read
  "model worth, no position premium". Read literally, that makes every rookie deal premium-free: a player
  without a veteran contract (rookie deals, drafted prospects in a session) reads his model worth at `p = 1` in
  every season, his re-sign seasons included. Lane 332's call (`p` on every holding) is replaced. The premium now
  multiplies each holding season by season (`p[pos]` in a veteran season, 1 in a rookie season) before the
  starters are summed, so the upgrade is read over a club's premium-scaled starters. Cost if wrong: a club whose
  starter is on a rookie deal reads a veteran at the position as a larger upgrade, and rookie-deal players are
  worth less in trades at positions with `p > 1` (more at WR, `p < 1`).
- A test on fixture rows: a first-round pick extended in his fourth season (the Jalen Carter shape) reads model
  worth and `veteran_by_season = false` in his option season and the blend after it.

## 3. `p[QB]` from the founder's prices

**Reservation.** A receiving club's reservation for a player, in its own firsts:
`res = (G - m) / F`, where `G` is its gain in its own frame from receiving the player alone
(`frameGain(own frame, [player], [])`, the engine at the draft's start, session seed 1), `m` its margin
(`draft.margin`, seed 1) and `F` the mean value, in its own frame, of its own original first-round picks of the
2027, 2028 and 2029 drafts (whoever holds them now: the 2027 pick by its pick rule as a current pick, the two
future ones by their surplus). It is not capped by the picks the club holds.

**Targets.**
- `r_H(p)`: Herbert's reservation to the Jets. Target 2.5.
- `r_E(p)`: the median of Allen's, Burrow's and Mahomes's reservations to the neediest QB club (Lane 332's
  `needyQBClub`: the highest QB need at the draft's start other than the holder, ties to the smaller held QB
  worth; Indianapolis in Lane 332's pack). Target 4.5.

**Fit.** `p[QB]` minimises `(ln r_H(p) - ln 2.5)^2 + (ln r_E(p) - ln 4.5)^2` over the grid `p = 0.001, 0.002, ...,
10.000`, among grid values where both reservations are positive; ties to the smaller `p`. Computed on the dev pack
this branch builds (every other position at Lane 332's `p`, the free-agency share 0.1085), with the pack's
`position_premium["QB"]` replaced in memory at each grid value. Reported: the fitted `p[QB]`, `r_H` and `r_E` at it,
each residual (`ln r - ln target`, and in firsts `r - target`). If no grid value gives both positive, nothing ships.

## 4. Sellers

A holding club's value of a veteran follows its window (the pack's `teams[].window`).
- **Rebuild clubs:** when a rebuild club's own frame reads a player it sends, and he is a veteran (his contract
  in force is a veteran contract, i.e. he carries trade worth) whose age at the pack's first season is at least
  `rebuild_age`, his held worth in every season past the first (`s >= 1`) is multiplied by `rebuild_discount`.
  This is the sent player's on-field entry in the joint starters read and his worth in his re-sign value (both in
  seasons `s >= 1`). Nothing else moves: his cap, dead money, the club's holdings used to read any player it
  receives, every other frame (contend, middle, neutral) and every receiving read.
- **Contend and middle clubs:** unchanged.
- **The pack** carries `seller_rule: {rebuild_discount, rebuild_age}` (optional; absent, no discount).

**Fit, by grid search.** `rebuild_discount` in 0.30, 0.35, ..., 1.00 and `rebuild_age` in 26, 27, ..., 31 (90
points). The trades: Lane 332's 40 priced veteran trades (section 3 of its preregistration; the seven real QB trades
are its QB rows). Each priced in a pack as of its date with the live lens (Lane 332's pricing, `price_item`), the
sender's window read from that pack, the sender's frame under the rule with this round's `p` (section 3's `p[QB]`,
Lane 332's for the rest), its margin from gate 1's rule run (m0 and its prior neutral overpayments, Lane 329's
`_margin_reader`). The gate 1 run that sets these margins is run with the seller rule off (call: the margins do not
depend on the grid point). A sender accepts when its frame gain exceeds its margin.
- **Objective:** the senders' accept count over the 40 trades, among grid points where senders accept in at least
  5 of the 7 QB trades. Ties to the `rebuild_discount` nearest 1, then to the higher `rebuild_age`.
- **If no grid point lifts the QB senders to 5 of 7, nothing of this part ships** (the pack carries no
  `seller_rule`) and the grid is reported.
- Reported: the whole grid (QB senders and all senders at each point) and which senders were rebuild clubs.

## 5. Where the numbers live

`p[pos]`, `free_agency_share` and the seller rule become a versioned `model_artifacts` row, `draftsim/trade-terms`
(payload: `position_premium`, `free_agency_share`, `seller_rule` or null, and their provenance), published by a
task from the fits' recorded outputs. The pack build reads the latest version and carries the values as pack
fields; with no row the pack carries none of them (the engine then reads `p = 1`, share 1, no seller rule).
`money.POSITION_PREMIUM` and `money.FREE_AGENCY_SHARE` are deleted as code constants. Research gates read the same
row (or the fit's value in the run that fits it). Dev only here: the coordinator publishes the row to production
before a production pack build.

## 6. Gates (ship Lane 332 plus 333 only if all pass), read in this order: section 3's fit, section 4's grid, then 1 to 6

1. **Draft-window trades.** Lane 332's gate 1 harness with this round's rule. Lane 332's fallback rule: the rule's
   real both-accept rate is not lower than the current reference's in the same run, and its lopsided offers are
   declined at least 95%. (If both real rates reach 0.80, the plain rule: the rule's real rate at least 0.80 and
   lopsided declined at least 0.95.)
2. **Veteran QB trades.** Lane 332's gate 2 harness under this round's rule (the shipped seller rule in the
   senders' frames). Senders accept in at least 5 of 7. **Receivers accept in at least 4 of 7, lowered from 5
   because the founder's prices sit below some real packages** (Wilson 4.06 and Watson 3.95 firsts were paid).
3. **Founder's prices**, each as the receiving club's reservation (section 3), on the engine with the dev pack this
   branch builds: Herbert to the Jets 2 to 3 firsts; Allen, Burrow and Mahomes to the neediest QB club, median
   3.5 to 6.
4. **Contenders keep their QB.**
   - Buffalo, Cincinnati and Kansas City each decline (`decide`, seed 1) an offer of the asking club's picks
     worth 5 firsts for their QB (Allen, Burrow, Mahomes). The asking club is the neediest QB club; the offer is
     its picks (this draft and the next two) taken in order of neutral value, largest first, until their neutral
     value reaches 5 mean 2028 firsts (all of them if it never does, reported).
   - A rebuild club holding a veteran starting QB (its largest league-year held QB worth is a veteran's) accepts
     a package worth its own reservation plus one first: picks of the neediest QB club other than it (the next
     neediest whose picks can reach it, if that one's cannot), in order of value to the holder, largest first,
     until their value in the holder's frame reaches its loss plus its margin plus one of its own firsts (`F`,
     section 3, in its frame). Every such club must accept; none fails the gate if no club's picks reach it. If no
     rebuild club holds one, this half passes and that is reported. Reported: which clubs.
5. **Upgrade by position.** The top edge rusher (largest league-year held trade worth) and Lane 332's strong edge
   club (two top-16 edges) and weak edge club (two below-median edges). Pass: his cost to the weak club exists and
   the strong club's is none or at most half of it (Lane 329's `tradeCost`, at most 8 picks, in mean 2028 firsts).
   If neither trade clears, compare reservations instead, in neutral firsts (`(G - m)` over the mean neutral 2028
   first, so the two clubs are on one scale): the strong club's at most half the weak club's, and the weak club's
   positive. The weak trade not clearing while the strong one clears fails.
6. **Lane 332's gates 4 to 6.** Every need gate in `need_gates_test.go` on the pack; the engine suite on the real
   pack in full (Crosby and Collins not given away, Smith at No. 1 in at least 85%, first-round QBs, offers at
   No. 1, specialists, the grades panel), and on pack-small `go test ./...`, golangci-lint, re-recorded fixtures
   and the web draft tests; and the sanity checks (no veteran's neutral receiving value below minus his remaining
   cap; Herbert's neutral receiving value positive).

## 7. Reported, not gated

`p[QB]` with both fitted values and residuals; the seller grid; each gate; in firsts: Herbert to the Jets and to
the top-8 club (Lane 332's), Allen, Burrow and Mahomes to the neediest QB club, the top edge rusher to the strong
and weak clubs (costs and reservations); the top 20 and bottom 10 veterans by neutral value; Herbert's neutral
value.

## Amendments

**A1 (2026-12-10, a disclosure, no gate changed).** Before the fit, `TestQBPriceGates` was run once on the interim dev
pack (`2027-20261210T1811Z`, Lane 332's `p[QB] = 2.4006`, no seller rule) to check that the harness ran. Its
numbers (Herbert 8.51 firsts, the elite median 13.45) were seen. That pack is not a candidate: the fit and the
gates read below come after it, and nothing in sections 2 to 6 was changed after it.

**A2 (2026-12-10, after gate 2 and the seller grid were read; a harness defect, no threshold changed).** The
pack as of a trade's date already lists the player a club receives on that club's books (Bradford on Minnesota's,
Watson on Cleveland's), so Lane 332's gate 2 harness read each received player against himself: his upgrade was 0
whatever `p` was, and the receivers' gains were their costs alone (the same to three decimals at `p[QB]` 2.4006
and 1.38). The same defect reached the seller grid where a sender also received a player (Goff to Detroit). The
fix (`upgrade_gate.before_trade`) reads each club's holdings without the players it receives. Both reads are
reported: the preregistered harness's (run first, under which gate 2 fails and no seller grid point reaches 5 of 7)
and the corrected one's. The ship verdict follows the stricter of the two; the corrected read is for the
coordinator's call.

**A3 (2026-12-10, founder rulings after every gate was read; not loosened gates in disguise).** The founder tried,
on main, the Chargers sending No. 1 and Herbert to the Jets for No. 4 and ruled the Jets should take it. On the
with-seller pack the Jets do (their gain 93.4), but they decline Herbert alone for No. 4 (gain 33.0 against a
margin of 0) because the neutral frame read Herbert at -21.1 and called the Jets an overpayer. The founder approved
three rulings, recorded here as rulings, not as results of this preregistration:

1. *The going rate.* A player's neutral value is what a club that needs him pays: the mean of his receiving value
   over the 5 clubs it is largest for, his own club excluded, each club read at its start-of-draft holdings in the
   neutral season weights (the reference's `core.neutral_weights`, the middle window; the engine's neutral weights,
   the clubs' average). Picks keep their neutral value. This one number is the trade screen's points, the neutral
   balance and the neutral shortfall (`neutralShort`), in the engine (`going.go`) and the reference (`going.py`), in
   parity on hand cases. The sender's dead money stays a separate term of the neutral balance, as before. Gate 6's
   sanity read and the reported neutral values read the going rate.
2. *The seller floor.* A rebuild club's holding value of a veteran its seller rule reads is at least 0.8 times his
   going rate (`seller_rule.going_rate_floor`, in the `draftsim/trade-terms` artifact and the pack).
   `rebuild_discount` 0.35 and `rebuild_age` 26 stay under that floor.
3. *The first-round QB band's upper bound is 4.0* (was 3.92): the excess is the 2027 board, which carries six
   quarterbacks in its top 32 (Mestemaker 7, Simmons 11, Carr 14, Mensah 27, Manning 28, Moore 31).

Gate 2's receivers count (3 of 7 under the corrected harness, 4 needed) is waived by these rulings; it is still
reported. Gates 3 to 6 are read again under them on a new dev pack. New engine tests on the real pack: the founder's
trade accepted, Herbert alone for No. 4 accepted, the Chargers asking No. 4 and No. 11 for Herbert reported,
Herbert's going rate 2 to 3 mean 2028 firsts, the contenders still declining 5 firsts, Crosby and Collins not given
away.
