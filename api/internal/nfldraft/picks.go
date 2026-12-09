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
	// pickNoise is the noise on each prospect's score as a share of the
	// spread across the top pickSpreadDepth scores at the slot.
	pickNoise       = 1.0
	pickSpreadDepth = 4
	// pickChoiceDepth is how many of the best scores the noise picks among.
	pickChoiceDepth = 6
	// reachSlack and reachScale shape the board's availability prior: a
	// prospect ranked well past the slot is seldom taken there.
	reachSlack     = 8.0
	reachSlackRate = 0.15
	reachScale     = 4.0
)

// pickScore is a prospect's score for a team at a slot: need, the general
// manager's position preference and the weighted rookie-deal worth, times
// the consensus board's availability prior.
func (d draft) pickScore(team string, pr *Prospect, overall int) float64 {
	t := d.p.team(team)
	f := d.p.idx.frames[team]
	pref := 1.0
	if v, ok := t.GM.PosPref[pr.Position]; ok {
		pref = v
	}
	slack := reachSlack + reachSlackRate*float64(overall)
	prior := 1 / (1 + math.Exp((float64(pr.BoardRank-overall)-slack)/reachScale))
	return f.needOf(pr.Position) * pref * rookieWorth(f, pr) * prior
}

// candidate is a prospect on the remaining board with his score at a slot.
type candidate struct {
	pr    *Prospect
	score float64
}

// candidates are the top of the remaining board scored, best score first,
// ties in board order.
func (d draft) candidates(team string, overall int) []candidate {
	taken := d.taken()
	out := make([]candidate, 0, pickCandidates)
	for _, pr := range d.p.idx.byRank {
		if taken[pr.ProspectID] {
			continue
		}
		out = append(out, candidate{pr: pr, score: d.pickScore(team, pr, overall)})
		if len(out) == pickCandidates {
			break
		}
	}
	slices.SortStableFunc(out, func(a, b candidate) int { return cmpDesc(a.score, b.score) })
	return out
}

// choose is the prospect a computer team takes at overall: the best score
// among the top of the remaining board, or with r the best after noise
// among the top pickChoiceDepth. The noise is pickNoise times the spread of
// the top pickSpreadDepth scores (design §8.1: noise scaled to how close the
// top few are), so close candidates trade places as front offices disagree
// and a clear standout usually goes first.
func (d draft) choose(team string, overall int, r *rand.Rand) *Prospect {
	cs := d.candidates(team, overall)
	if len(cs) == 0 {
		return nil
	}
	if r == nil {
		return cs[0].pr
	}
	top := cs[:min(pickChoiceDepth, len(cs))]
	sd := pickNoise * (cs[0].score - cs[min(pickSpreadDepth, len(cs))-1].score)
	best, bestScore := top[0].pr, math.Inf(-1)
	for _, c := range top {
		if score := c.score + sd*r.NormFloat64(); score > bestScore {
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
	dr := Drafted{Overall: overall, Team: team, ProspectID: pr.ProspectID, Via: via}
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
