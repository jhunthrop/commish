package nfldraft

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"slices"
	"sync"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

// Store errors.
var (
	ErrNotFound = errors.New("nfldraft: no such session")
	// ErrStale is a write whose session moved on since it was read.
	ErrStale = errors.New("nfldraft: the session moved on")
)

// Repository keeps sessions. Get finds any session by id; the handler
// decides who may read it.
type Repository interface {
	Create(ctx context.Context, s Session) error
	Get(ctx context.Context, id uuid.UUID) (Session, error)
	// Update writes s if the stored version is s.Version - 1.
	Update(ctx context.Context, s Session) error
	List(ctx context.Context, accountID uuid.UUID, limit, offset int) ([]Session, int64, error)
}

// PGStore keeps sessions in app.nfl_draft_sessions.
type PGStore struct{ Pool *pgxpool.Pool }

const sessionColumns = `id, account_id, pack_version, state, version, done, created_at, updated_at`

func scanSession(row pgx.Row) (Session, error) {
	var s Session
	var raw []byte
	if err := row.Scan(&s.ID, &s.AccountID, &s.PackVersion, &raw, &s.Version, &s.Done, &s.CreatedAt, &s.UpdatedAt); err != nil {
		return Session{}, err
	}
	if err := json.Unmarshal(raw, &s.State); err != nil {
		return Session{}, fmt.Errorf("nfldraft: decode session %s: %w", s.ID, err)
	}
	return s, nil
}

// Create saves a new session.
func (st *PGStore) Create(ctx context.Context, s Session) error {
	raw, err := json.Marshal(s.State)
	if err != nil {
		return fmt.Errorf("nfldraft: encode session: %w", err)
	}
	_, err = st.Pool.Exec(ctx, `insert into app.nfl_draft_sessions (id, account_id, pack_version, state, version, created_at, updated_at)
		values ($1, $2, $3, $4, $5, $6, $6)`, s.ID, s.AccountID, s.PackVersion, raw, s.Version, s.CreatedAt)
	if err != nil {
		return fmt.Errorf("nfldraft: create session: %w", err)
	}
	return nil
}

// Get reads a session by id.
func (st *PGStore) Get(ctx context.Context, id uuid.UUID) (Session, error) {
	s, err := scanSession(st.Pool.QueryRow(ctx, `select `+sessionColumns+` from app.nfl_draft_sessions where id = $1`, id))
	if errors.Is(err, pgx.ErrNoRows) {
		return Session{}, ErrNotFound
	}
	if err != nil {
		return Session{}, fmt.Errorf("nfldraft: get session: %w", err)
	}
	return s, nil
}

// Update writes a session's new state over the version it was read at.
func (st *PGStore) Update(ctx context.Context, s Session) error {
	raw, err := json.Marshal(s.State)
	if err != nil {
		return fmt.Errorf("nfldraft: encode session: %w", err)
	}
	tag, err := st.Pool.Exec(ctx, `update app.nfl_draft_sessions set state = $2, version = $3, done = $4
		where id = $1 and version = $3 - 1`, s.ID, raw, s.Version, s.Done)
	if err != nil {
		return fmt.Errorf("nfldraft: update session: %w", err)
	}
	if tag.RowsAffected() == 0 {
		return ErrStale
	}
	return nil
}

// List is an account's sessions, newest first.
func (st *PGStore) List(ctx context.Context, accountID uuid.UUID, limit, offset int) ([]Session, int64, error) {
	var total int64
	if err := st.Pool.QueryRow(ctx, `select count(*) from app.nfl_draft_sessions where account_id = $1`, accountID).Scan(&total); err != nil {
		return nil, 0, fmt.Errorf("nfldraft: count sessions: %w", err)
	}
	rows, err := st.Pool.Query(ctx, `select `+sessionColumns+` from app.nfl_draft_sessions where account_id = $1
		order by created_at desc, id limit $2 offset $3`, accountID, limit, offset)
	if err != nil {
		return nil, 0, fmt.Errorf("nfldraft: list sessions: %w", err)
	}
	out, err := pgx.CollectRows(rows, func(r pgx.CollectableRow) (Session, error) { return scanSession(r) })
	if err != nil {
		return nil, 0, fmt.Errorf("nfldraft: list sessions: %w", err)
	}
	return out, total, nil
}

// MemStore keeps sessions in memory: the tests' and the recorder's store.
type MemStore struct {
	mu   sync.Mutex
	rows map[uuid.UUID][]byte
}

// NewMemStore is an empty memory store.
func NewMemStore() *MemStore { return &MemStore{rows: map[uuid.UUID][]byte{}} }

// Create saves a new session.
func (m *MemStore) Create(_ context.Context, s Session) error {
	return m.put(s, func(_ Session, found bool) error {
		if found {
			return fmt.Errorf("nfldraft: session %s exists", s.ID)
		}
		return nil
	})
}

// Get reads a session by id.
func (m *MemStore) Get(_ context.Context, id uuid.UUID) (Session, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.read(id)
}

// Update writes over the version read.
func (m *MemStore) Update(_ context.Context, s Session) error {
	return m.put(s, func(old Session, found bool) error {
		if !found || old.Version != s.Version-1 {
			return ErrStale
		}
		return nil
	})
}

// List is an account's sessions, newest first.
func (m *MemStore) List(_ context.Context, accountID uuid.UUID, limit, offset int) ([]Session, int64, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	var all []Session
	for id := range m.rows {
		s, err := m.read(id)
		if err != nil {
			return nil, 0, err
		}
		if s.AccountID != nil && *s.AccountID == accountID {
			all = append(all, s)
		}
	}
	slices.SortFunc(all, func(a, b Session) int {
		if c := b.CreatedAt.Compare(a.CreatedAt); c != 0 {
			return c
		}
		return slices.Compare(a.ID[:], b.ID[:])
	})
	total := int64(len(all))
	all = all[min(offset, len(all)):]
	return all[:min(limit, len(all))], total, nil
}

func (m *MemStore) read(id uuid.UUID) (Session, error) {
	raw, ok := m.rows[id]
	if !ok {
		return Session{}, ErrNotFound
	}
	var s Session
	if err := json.Unmarshal(raw, &s); err != nil {
		return Session{}, fmt.Errorf("nfldraft: decode session: %w", err)
	}
	return s, nil
}

func (m *MemStore) put(s Session, check func(old Session, found bool) error) error {
	m.mu.Lock()
	defer m.mu.Unlock()
	old, err := m.read(s.ID)
	if err := check(old, err == nil); err != nil {
		return err
	}
	raw, err := json.Marshal(s)
	if err != nil {
		return fmt.Errorf("nfldraft: encode session: %w", err)
	}
	m.rows[s.ID] = raw
	return nil
}
