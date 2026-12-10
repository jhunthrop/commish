package nfldraft

import (
	"bytes"
	"compress/gzip"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// packEnv names a real pack file (.json or .json.gz) for the specialists'
// calibration. Real packs carry licensed board and contract data and stay
// out of the repository, so the check runs where one is at hand.
const packEnv = "NFLDRAFT_PACK"

// The history the calibration meets (research.nfl_draft_outcomes, 2012 to
// 2026): per draft K 2.1, P 2.1, LS 1.1, 3 specialists in rounds 1 to 3
// across 15 drafts. The bounds are the brief's.
var specialistBounds = map[string][2]float64{"K": {1, 3.5}, "P": {1, 3.5}, "LS": {0, 2}}

const maxEarlySpecialists = 0.5

// earlyRounds is the rounds "early" counts: 1 to 3.
const earlyRounds = 3

func realPack(t *testing.T) *Pack {
	t.Helper()
	path := os.Getenv(packEnv)
	if path == "" {
		t.Skipf("%s is not set: the specialists' calibration needs a real pack", packEnv)
	}
	raw, err := os.ReadFile(filepath.Clean(path))
	if err != nil {
		t.Fatal(err)
	}
	if strings.HasSuffix(path, ".gz") {
		zr, err := gzip.NewReader(bytes.NewReader(raw))
		if err != nil {
			t.Fatal(err)
		}
		if raw, err = io.ReadAll(zr); err != nil {
			t.Fatal(err)
		}
	}
	p, err := ParsePack(raw)
	if err != nil {
		t.Fatal(err)
	}
	return p
}

// specialistTally is the specialists taken over a set of computer drafts.
type specialistTally struct {
	drafts   int
	byPos    map[string]int
	early    int
	roundSum int
	taken    int
	earliest int
}

func tallySpecialists(p *Pack, runs int) specialistTally {
	out := specialistTally{drafts: runs, byPos: map[string]int{}}
	rounds := p.rounds()
	for i := range runs {
		d := computerDraft(p, rounds, i)
		for _, dr := range d.st.Drafted {
			pr := p.idx.prospects[dr.ProspectID]
			if !isSpecialist(pr.Position) {
				continue
			}
			round := p.Order.Picks[dr.Overall-1].Round
			out.byPos[pr.Position]++
			out.taken++
			out.roundSum += round
			if round <= earlyRounds {
				out.early++
			}
			if out.earliest == 0 || dr.Overall < out.earliest {
				out.earliest = dr.Overall
			}
		}
	}
	return out
}

// TestSpecialistPlace: a specialist's place is his board rank when the
// board ranks him early, else his position rank's slot; anyone else's is
// his board rank.
func TestSpecialistPlace(t *testing.T) {
	for _, c := range []struct {
		pos         string
		rank, posRk int
		want        int
	}{
		{"K", 416, 1, specialistFirstSlot},
		{"P", 438, 3, specialistFirstSlot + 2*specialistSlotStep},
		{"LS", 40, 1, 40},
		{"WR", 416, 1, 416},
	} {
		if got := placeOf(&Prospect{Position: c.pos, BoardRank: c.rank, PositionRank: c.posRk}); got != c.want {
			t.Errorf("%s ranked %d (%d at his position) placed %d, want %d", c.pos, c.rank, c.posRk, got, c.want)
		}
	}
}

// TestSpecialistWaitsForHisPlace: a kicker worth more than anyone on the
// board, ranked 12th, never goes before pick 12 in the computer's noisy
// drafts, and an early-ranked specialist can still go at his rank.
func TestSpecialistWaitsForHisPlace(t *testing.T) {
	const rank = 12
	p := testPack(t, func(p *Pack) {
		for i := range p.Prospects {
			if pr := &p.Prospects[i]; pr.BoardRank == rank {
				pr.Position, pr.PositionRank = "K", 1
				pr.WorthBySeason = []float64{40, 40, 40, 40, 40}
			}
		}
	})
	atPlace := 0
	for i := range gradeRuns {
		d := computerDraft(p, p.rounds(), i)
		for _, dr := range d.st.Drafted {
			if p.idx.prospects[dr.ProspectID].Position != "K" {
				continue
			}
			if dr.Overall < rank {
				t.Fatalf("run %d took the kicker ranked %d at pick %d", i, rank, dr.Overall)
			}
			atPlace++
		}
	}
	if atPlace < gradeRuns/2 {
		t.Fatalf("the kicker went in %d of %d drafts, want most once his place came", atPlace, gradeRuns)
	}
}

// TestSpecialistsMatchHistory: over the 200 noisy computer drafts the
// grades run on a real pack, kickers, punters and long snappers go about as
// often and as late as they have in real drafts.
func TestSpecialistsMatchHistory(t *testing.T) {
	p := realPack(t)
	tally := tallySpecialists(p, gradeRuns)
	n := float64(tally.drafts)
	meanRound := 0.0
	if tally.taken > 0 {
		meanRound = float64(tally.roundSum) / float64(tally.taken)
	}
	t.Logf("pack %s, %d drafts: K %.2f, P %.2f, LS %.2f per draft; rounds 1 to %d %.3f per draft; mean round %.2f; earliest pick %d",
		p.Version, tally.drafts, float64(tally.byPos["K"])/n, float64(tally.byPos["P"])/n, float64(tally.byPos["LS"])/n,
		earlyRounds, float64(tally.early)/n, meanRound, tally.earliest)
	for pos, b := range specialistBounds {
		if per := float64(tally.byPos[pos]) / n; per < b[0] || per > b[1] {
			t.Errorf("%s %.2f per draft, want %.1f to %.1f", pos, per, b[0], b[1])
		}
	}
	if per := float64(tally.early) / n; per >= maxEarlySpecialists {
		t.Errorf("%.2f specialists per draft in rounds 1 to %d, want under %.1f", per, earlyRounds, maxEarlySpecialists)
	}
}
