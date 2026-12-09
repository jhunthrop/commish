# NFL mock draft values: preregistration (phase 2)

**Written:** 2026-12-09, before any fit of this phase and before any outcome of the value model was
read. Lane 312. Spec: `docs/superpowers/specs/2026-12-09-nfl-mock-draft-design.md` sections 6, 8.1
and 9. Contracts: `docs/superpowers/specs/2026-12-09-nfl-mock-draft-contracts.md` section 1 (the
pack) and section 2 (the frame, which the trade gate reproduces in Python).
**Reads before writing:** row counts and season coverage of the dev copy (`localhost:5432/commish`),
the headers of three nflverse assets (`snap_counts_2024.csv`, `stats_player_week_2024.csv`,
`advstats_week_def_2024.csv`), the player universe's positions. No value, contract or trade row was
read. No fit ran.
**The lock:** the commit that adds this file. Every fit, gate and result of this phase comes after it.
**Results:** `docs/research/2026-12-09-nfl-draft-value-results.md`, reporting every number named here
whether it passes or not.

## 1. What is fixed in advance

Every choice below is fixed by this document. A later change is an amendment, appended at the end with
its date and reason, and never loosens a gate after a fit has been read.

### 1.1 Units and horizon

- One point is $1M. `worth_by_season[s]` is stated in season `s`'s own cap dollars (the player's
  value as a share of that season's projected cap, times that cap), so that
  `worth - cap_number / 1e6` (contracts §1) compares like with like. The conversion back to the
  pack's league year (contracts: "1 point = $1M in the league year the pack is built for") is folded
  into each team's `season_weights` as the factor `cap[league_year] / cap[s]`. **(call)**
- The horizon is five seasons, `draft_year` to `draft_year + 4`.
- The projected cap of a future season is the last known cap grown at the median yearly growth of the
  league cap over the ten known seasons before it, excluding 2021 (the pandemic cut) and 2022 (its
  rebound).

### 1.2 Inputs (data windows)

- **Season inputs** (new table `research.nfl_player_seasons`, ingested from nflverse
  `snap_counts_<season>.csv` and `stats_player_week_<season>.csv`, regular season only): per player
  and season the offense, defense and special teams snaps and their team totals, the games played,
  the primary team (most snaps), the most frequent snap position, and the season sums of the stats
  named in 1.3. Seasons 2013 (the first with snap counts) to the current season. Players keyed by
  gsis id; a snap-count row whose PFR id maps to no gsis id is kept under `pfr:<id>` and counted.
  Birth dates come from nflverse `players.csv` (already the universe's source) into the same rows.
- Play-by-play participation (`pbp_participation`) and PFR's defensive advanced stats are not used
  in this phase: the stats file carries every direct defensive play from 2013 on, while
  participation stops before the current seasons and PFR's defensive file starts in 2018. **(call)**
- Contracts, cap history, rookie scale, draft outcomes, trades and pick ownership come from Lane 311's
  tables (`nfl_contracts`, `nfl_contract_years`, `nfl_cap_league`, `nfl_rookie_scale`,
  `nfl_draft_outcomes`, `nfl_trades`, `nfl_pick_ownership`) and the draft order from its function.
- The 2026 season (in progress at the build) is an input to the 2027 pack only. No gate reads a 2026
  outcome (the standing 2026 held-out ruling).

### 1.3 On-field value per player and season (spec 6.1)

Positions: `QB RB WR TE OT IOL EDGE IDL LB CB S K P LS`. Snap position to pack position: T, OT, LT,
RT to OT; G, C, OL, OG, LG, RG to IOL; DE, OLB, EDGE to EDGE; DT, NT, DL to IDL; ILB, MLB, LB to LB;
CB, DB to CB; S, FS, SS, SAF to S; FB to RB; the rest as named. In the pack a player's position is his
contract's position mapped the same way when he has one (OTC's `ED` to EDGE), else the snap position.

`V = share x quality`, where

- `share` = the player's snaps in his position's phase (offense for QB RB WR TE OT IOL, defense for
  EDGE IDL LB CB S, special teams for LS; games played for K and P) over the league's mean team total
  of that phase in that season, capped at 1.1.
- `quality` = `clip(1 + 0.5 x Q, 0.25, 2.0)`, `Q` the mean of the position's rate z-scores below.
  Each rate is shrunk toward the position-season mean by `m` units of its denominator before the
  z-score (`m` = 100 plays for per-play rates, 300 snaps for per-snap rates, 10 attempts for kicks
  and punts). z-scores are taken within position and season over players with at least 100 phase
  snaps (K, P: at least 8 games).

