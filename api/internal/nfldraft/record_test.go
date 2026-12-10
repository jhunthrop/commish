package nfldraft_test

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/google/uuid"

	"github.com/jhunthrop/commish/api/internal/apitypes"
	"github.com/jhunthrop/commish/api/internal/auth"
	"github.com/jhunthrop/commish/api/internal/nfldraft"
)

// The recorded answers (contracts §4): every route of contracts §3 answered
// from pack-small.json with a fixed seed, clock and ids, the envelope
// whole. NFLDRAFT_RECORD=1 writes them; otherwise the test fails when an
// answer differs from the file, so the web's and the apps' fixtures follow
// the engine.
const (
	fixtureDir  = "../../../shared/fixtures/nfl-draft"
	recordedDir = fixtureDir + "/api"
	fixedSeed   = 13
)

var (
	fixedClock = time.Date(2026, 12, 9, 18, 0, 0, 0, time.UTC)
	member     = auth.Account{ID: uuid.MustParse("00000000-0000-4000-8000-000000000313")}
)

func loadPack(t testing.TB) *nfldraft.Pack {
	t.Helper()
	raw, err := os.ReadFile(filepath.Join(fixtureDir, "pack-small.json"))
	if err != nil {
		t.Fatal(err)
	}
	p, err := nfldraft.ParsePack(raw)
	if err != nil {
		t.Fatal(err)
	}
	return p
}

// fixedHandler is the handler over the fixture pack, a memory store, the
// fixed clock and sequential ids.
func fixedHandler(t testing.TB, packs ...*nfldraft.Pack) http.Handler {
	t.Helper()
	if len(packs) == 0 {
		packs = []*nfldraft.Pack{loadPack(t)}
	}
	n := 0
	h := &nfldraft.Handler{
		Packs: nfldraft.NewStaticPacks(packs...), Store: nfldraft.NewMemStore(), Grader: nfldraft.NewGrader(),
		Now: func() time.Time { return fixedClock },
		NewID: func() uuid.UUID {
			n++
			return uuid.MustParse(fmt.Sprintf("6e000000-0000-4000-8000-%012d", n))
		},
		Seed: func() uint64 { return fixedSeed },
		Log:  slog.New(slog.NewTextHandler(io.Discard, nil)),
	}
	mux := http.NewServeMux()
	for _, rt := range h.Routes() {
		mux.Handle(rt.Pattern(), rt.Handler)
	}
	return mux
}

// call is one request and its answer.
type call struct {
	File     string `json:"file"`
	Method   string `json:"method"`
	Path     string `json:"path"`
	Body     any    `json:"body,omitempty"`
	SignedIn bool   `json:"signed_in"`
	Status   int    `json:"status"`
	answer   []byte
}

type recorder struct {
	t                  *testing.T
	h                  http.Handler
	calls              []call
	session            string
	declined, accepted bool
}

func (rec *recorder) do(file, method, path string, body any, signedIn bool) map[string]any {
	rec.t.Helper()
	var buf io.Reader
	if body != nil {
		raw, err := json.Marshal(body)
		if err != nil {
			rec.t.Fatal(err)
		}
		buf = bytes.NewReader(raw)
	}
	r := httptest.NewRequest(method, path, buf)
	r.Header.Set("Content-Type", "application/json")
	if signedIn {
		r = r.WithContext(auth.WithAccount(r.Context(), member))
	}
	w := httptest.NewRecorder()
	rec.h.ServeHTTP(w, r)
	var env map[string]any
	if err := json.Unmarshal(w.Body.Bytes(), &env); err != nil {
		rec.t.Fatalf("%s %s: %v %s", method, path, err, w.Body.String())
	}
	pretty, err := json.MarshalIndent(env, "", "  ")
	if err != nil {
		rec.t.Fatal(err)
	}
	rec.calls = append(rec.calls, call{File: file, Method: method, Path: path, Body: body, SignedIn: signedIn, Status: w.Code, answer: append(pretty, '\n')})
	data, _ := env["data"].(map[string]any)
	return data
}

