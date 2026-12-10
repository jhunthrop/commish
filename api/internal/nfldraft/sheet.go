package nfldraft

import (
	"slices"
	"strings"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// teamSheet is one team as the session has it now (contracts §3): its cap
// by season, needs, the picks it holds and its roster with cap numbers by
// season, so the trade sheet can offer players.
func (d draft) teamSheet(code string) apitypes.NFLDraftTeamSheet {
	summary := d.teamView(code)
	return apitypes.NFLDraftTeamSheet{Team: code, Cap: d.seasonCaps(code), Needs: summary.Needs, Picks: summary.Picks, Roster: d.roster(code),
		FreeAgentsToBe: d.freeAgentsToBe(code), ResignFallback: d.p.fallbackLabel(fallbackResign)}
}

// seasonCaps is a team's cap line in each of the pack's seasons; the
// league year's space holds back the rookie pool, as cap_space does.
func (d draft) seasonCaps(team string) []apitypes.NFLDraftSeasonCap {
	out := make([]apitypes.NFLDraftSeasonCap, 0, len(d.p.Seasons))
	for s, season := range d.p.Seasons {
		committed, dead := d.committed(team, s), d.dead(team, s)
		space := d.p.capIn(s) - committed - dead
		if s == 0 {
			space -= d.rookiePool(team)
		}
		expected := d.expectedResigns(team, s)
		out = append(out, apitypes.NFLDraftSeasonCap{Season: season, CommittedTop51: committed, Dead: dead, Space: space,
			ExpectedResigns: expected, RoomAfterResigns: roomAfter(space, expected)})
	}
	return out
}

// roster is the players a team holds now, best worth first.
func (d draft) roster(team string) []apitypes.NFLDraftRosterPlayer {
	out := []apitypes.NFLDraftRosterPlayer{}
	for _, a := range d.teamPlayers(team) {
		out = append(out, d.rosterPlayer(a.player))
	}
	slices.SortStableFunc(out, func(a, b apitypes.NFLDraftRosterPlayer) int {
		if c := cmpDesc(a.WorthNow, b.WorthNow); c != 0 {
			return c
		}
		return strings.Compare(a.PlayerId, b.PlayerId)
	})
	return out
}

func (d draft) rosterPlayer(pl *Player) apitypes.NFLDraftRosterPlayer {
	drafted := strings.HasPrefix(pl.PlayerID, prospectPrefix)
	var age *float64
	if !drafted {
		age = &pl.Age
	}
	caps := make([]int64, len(d.p.Seasons))
	for _, c := range pl.Contract {
		if s := c.Season - d.p.Seasons[0]; s >= 0 && s < len(caps) {
			caps[s] = c.CapNumber
		}
	}
	return rosterResign(apitypes.NFLDraftRosterPlayer{
		PlayerId: pl.PlayerID, Name: pl.Name, Position: apitypes.NFLDraftPosition(pl.Position), Age: age,
		WorthNow: points(pl.WorthBySeason[0]), CapBySeason: caps, ProratedBonusRemaining: deadDollars(pl),
		DraftedInSession: drafted,
	}, pl.Resign)
}
