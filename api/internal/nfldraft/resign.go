package nfldraft

import (
	"cmp"
	"slices"
	"strings"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// fallbackResign is the fallback piece the re-sign chances run on while
// their gate fails (Lane 318).
const fallbackResign = "resign"

// draftPositions is the one position list (contracts, positions).
var draftPositions = []string{"QB", "RB", "WR", "TE", "OT", "IOL", "EDGE", "IDL", "LB", "CB", "S", "K", "P", "LS"}

// fallbackLabel is the words for a piece on a fallback, nil when it is not.
func (p *Pack) fallbackLabel(piece string) *string {
	for _, f := range p.Fallbacks {
		if f.Piece == piece {
			label := f.Label
			return &label
		}
	}
	return nil
}

// resignDollars is a re-signing's expected cap cost in a season: chance
// times APY in the seasons it counts in, 0 in any other.
func resignDollars(r *Resign, season int) int64 {
	if r == nil || !slices.Contains(r.Seasons, season) {
		return 0
	}
	return int64(r.Probability * float64(r.ExpectedAPY))
}

// expectedResigns is a team's expected re-sign cost in the season at index
// s: the pack's, moved by the players traded in the session (each one's
// expected re-signing goes with him). Nil when the pack carries none.
func (d draft) expectedResigns(team string, s int) *int64 {
	base := d.p.team(team).Cap[s].ExpectedResigns
	if base == nil {
		return nil
	}
	total := *base
	season := d.p.Seasons[s]
	for id, now := range d.st.PlayerTeam {
		pl, ok := d.p.idx.players[id]
		if !ok || pl.Team == now {
			continue
		}
		switch team {
		case pl.Team:
			total -= resignDollars(pl.Resign, season)
		case now:
			total += resignDollars(pl.Resign, season)
		}
	}
	return &total
}

// roomAfter is space less the expected re-sign cost, nil without it.
func roomAfter(space int64, expected *int64) *int64 {
	if expected == nil {
		return nil
	}
	room := space - *expected
	return &room
}

// rosterResign adds a roster player's re-sign figures: the last season of
// his deal, his club's chance and the new deal's APY.
func rosterResign(out apitypes.NFLDraftRosterPlayer, r *Resign) apitypes.NFLDraftRosterPlayer {
	if r == nil || len(r.Seasons) == 0 {
		return out
	}
	ends, prob, apy := slices.Min(r.Seasons)-1, r.Probability, r.ExpectedAPY
	out.ContractEnds, out.ResignProbability, out.ResignExpectedApy = &ends, &prob, &apy
	return out
}

// freeAgentsToBe is a team's pending free agents, likeliest to re-sign
// first; nil when the pack lists none at all.
func (d draft) freeAgentsToBe(team string) *[]apitypes.NFLDraftFreeAgentToBe {
	if d.p.PendingFreeAgents == nil {
		return nil
	}
	out := []apitypes.NFLDraftFreeAgentToBe{}
	for _, fa := range d.p.PendingFreeAgents {
		if fa.Team != team {
			continue
		}
		out = append(out, apitypes.NFLDraftFreeAgentToBe{PlayerId: fa.PlayerID, Name: fa.Name,
			Position: apitypes.NFLDraftPosition(fa.Position), Age: fa.Age,
			ResignProbability: fa.Resign.Probability, ResignExpectedApy: fa.Resign.ExpectedAPY})
	}
	slices.SortStableFunc(out, func(a, b apitypes.NFLDraftFreeAgentToBe) int {
		if c := cmpDesc(a.ResignProbability, b.ResignProbability); c != 0 {
			return c
		}
		return strings.Compare(a.PlayerId, b.PlayerId)
	})
	return &out
}

// needsOf is a frame's full need profile, as the session stands: every
// position, highest first, ties in the position list's order, an absent
// multiplier 1.0.
func needsOf(f frame) []apitypes.NFLDraftTeamNeed {
	order := slices.Clone(draftPositions)
	slices.SortStableFunc(order, func(a, b string) int { return cmp.Compare(f.needOf(b), f.needOf(a)) })
	out := make([]apitypes.NFLDraftTeamNeed, 0, len(order))
	for _, pos := range order {
		out = append(out, apitypes.NFLDraftTeamNeed{Position: apitypes.NFLDraftPosition(pos), Level: needLevel(f.needOf(pos))})
	}
	return out
}
