package nfldraft

import (
	"math"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// acceptedTrade is a trade TEN's partner accepts at the first pick, with a
// player on TEN's side so dead money is in play when one clears.
func acceptedTrade(t *testing.T, d draft) sides {
	t.Helper()
	for _, with := range d.p.idx.teamOrder {
		if with == "TEN" {
			continue
		}
		for _, give := range append(d.teamPlayers("TEN"), d.teamPicks("TEN")...) {
			for _, get := range d.teamPicks(with) {
				s := d.resolveOffer(offerOf("TEN", with, assets(give.ref), assets(get.ref)))
				if len(d.problems(s)) == 0 && d.decide(s).accepted {
					return s
				}
			}
		}
	}
	t.Fatal("no one-for-one trade from TEN clears in the fixture")
	return sides{}
}

// finish plays the draft out, the member taking the computer's choice for
// its team at each turn.
func finish(t *testing.T, d draft) {
	t.Helper()
	for !d.done() {
		overall, team, _ := d.onClock()
		if !d.isMember(team) {
			if _, err := d.advance(apitypes.NFLDraftAdvanceInputUntilMember); err != nil {
				t.Fatal(err)
			}
			continue
		}
		if _, err := d.pickMember(d.choose(team, overall, nil).ProspectID); err != nil {
			t.Fatal(err)
		}
	}
}

// TestGradesCountTradeGains: a member's trade enters its score at the gain
// its frame measured when it was made, less the dead money, and the grade
// shows it.
func TestGradesCountTradeGains(t *testing.T) {
	for _, v := range valuations {
		t.Run(v.name, func(t *testing.T) {
			d := newDraft(testPack(t, v.mutate), 9, "TEN")
			before := d.score("TEN")
			s := acceptedTrade(t, d)
			measured := d.tradeSides(s)
			d.trade(s, true)
			after := d.score("TEN")
			if measured[0].Team != "TEN" || measured[0].Frame == 0 {
				t.Fatalf("TEN's side measured %+v", measured[0])
			}
			if after.trades-before.trades != measured[0].Frame || after.cap-before.cap != -measured[0].Dead {
				t.Fatalf("score moved trades %.4f cap %.4f, want %.4f and %.4f", after.trades-before.trades, after.cap-before.cap, measured[0].Frame, -measured[0].Dead)
			}
			if got, want := after.total()-before.total(), measured[0].Frame-measured[0].Dead; math.Abs(got-want) > 1e-9 {
				t.Fatalf("total moved %.4f, want %.4f", got, want)
			}
			finish(t, d)
			grade := NewGrader().grades(d).Teams[0]
			if grade.Parts.Trades != points(d.score("TEN").trades) || len(grade.Trades) != 1 {
				t.Fatalf("grade parts %+v with %d trades, want the trade's %.1f", grade.Parts, len(grade.Trades), points(d.score("TEN").trades))
			}
			if got, want := grade.Trades[0].FrameGain, points(measured[0].Frame-measured[0].Dead); got != want {
				t.Fatalf("trade graded at %.1f, want %.1f", got, want)
			}
		})
	}
}

// TestGradesPlaceAmongComputerRuns: the computer's own draft of a team sits
// inside its distribution, and a draft scoring past every run is an A+.
func TestGradesPlaceAmongComputerRuns(t *testing.T) {
	p := testPack(t, nil)
	g := NewGrader()
	dist := g.distribution(p, 2)
	for _, team := range p.idx.teamOrder {
		if len(dist[team]) != gradeRuns {
			t.Fatalf("%s has %d runs, want %d", team, len(dist[team]), gradeRuns)
		}
	}
	if again := g.distribution(p, 2); &again["TEN"][0] != &dist["TEN"][0] {
		t.Fatal("the distribution was computed twice")
	}
	ten := dist["TEN"]
	if pct := percentile(ten, ten[len(ten)-1]+1); letterFor(percentileBands, pct) != apitypes.NFLDraftLetter("A+") {
		t.Fatalf("past every run is %.1f, letter %s", pct, letterFor(percentileBands, pct))
	}
	if pct := percentile(ten, ten[0]-1); letterFor(percentileBands, pct) != apitypes.NFLDraftLetterF {
		t.Fatalf("below every run is %.1f, want F", pct)
	}
}

// TestGradesWaitForTheLastMemberPick: grades are ready once no member pick
// is left.
func TestGradesWaitForTheLastMemberPick(t *testing.T) {
	d := newDraft(testPack(t, nil), 9, "TEN")
	if d.gradesReady() {
		t.Fatal("grades ready before TEN picked")
	}
	finish(t, d)
	if !d.gradesReady() {
		t.Fatal("grades not ready after the draft")
	}
}
