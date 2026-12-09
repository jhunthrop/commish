package nfldraft

import "testing"

// BenchmarkComputerRuns is the grade distribution's one-time cost per pack
// and draft length at league size: 200 computer drafts of seven rounds.
func BenchmarkComputerRuns(b *testing.B) {
	p := testPack(b, leaguePack)
	for b.Loop() {
		_ = computerRuns(p, leagueRounds)
	}
}
