package nfldraft

import (
	"encoding/json"
	"math"
	"os"
	"slices"
	"strconv"
	"testing"
)

// The veteran quarterback premium (Lane 328,
// docs/research/2026-12-10-nfl-draft-qb-premium-preregistration.md): the
// pack's qb_veteran_premium multiplies a veteran quarterback's worth in
// every frame and in his re-sign value, and nothing else.

func premiumPack(q *float64) *Pack {
	return &Pack{Seasons: []int{2027, 2028}, QBVeteranPremium: q}
}

func ptr(x float64) *float64 { return &x }

func TestWorthScaleOnlyForVeteranQuarterbacks(t *testing.T) {
	p := premiumPack(ptr(2))
	cases := []struct {
		pl   Player
		want float64
	}{
		{Player{Position: "QB", Veteran: true}, 2},
		{Player{Position: "QB"}, 1},
		{Player{Position: "WR", Veteran: true}, 1},
	}
	for _, c := range cases {
		if got := p.worthScale(&c.pl); got != c.want {
			t.Errorf("%s veteran %v: scale %v, want %v", c.pl.Position, c.pl.Veteran, got, c.want)
		}
	}
	if got := premiumPack(nil).worthScale(&Player{Position: "QB", Veteran: true}); got != 1 {
		t.Errorf("a pack without the premium scales by %v, want 1", got)
	}
}

func TestPremiumMultipliesWorthNotCost(t *testing.T) {
	f := frame{weights: []float64{1, 0.5}, need: map[string]float64{}}
	pl := Player{Position: "QB", Veteran: true, WorthBySeason: []float64{40, 40},
		Contract: []ContractYear{{Season: 2027, CapNumber: 50e6}, {Season: 2028, CapNumber: 50e6}}}
	base := premiumPack(nil).playerValue(f, &pl, true)
	scaled := premiumPack(ptr(2)).playerValue(f, &pl, true)
	// 1 x (40 - 50) + 0.5 x (40 - 50) = -15; with 2: 1 x 30 + 0.5 x 30 = 45.
	if math.Abs(base+15) > 1e-9 || math.Abs(scaled-45) > 1e-9 {
		t.Errorf("value %v then %v, want -15 then 45", base, scaled)
	}
}

func TestPremiumReachesResignValue(t *testing.T) {
	f := frame{weights: []float64{1, 1}, need: map[string]float64{}}
	pl := Player{Position: "QB", Veteran: true, WorthBySeason: []float64{30, 30},
		Resign: &Resign{Probability: 0.5, ExpectedAPY: 40e6, Seasons: []int{2028}}}
	if got := premiumPack(nil).resignValue(f, &pl); got != 0 {
		t.Errorf("worth under the new deal adds %v, want 0", got)
	}
	// 0.5 x (2 x 30 - 40) = 10.
	if got := premiumPack(ptr(2)).resignValue(f, &pl); math.Abs(got-10) > 1e-9 {
		t.Errorf("re-sign value %v, want 10", got)
	}
}

func TestPremiumFieldsReadAbsentAsBefore(t *testing.T) {
	var p Pack
	if err := json.Unmarshal([]byte(`{"players":[{"player_id":"a","position":"QB"}]}`), &p); err != nil {
		t.Fatal(err)
	}
	if p.QBVeteranPremium != nil || p.Players[0].Veteran {
		t.Errorf("absent fields read premium %v, veteran %v", p.QBVeteranPremium, p.Players[0].Veteran)
	}
}

// --- the real pack: gates 2 and 3 ---

// premiumCases are the brief's quarterbacks, by name.
var premiumCases = []string{
	"Justin Herbert", "Josh Allen", "Joe Burrow", "Patrick Mahomes", "Lamar Jackson", "Jalen Hurts",
	"Dak Prescott", "Jordan Love", "Trevor Lawrence", "C.J. Stroud", "Kyler Murray", "Malik Willis",
}

// firstRoundQBHistory is 47 first-round quarterbacks in the 15 drafts 2012
// to 2026 (research.nfl_draft_outcomes on dev), held to the need gate's
// tolerance.
const firstRoundQBHistory = 47.0 / 15

// diagnosticPremium is a premium to read the cases at besides the pack's,
// from NFLDRAFT_QB_PREMIUM_DIAGNOSTIC (not shipped; 0 when unset).
func diagnosticPremium(t *testing.T) float64 {
	t.Helper()
	raw := os.Getenv("NFLDRAFT_QB_PREMIUM_DIAGNOSTIC")
	if raw == "" {
		return 0
	}
	q, err := strconv.ParseFloat(raw, 64)
	if err != nil {
		t.Fatal(err)
	}
	return q
}

func withPremium(p *Pack, q float64) *Pack {
	out := *p
	out.QBVeteranPremium = &q
	return &out
}

func firstRoundQBs(p *Pack) float64 {
	total := 0
	for i := range gradeRuns {
		for _, dr := range computerDraft(p, p.rounds(), i).st.Drafted {
			if p.Order.Picks[dr.Overall-1].Round == 1 && p.idx.prospects[dr.ProspectID].Position == "QB" {
				total++
			}
		}
	}
	return float64(total) / gradeRuns
}

