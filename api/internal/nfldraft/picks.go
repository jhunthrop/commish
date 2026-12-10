package nfldraft

import (
	"math"
	"math/rand/v2"
	"slices"
)

// The computer's pick rule (design §8.1).
const (
	// pickCandidates is how deep down the remaining board a team looks.
	pickCandidates = 40
	// pickNoise is the noise on each prospect's log score: front offices
	// disagree by about this share of a score, so prospects scored close
	// together trade places and one scored well clear of the rest goes
	// first nearly every time.
	pickNoise = 0.25
	// pickChoiceDepth is how many of the best scores the noise picks among.
	pickChoiceDepth = 6
	// reachSlack and reachScale shape the board's availability prior: a
	// prospect ranked well past the slot is seldom taken there.
	reachSlack     = 8.0
	reachSlackRate = 0.15
	reachScale     = 4.0
	// slidePullTop and slidePullRate keep the top of the board from
	// sliding (Lane 322): a prospect the board ranks in its top
	// slidePullTop scores slidePullRate more for each spot past his rank,
	// so a player the worth model reads low (an off-ball linebacker ranked
	// 6th) still goes near where the consensus has him.
	slidePullTop  = 32
	slidePullRate = 0.08
	// pickWorthExponent compresses the rookie-deal worth in the score
	// (Lane 330). A quarterback's worth is 1.3 to 1.6 times another
	// position's at the same board rank (the 7th prospect, a quarterback,
	// 37 against 23 for the 8th), and the board's prior already prices
	// that premium, so at full weight worth counted it twice: 4.30
	// first-round quarterbacks a draft on the 2027 pack against history's
	// 3.13. A per-position scale cannot remove it, quarterbacks (1.39)
	// and receivers (1.35) fit alike.
	pickWorthExponent = 0.1
	// boardOrderExponent keeps the top of the board in order once worth
	// is compressed. The availability prior is flat for every prospect
	// ranked near or before the slot, so at No. 1 worth alone ranked
	// Jeremiah Smith over the prospect ranked 2nd or 6th. At
	// 0.4 Smith is back (91.6% of seeds, main 94%) with 3.84
	// first-round quarterbacks a draft.
	boardOrderExponent = 0.4
	// qbNeedyReach is how far ahead of the board a club whose quarterback
	// holding is below the league median takes a quarterback (Lane 334),
	// fitted on 2012 to 2026 history alone: board top-64 quarterbacks went
	// at a geometric mean board rank / pick of 1.645 to such clubs (42
	// picks) against 0.889 for every other position (838), so 1.85 times
	// as early. A club with a good starter showed no reach (0.882, 19
	// picks), so the place moves only for a needy club.
	qbNeedyReach = 1.85
)

// The specialists' rule (Lane 319). Public boards rank kickers, punters
// and long snappers at the bottom (400 and later on the 2027 board), yet
// real drafts take about two kickers, two punters and one long snapper a
// year, most in rounds 5 to 7. So a specialist's place is the earlier of
// his board rank and the slot history drafts his position rank at:
// specialistFirstSlot for the first of his position, specialistSlotStep
// later for each one after. A computer team never takes him before that
// place, so only one the board ranks early can go early.
const (
	specialistFirstSlot = 150
	specialistSlotStep  = 40
)

// isSpecialist reports a kicker, punter or long snapper.
func isSpecialist(pos string) bool { return pos == "K" || pos == "P" || pos == "LS" }

// placeOf is where a prospect may be taken from: his board rank, or for a
// specialist the earlier of it and his position rank's slot.
func placeOf(pr *Prospect) int {
	if !isSpecialist(pr.Position) {
		return pr.BoardRank
	}
	return min(pr.BoardRank, specialistFirstSlot+(pr.PositionRank-1)*specialistSlotStep)
}

// pickScore is a prospect's score for a team at a slot: need, the share of
// his worth that reaches the club's field (depthFit, Lane 324), the general
// manager's position preference and the weighted rookie-deal worth, times
// the consensus board's availability prior and, for the top of the board,
// its pull past his rank.
func (d draft) pickScore(team string, f frame, c *holdings, pr *Prospect, overall, best int) float64 {
	t := d.p.team(team)
	pref := 1.0
	if v, ok := t.GM.PosPref[pr.Position]; ok {
		pref = v
	}
	slack := reachSlack + reachSlackRate*float64(overall)
	reach := boardReach(f, pr)
	prior := 1 / (1 + math.Exp((float64(placeOf(pr))/reach-float64(overall)-slack)/reachScale))
	return f.needOf(pr.Position) * c.depthFit(pr) * pref * math.Pow(d.pickWorth(f, pr, overall), pickWorthExponent) * prior * slidePull(pr, overall) * boardOrder(float64(pr.BoardRank)/reach, best)
}

// boardReach is how many times ahead of the board a team's pick rule reads
// a prospect: qbNeedyReach for a quarterback when the club's quarterback
// need is above neutral (its holding below the league median), else 1.
func boardReach(f frame, pr *Prospect) float64 {
	if pr.Position == quarterback && f.needOf(quarterback) > 1 {
		return qbNeedyReach
	}
	return 1
}

