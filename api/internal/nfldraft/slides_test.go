package nfldraft

import "testing"

// The slide gate (Lane 322 brief): over the grades' 200 computer drafts of
// a real pack, a board top-10 player lasts past pick 25 in under 5% of
// drafts, and a top-32 player past pick 64 in under 5%.
var slideGates = []struct {
	top, after int
}{{10, 25}, {32, 64}}

const maxSlideShare = 0.05

// TestTopOfTheBoardDoesNotSlide: the gate, with the numbers logged.
func TestTopOfTheBoardDoesNotSlide(t *testing.T) {
	p := realPack(t)
	slid := make([]int, len(slideGates))
	for i := range gradeRuns {
		d := computerDraft(p, p.rounds(), i)
		went := map[string]int{}
		for _, dr := range d.st.Drafted {
			went[dr.ProspectID] = dr.Overall
		}
		for g, gate := range slideGates {
			for _, pr := range p.idx.byRank[:gate.top] {
				if at, ok := went[pr.ProspectID]; !ok || at > gate.after {
					slid[g]++
					break
				}
			}
		}
	}
	for g, gate := range slideGates {
		share := float64(slid[g]) / gradeRuns
		t.Logf("a top-%d player past pick %d in %d of %d drafts (%.1f%%)", gate.top, gate.after, slid[g], gradeRuns, 100*share)
		if share >= maxSlideShare {
			t.Errorf("a top-%d player lasted past pick %d in %.1f%% of drafts, want under %.0f%%", gate.top, gate.after, 100*share, 100*maxSlideShare)
		}
	}
}