// TestFirstRoundQuarterbacksWithPremium is gate 2: with the pack's premium
// the computer's first-round quarterbacks stay within the need gate's
// tolerance of history.
func TestFirstRoundQuarterbacksWithPremium(t *testing.T) {
	p := livePack(t)
	reads := map[string]*Pack{"premium 1": withPremium(p, 1), "pack": p}
	if q := diagnosticPremium(t); q > 0 {
		reads["diagnostic "+strconv.FormatFloat(q, 'f', 3, 64)] = withPremium(p, q)
	}
	low, high := firstRoundQBHistory*(1-positionTolerance), firstRoundQBHistory*(1+positionTolerance)
	for name, read := range reads {
		got := firstRoundQBs(read)
		t.Logf("%s: %.3f first-round quarterbacks a draft (history %.3f, gate %.2f to %.2f)", name, got, firstRoundQBHistory, low, high)
		if name == "pack" && (got < low || got > high) {
			t.Errorf("%.3f first-round quarterbacks a draft, want %.2f to %.2f", got, low, high)
		}
	}
}

// receiverFor is the club holding the earliest pick of the draft other
// than the player's own.
func receiverFor(p *Pack, team string) string {
	for _, pick := range p.Order.Picks {
		if pick.OwnerTeam != team {
			return pick.OwnerTeam
		}
	}
	return ""
}

// cheapestEven is the smallest set of picks, then the least neutral value,
// whose neutral value covers need; nil and false when none of up to
// maxCostPicks does.
const maxCostPicks = 8

func cheapestEven(values []float64, need float64) ([]int, bool) {
	if need <= 0 {
		return nil, true
	}
	order := make([]int, len(values))
	for i := range order {
		order[i] = i
	}
	slices.SortFunc(order, func(a, b int) int { return cmpDesc(values[a], values[b]) })
	for k := 1; k <= min(maxCostPicks, len(order)); k++ {
		var best []int
		bestSum := math.Inf(1)
		var walk func(start int, chosen []int, sum float64)
		walk = func(start int, chosen []int, sum float64) {
			if len(chosen) == k {
				if sum >= need && sum < bestSum {
					best, bestSum = slices.Clone(chosen), sum
				}
				return
			}
			for i := start; i < len(order); i++ {
				remaining := k - len(chosen) - 1
				upper := sum + values[order[i]]
				for j := i + 1; j < len(order) && j <= i+remaining; j++ {
					upper += values[order[j]]
				}
				if upper < need {
					return // sorted best first: no later start reaches need
				}
				walk(i+1, append(chosen, order[i]), sum+values[order[i]])
			}
		}
		walk(0, nil, 0)
		if best != nil {
			return best, true
		}
	}
	return nil, false
}

// caseRead is one quarterback's worth, neutral receiving value and cost in
// the receiver's picks under one premium.
func caseRead(t *testing.T, p *Pack, pl *Player) string {
	t.Helper()
	d := newDraft(p, 1)
	neutral := p.idx.neutral
	weighted := weighted(neutral.weights, pl.WorthBySeason) * p.worthScale(pl)
	receiving := p.playerValue(neutral, pl, true)
	club := receiverFor(p, pl.Team)
	picks := d.teamPicks(club)
	values := make([]float64, len(picks))
	for i, a := range picks {
		values[i] = p.assetValue(neutral, a, true)
	}
	need := -p.frameGain(neutral, nil, []asset{playerAsset(pl)})
	chosen, ok := cheapestEven(values, need)
	cost := "none of up to 8 picks"
	if ok {
		labels := make([]string, 0, len(chosen))
		var give []asset
		firsts := 0
		for _, i := range chosen {
			labels = append(labels, p.label(picks[i]))
			give = append(give, picks[i])
			if roundOf(p, picks[i]) == 1 {
				firsts++
			}
		}
		if gain := p.frameGain(neutral, give, []asset{playerAsset(pl)}); gain < -1e-9 {
			t.Errorf("%s: the chosen picks leave his club %.2f short", pl.Name, gain)
		}
		cost = strconv.Itoa(len(chosen)) + " picks (" + strconv.Itoa(firsts) + " firsts) " + jsonText(labels)
	}
	cost += ", loss in 2028 firsts " + num(need/meanFirstValue(p))
	return "worth 2027 " + num(pl.WorthBySeason[0]*p.worthScale(pl)) + ", weighted " + num(weighted) +
		", neutral receiving " + num(receiving) + ", holding club's neutral loss " + num(need) + ", cost from " + club + ": " + cost
}

// roundOf is a pick asset's round.
func roundOf(p *Pack, a asset) int {
	if a.future != nil {
		return a.future.Round
	}
	return p.Order.Picks[a.overall-1].Round
}

func num(x float64) string { return strconv.FormatFloat(x, 'f', 1, 64) }

func jsonText(v any) string {
	raw, err := json.Marshal(v)
	if err != nil {
		return err.Error()
	}
	return string(raw)
}

// TestQuarterbackPremiumCases is gate 3: each case's worth, neutral value
// and cost in picks with the premium at 1, at the pack's and at the
// diagnostic premium when given.
func TestQuarterbackPremiumCases(t *testing.T) {
	p := realPack(t)
	shipped := 1.0
	if p.QBVeteranPremium != nil {
		shipped = *p.QBVeteranPremium
	}
	premiums := []float64{1, shipped}
	if q := diagnosticPremium(t); q > 0 {
		premiums = append(premiums, q)
	}
	for _, name := range premiumCases {
		i := slices.IndexFunc(p.Players, func(pl Player) bool { return pl.Name == name })
		if i < 0 {
			t.Logf("%s: not under contract in pack %s", name, p.Version)
			continue
		}
		base := &p.Players[i]
		t.Logf("%s (%s, veteran %v, age %.1f)", name, base.Team, base.Veteran, base.Age)
		for _, q := range premiums {
			read := withPremium(p, q)
			t.Logf("  premium %.3f: %s", q, caseRead(t, read, &read.Players[i]))
		}
	}
}
