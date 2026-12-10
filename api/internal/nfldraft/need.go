package nfldraft

import (
	"maps"
	"math"
	"slices"
)

// The need rule (research/draftsim/value/teams.py, contracts §1 amended by
// Lane 324): a club's held worth at a position, its depth slots weighted by
// snap share over the first three seasons weighted, read against the
// league's median club: (median / own) ^ 0.5 inside the position's bounds.
var needSeasonWeights = []float64{0.5, 0.3, 0.2}

const (
	needExponent          = 0.5
	needFloor             = 0.6
	needCeiling           = 1.6
	specialistNeedFloor   = 0.7
	specialistNeedCeiling = 1.0
	// depthFitExponent sharpens the depth fit in the computer's pick rule,
	// tuned on the 2027 dev pack between two 200-draft gates: at 1 a club
	// takes a second quarterback by round 3 after a first-round one in 15%
	// of drafts (gate under 5%), at 3 a top-32 player lasts past pick 64 in
	// 9.5% (Lane 322 gate under 5%); 2.25 gives 3.5% and 1.5% (Lane 324).
	depthFitExponent = 2.25
)

// needRule is what the engine needs to read need live: the pack's league
// median and depth weights by position, and each club's holdings at the
// start, by team, position and player id. Nil when the pack carries no
// rule: need then stays the pack's all draft.
type needRule struct {
	median  map[string]float64
	weights map[string][]float64
	// held is each holding's worth in the need seasons, by team, position
	// and player id.
	held map[string]map[string]map[string][]float64
}

// buildNeedRule reads the rule from the pack; nil when it is absent or the
// horizon is shorter than the need seasons.
func buildNeedRule(p *Pack) *needRule {
	if len(p.TeamsMedianByPosition) == 0 || len(p.NeedDepthWeights) == 0 || len(p.Seasons) < len(needSeasonWeights) {
		return nil
	}
	r := &needRule{median: p.TeamsMedianByPosition, weights: p.NeedDepthWeights, held: map[string]map[string]map[string][]float64{}}
	for i := range p.Players {
		pl := &p.Players[i]
		r.add(pl.Team, pl.Position, pl.PlayerID, p.heldWorth(pl.WorthBySeason, pl.Contract, pl.Resign))
	}
	for i := range p.PendingFreeAgents {
		fa := &p.PendingFreeAgents[i]
		r.add(fa.Team, fa.Position, fa.PlayerID, p.heldWorth(fa.WorthBySeason, nil, &fa.Resign))
	}
	return r
}

func (r *needRule) add(team, pos, id string, held []float64) {
	if r.held[team] == nil {
		r.held[team] = map[string]map[string][]float64{}
	}
	if r.held[team][pos] == nil {
		r.held[team][pos] = map[string][]float64{}
	}
	r.held[team][pos][id] = held
}

// heldWorth is the worth a club holds of a player in each horizon season:
// all of it in a season his contract covers (a void year does not), his
// re-sign chance's share in a season his re-signing counts in, none
// otherwise. Need reads the first three; the depth fit reads them all.
func (p *Pack) heldWorth(worth []float64, contract []ContractYear, resign *Resign) []float64 {
	return p.heldIn(worth, contract, resign, len(p.Seasons))
}

// positionValue is a position's held worth: in each season weights cover,
// the holdings best first, weighted by the depth slots, the seasons
// weighted.
func (r *needRule) positionValue(pos string, holdings [][]float64, seasonWeights []float64) float64 {
	slots := r.weights[pos]
	total := 0.0
	column := make([]float64, 0, len(holdings))
	for s, w := range seasonWeights {
		column = column[:0]
		for _, h := range holdings {
			column = append(column, h[s])
		}
		slices.SortFunc(column, cmpDesc)
		for i := range min(len(slots), len(column)) {
			total += w * slots[i] * column[i]
		}
	}
	return total
}

// needBounds is a position's floor and ceiling: a specialist's need never
// lifts above neutral.
func needBounds(pos string) (float64, float64) {
	if isSpecialist(pos) {
		return specialistNeedFloor, specialistNeedCeiling
	}
	return needFloor, needCeiling
}

// needFrom is the rule's need for a club holding own at a position. The
// pack rounds its need to three decimals for the page; the engine does not.
func (r *needRule) needFrom(pos string, own float64) float64 {
	floor, ceiling := needBounds(pos)
	raw := ceiling
	if own > 0 {
		raw = math.Pow(r.median[pos]/own, needExponent)
	}
	return min(ceiling, max(floor, raw))
}

// startNeeds is a club's need at the draft's start by the rule: the pack's.
func (r *needRule) startNeeds(team string) map[string]float64 {
	c := &holdings{r: r, team: team}
	out := make(map[string]float64, len(draftPositions))
	for _, pos := range draftPositions {
		out[pos] = r.needFrom(pos, c.value(pos))
	}
	return out
}

