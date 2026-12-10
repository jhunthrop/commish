package nfldraft

import (
	"fmt"
	"maps"
	"slices"
	"sort"
	"strings"
)

// Trade value is the upgrade over the starters (contracts §2, amended by
// Lanes 329, 332 and 333; research/draftsim/value/frame.py and upgrade.py
// are the reference): a player's on-field value to a club is the change in
// its starters' total trade worth at his position when he joins or leaves,
// the same function both ways. The pack's position_premium multiplies each
// holding in its veteran seasons before the starters are summed (Lane 333),
// and a rebuild club reads an old veteran it sends by the seller rule.

// starterSlots is how many starters a club fields at each position.
var starterSlots = map[string]int{
	"QB": 1, "RB": 1, "WR": 3, "TE": 1, "OT": 2, "IOL": 3, "EDGE": 2, "IDL": 2,
	"LB": 2, "CB": 3, "S": 2, "K": 1, "P": 1, "LS": 1,
}

// medianPrefix marks the neutral club's league-median starters.
const medianPrefix = "median:"

// clubHoldings is what a club holds by position: each player's held worth
// by horizon season, premium-scaled, by player id. Never changed once built: a session's
// moves build a new map for each position they touch.
type clubHoldings map[string]map[string][]float64

// premiumOf is p[pos], the multiplier on worth at the position; 1 when the
// pack carries none.
func (p *Pack) premiumOf(pos string) float64 {
	if r, ok := p.PositionPremium[pos]; ok {
		return r
	}
	return 1
}

// freeAgencyShare is the share of a draft-year cap number a club saves by
// sending a player; 1 when the pack carries none.
func (p *Pack) freeAgencyShare() float64 {
	if p.FreeAgencyShare == nil {
		return 1
	}
	return *p.FreeAgencyShare
}

// tradeWorth is the worth the trade valuation reads: a veteran's
// contract-blended worth, else his model worth (Lane 332).
func tradeWorth(trade, model []float64) []float64 {
	if trade != nil {
		return trade
	}
	return model
}

// premiumWorth is a player's trade worth with p[pos] in his veteran seasons
// (Lane 333): none without trade worth, every season without flags.
func (p *Pack) premiumWorth(pos string, trade, model []float64, veteran []bool) []float64 {
	worth := tradeWorth(trade, model)
	if trade == nil {
		return worth
	}
	rate := p.premiumOf(pos)
	out := make([]float64, len(worth))
	for s, w := range worth {
		out[s] = w
		if veteran == nil || veteran[s] {
			out[s] = rate * w
		}
	}
	return out
}

func (p *Pack) playerWorth(pl *Player) []float64 {
	return p.premiumWorth(pl.Position, pl.TradeWorthBySeason, pl.WorthBySeason, pl.VeteranBySeason)
}

// sentWorth is a player a club sends as its frame reads him: past the first
// season times the seller rule's discount when the frame is a rebuild
// club's and he is a veteran old enough (Lane 333).
func sentWorth(f frame, pl *Player, worth []float64) []float64 {
	if !sellerReads(f, pl) {
		return worth
	}
	out := slices.Clone(worth)
	for s := 1; s < len(out); s++ {
		out[s] *= f.seller.RebuildDiscount
	}
	return out
}

// sellerReads is whether the frame's seller rule reads pl: a rebuild club's
// frame and a veteran at least the rule's age.
func sellerReads(f frame, pl *Player) bool {
	return f.seller != nil && pl.TradeWorthBySeason != nil && pl.Age >= f.seller.RebuildAge
}

// heldIn is the worth a club holds of a player in each of the first n
// seasons: all of it in a season his contract covers (a void year does
// not), his re-sign chance's share in a season his re-signing counts in,
// none otherwise.
func (p *Pack) heldIn(worth []float64, contract []ContractYear, resign *Resign, n int) []float64 {
	out := make([]float64, n)
	for s := range out {
		season := p.Seasons[s]
		share := 0.0
		switch {
		case slices.ContainsFunc(contract, func(c ContractYear) bool { return c.Season == season && !c.Void }):
			share = 1
		case resign != nil && slices.Contains(resign.Seasons, season):
			share = resign.Probability
		}
		out[s] = worth[s] * share
	}
	return out
}

func (p *Pack) heldOver(pl *Player) []float64 {
	return p.heldIn(p.playerWorth(pl), pl.Contract, pl.Resign, len(p.Seasons))
}

// buildClubs is every club's holdings at the draft's start: its players and
// its pending free agents.
func buildClubs(p *Pack) map[string]clubHoldings {
	out := make(map[string]clubHoldings, len(p.Teams))
	add := func(team, pos, id string, held []float64) {
		if out[team] == nil {
			out[team] = clubHoldings{}
		}
		if out[team][pos] == nil {
			out[team][pos] = map[string][]float64{}
		}
		out[team][pos][id] = held
	}
	for i := range p.Players {
		pl := &p.Players[i]
		add(pl.Team, pl.Position, pl.PlayerID, p.heldOver(pl))
	}
	for i := range p.PendingFreeAgents {
		fa := &p.PendingFreeAgents[i]
		worth := p.premiumWorth(fa.Position, fa.TradeWorthBySeason, fa.WorthBySeason, nil)
		add(fa.Team, fa.Position, fa.PlayerID, p.heldIn(worth, nil, &fa.Resign, len(p.Seasons)))
	}
	return out
}

