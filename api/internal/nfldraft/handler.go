package nfldraft

import (
	"errors"
	"net/http"
	"slices"
	"strconv"

	"github.com/jhunthrop/commish/api/internal/apitypes"
	"github.com/jhunthrop/commish/api/internal/auth"
	"github.com/jhunthrop/commish/api/internal/httpx"
)

func (h *Handler) order(w http.ResponseWriter, r *http.Request) {
	p, err := h.Packs.Current(r.Context())
	if err != nil {
		h.unavailable(w, r, err)
		return
	}
	httpx.WriteOK(w, r, http.StatusOK, p.orderView())
}

func (h *Handler) unavailable(w http.ResponseWriter, r *http.Request, err error) {
	h.Log.Error("nfldraft: no pack", "err", err)
	httpx.WriteError(w, r, http.StatusServiceUnavailable, httpx.CodeUnavailable, "The mock draft is not available right now", nil)
}

func (h *Handler) create(w http.ResponseWriter, r *http.Request) {
	var in apitypes.NFLDraftSessionCreate
	if !httpx.DecodeJSON(w, r, bodyLimit, &in) {
		return
	}
	p, err := h.Packs.Current(r.Context())
	if err != nil {
		h.unavailable(w, r, err)
		return
	}
	members, fields := memberTeams(p, in)
	if fields != nil {
		httpx.WriteInvalid(w, r, fields)
		return
	}
	now := h.Now()
	s := Session{ID: h.NewID(), PackVersion: p.Version, Version: 1, CreatedAt: now, UpdatedAt: now,
		State: newState(p, members, in.Rounds, string(in.Speed), h.Seed())}
	if a, ok := auth.AccountFrom(r.Context()); ok {
		id := a.ID
		s.AccountID = &id
	}
	d := draft{p: p, st: &s.State}
	d.offerMember()
	if err := h.Store.Create(r.Context(), s); err != nil {
		httpx.WriteInternal(w, r, h.Log, "nfldraft: create", err)
		return
	}
	httpx.WriteOK(w, r, http.StatusCreated, d.view(s))
}

// memberTeams reads the teams the member runs and checks the settings.
func memberTeams(p *Pack, in apitypes.NFLDraftSessionCreate) ([]string, map[string]string) {
	maxRound := p.Order.Picks[len(p.Order.Picks)-1].Round
	if in.Rounds < 1 || in.Rounds > maxRound {
		return nil, map[string]string{"rounds": "must be from 1 to the draft's last round"}
	}
	if in.Speed != apitypes.NFLDraftSessionCreateSpeedInstant && in.Speed != apitypes.NFLDraftSessionCreateSpeedPaced {
		return nil, map[string]string{"speed": "must be instant or paced"}
	}
	if all, err := in.Teams.AsNFLDraftSessionCreateTeams1(); err == nil && all == "all" {
		return slices.Clone(p.idx.teamOrder), nil
	}
	teams, err := in.Teams.AsNFLDraftSessionCreateTeams0()
	if err != nil || len(teams) == 0 {
		return nil, map[string]string{"teams": "must be a list of teams or all"}
	}
	seen := map[string]bool{}
	for _, t := range teams {
		if p.team(t) == nil || seen[t] {
			return nil, map[string]string{"teams": "unknown or repeated team " + t}
		}
		seen[t] = true
	}
	return teams, nil
}

func (h *Handler) list(w http.ResponseWriter, r *http.Request) {
	page, ok := httpx.ParsePage(w, r)
	if !ok {
		return
	}
	rows, total, err := h.Store.List(r.Context(), auth.AccountID(r), page.PerPage, page.Offset())
	if err != nil {
		httpx.WriteInternal(w, r, h.Log, "nfldraft: list", err)
		return
	}
	out := []apitypes.NFLDraftSession{}
	for _, s := range rows {
		p, err := h.Packs.Version(r.Context(), s.PackVersion)
		if err != nil {
			h.Log.Warn("nfldraft: a listed session's pack is gone", "session", s.ID, "pack", s.PackVersion, "err", err)
			continue
		}
		out = append(out, draft{p: p, st: &s.State}.view(s))
	}
	httpx.WritePage(w, r, out, page, total)
}

// load reads the session in the path, its pack and the draft over it. A
// signed-in draft answers only its account; another caller gets a 404.
func (h *Handler) load(w http.ResponseWriter, r *http.Request) (*Session, draft, bool) {
	id, ok := httpx.PathUUID(w, r, "id")
	if !ok {
		return nil, draft{}, false
	}
	row, err := h.Store.Get(r.Context(), id)
	s := &row
	if err == nil && s.AccountID != nil && *s.AccountID != auth.AccountID(r) {
		err = ErrNotFound
	}
	if errors.Is(err, ErrNotFound) {
		httpx.WriteNotFound(w, r)
		return nil, draft{}, false
	}
	if err != nil {
		httpx.WriteInternal(w, r, h.Log, "nfldraft: load", err)
		return nil, draft{}, false
	}
	p, err := h.Packs.Version(r.Context(), s.PackVersion)
	if err != nil {
		h.unavailable(w, r, err)
		return nil, draft{}, false
	}
	return s, draft{p: p, st: &s.State}, true
}

// save writes the session over the version it was read at.
func (h *Handler) save(w http.ResponseWriter, r *http.Request, s *Session, d draft) bool {
	s.Version++
	s.Done = d.done()
	s.UpdatedAt = h.Now()
	err := h.Store.Update(r.Context(), *s)
	if errors.Is(err, ErrStale) {
		httpx.WriteError(w, r, http.StatusConflict, httpx.CodeConflict, "The draft moved on. Load it again", nil)
		return false
	}
	if err != nil {
		httpx.WriteInternal(w, r, h.Log, "nfldraft: save", err)
		return false
	}
	return true
}

