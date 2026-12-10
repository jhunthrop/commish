# NFL mock draft: the contracts between phases

Date 2026-12-09. Binding on every mock draft lane. Spec: `2026-12-09-nfl-mock-draft-design.md`. A lane that needs a change here stops and asks the coordinator; nobody edits this file alone.

Units everywhere: **points**, 1 point = $1M of on-field value in the league year the pack is built for. Money on the cap is in whole dollars. Seasons are NFL league years (2027 = the league year the April 2027 draft is in). Team codes are nflverse's current 32 (`ARI` ... `WAS`, `LA`, `LAC`, `LV`).

Positions (one list, everywhere): `QB RB WR TE OT IOL EDGE IDL LB CB S K P LS`.

## 1. The draft pack (research writes, the API reads)

One JSON document, gzip, at R2 `commish-runs/draftsim/packs/<version>.json.gz` and in `research.model_artifacts` (kind `draftsim_pack`), plus a pointer `draftsim/packs/latest.json` = `{"version": "...", "built_at": "..."}`. `version` = `<draft_year>-<YYYYMMDDTHHMMZ>`. The API loads the latest at start and every 15 minutes, and keeps a session on the pack it started with (a session stores its `pack_version`).

```jsonc
{
  "schema": 1,
  "version": "2027-20261209T0500Z",
  "built_at": "2026-12-09T05:00:00Z",
  "draft_year": 2027,
  "league_year": 2027,
  "seasons": [2027, 2028, 2029, 2030, 2031],          // the horizon every by-season array follows
  "cap": [{"season": 2027, "cap": 300000000, "projected": true}, ...],
  "fallbacks": [{"piece": "value:EDGE", "label": "Edge rusher values use contracts only this week"}],
  "order": {
    "final": false,
    "picks": [{"overall": 1, "round": 1, "pick_in_round": 1, "original_team": "TEN",
               "owner_team": "TEN", "comp": false, "tie_broken_by": null}]
  },
  "future_picks": [ // the two drafts after draft_year, rounds 1 to 7
    {"season": 2028, "round": 1, "original_team": "TEN", "owner_team": "TEN",
     "expected_overall": 6.4, "surplus_by_season": [0, 9.1, 11.0, 12.2, 10.4]}
  ],
  "slot_value": [ // one entry per overall slot 1..(last pick): expected surplus of a pick there, by season
    {"overall": 1, "surplus_by_season": [18.2, 20.5, 22.1, 21.0, 0]}
  ],
  "rookie_scale": [{"overall": 1, "cap_by_season": [8900000, 11100000, 13400000, 15600000, 0]}],
  "teams": [{
    "team": "TEN", "name": "Tennessee",
    "window": "rebuild",                             // contend | middle | rebuild
    "season_weights": [0.7, 1.0, 1.0, 0.95, 0.9],    // multiplies each season's value in this team's frame
    "need": {"QB": 1.6, "OT": 1.3, "CB": 0.8},       // position multiplier, bounded [0.6, 1.6]; absent = 1.0
    "cap": [{"season": 2027, "committed_top51": 221000000, "dead": 14000000, "space": 79000000,
             "expected_resigns": 31000000}],          // optional (Lane 318), see below
    "gm": {"margin": 2.5, "trade_rate": 0.8, "up_bias": -0.2, "pos_pref": {"QB": 1.1}}
  }],
  "players": [{
    "player_id": "00-0036355", "name": "Jalen Example", "team": "TEN", "position": "WR",
    "age": 26.4,
    "worth_by_season": [14.0, 13.5, 12.6, 11.0, 9.2],  // on-field value in points
    "contract": [{"season": 2027, "cap_number": 21000000, "base_salary": 15000000,
                  "prorated_bonus": 5000000, "guaranteed_salary": 15000000, "void": false}],
    "resign": {"probability": 0.62, "expected_apy": 24000000, "seasons": [2028, 2029, 2030]}  // optional (Lane 318)
  }],
  "pending_free_agents": [{                             // optional (Lane 318)
    "player_id": "00-0037000", "name": "...", "team": "TEN", "position": "CB", "age": 28.1,
    "worth_by_season": [8.0, 7.4, 6.6, 5.7, 4.8],
    "resign": {"probability": 0.58, "expected_apy": 9500000, "seasons": [2027, 2028, 2029]}
  }],
  "prospects": [{
    "prospect_id": "cfbd:4430000", "name": "...", "position": "EDGE", "school": "...",
    "board_rank": 3, "position_rank": 1,
    "worth_by_season": [6.0, 10.5, 13.0, 14.2, 14.0]   // expected on-field value, independent of slot
  }]
}
```