| Position | Rates in Q (sign) |
|---|---|
| QB | (passing EPA + rushing EPA) per (attempts + sacks + carries) (+) |
| RB | (rushing EPA + receiving EPA) per (carries + targets) (+); (carries + targets) per offense snap (+) |
| WR, TE | receiving EPA per target (+); targets per offense snap (+) |
| OT, IOL | the primary team's sacks suffered per dropback (-); the primary team's rushing EPA per carry (+) |
| EDGE, IDL | (sacks + 0.5 QB hits + 0.5 tackles for loss) per defense snap (+) |
| LB | (solo tackles + 0.5 assists) per defense snap (+); (tackles for loss + sacks) per defense snap (+); (passes defended + interceptions) per defense snap (+) |
| CB | (passes defended + 2 interceptions) per defense snap (+) |
| S | (passes defended + 2 interceptions) per defense snap (+); (solo tackles + 0.5 assists) per defense snap (+) |
| K | field goals made over expected per attempt (+), expected from the league's make rate by distance bucket that season |
| P | net yards per punt (+); punts inside the 20 per punt (+) |
| LS | none (`quality` = 1) |

### 1.4 Projection, shrinkage and age (spec 6.1)

Per position, a ridge regression (penalty 1.0 on standardized features, intercept unpenalized) of
`V[t]` on `V[t-1]`, `V[t-2]`, `V[t-3]` (0 when absent), `h1 = max(0, age - 27)`,
`h2 = max(0, age - 31)`, `V[t-1] x h1`, `V[t-1] x h2`, where `age` is at September 1 of season `t`.
The intercept and penalty are the shrinkage toward the position mean, the hinge terms the age curve.
Training pairs: every player with `V[t-1] > 0` or `V[t-2] > 0`; `V[t]` is 0 when he took no snap.
Missing birth date: age is 22 plus seasons since his first season in the store. Seasons beyond the
next are projected by feeding each projection back in as the next season's `V[t-1]`.

### 1.5 Value to dollars (spec 6.2)

Per position, a least-squares line `share_of_cap = a + b x V_hat` over veteran contracts (signed after
the player's rookie deal, or undrafted, `apy > 0`) signed in the three league years before the pack's
league year, where `V_hat` is the player's projected `V` for the contract's first season from data
through the season before it, and `share_of_cap = apy / cap[year_signed]`. The slope is constrained
at 0 or more; the floor of the line is the position's 10th percentile share among those contracts.
`worth[s] = max(floor, a + b x V_hat[s]) x cap[s] / 1e6`. A position with fewer than 15 such
contracts pools its contracts with its group (OT+IOL, EDGE+IDL, LB+S, CB+S, K+P+LS) for the line and
keeps its own floor.

### 1.6 Prospects, slots and future picks (spec 6.4, 6.5)

- History: drafts 2013 to 2021 (five observed seasons each through 2025), the drafted player's
  realised `V` in each of his first five seasons, 0 when he took no snap.
- Curve: per position, `mean V[k]` at slot `n` (`k` = 1..5 seasons from the draft) by a
  least-squares fit of `V` on `log(n)` per `k` per position (a position with fewer than 40 picks in
  the window takes its group's coefficients). Prospect worth by season = the dollar mapping of
  `max(0, curve(position, board_rank, k))`, where the board rank stands in for the slot. **(call:
  the realised value of the player our own model measures, not w_av, so prospects and veterans are
  in one unit)**
- Position mix by slot: the share of each position among picks within 16 slots of `n`.
- `slot_value[n]` = sum over positions of mix x curve worth minus the rookie scale cap by season at
  `n`, four seasons, then 0 (contracts: 0 past the contract).
- The rookie scale by season: Lane 311's four-year total and year-one cap at that slot for the draft
  year (the latest year it holds grown by the cap growth when the draft year is absent), years two to
  four rising by an equal step that makes the four sum to the total.
- Future picks: the original team's projected strength (its roster's summed worth in the next season,
  ranked, weakest first) gives an expected slot within the round, regressed toward 16.5 by `rho^k`
  for a pick `k` drafts out, `rho` the year-to-year correlation of team win percentage over 2013 to
  2025 regular seasons (from the stored games), with a normal spread whose sd is the residual sd of
  that regression times `sqrt(k)`; `surplus_by_season` is the expectation of `slot_value` over that
  spread on slots 1..32 of the round, shifted `k` seasons.

### 1.7 Needs, windows, weights (spec 6.6, 6.7)

- Starters per position: QB 1, RB 1, WR 3, TE 1, OT 2, IOL 3, EDGE 2, IDL 2, LB 2, CB 3, S 2, K 1, P 1,
  LS 1. A team's position value is the summed worth of its top starters (by worth, counting a player
  only in seasons his contract covers) plus 0.25 of the next one, over the next three seasons
  weighted 0.5, 0.3, 0.2.
- `need = clip((league median / team) ^ 0.5, 0.6, 1.6)`; a team at 0 is 1.6.
- Window from the team's summed worth of all players in the next season, ranked: top 10 `contend`,
  bottom 10 `rebuild`, else `middle`.
- Window weights over the five seasons: contend 1.0, 0.85, 0.7, 0.6, 0.5; middle 1.0, 0.9, 0.8, 0.7,
  0.6; rebuild 0.8, 1.0, 1.0, 0.9, 0.8; times `cap[league_year] / cap[s]`. The neutral frame (trade
  gate, contracts "neutral") is the middle window with need 1.

### 1.8 General-manager profiles (spec 7.3)

