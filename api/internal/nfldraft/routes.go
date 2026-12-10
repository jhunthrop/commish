// Package nfldraft is the NFL mock draft (spec
// docs/superpowers/specs/2026-12-09-nfl-mock-draft-design.md, contracts §2 and
// §3): the draft pack, sessions, the trade engine and the grades.
package nfldraft

import (
	"log/slog"
	"net/http"
	"time"

	"github.com/google/uuid"

	"github.com/jhunthrop/commish/api/internal/httpx"
)

// Rate limits per caller a minute. A draft is many quick steps (advance, pick,
// previews while building an offer), so the session routes allow a brisk pace;
// grading is rarer and heavier. A signed-out caller is keyed by its address,
// so drafters behind one address share the create allowance: it leaves room
// for several restarting a draft every few seconds (Lane 322, after the
// persona panel's 429s at a draft every 20 seconds).
const (
	limitOrderPerMinute   = 60
	limitCreatePerMinute  = 30
	limitListPerMinute    = 30
	limitSessionPerMinute = 240
	limitPreviewPerMinute = 240
	limitTradePerMinute   = 60
	limitGradesPerMinute  = 20
)

// bodyLimit bounds a request body: an offer of 24 assets is well under it.
const bodyLimit = 16 << 10

// Handler serves the NFL mock draft routes.
type Handler struct {
	Packs  Packs
	Store  Repository
	Grader *Grader
	Now    func() time.Time
	NewID  func() uuid.UUID
	// Seed draws a new session's seed.
	Seed func() uint64
	Log  *slog.Logger
}

// Routes is the NFL mock draft's surface, every route of contracts §3.
func (h *Handler) Routes() []httpx.Route {
	return []httpx.Route{
		{Method: http.MethodGet, Path: "/nfl-draft/order", Access: httpx.Public, Limit: httpx.PerMinute(limitOrderPerMinute), Handler: h.order},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions", Access: httpx.Public, Limit: httpx.PerMinute(limitCreatePerMinute), Handler: h.create},
		{Method: http.MethodGet, Path: "/nfl-draft/sessions", Access: httpx.SignedIn, Limit: httpx.PerMinute(limitListPerMinute), Handler: h.list},
		{Method: http.MethodGet, Path: "/nfl-draft/sessions/{id}", Access: httpx.Public, Limit: httpx.PerMinute(limitSessionPerMinute), Handler: h.get},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions/{id}/advance", Access: httpx.Public, Limit: httpx.PerMinute(limitSessionPerMinute), Handler: h.advance},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions/{id}/pick", Access: httpx.Public, Limit: httpx.PerMinute(limitSessionPerMinute), Handler: h.pick},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions/{id}/trades/preview", Access: httpx.Public, Limit: httpx.PerMinute(limitPreviewPerMinute), Handler: h.preview},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions/{id}/trades", Access: httpx.Public, Limit: httpx.PerMinute(limitTradePerMinute), Handler: h.propose},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions/{id}/offers/{offer_id}", Access: httpx.Public, Limit: httpx.PerMinute(limitSessionPerMinute), Handler: h.answer},
		{Method: http.MethodGet, Path: "/nfl-draft/sessions/{id}/grades", Access: httpx.Public, Limit: httpx.PerMinute(limitGradesPerMinute), Handler: h.grades},
		{Method: http.MethodGet, Path: "/nfl-draft/sessions/{id}/teams/{team}", Access: httpx.Public, Limit: httpx.PerMinute(limitSessionPerMinute), Handler: h.teamSheet},
	}
}