// holdings is a club's players by position as the session stands: the
// pack's, less those who left in the session, with those who joined
// (traded in or drafted).
type holdings struct {
	r      *needRule
	team   string
	joined map[string][][]float64
	left   map[string]map[string]bool
	// fitWeights are the club's own season weights, which its depth fit
	// reads (Lane 334); values and fitValues keep each position's held
	// worth by the need seasons and by those weights once read.
	fitWeights []float64
	values     map[string]float64
	fitValues  map[string]float64
}

// holdingsOf is a club's holdings now; nil when the pack carries no rule.
func (d draft) holdingsOf(team string) *holdings {
	if d.p.idx.need == nil {
		return nil
	}
	c := &holdings{r: d.p.idx.need, team: team, joined: map[string][][]float64{}, left: map[string]map[string]bool{}, fitWeights: d.p.idx.frames[team].weights}
	for id, now := range d.st.PlayerTeam {
		from := ""
		if base, inPack := d.p.idx.players[id]; inPack {
			from = base.Team
		}
		if (now == team) == (from == team) {
			continue
		}
		pl, ok := d.player(id)
		if !ok {
			continue
		}
		if now == team {
			c.joined[pl.Position] = append(c.joined[pl.Position], d.p.heldWorth(pl.WorthBySeason, pl.Contract, pl.Resign))
			continue
		}
		if c.left[pl.Position] == nil {
			c.left[pl.Position] = map[string]bool{}
		}
		c.left[pl.Position][id] = true
	}
	return c
}

// moved reports a position a player joined or left in the session.
func (c *holdings) moved(pos string) bool { return c.joined[pos] != nil || c.left[pos] != nil }

// at is the club's holdings at a position now.
func (c *holdings) at(pos string) [][]float64 {
	out := slices.Clone(c.joined[pos])
	for id, h := range c.r.held[c.team][pos] {
		if !c.left[pos][id] {
			out = append(out, h)
		}
	}
	return out
}

// value is the club's held worth at a position now by the need seasons,
// kept once read.
func (c *holdings) value(pos string) float64 {
	return c.cached(&c.values, pos, needSeasonWeights)
}

// fitValue is the club's held worth at a position now by its own season
// weights, kept once read.
func (c *holdings) fitValue(pos string) float64 {
	return c.cached(&c.fitValues, pos, c.fitWeights)
}

func (c *holdings) cached(values *map[string]float64, pos string, seasonWeights []float64) float64 {
	if v, ok := (*values)[pos]; ok {
		return v
	}
	if *values == nil {
		*values = map[string]float64{}
	}
	v := c.r.positionValue(pos, c.at(pos), seasonWeights)
	(*values)[pos] = v
	return v
}

// depthFit is the share of a rookie's worth that would reach the club's
// field: what he adds to its held worth at his position over his worth at
// a starter's slot. A club with a young starter puts a second rookie at
// the position on the bench, where the depth weights count him little, so
// it reads near 0 there; a club with nobody reads 1. 1 without a rule.
//
// The seasons are weighted by the club's own window (Lane 334), the way its
// trade frame reads them, not by the need seasons: a rebuild club looks five
// seasons ahead with the rookie year weighted least, so a rookie who only
// matches its bridge starter in his first season and passes him after reads
// as the starter he becomes. Need itself stays on the need seasons, the
// research rule it shares with the pack.
func (c *holdings) depthFit(pr *Prospect) float64 {
	if c == nil {
		return 1
	}
	held := pr.WorthBySeason[:len(c.fitWeights)]
	alone := weighted(c.fitWeights, held)
	if alone <= 0 {
		return 1
	}
	with := c.r.positionValue(pr.Position, append(c.at(pr.Position), held), c.fitWeights)
	return math.Pow(min(1, max(0, (with-c.fitValue(pr.Position))/alone)), depthFitExponent)
}

// liveNeed is a club's need as the session stands: the start's, with each
// position a player left or joined in the session recomputed from what it
// holds now. Nil when the pack carries no rule or nothing moved at the club.
func (d draft) liveNeed(team string) map[string]float64 {
	c := d.holdingsOf(team)
	if c == nil || (len(c.joined) == 0 && len(c.left) == 0) {
		return nil
	}
	out := maps.Clone(d.p.idx.frames[team].need)
	for _, pos := range draftPositions {
		if c.moved(pos) {
			out[pos] = c.r.needFrom(pos, c.value(pos))
		}
	}
	return out
}

// frame is a team's frame as the session stands: its need read live, its
// club's holdings as they stand (Lane 329), and when its pick rule values
// picks, those values from the live need.
func (d draft) frame(team string) frame {
	base := d.p.idx.frames[team]
	club := d.clubOf(team)
	need := d.liveNeed(team)
	if need == nil {
		base.club = club
		return base
	}
	f := frame{weights: base.weights, need: need, club: club, seller: base.seller}
	if base.pickValue != nil {
		f.pickValue, f.has = pickValues(d.p, d.p.idx.byRank, f)
	}
	return f
}
