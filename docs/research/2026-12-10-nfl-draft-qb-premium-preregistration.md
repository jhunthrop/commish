# NFL draft values: the veteran quarterback premium (preregistration, Lane 328)

**Written:** 2026-12-10, before any of the trades below was priced, before any fit of the premium and before
any gate number of this round was read. The trade list in section 2 was read from the store by
`research/draftsim/value/qb_trades.py` (`select_trades`), which reads assets and contracts only, no value.
**The lock:** the commit that adds this file. Every price, fit, gate and result of this round comes after it.
**Results:** `docs/research/2026-12-10-nfl-draft-qb-premium-results.md` and its JSON, reporting every number
named here whether it passes or not.

Everything not named here is the value preregistration's (2026-12-09) and its amendments, rounds 2 and 3, and
the re-sign rounds, unchanged.

## 1. Why

The 2027 dev pack values Justin Herbert at -117.6 to a receiving club. Worth comes from the dollar line
(preregistration 1.5), fit on what clubs pay veterans, so a quarterback paid at the going rate reads as worth
about his deal. Quarterback pay is held below a quarterback's value in wins by the cap, and that gap is why
clubs give multiple first-round picks for one. This round measures the gap from real quarterback trades and
applies it to veteran quarterbacks' worth.

## 2. Part A: the trades

**Rule.** Every trade in `research.nfl_trades` dated 2016-01-01 through 2025-12-31 in which a quarterback on a
veteran contract moved, and the club receiving him gave at least one first- or second-round pick of the
trade's year's draft or a later one.

- *Quarterback on a veteran contract:* the player's contract in force in the trade's year (`build.rostered`,
  the latest signed with a line that season, the trade gate's reading) has position QB and is a veteran
  contract by preregistration 1.5 as coded (`build.is_veteran`): signed after his draft year, or, undrafted,
  after his first season in the store.
- *Conditional assets count, at the round and number the store records* **(call, see 2.1)**.
- *A pick the store records as the player drafted with it,* in a draft held after the trade date, is read back
  as that pick (season, round, overall), its original club the club that gave it. None of the seven trades
  below needed this: the store records their picks as picks.
- A trade with more than two clubs is left out. None was.

**The list** (seven trades; "to" is the direction the asset moved):

| # | Trade | Date | Receiver of the QB | Quarterback | Assets |
|---|---:|---|---|---|---|
| 1 | 1170 | 2016-09-03 | MIN (from PHI) | Sam Bradford | MIN to PHI: 2017 round 1 No. 14; MIN to PHI: 2018 round 4 No. 130; PHI to MIN: Sam Bradford |
| 2 | 1538 | 2021-03-17 | IND (from PHI) | Carson Wentz | IND to PHI: 2021 round 3 No. 84; IND to PHI: 2022 round 1 No. 16 (conditional); PHI to IND: Carson Wentz |
| 3 | 1537 | 2021-03-18 | LA (from DET) | Matthew Stafford | LA to DET: 2021 round 3 No. 101; LA to DET: 2022 round 1 No. 32; LA to DET: 2023 round 1 No. 6; LA to DET: Jared Goff; DET to LA: Matthew Stafford |
| 4 | 1630 | 2022-03-08 | DEN (from SEA) | Russell Wilson | DEN to SEA: 2022 round 1 No. 9; DEN to SEA: 2022 round 2 No. 40 (conditional); SEA to DEN: 2022 round 4 No. 116 (conditional); DEN to SEA: 2022 round 5 No. 145 (conditional); DEN to SEA: 2023 round 1 No. 5; DEN to SEA: 2023 round 2 No. 37; DEN to SEA: Noah Fant; DEN to SEA: Shelby Harris; DEN to SEA: Drew Lock; SEA to DEN: Russell Wilson |
| 5 | 1631 | 2022-03-09 | WAS (from IND) | Carson Wentz | WAS to IND: 2022 round 2 No. 42 (conditional); IND to WAS: 2022 round 2 No. 47 (conditional); WAS to IND: 2022 round 3 No. 73 (conditional); IND to WAS: 2022 round 7 No. 240 (conditional); WAS to IND: 2023 round 2 (WAS) (conditional); IND to WAS: Carson Wentz |
| 6 | 1639 | 2022-03-18 | CLE (from HOU) | Deshaun Watson | CLE to HOU: 2022 round 1 No. 13; CLE to HOU: 2022 round 4 No. 107 (conditional); CLE to HOU: 2023 round 1 No. 12; CLE to HOU: 2023 round 3 No. 73; CLE to HOU: 2024 round 1 No. 23; CLE to HOU: 2024 round 4 No. 123; HOU to CLE: 2024 round 6 No. 203; HOU to CLE: Deshaun Watson |
| 7 | 1736 | 2023-04-24 | NYJ (from GB) | Aaron Rodgers | NYJ to GB: 2023 round 1 No. 13; GB to NYJ: 2023 round 1 No. 15; NYJ to GB: 2023 round 2 No. 42; GB to NYJ: 2023 round 5 No. 170; NYJ to GB: 2023 round 6 No. 207; NYJ to GB: 2024 round 1 (NYJ) (conditional); GB to NYJ: Aaron Rodgers |

**Gaps.** The four trades the brief names (Stafford 2021, Wilson 2022, Watson 2022, Rodgers 2023) are all in
the store. None was added by hand. Trades the rule leaves out, for the record: Garoppolo 2017, Rosen 2019 and
Darnold 2021 (rookie deals), Alex Smith 2018 (no first- or second-round pick given: a third and a veteran
corner), and a 2023 "Sean Payton" row the store's player table calls a quarterback (a head coach, with no
contract in the store, so no veteran contract).

