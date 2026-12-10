# NFL draft values: worth in wins, not in what clubs pay (preregistration, Lane 331)

**Written:** 2026-12-10, before any fit of this round and before any gate number of it was read. Reads before
writing: the columns of `research.nfl_player_seasons`, `research.nfl_contracts`, `research.nfl_contract_years`
and `research.nfl_trades` on dev, the dev `draftsim/gates` record's failed positions (none) and the first page
of ESPN's public transactions feed for 2019 (its shape only: dated rows with free text). No V, contract amount,
score, trade value or gate number was read.
**The lock:** the commit that adds this file. Every fit, gate and result of this round comes after it. An
amendment is a dated note below that never loosens a gate after a number was read.
**Results:** `docs/research/2026-12-10-nfl-draft-wins-worth-results.md` and its JSON, reporting every number
named here whether it passes or not.

Everything not named here is the value preregistration's (2026-12-09), its amendments, rounds 2 and 3, the
re-sign rounds, Lanes 322, 324 and 330 and Lane 329's upgrade rule (its preregistration sections 2.1 to 2.4 and
amendment 6), unchanged. Lane 329's preregistration and results stay the record of a failed round.

## 1. Why

The founder's standing ruling (2026-12-10): trade value is the upgrade a player makes over a club's starters at
every position, a needy club pays far more, and elite quarterbacks cost "4+ firsts". Lane 329 built that rule on
the value preregistration's §1.5 dollar line, fit on what clubs pay veterans, so a star's worth came out at about
his cap number and his upgrade less his cap at zero or below. This round measures worth in wins and puts a win in
dollars by what a win costs under the cap.

## 2. The model

### 2.1 Wins per V, by position

- **Club-seasons:** every club and regular season 2013 to 2025 whose games are all in `research.nflverse_games`
  (2013 is the store's first season of snap counts, so the brief's 2012 is not available; **call**). 2026 is
  not read (the standing 2026 held-out ruling).
- **Target (named):** point differential per game, `(points for - points against) / games`, regular season.
- **Features:** at each pack position, the sum of the club-season's starters' `V` (the value preregistration
  §1.3), the starters being the club's `k` players with the largest `V` that season, `k` the engine's starter
  slots (QB 1, RB 1, WR 3, TE 1, OT 2, IOL 3, EDGE 2, IDL 2, LB 2, CB 3, S 2, K 1, P 1, LS 1), fewer when it has
  fewer. A player belongs to the club of his row (his primary team, most snaps) in the season, at his snap
  position mapped to the pack's.
- **Pooled model:** `y = a + c̄ x (sum of every position's feature)`, least squares, `c̄` at 0 or more.
- **Position model:** `y = a + Σ_pos c_pos x X_pos`, minimizing `Σ (y - a - Σ c_pos X_pos)^2 + λ Σ_pos (c_pos - c̄)^2`
  with every `c_pos >= 0`, `a` unpenalized, `c̄` the pooled model's slope on the same rows, **penalty λ = 100**
  (squared points per game). Solved as non-negative least squares on the centred rows stacked over
  `sqrt(λ) I` against `sqrt(λ) c̄`.
- **Points to wins:** `β`, the least-squares slope of win share per game (wins plus half the ties, over games) on
  point differential per game over the same club-seasons.
- **Wins per V-point** at a position, per season: `wpv_pos = c_pos x β x G`, `G = 17` (the schedule since 2021).
- **Validation, leave one season out:** for each season 2013 to 2025, both models are fit on the other seasons
  (`c̄` refit on them too) and predict that season's club-seasons. The pooled held-out RMSE over all predictions
  is compared. The position model ships when its held-out RMSE is lower than the pooled model's; otherwise every
  position takes `c̄` (the pooled one ships). Both RMSEs, the fold-by-fold RMSEs and the full-data coefficients of
  both models are reported.

### 2.2 Replacement

- **Minimum salary (named)**, the league minimum for a player with no credited season: 2013 0.42, 2014 0.42, 2015
  0.435, 2016 0.45, 2017 0.465, 2018 0.48, 2019 0.495, 2020 0.61, 2021 0.66, 2022 0.705, 2023 0.75, 2024 0.795,
  2025 0.84, 2026 0.885, 2027 0.93, 2028 0.975, 2029 1.02, 2030 1.065 ($M; the 2011 and 2020
  agreements). A season past the table grows by the cap growth.
