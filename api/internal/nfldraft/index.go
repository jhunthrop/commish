package nfldraft

import (
	"fmt"
	"slices"
)

// prospectPrefix marks a prospect drafted in a session as a player.
const prospectPrefix = "prospect:"

// index is the pack's lookups and its per-team frames, built once at load.
type index struct {
	teams     map[string]*Team
	teamOrder []string
	players   map[string]*Player
	prospects map[string]*Prospect
	byRank    []*Prospect
	// specialists are the kickers, punters and long snappers, by board rank.
	specialists []*Prospect
	// pickKeys is each current pick's key, by overall - 1.
	pickKeys []string
	// overall is each current pick's overall, by key.
	overall map[string]int
	future  map[string]*FuturePick
	// roster counts the pack's players per team.
	roster map[string]int
	// clubs is each club's holdings at the draft's start (Lane 329).
	clubs map[string]clubHoldings
	// need is the pack's need rule, nil when the pack carries none.
	need    *needRule
	frames  map[string]frame
	neutral frame
	// going is each pack player's going rate (Lane 333 amendment A3).
	going map[string]float64
	// slotCurve is the neutral expected value at each slot, never rising.
	slotCurve []float64
	// qbMedian is the league's median starting quarterback quality (Lane
	// 334): the quarterback taker's line.
	qbMedian float64
}

// pickKey names a pick: season, round, original team and compensatory
// sequence (0 for a regular pick), the fields of an asset reference.
func pickKey(season, round int, original string, compSeq int) string {
	return fmt.Sprintf("%d-%d-%s-%d", season, round, original, compSeq)
}

func buildIndex(p *Pack) index {
	ix := index{
		teams: map[string]*Team{}, players: map[string]*Player{}, prospects: map[string]*Prospect{},
		overall: map[string]int{}, future: map[string]*FuturePick{}, roster: map[string]int{},
	}
	for i := range p.Teams {
		ix.teams[p.Teams[i].Team] = &p.Teams[i]
		ix.teamOrder = append(ix.teamOrder, p.Teams[i].Team)
	}
	for i := range p.Players {
		ix.players[p.Players[i].PlayerID] = &p.Players[i]
		ix.roster[p.Players[i].Team]++
	}
	for i := range p.Prospects {
		ix.prospects[p.Prospects[i].ProspectID] = &p.Prospects[i]
		ix.byRank = append(ix.byRank, &p.Prospects[i])
	}
	slices.SortStableFunc(ix.byRank, func(a, b *Prospect) int { return a.BoardRank - b.BoardRank })
	for _, pr := range ix.byRank {
		if isSpecialist(pr.Position) {
			ix.specialists = append(ix.specialists, pr)
		}
	}
	comps := map[string]int{}
	for _, pick := range p.Order.Picks {
		seq := 0
		if pick.Comp {
			k := fmt.Sprintf("%d-%s", pick.Round, pick.OriginalTeam)
			comps[k]++
			seq = comps[k]
		}
		key := pickKey(p.DraftYear, pick.Round, pick.OriginalTeam, seq)
		ix.pickKeys = append(ix.pickKeys, key)
		ix.overall[key] = pick.Overall
	}
	for i := range p.FuturePicks {
		f := &p.FuturePicks[i]
		ix.future[pickKey(f.Season, f.Round, f.OriginalTeam, 0)] = f
	}
	ix.clubs = buildClubs(p)
	ix.need = buildNeedRule(p)
	ix.frames, ix.neutral = buildFrames(p, &ix)
	ix.going = goingRates(p, &ix)
	ix.slotCurve = slotCurve(p, ix.neutral)
	_, ix.qbMedian = qbStarters(p)
	return ix
}

// team is a team by code, nil when the pack has none.
func (p *Pack) team(code string) *Team { return p.idx.teams[code] }

// rounds is how many rounds the pack's order holds.
func (p *Pack) rounds() int { return p.Order.Picks[len(p.Order.Picks)-1].Round }

// capIn is the league cap in the season at index s.
func (p *Pack) capIn(s int) int64 { return p.Cap[s].Cap }

// rookieCap is the cap a pick at overall costs in the season at index s.
func (p *Pack) rookieCap(overall, s int) int64 { return p.RookieScale[overall-1].CapBySeason[s] }

// draftedPlayer is a prospect drafted at overall as a player: his worth from
// the pack, his contract the rookie scale at that slot (no bonus to accelerate).
func (p *Pack) draftedPlayer(pr *Prospect, team string, overall int) Player {
	var contract []ContractYear
	for s, cap := range p.RookieScale[overall-1].CapBySeason {
		if cap > 0 {
			contract = append(contract, ContractYear{Season: p.Seasons[s], CapNumber: cap, BaseSalary: cap})
		}
	}
	return Player{
		PlayerID: prospectPrefix + pr.ProspectID, Name: pr.Name, Team: team, Position: pr.Position,
		WorthBySeason: pr.WorthBySeason, Contract: contract,
	}
}
