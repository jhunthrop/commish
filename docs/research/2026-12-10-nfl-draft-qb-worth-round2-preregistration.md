# NFL draft values: quarterback worth, round 2 (preregistration)

**Written:** 2026-12-10, Lane 327, before any fit of this round, before Part A was computed and before
any gate number was read. Round 1 is
[2026-12-09-nfl-draft-value-preregistration.md](2026-12-09-nfl-draft-value-preregistration.md) (1.3 the
on-field value, 1.4 the projection, 1.5 the dollar line, 2.1 the value gate). Its results stand as
recorded: QB passed 2.1 at 0.447 against 0.491, 11 of 11 folds.
**Reads before writing:** the store's stat columns, the column list and per-season sack totals of
`research.nflverse_pbp_plays` (for the EPA per sack yard below), one comparison of three 2024 QBs'
`passing_epa` against the play-by-play sums (it includes sacks), and the header of nflverse's
`stats_player_week_2016.csv`. No QB value, projection, sack-rate correlation or gate number was read.
**The lock:** the commit that adds this file. Everything below comes after it.
**Results:** `docs/research/2026-12-10-nfl-draft-qb-worth-round2-results.md`, every number named here,
pass or fail.

## Why

The 2027 pack projects Justin Herbert at 16.3 points of worth for 2027 against a 58.3 cap number, so a
club receiving him reads about -117. Three causes, one per part:

1. QB quality is one rate, (passing EPA + rushing EPA) per (attempts + sacks + carries): sacks count
   fully against the passer.
2. The in-progress season enters the projection as a full `V[t-1]`.
3. Missed games enter as a low share, the same as poor play.

## 0. The store

- `nfl_player_seasons` gains one stat, `sack_yards_lost` (nflverse `stats_player_week`, season sum, read
  as its absolute value). The store carries no sack EPA. The seasons 2013 to 2026 are re-read on dev so
  every row has it. A QB season with sacks and no sack yards stops the candidate with an error.
- The store starts in 2013 (snap counts), so Part A's pairs are 2013-2014 to 2024-2025; the brief's 2012
  is not in the store.
- **League EPA per sack yard, `e = -0.2703`.** From `nflverse_pbp_plays`, every play with `sack` true and
  an EPA, 2016 to 2025 (the play-by-play the store holds): the sum of EPA over the sum of yards lost
  (12,558 sacks, -22,533 EPA over 83,360 yards). Fixed here, not refitted per season or per pack. A sack's
  estimated EPA is `e x sack_yards_lost`.

## Part A: who owns a sack (a measurement, run first, reported in full)

Seasons 2013 to 2025, complete only. A QB is a player whose snap position maps to QB. Dropbacks =
`attempts + sacks_suffered`; sack rate = `sacks_suffered / dropbacks`.

