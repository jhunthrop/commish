package nfldraft

import (
	"encoding/json"
	"math"
	"testing"
)

// The upgrade rule's hand cases (Lanes 329, 332 and 333), the same numbers
// as research/tests/test_draftsim_upgrade.py: a club holding veteran
// quarterbacks of 30 and 5, season weights 1 and 0.5, p[QB] = 2, so its
// premium-scaled holdings are 60 and 10.

func upgradePack() *Pack {
	return &Pack{Seasons: []int{2027, 2028}, PositionPremium: map[string]float64{"QB": 2}}
}

// handQB is a veteran quarterback: his trade worth is his worth.
func handQB(id string, worth float64, cap, bonus int64) *Player {
	return &Player{PlayerID: id, Position: "QB", WorthBySeason: []float64{worth, worth},
		TradeWorthBySeason: []float64{worth, worth},
		Contract:           []ContractYear{{Season: 2027, CapNumber: cap, ProratedBonus: bonus}, {Season: 2028, CapNumber: cap}}}
}

func handFrame(club map[string][]float64) frame {
	return frame{weights: []float64{1, 0.5}, need: map[string]float64{"QB": 1.6}, club: clubHoldings{"QB": club}}
}

var (
	handClub     = map[string][]float64{"a": {60, 60}, "b": {10, 10}}
	handIncoming = handQB("x", 40, 50e6, 10e6)
	handStarter  = func() *Player { pl := handQB("a", 30, 20e6, 0); pl.Age = 31; return pl }()
	handSeller   = &SellerRule{RebuildDiscount: 0.5, RebuildAge: 30}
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
	// On the field (80 - 60) + 0.5 x 20 = 30, cost 40 + 25 = 65; need does not multiply.
	near(t, "receiving", p.frameGain(f, []asset{in}, nil), -35)
	near(t, "receiving, one asset", p.playerValue(f, handIncoming, true), -35)
	// On the field -(50 + 25) = -75, cap saved 20 + 10.
	near(t, "holding", p.frameGain(f, nil, []asset{out}), -45)
	near(t, "holding, one asset", -p.playerValue(f, handStarter, false), -45)
	// Jointly the starter goes from 60 to 80: +30, then -65 + 30.
	near(t, "one position, jointly", p.frameGain(f, []asset{in}, []asset{out}), -5)
	// A club that does not hold him (the neutral one) loses his upgrade over
	// it: -(40 + 20), cap 75 saved, 10 of bonus dead.
	neutral := handFrame(map[string][]float64{"m": {40, 40}})
	near(t, "sent by a club that does not hold him", p.frameGain(neutral, nil, []asset{in}), -60+75-10)
	// Re-sign rights follow the upgrade: 30 on the field at no cost, then
	// 0.5 x 0.5 x max(0, 20 - 15).
	rights := handQB("r", 40, 0, 0)
	rights.Resign = &Resign{Probability: 0.5, ExpectedAPY: 15e6, Seasons: []int{2028}}
	rights.Contract = []ContractYear{{Season: 2027}, {Season: 2028}}
	near(t, "re-sign rights", p.frameGain(f, []asset{{player: rights}}, nil), 31.25)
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

func TestPremiumAndShareReadAbsentAsOne(t *testing.T) {
	var p Pack
	if err := json.Unmarshal([]byte(`{"seasons":[2027]}`), &p); err != nil {
		t.Fatal(err)
	}
	if got := p.premiumOf("QB"); got != 1 {
		t.Errorf("an absent premium reads %v, want 1", got)
	}
	if got := p.freeAgencyShare(); got != 1 {
		t.Errorf("an absent free-agency share reads %v, want 1", got)
	}
}

// TestFreeAgencyShareHandCases: a club sending a player saves his
// draft-year cap at the share only; receiving is unchanged.
func TestFreeAgencyShareHandCases(t *testing.T) {
	p, f := upgradePack(), handFrame(handClub)
	share := 0.1
	p.FreeAgencyShare = &share
	// On the field -(50 + 25) = -75, cap saved 0.1 x 20 + 0.5 x 20.
	near(t, "holding", p.frameGain(f, nil, []asset{{player: handStarter}}), -63)
	near(t, "receiving", p.frameGain(f, []asset{{player: handIncoming}}, nil), -35)
}

// TestTheRuleReadsTradeWorth: a veteran's contract-blended worth is what
// the upgrade reads (Lane 332): (120 - 60) + 0.5 x 60 = 90, cost 65.
func TestTheRuleReadsTradeWorth(t *testing.T) {
	p, f := upgradePack(), handFrame(handClub)
	veteran := handQB("v", 40, 50e6, 10e6)
	veteran.TradeWorthBySeason = []float64{60, 60}
	near(t, "receiving at trade worth", p.frameGain(f, []asset{{player: veteran}}, nil), 25)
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

// TestThePremiumAppliesInVeteranSeasonsOnly (Lane 333): an option season
// reads as a rookie deal, and a rookie deal reads at 1 in every season.
func TestThePremiumAppliesInVeteranSeasonsOnly(t *testing.T) {
	p, f := upgradePack(), handFrame(handClub)
	optioned := handQB("o", 40, 50e6, 10e6)
	optioned.VeteranBySeason = []bool{false, true}
	// Season 0: 40 against 60 adds nothing; season 1 at 80: 0.5 x 20 = 10.
	near(t, "option season", p.frameGain(f, []asset{{player: optioned}}, nil), 10-65)
	rookie := handQB("r", 40, 50e6, 10e6)
	rookie.TradeWorthBySeason = nil
	near(t, "rookie deal", p.frameGain(f, []asset{{player: rookie}}, nil), -65)
}

// TestTheSellerRule (Lane 333): a rebuild club discounts an old veteran it
// sends past the first season; a younger one and a received one are
// unchanged.
func TestTheSellerRule(t *testing.T) {
	p, f := upgradePack(), handFrame(handClub)
	f.seller = handSeller
	// He reads 60 then 30: on the field -(50 + 0.5 x 20) = -60, cap saved 30.
	near(t, "old veteran sent", p.frameGain(f, nil, []asset{{player: handStarter}}), -30)
	near(t, "old veteran, one asset", -p.playerValue(f, handStarter, false), -30)
	young := *handStarter
	young.Age = 29
	near(t, "younger veteran sent", p.frameGain(f, nil, []asset{{player: &young}}), -45)
	old := *handIncoming
	old.Age = 33
	near(t, "received", p.frameGain(f, []asset{{player: &old}}, nil), -35)
}

// TestTheSellerRuleIsARebuildClubs: only a rebuild window's frame carries it.
func TestTheSellerRuleIsARebuildClubs(t *testing.T) {
	p := &Pack{SellerRule: handSeller}
	if sellerFor(p, "rebuild") != handSeller || sellerFor(p, "contend") != nil || sellerFor(p, "middle") != nil {
		t.Fatal("the seller rule must read in a rebuild club's frame only")
	}
}

// TestGoingRateHandCase (Lane 333 amendment A3): the mean receiving value
// over the five clubs it is largest for, his own club excluded. He reads
// 80 a season at p[QB] = 2 and costs 65: 55 at an empty club, 40 over a
// starter of 10, -35 over 60, -50 over 70, -65 over 90.
func TestGoingRateHandCase(t *testing.T) {
	p := upgradePack()
	pl := *handIncoming
	pl.Team = "OWN"
	clubs := map[string]clubHoldings{
		"OWN": {}, "E": {}, "H": {}, "B": {"QB": {"b": {10, 10}}}, "A": {"QB": {"a": {60, 60}}},
		"F": {"QB": {"f": {70, 70}}}, "G": {"QB": {"g": {90, 90}}},
	}
	teams := []string{"OWN", "A", "B", "E", "F", "G", "H"}
	near(t, "going rate", p.goingRateIn(clubs, teams, []float64{1, 0.5}, &pl), (55+55+40-35-50)/5.0)
	near(t, "fewer clubs than five", p.goingRateIn(clubs, []string{"OWN", "A", "B"}, []float64{1, 0.5}, &pl), (40-35)/2.0)
}

// TestTheSellerFloor (Lane 333 amendment A3): a rebuild club holds an old
// veteran at no less than the floor times his going rate. The rule reads
// him at 30; a going rate of 50 lifts him to 40 at a floor of 0.8, not at
// 0.5.
func TestTheSellerFloor(t *testing.T) {
	p, f := upgradePack(), handFrame(handClub)
	p.idx.going = map[string]float64{handStarter.PlayerID: 50}
	for _, c := range []struct{ floor, want float64 }{{0.8, 40}, {0.5, 30}} {
		rule := *handSeller
		rule.GoingRateFloor = c.floor
		f.seller = &rule
		near(t, "held", p.playerValue(f, handStarter, false), c.want)
		near(t, "sent", p.frameGain(f, nil, []asset{{player: handStarter}}), -c.want)
	}
	young := *handStarter
	young.Age = 29
	near(t, "younger veteran, no floor", p.frameGain(f, nil, []asset{{player: &young}}), -45)
}
