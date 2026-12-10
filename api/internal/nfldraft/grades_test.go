package nfldraft

import (
	"context"
	"fmt"
	"io"
	"log/slog"
	"math"
	"testing"
	"time"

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
			if got, want := after.sum()-before.sum(), measured[0].Frame-measured[0].Dead; math.Abs(got-want) > 1e-9 {
				t.Fatalf("total moved %.4f, want %.4f", got, want)
			}
			finish(t, d)
			grades, err := NewGrader().grades(context.Background(), d)
			if err != nil {
				t.Fatal(err)
			}
			grade := grades.Teams[0]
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
	dist := mustDistribution(t, g, p, 2)
	for _, team := range p.idx.teamOrder {
		if len(dist[team]) != gradeRuns {
			t.Fatalf("%s has %d runs, want %d", team, len(dist[team]), gradeRuns)
		}
	}
	if again := mustDistribution(t, g, p, 2); &again["TEN"][0] != &dist["TEN"][0] {
		t.Fatal("the distribution was computed twice")
	}
	ten := dist["TEN"]
	if pct := percentile(ten, ten[len(ten)-1]+1); pct != 100 {
		t.Fatalf("past every run is %.1f, want 100", pct)
	}
	if pct := percentile(ten, ten[0]-1); pct != 0 {
		t.Fatalf("below every run is %.1f, want 0", pct)
	}
}

func mustDistribution(t *testing.T, g *Grader, p *Pack, rounds int) map[string][]float64 {
	t.Helper()
	dist, err := g.distribution(context.Background(), p, rounds)
	if err != nil {
		t.Fatal(err)
	}
	return dist
}

// boardOrderDraft plays the draft with the member taking the top of the
// remaining board at each turn, best available as the consensus has it.
func boardOrderDraft(t *testing.T, p *Pack, seed uint64, team string) draft {
	t.Helper()
	d := newDraft(p, seed, team)
	for !d.done() {
		if _, onClock, _ := d.onClock(); !d.isMember(onClock) {
			if _, err := d.advance(apitypes.NFLDraftAdvanceInputUntilMember); err != nil {
				t.Fatal(err)
			}
			continue
		}
		if _, err := d.pickMember(d.board()[0].ProspectId); err != nil {
			t.Fatal(err)
		}
	}
	return d
}

// TestBoardOrderLandsMidPack (coordinator ruling, amended by Lane 322): the
// computer drafts a member is ranked among are realistic ones, so a member
// taking the board in order for TEN lands in the middle or better (the 20th
// to 95th percentile: the grade now reads the board against the slot, and
// the computer's picks follow need as well as the board), graded B or
// better, whatever the session's seed.
func TestBoardOrderLandsMidPack(t *testing.T) {
	p := testPack(t, nil)
	dist := mustDistribution(t, NewGrader(), p, 2)["TEN"]
	for seed := range uint64(8) {
		d := boardOrderDraft(t, p, seed, "TEN")
		total := d.score("TEN").total()
		if pct := percentile(dist, total); pct < 20 || pct > 95 {
			t.Errorf("seed %d: board order scores at the %.1f percentile, want 20 to 95", seed, pct)
		}
		if letter := letterFor(scoreBands, total); total < 0 {
			t.Errorf("seed %d: board order grades %s (%.2f), want B or better", seed, letter, total)
		}
	}
}

// TestComputerPicksVary: with noise the computer's pick at a slot varies
// across seeds among the top few and never strays past them, and without
// noise it is the best score. The Giants at No. 3 hold a starter at the
// median, so the quarterback taker stands aside and the score decides.
func TestComputerPicksVary(t *testing.T) {
	const team, overall = "NYG", 3
	p := testPack(t, nil)
	d := newDraft(p, 1)
	cs := d.candidates(team, overall)
	allowed := map[string]bool{}
	for _, c := range cs[:pickChoiceDepth] {
		allowed[c.pr.ProspectID] = true
	}
	if got := d.choose(team, overall, nil); got != cs[0].pr {
		t.Fatalf("the noiseless pick is %s, want the best score %s", got.ProspectID, cs[0].pr.ProspectID)
	}
	seen := map[string]int{}
	for seed := range uint64(400) {
		pr := d.choose(team, overall, rng(seed, "pick", overall))
		if !allowed[pr.ProspectID] {
			t.Fatalf("seed %d took %s, outside the top %d scores", seed, pr.ProspectID, pickChoiceDepth)
		}
		seen[pr.ProspectID]++
	}
	if len(seen) < 2 || seen[cs[0].pr.ProspectID] < 400/len(allowed) {
		t.Fatalf("picks across seeds %v: want the best score most often and others sometimes", seen)
	}
}

// TestWarmFillsEveryLength: a warm-up computes each draft length once, so
// a later grades request finds it cached; a cancelled warm stores nothing.
func TestWarmFillsEveryLength(t *testing.T) {
	p := testPack(t, nil)
	quiet := slog.New(slog.NewTextHandler(io.Discard, nil))
	cancelled, cancel := context.WithCancel(context.Background())
	cancel()
	g := NewGrader()
	g.Warm(cancelled, p, quiet)
	waitWarm(t, g)
	for rounds := 1; rounds <= p.rounds(); rounds++ {
		if warm(g, p, rounds) {
			t.Fatalf("a cancelled warm stored %d rounds", rounds)
		}
	}
	g.Warm(context.Background(), p, quiet)
	waitWarm(t, g)
	for rounds := 1; rounds <= p.rounds(); rounds++ {
		if !warm(g, p, rounds) {
			t.Fatalf("%d rounds not warm", rounds)
		}
	}
}

func warm(g *Grader, p *Pack, rounds int) bool {
	dist := g.entry(p.Version, rounds)
	dist.mu.Lock()
	defer dist.mu.Unlock()
	return dist.scores != nil
}

// waitWarm waits for the warm-up under way to finish.
func waitWarm(t *testing.T, g *Grader) {
	t.Helper()
	g.mu.Lock()
	done := g.warmDone
	g.mu.Unlock()
	select {
	case <-done:
	case <-time.After(time.Minute):
		t.Fatal("the warm-up did not finish")
	}
}

// TestGraderKeepsFewPacks: a grader holds the runs of at most
// graderVersions packs, dropping the oldest.
func TestGraderKeepsFewPacks(t *testing.T) {
	g := NewGrader()
	for i := range graderVersions + 1 {
		g.entry(fmt.Sprintf("2027-2026120%dT1800Z", i), 1)
	}
	if _, ok := g.runs["2027-20261200T1800Z/1"]; ok || len(g.runs) != graderVersions {
		t.Fatalf("held %d runs after %d packs, the oldest kept %v", len(g.runs), graderVersions+1, ok)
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
