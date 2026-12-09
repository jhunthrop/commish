# Mock draft data sources (read 2026-12-09)

Every source below is read by an automated ingest into the `research` schema. Nothing is pulled by hand and
nothing is read from a file at runtime. Fixtures under `research/tests/testdata/nflverse/` and
`research/tests/testdata/draftsim/` are real rows cut from these assets on 2026-12-09 (the filter is in each
section).

## nflverse contracts (OverTheCap-sourced)

- URL: `https://github.com/nflverse/nflverse-data/releases/download/contracts/historical_contracts.parquet`
  (11.4 MB, asset updated 2026-12-09 07:14Z, `nflverse_timestamp` 2026-12-09 02:14:29 EST).
- 54,178 rows, one per contract, 12,887 players (`otc_id`).
- Columns: `player, position, team, is_active, year_signed, years, value, apy, guaranteed, apy_cap_pct,
  inflated_value, inflated_apy, inflated_guaranteed, player_page, otc_id, gsis_id, height, weight, college,
  draft_year, draft_round, draft_overall, draft_team, date_of_birth, season_history, contract_history`.
- Money is in millions of dollars (doubles). The ingest stores whole dollars to the cent.
- The per-year column is **`season_history`**, not `cols` as the plan expected:
  `list<struct<year, team, base_salary, prorated_bonus, option_bonus, roster_bonus, guaranteed_salary,
  cap_number, cap_percent, cash_paid, workout_bonus, per_game_roster_bonus, other_bonus>>`.
  It is the **player's** whole history, identical on every one of his contract rows (checked: 8,165 of 8,165
  players with several rows), with a trailing `Total` line. The ingest assigns each season line to the
  contract in force that season (the latest signed at or before it, the same team first, the longest first).
- `contract_history` carries each contract's `contract_type` (Drafted, UDFA, Extension, Franchise, ...) and
  `status` (Active, Expired, Extended, Traded, Terminated, June 1 Terminated, ...). The ingest keeps both.
- `team` is a nickname (`Bengals`), or two codes for a contract that changed hands (`SEA/DEN`, the holder
  last). Season lines carry historical nicknames (`Redskins`, `Washington`, `Oilers`).
- `(otc_id, year_signed, team)` is not unique: 8,125 groups repeat (a franchise tag and an extension signed
  the same year, tenders). 754 groups are exact duplicate rows and collapse. The contract id carries an
  ordinal within the group, longest and largest first.
- 3,555 rows have no `gsis_id` (undrafted, practice squad, older players). Kept with a null `player_id`.
- Void years are not marked. A season line with a cap charge, prorated bonus and no cash paid is a void year
  (Dak Prescott 2029 and 2030 on the 2024 extension).
- Dead money after a release is **not** in the file: a cut player's history moves to his next team
  (Russell Wilson's 2024 line is the Steelers', the Broncos' dead charge is absent). Phase 2 derives dead money
  from the released contract's remaining prorated bonus.
- Placeholder lines past a contract with no cap charge and no cash (Prescott 2031 and 2032, base 60M, cap 0)
  are skipped and counted.
- Fixture `contracts_sample.parquet`: every row of Joe Burrow (rookie deal and extension), Dak Prescott (void
  years), Russell Wilson (cut, traded `SEA/DEN`), Lamar Jackson (franchise tag and extension in one year),
  Micah Bernard (no gsis id), Cam Ward, Travis Hunter and Abdul Carter (2025 rookie deals), Derek Carr (Raiders
  in the Oakland years) and Ryan Kerrigan (`Redskins` lines). 45 rows.

## nflverse draft picks

- URL: `https://github.com/nflverse/nflverse-data/releases/download/draft_picks/draft_picks.csv`
  (1.7 MB, updated 2026-12-03). 12,927 rows, drafts 1980 to 2026.
- Columns: `season, round, pick, team, gsis_id, pfr_player_id, cfb_player_id, pfr_player_name, hof, position,
  category, side, college, age, to, allpro, probowls, seasons_started, w_av, car_av, dr_av, games,
  pass_completions, pass_attempts, pass_yards, pass_tds, pass_ints, rush_atts, rush_yards, rush_tds, receptions,
  rec_yards, rec_tds, def_solo_tackles, def_ints, def_sacks`.
- `team` is Pro Football Reference's spelling (`GNB`, `KAN`, `NWE`, `NOR`, `SFO`, `TAM`, `SDG`, `RAI`, `RAM`,
  `PHO`, `OAK`, `STL`, `LAR`, `LVR`). The ingest folds each to today's nflverse code.
