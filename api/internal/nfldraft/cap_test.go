package nfldraft

import (
	"context"
	"testing"
)

// overBy puts TEN this many dollars over the league-year cap.
func overBy(dollars int64) func(*Pack) {
	return func(p *Pack) {
		for i := range p.Teams {
			if p.Teams[i].Team == "TEN" {
				p.Teams[i].Cap[0].CommittedTop51 = p.Cap[0].Cap + dollars
			}
		}
	}
}

// TestCapFiguresAreSigned: a club over the cap shows its negative space
// everywhere the API answers it: the session's team, the sheet's league
// year and the grade's space after the draft (Lane 322).
func TestCapFiguresAreSigned(t *testing.T) {
	const over = 50_000_000
	d := newDraft(testPack(t, overBy(over)), 9, "TEN")
	if space := d.teamView("TEN").CapSpace; space >= -over {
		t.Fatalf("session cap_space %d, want under -%d", space, over)
	}
	if space := d.teamSheet("TEN").Cap[0].Space; space != d.capSpace("TEN") {
		t.Fatalf("sheet space %d, session %d", space, d.capSpace("TEN"))
	}
	finish(t, d)
	grades, err := NewGrader().grades(context.Background(), d)
	if err != nil {
		t.Fatal(err)
	}
	g := grades.Teams[0]
	if g.SpaceAfter == nil || *g.SpaceAfter != d.capSpace("TEN") || *g.SpaceAfter >= -over {
		t.Fatalf("space_after %v, want the signed %d", g.SpaceAfter, d.capSpace("TEN"))
	}
}

// TestRookiesCountAgainstTheLeagueYear: a drafted rookie's league-year cap
// number is in his club's committed cap and its space, held back from the
// draft's start as the rookie pool for the pick (contracts §2), so the
// pick moves committed up and the pool down by the same amount; the next
// season's space falls by his number there.
func TestRookiesCountAgainstTheLeagueYear(t *testing.T) {
	d := newDraft(testPack(t, nil), 9, "TEN")
	overall, team, _ := d.onClock()
	if team != "TEN" {
		t.Fatalf("TEN is not on the clock at %d", overall)
	}
	before := d.teamSheet("TEN").Cap
	pool := d.rookiePool("TEN")
	if want := d.p.capIn(0) - before[0].CommittedTop51 - before[0].Dead - pool; before[0].Space != want {
		t.Fatalf("league-year space %d before the pick, want %d with the pool held back", before[0].Space, want)
	}
	if _, err := d.pickMember(d.choose("TEN", overall, nil).ProspectID); err != nil {
		t.Fatal(err)
	}
	after := d.teamSheet("TEN").Cap
	rookie := d.p.rookieCap(overall, 0)
	if after[0].CommittedTop51-before[0].CommittedTop51 != rookie || pool-d.rookiePool("TEN") != rookie || after[0].Space != before[0].Space {
		t.Fatalf("league year: committed %d to %d, pool %d to %d, space %d to %d, rookie %d",
			before[0].CommittedTop51, after[0].CommittedTop51, pool, d.rookiePool("TEN"), before[0].Space, after[0].Space, rookie)
	}
	if before[1].Space-after[1].Space != d.p.rookieCap(overall, 1) {
		t.Fatalf("next season's space %d to %d, want down by %d", before[1].Space, after[1].Space, d.p.rookieCap(overall, 1))
	}
}
