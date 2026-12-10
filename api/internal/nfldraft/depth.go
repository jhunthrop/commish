package nfldraft

import (
	"cmp"
	"slices"
)

// starterSlots is how many starters a club fields at each position, the
// depth the holding club's on-field loss reads (contracts §2, amended by
// Lane 322).
var starterSlots = map[string]int{
	"QB": 1, "RB": 1, "WR": 3, "TE": 1, "OT": 2, "IOL": 3, "EDGE": 2, "IDL": 2,
	"LB": 2, "CB": 3, "S": 2, "K": 1, "P": 1, "LS": 1,
}

// buildDepth is, for every starter in the pack, the worth by season of the
// man behind him: his club's best player at the position past its starter
// slots (zeros when it has none). Starters are a club's best by league-year
// worth, ties by player id.
func buildDepth(p *Pack) map[string][]float64 {
	byGroup := map[[2]string][]*Player{}
	for i := range p.Players {
		pl := &p.Players[i]
		key := [2]string{pl.Team, pl.Position}
		byGroup[key] = append(byGroup[key], pl)
	}
	out := map[string][]float64{}
	for key, group := range byGroup {
		slices.SortStableFunc(group, func(a, b *Player) int {
			if c := cmpDesc(a.WorthBySeason[0], b.WorthBySeason[0]); c != 0 {
				return c
			}
			return cmp.Compare(a.PlayerID, b.PlayerID)
		})
		slots := starterSlots[key[1]]
		backup := make([]float64, len(p.Seasons))
		if len(group) > slots {
			backup = group[slots].WorthBySeason
		}
		for _, pl := range group[:min(slots, len(group))] {
			out[pl.PlayerID] = backup
		}
	}
	return out
}

// onFieldLoss is what a club holding a starter loses on the field without
// him: in each season of his contract, his worth over the man behind him,
// times the season's weight and the need at his position, at least medium
// (1.0): the pack's need already counts him, so a club that starts him reads
// low there, and without him it would not. It ignores his cap number: a
// club does not turn cap room into a starter at par (contracts §2, Lane
// 322). False when the player is no starter or has moved in the session.
func (p *Pack) onFieldLoss(f frame, pl *Player) (float64, bool) {
	backup, starter := p.idx.depth[pl.PlayerID]
	base, inPack := p.idx.players[pl.PlayerID]
	if !starter || !inPack || base.Team != pl.Team {
		return 0, false
	}
	need := max(needMedium, f.needOf(pl.Position))
	total := 0.0
	for _, c := range pl.Contract {
		s := c.Season - p.Seasons[0]
		if s < 0 || s >= len(f.weights) {
			continue
		}
		total += f.weights[s] * need * max(0, pl.WorthBySeason[s]-backup[s])
	}
	return total, true
}
