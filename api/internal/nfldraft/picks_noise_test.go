package nfldraft

import (
	"math/rand/v2"
	"testing"
)

// noiseRuns is how many seeded choices each noise case counts.
const noiseRuns = 2000

// takenShares is how often each candidate is chosen over noiseRuns seeds,
// the scores best first.
func takenShares(scores []float64) []float64 {
	cs := make([]candidate, len(scores))
	ids := map[*Prospect]int{}
	for i, s := range scores {
		cs[i] = candidate{pr: &Prospect{}, score: s}
		ids[cs[i].pr] = i
	}
	counts := make([]int, len(scores))
	for seed := range noiseRuns {
		counts[ids[noisyBest(cs, rand.New(rand.NewPCG(uint64(seed), 7)))]]++
	}
	out := make([]float64, len(scores))
	for i, n := range counts {
		out[i] = float64(n) / noiseRuns
	}
	return out
}

// TestNoiseReadsClosenessAsARatio: the founder's case (2026-12-10). The
// Chargers at No. 1 scored Jeremiah Smith 93.9 and Xavier Gilliam 34.6, yet
// took Gilliam in 8% of drafts because the noise grew with the lead. A
// clear standout goes first nearly always, close scores trade places, and
// the shares do not depend on the size of the scores.
func TestNoiseReadsClosenessAsARatio(t *testing.T) {
	chargers := []float64{93.9, 51.4, 45.9, 36.5, 36.1, 34.6}
	shares := takenShares(chargers)
	if shares[0] < 0.9 || shares[5] > 0.01 {
		t.Errorf("standout taken %.3f, sixth %.3f of drafts", shares[0], shares[5])
	}
	close := takenShares([]float64{100, 97, 60})
	if close[1] < 0.3 {
		t.Errorf("a score 3%% behind the best taken %.3f of drafts", close[1])
	}
	scaled := make([]float64, len(chargers))
	for i, s := range chargers {
		scaled[i] = s * 1000
	}
	if got := takenShares(scaled); got[0] != shares[0] {
		t.Errorf("standout taken %.3f at 1000 times the scores, %.3f at the scores", got[0], shares[0])
	}
	if got := takenShares([]float64{5, 0, -2}); got[0] != 1 {
		t.Errorf("a score at or below zero taken over a positive one: %v", got)
	}
}
