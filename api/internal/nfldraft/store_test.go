package nfldraft_test

import (
	"context"
	"errors"
	"reflect"
	"testing"
	"time"

	"github.com/google/uuid"

	"github.com/jhunthrop/commish/api/internal/db/dbtest"
	"github.com/jhunthrop/commish/api/internal/nfldraft"
)

// storeFixture is a repository under test and a way to make an account it
// can own sessions for.
type storeFixture struct {
	repo    nfldraft.Repository
	account func(t *testing.T, name string) uuid.UUID
}

func memFixture() storeFixture {
	return storeFixture{repo: nfldraft.NewMemStore(), account: func(*testing.T, string) uuid.UUID { return uuid.New() }}
}

func pgFixture(t *testing.T) storeFixture {
	pool := dbtest.Pool(t)
	return storeFixture{repo: &nfldraft.PGStore{Pool: pool}, account: func(t *testing.T, name string) uuid.UUID {
		t.Helper()
		var id uuid.UUID
		if err := pool.QueryRow(context.Background(),
			`insert into app.accounts (workos_user_id, email) values ($1, $1 || '@example.com') returning id`, name).Scan(&id); err != nil {
			t.Fatal(err)
		}
		return id
	}}
}

func storedSession(id uuid.UUID, account *uuid.UUID, created time.Time) nfldraft.Session {
	return nfldraft.Session{
		ID: id, AccountID: account, PackVersion: "2027-20261209T1800Z", Version: 1, CreatedAt: created,
		State: nfldraft.State{Seed: 13, Members: []string{"TEN"}, Rounds: 2, Speed: "paced",
			PickOwner: map[string]string{"2027-1-TEN-0": "TEN"}, PlayerTeam: map[string]string{},
			Committed: map[string][]int64{"TEN": {1, 2, 3, 4, 5}}, Dead: map[string]int64{"CLE": 9},
			Drafted: []nfldraft.Drafted{}, Trades: []nfldraft.TradeRecord{}, Pending: []nfldraft.PendingOffer{}},
	}
}

// TestRepositories runs the repository contract against the memory store
// and, with TEST_DATABASE_URL set, Postgres.
func TestRepositories(t *testing.T) {
	t.Run("memory", func(t *testing.T) { repositoryContract(t, memFixture()) })
	t.Run("postgres", func(t *testing.T) { repositoryContract(t, pgFixture(t)) })
}

func repositoryContract(t *testing.T, f storeFixture) {
	ctx := context.Background()
	owner, other := f.account(t, "lane313-owner"), f.account(t, "lane313-other")
	base := time.Date(2026, 12, 9, 18, 0, 0, 0, time.UTC)
	older := storedSession(uuid.New(), &owner, base)
	newer := storedSession(uuid.New(), &owner, base.Add(time.Minute))
	anonymous := storedSession(uuid.New(), nil, base)
	theirs := storedSession(uuid.New(), &other, base)
	for _, s := range []nfldraft.Session{older, newer, anonymous, theirs} {
		if err := f.repo.Create(ctx, s); err != nil {
			t.Fatal(err)
		}
	}
	got, err := f.repo.Get(ctx, older.ID)
	if err != nil || !reflect.DeepEqual(got.State, older.State) || !got.CreatedAt.Equal(base) || got.Version != 1 || *got.AccountID != owner {
		t.Fatalf("read back %+v, %v", got, err)
	}
	if _, err := f.repo.Get(ctx, uuid.New()); !errors.Is(err, nfldraft.ErrNotFound) {
		t.Fatalf("a missing session answered %v", err)
	}
	moved := got
	moved.Version, moved.Done, moved.State.Made = 2, true, 16
	if err := f.repo.Update(ctx, moved); err != nil {
		t.Fatal(err)
	}
	if err := f.repo.Update(ctx, moved); !errors.Is(err, nfldraft.ErrStale) {
		t.Fatalf("a second write at the same version answered %v, want stale", err)
	}
	if again, _ := f.repo.Get(ctx, older.ID); again.Version != 2 || !again.Done || again.State.Made != 16 {
		t.Fatalf("after the update %+v", again)
	}
	list, total, err := f.repo.List(ctx, owner, 10, 0)
	if err != nil || total != 2 || len(list) != 2 || list[0].ID != newer.ID || list[1].ID != older.ID {
		t.Fatalf("the owner's list %d of %d, %v", len(list), total, err)
	}
	if page, total, _ := f.repo.List(ctx, owner, 1, 1); total != 2 || len(page) != 1 || page[0].ID != older.ID {
		t.Fatalf("the second page %+v of %d", page, total)
	}
}

// TestSessionsGoWithTheAccount: deleting an account deletes its drafts.
func TestSessionsGoWithTheAccount(t *testing.T) {
	pool := dbtest.Pool(t)
	ctx := context.Background()
	f := storeFixture{repo: &nfldraft.PGStore{Pool: pool}}
	var owner uuid.UUID
	if err := pool.QueryRow(ctx, `insert into app.accounts (workos_user_id, email) values ('lane313-gone', 'lane313-gone@example.com') returning id`).Scan(&owner); err != nil {
		t.Fatal(err)
	}
	s := storedSession(uuid.New(), &owner, time.Date(2026, 12, 9, 18, 0, 0, 0, time.UTC))
	if err := f.repo.Create(ctx, s); err != nil {
		t.Fatal(err)
	}
	if _, err := pool.Exec(ctx, `delete from app.accounts where id = $1`, owner); err != nil {
		t.Fatal(err)
	}
	if _, err := f.repo.Get(ctx, s.ID); !errors.Is(err, nfldraft.ErrNotFound) {
		t.Fatalf("the session outlived its account: %v", err)
	}
}
