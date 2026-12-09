# NFL draft: who each team re-signs, round 2 (preregistration, Lane 320)

Committed 2026-12-09, before any round 2 model was fitted. Round 1 is
[2026-12-09-nfl-draft-resign-preregistration.md](2026-12-09-nfl-draft-resign-preregistration.md) and its
[results](2026-12-09-nfl-draft-resign-results.md): the gate failed on skill (0.070 against 0.10) with a
calibration slope of 0.956, and the labeled fallback shipped.

## 0. This is a second look at the same holdout

Round 2 is judged on the same events, the same training years (expiries 2013 to 2021) and the same holdout
(expiries 2022 to 2025) as round 1. The holdout has already been seen once: round 1's result is known, and the
features below were chosen after it. A pass here is therefore weaker evidence than a pass in round 1 would have
been. To keep it honest:

- the thresholds are round 1's, unchanged: Brier skill against the position base rate of **at least 0.10**,
  calibration slope **between 0.8 and 1.2**, both on the holdout;
- one model is primary and only it is judged. The other is reported as a description and cannot pass the gate;
- hyperparameters are fixed below. There is no tuning, no feature selection and no third attempt today.

Everything in round 1's sections 2 (events and labels), 7 (the new deal's cost) and 8 (into the pack) is
unchanged.

## 1. Why

The round 1 fallback is flat: every veteran quarterback reads 0.47 and every wide receiver 0.38. Real clubs keep
established starters at much higher rates than depth players, and the round 1 features cannot see who starts or
how much the club invested in him.

## 2. Features

Round 1's features stay (position group, age and its square, on-field worth `V` in season E, deal kind, APY share
of the cap at signing, the club's cap space in league year E+1, seasons with the club). Round 2 adds the
following, each read from data known at the end of season E:

1. **Snap share in E and in E-1.** The value model's `share` (snaps in his position's phase over the league's
   mean club total of that phase, games for K and P, capped at 1.1), from `nfl_player_seasons`. 0 for a season
   with no row.
2. **Starter flag.** His depth slot at his club in season E by Lane 318's ordering (`depth`: the club's players
   at his season position ordered by their share of the club's own phase total). He starts when his slot is
   inside the position's starters (QB 1, RB 1, WR 3, TE 1, OT 2, IOL 3, EDGE 2, IDL 2, LB 2, CB 3, S 2, K 1,
   P 1, LS 1). No row in E means 0.
3. **Guaranteed money at signing** as a share of the cap of the year signed (`nfl_contracts.guaranteed`).
4. **First-round pick**: any of his contracts carries a draft overall of 32 or better.
5. **Fifth-year option exercised.** The source has no option contract type: it folds an exercised option into
   the rookie deal's year lines (round 1, section 2). So: a `Drafted` first-round deal whose last season E is
   at least its fifth (`E >= year_signed + 4`). Known at E: the option is decided in the May before year five.
6. **Worth rank within the position, league-wide.** His `V` in E ranked among every player-season row at his
   season position in E (1 is best, ties take the better rank), over `32 x starters` for the position. A
   player with no row in E ranks one past the last. This replaces the within-position tercile.

**Pro Bowl and All-Pro are skipped.** nflverse carries them only as career totals on the draft picks file
(`nfl_draft_outcomes.probowls`, `allpro`), read at one date, not by season. A career total would leak honors won
after E.

## 3. The models

**Primary: gradient-boosted trees.** scikit-learn `HistGradientBoostingClassifier`, `loss = log_loss`,
`learning_rate = 0.05`, `max_iter = 300`, `max_leaf_nodes = 15`, `min_samples_leaf = 40`,
`l2_regularization = 1.0`, `early_stopping = False`, `random_state = 0`. Inputs: the numeric features raw (age,
age squared, `V`, APY share, cap space share, seasons with the club, share in E, share in E-1, starter flag,
guarantee share, first round, option exercised, scaled worth rank) and one column per level of position group
and deal kind. Monotone constraints: increasing in `V`, share in E and share in E-1; decreasing in the scaled
worth rank (a smaller rank is more worth); none on the rest.

