package nfldraft

import (
	"encoding/json"
	"maps"
	"math"
	"os"
	"slices"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// Lane 333's engine reads (docs/research/2026-12-10-nfl-draft-qb-prices-preregistration.md
// sections 3 and 6): p[QB] fit to the founder's prices, then gates 3, 4 and
// 5 on a real pack. NFLDRAFT_QB_FIT_OUT and NFLDRAFT_ANCHORS_OUT name the
// JSON files the reads are written to; the verdicts are judged in the
// results.

const (
	herbertTarget  = 2.5
	eliteTarget    = 4.5
	herbertLow     = 2.0
	herbertHigh    = 3.0
	eliteLow       = 3.5
	eliteHigh      = 6.0
	fitStep        = 0.001
	fitMax         = 10.0
	contendFirsts  = 5.0
	ownFirstDrafts = 3
)

var eliteQBs = []string{"Josh Allen", "Joe Burrow", "Patrick Mahomes"}

// contenders are gate 4's clubs and their quarterbacks.
var contenders = map[string]string{"BUF": "Josh Allen", "CIN": "Joe Burrow", "KC": "Patrick Mahomes"}

// ownFirst is the mean value, in frame f, of a club's own original
// first-round picks of this draft and the next two, whoever holds them.
func ownFirst(d draft, f frame, club string) float64 {
	total, n := 0.0, 0
	for k := range ownFirstDrafts {
		key := pickKey(d.p.DraftYear+k, 1, club, 0)
		_, current := d.p.idx.overall[key]
		_, future := d.p.idx.future[key]
		if !current && !future {
			continue
		}
		total += d.p.pickValue(f, d.pickAsset(key))
		n++
	}
	if n == 0 {
		return math.NaN()
	}
	return total / float64(n)
}

// ownRead is a receiving club's reservation for a player in its own firsts
// (section 3): its gain from him alone less its margin, over one of its
// own firsts, uncapped by the picks it holds.
type ownRead struct {
	Player      string  `json:"player"`
	Receiver    string  `json:"receiver"`
	Gain        float64 `json:"gain"`
	Margin      float64 `json:"margin"`
	OwnFirst    float64 `json:"own_first"`
	Reservation float64 `json:"reservation_firsts"`
}

func ownReservation(p *Pack, pl *Player, receiver string) ownRead {
	d := newDraft(p, 1)
	f := d.frame(receiver)
	gain, margin := p.frameGain(f, []asset{playerAsset(pl)}, nil), d.margin(receiver)
	first := ownFirst(d, f, receiver)
	return ownRead{Player: pl.Name, Receiver: receiver, Gain: gain, Margin: margin, OwnFirst: first, Reservation: (gain - margin) / first}
}

// founderReads are section 3's two targets in a pack: Herbert to the Jets
// and the median of the elite three to the neediest QB club.
type founderReads struct {
	Herbert ownRead   `json:"herbert"`
	Elite   []ownRead `json:"elite"`
	Median  float64   `json:"elite_median"`
}

func readFounderPrices(p *Pack) founderReads {
	out := founderReads{Herbert: ownReservation(p, playerNamed(p, "Justin Herbert"), "NYJ")}
	var values []float64
	for _, name := range eliteQBs {
		pl := playerNamed(p, name)
		r := ownReservation(p, pl, needyQBClub(p, pl.Team))
		out.Elite = append(out.Elite, r)
		values = append(values, r.Reservation)
	}
	out.Median = median(values)
	return out
}

// withQBPremium is the pack with p[QB] replaced, indexed again.
func withQBPremium(p *Pack, rate float64) *Pack {
	out := *p
	out.PositionPremium = maps.Clone(p.PositionPremium)
	if out.PositionPremium == nil {
		out.PositionPremium = map[string]float64{}
	}
	out.PositionPremium["QB"] = rate
	out.idx = buildIndex(&out)
	return &out
}

// fitLoss is section 3's least squares in log firsts; +Inf when either
// reservation is not positive.
func fitLoss(r founderReads) float64 {
	if r.Herbert.Reservation <= 0 || r.Median <= 0 || math.IsNaN(r.Herbert.Reservation) || math.IsNaN(r.Median) {
		return math.Inf(1)
	}
	h, e := math.Log(r.Herbert.Reservation)-math.Log(herbertTarget), math.Log(r.Median)-math.Log(eliteTarget)
	return h*h + e*e
}

type qbFit struct {
	Pack      string       `json:"pack"`
	PQB       float64      `json:"p_qb"`
	Loss      float64      `json:"loss"`
	Reads     founderReads `json:"reads"`
	HerbertLn float64      `json:"herbert_residual_log"`
	EliteLn   float64      `json:"elite_residual_log"`
	HerbertR  float64      `json:"herbert_residual_firsts"`
	EliteR    float64      `json:"elite_residual_firsts"`
	Curve     [][3]float64 `json:"curve_every_0_05"`
}

// TestQBPremiumFit is section 3's fit on a real pack: every grid value of
// p[QB] from 0.001 to 10, the least loss, ties to the smaller.
func TestQBPremiumFit(t *testing.T) {
	path := os.Getenv("NFLDRAFT_QB_FIT_OUT")
	if path == "" {
		t.Skip("NFLDRAFT_QB_FIT_OUT is not set: the fit runs on request")
	}
	p := realPack(t)
	best := qbFit{Pack: p.Version, Loss: math.Inf(1)}
	steps := int(math.Round(fitMax / fitStep))
	for k := 1; k <= steps; k++ {
		rate := float64(k) * fitStep
		reads := readFounderPrices(withQBPremium(p, rate))
		loss := fitLoss(reads)
		if k%50 == 0 {
			best.Curve = append(best.Curve, [3]float64{rate, reads.Herbert.Reservation, reads.Median})
		}
		if loss < best.Loss {
			best.PQB, best.Loss, best.Reads = math.Round(rate*1000)/1000, loss, reads
		}
	}
	if math.IsInf(best.Loss, 1) {
		t.Fatal("no grid value gives both reservations positive")
	}
	best.HerbertLn = math.Log(best.Reads.Herbert.Reservation) - math.Log(herbertTarget)
	best.EliteLn = math.Log(best.Reads.Median) - math.Log(eliteTarget)
	best.HerbertR = best.Reads.Herbert.Reservation - herbertTarget
	best.EliteR = best.Reads.Median - eliteTarget
	t.Logf("p[QB] %.3f: Herbert %.3f firsts, elite median %.3f, loss %.5f", best.PQB, best.Reads.Herbert.Reservation, best.Reads.Median, best.Loss)
	writeJSON(t, path, best)
}

func writeJSON(t *testing.T, path string, v any) {
	t.Helper()
	raw, err := json.MarshalIndent(v, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, raw, 0o600); err != nil {
		t.Fatal(err)
	}
}

// offerRead is one club's answer to an offer for its quarterback.
type offerRead struct {
	Holder   string   `json:"holder"`
	Player   string   `json:"player"`
	Window   string   `json:"window"`
	Asker    string   `json:"asker"`
	Picks    []string `json:"picks"`
	Value    float64  `json:"value"`
	Target   float64  `json:"target"`
	Reached  bool     `json:"reached"`
	Gain     float64  `json:"holder_gain"`
	Margin   float64  `json:"holder_margin"`
	Accepted bool     `json:"accepted"`
}

// offerFor answers holder's decide on asker's picks for pl, the picks taken
// in order of value (by value), largest first, until they reach target.
func offerFor(d draft, pl *Player, asker string, value func(asset) float64, target float64) offerRead {
	picks := d.teamPicks(asker)
	slices.SortStableFunc(picks, func(a, b asset) int { return cmpDesc(value(a), value(b)) })
	out := offerRead{Holder: pl.Team, Player: pl.Name, Window: d.p.team(pl.Team).Window, Asker: asker, Target: target}
	var give []asset
	for _, a := range picks {
		if out.Value >= target {
			break
		}
		give = append(give, a)
		out.Value += value(a)
		out.Picks = append(out.Picks, d.p.label(a))
	}
	out.Reached = out.Value >= target
	s := sides{offer: apitypes.NFLDraftOffer{FromTeam: asker, WithTeam: pl.Team}, gives: give, gets: []asset{playerAsset(pl)}}
	v := d.decide(s)
	out.Gain, out.Margin, out.Accepted = v.gain, v.margin, v.accepted
	return out
}

// contenderOffer is gate 4's first half: 5 firsts of the neediest QB
// club's picks, by neutral value, for the contender's quarterback.
func contenderOffer(p *Pack, pl *Player) offerRead {
	d := newDraft(p, 1)
	neutral := func(a asset) float64 { return p.pickValue(p.idx.neutral, a) }
	return offerFor(d, pl, needyQBClub(p, pl.Team), neutral, contendFirsts*anchorFirstValue(p))
}

// veteranStarterQB is a club's largest league-year held quarterback when
// he is a veteran under contract; nil otherwise.
func veteranStarterQB(p *Pack, team string) *Player {
	var best *Player
	for i := range p.Players {
		if pl := &p.Players[i]; pl.Team == team && pl.Position == "QB" && (best == nil || leagueYearHeld(p, pl) > leagueYearHeld(p, best)) {
			best = pl
		}
	}
	if best == nil || best.TradeWorthBySeason == nil || leagueYearHeld(p, best) < startersOf(p, team, "QB")[0] {
		return nil
	}
	return best
}

// qbAskers are the clubs other than holder by QB need, neediest first,
// ties to the smaller held QB worth.
func qbAskers(p *Pack, holder string) []string {
	var out []string
	for _, team := range p.idx.teamOrder {
		if team != holder {
			out = append(out, team)
		}
	}
	slices.SortStableFunc(out, func(a, b string) int {
		if c := cmpDesc(p.idx.frames[a].needOf("QB"), p.idx.frames[b].needOf("QB")); c != 0 {
			return c
		}
		return cmpDesc(startersOf(p, b, "QB")[0], startersOf(p, a, "QB")[0])
	})
	return out
}

// rebuildOffer is gate 4's second half: a package worth the holder's own
// reservation plus one of its own firsts, from the neediest QB club whose
// picks reach it.
func rebuildOffer(p *Pack, pl *Player) offerRead {
	d := newDraft(p, 1)
	hf := d.frame(pl.Team)
	loss := -p.frameGain(hf, nil, []asset{playerAsset(pl)})
	target := loss + d.margin(pl.Team) + ownFirst(d, hf, pl.Team)
	value := func(a asset) float64 { return p.pickValue(hf, a) }
	var last offerRead
	for _, asker := range qbAskers(p, pl.Team) {
		last = offerFor(d, pl, asker, value, target)
		if last.Reached {
			return last
		}
	}
	return last
}

type edgeRead struct {
	Strong, Weak                 costRead
	StrongMet                    bool
	StrongNeutral, WeakNeutral   float64
	Cleared, Passed              bool
	StrongReserve, WeakReserve   float64
	StrongReceiver, WeakReceiver string
}

// edgeGate is gate 5: the top edge rusher costs the strong club at most
// half what he costs the weak one, or, when neither clears, the strong
// club's neutral-first reservation is at most half the weak club's.
func edgeGate(p *Pack) edgeRead {
	edge := topAt(p, "EDGE")
	strong, weak, met := edgeClubs(p, edge.Team)
	d := newDraft(p, 1)
	first := anchorFirstValue(p)
	out := edgeRead{Strong: tradeCost(p, edge, strong), Weak: tradeCost(p, edge, weak), StrongMet: met, StrongReceiver: strong, WeakReceiver: weak}
	out.StrongReserve = (out.Strong.Receiving - d.margin(strong)) / first
	out.WeakReserve = (out.Weak.Receiving - d.margin(weak)) / first
	switch {
	case out.Weak.Cost != nil:
		out.Cleared = true
		out.Passed = out.Strong.Cost == nil || *out.Strong.Cost <= *out.Weak.Cost/2
	case out.Strong.Cost == nil:
		out.Passed = out.WeakReserve > 0 && out.StrongReserve <= out.WeakReserve/2
	}
	return out
}

type qbPriceReads struct {
	Pack       string              `json:"pack"`
	PQB        float64             `json:"p_qb"`
	Seller     *SellerRule         `json:"seller_rule"`
	FirstMean  float64             `json:"first_mean_neutral"`
	Founder    founderReads        `json:"gate3"`
	Contenders []offerRead         `json:"gate4_contenders"`
	Rebuild    []offerRead         `json:"gate4_rebuild"`
	Edge       edgeRead            `json:"gate5"`
	Costs      map[string]costRead `json:"costs"`
	Verdicts   map[string]bool     `json:"verdicts"`
}

// TestQBPriceGates reads gates 3, 4 and 5 and the reported cases on a real
// pack. It logs the verdicts; the gates are judged in the results.
func TestQBPriceGates(t *testing.T) {
	p := realPack(t)
	reads := qbPriceReads{Pack: p.Version, PQB: p.premiumOf("QB"), Seller: p.SellerRule, FirstMean: anchorFirstValue(p),
		Costs: map[string]costRead{}, Verdicts: map[string]bool{}}
	reads.Founder = readFounderPrices(p)
	h, e := reads.Founder.Herbert.Reservation, reads.Founder.Median
	reads.Verdicts["3 Herbert"] = h >= herbertLow && h <= herbertHigh
	reads.Verdicts["3 elite"] = e >= eliteLow && e <= eliteHigh
	contendOK := true
	for _, team := range slices.Sorted(maps.Keys(contenders)) {
		r := contenderOffer(p, playerNamed(p, contenders[team]))
		reads.Contenders = append(reads.Contenders, r)
		contendOK = contendOK && !r.Accepted
	}
	reads.Verdicts["4 contenders"] = contendOK
	rebuildOK := true
	for _, team := range p.idx.teamOrder {
		if p.team(team).Window != rebuildWindow {
			continue
		}
		if qb := veteranStarterQB(p, team); qb != nil {
			r := rebuildOffer(p, qb)
			reads.Rebuild = append(reads.Rebuild, r)
			rebuildOK = rebuildOK && r.Reached && r.Accepted
		}
	}
	reads.Verdicts["4 rebuild"] = rebuildOK
	reads.Edge = edgeGate(p)
	reads.Verdicts["5"] = reads.Edge.Passed
	if herbert := playerNamed(p, "Justin Herbert"); herbert != nil {
		reads.Costs["Justin Herbert to NYJ"] = tradeCost(p, herbert, "NYJ")
		reads.Costs["Justin Herbert to the top-8 club"] = tradeCost(p, herbert, topQBClub(p, herbert.Team))
	}
	for _, name := range eliteQBs {
		pl := playerNamed(p, name)
		reads.Costs[name+" to the neediest QB club"] = tradeCost(p, pl, needyQBClub(p, pl.Team))
	}
	t.Logf("gate 3: Herbert %.2f, elite median %.2f (%v)", h, e, reads.Founder.Elite)
	for _, r := range slices.Concat(reads.Contenders, reads.Rebuild) {
		t.Logf("gate 4: %s %s (%s) from %s %v: value %.1f of %.1f, gain %.1f margin %.1f, accepted %v", r.Holder, r.Player, r.Window, r.Asker, r.Picks, r.Value, r.Target, r.Gain, r.Margin, r.Accepted)
	}
	t.Logf("gate 5: strong %s %s, weak %s %s, reservations %.2f %.2f", reads.Edge.StrongReceiver, reads.Edge.Strong.costText(), reads.Edge.WeakReceiver, reads.Edge.Weak.costText(), reads.Edge.StrongReserve, reads.Edge.WeakReserve)
	for name, c := range reads.Costs {
		t.Logf("case %s (%s to %s): neutral %.1f, holder loss %.1f, receiving %.1f, cost %s", name, c.Holder, c.Receiver, c.Neutral, c.HolderLoss, c.Receiving, c.costText())
	}
	t.Logf("verdicts %v", reads.Verdicts)
	if path := os.Getenv("NFLDRAFT_ANCHORS_OUT"); path != "" {
		writeJSON(t, path, reads)
	}
}
