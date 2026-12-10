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

// TestThinEdgeValuesCrosbyMore: the club whose edge starters are weakest
// values receiving Crosby above the one whose are strongest (Lane 329), and
// his own club loses on the field without him.
func TestThinEdgeValuesCrosbyMore(t *testing.T) {
	p := realPack(t)
	crosby := p.idx.players[crosbyID]
	thin, deep := "", ""
	for _, team := range p.idx.teamOrder {
		if team == crosby.Team {
			continue
		}
		if thin == "" || startersAt(p, team, crosby.Position) < startersAt(p, thin, crosby.Position) {
			thin = team
		}
		if deep == "" || startersAt(p, team, crosby.Position) > startersAt(p, deep, crosby.Position) {
			deep = team
		}
	}
	vThin, vDeep := p.playerValue(p.idx.frames[thin], crosby, true), p.playerValue(p.idx.frames[deep], crosby, true)
	t.Logf("receiving Crosby: %s %.1f, %s %.1f", thin, vThin, deep, vDeep)
	if vThin <= vDeep {
		t.Errorf("%s values Crosby at %.1f, no more than %s at %.1f", thin, vThin, deep, vDeep)
	}
	if loss := -p.onFieldGain(p.idx.frames[crosby.Team], nil, []*Player{crosby}); loss <= 0 {
		t.Errorf("his club loses %.1f on the field without him", loss)
	}
}

// startersAt is a club's league-year starters' total at a position.
func startersAt(p *Pack, team, pos string) float64 {
	var held []float64
	for _, v := range p.idx.clubs[team][pos] {
		held = append(held, v[0])
	}
	return startersTotal(held, pos)
}
