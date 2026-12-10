package nfldraft

import (
	"slices"
	"testing"
)

// Gate 6 of worth in wins (Lane 331,
// docs/research/2026-12-10-nfl-draft-wins-worth-preregistration.md section
// 3): on a real pack, the league year's top ten players by worth are mostly
// quarterbacks and edge rushers, and no specialist is in the top hundred.

const (
	scaleTop          = 10
	scaleTopPremium   = 6
	scaleSpecialistsN = 100
)

func TestWorthScaleSanity(t *testing.T) {
	p := realPack(t)
	ranked := make([]*Player, 0, len(p.Players))
	for i := range p.Players {
		ranked = append(ranked, &p.Players[i])
	}
	slices.SortStableFunc(ranked, func(a, b *Player) int { return cmpDesc(a.WorthBySeason[0], b.WorthBySeason[0]) })
	premium := 0
	for i, pl := range ranked[:scaleTop] {
		t.Logf("%d. %s (%s, %s) %.1f", i+1, pl.Name, pl.Position, pl.Team, pl.WorthBySeason[0])
		if pl.Position == "QB" || pl.Position == "EDGE" {
			premium++
		}
	}
	if premium < scaleTopPremium {
		t.Errorf("%d of the top %d by worth are QBs or edge rushers, want at least %d", premium, scaleTop, scaleTopPremium)
	}
	for i, pl := range ranked[:min(scaleSpecialistsN, len(ranked))] {
		if pl.Position == "K" || pl.Position == "P" || pl.Position == "LS" {
			t.Errorf("%s (%s) is No. %d by worth; no specialist belongs in the top %d", pl.Name, pl.Position, i+1, scaleSpecialistsN)
		}
	}
}
