package nfldraft

import (
	"math"
	"math/rand/v2"
)

// The computer's pick rule (design §8.1).
const (
	// pickCandidates is how deep down the remaining board a team looks.
	pickCandidates = 40
	// pickNoise is the spread of the noise on each prospect's score: close
	// scores swap often, far ones rarely, so the noise scales with how
	// close the top few are.
	pickNoise = 0.06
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

// choose is the prospect a computer team takes at overall: the best score
// among the top of the remaining board, with noise when r is not nil.
func (d draft) choose(team string, overall int, r *rand.Rand) *Prospect {
	taken := d.taken()
	var best *Prospect
	bestScore, seen := math.Inf(-1), 0
	for _, pr := range d.p.idx.byRank {
		if taken[pr.ProspectID] {
			continue
		}
		score := d.pickScore(team, pr, overall)
		if r != nil {
			score *= math.Exp(pickNoise * r.NormFloat64())
		}
		if score > bestScore {
			best, bestScore = pr, score
		}
		if seen++; seen >= pickCandidates {
			break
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
