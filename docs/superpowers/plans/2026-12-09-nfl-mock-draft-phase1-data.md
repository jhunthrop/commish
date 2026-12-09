# NFL mock draft, phase 1: data foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ingest every table the mock draft's models and engine read (contracts with per-year cap lines, league cap history, the rookie scale, draft outcomes, combine, trades, pick ownership, prospects and consensus board ranks) and compute the draft order from the standings.

**Architecture:** New research package `research/draftsim/` beside the existing nflverse adapter, which gains four ingests (`contracts`, `draft_outcomes`, `combine`, `trades`) on its client. Derived tables (cap history, rookie scale, ownership) are computed from ingested rows, never typed in. The draft order is a pure function over the stored games. One CLI, `python -m research.draftsim --task <name>`.

**Tech Stack:** Python 3.13, SQLAlchemy Core, alembic, pyarrow (already pinned), pytest, the existing `NflverseClient` and fixture fetcher.

**Spec:** `docs/superpowers/specs/2026-12-09-nfl-mock-draft-design.md` (§5 data, §3 constraints, §2 G1). Roadmap: `docs/superpowers/plans/2026-12-09-nfl-mock-draft-roadmap.md`.

## Global Constraints

- Every source is automated and ingested into tables; nothing is pulled by hand and nothing is read from a file at runtime. A source that cannot be automated or whose terms bar use is skipped, not worked around.
- Research owns schema `research`, migrated with alembic. The coordinator migrates dev and prod; lanes never write production.
- Every ingested row carries `as_of` (when it became knowable) and `recorded_at`, as the existing nflverse tables do. Current-state tables say so in their schema comment.
- Fixtures are real rows cut from the live assets into `research/tests/testdata/nflverse/` (or `testdata/draftsim/`), served by `FixtureFetcher`; no network in tests.
- Time-dependent functions take `now`; tests pass a fixed instant.
- Team codes go through `pipeline/nflverse/team_map.py` / `team_codes.py` (franchise moves: OAK→LV, SD→LAC, STL→LA).
- Commit trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Stage by path; never `git add` under `.superpowers/`.

## Review Focus

1. A contract with void years or an option year: the per-year lines must keep the void years' prorated bonus (it becomes dead money later). Test in Task 3.
2. A pick traded twice (A to B, then B to C) and a pick traded back to its original team: ownership follows the chain in date order. Test in Task 7.
3. Mid-season order with teams on a bye or with a tie game (0.5 win): win percentage counts ties as half. Test in Task 8.
4. A player in the contracts file with no gsis id (undrafted, practice squad): kept with a null `player_id`, never dropped silently, counted in the ingest's log line. Test in Task 3.
5. A franchise that moved (draft history before 2017 under SD, before 2016 under STL, before 2020 under OAK): outcomes and trades map to today's code. Test in Tasks 4 and 6.

---

### Task 1: Source recon and fixtures

**Files:**
- Create: `research/draftsim/SOURCES.md`, `research/tests/testdata/nflverse/contracts_sample.parquet`, `draft_picks_outcomes_sample.csv`, `combine_sample.csv`, `trades_sample.csv`

- [ ] **Step 1:** Fetch the live headers of nflverse releases `contracts` (`historical_contracts.parquet`; confirm the nested per-year column, expected name `cols`, with year, team, base_salary, prorated_bonus, roster_bonus, guaranteed_salary, cap_number, cap_percent, cash_paid), `draft_picks` (`draft_picks.csv`: w_av, car_av, dr_av, games, seasons_started, probowls, allpro, college, pfr_player_id, cfb_player_id), `combine` (`combine.csv`), and the trades file nflreadr's `load_trades` reads. Record each asset's URL, columns, row count and the date read in `SOURCES.md`.
- [ ] **Step 2:** Cut fixtures: ~40 contract rows covering a rookie deal, a veteran with void years, a cut player with dead money, a player with no gsis id; ~30 draft rows spanning 2005 to 2025 including SD/STL/OAK picks; ~30 combine rows; ~40 trade rows including a pick traded twice and a future pick.
- [ ] **Step 3:** In `SOURCES.md`, a section "Prospects and boards": the College Football Data API (key from the founder; free tier limits), and two candidate public consensus boards with their terms on automated access, read and quoted with date. Mark each `usable` or `skip`. If none is usable, say so; Task 9's board adapter then waits and the coordinator escalates.
- [ ] **Step 4:** If the per-year contract column is absent, stop and report NEEDS_CONTEXT with what the file has; Task 3's design depends on it.
- [ ] **Step 5:** Commit (`docs(draftsim): source recon and fixtures`).

