package nfldraft

import (
	"math"
	"testing"
)

// pack-small's quarterbacks start TEN 8, NYG 10, NYJ 6, CHI 16, DAL 15,
// KC 24 and none at CLE and LV: the median of the eight clubs is 9, and
// its best board quarterback, Garrett Okonkwo-Hale, is ranked 15th.
const (
	smallQBMedian = 9.0
	smallBoardQB  = "Garrett Okonkwo-Hale"
)

func TestQBStartersReadTradeQuality(t *testing.T) {
	p := testPack(t, nil)
	starters, mid := qbStarters(p)
	if mid != smallQBMedian || p.idx.qbMedian != smallQBMedian {
		t.Fatalf("median %.2f (index %.2f), want %.2f", mid, p.idx.qbMedian, smallQBMedian)
	}
	if starters["TEN"] != 8 || starters["CLE"] != 0 {
		t.Fatalf("starters %v", starters)
	}
}

func TestQBTakerTakesTheQuarterbackForAClubBelowTheMedian(t *testing.T) {
	p := testPack(t, nil)
	d := newDraft(p, 1)
	qb := d.qbTaker("TEN", 1, nil)
	if qb == nil || qb.Name != smallBoardQB {
		t.Fatalf("TEN at No. 1 took %v, want %s", qb, smallBoardQB)
	}
	if got := d.choose("TEN", 1, nil); got.Name != smallBoardQB {
		t.Fatalf("choose took %s, want the taker's %s", got.Name, smallBoardQB)
	}
}

func TestQBTakerStandsAside(t *testing.T) {
	p := testPack(t, nil)
	d := newDraft(p, 1)
	cases := []struct {
		name    string
		team    string
		overall int
	}{
		{"past the top five", "TEN", qbTakerLastSlot + 1},
		{"a starter at the median or better", "NYG", 3},
	}
	for _, c := range cases {
		if qb := d.qbTaker(c.team, c.overall, nil); qb != nil {
			t.Errorf("%s: %s took %s", c.name, c.team, qb.Name)
		}
	}
	d.record(1, "TEN", d.bestLeftAt(quarterback))
	if qb := d.qbTaker("TEN", 2, nil); qb != nil {
		t.Errorf("TEN took a second quarterback, %s", qb.Name)
	}
}

func TestQBTakerFiresAtItsRate(t *testing.T) {
	const seeds, tolerance = 4000, 0.02
	p := testPack(t, nil)
	d := newDraft(p, 1)
	fired := 0
	for i := range seeds {
		if d.qbTaker("TEN", 1, rng(uint64(i), "taker")) != nil {
			fired++
		}
	}
	if share := float64(fired) / seeds; math.Abs(share-qbTakerRate) > tolerance {
		t.Errorf("the rule fired in %.3f of draws, want %.2f", share, qbTakerRate)
	}
}

// The founder's case (Lane 334, ruling A2): the club at No. 2, its starter
// below the median and a top-15 board quarterback left, takes a
// quarterback in at least this share of the drafts where it holds the pick.
const bridgeClubMinShare = 0.80

// TestBridgeClubTakesTheQuarterback: on the real pack the club at No. 2
// (Miami, Malik Willis) takes a quarterback there.
func TestBridgeClubTakesTheQuarterback(t *testing.T) {
	p := realPack(t)
	team := p.Order.Picks[1].OwnerTeam
	starters, mid := qbStarters(p)
	t.Logf("%s starter quality %.1f, league median %.1f, No. 1's (%s) %.1f", team, starters[team], mid, p.Order.Picks[0].OwnerTeam, starters[p.Order.Picks[0].OwnerTeam])
	if starters[team] >= mid {
		t.Skipf("%s's starter is at the median or better on pack %s", team, p.Version)
	}
	held, took := 0, 0
	for i := range gradeRuns {
		for _, dr := range computerDraft(p, 1, i).st.Drafted {
			if dr.Overall != 2 || dr.Team != team {
				continue
			}
			held++
			if p.idx.prospects[dr.ProspectID].Position == quarterback {
				took++
			}
		}
	}
	share := float64(took) / float64(max(1, held))
	t.Logf("%s at No. 2 took a quarterback in %d of %d drafts (%.1f%%)", team, took, held, 100*share)
	if share < bridgeClubMinShare {
		t.Errorf("%s took a quarterback in %.1f%% of drafts at No. 2, want at least %.0f%%", team, 100*share, 100*bridgeClubMinShare)
	}
}
