# NFL mock draft: roadmap

**Spec:** `docs/superpowers/specs/2026-12-09-nfl-mock-draft-design.md`. Target: the April 2027 draft.

The spec covers six subsystems. Each gets its own plan, written when the one before it has landed, because each consumes the tables and interfaces the previous one produced. Phases 1 and 4 can overlap once phase 1's tables exist (the engine can be built against fixture draft packs).

| Phase | Plan | Produces | Needs |
|---|---|---|---|
| 1. Data foundation | `2026-12-09-nfl-mock-draft-phase1-data.md` | contracts and per-year cap ledger, league cap history, rookie scale, draft outcomes, combine, trades, pick ownership, the draft order function, prospects and board ranks | nothing |
| 2. Value models | written after phase 1; opens with a preregistration doc (spec §9) committed before any fit | on-field value per player and season at every position, value-to-dollars per position, prospect and pick value curves, needs, windows, general-manager profiles | phase 1 |
| 3. Draft pack | after phase 2 | the nightly `draftsim` job writing one versioned pack to `model_artifacts` and R2 | phase 2 |
| 4. Engine (Go) | can start after phase 1 against fixture packs | `api/internal/nfldraft`: sessions, legality, team frames, decisions, counters, computer picks and offers, grades; routes frozen before phase 5 | phase 1 schema, phase 3 pack format |
| 5. Web room | after phase 4's routes freeze; mock first, persona gate | setup, room, trade screen, results | phase 4 |
| 6. Apps | after phase 5 | the same screens in SwiftUI and Compose over the same routes | phase 4 |

Dates that bind: the paused jobs restart by early January 2027 so the order tracks the last weeks of the regular season; phase 2's gates run by mid-February; compensatory picks land in March and must flow through phase 1's ownership table; the draft is late April 2027.

Founder-side items: a College Football Data API key (free account, the founder creates it), and the counsel questions in spec §12.
