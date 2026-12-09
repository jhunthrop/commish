package nfldraft

import (
	"slices"
	"strings"
	"time"

	"github.com/google/uuid"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// boardLimit is the most prospects a session's board lists.
const boardLimit = 300

// Need levels: a multiplier at or over needHigh is a high need, one at or
// over needMedium medium, any lower low (an absent position is 1.0).
const (
	needHigh   = 1.25
	needMedium = 1.0
)

// Session is one draft, as stored.
type Session struct {
	ID          uuid.UUID
	AccountID   *uuid.UUID
	PackVersion string
	State       State
	Version     int
	// Done is the draft over, kept beside the state for the list.
	Done      bool
	CreatedAt time.Time
	UpdatedAt time.Time
}

func needLevel(v float64) apitypes.NFLDraftNeedLevel {
	switch {
	case v >= needHigh:
		return apitypes.NFLDraftNeedLevelHigh
	case v >= needMedium:
		return apitypes.NFLDraftNeedLevelMedium
	}
	return apitypes.NFLDraftNeedLevelLow
}

// view is the session as the contract answers it.
func (d draft) view(s Session) apitypes.NFLDraftSession {
	out := apitypes.NFLDraftSession{
		Id: s.ID, PackVersion: d.p.Version, DraftYear: d.p.DraftYear, Seasons: slices.Clone(d.p.Seasons), MemberTeams: slices.Clone(d.st.Members),
		Rounds: d.st.Rounds, Order: d.orderNow(), Picks: []apitypes.NFLDraftSessionPick{}, PendingOffers: []apitypes.NFLDraftPendingOffer{},
		Teams: []apitypes.NFLDraftSessionTeam{}, Board: d.board(), Done: d.done(),
	}
	if overall, team, ok := d.onClock(); ok {
		out.OnClock = &apitypes.NFLDraftOnClock{Overall: overall, Team: team, IsMember: d.isMember(team)}
	}
	for _, dr := range d.st.Drafted {
		pr := d.p.idx.prospects[dr.ProspectID]
		out.Picks = append(out.Picks, apitypes.NFLDraftSessionPick{Overall: dr.Overall, Team: dr.Team,
			ProspectId: dr.ProspectID, Name: pr.Name, Position: apitypes.NFLDraftPosition(pr.Position),
			Via: apitypes.NFLDraftSessionPickVia(dr.Via)})
	}
	for _, p := range d.st.Pending {
		out.PendingOffers = append(out.PendingOffers, apitypes.NFLDraftPendingOffer{OfferId: p.ID, Offer: p.Offer, Reasons: p.Reasons})
	}
	for _, code := range d.p.idx.teamOrder {
		out.Teams = append(out.Teams, d.teamView(code))
	}
	return out
}

func (d draft) teamView(code string) apitypes.NFLDraftSessionTeam {
	t := d.p.team(code)
	needs := []apitypes.NFLDraftTeamNeed{}
	positions := make([]string, 0, len(t.Need))
	for pos := range t.Need {
		positions = append(positions, pos)
	}
	slices.SortFunc(positions, func(a, b string) int {
		if c := cmpDesc(t.Need[a], t.Need[b]); c != 0 {
			return c
		}
		return strings.Compare(a, b)
	})
	for _, pos := range positions {
		needs = append(needs, apitypes.NFLDraftTeamNeed{Position: apitypes.NFLDraftPosition(pos), Level: needLevel(t.Need[pos])})
	}
	picks := []apitypes.NFLDraftAsset{}
	for _, a := range d.teamPicks(code) {
		picks = append(picks, a.ref)
	}
	return apitypes.NFLDraftSessionTeam{Team: code, CapSpace: d.capSpace(code), Needs: needs, Picks: picks}
}

// orderNow is the session's own order through its last round, each pick
// with its holder after the session's trades.
func (d draft) orderNow() []apitypes.NFLDraftSessionOrderPick {
	out := make([]apitypes.NFLDraftSessionOrderPick, 0, d.lastPick())
	for i, pick := range d.p.Order.Picks[:d.lastPick()] {
		out = append(out, apitypes.NFLDraftSessionOrderPick{Overall: pick.Overall, Round: pick.Round,
			PickInRound: pick.PickInRound, OriginalTeam: pick.OriginalTeam, OwnerTeam: d.st.PickOwner[d.p.idx.pickKeys[i]]})
	}
	return out
}

// board is the prospects left, best board rank first.
func (d draft) board() []apitypes.NFLDraftProspect {
	taken := d.taken()
	out := []apitypes.NFLDraftProspect{}
	for _, pr := range d.p.idx.byRank {
		if len(out) == boardLimit {
			break
		}
		if !taken[pr.ProspectID] {
			out = append(out, apitypes.NFLDraftProspect{ProspectId: pr.ProspectID, Name: pr.Name,
				Position: apitypes.NFLDraftPosition(pr.Position), School: pr.School, BoardRank: pr.BoardRank})
		}
	}
	return out
}

// orderView is the pack's order as GET /nfl-draft/order answers it.
func (p *Pack) orderView() apitypes.NFLDraftOrder {
	out := apitypes.NFLDraftOrder{Version: p.Version, DraftYear: p.DraftYear, Final: p.Order.Final,
		Fallbacks: []apitypes.NFLDraftFallback{}, Picks: []apitypes.NFLDraftOrderPick{}}
	for _, f := range p.Fallbacks {
		out.Fallbacks = append(out.Fallbacks, apitypes.NFLDraftFallback{Piece: f.Piece, Label: f.Label})
	}
	for _, pick := range p.Order.Picks {
		out.Picks = append(out.Picks, apitypes.NFLDraftOrderPick{Overall: pick.Overall, Round: pick.Round,
			PickInRound: pick.PickInRound, OriginalTeam: pick.OriginalTeam, OwnerTeam: pick.OwnerTeam,
			Comp: pick.Comp, TieBrokenBy: pick.TieBrokenBy})
	}
	return out
}