**Amendment A1, before any fit on the store.** The unit tests' synthetic check (3,000 training rows whose truth
is a logistic in worth and age) gave the settings above a calibration slope of 0.77: 300 rounds of 15-leaf trees
overfit at this sample size, and the real training set (4,636 events, a weaker signal) would overfit more. The
trees become `max_iter = 100`, `max_leaf_nodes = 8`, `min_samples_leaf = 80`, everything else unchanged; on the
same synthetic check they give a slope of 0.99. One alternative was tried, on synthetic data only. No model had
seen the store's events, training or holdout, when this was decided.

**Descriptive: round 1's logistic** (L2, `C = 1.0`, `lbfgs`, standardized numeric, one-hot group and kind with
the first level dropped) on the same round 2 features. Reported, never gated.

## 4. The gate

On the primary model only, the holdout 2022 to 2025 after training on 2013 to 2021:

- Brier skill `1 - Brier(model) / Brier(base)`, the base being each of the 14 positions' training re-sign rate:
  **at least 0.10**;
- calibration slope, the unpenalized logistic regression of the holdout label on the model's logit: **0.8 to
  1.2**.

Both must pass. The verdict is recorded as the next `draftsim/gates` version (`resign_model` true on a pass).

## 5. On a pass

The pack fits the primary model on every event it can label (round 1, section 8) and reads every expiring player
from it. The `resign` fallback label drops.

## 6. On a failure: the improved fallback

Empirical rates by **position group** (QB, RB, WR, TE, OL, DL, LB, DB, ST) **x starter flag x worth rank band**,
shrunk toward his position's (one of the 14) training rate with **3** pseudo events:
`(re-signed + 3 x position rate) / (events + 3)`. A position with no training events reads the overall rate.

The rank bands are scaled by the position's starters per team `S`: rank `10 x S` or better, `10 x S + 1` to
`32 x S`, and the rest. For a quarterback that is top 10, 11 to 32, and the rest; for a wide receiver top 30,
31 to 96, and the rest. On the scaled rank of section 2.6: at most 10/32, at most 1, above 1.

Its holdout Brier skill and slope against the same base are reported. It is not gated: it ships with the label
because the model failed. The label's words change to say what the rates now read: "Re-signing odds use past
rates by position, starting role and play".

## 7. Reading a player in the pack

The pack reads players whose deals end from the season before the draft through the horizon. For a deal ending
after season E, with `o = min(E, draft year - 1)` the last season observed:

- share in E, the starter flag: season `o`; share in E-1: season `o - 1`;
- `V` and the worth rank: observed in E when E is before the draft year; otherwise his projected `V` for E,
  ranked among every projected player at his position for that season;
- the rest as round 1.

## 8. Also in this lane, not gated: specialists' needs

A ruling, not a model. A kicker's, punter's or long snapper's need in `teams.needs` is bounded to
`[0.7, 1.0]` instead of `[0.6, 1.6]`: the median ratio swings on their small worths and put specialists in
many teams' top three, while clubs rarely draft them. The bounds were first briefed as `[0.85, 1.15]`; the founder
changed them before any fit (clubs usually find K, P and LS outside the draft unless the player is an
all-world talent), so a specialist need never lifts above neutral and a club with an established specialist sits
below it. On dev's draft history (2012 to 2026) clubs drafted about 2.1 kickers, 2.1 punters and 1.1 long
snappers a draft, on average in rounds 5.6 to 6.2, and only 3 specialists in rounds 1 to 3 in 15 drafts (the
earliest at pick 59).

## 9. Results

`python -m research.draftsim.value --task resign-gate-round2 --results PATH` runs once, records the verdict and
writes `docs/research/2026-12-09-nfl-draft-resign-round2-results.md` and its JSON.
