package nfldraft

import (
	"slices"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// tenExpected is the fixture's TEN expected re-signs by season.
var tenExpected = []int64{5510000, 9973000, 13753000, 18575000, 14112000}

// TestTeamSheetCarriesResignFigures: a veteran whose deal ends inside the
// horizon carries his club's chance to re-sign him, the pending free agents
// are listed likeliest first, and each cap season shows the expected cost
// of the re-signings and the room after them.
func TestTeamSheetCarriesResignFigures(t *testing.T) {
	d := newDraft(testPack(t, nil), 1, "TEN")
	sheet := d.teamSheet("TEN")
	iol, ok := findPlayer(sheet, "00-0099003")
	if !ok || iol.ContractEnds == nil || *iol.ContractEnds != 2027 || iol.ResignProbability == nil ||
		*iol.ResignProbability != 0.61 || iol.ResignExpectedApy == nil || *iol.ResignExpectedApy != 5900000 {
		t.Fatalf("TEN's IOL in his final year %+v", iol)
	}
	fas := sheet.FreeAgentsToBe
	if fas == nil || len(*fas) != 1 || (*fas)[0].Name != "Corwin Halvorsen" ||
		(*fas)[0].ResignProbability != 0.58 || (*fas)[0].ResignExpectedApy != 9500000 {
		t.Fatalf("TEN's free agents to be %+v", fas)
	}
	for s, c := range sheet.Cap {
		if c.ExpectedResigns == nil || *c.ExpectedResigns != tenExpected[s] || c.RoomAfterResigns == nil || *c.RoomAfterResigns != c.Space-tenExpected[s] {
			t.Fatalf("TEN's %d cap line %+v, want %d expected", c.Season, c, tenExpected[s])
		}
	}
	team := d.teamView("TEN")
	if want := d.capSpace("TEN") - tenExpected[0]; team.RoomAfterResigns == nil || *team.RoomAfterResigns != want {
		t.Fatalf("TEN's session room after re-signs %v, want %d", team.RoomAfterResigns, want)
	}
}

// TestExpectedResignsFollowTrades: a traded player's expected re-signing
// leaves his old club's cap lines and joins his new one's.
func TestExpectedResignsFollowTrades(t *testing.T) {
	d := newDraft(testPack(t, nil), 1, "TEN")
	before := d.teamSheet("CLE").Cap
	d.trade(d.resolveOffer(offerOf("TEN", "CLE", assets(playerOf("00-0099003")), nil)), true)
	ten, cle := d.teamSheet("TEN").Cap, d.teamSheet("CLE").Cap
	moved := int64(0.61 * 5900000)
	for s, season := range d.p.Seasons {
		in := int64(0)
		if season >= 2028 && season <= 2030 {
			in = moved
		}
		if got := *cle[s].ExpectedResigns - *before[s].ExpectedResigns; got != in {
			t.Fatalf("CLE's %d expected re-signs moved %d, want %d", season, got, in)
		}
		if got := tenExpected[s] - *ten[s].ExpectedResigns; got != in {
			t.Fatalf("TEN's %d expected re-signs moved %d, want %d", season, -got, -in)
		}
	}
}

// TestResignFallbackLabel: while the pack's re-sign figures run on their
// fallback the sheet carries its label, and none once they do not.
func TestResignFallbackLabel(t *testing.T) {
	const label = "Chances to re-sign use past rates by position, starting role and play"
	if got := newDraft(testPack(t, nil), 1, "TEN").teamSheet("TEN").ResignFallback; got == nil || *got != label {
		t.Fatalf("resign fallback %v, want %q", got, label)
	}
	d := newDraft(testPack(t, func(p *Pack) {
		p.Fallbacks = slices.DeleteFunc(p.Fallbacks, func(f Fallback) bool { return f.Piece == fallbackResign })
	}), 1, "TEN")
	if got := d.teamSheet("TEN").ResignFallback; got != nil {
		t.Fatalf("a fallback label %q with no resign fallback in the pack", *got)
	}
}

// TestResignFiguresAbsentWithoutThem: a pack without Lane 318's fields
// answers as before, every new field absent.
func TestResignFiguresAbsentWithoutThem(t *testing.T) {
	d := newDraft(testPack(t, func(p *Pack) {
		p.PendingFreeAgents = nil
		for i := range p.Players {
			p.Players[i].Resign = nil
		}
		for i := range p.Teams {
			for s := range p.Teams[i].Cap {
				p.Teams[i].Cap[s].ExpectedResigns = nil
			}
		}
	}), 1, "TEN")
	sheet := d.teamSheet("TEN")
	if sheet.FreeAgentsToBe != nil || sheet.Cap[0].ExpectedResigns != nil || sheet.Cap[0].RoomAfterResigns != nil ||
		d.teamView("TEN").RoomAfterResigns != nil {
		t.Fatalf("re-sign figures from a pack without them: %+v", sheet)
	}
	for _, pl := range sheet.Roster {
		if pl.ContractEnds != nil || pl.ResignProbability != nil || pl.ResignExpectedApy != nil {
			t.Fatalf("%s carries re-sign figures %+v", pl.Name, pl)
		}
	}
}

// TestNeedsListEveryPosition: a team's needs are its full profile, all 14
// positions, an absent multiplier read as 1.0, highest first.
func TestNeedsListEveryPosition(t *testing.T) {
	d := newDraft(testPack(t, nil), 1, "TEN")
	needs := d.teamView("TEN").Needs
	if len(needs) != len(draftPositions) {
		t.Fatalf("%d needs, want all %d positions", len(needs), len(draftPositions))
	}
	if needs[0].Position != "QB" || needs[0].Level != apitypes.NFLDraftNeedLevelHigh {
		t.Fatalf("TEN's first need %+v, want QB high", needs[0])
	}
	if last := needs[len(needs)-1]; last.Position != "WR" || last.Level != apitypes.NFLDraftNeedLevelLow {
		t.Fatalf("TEN's last need %+v, want WR low", last)
	}
}