### Task 2: Schema

**Files:**
- Create: `research/db/schema/draftsim.py`, `research/alembic/versions/00NN_draftsim_tables.py` (next free number after main's head; `down_revision` = main's head at merge time)
- Modify: `research/db/schema/__init__.py` (export the tables)
- Test: `research/tests/test_draftsim_schema.py`

**Interfaces — Produces (table names, primary keys):**
- `nfl_contracts` (`contract_id` text PK = `otc_id` + `:` + `year_signed` + `:` + `team`): player_id (nullable FK-free text, gsis), otc_id, player_name, position, team, year_signed, years, value, apy, guaranteed, is_active, draft_year, draft_overall, as_of.
- `nfl_contract_years` (`contract_id`, `season` PK): team, base_salary, prorated_bonus, roster_bonus, guaranteed_salary, cap_number, cap_percent, cash_paid, is_void_year bool. All money as `numeric(12,2)` in dollars.
- `nfl_cap_league` (`season` PK): cap dollars, derived bool, source text.
- `nfl_rookie_scale` (`draft_year`, `overall` PK): four-year total, year-one cap number, fitted bool.
- `nfl_draft_outcomes` (`season`, `pick` PK, current state): round, team, player_name, position, college, pfr_player_id, cfb_player_id, player_id nullable, w_av, car_av, dr_av, games, seasons_started, probowls, allpro, read_at.
- `nfl_combine` (`season`, `pfr_id` or `cfb_id` surrogate PK `combine_id` text): player_name, position, school, ht_in, wt, forty, bench, vertical, broad_jump, cone, shuttle, as_of.
- `nfl_trades` (`trade_id`, `gave`, `received`, `asset_key` PK): season, trade_date, asset_kind ('player'|'pick'), pfr_id, player_name, pick_season, pick_round, pick_number, as_of.
- `nfl_pick_rulings` (`season`, `round`, `team`, `kind` PK; kind 'forfeited'|'compensatory'): pick_number nullable, source_url, recorded_at. Seeded by migration only with cited public rulings.
- `nfl_pick_ownership` (`pick_season`, `round`, `original_team` PK, plus `comp_seq` for compensatory, default 0): owner_team, pick_number nullable, via_trade_ids text[], computed_at.
- `prospects` (`prospect_id` PK = source + `:` + source id): name, position, school, class_year, cfb_player_id, draft_year, as_of.
- `prospect_board_ranks` (`source`, `prospect_id`, `read_on` date PK): rank int, position_rank int nullable.

- [ ] **Step 1:** Test `test_draftsim_tables_round_trip`: upgrade a scratch 5433 database to head, insert one row per table, read it back, downgrade one revision and assert the tables are gone.
- [ ] **Step 2:** Run it: FAIL (tables missing).
- [ ] **Step 3:** Define the tables with the repo's `recorded_at()` helper and the migration.
- [ ] **Step 4:** Run the test and the parity schema gate (`research/parity`, per README): PASS.
- [ ] **Step 5:** Commit.

### Task 3: Contracts and per-year cap lines

**Files:** Create `research/pipeline/nflverse/contracts.py`; Modify `config.py` (`Releases.CONTRACTS`, `Files.CONTRACTS`), `client.py` (`get_parquet(release, file) -> pyarrow.Table`, same byte cap and error kinds as `get_csv`); Test `research/tests/test_nflverse_contracts.py`.

**Interfaces — Produces:** `map_contracts(table: pyarrow.Table, read_at: datetime) -> ContractBatch` (frozen dataclass: `contracts: list[ContractRow]`, `years: list[ContractYearRow]`, `missing_player_id: int`); `ingest_contracts(conn: Connection, client: NflverseClient, now: datetime) -> ContractBatch`.

- [ ] **Step 1:** Tests:
  - `test_void_years_kept`: the void-year fixture contract yields lines for every void season with `is_void_year=True` and its `prorated_bonus` > 0.
  - `test_missing_gsis_kept_and_counted`: the no-gsis fixture row is in `contracts` with `player_id is None`, and `missing_player_id == 1`.
  - `test_cap_lines_sum`: for the rookie fixture, `sum(cap_number)` over its years equals the contract `value` within $1.
  - `test_rerun_idempotent`: ingesting twice leaves row counts unchanged; a changed cap number on re-read updates that row (current state).
  - `test_moved_franchise_codes`: a row under `OAK` stores `LV`.