From `nfl_trades` 2013 on: `trade_rate` = the team's trades per season over the league mean;
`up_bias` = (trades where the team gave its own later pick for an earlier one minus the reverse) over
its pick trades, shrunk by 5 trades toward 0; `pos_pref[p]` = the team's share of draft picks at `p`
over the league's (2013 to the last draft), shrunk by 20 picks, clipped to [0.8, 1.2];
`margin` = `m0 + 0.5 x team's mean neutral loss per trade` (its overpayment, shrunk by 5 trades
toward 0, clipped to [-m0/2, m0]), with `m0` the base margin chosen in 2.3.

`m0` is chosen by the trade gate's procedure (2.3) on the even drafts 2016 to 2024 and judged on all
ten. **(call: the fallback of spec 9 widens the margin; fitting it on half the drafts keeps the gate
honest)**

## 2. The gates (spec 9, tightened where stated)

### 2.1 Value model, per position

Leave-one-season-out over target seasons 2015 to 2025: for each target season `T` the ridge is fit on
the pairs of every other target season in 2014 to 2025 and predicts `V[T]` from history through
`T - 1`. Population: players at the position with at least 100 phase snaps in `T - 1` (K, P: 8 games).
Baseline: `V[T - 1]` alone. **Passes** when the model's pooled RMSE over the eleven folds is lower than
the baseline's **and** the model's RMSE is lower in at least 6 of the 11 folds (tightened: spec asks
only "better"). A failed position is on the fallback `value:<POS>`: `worth[s]` from the dollar mapping
of contracts alone, the line of 1.5 refit with `V_hat` replaced by the player's last-season `share`,
labeled "<Position> values use contracts and playing time only".

### 2.2 Picks

The spec's pick gate runs only on drafts with a dated consensus board captured the day before. None
exists before Lane 311's board ingest (2026-12). The gate is recorded **not runnable** for this pack,
with no fallback label (the computer picks are the engine's, spec 8.1); it runs on the 2027 draft the
week after it, against the board Lane 311 captured on 2027 draft eve.

### 2.3 Trades

For each draft 2016 to 2025, a pack is rebuilt as of April 1 of that draft year from the same code
(contracts by `year_signed` and their year lines, values from data through the season before, needs,
windows, picks). Draft-window trades: every trade dated April 15 to May 5 of the draft year with at
least one pick of that draft on either side; an asset the pack cannot price (a player with no value
row, a pick beyond the horizon) drops the trade from the count, and the count says how many.

- **Real trades:** both teams' frames (contracts §2, the Python reference of the engine's sum)
  exceed their margins on at least **80%** of the counted trades.
- **Lopsided offers:** 2,000 offers (seed 20261209), 200 per draft: two random teams, one to three of
  each side's picks of that draft and the next, chosen so the neutral value of one side is 1.25 times
  the other's (within 0.02). The losing team declines (frame gain at or under its margin) on at least
  **95%**.
- `m0` (section 1.8): the smallest value on the grid 0, 0.25, ..., 6 at which the lopsided rate on the even
  drafts reaches 95%; the real-trade rate is then judged on all ten drafts at that `m0`.
- **A failed real-trade gate:** the margin stays at `m0` (the lopsided gate binds), and the pack lists
  `trade:margin` with the label "Computer teams may turn down some trades real teams made". A failed
  lopsided gate at every `m0` on the grid: `m0` = 6 and the label "Computer teams weigh trades with a
  wide margin this week".

## 3. What the results report

Per position: the population, pooled RMSE of model and baseline, folds won, pass or fail, the ridge
coefficients, the dollar line (a, b, floor, n). The prospect curve coefficients. `rho` and the
residual sd. The cap growth. Per draft: trades counted and dropped, both-accept rate; the lopsided
rate per draft; `m0`. Every fallback the pack carries.

## Amendments

**A1 (2026-12-09, before the trade gate or any GM profile was computed).** Section 1.8's margin
formula has its sign backwards against its own words: a team that overpays in its trades should need
less to accept, not more. It reads: `margin = m0 + adj`, `adj = clip(-0.5 x overpayment, -m0/2, m0)`,
where `overpayment` is the team's mean neutral loss per trade (what it gave minus what it got, in the
neutral frame), shrunk by 5 trades toward 0, from its trades before the draft being judged. No gate,
threshold or window changes.

**A2 (2026-12-09, before persistence was fitted).** Section 1.6 names win percentages over 2013 to 2025;
the store's game table starts in 2016, so `rho` and the residual are fitted on 2016 to 2025.

**A3 (2026-12-09, before the trade gate ran; one debugging pack of the 2024 draft had been built and
its 29 window trades printed while fixing the loader).** The store cannot fit the prospect curve or the
pick persistence as of the early gate drafts: realised values start in 2013, so no draft has five
observed seasons before 2019, and the game table starts in 2016. Every past pack of the trade gate
therefore uses the curve (drafts 2013 to 2021) and the persistence (2016 to 2025) the live pack fits.
Everything else in a past pack stays as of its April 1. Thresholds, windows and the m0 procedure do not
change.