func (rec *recorder) path(suffix string) string { return "/nfl-draft/sessions/" + rec.session + suffix }

func firstOnBoard(session map[string]any) string {
	board, _ := session["board"].([]any)
	first, _ := board[0].(map[string]any)
	id, _ := first["prospect_id"].(string)
	return id
}

func pickRef(season, round int, team string) apitypes.NFLDraftAsset {
	seq := 0
	return apitypes.NFLDraftAsset{Kind: apitypes.NFLDraftAssetKindPick, Season: &season, Round: &round, OriginalTeam: &team, CompSeq: &seq}
}

// script is the recorded draft: Tennessee and Chicago run by a signed-in
// member over two rounds. The computer's offers answered both ways, a
// declined offer with its counter, the counter accepted, an illegal offer,
// the conflicts, the end and the grades; and a signed-out draft of all 32.
func (rec *recorder) script() {
	rec.do("order.json", http.MethodGet, "/nfl-draft/order", nil, false)
	created := rec.do("session-create.json", http.MethodPost, "/nfl-draft/sessions",
		map[string]any{"teams": []string{"TEN", "CHI"}, "rounds": 2, "speed": "paced"}, true)
	rec.session, _ = created["id"].(string)
	rec.do("session-create-signed-out-all.json", http.MethodPost, "/nfl-draft/sessions",
		map[string]any{"teams": "all", "rounds": 1, "speed": "instant"}, false)
	rec.do("session-not-yours.json", http.MethodGet, rec.path(""), nil, false)
	rec.do("advance-member-on-clock.json", http.MethodPost, rec.path("/advance"), map[string]any{"until": "member"}, true)
	rec.answerOffers(created, false)
	rec.acceptInSecondDraft()
	first := rec.do("pick-first.json", http.MethodPost, rec.path("/pick"), map[string]any{"prospect_id": firstOnBoard(created)}, true)
	rec.do("advance-next.json", http.MethodPost, rec.path("/advance"), map[string]any{"until": "next"}, true)
	step := rec.do("advance-to-member.json", http.MethodPost, rec.path("/advance"), map[string]any{"until": "member"}, true)
	events, _ := first["events"].([]any)
	firstPick, _ := events[0].(map[string]any)
	rec.do("pick-taken.json", http.MethodPost, rec.path("/pick"), map[string]any{"prospect_id": firstPick["prospect_id"]}, true)
	rec.do("session.json", http.MethodGet, rec.path(""), nil, true)
	short := apitypes.NFLDraftOffer{WithTeam: "DAL", FromTeam: "CHI",
		Give: []apitypes.NFLDraftAsset{pickRef(2028, 2, "CHI")}, Get: []apitypes.NFLDraftAsset{pickRef(2028, 1, "DAL")}}
	rec.openSheet()
	rec.do("trade-preview.json", http.MethodPost, rec.path("/trades/preview"), short, true)
	filled := rec.do("trade-preview-fill.json", http.MethodPost, rec.path("/trades/preview?fill=true"), short, true)
	if fill, ok := filled["fill"].(map[string]any); ok {
		rec.do("trade-preview-filled.json", http.MethodPost, rec.path("/trades/preview"), fill, true)
	} else {
		rec.t.Fatal("the recorded fill carries no offer")
	}
	declined := rec.do("trade-declined.json", http.MethodPost, rec.path("/trades"), short, true)
	illegal := apitypes.NFLDraftOffer{WithTeam: "DAL", FromTeam: "CHI",
		Give: []apitypes.NFLDraftAsset{pickRef(2027, 1, "TEN")}, Get: []apitypes.NFLDraftAsset{pickRef(2028, 2, "DAL")}}
	rec.do("trade-preview-illegal.json", http.MethodPost, rec.path("/trades/preview"), illegal, true)
	if counter, ok := declined["counter"].(map[string]any); ok {
		rec.do("trade-accepted.json", http.MethodPost, rec.path("/trades"), counter, true)
	} else {
		rec.t.Fatal("the recorded decline carries no counter")
	}
	rec.teamSheets()
	session, _ := step["session"].(map[string]any)
	rec.answerOffers(session, true)
	rec.do("offer-missing.json", http.MethodPost, rec.path("/offers/o999"), map[string]any{"accept": true}, true)
	rec.do("grades-not-ready.json", http.MethodGet, rec.path("/grades"), nil, true)
	rec.pickThrough()
	if !rec.declined || !rec.accepted {
		rec.t.Fatalf("the recorded draft answered no computer offer both ways (declined %v, accepted %v)", rec.declined, rec.accepted)
	}
	rec.do("grades.json", http.MethodGet, rec.path("/grades"), nil, true)
	rec.do("sessions.json", http.MethodGet, "/nfl-draft/sessions", nil, true)
}