### 2.1 Call: conditional assets count

Without conditional assets the rule finds five trades (trades 2 and 5 carry only conditional first- or
second-round picks), under the brief's six. The store records a conditional pick at a round and, for the
2022 picks, the overall number that conveyed, so it is priced as recorded. Two recorded rounds may overstate
what conveyed (Rodgers' 2024 pick and Wentz's 2023 pick are stored as a first and a second), which would
raise the trades' prices and so `q*`. This choice is fixed here, before any price. **Sensitivity, not a
gate:** `q*` and its interval are also reported on the trades and assets without conditional ones (five
trades).

### 2.2 Pricing

Each trade is priced with a pack rebuilt as of the trade date with the trade gate's machinery
(`trade_gate.gate_core`): `load_inputs(conn, Y, trade date)` with `Y` the trade's calendar year (seasons
through `Y - 1`, the last completed one, contracts signed through `Y`, games before the date), its own fits,
and the live 2027 pack's curve and persistence as in amendment A3 and round 3. No re-sign piece (the gate's
packs carry none).

- A player is priced from the pack's rostered contracts (`trade_gate.price_asset`). A pick of the pack's
  draft with an overall number takes `slot_value`; any other pick through `Y + 2` takes the existing
  future-pick value by round and original club. A pick past `Y + 2` or a player without a pack row leaves
  the trade unpriced; it is counted and reported.
- **Known limitation:** the store carries a contract's signing year, not its date, so a quarterback's deal
  signed later in the trade's year is the one the pack reads (Wilson's 2022 extension, Rodgers' 2023 Jets
  deal; Watson's 2022 deal was signed with the trade). Not corrected, reported.

### 2.3 The measured number

The neutral frame is the trade gate's (`trade_gate.neutral_frame`: the middle window's weights, need 1,
slot values) with the premium `q` multiplying every veteran quarterback's worth in every season, on either
side of the trade (Goff in trade 3 too). The trade's **neutral balance** is the receiving club's neutral gain
(what it receives less what it sends less the dead money it creates). It is linear in `q`:
`balance(q) = A + q x B`, `A = balance(0)`, `B = balance(1) - A`.

- Each trade's multiplier `q_i = -A / B` when `B > 0`. When `B <= 0`, `q_i = +infinity` if `A < 0` (no
  premium evens it) and `q_i = 0` otherwise.
- `q* = median(q_i)`.
- Interval: 10,000 bootstrap resamples of the trades (with replacement, `numpy.random.default_rng(20261210)`),
  the median of each; the 80% interval is the 10th percentile (numpy method `lower`) to the 90th (method
  `higher`) of those medians.
- **Shipped `q`** = the interval's lower end rounded down to 0.1, and never below 1.0.
- **Too few:** fewer than 6 priced trades stops the round after the measurement, NEEDS_CONTEXT, nothing ships.

## 3. Part B: where it applies, and how (Part C)

Applies to a quarterback on a veteran contract (`players[].veteran`) in every frame: holding, receiving,
neutral, and his re-sign value (worth over the new APY). Not to prospects, drafted prospects, rookie-deal
quarterbacks, pending free agents, slot values or future picks.

