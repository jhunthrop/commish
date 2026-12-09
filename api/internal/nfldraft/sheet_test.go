package nfldraft

import (
	"slices"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

func findPlayer(sheet apitypes.NFLDraftTeamSheet, id string) (apitypes.NFLDraftRosterPlayer, bool) {
	i := slices.IndexFunc(sheet.Roster, func(p apitypes.NFLDraftRosterPlayer) bool { return p.PlayerId == id })
	if i < 0 {
		return apitypes.NFLDraftRosterPlayer{}, false
	}
	return sheet.Roster[i], true
}

// TestTeamSheetFollowsTrades: a traded player leaves the sender's sheet
// and joins the receiver's at his cap number less the bonus, the sender
// carries the accelerated bonus as dead money, and the league year's space
// is the session's cap_space.
func TestTeamSheetFollowsTrades(t *testing.T) {
	d := newDraft(testPack(t, nil), 1, "CLE")
	before := d.teamSheet("CLE")
	edge, ok := findPlayer(before, "00-0099005")
	if !ok || edge.ProratedBonusRemaining != 45e6 || !slices.Equal(edge.CapBySeason, []int64{37e6, 37e6, 37e6, 9e6, 9e6}) {
		t.Fatalf("CLE's EDGE before the trade %+v", edge)
	}
	d.trade(d.resolveOffer(offerOf("CLE", "TEN", assets(playerOf("00-0099005")), nil)), true)
	cle, ten := d.teamSheet("CLE"), d.teamSheet("TEN")
	if _, still := findPlayer(cle, "00-0099005"); still {
		t.Fatal("the traded player is still on CLE's sheet")
	}
	moved, ok := findPlayer(ten, "00-0099005")
	if !ok || moved.ProratedBonusRemaining != 0 || !slices.Equal(moved.CapBySeason, []int64{28e6, 28e6, 28e6, 0, 0}) {
		t.Fatalf("the traded player on TEN's sheet %+v", moved)
	}
	if got, want := cle.Cap[0].Dead-before.Cap[0].Dead, int64(45e6); got != want {
		t.Fatalf("CLE's dead money rose %d, want %d", got, want)
	}
	for _, team := range []string{"CLE", "TEN"} {
		if sheet := d.teamSheet(team); sheet.Cap[0].Space != d.capSpace(team) || len(sheet.Cap) != len(d.p.Seasons) {
			t.Fatalf("%s league-year space %d with %d seasons, want cap_space %d", team, sheet.Cap[0].Space, len(sheet.Cap), d.capSpace(team))
		}
	}
	if got, want := cle.Cap[1].CommittedTop51-before.Cap[1].CommittedTop51, int64(-37e6); got != want {
		t.Fatalf("CLE's 2028 commitment moved %d, want %d", got, want)
	}
}

// TestSessionOrderFollowsTrades: the session's order runs through its own
// rounds and names each pick's holder after the session's trades.
func TestSessionOrderFollowsTrades(t *testing.T) {
	d := newDraft(testPack(t, nil), 1, "TEN")
	d.st.Rounds = 1
	d.trade(d.resolveOffer(offerOf("TEN", "NYG", assets(pickOf(2028, 1, "TEN")), assets(pickOf(2027, 1, "NYG")))), true)
	order := d.view(Session{}).Order
	if len(order) != 8 {
		t.Fatalf("%d picks in a one-round order, want 8", len(order))
	}
	if third := order[2]; third.Overall != 3 || third.OriginalTeam != "NYG" || third.OwnerTeam != "TEN" {
		t.Fatalf("pick 3 reads %+v, want NYG's held by TEN", third)
	}
}

// TestTeamSheetShowsDraftedPlayers: a prospect drafted in the session is
// on his team's sheet on the rookie scale, his pick gone from its picks,
// and the pick's rookie cap moved from the pool into committed.
func TestTeamSheetShowsDraftedPlayers(t *testing.T) {
	d := newDraft(testPack(t, nil), 1, "TEN")
	space := d.capSpace("TEN")
	pr := d.choose("TEN", 1, nil)
	if _, err := d.pickMember(pr.ProspectID); err != nil {
		t.Fatal(err)
	}
	sheet := d.teamSheet("TEN")
	rookie, ok := findPlayer(sheet, prospectPrefix+pr.ProspectID)
	if !ok || !rookie.DraftedInSession || rookie.Age != nil || rookie.CapBySeason[0] != d.p.rookieCap(1, 0) {
		t.Fatalf("the drafted prospect on TEN's sheet %+v", rookie)
	}
	if d.capSpace("TEN") != space || sheet.Cap[0].Space != space {
		t.Fatalf("drafting moved TEN's space from %d to %d (sheet %d)", space, d.capSpace("TEN"), sheet.Cap[0].Space)
	}
	for _, a := range sheet.Picks {
		if a.Overall != nil && *a.Overall == 1 {
			t.Fatal("the used pick is still on TEN's sheet")
		}
	}
	if a := sheet.Picks[0]; a.Overall == nil || *a.Overall != 9 {
		t.Fatalf("TEN's first pick on the sheet %+v, want overall 9", a)
	}
}