- [ ] **Step 2:** Run: FAIL.
- [ ] **Step 3:** Implement. Current-state tables: upsert by key, `as_of = read_at`. Void years: the source's marker if present, else seasons after `year_signed + years - 1` with a cap number and zero base salary.
- [ ] **Step 4:** Run: PASS.
- [ ] **Step 5:** Commit.

### Task 4: Draft outcomes and combine

**Files:** Create `research/pipeline/nflverse/draft_outcomes.py`, `combine.py`; Test `research/tests/test_nflverse_draft_outcomes.py`, `test_nflverse_combine.py`.

**Interfaces — Produces:** `ingest_draft_outcomes(conn, client, now) -> int`, `ingest_combine(conn, client, now) -> int` (rows written).

- [ ] **Step 1:** Tests: `test_outcomes_keep_picks_without_gsis` (a 1990s pick with no gsis is kept, `player_id is None`); `test_outcomes_franchise_map` (a 2010 SD pick stores `LAC`); `test_outcomes_update_av` (a re-read with a higher `car_av` updates the row and `read_at`); `test_combine_blank_drills_null` (an empty forty is NULL, not 0); `test_combine_height_inches` ("6-2" stores 74).
- [ ] **Step 2:** Run: FAIL. **Step 3:** Implement with the repo's `js_*` parsing helpers. **Step 4:** PASS. **Step 5:** Commit.

### Task 5: League cap history and the rookie scale (derived)

**Files:** Create `research/draftsim/cap_league.py`, `rookie_scale.py`; Test `research/tests/test_draftsim_cap.py`.

**Interfaces — Produces:** `derive_league_cap(conn) -> dict[int, Decimal]` writes `nfl_cap_league` as the median of `cap_number / cap_percent` over that season's lines with `cap_percent >= 0.5` (filters rounding noise); `fit_rookie_scale(conn, draft_year: int) -> list[RookieSlot]` writes `nfl_rookie_scale` from first contracts where `year_signed == draft_year` and `draft_overall` set, filling slots without a signed contract by monotone interpolation between neighbours (`fitted=True`).

- [ ] **Step 1:** Tests: `test_league_cap_from_lines` (fixture lines at 10% and 5% of a 255.4M cap derive 255.4M within $50k); `test_rookie_scale_monotone` (year-one cap number never rises with `overall` after fitting); `test_rookie_scale_gap_filled` (a missing slot 17 lies between 16 and 18, `fitted=True`).
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. **Step 5:** Commit.

### Task 6: Trades

**Files:** Create `research/pipeline/nflverse/trades.py`; Test `research/tests/test_nflverse_trades.py`.

**Interfaces — Produces:** `ingest_trades(conn, client, now) -> int`. `asset_key` = `player:<pfr_id>` or `pick:<pick_season>:<pick_round>:<pick_number or original team>`.

- [ ] **Step 1:** Tests: `test_trade_both_sides` (a two-for-one trade writes three rows under one `trade_id`); `test_future_pick_without_number` (a future pick stores `pick_number` NULL and keys on season, round and original team); `test_trades_franchise_map` (STL 2014 stores LA). **Steps 2 to 5** as above.

### Task 7: Pick ownership

**Files:** Create `research/draftsim/pick_ownership.py`; Test `research/tests/test_draftsim_pick_ownership.py`.

**Interfaces — Consumes:** `nfl_trades`, `nfl_pick_rulings`, the 32 current team codes. **Produces:** `compute_ownership(conn, pick_season: int, now: datetime) -> list[PickOwnership]` (fields: pick_season, round, original_team, comp_seq, owner_team, pick_number, via_trade_ids) and writes `nfl_pick_ownership` for `pick_season` in {current draft, +1, +2}.

Rule: start with every team owning its own rounds 1 to 7; remove forfeited picks; add compensatory picks from rulings; then apply pick trades with `trade_date <= now` in date order, moving the pick from `gave` to `received`.