- 1,830 picks have no `gsis_id`. Kept with a null `player_id`.
- Fixture `draft_picks_outcomes_sample.csv`: 32 picks from 1990 to 2026, including SD, STL, OAK and RAI picks
  and two 1990 picks without a gsis id.

## nflverse combine

- URL: `https://github.com/nflverse/nflverse-data/releases/download/combine/combine.csv`
  (0.9 MB, updated 2026-03-12). 8,968 rows, combines 2000 to 2026.
- Columns: `season, draft_year, draft_team, draft_round, draft_ovr, pfr_id, cfb_id, player_name, pos, school,
  ht, wt, forty, bench, vertical, broad_jump, cone, shuttle`.
- `draft_team` is a full name (`St. Louis Rams`, `Washington Football Team`); blank when undrafted. `ht` is
  feet-inches (`6-2`). Blank drills are blank, never zero.
- 595 rows carry neither a pfr nor a cfb id; their id is the season, name and school.
- Fixture `combine_sample.csv`: the first 5 rows of 2000, 2010, 2020 and 2026 and 10 of 2025 (30 rows).

## nflverse trades

- URL: `https://github.com/nflverse/nflverse-data/releases/download/trades/trades.csv` (287 KB, asset
  updated 2026-05-19). 4,975 rows, trades 2002-03-04 to **2026-04-17**. The same file is in
  `nflverse/nfldata` `data/trades.csv` (last commit 2026-04-19); nflreadr's `load_trades` reads the release.
- Columns: `trade_id, season, trade_date, gave, received, pick_season, pick_round, pick_number, conditional,
  pfr_id, pfr_name`. Codes are nflverse's (`OAK`, `SD`, `STL` in their years).
- **Stale:** no trade after 2026-04-17, so the 2026 draft's trades and the 2026 season's (the deadline) are
  absent. Ownership of 2027 and 2028 picks computed from it misses them. Recorded as a concern for the
  coordinator; spec section 5 names a public pick-ownership source as the check.
- A future pick has no `pick_number` and no original team. The ownership pass takes the giving team's own
  pick of that round when it still holds it, else the earliest acquired one it holds.
- Fixture `trades_sample.csv`: trades 701, 703 and 706 (2002, STL and conditional future picks), 1623 and
  1792 (the 2024 seventh, 239th, traded LA to DEN, then DEN to NO), 1901, 1918, 1953 and 1955 (2027 picks
  without numbers). 28 rows.

## Prospects and boards

### College Football Data API (usable)

- `https://api.collegefootballdata.com/draft/picks?year=<y>`, bearer key `CFBD_API_KEY` (the founder's free
  account). The free tier's call limit header read 73,965 calls remaining on 2026-12-09; the ingest makes one
  call per draft year.
- Each pick carries `collegeAthleteId, nflAthleteId, collegeId, collegeTeam, collegeConference, nflTeamId,
  nflTeam, year, overall, round, pick, name, position, height, weight, preDraftRanking,
  preDraftPositionRanking, preDraftGrade, hometownInfo`. `nflTeam` is a city (`New York` for both clubs), so
  the ingest keys the club on `nflTeamId`.
- Pre-draft ranks are present back to at least 2005 (2005: 216 of 255 picks ranked; 2025: 255 of 257).
  These become `prospect_board_ranks` rows with source `cfbd_predraft`, read on the eve of each draft. They
  cover drafted players only.
- **The coming class is not listed:** `year=2027` returns `[]` on 2026-12-09. CFBD has no pre-draft board
  endpoint, so it is not a current board source.
- Fixture `testdata/draftsim/cfbd_draft_picks_2025.json`: 15 picks of the 2025 draft, `hometownInfo` dropped.

### NFL Mock Draft Database consensus big board (skip)

- `https://www.nflmockdraftdatabase.com/big-boards/2027/consensus-big-board-2027`. On 2026-12-09 the board
  page and the terms page answer HTTP 403 to an automated client. Its robots.txt disallows `/api/v1/` and
  lists `/api-checkout` (data access is sold) and blocks named AI and scraper agents. Fetching through the
  403 would be working around the site, so: **skip**. A paid API licence is a spend decision for the
  founder.

### PFF big board (skip)

- `https://www.pff.com/draft/big-board?season=2027`. PFF's Terms of Use (updated 2026-03-24) limit its data to
  "personal, non-commercial use" and bar "spiders, robots, scrapers, crawlers" from extracting it. Also a
  non-goal in the spec (section 2). **skip**.

No usable public consensus board for the coming class on 2026-12-09. Task 9 ships the `BoardSource` protocol
and the CFBD ingest; the current board waits on a source and the coordinator escalates.
