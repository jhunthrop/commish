package nfldraft

import (
	"math"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// The small pack's need rule: a typical club at every position and depth
// slots that weigh the starters fully and backups less.
const smallMedian = 12.0

var smallSlots = []float64{1, 0.5, 0.25, 0}

func withNeedRule(p *Pack) {
	p.TeamsMedianByPosition = map[string]float64{}
	p.NeedDepthWeights = map[string][]float64{}
	for _, pos := range draftPositions {
		p.TeamsMedianByPosition[pos] = smallMedian
		p.NeedDepthWeights[pos] = smallSlots
	}
}

const (
	smallQB       = "cfbd:9900015"
	smallKCQB     = "00-0099023"
	smallNYJPick5 = 5
)

// TestLiveNeedFallsWhenAClubDraftsAStarter: a quarterback drafted lowers
// his club's need there and nobody else's, and the pick keeps the need it
// was made at.
func TestLiveNeedFallsWhenAClubDraftsAStarter(t *testing.T) {
	p := testPack(t, withNeedRule)
	d := newDraft(p, 1)
	before := d.frame("NYJ").needOf("QB")
	others := d.frame("KC").needOf("QB")
	dr := d.record(smallNYJPick5, "NYJ", p.idx.prospects[smallQB])
	after := d.frame("NYJ").needOf("QB")
	if after >= before {
		t.Fatalf("NYJ quarterback need %.3f after drafting one, %.3f before", after, before)
	}
	if got := d.frame("KC").needOf("QB"); got != others {
		t.Fatalf("KC quarterback need moved from %.3f to %.3f on a NYJ pick", others, got)
	}
	if dr.Need == nil || *dr.Need != before {
		t.Fatalf("the pick recorded need %v, want %.3f", dr.Need, before)
	}
	if level := d.pickPart("NYJ", dr).need; level != needLevel(before) {
		t.Fatalf("the grade read need %s, want the pick's %s", level, needLevel(before))
	}
	if got := needLevelAt(d.teamView("NYJ"), "QB"); got != needLevel(after) {
		t.Fatalf("the session's NYJ quarterback need reads %s, want %s", got, needLevel(after))
	}
}

func needLevelAt(team apitypes.NFLDraftSessionTeam, pos string) apitypes.NFLDraftNeedLevel {
	for _, n := range team.Needs {
		if string(n.Position) == pos {
			return n.Level
		}
	}
	return ""
}

// TestLiveNeedFollowsTrades: trading a starter away raises the sender's
// need at his position and lowers the receiver's.
func TestLiveNeedFollowsTrades(t *testing.T) {
	p := testPack(t, withNeedRule)
	d := newDraft(p, 1)
	kc, nyj := d.frame("KC").needOf("QB"), d.frame("NYJ").needOf("QB")
	s := d.resolveOffer(offerOf("NYJ", "KC", assets(pickOf(2027, 1, "NYJ")), assets(playerOf(smallKCQB))))
	d.apply(s)
	if got := d.frame("KC").needOf("QB"); got <= kc {
		t.Fatalf("KC quarterback need %.3f after trading its starter, %.3f before", got, kc)
	}
	if got := d.frame("NYJ").needOf("QB"); got >= nyj {
		t.Fatalf("NYJ quarterback need %.3f after trading for one, %.3f before", got, nyj)
	}
}

// TestNeedStaysThePacksWithoutTheRule: a pack without the median and the
// depth weights keeps its need all draft.
func TestNeedStaysThePacksWithoutTheRule(t *testing.T) {
	p := testPack(t, nil)
	d := newDraft(p, 1)
	d.record(smallNYJPick5, "NYJ", p.idx.prospects[smallQB])
	if got, want := d.frame("NYJ").needOf("QB"), (frame{need: p.team("NYJ").Need}).needOf("QB"); got != want {
		t.Fatalf("NYJ quarterback need %.3f, the pack's %.3f", got, want)
	}
}

// TestNeedRuleBounds: a club holding nobody at a position reads the
// ceiling and a specialist's ceiling is neutral.
func TestNeedRuleBounds(t *testing.T) {
	r := &needRule{median: map[string]float64{"QB": 16, "K": 2, "WR": 3}}
	cases := []struct {
		pos  string
		own  float64
		want float64
	}{
		{"QB", 0, needCeiling}, {"QB", 4, needCeiling}, {"QB", 100, needFloor}, {"QB", 25, 0.8},
		{"K", 0, specialistNeedCeiling}, {"K", 50, specialistNeedFloor}, {"WR", 7, math.Sqrt(3.0 / 7)},
	}
	for _, c := range cases {
		if got := r.needFrom(c.pos, c.own); math.Abs(got-c.want) > 1e-12 {
			t.Errorf("%s holding %.1f: need %.4f, want %.4f", c.pos, c.own, got, c.want)
		}
	}
}

// TestHeldWorthReadsContractAndResign: a club holds a player's worth in
// full where his contract runs (not a void year), his re-sign chance's
// share where his re-signing counts.
func TestHeldWorthReadsContractAndResign(t *testing.T) {
	p := testPack(t, nil)
	worth := []float64{10, 10, 10, 10, 10}
	contract := []ContractYear{{Season: 2027}, {Season: 2028, Void: true}}
	resign := &Resign{Probability: 0.3, Seasons: []int{2029}}
	got := p.heldWorth(worth, contract, resign)
	want := []float64{10, 0, 3}
	for s := range want {
		if got[s] != want[s] {
			t.Fatalf("held %v, want %v", got, want)
		}
	}
}