- [ ] **Step 1:** Tests: `test_pick_traded_twice` (A→B then B→C: owner C, `via_trade_ids` has both in order); `test_pick_traded_back` (A→B→A: owner A); `test_forfeited_pick_absent`; `test_comp_pick_added_and_tradeable` (a comp pick then traded moves owner); `test_trade_after_now_ignored`.
- [ ] **Steps 2 to 5** as above.

### Task 8: The draft order

**Files:** Create `research/draftsim/standings.py`, `draft_order.py`; Test `research/tests/test_draftsim_draft_order.py`.

**Interfaces — Consumes:** `nflverse_games` (stored results and schedule), `nfl_pick_ownership`. **Produces:** `team_records(conn, season: int, now: datetime) -> dict[str, TeamRecord]` (wins, losses, ties, division and conference records, opponents list, h2h results); `draft_order(conn, draft_year: int, now: datetime) -> DraftOrder` with `picks: list[OrderedPick]` (overall, round, pick_in_round, original_team, owner_team, tie_broken_by: str | None) and `final: bool`.

Order of round one (rounds two to seven repeat it, playoff teams included, as the NFL does; compensatory picks follow round three onward by their ruling number):
1. Non-playoff teams, worst win percentage first (ties count half), then playoff teams by elimination: wild card 19 to 24, divisional 25 to 28, conference 29 to 30, Super Bowl loser 31, winner 32. Before the playoffs are set (`now` earlier than the last regular-season game), every team is ordered as non-playoff on its current record and `final=False`.
2. Ties within a group: lower strength of schedule (opponents' combined win percentage over all their games to date) picks first; then, same division: head-to-head, division record, common games, conference record; same conference: head-to-head, conference record, common games (at least four); else: common games (at least four), strength of victory; then alphabetical by team code, with `tie_broken_by="coin"` so the UI can say so.

- [ ] **Step 1:** Tests on a synthetic 32-team schedule in fixtures: `test_ties_count_half`; `test_sos_breaks_tie`; `test_division_tiebreak_h2h`; `test_coin_flip_flagged`; `test_playoff_teams_by_exit_round`; `test_midseason_not_final`; `test_owner_from_ownership` (a traded first lists its new owner with the original team).
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. Then a check against history: `test_order_matches_2025_draft` reproduces the real 2025 round-one order from stored 2024 games (fixture of the 32 picks).
- [ ] **Step 5:** Commit.

### Task 9: Prospects and consensus board ranks

**Files:** Create `research/draftsim/prospects.py`, `research/draftsim/boards/__init__.py` (the adapter protocol), one adapter per source marked `usable` in Task 1; Test `research/tests/test_draftsim_prospects.py`.

**Interfaces — Produces:** `class BoardSource(Protocol): name: str; def read(self, now: datetime) -> list[BoardEntry]` (BoardEntry: name, position, school, rank, position_rank | None); `ingest_board(conn, source: BoardSource, now) -> int`; `match_prospect(conn, entry, draft_year) -> str` (prospect_id; matches CFBD player by normalised name, school and position, else creates a `board:` prospect and logs it unmatched); `ingest_cfbd_prospects(conn, api_key: str, draft_year: int, now) -> int`.

- [ ] **Step 1:** Tests with recorded responses: `test_board_rank_per_day` (two reads on two days keep both); `test_same_day_reread_replaces`; `test_name_match_suffixes` ("Jr.", "III", punctuation); `test_unmatched_created_and_counted`; `test_cfbd_key_missing_fails_fast` (clear error naming `CFBD_API_KEY`).
- [ ] **Steps 2 to 5** as above. If Task 1 found no usable board, ship the protocol and CFBD only and report it.

### Task 10: The CLI and the job's one pass

**Files:** Create `research/draftsim/__main__.py`; Modify `research/JOBS.md`, `research/README.md` (tables table and module table); Test `research/tests/test_draftsim_cli.py`.

**Interfaces — Produces:** `python -m research.draftsim --task {contracts,draft-outcomes,combine,trades,cap,rookie-scale,ownership,order,prospects,boards,all}`; `all` runs them in that order and prints one line per task with rows written and the order's `final` flag.

- [ ] **Step 1:** Test `test_all_runs_in_order` with a fake runner recording task names; `test_unknown_task_exits_2`.
- [ ] **Steps 2 to 4** as above, then a dev run of `--task all` against the local dev database (`localhost:5432/commish`), pasting the output lines into the lane report.
- [ ] **Step 5:** Commit. No scheduler job is added in this phase (infra is hibernating); phase 3 schedules the pack.
