package nfldraft

import (
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// The founder's trades (Lane 333 amendment A3) on a real pack: the Chargers
// as the member, the Jets answering. No. 4 is the Jets' pick from
// Indianapolis.

const (
	goingRateLowFirsts  = 2.0
	goingRateHighFirsts = 3.0
	jetsSecondFirst     = 11
)

// herbertOffer is the Chargers giving give for get from the Jets, the
// Chargers the member.
func herbertOffer(t *testing.T, give, get []apitypes.NFLDraftAsset) (draft, apitypes.NFLDraftOffer) {
	t.Helper()
	p := realPack(t)
	herbert := playerNamed(p, "Justin Herbert")
	if herbert == nil || herbert.Team != "LAC" {
		t.Fatal("the pack has no Justin Herbert on the Chargers")
	}
	d := newDraft(p, 1, "LAC")
	o := offerOf("LAC", "NYJ", append(give, playerOf(herbert.PlayerID)), get)
	if problems := d.problems(d.resolveOffer(o)); len(problems) > 0 {
		t.Fatalf("the offer is illegal: %+v", problems)
	}
	return d, o
}

func logAnswer(t *testing.T, d draft, what string, o apitypes.NFLDraftOffer) bool {
	t.Helper()
	s := d.resolveOffer(o)
	v := d.decide(s)
	ok, reasons, counter := d.propose(o)
	t.Logf("%s: accepted %v, Jets gain %.1f margin %.1f, neutral short %.1f, balance for the Chargers %.1f, %s",
		what, ok, v.gain, v.margin, d.neutralShort(s), d.neutralBalance(s), reasons[0].Text)
	if counter != nil {
		c := d.resolveOffer(*counter)
		t.Logf("counter: the Chargers give %s for %s", d.p.labels(c.gives), d.p.labels(c.gets))
	}
	return ok
}

// TestFounderTradeNumberOneAndHerbertForFour: No. 1 and Herbert for No. 4.
func TestFounderTradeNumberOneAndHerbertForFour(t *testing.T) {
	d, o := herbertOffer(t, assets(pickOf(2027, 1, "LAC")), assets(pickOf(2027, 1, "IND")))
	if !logAnswer(t, d, "No. 1 and Herbert for No. 4", o) {
		t.Error("the Jets turn down No. 1 and Herbert for No. 4")
	}
}

// TestFounderTradeHerbertForFour: Herbert alone for No. 4.
func TestFounderTradeHerbertForFour(t *testing.T) {
	d, o := herbertOffer(t, nil, assets(pickOf(2027, 1, "IND")))
	if !logAnswer(t, d, "Herbert for No. 4", o) {
		t.Error("the Jets turn down Herbert for No. 4")
	}
}

// TestFounderTradeHerbertForFourAndEleven reports the Chargers asking for
// No. 4 and No. 11 for Herbert; it asserts nothing.
func TestFounderTradeHerbertForFourAndEleven(t *testing.T) {
	d, _ := herbertOffer(t, nil, nil)
	var eleven *apitypes.NFLDraftAsset
	for _, a := range d.teamPicks("NYJ") {
		if a.overall == jetsSecondFirst {
			eleven = &a.ref
		}
	}
	if eleven == nil {
		t.Skipf("the Jets do not hold No. %d in this pack", jetsSecondFirst)
	}
	_, o := herbertOffer(t, nil, assets(pickOf(2027, 1, "IND"), *eleven))
	logAnswer(t, d, "Herbert for No. 4 and No. 11", o)
}

// TestGoingRatesHoldTheAnchors: Herbert's going rate is 2 to 3 mean 2028
// firsts, and the contenders still turn down 5 firsts for their
// quarterbacks (Crosby and Collins: TestStartersAreNotGivenAway).
func TestGoingRatesHoldTheAnchors(t *testing.T) {
	p := realPack(t)
	firsts := p.goingRate(playerNamed(p, "Justin Herbert")) / anchorFirstValue(p)
	t.Logf("Herbert's going rate: %.2f mean 2028 firsts", firsts)
	if firsts < goingRateLowFirsts || firsts > goingRateHighFirsts {
		t.Errorf("Herbert's going rate is %.2f firsts, want %.1f to %.1f", firsts, goingRateLowFirsts, goingRateHighFirsts)
	}
	for team, name := range contenders {
		r := contenderOffer(p, playerNamed(p, name))
		t.Logf("%s %s from %s %v: gain %.1f, accepted %v", team, name, r.Asker, r.Picks, r.Gain, r.Accepted)
		if r.Accepted {
			t.Errorf("%s takes 5 firsts for %s", team, name)
		}
	}
}
