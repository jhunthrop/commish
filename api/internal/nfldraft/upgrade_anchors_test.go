package nfldraft

import (
	"cmp"
	"encoding/json"
	"math"
	"os"
	"slices"
	"strconv"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// Gate 3 of the upgrade rule and its reported cases (Lane 329,
// docs/research/2026-12-10-nfl-draft-upgrade-value-preregistration.md
// section 4). Clubs are read at the draft's start from the pack alone, so
// the same file reads the engine before the rule (main) and after it.
// NFLDRAFT_ANCHORS_OUT names a JSON file the reads are written to.

const (
	anchorMaxPicks  = 8
	anchorPickYear  = 2028
	anchorTopQB     = 8
	anchorTopEdges  = 16
	anchorLowFirsts = 3.5
	anchorHiFirsts  = 6.0
	herbertFirsts   = 2.0
)

var anchorQBs = []string{"Josh Allen", "Joe Burrow", "Patrick Mahomes"}

var reportedQBs = []string{
	"Justin Herbert", "Josh Allen", "Joe Burrow", "Patrick Mahomes", "Dak Prescott", "Jordan Love",
	"Trevor Lawrence", "Lamar Jackson", "Jalen Hurts",
}

// leagueYearHeld is what a club holds of a player in the league year: his
// worth when his contract covers it, not as a void year.
func leagueYearHeld(p *Pack, pl *Player) float64 {
	for _, c := range pl.Contract {
		if c.Season == p.Seasons[0] && !c.Void {
			return tradeWorth(pl.TradeWorthBySeason, pl.WorthBySeason)[0]
		}
	}
	return 0
}

// startersOf is a club's starters at a position by league-year held worth,
// best first, padded with zeros to the starter count.
func startersOf(p *Pack, team, pos string) []float64 {
	var held []float64
	for i := range p.Players {
		if pl := &p.Players[i]; pl.Team == team && pl.Position == pos {
			held = append(held, leagueYearHeld(p, pl))
		}
	}
	for i := range p.PendingFreeAgents {
		if fa := &p.PendingFreeAgents[i]; fa.Team == team && fa.Position == pos && slices.Contains(fa.Resign.Seasons, p.Seasons[0]) {
			held = append(held, fa.Resign.Probability*tradeWorth(fa.TradeWorthBySeason, fa.WorthBySeason)[0])
		}
	}
	slices.SortFunc(held, cmpDesc)
	k := starterSlotCount(pos)
	for len(held) < k {
		held = append(held, 0)
	}
	return held[:k]
}

// starterSlotCount is the preregistration's starter count by position.
func starterSlotCount(pos string) int {
	return map[string]int{"QB": 1, "RB": 1, "WR": 3, "TE": 1, "OT": 2, "IOL": 3, "EDGE": 2, "IDL": 2,
		"LB": 2, "CB": 3, "S": 2, "K": 1, "P": 1, "LS": 1}[pos]
}

func sum(values []float64) float64 {
	total := 0.0
	for _, v := range values {
		total += v
	}
	return total
}

// needyQBClub is the club with the highest QB need at the start other than
// the holder's, ties to the smallest held QB worth.
func needyQBClub(p *Pack, holder string) string {
	best := ""
	for _, team := range p.idx.teamOrder {
		if team == holder {
			continue
		}
		if best == "" {
			best = team
			continue
		}
		a, b := p.idx.frames[team].needOf("QB"), p.idx.frames[best].needOf("QB")
		if a > b || (a == b && startersOf(p, team, "QB")[0] < startersOf(p, best, "QB")[0]) {
			best = team
		}
	}
	return best
}

// topQBClub is the club holding the 8th-best starting QB among the clubs
// other than the holder's.
func topQBClub(p *Pack, holder string) string {
	var clubs []string
	for _, team := range p.idx.teamOrder {
		if team != holder {
			clubs = append(clubs, team)
		}
	}
	slices.SortStableFunc(clubs, func(a, b string) int {
		if c := cmpDesc(startersOf(p, a, "QB")[0], startersOf(p, b, "QB")[0]); c != 0 {
			return c
		}
		return cmp.Compare(a, b)
	})
	return clubs[anchorTopQB-1]
}

// edgeClubs is gate 3c's strong and weak clubs for a top edge rusher held
// by holder, and whether a club met the strong rule.
func edgeClubs(p *Pack, holder string) (string, string, bool) {
	var all []float64
	for _, team := range p.idx.teamOrder {
		all = append(all, startersOf(p, team, "EDGE")...)
	}
	slices.SortFunc(all, cmpDesc)
	top, mid := all[anchorTopEdges-1], median(all)
	strong, weak, qualified := "", "", false
	for _, team := range p.idx.teamOrder {
		if team == holder {
			continue
		}
		pair := startersOf(p, team, "EDGE")
		isStrong := pair[1] >= top
		if isStrong && (!qualified || sum(pair) > sum(startersOf(p, strong, "EDGE"))) {
			strong, qualified = team, true
		}
		if !qualified && (strong == "" || sum(pair) > sum(startersOf(p, strong, "EDGE"))) {
			strong = team
		}
		if pair[0] < mid && (weak == "" || sum(pair) < sum(startersOf(p, weak, "EDGE"))) {
			weak = team
		}
	}
	return strong, weak, qualified
}

// weakestClub is the club with the smallest starters' total at a position
// other than the holder's (the reported cases).
func weakestClub(p *Pack, holder, pos string) string {
	best := ""
	for _, team := range p.idx.teamOrder {
		if team != holder && (best == "" || sum(startersOf(p, team, pos)) < sum(startersOf(p, best, pos))) {
			best = team
		}
	}
	return best
}

// anchorFirstValue is the mean neutral value of a 2028 first-round pick.
func anchorFirstValue(p *Pack) float64 {
	total, n := 0.0, 0
	for _, f := range p.FuturePicks {
		if f.Season == anchorPickYear && f.Round == 1 {
			total += weighted(p.idx.neutral.weights, f.SurplusBySeason)
			n++
		}
	}
	return total / float64(n)
}

// costRead is one player's trade to one receiving club.
type costRead struct {
	Player      string   `json:"player"`
	Holder      string   `json:"holder"`
	Receiver    string   `json:"receiver"`
	Neutral     float64  `json:"neutral_receiving"`
	HolderLoss  float64  `json:"holder_loss"`
	Receiving   float64  `json:"receiving_value"`
	Cost        *float64 `json:"cost_firsts"`
	Picks       []string `json:"cost_picks"`
	Reservation float64  `json:"reservation_firsts"`
}

func (c costRead) costText() string {
	if c.Cost == nil {
		return "none of 8 picks"
	}
	return strconv.FormatFloat(*c.Cost, 'f', 2, 64) + " firsts"
}

// pickTerms are each pick's value to the holder, the receiver and neutral.
type pickTerms struct {
	a                asset
	holder, recv, nv float64
}

// tradeCost is gate 3's cost: the fewest of the receiver's picks, then the
// least neutral value, that the holder's decide accepts and the receiver's
// frame gains more than its margin on; and the receiver's reservation.
func tradeCost(p *Pack, pl *Player, receiver string) costRead {
	d := newDraft(p, 1)
	holder := pl.Team
	hf, rf, nf := d.frame(holder), d.frame(receiver), p.idx.neutral
	player := []asset{playerAsset(pl)}
	first := anchorFirstValue(p)
	out := costRead{Player: pl.Name, Holder: holder, Receiver: receiver,
		Neutral: p.frameGain(nf, player, nil), HolderLoss: -p.frameGain(hf, nil, player), Receiving: p.frameGain(rf, player, nil)}
	var terms []pickTerms
	for _, a := range d.teamPicks(receiver) {
		terms = append(terms, pickTerms{a: a, holder: p.pickValue(hf, a), recv: p.pickValue(rf, a), nv: p.pickValue(nf, a)})
	}
	slices.SortFunc(terms, func(x, y pickTerms) int { return cmpDesc(x.holder, y.holder) })
	budget := out.Receiving - d.margin(receiver)
	accepts := func(chosen []pickTerms) bool {
		give := make([]asset, 0, len(chosen))
		for _, c := range chosen {
			give = append(give, c.a)
		}
		s := sides{offer: apitypes.NFLDraftOffer{FromTeam: receiver, WithTeam: holder}, gives: give, gets: player}
		return d.decide(s).accepted && p.frameGain(rf, player, give) > d.margin(receiver)
	}
	needHolder := d.margin(holder) + out.HolderLoss
	var best []pickTerms
	bestN := math.Inf(1)
	for k := 1; k <= min(anchorMaxPicks, len(terms)) && best == nil; k++ {
		var walk func(start int, chosen []pickTerms, h, g, n float64)
		walk = func(start int, chosen []pickTerms, h, g, n float64) {
			if len(chosen) == k {
				if h > needHolder && g < budget && n < bestN && accepts(chosen) {
					best, bestN = slices.Clone(chosen), n
				}
				return
			}
			for i := start; i < len(terms); i++ {
				upper := h
				for j := i; j < len(terms) && j < i+k-len(chosen); j++ {
					upper += terms[j].holder
				}
				if upper <= needHolder {
					return
				}
				c := terms[i]
				walk(i+1, append(chosen, c), h+c.holder, g+c.recv, n+c.nv)
			}
		}
		walk(0, nil, 0, 0, 0)
	}
	if best != nil {
		cost := bestN / first
		out.Cost = &cost
		for _, c := range best {
			out.Picks = append(out.Picks, p.label(c.a))
		}
	}
	out.Reservation = reservation(terms, budget) / first
	return out
}

// reservation is the most neutral value of up to 8 picks whose value to
// the receiver stays within its budget.
func reservation(terms []pickTerms, budget float64) float64 {
	best := 0.0
	var walk func(start, count int, g, n float64)
	walk = func(start, count int, g, n float64) {
		if g < budget && n > best {
			best = n
		}
		if count == anchorMaxPicks {
			return
		}
		for i := start; i < len(terms); i++ {
			walk(i+1, count+1, g+terms[i].recv, n+terms[i].nv)
		}
	}
	walk(0, 0, 0, 0)
	return best
}

func playerNamed(p *Pack, name string) *Player {
	for i := range p.Players {
		if p.Players[i].Name == name {
			return &p.Players[i]
		}
	}
	return nil
}

// topAt is the player with the largest league-year worth at a position.
func topAt(p *Pack, pos string) *Player {
	var best *Player
	for i := range p.Players {
		if pl := &p.Players[i]; pl.Position == pos && (best == nil || leagueYearHeld(p, pl) > leagueYearHeld(p, best)) {
			best = pl
		}
	}
	return best
}

type anchorReads struct {
	Pack      string              `json:"pack"`
	FirstMean float64             `json:"first_mean_neutral"`
	Gate3a    []costRead          `json:"gate3a"`
	Gate3b    []costRead          `json:"gate3b"`
	Gate3c    []costRead          `json:"gate3c"`
	StrongMet bool                `json:"strong_rule_met"`
	Verdicts  map[string]bool     `json:"verdicts"`
	Cases     map[string]costRead `json:"cases"`
}

// TestUpgradeAnchors reads gate 3 and the reported cases on a real pack.
// It logs the verdicts; the gate is judged in the results.
func TestUpgradeAnchors(t *testing.T) {
	p := realPack(t)
	reads := anchorReads{Pack: p.Version, FirstMean: anchorFirstValue(p), Verdicts: map[string]bool{}, Cases: map[string]costRead{}}
	var costs []float64
	for _, name := range anchorQBs {
		pl := playerNamed(p, name)
		a := tradeCost(p, pl, needyQBClub(p, pl.Team))
		reads.Gate3a = append(reads.Gate3a, a)
		b := tradeCost(p, pl, topQBClub(p, pl.Team))
		reads.Gate3b = append(reads.Gate3b, b)
		cost := math.Inf(1)
		if a.Cost != nil {
			cost = *a.Cost
		}
		costs = append(costs, cost)
		reads.Verdicts["3b "+name] = b.Cost == nil || (a.Cost != nil && *b.Cost >= 2**a.Cost)
	}
	mid := median(costs)
	reads.Verdicts["3a"] = mid >= anchorLowFirsts && mid <= anchorHiFirsts
	edge := topAt(p, "EDGE")
	strong, weak, met := edgeClubs(p, edge.Team)
	reads.StrongMet = met
	s, w := tradeCost(p, edge, strong), tradeCost(p, edge, weak)
	reads.Gate3c = []costRead{s, w}
	reads.Verdicts["3c"] = w.Cost != nil && (s.Cost == nil || *s.Cost <= *w.Cost/2)
	for _, name := range reportedQBs {
		pl := playerNamed(p, name)
		if pl == nil {
			continue
		}
		reads.Cases[name] = tradeCost(p, pl, needyQBClub(p, pl.Team))
	}
	if herbert := playerNamed(p, "Justin Herbert"); herbert != nil {
		jets := tradeCost(p, herbert, "NYJ")
		reads.Cases["Justin Herbert to NYJ"] = jets
		reads.Cases["Justin Herbert to the top-8 club"] = tradeCost(p, herbert, topQBClub(p, herbert.Team))
		// Gate 3d (Lane 332): at least 2 firsts, or none while the Jets
		// would give 2 firsts and the Chargers ask more.
		reads.Verdicts["3d"] = (jets.Cost != nil && *jets.Cost >= herbertFirsts) ||
			(jets.Cost == nil && jets.Reservation >= herbertFirsts)
	}
	for _, pos := range []string{"EDGE", "WR", "CB"} {
		pl := topAt(p, pos)
		reads.Cases[pl.Name+" ("+pos+")"] = tradeCost(p, pl, weakestClub(p, pl.Team, pos))
	}
	for _, group := range [][]costRead{reads.Gate3a, reads.Gate3b, reads.Gate3c} {
		for _, c := range group {
			t.Logf("%s %s to %s: neutral %.1f, holder loss %.1f, receiving %.1f, cost %s %v, reservation %.2f firsts",
				c.Player, c.Holder, c.Receiver, c.Neutral, c.HolderLoss, c.Receiving, c.costText(), c.Picks, c.Reservation)
		}
	}
	for name, c := range reads.Cases {
		t.Logf("case %s (%s to %s): neutral %.1f, cost %s, reservation %.2f", name, c.Holder, c.Receiver, c.Neutral, c.costText(), c.Reservation)
	}
	t.Logf("verdicts %v (strong edge rule met %v), 2028 first %.2f", reads.Verdicts, met, reads.FirstMean)
	if path := os.Getenv("NFLDRAFT_ANCHORS_OUT"); path != "" {
		raw, err := json.MarshalIndent(reads, "", "  ")
		if err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, raw, 0o600); err != nil {
			t.Fatal(err)
		}
	}
}