**Call: in the frame, not in `worth_by_season`.** The pack gains `qb_veteran_premium` (number, 1.0 when
absent) and `players[].veteran` (boolean, false when absent), and the engine's `playerValue` and
`resignValue` multiply a veteran quarterback's worth by it (the Python frame the same). Scaling
`worth_by_season` at build time would also move needs (the league median every club's quarterback need is
read against, which drafted prospects never reach), windows, team strength and with it every future pick's
value, the depth read and the team sheet. Part B rules those out. The holding club's on-field loss floor
(Lane 322) is left unscaled. The premium travels in the `draftsim/gates` record (`qb_veteran_premium`),
published only on a pass, and the pack reads it from there.

## 4. Gates (all must pass; nothing ships otherwise)

1. **Real trades.** Round 3's trade gate (`gates-round3`: fit drafts 2015 to 2020, test drafts 2021 to 2025,
   the pick rule, seed 20261209), computed once with `q = 1` and once with the shipped `q` from the same
   packs and offers. Passes when, on the test drafts, the real both-accept rate with `q` is at least the
   rate with `q = 1`, and the lopsided decline rate with `q` is at least the rate with `q = 1`.
2. **Position counts.** 200 computer drafts (the engine's `computerDraft`, seeds 0 to 199) on the new dev
   pack. Passes when the mean first-round quarterbacks a draft is within the need gate's tolerance (25%) of
   history: 47 first-round quarterbacks in the 15 drafts 2012 to 2026 (`research.nfl_draft_outcomes` on dev),
   3.133 a draft, so 2.35 to 3.92. Every position group is also reported, with `q` and with the premium set
   to 1 on the same pack (the existing position gate's output).
3. **Cases.** Reported for Herbert, Allen, Burrow, Mahomes, Jackson, Hurts, Prescott, Love, Lawrence,
   Stroud, Murray and Willis from the new pack: 2027 worth, weighted worth, neutral receiving value, before
   (premium 1) and after (premium `q`), and the cost in picks. **Call:** the receiving club is the club
   holding the earliest 2027 pick other than the player's own; its own picks (2027 order, 2028 and 2029
   future picks it owns) are searched for the smallest set, then the least neutral value, whose neutral
   frame gain to the player's club (`frameGain` of the engine's neutral frame: the picks received, the
   player sent, his dead money) is 0 or more. The engine's counter tries one or two assets only, so the
   search runs over every set up to eight picks with the counter's same neutral sum. The real trades' costs
   (their assets and the neutral value of the picks given at the trade date) are shown beside them. This
   gate passes when every case is reported; it carries no threshold.

## 5. What a pass publishes

The next `draftsim/gates` record on dev, the previous one with `qb_veteran_premium = q`. A dev pack is then
built with `--out` into a scratch folder and Herbert's neutral value read from it. Production is not written.

## Amendments

**A1 (2026-12-10, founder ruling via the coordinator, written before any number of it was read).** The
results of sections 2 to 4 stand as run: `q*` 2.456, interval 0.768 to 3.313, shipped `q` 1.0 by section 2.3,
gate 2 failed. The founder: "If Mahomes, Allen, or Burrow were ever traded it would likely cost 4+ 1s."
Watson's price came despite his baggage. The shipped `q` is now set from an elite-quarterback anchor:

1. `q` is the value at which the median neutral receiving value (the engine's `playerValue` in its neutral
   frame, receiving, with his re-sign value) of Josh Allen, Joe Burrow and Patrick Mahomes equals 4.5 times
   the mean neutral value of every club's 2028 first-round pick in the same pack (the 2027 dev pack). Each
   player's value is linear in `q` (piecewise, through the re-sign term's floor at zero), so the median is
   increasing in `q` and is solved directly by bisection. Rounded to the nearest 0.05. It must lie inside
   the measured 80% interval, 0.768 to 3.313; a solution outside is clipped to the interval's edge and the
   results say so.
2. Gate 1 (section 4.1) runs at that `q` and must pass: real both-accept and lopsided decline on the test
   drafts each at least their value at `q = 1`.
3. Gate 2 is **waived for this round**. It fails identically at `q = 1` and at `q*` (4.26 first-round
   quarterbacks a draft), the premium never enters the pick rule, and the coordinator has confirmed that
   count is pre-existing and independent of the day's pick noise change. A separate lane handles it.
4. Gate 3 is reported at the anchored `q`, each cost also as a count of first-round picks.
5. On a pass, `q` ships through the next `draftsim/gates` version (`qb_veteran_premium`) and the pack field.