// openSheet records the trade sheet's first read with Chicago on the clock:
// an empty offer to Dallas (the values and the suitors), and one to the
// first suitor the sheet opens on, when that is another club (Lane 325).
func (rec *recorder) openSheet() {
	empty := func(with string) apitypes.NFLDraftOffer {
		return apitypes.NFLDraftOffer{WithTeam: with, FromTeam: "CHI", Give: []apitypes.NFLDraftAsset{}, Get: []apitypes.NFLDraftAsset{}}
	}
	opened := rec.do("trade-preview-open.json", http.MethodPost, rec.path("/trades/preview"), empty("DAL"), true)
	suitors, _ := opened["suitors"].([]any)
	if len(suitors) == 0 {
		rec.t.Fatal("the recorded sheet opens with no suitor for Chicago's pick")
	}
	first, _ := suitors[0].(map[string]any)
	if team, _ := first["team"].(string); team != "DAL" {
		rec.do("trade-preview-open-suitor.json", http.MethodPost, rec.path("/trades/preview"), empty(team), true)
	}
}

// teamSheets records each member team's sheet mid-draft (a prospect drafted,
// a trade made), a computer team's, a pack without the team, and a preview
// of a trade of veterans built from the sheets.
func (rec *recorder) teamSheets() {
	for _, team := range []string{"TEN", "CHI", "DAL"} {
		rec.do("team-"+team+".json", http.MethodGet, rec.path("/teams/"+team), nil, true)
	}
	rec.do("team-not-in-pack.json", http.MethodGet, rec.path("/teams/SEA"), nil, true)
	player := func(id string) apitypes.NFLDraftAsset {
		return apitypes.NFLDraftAsset{Kind: apitypes.NFLDraftAssetKindPlayer, PlayerId: &id}
	}
	veterans := apitypes.NFLDraftOffer{WithTeam: "NYG", FromTeam: "CHI",
		Give: []apitypes.NFLDraftAsset{player("00-0099018"), pickRef(2029, 1, "CHI")},
		Get:  []apitypes.NFLDraftAsset{player("00-0099009"), player("00-0099010")}}
	rec.do("trade-preview-players.json", http.MethodPost, rec.path("/trades/preview"), veterans, true)
}

// answerOffers declines the first computer offer the draft makes and,
// when accept is set, accepts the next, recording each once. The opening
// answer only declines, so the member still holds the pick it makes next.
func (rec *recorder) answerOffers(session map[string]any, accept bool) {
	offers, _ := session["pending_offers"].([]any)
	for _, o := range offers {
		offer, _ := o.(map[string]any)
		id, _ := offer["offer_id"].(string)
		switch {
		case !rec.declined:
			rec.declined = true
			rec.do("offer-declined.json", http.MethodPost, rec.path("/offers/"+id), map[string]any{"accept": false}, true)
		case accept && !rec.accepted:
			rec.accepted = true
			rec.do("offer-accepted.json", http.MethodPost, rec.path("/offers/"+id), map[string]any{"accept": true}, true)
			return
		}
	}
}