// boardOrder is the consensus order's pull (Lane 330): a prospect ranked
// k times as deep as the best one left scores k^-boardOrderExponent as
// much, so the order stands where worth no longer carries it.
func boardOrder(rank float64, best int) float64 {
	return math.Pow(max(rank, float64(best))/float64(best), -boardOrderExponent)
}

// slidePull is the top of the board's pull past a prospect's rank.
func slidePull(pr *Prospect, overall int) float64 {
	if pr.BoardRank > slidePullTop {
		return 1
	}
	return 1 + slidePullRate*float64(max(0, overall-pr.BoardRank))
}

// pickWorth is the worth a team's pick rule weighs a prospect by: his
// weighted rookie-deal worth, or for a specialist whose place has come at
// least that of the board's prospect ranked at the slot. Worth by season
// undervalues the one player a club needs at the position, so a team takes
// a specialist as a fair pick at his place, weighed by its need there.
func (d draft) pickWorth(f frame, pr *Prospect, overall int) float64 {
	worth := rookieWorth(f, pr)
	if !isSpecialist(pr.Position) || placeOf(pr) > overall {
		return worth
	}
	at := d.p.idx.byRank[min(overall, len(d.p.idx.byRank))-1]
	return max(worth, rookieWorth(f, at))
}

// candidate is a prospect on the remaining board with his score at a slot.
type candidate struct {
	pr    *Prospect
	score float64
}

// candidates are the top of the remaining board scored, best score first,
// ties in board order, and the specialists whose place has come: none
// before it, wherever the board ranks him.
func (d draft) candidates(team string, overall int) []candidate {
	taken := d.taken()
	f, c := d.frame(team), d.holdingsOf(team)
	out := make([]candidate, 0, pickCandidates)
	best := 0
	for _, pr := range d.p.idx.byRank {
		if len(out) == pickCandidates {
			break
		}
		if !taken[pr.ProspectID] && !isSpecialist(pr.Position) {
			if best == 0 {
				best = pr.BoardRank
			}
			out = append(out, candidate{pr: pr, score: d.pickScore(team, f, c, pr, overall, best)})
		}
	}
	for _, pr := range d.p.idx.specialists {
		if !taken[pr.ProspectID] && placeOf(pr) <= overall {
			out = append(out, candidate{pr: pr, score: d.pickScore(team, f, c, pr, overall, max(best, 1))})
		}
	}
	slices.SortStableFunc(out, func(a, b candidate) int { return cmpDesc(a.score, b.score) })
	return out
}

// choose is the prospect a computer team takes at overall: the best score
// among the top of the remaining board, or with r the best after noise
// among the top pickChoiceDepth. The noise is on the log of each score
// (design §8.1: noise scaled to how close the top few are), so it reads
// closeness as a ratio: two prospects a few percent apart trade places as
// front offices disagree, and one scored twice the next is taken first
// whatever the size of the scores. A prospect scored at or below zero is
// never chosen over one scored above it.
func (d draft) choose(team string, overall int, r *rand.Rand) *Prospect {
	if qb := d.qbTaker(team, overall, r); qb != nil {
		return qb
	}
	cs := d.candidates(team, overall)
	if len(cs) == 0 {
		return nil
	}
	if r == nil {
		return cs[0].pr
	}
	return noisyBest(cs[:min(pickChoiceDepth, len(cs))], r)
}

// noisyBest is the best of candidates (best score first) after pickNoise
// on the log of each score.
func noisyBest(cs []candidate, r *rand.Rand) *Prospect {
	best, bestScore := cs[0].pr, math.Inf(-1)
	for _, c := range cs {
		if c.score <= 0 {
			break
		}
		if score := math.Log(c.score) + pickNoise*r.NormFloat64(); score > bestScore {
			best, bestScore = c.pr, score
		}
	}
	return best
}

// record makes a pick: the prospect joins the team on his rookie deal.
func (d draft) record(overall int, team string, pr *Prospect) Drafted {
	via := "pick"
	if d.p.Order.Picks[overall-1].OwnerTeam != team {
		via = "trade"
	}
	need := d.frame(team).needOf(pr.Position)
	dr := Drafted{Overall: overall, Team: team, ProspectID: pr.ProspectID, Via: via, Need: &need}
	d.st.Drafted = append(d.st.Drafted, dr)
	d.st.PlayerTeam[prospectPrefix+pr.ProspectID] = team
	d.st.Made = overall
	return dr
}

// firstPickAfter is a team's first unmade current pick after overall, 0
// when it holds none within the window.
func (d draft) firstPickAfter(team string, overall, window int) int {
	for o := overall + 1; o <= min(overall+window, len(d.p.Order.Picks)); o++ {
		if d.st.PickOwner[d.p.idx.pickKeys[o-1]] == team {
			return o
		}
	}
	return 0
}
