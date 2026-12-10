package nfldraft

import (
	"math"
	"slices"
	"testing"
)

// Amendment A1 (docs/research/2026-12-10-nfl-draft-qb-premium-preregistration.md):
// q sets the median neutral receiving value of Allen, Burrow and Mahomes to
// 4.5 times the mean neutral value of a 2028 first-round pick, inside the
// measured 80% interval, to the nearest 0.05.
var anchorPlayers = []string{"Josh Allen", "Joe Burrow", "Patrick Mahomes"}

const (
	anchorFirsts    = 4.5
	anchorPickYear  = 2028
	anchorLow       = 0.768
	anchorHigh      = 3.313
	anchorStep      = 0.05
	anchorBisection = 100
	anchorCeiling   = 10.0
)

// meanFirstValue is the mean neutral value of every club's first-round
// pick in the anchor draft.
func meanFirstValue(p *Pack) float64 {
	total, n := 0.0, 0
	for _, f := range p.FuturePicks {
		if f.Season == anchorPickYear && f.Round == 1 {
			total += weighted(p.idx.neutral.weights, f.SurplusBySeason)
			n++
		}
	}
	return total / float64(n)
}

// anchorValues is each anchor player's neutral receiving value at q.
func anchorValues(t *testing.T, p *Pack, q float64) []float64 {
	t.Helper()
	read := withPremium(p, q)
	values := make([]float64, 0, len(anchorPlayers))
	for _, name := range anchorPlayers {
		i := slices.IndexFunc(read.Players, func(pl Player) bool { return pl.Name == name })
		if i < 0 {
			t.Fatalf("%s is not in pack %s", name, p.Version)
		}
		values = append(values, read.playerValue(read.idx.neutral, &read.Players[i], true))
	}
	return values
}

func median(values []float64) float64 {
	sorted := slices.Clone(values)
	slices.Sort(sorted)
	return sorted[len(sorted)/2]
}

// TestQuarterbackPremiumAnchor solves and logs the anchored q.
func TestQuarterbackPremiumAnchor(t *testing.T) {
	p := realPack(t)
	first := meanFirstValue(p)
	target := anchorFirsts * first
	lo, hi := 0.0, anchorCeiling
	for range anchorBisection {
		mid := (lo + hi) / 2
		if median(anchorValues(t, p, mid)) < target {
			lo = mid
		} else {
			hi = mid
		}
	}
	solved := (lo + hi) / 2
	clipped := min(anchorHigh, max(anchorLow, solved))
	q := math.Round(clipped/anchorStep) * anchorStep
	at := median(anchorValues(t, p, q))
	t.Logf("2028 first mean neutral %.3f, target %.3f; median at q=1 %.3f; solved %.4f, clipped %.4f, q %.2f; median at q %.3f (%.2f firsts)",
		first, target, median(anchorValues(t, p, 1)), solved, clipped, q, at, at/first)
	before, after := anchorValues(t, p, 1), anchorValues(t, p, q)
	for i, name := range anchorPlayers {
		t.Logf("  %s neutral receiving %.3f at q=1, %.3f at q %.2f", name, before[i], after[i], q)
	}
}