- **Near-minimum (the pay cutoff, named):** the player's contract in force that season (a non-void line in the
  season, the latest signed when two qualify) has an APY of at most **1.5 times** that season's minimum. That
  covers the veteran minimum's steps up to four to six credited seasons and late-round rookie deals.
- **Started at least 4 games (named proxy):** the store holds season sums, no starts. A player "started 4 games"
  when his phase snaps over his club's phase snaps per game come to at least 4 (offense for QB RB WR TE OT IOL,
  defense for EDGE IDL LB CB S, special teams for LS), and for K and P when he played at least 4 games.
- **Replacement V** at a position = the mean `V` of those player-seasons over 2013 to 2025. A position with fewer
  than 20 of them takes its group's mean (`POSITION_GROUPS`: OT+IOL, EDGE+IDL, LB+S, CB+S, K+P+LS).
- **Wins above replacement** in a season: `WAR = wpv_pos x max(0, V - V_repl_pos)`.

### 2.3 Dollars per win

- Per season `t` of 2013 to 2025: `dollars_per_win[t] = (32 x cap[t] - 32 x 53 x min[t]) / Σ WAR`, the sum over
  every club-season starter of season `t` (2.1's starters) of his WAR that season. **Roster size 53** (named).
- Its share of the cap, `d[t] = dollars_per_win[t] / cap[t]`. A pack uses `d` = the mean of `d[t]` over the three
  latest seasons before its draft year whose regular season is complete in the store (2023 to 2025 for the 2027
  pack), and `dollars_per_win[s] = d x cap[s]` in every horizon season.
- **Worth (replaces the §1.5 line for veterans and every other use of it):**
  `worth[s] = wpv_pos x max(0, V_hat[s] - V_repl_pos) x d x cap[s] / 1e6` points. As a line in a share of the cap
  this is `share = max(0, a + b x V)` with `b = wpv_pos x d`, `a = -b x V_repl_pos`, floor 0, so it runs through
  every place the dollar line ran: veterans, pending free agents, prospects (their curve's realised V), slot values
  and future picks. Picks and players stay on one scale.
- A position the gates record lists as failed (none today) reads the wins line at its last observed `V`, held
  flat over the horizon, in place of the share line.
- The fits ship in the pack's fits artifact (wins per V, replacement V, `d`, `β`, the validation table), not as a
  new pack field.

### 2.4 The upgrade rule

Lane 329's rule (its sections 2.1 to 2.4 and amendment 6) on this worth. Lane 329's `r[pos]` is dropped: its fit,
the `upgrade_rate_by_position` pack field and the engine's read of it are removed, and every position prices an
upgrade point at 1. Wins per V now carries position importance.

### 2.5 The holding side (the one asymmetry)

A club that sends a player in the draft window cannot sign a replacement at replacement level before the draft
year's games are played. Its loss counts the full upgrade (2.4), and **the cap it saves in the draft-year season
(horizon season 0) counts at `φ`**, the share of that season's cap that free agency can still turn into wins. Cap
saved in later seasons counts in full (the club has a free agency before them). This applies to every player a
club sends, in every frame, the neutral frame's sending side included, in the engine and the Python reference.
Dead money is unchanged. The receiving side is unchanged.

- **φ (named, "the free-agency share"):** over 2016 to 2025, the dollars clubs spent on veterans signed from April
  1 to September 30 over the cap space clubs held on April 1.
  - Signings and their dates: ESPN's public transactions feed per calendar year
    (`site.api.espn.com/apis/site/v2/sports/football/nfl/transactions?season=YYYY`), rows dated April 1 to
    September 30 whose text begins "Signed" or "Re-signed", less those naming a contract extension, a
    reserve/future contract, the practice squad, a rookie or a draft pick. Each named player is matched to the
    store's contract signed that year by that club (normalized name, club code, `year_signed = YYYY`).
  - Dollars: a matched contract's cap number in that season, counted when the contract is a veteran's
    (`is_veteran`: signed after his rookie deal's year, or undrafted after his first season in the store).
  - Cap space on April 1, per club: `max(0, cap[t] - committed)`, `committed` = the club's season-`t` cap numbers
    of every contract in the store less the after-April 1 matched signings, the year's draft class
    (`draft_year = t`) and undrafted players whose first store season is `t`.
  - `φ = Σ_t Σ dollars / Σ_t Σ_clubs space`, clipped to [0, 1], four decimals. Fit once by a research task and
    carried as a named constant with this provenance; the pack carries it as an optional field
    `free_agency_share` (absent reads 1, no asymmetry; contracts §1 amendment for that field only).
  - If the feed cannot be read, φ is 1, the gates run without the asymmetry and the report says the brief's data
    premise failed.

### 2.6 Past packs

Gates 1 and 2 read past packs as of their dates. As amendment A3 holds the curve and persistence, each past pack
here holds the live (2027) fits of 2.1 to 2.3: wins per V, replacement V and `d` (**call**: the fit needs whole
seasons that past packs would lack, and the gate judges the rule, not the fit's history). φ is the one constant.

## 3. Gates (ship only if all pass)

1. **Draft-window real trades and lopsided offers.** Round 3's harness (`round3.py`, the past packs as of April 1
   with the live curve and persistence, fit drafts 2015 to 2020, test drafts 2021 to 2025, m0 from the fit
   drafts' lopsided offers). Two runs: the **current** reference (the dollar-line worth and today's need frames)
   and the **rule** (this round's worth, Lane 329's upgrade frames with r = 1 and 2.5's φ). Each run draws its
   lopsided offers from round 3's seed in its own core, lopsided in its own neutral values (the worth scale
   differs, so one run's offers are not lopsided in the other's). Pass: the rule's real both-accept rate is at
   least 0.80 and its lopsided offers are declined at least 0.95; **fallback fixed now:** if both runs' real
   rates are under 0.80, the rule's real rate not lower than the current's and its lopsided declined at least
   0.95.
2. **The seven veteran QB trades** (Lane 328's list, `qb_trades.select_trades`, its conditional-assets call), each
   priced in a pack as of its date with Lane 329's gate 2 harness (each club's frame, round 3's pick values when
   the board is held, margins from gate 1's rule run). Pass: receivers accept the real package in at least 5 of 7,
   and senders in at least 5 of 7.
3. **Founder's anchors**, on the engine with a dev pack built by this branch, Lane 329's gate 3 harness
   (`upgrade_anchors_test.go`: clubs at the draft's start, cost = the fewest of the receiving club's picks, this
   draft's and the next two, at most 8, then the least neutral value, that both sides accept; in firsts, the mean
   neutral value of a 2028 first; "none" when no set of 8 clears).
   - 3a. Allen, Burrow and Mahomes to the QB-needy club: the median cost is 3.5 to 6 firsts.
   - 3b. To the top-8 QB club: each costs at least twice his 3a cost, or none.
   - 3c. The top edge rusher by league-year worth: the strong club's cost (two top-16 starting edges) is none or at
     most half the weak club's (two below-median edges), and the weak club's cost exists.
4. **Position counts.** Every need gate in `need_gates_test.go` passes on that pack.
5. **Engine suite on the real pack**, including `TestStartersAreNotGivenAway` (Crosby, Collins),
   `TestFirstPickTakesTheBoardsFirst` (Smith at No. 1 at least 85%) and `TestFirstRoundQuarterbacksMatchHistory`
   (first-round QBs 2.35 to 3.92); and on pack-small `go test ./...`, golangci-lint, the re-recorded fixtures and
   the web draft tests.
6. **Sanity of the scale.** The 2027 pack's top 10 players by league-year worth (`worth_by_season[0]`) are listed
   and at least six are QBs or edge rushers; no K, P or LS is in its top 100.

## 4. Reported, not gated

The wins-per-V table (both models, `β`, the validation), replacement V by position with counts, dollars per win
by season and `d`, φ with its counts (signings read, matched, dollars, space), every gate's numbers, the anchor
cases in firsts (Herbert to the Jets and to the top-8 club, Allen, Burrow, Mahomes, the top edge rusher to the
strong and weak clubs) beside the seven real QB trades' costs in firsts, and Herbert's neutral receiving value.

## Amendments

### A1, 2026-12-10 (before φ or any gate number was read; no gate touched)

- The feed's signing rows also read "Agreed to terms with ..." (seen while paging the feed's shape for 2019, no
  amount read). Those count as signings with "Signed" and "Re-signed". A row can hold several sentences ("Activated
  X. Released Y."), so each named player is governed by the nearest verb before him, and the exclusions are read
  in that verb's clause only.
- The store's games start in 2016, so 2.1's club-seasons are 2016 to 2025 (its own rule: the seasons whose games
  are all in the store). The fits used these seasons from the first run; this records it.
