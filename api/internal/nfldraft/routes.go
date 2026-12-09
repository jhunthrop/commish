// Package nfldraft is the NFL mock draft (spec
// docs/superpowers/specs/2026-12-09-nfl-mock-draft-design.md, contracts §2 and
// §3): the draft pack, sessions, the trade engine and the grades.
//
// Stage A of Lane 313 mounts the routes of the contract so the web and the apps
// can build against them; each answers 501 until the engine lands.
package nfldraft

import (
	"net/http"

	"github.com/jhunthrop/commish/api/internal/httpx"
)

// Rate limits per caller a minute. A draft is many quick steps (advance, pick,
// previews while building an offer), so the session routes allow a brisk pace;
// creating a draft and grading it are rarer and heavier.
const (
	limitOrderPerMinute   = 60
	limitCreatePerMinute  = 10
	limitListPerMinute    = 30
	limitSessionPerMinute = 240
	limitPreviewPerMinute = 240
	limitTradePerMinute   = 60
	limitGradesPerMinute  = 20
)

// Handler serves the NFL mock draft routes.
type Handler struct{}

// Routes is the NFL mock draft's surface, every route of contracts §3.
func (h *Handler) Routes() []httpx.Route {
	return []httpx.Route{
		{Method: http.MethodGet, Path: "/nfl-draft/order", Access: httpx.Public, Limit: httpx.PerMinute(limitOrderPerMinute), Handler: notYet},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions", Access: httpx.Public, Limit: httpx.PerMinute(limitCreatePerMinute), Handler: notYet},
		{Method: http.MethodGet, Path: "/nfl-draft/sessions", Access: httpx.SignedIn, Limit: httpx.PerMinute(limitListPerMinute), Handler: notYet},
		{Method: http.MethodGet, Path: "/nfl-draft/sessions/{id}", Access: httpx.Public, Limit: httpx.PerMinute(limitSessionPerMinute), Handler: notYet},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions/{id}/advance", Access: httpx.Public, Limit: httpx.PerMinute(limitSessionPerMinute), Handler: notYet},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions/{id}/pick", Access: httpx.Public, Limit: httpx.PerMinute(limitSessionPerMinute), Handler: notYet},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions/{id}/trades/preview", Access: httpx.Public, Limit: httpx.PerMinute(limitPreviewPerMinute), Handler: notYet},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions/{id}/trades", Access: httpx.Public, Limit: httpx.PerMinute(limitTradePerMinute), Handler: notYet},
		{Method: http.MethodPost, Path: "/nfl-draft/sessions/{id}/offers/{offer_id}", Access: httpx.Public, Limit: httpx.PerMinute(limitSessionPerMinute), Handler: notYet},
		{Method: http.MethodGet, Path: "/nfl-draft/sessions/{id}/grades", Access: httpx.Public, Limit: httpx.PerMinute(limitGradesPerMinute), Handler: notYet},
	}
}

// notYet answers every route until the engine lands (Lane 313 stage B).
func notYet(w http.ResponseWriter, r *http.Request) {
	httpx.WriteError(w, r, http.StatusNotImplemented, httpx.CodeUnavailable, "The NFL mock draft is not open yet", nil)
}