func (h *Handler) get(w http.ResponseWriter, r *http.Request) {
	s, d, ok := h.load(w, r)
	if ok {
		httpx.WriteOK(w, r, http.StatusOK, d.view(*s))
	}
}

// engineConflicts are the engine's refusals a 409 answers, with words.
var engineConflicts = map[error]string{
	ErrNotMemberTurn: "It is not your pick",
	ErrMemberTurn:    "You are on the clock",
	ErrTaken:         "That prospect is not on the board",
	ErrDone:          "The draft is over",
}

func writeEngineError(w http.ResponseWriter, r *http.Request, err error) {
	for target, words := range engineConflicts {
		if errors.Is(err, target) {
			httpx.WriteError(w, r, http.StatusConflict, httpx.CodeConflict, words, nil)
			return
		}
	}
	httpx.WriteNotFound(w, r)
}

func (h *Handler) step(w http.ResponseWriter, r *http.Request, run func(d draft) ([]apitypes.NFLDraftEvent, error)) {
	s, d, ok := h.load(w, r)
	if !ok {
		return
	}
	events, err := run(d)
	if err != nil {
		writeEngineError(w, r, err)
		return
	}
	if h.save(w, r, s, d) {
		httpx.WriteOK(w, r, http.StatusOK, apitypes.NFLDraftStep{Events: events, Session: d.view(*s)})
	}
}

func (h *Handler) advance(w http.ResponseWriter, r *http.Request) {
	var in apitypes.NFLDraftAdvanceInput
	if !httpx.DecodeJSON(w, r, bodyLimit, &in) {
		return
	}
	if in.Until != apitypes.NFLDraftAdvanceInputUntilMember && in.Until != apitypes.NFLDraftAdvanceInputUntilNext {
		httpx.WriteInvalid(w, r, map[string]string{"until": "must be member or next"})
		return
	}
	h.step(w, r, func(d draft) ([]apitypes.NFLDraftEvent, error) { return d.advance(in.Until) })
}

func (h *Handler) pick(w http.ResponseWriter, r *http.Request) {
	var in apitypes.NFLDraftPickInput
	if !httpx.DecodeJSON(w, r, bodyLimit, &in) {
		return
	}
	h.step(w, r, func(d draft) ([]apitypes.NFLDraftEvent, error) { return d.pickMember(in.ProspectId) })
}

// readOffer decodes an offer and checks its shape against the session;
// emptyOK lets a preview ask with nothing on either side.
func (h *Handler) readOffer(w http.ResponseWriter, r *http.Request, emptyOK bool) (*Session, draft, apitypes.NFLDraftOffer, bool) {
	var in apitypes.NFLDraftOffer
	if !httpx.DecodeJSON(w, r, bodyLimit, &in) {
		return nil, draft{}, in, false
	}
	s, d, ok := h.load(w, r)
	if !ok {
		return s, d, in, false
	}
	if d.done() {
		writeEngineError(w, r, ErrDone)
		return s, d, in, false
	}
	if fields := d.checkOffer(in, emptyOK); fields != nil {
		httpx.WriteInvalid(w, r, fields)
		return s, d, in, false
	}
	return s, d, in, true
}

func (h *Handler) preview(w http.ResponseWriter, r *http.Request) {
	_, d, offer, ok := h.readOffer(w, r, true)
	if ok {
		fill, _ := strconv.ParseBool(r.URL.Query().Get("fill"))
		httpx.WriteOK(w, r, http.StatusOK, d.preview(offer, fill))
	}
}

func (h *Handler) propose(w http.ResponseWriter, r *http.Request) {
	s, d, offer, ok := h.readOffer(w, r, false)
	if !ok {
		return
	}
	accepted, reasons, counter := d.propose(offer)
	if accepted && !h.save(w, r, s, d) {
		return
	}
	httpx.WriteOK(w, r, http.StatusOK, apitypes.NFLDraftTradeAnswer{Accepted: accepted, Reasons: reasons, Counter: counter, Session: d.view(*s)})
}

func (h *Handler) answer(w http.ResponseWriter, r *http.Request) {
	var in apitypes.NFLDraftOfferAnswerInput
	if !httpx.DecodeJSON(w, r, bodyLimit, &in) {
		return
	}
	s, d, ok := h.load(w, r)
	if !ok {
		return
	}
	if err := d.answer(r.PathValue("offer_id"), in.Accept); err != nil {
		writeEngineError(w, r, err)
		return
	}
	if h.save(w, r, s, d) {
		httpx.WriteOK(w, r, http.StatusOK, apitypes.NFLDraftSessionResult{Session: d.view(*s)})
	}
}

func (h *Handler) grades(w http.ResponseWriter, r *http.Request) {
	_, d, ok := h.load(w, r)
	if !ok {
		return
	}
	if !d.gradesReady() {
		httpx.WriteError(w, r, http.StatusConflict, httpx.CodeConflict, "Grades come once your last pick is made", nil)
		return
	}
	grades, err := h.Grader.grades(r.Context(), d)
	if err != nil {
		httpx.WriteInternal(w, r, h.Log, "nfldraft: grades", err)
		return
	}
	httpx.WriteOK(w, r, http.StatusOK, grades)
}

// teamSheet answers any team in the pack, not only the member's: the trade
// sheet reads the other side's roster too.
func (h *Handler) teamSheet(w http.ResponseWriter, r *http.Request) {
	_, d, ok := h.load(w, r)
	if !ok {
		return
	}
	team := r.PathValue("team")
	if d.p.team(team) == nil {
		httpx.WriteNotFound(w, r)
		return
	}
	httpx.WriteOK(w, r, http.StatusOK, d.teamSheet(team))
}
