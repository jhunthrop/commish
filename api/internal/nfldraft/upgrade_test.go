package nfldraft

import (
	"encoding/json"
	"math"
	"testing"
)

// The upgrade rule's hand cases (Lanes 329 and 331), the same numbers as
// research/tests/test_draftsim_upgrade.py: a club holding quarterbacks of
// 30 and 5, season weights 1 and 0.5, the free-agency share 0.5.

const handShare = 0.5

func upgradePack() *Pack {
	share := handShare
	return &Pack{Seasons: []int{2027, 2028}, FreeAgencyShare: &share}
}

func handQB(id string, worth float64, cap, bonus int64) *Player {
	return &Player{PlayerID: id, Position: "QB", WorthBySeason: []float64{worth, worth},
		Contract: []ContractYear{{Season: 2027, CapNumber: cap, ProratedBonus: bonus}, {Season: 2028, CapNumber: cap}}}
}

func handFrame(club map[string][]float64) frame {
	return frame{weights: []float64{1, 0.5}, need: map[string]float64{"QB": 1.6}, club: clubHoldings{"QB": club}}
}

var (
	handClub     = map[string][]float64{"a": {30, 30}, "b": {5, 5}}
	handIncoming = handQB("x", 40, 50e6, 10e6)
	handStarter  = handQB("a", 30, 20e6, 0)
)

func near(t *testing.T, what string, got, want float64) {
	t.Helper()
	if math.Abs(got-want) > 1e-9 {
		t.Errorf("%s: %.6f, want %.6f", what, got, want)
	}
}

func TestUpgradeHandCases(t *testing.T) {
	p, f := upgradePack(), handFrame(handClub)
	in, out := asset{player: handIncoming}, asset{player: handStarter}
	// On the field 10 + 5 = 15, cost 40 + 25 = 65; need does not multiply,
	// and the receiving side has no asymmetry.
	near(t, "receiving", p.frameGain(f, []asset{in}, nil), -50)
	near(t, "receiving, one asset", p.playerValue(f, handIncoming, true), -50)
	// On the field -(25 + 12.5) = -37.5, cap saved 0.5 x 20 this season (at
	// the share) and 0.5 x 20 next season (in full).
	near(t, "holding", p.frameGain(f, nil, []asset{out}), -17.5)
	near(t, "holding, one asset", -p.playerValue(f, handStarter, false), -17.5)
	// Jointly the starter goes from 30 to 40: +15, then -65 + 20.
	near(t, "one position, jointly", p.frameGain(f, []asset{in}, []asset{out}), -30)
	// A club that does not hold him (the neutral one) loses his upgrade over
	// it: -(20 + 10), cap 0.5 x 50 + 0.5 x 50 saved, 10 of bonus dead.
	neutral := handFrame(map[string][]float64{"m": {20, 20}})
	near(t, "sent by a club that does not hold him", p.frameGain(neutral, nil, []asset{in}), -30+50-10)
	// Re-sign rights follow the upgrade: 15 on the field at no cost, then
	// 0.5 x 0.5 x max(0, 10 - 5).
	rights := handQB("r", 40, 0, 0)
	rights.Resign = &Resign{Probability: 0.5, ExpectedAPY: 5e6, Seasons: []int{2028}}
	rights.Contract = []ContractYear{{Season: 2027}, {Season: 2028}}
	near(t, "re-sign rights", p.frameGain(f, []asset{{player: rights}}, nil), 16.25)
}

// TestFreeAgencyShareReadsAbsentAsOne: a pack without the share saves a
// sent player's cap in full.
func TestFreeAgencyShareReadsAbsentAsOne(t *testing.T) {
	var p Pack
	if err := json.Unmarshal([]byte(`{"seasons":[2027,2028]}`), &p); err != nil {
		t.Fatal(err)
	}
	if got := p.freeAgencyShare(); got != 1 {
		t.Errorf("an absent share reads %v, want 1", got)
	}
	near(t, "holding without a share", p.frameGain(handFrame(handClub), nil, []asset{{player: handStarter}}), -37.5+20+10)
}

func TestMedianClubTakesEachSlotsMedian(t *testing.T) {
	p := &Pack{Seasons: []int{2027}, Teams: []Team{{Team: "A"}, {Team: "B"}}}
	clubs := map[string]clubHoldings{
		"A": {"WR": {"1": {9}, "2": {3}}},
		"B": {"WR": {"3": {5}}},
	}
	got := medianClub(p, clubs)["WR"]
	for slot, want := range map[string]float64{"median:WR:1": 7, "median:WR:2": 1.5, "median:WR:3": 0} {
		near(t, slot, got[slot][0], want)
	}
}

// TestSessionMovesReachTheClub: a prospect a club drafts joins its
// holdings, and a veteran traded away leaves them.
func TestSessionMovesReachTheClub(t *testing.T) {
	p := testPack(t, nil)
	d := newDraft(p, 1, "DAL")
	pr := p.idx.byRank[0]
	d.record(1, "DAL", pr)
	if _, ok := d.clubOf("DAL")[pr.Position][prospectPrefix+pr.ProspectID]; !ok {
		t.Fatalf("Dallas's holdings miss its pick %s", pr.Name)
	}
	if _, ok := p.idx.clubs["DAL"][pr.Position][prospectPrefix+pr.ProspectID]; ok {
		t.Fatal("the session's pick reached the pack's start holdings")
	}
	d.st.PlayerTeam["00-0099020"] = "KC"
	if _, ok := d.clubOf("DAL")["QB"]["00-0099020"]; ok {
		t.Fatal("a quarterback traded away is still Dallas's")
	}
	if _, ok := d.clubOf("KC")["QB"]["00-0099020"]; !ok {
		t.Fatal("a quarterback traded in is not Kansas City's")
	}
}
