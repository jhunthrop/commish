package nfldraft

import "slices"

// frame is a team's lens on value (contracts §2): season weights, position
// multipliers (absent = 1) and, unless the pack falls back to slot_value,
// each current pick's value by the team's pick rule.
type frame struct {
	weights []float64
	need    map[string]float64
	// pickValue is each current pick's value by overall - 1; has marks the
	// slots a prospect was available for. Nil when picks use slot_value.
	pickValue []float64
	has       []bool
}

func (f frame) needOf(pos string) float64 {
	if v, ok := f.need[pos]; ok {
		return v
	}
	return 1
}

// buildFrames is every team's frame and the neutral one: no needs, the
// league's average season weights.
func buildFrames(p *Pack, ix *index) (map[string]frame, frame) {
	targetRule := !p.HasFallback(fallbackTradeMargin)
	out := make(map[string]frame, len(p.Teams))
	for _, t := range p.Teams {
		f := frame{weights: t.SeasonWeights, need: t.Need}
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
	neutral := frame{weights: avg, need: map[string]float64{}}
	if targetRule {
		neutral.pickValue, neutral.has = pickValues(p, ix.byRank, neutral)
	}
	return out, neutral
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

// worthScale is what a player's on-field worth is multiplied by in a frame:
// the pack's veteran quarterback premium for a quarterback on a veteran
// contract, 1 for everyone else (contracts §2, Lane 328). A drafted
// prospect carries no veteran mark.
func (p *Pack) worthScale(pl *Player) float64 {
	if pl.Position != "QB" || !pl.Veteran || p.QBVeteranPremium == nil {
		return 1
	}
	return *p.QBVeteranPremium
}

// playerValue is a player's value to a team holding (receiving false) or
// receiving him (contracts §2, amended by Lane 322): in each season his
// contract covers, his on-field worth at the team's need less his cost, the
// season weighted. A receiving team pays cap_number less the prorated
// bonus, which stays behind. A team holding a starter at a position of high
// or medium need values him at no less than his on-field loss to it
// (onFieldLoss), so a club never pays a pick to lose a starter it needs.
// His re-sign rights add on top. A veteran quarterback's worth carries the
// pack's premium (worthScale); the on-field loss floor does not.
func (p *Pack) playerValue(f frame, pl *Player, receiving bool) float64 {
	need := f.needOf(pl.Position)
	scale := p.worthScale(pl)
	total := 0.0
	for _, c := range pl.Contract {
		s := c.Season - p.Seasons[0]
		if s < 0 || s >= len(f.weights) {
			continue
		}
		cost := c.CapNumber
		if receiving {
			cost -= c.ProratedBonus
		}
		total += f.weights[s] * (need*scale*pl.WorthBySeason[s] - float64(cost)*pointsPerDollar)
	}
	if !receiving {
		if loss, ok := p.onFieldLoss(f, pl); ok {
			total = max(total, loss)
		}
	}
	return total + p.resignValue(f, pl)
}

// resignValue is what holding a player's re-sign rights is worth to a team
// (contracts §2, amended by Lane 319): in each of his re-sign seasons, the
// chance his club re-signs him times his worth over the new deal's APY,
// times the season's weight and the need at his position. A season where
// the new deal costs more than he is worth adds nothing: the club holding
// his rights can let him go. The rights move with him in a trade. A
// veteran quarterback's worth carries the pack's premium (worthScale).
func (p *Pack) resignValue(f frame, pl *Player) float64 {
	r := pl.Resign
	if r == nil || r.Probability == 0 {
		return 0
	}
	need := f.needOf(pl.Position)
	scale := p.worthScale(pl)
	cost := float64(r.ExpectedAPY) * pointsPerDollar
	total := 0.0
	for _, season := range r.Seasons {
		s := season - p.Seasons[0]
		if s < 0 || s >= len(f.weights) {
			continue
		}
		total += f.weights[s] * need * r.Probability * max(0, scale*pl.WorthBySeason[s]-cost)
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
// less the dead money it creates, in its league year (contracts §2).
func (p *Pack) frameGain(f frame, receives, sends []asset) float64 {
	gain := 0.0
	for _, a := range receives {
		gain += p.assetValue(f, a, true)
	}
	for _, a := range sends {
		gain -= p.assetValue(f, a, false)
		if a.player != nil {
			gain -= f.weights[0] * deadPoints(a.player)
		}
	}
	return gain
}
