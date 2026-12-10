package nfldraft

import (
	"encoding/json"
	"os"
	"slices"
	"testing"
)

// Gate 6 of the contract worth round (Lane 332,
// docs/research/2026-12-10-nfl-draft-contract-worth-preregistration.md
// section 6) on a real pack: no veteran's neutral receiving value is below
// minus his remaining cap, and Herbert's is positive. NFLDRAFT_SANITY_OUT
// names a JSON file the top 20 and bottom 10 are written to.

const (
	sanityTop    = 20
	sanityBottom = 10
)

type neutralRead struct {
	Name      string  `json:"name"`
	Team      string  `json:"team"`
	Position  string  `json:"position"`
	Neutral   float64 `json:"neutral"`
	Remaining float64 `json:"remaining_cap"`
}

// remainingCap is a player's cap numbers over the horizon, in points.
func remainingCap(p *Pack, pl *Player) float64 {
	total := 0.0
	for _, c := range pl.Contract {
		if s := c.Season - p.Seasons[0]; s >= 0 && s < len(p.Seasons) {
			total += float64(c.CapNumber) * pointsPerDollar
		}
	}
	return total
}

func TestVeteranNeutralValuesAreSane(t *testing.T) {
	p := realPack(t)
	var reads []neutralRead
	for i := range p.Players {
		pl := &p.Players[i]
		if pl.TradeWorthBySeason == nil {
			continue
		}
		r := neutralRead{Name: pl.Name, Team: pl.Team, Position: pl.Position,
			Neutral: p.frameGain(p.idx.neutral, []asset{playerAsset(pl)}, nil), Remaining: remainingCap(p, pl)}
		if r.Neutral < -r.Remaining-1e-9 {
			t.Errorf("%s (%s): neutral %.1f below minus his remaining cap %.1f", r.Name, r.Team, r.Neutral, r.Remaining)
		}
		reads = append(reads, r)
	}
	if len(reads) == 0 {
		t.Fatal("the pack carries no veteran's trade worth")
	}
	slices.SortStableFunc(reads, func(a, b neutralRead) int { return cmpDesc(a.Neutral, b.Neutral) })
	if herbert := playerNamed(p, "Justin Herbert"); herbert != nil {
		v := p.frameGain(p.idx.neutral, []asset{playerAsset(herbert)}, nil)
		t.Logf("Herbert's neutral value %.1f", v)
		if v <= 0 {
			t.Errorf("Herbert's neutral value is %.1f, want positive", v)
		}
	}
	top, bottom := reads[:min(sanityTop, len(reads))], reads[max(0, len(reads)-sanityBottom):]
	for _, r := range top {
		t.Logf("top: %s %s %s %.1f", r.Name, r.Team, r.Position, r.Neutral)
	}
	for _, r := range bottom {
		t.Logf("bottom: %s %s %s %.1f (remaining cap %.1f)", r.Name, r.Team, r.Position, r.Neutral, r.Remaining)
	}
	if path := os.Getenv("NFLDRAFT_SANITY_OUT"); path != "" {
		raw, err := json.MarshalIndent(map[string][]neutralRead{"top": top, "bottom": bottom}, "", "  ")
		if err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, raw, 0o600); err != nil {
			t.Fatal(err)
		}
	}
}