// medianClub is the neutral frame's club: at every position and season,
// starter slot i holds the median over the clubs of each club's i-th
// largest holding (0 when it holds fewer).
func medianClub(p *Pack, clubs map[string]clubHoldings) clubHoldings {
	n := len(p.Seasons)
	out := clubHoldings{}
	for _, pos := range draftPositions {
		k := starterSlots[pos]
		slots := make([][]float64, k)
		for i := range slots {
			slots[i] = make([]float64, n)
		}
		for s := range n {
			ranked := make([][]float64, 0, len(p.Teams))
			for _, t := range p.Teams {
				column := make([]float64, 0, k)
				for _, v := range clubs[t.Team][pos] {
					column = append(column, v[s])
				}
				slices.SortFunc(column, cmpDesc)
				for len(column) < k {
					column = append(column, 0)
				}
				ranked = append(ranked, column)
			}
			for i := range k {
				at := make([]float64, len(ranked))
				for c, column := range ranked {
					at[c] = column[i]
				}
				slots[i][s] = median(at)
			}
		}
		out[pos] = map[string][]float64{}
		for i, v := range slots {
			out[pos][fmt.Sprintf("%s%s:%d", medianPrefix, pos, i+1)] = v
		}
	}
	return out
}

// median is the middle value, the mean of the two middle ones for an even count.
func median(values []float64) float64 {
	sorted := slices.Clone(values)
	sort.Float64s(sorted)
	n := len(sorted)
	if n == 0 {
		return 0
	}
	if n%2 == 1 {
		return sorted[n/2]
	}
	return (sorted[n/2-1] + sorted[n/2]) / 2
}

// clubOf is a club's holdings as the session stands: the start's, less the
// players traded away, plus those traded in and every prospect it drafted.
func (d draft) clubOf(team string) clubHoldings {
	base := d.p.idx.clubs[team]
	var out clubHoldings
	copied := map[string]bool{}
	touch := func(pos string) map[string][]float64 {
		if out == nil {
			out = maps.Clone(base)
			if out == nil {
				out = clubHoldings{}
			}
		}
		if !copied[pos] {
			copied[pos] = true
			out[pos] = maps.Clone(base[pos])
			if out[pos] == nil {
				out[pos] = map[string][]float64{}
			}
		}
		return out[pos]
	}
	for id, now := range d.st.PlayerTeam {
		if strings.HasPrefix(id, prospectPrefix) {
			continue
		}
		pl, ok := d.p.idx.players[id]
		if !ok || (now == team) == (pl.Team == team) {
			continue
		}
		if now == team {
			moved, _ := d.player(id)
			touch(pl.Position)[id] = d.p.heldOver(moved)
			continue
		}
		delete(touch(pl.Position), id)
	}
	for _, dr := range d.st.Drafted {
		key := prospectPrefix + dr.ProspectID
		if d.st.PlayerTeam[key] != team {
			continue
		}
		pl := d.p.draftedPlayer(d.p.idx.prospects[dr.ProspectID], team, dr.Overall)
		touch(pl.Position)[key] = d.p.heldOver(&pl)
	}
	if out == nil {
		return base
	}
	return out
}

// startersTotal is the sum of a position's starter slots' largest values.
func startersTotal(values []float64, pos string) float64 {
	sorted := slices.Clone(values)
	slices.SortFunc(sorted, cmpDesc)
	total := 0.0
	for _, v := range sorted[:min(starterSlots[pos], len(sorted))] {
		total += v
	}
	return total
}

// onField is what a player adds to a club's holdings: his premium-scaled
// trade worth in each season his contract covers that is not a void year.
func (p *Pack) onField(pl *Player) []float64 {
	return p.heldIn(p.playerWorth(pl), pl.Contract, nil, len(p.Seasons))
}

// onFieldGain is a club's on-field gain from a trade's players: at each
// position they play, the premium-scaled starters' total after the trade
// less before, season weighted. A player sent counts at his contract
// seasons only (his re-sign seasons are his rights, resignValue), read by
// the frame's seller rule, added first when the club does not hold him
// (the neutral club), so a single player's gain is his upgrade over the
// club without him, either way.
func (p *Pack) onFieldGain(f frame, receives, sends []*Player) float64 {
	positions := map[string]bool{}
	for _, pl := range slices.Concat(receives, sends) {
		positions[pl.Position] = true
	}
	total := 0.0
	for _, pos := range slices.Sorted(maps.Keys(positions)) {
		before := maps.Clone(f.club[pos])
		if before == nil {
			before = map[string][]float64{}
		}
		gone := map[string]bool{}
		for _, pl := range sends {
			if pl.Position != pos {
				continue
			}
			before[pl.PlayerID] = sentWorth(f, pl, p.onField(pl))
			gone[pl.PlayerID] = true
		}
		var after [][]float64
		for id, v := range before {
			if !gone[id] {
				after = append(after, v)
			}
		}
		for _, pl := range receives {
			if pl.Position == pos {
				after = append(after, p.onField(pl))
			}
		}
		for s, w := range f.weights {
			total += w * (startersTotal(column(after, s), pos) - startersTotal(column(slices.Collect(maps.Values(before)), s), pos))
		}
	}
	return total
}

// column is every holding's value in season s.
func column(holdings [][]float64, s int) []float64 {
	out := make([]float64, len(holdings))
	for i, v := range holdings {
		out[i] = v[s]
	}
	return out
}

// upgradeIn is a player's upgrade to a club in season s with worth w: the
// starters' total with him less without him, the club read without him.
func (p *Pack) upgradeIn(f frame, pl *Player, s int, w float64) float64 {
	var others []float64
	for id, v := range f.club[pl.Position] {
		if id != pl.PlayerID {
			others = append(others, v[s])
		}
	}
	return startersTotal(append(slices.Clone(others), w), pl.Position) - startersTotal(others, pl.Position)
}
