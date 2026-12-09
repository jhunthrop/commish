package nfldraft

import (
	"bytes"
	"compress/gzip"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"regexp"
	"sync"
	"time"
)

// The packs' place in the runs bucket (contracts §1).
const (
	packPrefix    = "draftsim/packs/"
	latestKey     = packPrefix + "latest.json"
	refreshEvery  = 15 * time.Minute
	maxPackBytes  = 64 << 20
	packsKeptByID = 4
)

// packVersion is a pack version's shape, <draft_year>-<YYYYMMDDTHHMMZ>.
var packVersion = regexp.MustCompile(`^[0-9]{4}-[0-9]{8}T[0-9]{4}Z$`)

// ErrNoPack is no pack loaded yet: the routes answer 503.
var ErrNoPack = errors.New("nfldraft: no draft pack is loaded")

// Packs serves draft packs: the current one, and any one a session is on.
type Packs interface {
	Current(ctx context.Context) (*Pack, error)
	Version(ctx context.Context, version string) (*Pack, error)
}

// Objects reads the runs bucket by key (runs.R2Objects).
type Objects interface {
	Get(ctx context.Context, key string) ([]byte, error)
}

// R2Packs reads packs from the runs bucket: the latest pointer at most
// every 15 minutes, and a few packs kept by version, so a session stays on
// the pack it started with after a newer one lands.
type R2Packs struct {
	Objects Objects
	Now     func() time.Time
	Log     *slog.Logger
	// OnCurrent, when set, hears of each pack that becomes current (the
	// grader warms its runs). It is called under the source's lock and must
	// not block.
	OnCurrent func(*Pack)

	mu      sync.Mutex
	current *Pack
	checked time.Time
	kept    map[string]*Pack
	order   []string
}

// Current is the latest pack, re-read when the last check is 15 minutes
// old. A failed re-read keeps the pack held and logs.
func (r *R2Packs) Current(ctx context.Context) (*Pack, error) {
	r.mu.Lock()
	defer r.mu.Unlock()
	now := r.Now()
	if r.current != nil && now.Sub(r.checked) < refreshEvery {
		return r.current, nil
	}
	r.checked = now
	p, err := r.latest(ctx)
	if err != nil {
		if r.current != nil {
			r.Log.Error("nfldraft: pack refresh failed, keeping the pack held", "version", r.current.Version, "err", err)
			return r.current, nil
		}
		return nil, fmt.Errorf("%w: %w", ErrNoPack, err)
	}
	if r.current == nil || r.current.Version != p.Version {
		if r.OnCurrent != nil {
			r.OnCurrent(p)
		}
	}
	r.current = p
	return p, nil
}

// Version is the pack a session is on.
func (r *R2Packs) Version(ctx context.Context, version string) (*Pack, error) {
	if !packVersion.MatchString(version) {
		return nil, fmt.Errorf("nfldraft: bad pack version %q", version)
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	if p, ok := r.kept[version]; ok {
		return p, nil
	}
	return r.load(ctx, version)
}

func (r *R2Packs) latest(ctx context.Context) (*Pack, error) {
	raw, err := r.Objects.Get(ctx, latestKey)
	if err != nil {
		return nil, err
	}
	var pointer struct {
		Version string `json:"version"`
	}
	if err := json.Unmarshal(raw, &pointer); err != nil || !packVersion.MatchString(pointer.Version) {
		return nil, fmt.Errorf("nfldraft: bad pointer %s: %v", latestKey, err)
	}
	if p, ok := r.kept[pointer.Version]; ok {
		return p, nil
	}
	return r.load(ctx, pointer.Version)
}

func (r *R2Packs) load(ctx context.Context, version string) (*Pack, error) {
	raw, err := r.Objects.Get(ctx, packPrefix+version+".json.gz")
	if err != nil {
		return nil, err
	}
	zr, err := gzip.NewReader(bytes.NewReader(raw))
	if err != nil {
		return nil, fmt.Errorf("nfldraft: pack %s: %w", version, err)
	}
	body, err := io.ReadAll(io.LimitReader(zr, maxPackBytes+1))
	if err != nil || len(body) > maxPackBytes {
		return nil, fmt.Errorf("nfldraft: pack %s unreadable or over %d bytes: %v", version, maxPackBytes, err)
	}
	p, err := ParsePack(body)
	if err != nil {
		return nil, err
	}
	if p.Version != version {
		return nil, fmt.Errorf("nfldraft: pack at %s says it is %s", version, p.Version)
	}
	r.keep(p)
	return p, nil
}

func (r *R2Packs) keep(p *Pack) {
	if r.kept == nil {
		r.kept = map[string]*Pack{}
	}
	r.kept[p.Version] = p
	r.order = append(r.order, p.Version)
	for len(r.order) > packsKeptByID {
		if r.current == nil || r.order[0] != r.current.Version {
			delete(r.kept, r.order[0])
		}
		r.order = r.order[1:]
	}
}

// StaticPacks serves fixed packs, the first the current one: the tests'.
type StaticPacks struct{ packs []*Pack }

// NewStaticPacks serves packs, the first as current.
func NewStaticPacks(packs ...*Pack) *StaticPacks { return &StaticPacks{packs: packs} }

// Current is the first pack.
func (s *StaticPacks) Current(context.Context) (*Pack, error) {
	if len(s.packs) == 0 {
		return nil, ErrNoPack
	}
	return s.packs[0], nil
}

// Version is the pack by version.
func (s *StaticPacks) Version(_ context.Context, version string) (*Pack, error) {
	for _, p := range s.packs {
		if p.Version == version {
			return p, nil
		}
	}
	return nil, ErrNoPack
}
