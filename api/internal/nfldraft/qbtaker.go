package nfldraft

import (
	"math/rand/v2"
	"slices"
)

// The quarterback taker (Lane 334, founder rulings A3 and A4): a club
// picking in the top qbTakerLastSlot whose starting quarterback is below
// the league's median starter takes the best quarterback left when one
// sits in the board's top qbTakerBoardTop, with probability qbTakerRate
// drawn from the session's pick stream; otherwise the score decides. Real
// clubs in that spot take the quarterback whatever the board says
// (history: 7 of 10 bridge-starter clubs, 9 of 16 picks 2 to 5; the rate
// is the founder's).
const (
	qbTakerLastSlot = 5
	qbTakerBoardTop = 15
	qbTakerRate     = 0.85
	quarterback     = "QB"
)

// qbQuality is a quarterback's quality as the trade side reads a veteran
// (Lane 332, amendment A4): his contract-blended worth in the draft year,
// without the position premium, which scales veteran seasons only and so
// would read rookie-deal starters on another scale.
func qbQuality(trade, model []float64) float64 {
	return tradeWorth(trade, model)[0]
}

// qbStarters is each club's starting quarterback quality at the draft's
// start, its best quarterback among its players and pending free agents,
// and the median over the clubs.
func qbStarters(p *Pack) (map[string]float64, float64) {
	best := make(map[string]float64, len(p.Teams))
	for _, t := range p.Teams {
		best[t.Team] = 0
	}
	for i := range p.Players {
		if pl := &p.Players[i]; pl.Position == quarterback {
			best[pl.Team] = max(best[pl.Team], qbQuality(pl.TradeWorthBySeason, pl.WorthBySeason))
		}
	}
	for i := range p.PendingFreeAgents {
		if fa := &p.PendingFreeAgents[i]; fa.Position == quarterback {
			best[fa.Team] = max(best[fa.Team], qbQuality(fa.TradeWorthBySeason, fa.WorthBySeason))
		}
	}
	values := make([]float64, 0, len(best))
	for _, v := range best {
		values = append(values, v)
	}
	return best, median(values)
}

// qbStarterNow is a club's starting quarterback as the session stands, the
// best by quality among its pending free agents and the pack quarterbacks
// it holds now: his quality, and the pack player when he is one (nil for a
// pending free agent or no quarterback).
func (d draft) qbStarterNow(team string) (float64, *Player) {
	best := 0.0
	var starter *Player
	for i := range d.p.PendingFreeAgents {
		if fa := &d.p.PendingFreeAgents[i]; fa.Position == quarterback && fa.Team == team {
			best = max(best, qbQuality(fa.TradeWorthBySeason, fa.WorthBySeason))
		}
	}
	for i := range d.p.Players {
		pl := &d.p.Players[i]
		if pl.Position != quarterback {
			continue
		}
		holder := pl.Team
		if now, moved := d.st.PlayerTeam[pl.PlayerID]; moved {
			holder = now
		}
		if q := qbQuality(pl.TradeWorthBySeason, pl.WorthBySeason); holder == team && q > best {
			best, starter = q, pl
		}
	}
	return best, starter
}

// onRookieDeal reports a player still on his rookie deal, from any round,
// fifth-year option included (Lane 334, amendments A5 and A6): a club that
// drafted its starter and still has him on the rookie scale is committed to
// him, though his contract-blended quality reads cheap pay as low quality.
// The pack carries no draft round; it marks a rookie deal by giving it no
// trade worth (Lane 332, an option year included, Lane 333). A pack that
// carries no trade worth at all (before Lane 332) cannot tell a rookie deal,
// and reads none.
func (p *Pack) onRookieDeal(pl *Player) bool {
	return pl != nil && pl.TradeWorthBySeason == nil && p.carriesTradeWorth()
}

// carriesTradeWorth reports a pack whose veterans carry trade worth.
func (p *Pack) carriesTradeWorth() bool {
	return slices.ContainsFunc(p.Players, func(pl Player) bool { return pl.TradeWorthBySeason != nil })
}

// qbTaker is the quarterback the taker rule makes a team take at overall,
// nil when the rule does not apply or its draw misses. A club that has
// drafted a quarterback in the session has found him, and one starting a
// quarterback on his rookie deal is committed to him. Without r (a
// suitor's read of its target) the rule applies whenever it can, its
// likelier outcome.
func (d draft) qbTaker(team string, overall int, r *rand.Rand) *Prospect {
	if overall > qbTakerLastSlot || d.draftedAt(team, quarterback) {
		return nil
	}
	if quality, starter := d.qbStarterNow(team); quality >= d.p.idx.qbMedian || d.p.onRookieDeal(starter) {
		return nil
	}
	qb := d.bestLeftAt(quarterback)
	if qb == nil || qb.BoardRank > qbTakerBoardTop {
		return nil
	}
	if r != nil && r.Float64() >= qbTakerRate {
		return nil
	}
	return qb
}

// draftedAt reports a team that has drafted a prospect at pos in the session.
func (d draft) draftedAt(team, pos string) bool {
	return slices.ContainsFunc(d.st.Drafted, func(dr Drafted) bool {
		return dr.Team == team && d.p.idx.prospects[dr.ProspectID].Position == pos
	})
}

// bestLeftAt is the remaining prospect the board ranks first at a position.
func (d draft) bestLeftAt(pos string) *Prospect {
	taken := d.taken()
	for _, pr := range d.p.idx.byRank {
		if pr.Position == pos && !taken[pr.ProspectID] {
			return pr
		}
	}
	return nil
}