Rules the API relies on:
- Every `*_by_season` array has `len(seasons)` entries, aligned to `seasons`.
- A player's surplus in a season = `worth - cap_number / 1e6` (0 past his contract: he leaves or re-signs at worth).
- A drafted prospect's cost = `rookie_scale[overall].cap_by_season`, shifted so index 0 is `draft_year`.
- `future_picks.surplus_by_season` is aligned to `seasons` (0 before the pick's draft year) and already reflects the uncertainty of the slot; the API applies only `season_weights`, need does not apply to picks.
- `fallbacks` lists every piece running on a fallback after a failed gate; the UI shows each `label` where that value appears.

Amendment, Lane 318 (2026-12-09), who each team re-signs. Every field below is optional: an engine that ignores them reads the pack as before, and a pack without them still meets the schema.
- `players[].resign` is present when his deal ends after a season from `draft_year` through the horizon's next to last season. `probability` is the chance his club re-signs him by the next league year's free agency (`docs/research/2026-12-09-nfl-draft-resign-preregistration.md`; while the gate's `resign` fallback is listed it comes from past rates by position, age and play). `expected_apy` is the new deal's APY if he is re-signed, whole dollars at the projected cap of the league year after his deal ends. `seasons` are the horizon seasons the re-signing counts in, at most three after the deal ends.
- `pending_free_agents` lists players whose deal ended the season before the draft (`draft_year - 1`) and who hold no deal in the league year, each with `resign`. They are not under contract: not tradeable, on no cap, not on the 90.
- `teams[].cap[].expected_resigns` is the sum, over the club's players and pending free agents whose `resign.seasons` include that season, of `probability x expected_apy`. `space` stays `cap - committed_top51 - dead`; a reader that wants the honest room subtracts `expected_resigns` itself.
- `need` already counts each player's worth times his `probability` in his `resign.seasons`, and weights a position's starters and three backups by their slot's snap share (2021 to 2025 for the 2027 pack). Nothing in §2 changes: a player's surplus past his contract is still 0 in a trade frame.

Amendment, Lane 324 (2026-12-10), need moves during the draft. Both fields are optional: a pack without them keeps each club's `need` all draft, as before.
- `teams_median_by_position` = `{"QB": 23.33, ...}`, each position's median held worth across the clubs (points, the typical club the need rule reads against), and `need_depth_weights` = `{"QB": [1.0, 0.2031, 0.0456, 0.0046], ...}`, each position's depth slot weights by snap share (its starters, then three backups). Both at six decimals; `players[].resign.probability` and `pending_free_agents[].resign.probability` are now carried at six decimals too, so the engine's recomputation meets the pack's `need`.
- With both, the engine recomputes a club's need at a position after every pick and every trade from what it holds then, by the pack's rule: in each of the horizon's first three seasons (weights 0.5, 0.3, 0.2) its players there best first, each counting `worth_s` in a season his contract covers (not a void year), `probability x worth_s` in a season of his `resign.seasons`, 0 otherwise, weighted by `need_depth_weights`; need = `(median / own) ^ 0.5` bounded to [0.6, 1.6], specialists [0.7, 1.0], the ceiling when the club holds nobody. A drafted prospect counts at his `worth_by_season` (his rookie deal covers the first three seasons); a traded player counts with his new club. At the draft's start the recomputation equals the pack's `need` within 0.001.
- Every reader of need reads the live value: the computer's picks, trades and offers, the trade frames (§2), the session's and the team sheet's `needs` (§3). A pick's grade reads the need at the moment of the pick (§5).
- The computer's pick rule (design §8.1) also weighs a prospect by his **depth fit** to the power 2.25: what he adds to his club's held worth at the position over his worth at a starter's slot, by the same depth weights. A club that already holds a starter there (a quarterback taken in round 1) puts him on the bench, where the weights count him little. Gate: over 200 drafts of the 2027 dev pack a club that takes a first-round quarterback takes a second by round 3 in under 5% of drafts (2012 to 2026 history: 0 of 47), while the top of the board still holds (Lane 322's slide gate). The power is that gate's balance: 1 leaves 15% doubled quarterbacks, 3 lets 9.5% of drafts slide a top-32 player past pick 64.
- Offers to the member (Lane 322's offers amendment): a suitor's other picks are tried from all it holds, cheapest first, one then two, not only its cheapest eight, so a club can pay what moving up to the top of the draft costs. A member on the clock when the session is created hears offers then (the Chargers at No. 1 hear one in 198 of 200 seeds on the 2027 dev pack), and again when an accepted trade puts the member on the clock at a new pick. Offers go only to a member team on the clock.

Amendment, Lane 332 (2026-12-10), contract worth and the position premium. Every field is optional; a pack without them reads as before (model worth, premium 1, free-agency share 1). **It stands only if the Lane 332 branch merges.**
- `players[].trade_worth_by_season` and `pending_free_agents[].trade_worth_by_season` (points, one per horizon season): a veteran's contract-blended worth, `0.75 x (APY / cap[year signed]) x cap[s] x age[s] + 0.25 x worth_by_season[s]`, `age[s]` the projection's age curve at his level (docs/research/2026-12-10-nfl-draft-contract-worth-preregistration.md section 2). Absent for a rookie deal. Only the trade valuation reads it (club holdings, the neutral club, a player's value, re-sign value); need, the pick rule and the sheet keep `worth_by_season`.
- `position_premium` (`{"QB": p, ...}`): the multiplier on worth at each position inside the upgrade rule, measured on the 2016 to 2025 veteran trades that cost a first- or second-round pick. A player's on-field value is `p[pos]` times his upgrade over the club's starters; picks are untouched.
- `free_agency_share` (0 to 1, 0.1085, Lane 331's fit): a club sending a player saves his draft-year cap number at this share only, later seasons in full, in every frame including the neutral one.

Amendment, Lane 333 (2026-12-10), the QB premium at the founder's prices, sellers, fifth-year options. Optional again, and it stands only with Lane 332's (docs/research/2026-12-10-nfl-draft-qb-prices-preregistration.md).
- `players[].veteran_by_season` (one boolean per horizon season): whether the season reads as a veteran's. A first-round pick's original five-year term, the option season included, reads as a rookie deal: `trade_worth_by_season` is `worth_by_season` there and no premium applies. Absent with trade worth, every season is a veteran's.
- `position_premium` now multiplies each holding in its veteran seasons only, before the starters are summed (a rookie deal reads at 1); `p[QB]` is fit to the founder's prices. The values, `free_agency_share` and `seller_rule` come from the `draftsim/trade-terms` model artifact; a pack built without one carries none of them.
- `seller_rule` (`{"rebuild_discount": d, "rebuild_age": a}`): a rebuild club's frame reads a veteran it sends, aged at least `a` at the pack's first season, at `d` times his held worth in every season past the first. Absent, no discount.
- `seller_rule.going_rate_floor` (optional, 0 to 1; amendment A3, a founder ruling): such a club never holds the veteran below this share of his going rate. Absent, no floor. The going rate (§2, the engine's `going.go`) is a player's neutral value: the mean of his receiving value over the 5 clubs it is largest for, his own excluded, in the neutral season weights; picks keep their neutral value; it is the trade screen's points, the neutral balance and the neutral shortfall.

## 2. Trade rules the engine enforces (API)

- Trades are between two teams, any number of assets each side. Assets: picks this draft and the next two, players.
- The draft is before June 1: a traded player's remaining prorated bonus in every later season (void years included) accelerates onto the **sending** team's `league_year` cap as dead money; the receiving team takes each season's `cap_number - prorated_bonus`.
- Legal when each team's `league_year` cap after the trade (committed top 51 + new dead + rookie pool for the picks it will hold, per `rookie_scale`) is at or under the cap; a team already over may make a trade that lowers its total. Roster at most 90.
- Team frame value of an asset set = Σ_s season_weights[s] × (surplus_s × need[pos] for players and prospects; surplus_s for picks); dead money created counts as negative surplus in `league_year`.
- A current-draft pick in a team frame is valued at the prospect the team's pick rule would take at that slot (highest worth x need among prospects with board_rank >= the slot, ties by board rank), its surplus over the rookie scale at that slot across the horizon's first four seasons; picks sent and received alike. If the pack's fallbacks include trade:margin, the engine uses slot_value instead.
- Accept when frame gain > `gm.margin` (points). Decision deterministic for (session seed, team, canonical offer).

Amendment, Lane 319 (2026-12-09), re-sign rights. This replaces "a player's surplus past his contract is still 0 in a trade frame" (§1, Lane 318's last bullet).
- A player with `resign` carries his re-sign rights. A frame holding or receiving him adds, for each season in `resign.seasons`, `season_weights[s] x need[pos] x probability x max(0, worth_s - expected_apy / 1e6)`. A season where the new deal would cost more than he is worth adds nothing: the club holding his rights can let him go. The rights move with him in a trade; a player with `probability` 0 or no `resign` is valued as before.
- The neutral frame (trade preview, computer offers) and the grades (frame gain, neutral gain, roster value over three seasons) use the same rule.
- Cap legality does not change: `space` still governs. Expected re-signs are shown, never enforced.

Amendment, Lane 319 (2026-12-09), the computer's specialists. A computer team takes a K, P or LS only at or past his place: his board rank, or when the board ranks him later, the slot history drafts his position rank at (150 for the first of his position, 40 later for each one after). Once his place has come he is weighed at no less than the worth of the board's prospect ranked at the slot, times the team's need. The board is unchanged. Calibrated over the grades' 200 noisy drafts of the 2027 dev pack against 2012 to 2026 history (Lane 319 report).

Amendment, Lane 319 (2026-12-09), §3 fields, every new one optional so the previous web parses the answers:
- `Session.teams[].needs` lists all 14 positions, highest first (an absent multiplier is 1.0, medium); `room_after_resigns` = league-year `cap_space - expected_resigns`.
- `TeamSheet.cap[]` gains `expected_resigns` (the pack's, following players traded in the session) and `room_after_resigns = space - expected_resigns`. `roster[]` gains `contract_ends`, `resign_probability`, `resign_expected_apy` for a player with `resign`. The sheet gains `free_agents_to_be` (from `pending_free_agents`: `player_id, name, position, age, resign_probability, resign_expected_apy`, likeliest first) and `resign_fallback`, the `resign` fallback's label when the pack lists it.

Amendment, Lane 322 (2026-12-09), veterans in a team frame (after the persona panel's Crosby and Collins for a sixth). This replaces "surplus_s × need[pos] for players" in the frame value above; picks are unchanged.
- A player's value in a frame, holding or receiving, is Σ over his contract seasons of `season_weights[s] × (need[pos] × worth_s − cost_s / 1e6)`: need multiplies his on-field worth, never his cap cost. A receiving team's cost is `cap_number − prorated_bonus` (the bonus stays behind), a holding team's `cap_number`. Re-sign rights add on top as Lane 319 has them.
- A team holding a **starter** values him at no less than his **on-field loss** to it: Σ over his contract seasons of `season_weights[s] × max(1, need[pos]) × max(0, worth_s − backup_s)`, where his club's starters at a position are its best by league-year worth (ties by player id) up to the position's starter count (QB 1, RB 1, WR 3, TE 1, OT 2, IOL 3, EDGE 2, IDL 2, LB 2, CB 3, S 2, K 1, P 1, LS 1) and `backup_s` is the worth of the club's next player there (0 when it has none). The loss ignores his cap number (a club does not turn cap room into a starter at par) and reads need at least medium (the pack's need already counts him, so a club that starts him reads low there). Starters are read from the pack's rosters; a player traded in the session carries no floor with his new club.
- The neutral frame (need 1 everywhere) and the grades use the same rule.

Amendment, Lane 322 (2026-12-09), the computer's offers to the member (design §7.5). On a member's turn the suitors are the computer teams behind the pick within `10 + max(0, 32 − overall) / 3` picks (integer division), whose noiseless choice at the member's pick is ranked ahead of their own pick and sits at a position of high or medium need. Each calls with chance `rate(round) × trade_rate × (1 + up_bias)`, `rate` 0.40, 0.25, 0.20 for rounds one to three and 0.12 after, at most three offers a turn. A suitor offers its own pick plus the fewest of its other picks that give the member at least 0.5 points in the neutral frame while it loses no more than its margin by its own frame **plus the prospect's premium**: `need[pos] × his weighted rookie-deal worth − the weighted rookie scale at the pick − the frame's value of the pick`, at least 0. The first reason names the team, its need and the prospect ("Miami needs an edge rusher and wants No. 4 for Colin Simmons."), the second the member's neutral gain; the offer carries `need_position`.

Amendment, Lane 322 (2026-12-09), counters. A counter asks for the member's picks first; it adds a player only when no picks will do and the member's own offer already carried a player, and never a prospect drafted in the session.

Amendment, Lane 322 (2026-12-09), the computer's picks. A prospect the board ranks in its top 32 scores `1 + 0.08 × max(0, overall − board_rank)` times more at a slot past his rank, so the top of the board does not slide (gate: over 200 drafts of the 2027 dev pack, a top-10 player past pick 25 and a top-32 player past pick 64 each in under 5% of drafts).

## 3. The API (Go, `api/internal/nfldraft`, in `api/openapi.yaml`)

Sessions belong to the signed-in account; anonymous visitors may run a draft (a device-held session id) but only signed-in drafts are saved and listed. All bodies JSON. Asset reference: `{"kind": "pick", "season": 2027, "round": 1, "original_team": "TEN", "comp_seq": 0}` or `{"kind": "player", "player_id": "..."}`; a drafted prospect becomes `{"kind": "player", "player_id": "prospect:<prospect_id>"}`.

| Method and path | Body | Answer |
|---|---|---|
| `GET /nfl-draft/order` | | the current pack's order, `final`, `version`, `fallbacks` |
| `POST /nfl-draft/sessions` | `{"teams": ["TEN"] or "all", "rounds": 1..7, "speed": "instant"|"paced"}` | `Session` |
| `GET /nfl-draft/sessions` | | the account's saved sessions, newest first |
| `GET /nfl-draft/sessions/{id}` | | `Session` |
| `POST /nfl-draft/sessions/{id}/advance` | `{"until": "member" | "next"}` | `{"events": [Event], "session": Session}` |
| `POST /nfl-draft/sessions/{id}/pick` | `{"prospect_id": "..."}` | `{"events": [...], "session": ...}` (409 when not the member's turn or taken) |
| `POST /nfl-draft/sessions/{id}/trades/preview[?fill=true]` | `Offer` (may be empty on both sides) | `{"legal": bool, "problems": [Reason], "neutral_balance": number, "outlook"?: "likely_yes" \| "close" \| "unlikely", "values"?: [AssetValue], "suitors"?: [Suitor], "fill"?: Offer}` (a band, never the other team's numbers; Lane 325) |
| `POST /nfl-draft/sessions/{id}/trades` | `Offer` | `{"accepted": bool, "reasons": [Reason], "counter": Offer | null, "session": Session}` |
| `POST /nfl-draft/sessions/{id}/offers/{offer_id}` | `{"accept": bool}` | `{"session": Session}` |
| `GET /nfl-draft/sessions/{id}/grades` | | `Grades` (available once the last member pick is made) |
| `GET /nfl-draft/sessions/{id}/teams/{team}` | | `TeamSheet` for any team in the pack (404 otherwise), as the session has it now |

- `Offer` = `{"with_team": "CHI", "from_team": "TEN", "give": [Asset], "get": [Asset]}`. In answers a pick in this draft also carries `"overall"`; an offer's is ignored.
- `Reason` = `{"code": "over_cap" | "not_owned" | "value_short" | "roster_limit" | "pick_used" | "frame_gain", "text": "plain words, no em dashes", "team": "CHI", "amount": number | null}`.
- `Event` = `{"kind": "pick" | "trade" | "offer", "overall": int?, "team": str, "prospect_id": str?, "trade": Offer?, "offer_id": str?}`; `offer` events are computer offers to the member, pending until answered or the member's pick is made.
- `Session` = `{"id", "pack_version", "draft_year", "seasons": [int], "member_teams": [], "rounds", "order": [{"overall", "round", "pick_in_round", "original_team", "owner_team"}], "on_clock": {"overall", "team", "is_member": bool} | null, "picks": [{"overall", "team", "prospect_id", "name", "position", "via": "pick" | "trade"}], "pending_offers": [{"offer_id", "offer": Offer, "reasons": [Reason]}], "teams": [{"team", "cap_space": int, "needs": [{"position", "level": "high"|"medium"|"low"}], "picks": [Asset]}], "board": [{"prospect_id", "name", "position", "school", "board_rank"}], "done": bool}`. `board` lists the remaining prospects, 300 at most. `seasons` is the pack's horizon (the league year first), the seasons `cap_by_season` and the cap lines run over. `order` is the session's own pinned order through its last round, each pick's holder after the session's trades: clients number picks from it, never from `GET /nfl-draft/order`, which may be a newer pack.
- `TeamSheet` = `{"team", "cap": [{"season", "committed_top51", "dead", "space"}], "needs": [{"position", "level"}], "picks": [Asset with "overall" when known], "roster": [{"player_id", "name", "position", "age": number | null, "worth_now": number (points, league year), "cap_by_season": [int aligned to seasons], "prorated_bonus_remaining": int, "drafted_in_session": bool}]}`. It reflects the session's trades and picks so far: a player received carries his cap number less the bonus (the bonus stayed with the sender as league-year dead money), a drafted prospect his rookie scale (age null). The league year's `space` holds back the rookie pool for the picks still held, so it equals the session's `cap_space`. `roster` is best `worth_now` first. The trade sheet offers players from it, so a trade can carry several veterans a side.
- `Grades` = `{"teams": [{"team", "letter": "A+".."F", "percentile": 0..100, "picks": [{"overall", "prospect_id", "value_vs_slot": number, "need_fit": "high"|"medium"|"low", "letter"}], "trades": [{"offer": Offer, "frame_gain": number, "neutral_gain": number, "letter"}], "roster_value_change": number, "cap_change": int, "parts": {"picks": number, "trades": number, "cap": number}}]}`. Letters from the team's percentile among 200 computer drafts of that team from the same pack (computed lazily, cached per pack and team).

Amendment, Lane 325 (2026-12-09), the trade preview (coordinator ruling). Every new field is optional, so an older client parses the answer.
- `outlook` is the other club's answer to a legal, non-empty offer as a band from its own frame: `likely_yes` when it takes the offer, `close` when its shortfall (its margin less its gain, or the neutral overpay past the tolerance) is within `max(3, 0.15 × the larger side in the neutral frame)` points, `unlikely` otherwise. Answers are deterministic, so the band tells a member nothing sending would not. The club's own figures never appear.
- `values` = `[{"team", "asset": Asset, "points": number}]`, every pick and player either club holds in neutral points: as sent (dead money included) for `from_team`'s, as received for `with_team`'s, so an offer's get side less its give side is `neutral_balance` (to rounding).
- `suitors` = `[{"team", "pick", "prospect_id", "name", "position", "need": "high" | "medium"}]`, when `from_team` is on the clock: the computer clubs behind the pick that want a prospect there (§2's suitors for the computer's offers, before the draw), nearest pick first. Empty otherwise.
- With `?fill=true`, `fill` is the offer plus the counter's smallest addition from `from_team`'s side that the club takes (the offer itself when it already does); absent when none within reach does.
- An empty offer previews legal with no outlook, so a sheet can read the values and suitors before anything is ticked. Sending one is still refused.

## 4. Shared fixtures

`shared/fixtures/nfl-draft/pack-small.json` (8 teams, 2 rounds, 60 prospects, real 2026 team codes and made-up player and prospect names per store-names rules) and recorded API answers for each route under `shared/fixtures/nfl-draft/api/`. Lane 313 writes them; web and app lanes test against them.

## 5. Grades (amendment, Lane 322, 2026-12-09)

This replaces "Letters from the team's percentile" in §3's `Grades` and the per-pick "value vs the slot's expected value" of design §8.2. A grade reads the way a fan reads a draft.
- **A pick's score** is `clamp((overall − board_rank) / (4 + 0.04 × overall), −4, 3) + bonus(need)`, the bonus 0.5 for a high need, 0.25 medium, 0 low at the prospect's position for the drafting team. It rises with the slide past his consensus rank and with the need, so the letter does too. Letters by score floor: A+ 2, A 1.5, A− 1, B+ 0.5, B 0, B− −0.5, C+ −1, C −1.5, C− −2, D+ −2.5, D −3, D− −3.5, F below. So the board's best player left at a slot grades B or better, the consensus first player at pick 1 B or better, a reach of 40 spots or more at a low need D or worse anywhere in seven rounds.
- **A pick's points** (`value_vs_slot`) are its score times the slot's unit: what the neutral slot curve (`slot_value` weighted by the neutral frame, made never-rising) loses over `round(4 + 0.04 × overall)` spots from the slot, at least 0.25. `parts.picks` is their sum.
- **A trade** grades by its gain in the team's own frame (the existing point bands); a gain is never under B−.
- **The team's score** is `(parts.picks + parts.trades + parts.cap) / max(1, Σ units of its picks)`, lettered on the pick bands, so parts all at or over zero never grade under B and the letter never falls as a part rises. `percentile` ("better than N of 200 drafts") places the same score among the 200 computer drafts of that team from the same pack.
- New fields, all optional so the previous web parses: `NFLDraftPickGrade.board_rank` (integer, nullable) and `reason` ("Ranked 6th, taken 11th, fills a high need at linebacker"); `NFLDraftTradeGrade.reason` ("You gave up No. 4 and got No. 7 and No. 39, worth 22 more points to your team"); `NFLDraftTeamGrade.space_after`, the club's signed league-year space after the draft, rookies and trades included, beside `cap_change`; `NFLDraftPendingOffer.need_position`.
- Every cap figure the API answers is signed: a club over the cap shows its negative space. A drafted rookie's league-year number counts against his club's space from the draft's start, as the rookie pool held back for the pick (§3 `TeamSheet`), so the pick moves it from the pool to committed and the space stays; the next seasons' space falls by his numbers.