- **QB pairs.** Every QB with at least 200 dropbacks in both `t-1` and `t`. A **mover** is one whose
  primary club (the store's `team`, most snaps) differs between the two seasons; the rest **stayed**.
- **Team pairs.** Every club in both seasons. Team sack rate = the club's summed sacks over its summed
  dropbacks (all players whose primary club it is, as round 1's OT and IOL rates). A club's primary QB is
  its QB with the most dropbacks that season. The club **changed QB** when that player differs between
  `t-1` and `t`; else it **kept** him.
- **Correlations.** Pearson, across `t-1` and `t`: `r_QB,movers`, `r_QB,stayed`, `r_team,changed`,
  `r_team,kept`, with their counts.
- **Intervals.** 2,000 bootstrap resamples, seed 327, 95% percentile intervals. QB correlations resample
  players (all of a player's pairs together), team correlations resample clubs (all of a club's pairs
  together).
- **The QB's share of sack rate.**
  `w = clip(r+_QB,movers / (r+_QB,movers + r+_team,changed), 0.2, 0.8)`, where `r+ = max(r, 0)`, and
  `w = 0.5` when both are 0. Its interval is the same formula on each resample's pair of correlations.
  `w` is the point estimate, rounded to two decimals, and it is fixed before any candidate is fitted.

## Part B: the candidates

Both keep round 1's share (1.3), ridge form, penalty, standardization and age hinges (1.4) and dollar
line (1.5) except where named. Both touch QB only.

### Candidate 1, full

**QB quality from two rates** (each shrunk toward the position-season mean by 100 plays, z-scored within
season over QBs with at least 100 offense snaps, as 1.3):

- Rate A (+), weight `1 - w`: `(passing_epa + rushing_epa - e x sack_yards_lost) / (attempts + carries)`.
  `passing_epa` includes sacks, so this takes the estimated sack EPA back out.
- Rate B (-), weight `w`: `sacks_suffered / (attempts + sacks_suffered)`.
- `Q = (1 - w) z_A + w z_B`; `quality = clip(1 + 0.5 Q, 0.25, 2.0)` as 1.3. The club's share `1 - w`
  of sack rate stays where it already is, in OT and IOL quality, unchanged.

Candidate 1's `V` for QBs is therefore its own measurement: its projection, its prospect curve for QBs,
its dollar line and its gate all read its own `V`.

**Availability and the partial season:** as Candidate 2.

### Candidate 2, availability and partial season only

Round 1's QB quality, with:

- **Games share** `g` = the player's games over his primary club's games that season (the largest
  `games` among the club's rows; 16 in a complete season through 2020, 17 since), clipped to [0, 1].
  **(call: the brief's "of 17" read as the season's schedule, so a 2015 starter of every game has
  `g = 1`, not 16/17.)**
- **Per-game V** `pV = V / g` (0 when `g = 0`).
- **Features:** `pV[t-1]`, `pV[t-2]`, `pV[t-3]`, `h1`, `h2`, `pV[t-1] x h1`, `pV[t-1] x h2`, and
  `g[t-1]`. The target stays full-season `V[t]`, so the projection still prices missed games. Training
  pairs are round 1's (`V[t-1] > 0` or `V[t-2] > 0`).
- **Later seasons of the horizon** feed each projection back as `pV = V_hat / g_bar` and
  `g[t-1] = g_bar`, `g_bar` the fit's mean `g[t-1]` over its training pairs (its expected availability).
- **The partial season.** A season is in progress when no player in it has a full schedule's games (16
  through 2020, 17 since). When `t-1` is in progress,
  `pV[t-1] <- (n x pV[t-1] + k x pV[t-2]) / (n + k)`, `n` his games in `t-1`, with `pV[t-2]` his
  per-game V in `t-2`; a player with no game in `t-2` is not shrunk. `g[t-1]` stays as observed (his
  games over his club's games so far). **`k = 6`, fixed.** The value store holds season sums only; the
  week-level EPA in the store is raw play-by-play from 2016, not the stats file's `passing_epa`, so a
  truncated-season `V` would be another measurement, and no `k` is fitted. **(call)** The partial-season
  check of the brief is therefore not run.

## The gate (round 1's 2.1, QB only)

Leave-one-season-out over target seasons 2015 to 2025: for each `T`, each model is fit on the pairs of
every other target season in 2014 to 2025 and predicts `V[T]` from history through `T-1`. Population:
QBs with at least 100 offense snaps in `T-1`. Three columns: the current model, Candidate 1, Candidate 2,
each with its pooled RMSE, its per-fold RMSE, its `V[T-1]` baseline's pooled RMSE, and its folds won
against the current model (a fold is won when its RMSE is lower than the current model's in that fold).

- A candidate **passes** when its pooled RMSE is lower than the current model's **and** it wins at
  least 6 of the 11 folds.
- **Candidate 1 also** needs a lower ratio of its pooled RMSE to its own `V[T-1]` baseline's pooled
  RMSE than the current model's ratio. **(call, a tightening: Candidate 1 changes `V` itself, and a
  two-rate `Q` has a narrower spread than one rate, so a lower RMSE could come from a quieter target
  rather than a better projection. This condition makes it beat the current model on skill over its own
  persistence too.)**
- **Ship** the passing candidate with the lower pooled RMSE. Neither passes: the current model stays, and
  the results say what failed. The other positions do not change.

## Ship

A passing candidate is recorded in the next `draftsim/gates` version (a `qb_worth` field: 0 round 1, 1 or
2 the candidate), carrying everything else of the latest record forward, and every pack built after it
reads it. Run once on dev by `python -m research.draftsim.value --task qb-worth-round2`. The production
run is the coordinator's, once, after merge, and needs `--task season-inputs --first 2013 --last 2026`
first (the new stat).

The results show, before (the current model) and after (the shipped candidate, or the candidate the
pack would read if one passed), each as `V_hat` for 2027 and 2027 worth in points: Herbert, Jackson,
Hurts, Allen, Burrow, Mahomes, Prescott, Love, Lawrence, Stroud, Willis, and the five QBs whose 2027
worth moves most. Then a dev pack with Herbert's 2027 worth and his value to a receiving club.

## Amendments

An amendment is dated, says what was read before it, and never loosens a gate after a number was read.

**A1 (2026-12-10, after the dev re-read of 2013 to 2026, before Part A or any fit).** Read: each season's
largest `games` and its sack and sack-yard totals. The largest `games` in a season is 17 in 2013 and 18
in 2023 to 2025: a player traded in season counts the games of both clubs. So a club's games are not the
largest `games` among its rows. They are the most common `games` among the club's rows (ties to the
larger), at most the schedule (16 through 2020, 17 since). The in-progress rule is unchanged (a season is
complete when some player has a full schedule's games, which the trades only make easier to reach; 2026
reads 13 on dev, in progress). The sack yards on dev match the play-by-play's yards lost exactly where
both exist (2016: 7,225).
