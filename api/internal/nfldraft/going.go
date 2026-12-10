package nfldraft

import "slices"

// The going rate (Lane 333 amendment A3, a founder ruling after the gates
// were read; research/draftsim/value/going.py is the reference): a player's
// neutral value is what a club that needs him pays, the mean of his
// receiving value over the goingRateClubs clubs it is largest for, his own
// excluded, each club read at its start-of-draft holdings in the neutral
// season weights. Picks keep their neutral value. One number is the trade
// screen's points, the neutral balance and neutralShort.

// goingRateClubs is how many clubs a going rate averages over.
const goingRateClubs = 5

// goingRateIn is pl's going rate against clubs in weights.
func (p *Pack) goingRateIn(clubs map[string]clubHoldings, teams []string, weights []float64, pl *Player) float64 {
	values := make([]float64, 0, len(teams))
	for _, team := range teams {
		if team == pl.Team {
			continue
		}
		values = append(values, p.playerValue(frame{weights: weights, club: clubs[team]}, pl, true))
	}
	if len(values) == 0 {
		return 0
	}
	slices.SortFunc(values, cmpDesc)
	top := values[:min(goingRateClubs, len(values))]
	total := 0.0
	for _, v := range top {
		total += v
	}
	return total / float64(len(top))
}

// goingRates is every pack player's going rate, built once at load.
func goingRates(p *Pack, ix *index) map[string]float64 {
	out := make(map[string]float64, len(p.Players))
	for i := range p.Players {
		pl := &p.Players[i]
		out[pl.PlayerID] = p.goingRateIn(ix.clubs, ix.teamOrder, ix.neutral.weights, pl)
	}
	return out
}

// goingRate is a player's going rate: the pack's, or for a prospect drafted
// in the session, read against the start-of-draft clubs.
func (p *Pack) goingRate(pl *Player) float64 {
	if v, ok := p.idx.going[pl.PlayerID]; ok {
		return v
	}
	return p.goingRateIn(p.idx.clubs, p.idx.teamOrder, p.idx.neutral.weights, pl)
}

// neutralValue is an asset's neutral value: a player's going rate, a pick's
// value in the neutral frame.
func (p *Pack) neutralValue(a asset) float64 {
	if a.player != nil {
		return p.goingRate(a.player)
	}
	return p.pickValue(p.idx.neutral, a)
}

// neutralGain is a club's neutral gain from receiving one set and sending
// another: the neutral values in less out, less the dead money its sent
// players leave in the league year.
func (p *Pack) neutralGain(receives, sends []asset) float64 {
	gain := 0.0
	for _, a := range receives {
		gain += p.neutralValue(a)
	}
	for _, a := range sends {
		gain -= p.neutralValue(a)
		if a.player != nil {
			gain -= p.idx.neutral.weights[0] * deadPoints(a.player)
		}
	}
	return gain
}

// floorLift is what the seller rule's floor adds to a rebuild club's
// holding value of a veteran it reads by the rule: up to GoingRateFloor
// times his going rate, 0 when held is already there.
func (p *Pack) floorLift(f frame, pl *Player, held float64) float64 {
	if !sellerReads(f, pl) || f.seller.GoingRateFloor == 0 {
		return 0
	}
	return max(0, f.seller.GoingRateFloor*p.goingRate(pl)-held)
}
