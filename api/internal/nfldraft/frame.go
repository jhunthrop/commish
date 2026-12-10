package nfldraft

import "slices"

// frame is a team's lens on value (contracts §2): season weights, position
// multipliers (absent = 1), unless the pack falls back to slot_value each
// current pick's value by the team's pick rule, and the club whose
// starters a player's upgrade is read against (Lane 329).
type frame struct {
	weights []float64
	need    map[string]float64
	club    clubHoldings
	// pickValue is each current pick's value by overall - 1; has marks the
	// slots a prospect was available for. Nil when picks use slot_value.
	pickValue []float64
	has       []bool
	// seller is the pack's seller rule in a rebuild club's frame, nil in
	// any other (Lane 333).
	seller *SellerRule
}

func (f frame) needOf(pos string) float64 {
	if v, ok := f.need[pos]; ok {
		return v
	}
	return 1
}

// buildFrames is every team's frame and the neutral one: no needs, the
// league's average season weights and a club of league-median starters.
func buildFrames(p *Pack, ix *index) (map[string]frame, frame) {
	targetRule := !p.HasFallback(fallbackTradeMargin)
	out := make(map[string]frame, len(p.Teams))
	for _, t := range p.Teams {
		f := frame{weights: t.SeasonWeights, need: t.Need, club: ix.clubs[t.Team], seller: sellerFor(p, t.Window)}
		if ix.need != nil {
			f.need = ix.need.startNeeds(t.Team)
		}
		if targetRule {
			f.pickValue, f.has = pickValues(p, ix.byRank, f)
		}
		out[t.Team] = f
	}
	avg := make([]float64, len(p.Seasons))
	for _, t := range p.Teams {
		for s, w := range t.SeasonWeights {
			avg[s] += w / float64(len(p.Teams))
		}
	}
	neutral := frame{weights: avg, need: map[string]float64{}, club: medianClub(p, ix.clubs)}
	if targetRule {
		neutral.pickValue, neutral.has = pickValues(p, ix.byRank, neutral)
	}
	return out, neutral
}

// rebuildWindow is the window whose frame reads by the seller rule.
const rebuildWindow = "rebuild"

func sellerFor(p *Pack, window string) *SellerRule {
	if window != rebuildWindow {
		return nil
	}
	return p.SellerRule
}

// rookieWorth is a prospect's weighted worth over the rookie deal's seasons.
func rookieWorth(f frame, pr *Prospect) float64 {
	total := 0.0
	for s := range rookieDealSeasons {
		total += f.weights[s] * pr.WorthBySeason[s]
	}
	return total
}

// choice is the best prospect of one position placed at a slot or later.
type choice struct {
	worth float64
	rank  int
}

// pickValues is the amended §2 rule (Lane 312, research/draftsim/value/target.py):
// at overall slot s the team's pick rule takes, among the prospects with
// board_rank >= s, the highest need x weighted rookie-deal worth (ties to the
// better board rank); the pick is worth that prospect's weighted surplus over
// the slot's rookie scale across the rookie deal, need not multiplying it.
func pickValues(p *Pack, byRank []*Prospect, f frame) ([]float64, []bool) {
	last := len(p.Order.Picks)
	values, has := make([]float64, last), make([]bool, last)
	best := map[string]choice{}
	next := len(byRank) - 1
	for slot := last; slot >= 1; slot-- {
		for ; next >= 0 && byRank[next].BoardRank >= slot; next-- {
			pr := byRank[next]
			w := rookieWorth(f, pr)
			if held, ok := best[pr.Position]; !ok || w >= held.worth {
				best[pr.Position] = choice{worth: w, rank: pr.BoardRank}
			}
		}
		chosen, ok := bestAcross(best, f)
		if !ok {
			continue
		}
		rookie := 0.0
		for s := range rookieDealSeasons {
			rookie += f.weights[s] * float64(p.rookieCap(slot, s)) * pointsPerDollar
		}
		values[slot-1], has[slot-1] = chosen.worth-rookie, true
	}
	return values, has
}

func bestAcross(best map[string]choice, f frame) (choice, bool) {
	positions := make([]string, 0, len(best))
	for pos := range best {
		positions = append(positions, pos)
	}
	slices.Sort(positions)
	var out choice
	score, found := 0.0, false
	for _, pos := range positions {
		c := best[pos]
		s := f.needOf(pos) * c.worth
		if !found || s > score || (s == score && c.rank < out.rank) {
			out, score, found = c, s, true
		}
	}
	return out, found
}

// weighted is Σ weights[s] x values[s].
func weighted(weights, values []float64) float64 {
	total := 0.0
	for s, v := range values {
		total += weights[s] * v
	}
	return total
}

