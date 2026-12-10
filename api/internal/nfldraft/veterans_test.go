package nfldraft

import (
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// The named cases of the capnerd persona (Lane 322), on the 2027 pack.
const (
	crosbyID  = "00-0034973" // Maxx Crosby, EDGE (Baltimore or Las Vegas by the pack)
	collinsID = "00-0036554" // Nico Collins, WR, Houston
)

// sixth is a 2027 sixth-round pick the team holds.
func sixth(t *testing.T, d draft, team string) apitypes.NFLDraftAsset {
	t.Helper()
	for _, a := range d.teamPicks(team) {
		if a.overall > 0 && d.p.Order.Picks[a.overall-1].Round == 6 {
			return a.ref
		}
	}
	t.Fatalf("%s holds no 2027 sixth", team)
	return apitypes.NFLDraftAsset{}
}

// TestStartersAreNotGivenAway: Crosby's club turns down a sixth for him and
// Houston a sixth for Collins.
func TestStartersAreNotGivenAway(t *testing.T) {
	p := realPack(t)
	for _, c := range []struct{ with, player string }{{p.idx.players[crosbyID].Team, crosbyID}, {"HOU", collinsID}} {
		d := newDraft(p, 1, "NYJ")
		o := offerOf("NYJ", c.with, assets(sixth(t, d, "NYJ")), assets(playerOf(c.player)))
		if problems := d.problems(d.resolveOffer(o)); len(problems) > 0 {
			t.Fatalf("%s for a sixth is illegal: %+v", c.player, problems)
		}
		ok, reasons, counter := d.propose(o)
		t.Logf("%s for a sixth: accepted %v, %s", c.player, ok, reasons[0].Text)
		if ok {
			t.Errorf("%s gave %s away for a sixth", c.with, d.p.idx.players[c.player].Name)
		}
		if counter != nil {
			checkCounter(t, d, o, *counter)
		}
	}
}

// TestFirstForCollinsIsSane: a first-round pick for Collins is accepted,
// or answered with a counter that adds picks.
func TestFirstForCollinsIsSane(t *testing.T) {
	p := realPack(t)
	d := newDraft(p, 1, "NYJ")
	o := offerOf("NYJ", "HOU", assets(pickOf(2027, 1, "NYJ")), assets(playerOf(collinsID)))
	ok, reasons, counter := d.propose(o)
	t.Logf("a first for Collins: accepted %v, %s, counter %+v", ok, reasons[0].Text, counter)
	if ok {
		return
	}
	if counter == nil {
		t.Fatalf("a first for Collins declined with no counter: %+v", reasons)
	}
	checkCounter(t, d, o, *counter)
	for _, ref := range counter.Give[len(o.Give):] {
		if ref.Kind != apitypes.NFLDraftAssetKindPick {
			t.Fatalf("the counter asks for %+v, want picks", ref)
		}
	}
}

// TestHighNeedValuesAStarter: a club receiving a starter at a position of
// high need credits him above zero, and his own club holds him above what
// his surplus alone says.
func TestHighNeedValuesAStarter(t *testing.T) {
	p := realPack(t)
	crosby := p.idx.players[crosbyID]
	for _, team := range p.idx.teamOrder {
		f := p.idx.frames[team]
		if team == crosby.Team || needLevel(f.needOf(crosby.Position)) != apitypes.NFLDraftNeedLevelHigh {
			continue
		}
		if v := p.playerValue(f, crosby, true); v <= 0 {
			t.Errorf("%s, high need at edge, values receiving Crosby at %.1f", team, v)
		}
	}
	f := p.idx.frames[crosby.Team]
	loss, ok := p.onFieldLoss(f, crosby)
	if !ok || p.playerValue(f, crosby, false) < loss || loss <= 0 {
		t.Fatalf("his club holds Crosby at %.1f, his on-field loss %.1f (%v)", p.playerValue(f, crosby, false), loss, ok)
	}
}
