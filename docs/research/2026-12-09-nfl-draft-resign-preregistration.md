# NFL draft: who each team re-signs (preregistration, Lane 318)

Committed 2026-12-09, before any re-sign model was fitted. The value model is the one in
[2026-12-09-nfl-draft-value-preregistration.md](2026-12-09-nfl-draft-value-preregistration.md) and its rounds,
unchanged. This round adds one probability and one cost to the team pieces. It runs once.

## 1. Why

A player counts toward his club only in seasons his contract covers, so every expiring starter reads as a hole,
and a player whose deal ends after the season before the draft (a pending free agent) is not in the pack at
all. The re-sign model gives, for each such player, `P(re-sign | his contract ends after season E)`, and the
pack counts `p x worth` for up to three seasons past E.

## 2. Events and labels

Read from `research.nfl_contracts` and `research.nfl_contract_years` (OverTheCap through nflverse).

- **A contract.** Practice squad deals (`contract_type = 'Practice'`) are never events and never count as a
  next contract. A contract with no gsis `player_id` is left out.
- **Its last season E.** The end of the first unbroken run of non-void year lines (a gap means the later lines
  are void years the source did not flag). A contract with no year lines ends at `year_signed + years - 1`.
- **Its club at E.** The team on the year line of E (today's code), else the contract's team.
- **An event.** A contract whose status is `Expired`, `Extended` or `Retired`, with E from 2013 to 2025. These
  are the deals the player was still on when they ran out or were replaced. `Terminated`, `June 1
  Terminated`, `Traded`, `Claimed`, `Renegotiated`, `Reserve`, `Inactive` and `Deceased` deals ended some
  other way and are not events (a renegotiation is the same deal rewritten, not an expiry). 2012 is left out
  of the brief's 2012 to 2025 because the season inputs (on-field worth) start in 2013.
- **Re-signed (label 1).** The player has another non-practice contract with the same club, signed after the
  event's `year_signed` and no later than league year E+1 (`year_signed <= E + 1`). That covers extensions
  signed before E ends, franchise and transition tags, and new deals. The source carries a year and no date,
  so "before or within the next league year's free agency" is read as "signed by the end of league year
  E+1"; a player who left in March and came back in the autumn counts as re-signed. That is rare and
  recorded as a known blur.
- **Tags.** A `Franchise` or `Transition` contract is a re-sign of the deal before it. A tag that itself
  expires is an event like any other.
- **Fifth-year options.** The source folds an exercised option into the rookie deal's year lines, so a rookie
  deal with its option exercised ends after year five and is one event there. A declined option ends it
  after year four. The option itself is not a re-sign event.
- **Retired, or never signed again (label 0).** A player with no next contract with his club in that window
  is labeled 0, retirees included. A retired player brings his club no worth, which is what the label feeds.

## 3. Features (all known at the end of season E)

1. position group: QB, RB, WR, TE, OL (OT, IOL), DL (EDGE, IDL), LB, DB (CB, S), ST (K, P, LS);
2. age at E (September 1), and its square;
3. on-field worth in season E: the value model's `V` (share times quality, the value round's 1.3), 0 when he
   took no snap;
4. the deal: veteran, or a rookie deal by draft round (round 1, round 2, rounds 3 and 4, rounds 5 to 7,
   undrafted). A rookie deal is `contract_type` `Drafted` or `UDFA`;
5. APY as a share of the cap of the year it was signed;
6. the club's cap space in league year E+1 as a share of that cap: one minus the top 51 cap numbers of
   season E+1 among the club's contracts signed by E, over the E+1 cap. The source drops a cut contract's
   later lines, so a club that cut players in March E+1 reads with a little more space than it knew of at E;
   recorded, not corrected;
7. seasons with the club: consecutive seasons up to E on non-practice year lines with that club.

## 4. The model

scikit-learn `LogisticRegression`, L2 with `C = 1.0`, `lbfgs`, on the standardized numeric features (age, age
squared, `V`, APY share, cap space share, seasons with the club) and one-hot position group and deal kind (the
first level of each dropped). Fixed, no tuning.

**Train** on events with E from 2013 to 2021. **Hold out** E from 2022 to 2025.

## 5. The gate (holdout, 2022 to 2025)

- **Brier skill** against the position base rate: `1 - Brier(model) / Brier(base)`, the base being each of the
  14 positions' re-sign rate on the training events. It must be **at least 0.10**.
- **Calibration slope**: the slope of a logistic regression (no penalty) of the holdout label on the model's
  logit. It must be **between 0.8 and 1.2**.

Both must pass. Neither threshold is loosened, and there is no second attempt today.

## 6. The fallback (a failed gate)

Empirical rates by position (the 14) x age band (under 26, 26 to 29, 30 and over) x worth tercile (the
position's `V` terciles on the training events), each cell shrunk toward its position's rate with ten pseudo
events: `(re-signed + 10 x position rate) / (events + 10)`. The pack then carries the fallback label
`resign` = "Re-signing odds use past rates by position, age and play".

## 7. The cost of the new deal (an input, no gate)

On re-signed events, the next deal's APY over the cap of the year it was signed, from scikit-learn
`LinearRegression` on one-hot position, `V`, `V` times each position group, age and age squared. Floored at the
smallest share in its training rows. Trained on E 2013 to 2021, its holdout mean absolute error (share of cap)
on E 2022 to 2025 is reported, then it is refitted on every event through E = draft year minus 2 for the pack.
A projected APY in dollars is the share times the projected cap of league year E+1 (`nfl_cap_league`, projected
past the last known season as the value round does).

## 8. Into the pack

- The pack fits the gated choice (model or fallback) on every event with E through the draft year minus 2 (the
  last whose next league year is over) and applies it to each player whose deal ends after a season from the
  draft year minus 1 (pending free agents) through the horizon's next to last season.
- His worth counts `p x worth` in each of the up to three seasons after E inside the horizon, in `needs`,
  `roster_worth` and `windows`. His cost counts `p x APY` in a separate `expected_resigns` cap line.
- A player under contract in the league year gets `resign: {probability, expected_apy, seasons}`. A pending
  free agent is not under contract, cannot be traded and is not in `players`; he is listed in a new optional
  `pending_free_agents` section with the same `resign` field.

## 9. Results

`python -m research.draftsim.value --task resign-gate --results PATH` runs once, records the holdout metrics
and the verdict in the next `draftsim/gates` version (`resign_model` true on a pass; the `resign` fallback on a
failure) and writes `docs/research/2026-12-09-nfl-draft-resign-results.md`.

## 10. Also in this lane, not gated: depth by snap share

The coordinator's addition. `needs` today counts each position's starters plus a quarter of the next man and
nobody past him. It becomes a weighted sum over the starters and three backups, sorted by held worth, each slot
weighted by its measured snap share. For each position and team-season from 2021 to 2025 (the five complete
seasons ending two before the draft year; fewer for a past draft), the club's players at the position (their
season position, `nfl_player_seasons`) are ordered by snaps in the position's phase (offense or defense
snaps; special teams snaps for LS; games for K and P) over the club's total of that phase (games: the club's
most games by anyone). A slot's share is its mean over team-seasons, an absent slot counting 0. Its weight is its
share over the first starter's, except that a starter within 10 points of the first starter keeps weight 1.
The table is fitted in each pack build and stored with the value fits; it is a description, so it has no gate.