// playerValue is a player's value to a team holding (receiving false) or
// receiving him (contracts §2, amended by Lanes 329, 332 and 333): his
// premium-scaled upgrade over the club's starters at his position in each
// season his contract covers, less his cost, the season weighted. A
// receiving team pays cap_number less the prorated bonus, which stays
// behind; a holding team saves its cap_number, the draft year's at the
// free-agency share only, and reads him by its seller rule, never below the
// rule's floor (amendment A3). His re-sign rights add on top.
func (p *Pack) playerValue(f frame, pl *Player, receiving bool) float64 {
	v := p.ruleValue(f, pl, receiving)
	if receiving {
		return v
	}
	return v + p.floorLift(f, pl, v)
}

// ruleValue is playerValue before the seller rule's floor.
func (p *Pack) ruleValue(f frame, pl *Player, receiving bool) float64 {
	onField := p.onFieldGain(f, []*Player{pl}, nil)
	if !receiving {
		onField = -p.onFieldGain(f, nil, []*Player{pl})
	}
	return onField - p.playerCost(f, pl, receiving) + p.resignValue(f, pl, !receiving)
}

// playerCost is a player's weighted cap cost to a team receiving him (the
// prorated bonus stays behind) or holding him, over every season his
// contract carries. A team holding him saves his draft-year cap number at
// the pack's free-agency share only (Lane 332): after April its free agency
// can no longer turn that cap into wins.
func (p *Pack) playerCost(f frame, pl *Player, receiving bool) float64 {
	total := 0.0
	for _, c := range pl.Contract {
		s := c.Season - p.Seasons[0]
		if s < 0 || s >= len(f.weights) {
			continue
		}
		cost := float64(c.CapNumber)
		if receiving {
			cost -= float64(c.ProratedBonus)
		} else if s == 0 {
			cost *= p.freeAgencyShare()
		}
		total += f.weights[s] * cost * pointsPerDollar
	}
	return total
}

// resignValue is what holding a player's re-sign rights is worth to a team
// (contracts §2, amended by Lanes 319, 329, 332 and 333): in each of his
// re-sign seasons, the chance his club re-signs him times his
// premium-scaled upgrade over the new deal's APY, times the season's
// weight, a player the team sends read by its seller rule. A season where
// the new deal costs more than he adds adds nothing: the club holding his
// rights can let him go. The rights move with him in a trade.
func (p *Pack) resignValue(f frame, pl *Player, sending bool) float64 {
	r := pl.Resign
	if r == nil || r.Probability == 0 {
		return 0
	}
	worth := p.playerWorth(pl)
	if sending {
		worth = sentWorth(f, pl, worth)
	}
	cost := float64(r.ExpectedAPY) * pointsPerDollar
	total := 0.0
	for _, season := range r.Seasons {
		s := season - p.Seasons[0]
		if s < 0 || s >= len(f.weights) {
			continue
		}
		total += f.weights[s] * r.Probability * max(0, p.upgradeIn(f, pl, s, worth[s])-cost)
	}
	return total
}

// deadPoints is the prorated bonus a traded player leaves on the sender's
// league-year cap, in points: every season's, void years included.
func deadPoints(pl *Player) float64 {
	return float64(deadDollars(pl)) * pointsPerDollar
}

func deadDollars(pl *Player) int64 {
	var total int64
	for _, c := range pl.Contract {
		total += c.ProratedBonus
	}
	return total
}

// pickValue is a pick's value in a frame: a current pick by the frame's
// pick rule, or slot_value when the pack falls back or no prospect was
// available; a future pick by its surplus. Need never multiplies a pick.
func (p *Pack) pickValue(f frame, a asset) float64 {
	if a.future != nil {
		return weighted(f.weights, a.future.SurplusBySeason)
	}
	if f.pickValue != nil && f.has[a.overall-1] {
		return f.pickValue[a.overall-1]
	}
	return weighted(f.weights, p.SlotValue[a.overall-1].SurplusBySeason)
}

// assetValue is an asset's value to a team holding (receiving false) or
// receiving it.
func (p *Pack) assetValue(f frame, a asset, receiving bool) float64 {
	if a.player != nil {
		return p.playerValue(f, a.player, receiving)
	}
	return p.pickValue(f, a)
}

// frameGain is a team's gain from receiving one set and sending another,
// less the dead money it creates, in its league year (contracts §2). The
// players' on-field part is read jointly at each position (Lane 329), so two
// players at one position do not count twice.
func (p *Pack) frameGain(f frame, receives, sends []asset) float64 {
	gain := 0.0
	var in, out []*Player
	for _, a := range receives {
		if a.player == nil {
			gain += p.pickValue(f, a)
			continue
		}
		in = append(in, a.player)
		gain += p.resignValue(f, a.player, false) - p.playerCost(f, a.player, true)
	}
	for _, a := range sends {
		if a.player == nil {
			gain -= p.pickValue(f, a)
			continue
		}
		out = append(out, a.player)
		gain += p.playerCost(f, a.player, false) - p.resignValue(f, a.player, true) - f.weights[0]*deadPoints(a.player)
		if sellerReads(f, a.player) {
			gain -= p.floorLift(f, a.player, p.ruleValue(f, a.player, false))
		}
	}
	return gain + p.onFieldGain(f, in, out)
}