// acceptInSecondDraft starts the same draft again (the same seed, so the
// same computer offer at the first pick) and accepts that offer: the small
// pack's two rounds leave few ways to balance a move up, so one draft seldom
// brings two offers.
func (rec *recorder) acceptInSecondDraft() {
	second := rec.do("session-create-second.json", http.MethodPost, "/nfl-draft/sessions",
		map[string]any{"teams": []string{"TEN", "CHI"}, "rounds": 2, "speed": "paced"}, true)
	id, _ := second["id"].(string)
	offers, _ := second["pending_offers"].([]any)
	if len(offers) == 0 {
		return
	}
	offer, _ := offers[0].(map[string]any)
	offerID, _ := offer["offer_id"].(string)
	rec.accepted = true
	rec.do("offer-accepted.json", http.MethodPost, "/nfl-draft/sessions/"+id+"/offers/"+offerID, map[string]any{"accept": true}, true)
}

// pickThrough makes the member's picks, the first on the current board,
// advancing between them, to the end of the draft.
func (rec *recorder) pickThrough() {
	current := rec.do("session-before-pick.json", http.MethodGet, rec.path(""), nil, true)
	for n := 1; ; n++ {
		clock, _ := current["on_clock"].(map[string]any)
		if clock == nil {
			return
		}
		if mine, _ := clock["is_member"].(bool); mine {
			if offers, _ := current["pending_offers"].([]any); len(offers) > 0 && (!rec.declined || !rec.accepted) {
				rec.answerOffers(current, true)
				current = rec.do(fmt.Sprintf("session-after-offers-%d.json", n), http.MethodGet, rec.path(""), nil, true)
				continue
			}
			step := rec.do(fmt.Sprintf("pick-%d.json", n), http.MethodPost, rec.path("/pick"), map[string]any{"prospect_id": firstOnBoard(current)}, true)
			current, _ = step["session"].(map[string]any)
			continue
		}
		step := rec.do(fmt.Sprintf("advance-%d.json", n), http.MethodPost, rec.path("/advance"), map[string]any{"until": "member"}, true)
		current, _ = step["session"].(map[string]any)
	}
}

func TestRecordedAnswers(t *testing.T) {
	rec := &recorder{t: t, h: fixedHandler(t)}
	rec.script()
	index, err := json.MarshalIndent(rec.calls, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	files := map[string][]byte{"index.json": append(index, '\n')}
	for _, c := range rec.calls {
		files[c.File] = c.answer
	}
	if os.Getenv("NFLDRAFT_RECORD") == "1" {
		writeRecorded(t, files)
		return
	}
	for name, want := range files {
		got, err := os.ReadFile(filepath.Join(recordedDir, name))
		switch {
		case err != nil:
			t.Errorf("%s: %v (NFLDRAFT_RECORD=1 go test ./internal/nfldraft -run TestRecordedAnswers writes it)", name, err)
		case !bytes.Equal(got, want):
			t.Errorf("%s differs from the engine's answer (NFLDRAFT_RECORD=1 go test ./internal/nfldraft -run TestRecordedAnswers rewrites it)", name)
		}
	}
	entries, err := os.ReadDir(recordedDir)
	if err != nil {
		t.Fatal(err)
	}
	for _, e := range entries {
		if _, ok := files[e.Name()]; !ok {
			t.Errorf("%s is left over from an older recording", e.Name())
		}
	}
}

func writeRecorded(t *testing.T, files map[string][]byte) {
	t.Helper()
	if err := os.RemoveAll(recordedDir); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(recordedDir, 0o755); err != nil {
		t.Fatal(err)
	}
	for name, body := range files {
		if err := os.WriteFile(filepath.Join(recordedDir, name), body, 0o600); err != nil {
			t.Fatal(err)
		}
	}
}
