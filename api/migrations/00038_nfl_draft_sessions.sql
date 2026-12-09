-- +goose Up
-- Lane 313: NFL mock draft sessions (docs/superpowers/specs/2026-12-09-nfl-mock-draft-contracts.md §3).
-- A signed-in draft belongs to its account and is listed; a signed-out one has no account, and its id,
-- held by the device, is the only key to it. The draft's state is kept whole (state), pinned to the pack
-- it started on (pack_version); version is the optimistic lock every write checks.
create table app.nfl_draft_sessions (
  id           uuid primary key,
  account_id   uuid references app.accounts (id) on delete cascade,
  pack_version text not null,
  state        jsonb not null,
  version      integer not null default 1 check (version >= 1),
  done         boolean not null default false,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now()
);
create index nfl_draft_sessions_account_idx on app.nfl_draft_sessions (account_id, created_at desc)
  where account_id is not null;
create trigger nfl_draft_sessions_touch before update on app.nfl_draft_sessions
  for each row execute function app.touch_updated_at();

-- +goose Down
drop table app.nfl_draft_sessions;
