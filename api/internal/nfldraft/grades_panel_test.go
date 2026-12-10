package nfldraft

import (
	"math/rand/v2"
	"slices"
	"strings"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// letterOrder is every letter, best first.
var letterOrder = []apitypes.NFLDraftLetter{"A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-", "F"}

// atLeast reports letter as good as floor or better.
func atLeast(letter, floor apitypes.NFLDraftLetter) bool {
	return slices.Index(letterOrder, letter) <= slices.Index(letterOrder, floor)
}

var needLevels = []apitypes.NFLDraftNeedLevel{apitypes.NFLDraftNeedLevelHigh, apitypes.NFLDraftNeedLevelMedium, apitypes.NFLDraftNeedLevelLow}

// TestBestAvailableGradesCOrBetter: in all 200 of the grades' computer
// drafts on a real pack, the board's best player left at each pick, taken
// there by the team on the clock, grades C or better.
func TestBestAvailableGradesCOrBetter(t *testing.T) {
	p := realPack(t)
	worst := apitypes.NFLDraftLetter("A+")
	for i := range gradeRuns {
		d := computerDraft(p, p.rounds(), i)
		taken := map[string]bool{}
		for _, dr := range d.st.Drafted {
			best := firstAvailable(p, taken)
			need := needLevel(p.idx.frames[dr.Team].needOf(best.Position))
			letter := letterFor(scoreBands, pickGradeScore(best.BoardRank, dr.Overall, need))
			if !atLeast(letter, "C") {
				t.Fatalf("run %d: %s ranked %d at pick %d grades %s", i, best.Name, best.BoardRank, dr.Overall, letter)
			}
			if !atLeast(letter, worst) {
				worst = letter
			}
			taken[dr.ProspectID] = true
		}
	}
	t.Logf("the best available at his slot grades %s at worst over %d drafts", worst, gradeRuns)
}

func firstAvailable(p *Pack, taken map[string]bool) *Prospect {
	for _, pr := range p.idx.byRank {
		if !taken[pr.ProspectID] {
			return pr
		}
	}
	return nil
}

// TestPickGradeRule: the consensus first player at pick 1 grades B or
// better at any need, a reach of 40 spots or more at a low need grades D or
// worse anywhere in the draft, and the letter never falls as the slide or
// the need rises.
func TestPickGradeRule(t *testing.T) {
	const lastPick = 260
	for _, need := range needLevels {
		if letter := letterFor(scoreBands, pickGradeScore(1, 1, need)); !atLeast(letter, "B") {
			t.Errorf("the first player at pick 1, %s need, grades %s", need, letter)
		}
	}
	for overall := 1; overall <= lastPick; overall++ {
		if letter := letterFor(scoreBands, pickGradeScore(overall+40, overall, apitypes.NFLDraftNeedLevelLow)); atLeast(letter, "D+") {
			t.Errorf("a 40-spot reach at pick %d, low need, grades %s", overall, letter)
		}
		for rank := 1; rank < overall+60; rank++ {
			for i, need := range needLevels {
				here := pickGradeScore(rank, overall, need)
				if rank > 1 && pickGradeScore(rank-1, overall, need) < here {
					t.Fatalf("pick %d: rank %d scores under rank %d", overall, rank-1, rank)
				}
				if i > 0 && pickGradeScore(rank, overall, needLevels[i-1]) < here {
					t.Fatalf("pick %d rank %d: %s need scores over %s", overall, rank, need, needLevels[i-1])
				}
			}
		}
	}
}

// TestPickReasonReads: the sentence names rank, slot and need in words.
func TestPickReasonReads(t *testing.T) {
	part := pickPart{pr: &Prospect{BoardRank: 6, Position: "LB"}, need: apitypes.NFLDraftNeedLevelHigh}
	if got, want := pickReason(part, 11), "Ranked 6th, taken 11th, fills a high need at linebacker"; got != want {
		t.Fatalf("reason %q, want %q", got, want)
	}
	part = pickPart{pr: &Prospect{BoardRank: 42, Position: "K"}, need: apitypes.NFLDraftNeedLevelLow}
	if got, want := pickReason(part, 3), "Ranked 42nd, taken 3rd, a low need at kicker"; got != want {
		t.Fatalf("reason %q, want %q", got, want)
	}
}

// TestTotalFollowsTheParts: the draft's letter never falls as a part the
// card shows rises, and parts all at or over zero never grade under B.
func TestTotalFollowsTheParts(t *testing.T) {
	r := rand.New(rand.NewPCG(22, 3))
	for range 2000 {
		base := teamScore{picks: r.NormFloat64() * 30, trades: r.NormFloat64() * 20, cap: -r.Float64() * 5, units: 1 + r.Float64()*80}
		up := r.Float64() * 10
		for _, more := range []teamScore{
			{picks: base.picks + up, trades: base.trades, cap: base.cap, units: base.units},
			{picks: base.picks, trades: base.trades + up, cap: base.cap, units: base.units},
			{picks: base.picks, trades: base.trades, cap: base.cap + up, units: base.units},
		} {
			if !atLeast(letterFor(scoreBands, more.total()), letterFor(scoreBands, base.total())) {
				t.Fatalf("%+v grades %s, under %+v's %s", more, letterFor(scoreBands, more.total()), base, letterFor(scoreBands, base.total()))
			}
		}
		positive := teamScore{picks: r.Float64() * 30, trades: r.Float64() * 10, units: base.units}
		if letter := letterFor(scoreBands, positive.total()); !atLeast(letter, "B") {
			t.Fatalf("parts %+v all positive grade %s", positive, letter)
		}
	}
}

// TestPositiveTradesGradeCOrBetter: over 200 member drafts on a real pack,
// the member taking the first offer at each turn, every trade that gained
// in the team's own frame and in the neutral one grades C or better, and
// every trade's sentence reads in plain words.
func TestPositiveTradesGradeCOrBetter(t *testing.T) {
	p := realPack(t)
	seen := 0
	for i := range gradeRuns {
		d := memberDraft(t, p, i, func(d draft, _ int, offers []apitypes.NFLDraftEvent) string {
			if len(offers) == 0 {
				return ""
			}
			return *offers[0].OfferId
		})
		for _, g := range d.tradeGrades(d.st.Members[0]) {
			if !strings.HasPrefix(*g.Reason, "You gave up ") || strings.ContainsAny(*g.Reason, ";—") {
				t.Fatalf("trade reason %q", *g.Reason)
			}
			if g.FrameGain > 0 && g.NeutralGain > 0 {
				seen++
				if !atLeast(g.Letter, "C") {
					t.Fatalf("a trade gaining %.1f own and %.1f neutral grades %s", g.FrameGain, g.NeutralGain, g.Letter)
				}
			}
		}
	}
	for gain := 0.05; gain < 50; gain *= 1.5 {
		if letter := letterFor(pointBands, gain); !atLeast(letter, "C") {
			t.Fatalf("a trade gaining %.2f grades %s", gain, letter)
		}
	}
	if seen == 0 {
		t.Fatal("no member trade gained in both frames")
	}
	t.Logf("%d member trades gained in both frames", seen)
}
