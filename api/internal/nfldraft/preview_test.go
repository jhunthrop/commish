package nfldraft

import (
	"math"
	"math/rand/v2"
	"reflect"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// pointsSlack is the rounding a sum of values rounded to a tenth can carry.
const pointsSlack = 0.05

// TestPreviewCarriesABandNotTheNumbers: a preview's outlook is likely_yes
// exactly when the club takes the offer, and no reason in it carries the
// club's own measure (Lane 325).
func TestPreviewCarriesABandNotTheNumbers(t *testing.T) {
	for _, v := range valuations {
		t.Run(v.name, func(t *testing.T) {
			p := testPack(t, v.mutate)
			r := rand.New(rand.NewPCG(5, 5))
			seen := map[apitypes.NFLDraftOutlook]int{}
			for range 300 {
				d := newDraft(p, r.Uint64())
				from, with := randomPair(d, r)
				d.st.Members = []string{from}
				s := randomOffer(d, r, from, with)
				pv := d.preview(s.offer, false)
				if !pv.Legal {
					if pv.Outlook != nil {
						t.Fatalf("an illegal offer %+v carries outlook %s", s.offer, *pv.Outlook)
					}
					continue
				}
				if pv.Outlook == nil {
					t.Fatalf("a legal offer %+v carries no outlook", s.offer)
				}
				seen[*pv.Outlook]++
				if yes := *pv.Outlook == apitypes.NFLDraftOutlookLikelyYes; yes != d.decide(s).accepted {
					t.Fatalf("offer %+v reads %s, decide says %v", s.offer, *pv.Outlook, d.decide(s).accepted)
				}
				for _, problem := range pv.Problems {
					if problem.Code == apitypes.NFLDraftReasonCodeValueShort || problem.Code == apitypes.NFLDraftReasonCodeFrameGain {
						t.Fatalf("preview reveals the measure: %+v", problem)
					}
				}
				if pv.Fill != nil {
					t.Fatalf("a preview that did not ask for fill carries one")
				}
			}
			for _, band := range []apitypes.NFLDraftOutlook{apitypes.NFLDraftOutlookLikelyYes, apitypes.NFLDraftOutlookClose, apitypes.NFLDraftOutlookUnlikely} {
				if seen[band] == 0 {
					t.Fatalf("no offer read %s in 300 (seen %v)", band, seen)
				}
			}
		})
	}
}

// TestOutlookBands: a decline within the close band reads close, one past
// it unlikely.
func TestOutlookBands(t *testing.T) {
	d := newDraft(testPack(t, nil), 1, "TEN")
	s := d.resolveOffer(offerOf("TEN", "CLE", assets(pickOf(2027, 2, "TEN")), assets(pickOf(2027, 1, "CLE"))))
	band := math.Max(closeFloor, closeShare*d.neutralSize(s))
	cases := []struct {
		v    verdict
		want apitypes.NFLDraftOutlook
	}{
		{verdict{accepted: true, gain: 5, margin: 1}, apitypes.NFLDraftOutlookLikelyYes},
		{verdict{gain: 1 - band, margin: 1}, apitypes.NFLDraftOutlookClose},
		{verdict{gain: 1 - band - 0.5, margin: 1}, apitypes.NFLDraftOutlookUnlikely},
	}
	for _, c := range cases {
		if got := d.outlook(s, c.v); got != c.want {
			t.Errorf("verdict %+v reads %s, want %s (band %.2f)", c.v, got, c.want, band)
		}
	}
}

// TestValuesAddUpToTheBalance: every asset both clubs hold carries a value,
// and the offer's get side less its give side is its neutral balance.
func TestValuesAddUpToTheBalance(t *testing.T) {
	p := testPack(t, nil)
	r := rand.New(rand.NewPCG(9, 9))
	for range 100 {
		d := newDraft(p, r.Uint64())
		from, with := randomPair(d, r)
		d.st.Members = []string{from}
		s := randomOffer(d, r, from, with)
		pv := d.preview(s.offer, false)
		values := map[string]float64{}
		for _, v := range *pv.Values {
			values[v.Team+"|"+refKey(v.Asset)] = v.Points
		}
		held := len(d.teamPicks(from)) + len(d.teamPlayers(from)) + len(d.teamPicks(with)) + len(d.teamPlayers(with))
		if len(values) != held {
			t.Fatalf("%d values for %d assets held", len(values), held)
		}
		sum := 0.0
		for _, a := range s.offer.Get {
			sum += values[with+"|"+refKey(a)]
		}
		for _, a := range s.offer.Give {
			sum -= values[from+"|"+refKey(a)]
		}
		slack := pointsSlack * float64(len(s.offer.Give)+len(s.offer.Get)+1)
		if math.Abs(sum-pv.NeutralBalance) > slack {
			t.Fatalf("offer %+v: values add to %.2f, balance %.2f", s.offer, sum, pv.NeutralBalance)
		}
	}
}

// TestEmptyPreview: an offer with nothing on either side reads legal with
// no outlook, and still carries the values.
func TestEmptyPreview(t *testing.T) {
	d := newDraft(testPack(t, nil), 1, "TEN")
	o := offerOf("TEN", "CLE", nil, nil)
	if fields := d.checkOffer(o, true); fields != nil {
		t.Fatalf("an empty preview refused: %v", fields)
	}
	if fields := d.checkOffer(o, false); fields == nil {
		t.Fatal("an empty offer sent, want refused")
	}
	pv := d.preview(o, true)
	if !pv.Legal || pv.Outlook != nil || pv.Fill != nil || len(*pv.Values) == 0 {
		t.Fatalf("empty preview %+v, want legal, values, no outlook or fill", pv)
	}
}

// TestFillMakesItWork: fill is the counter, the club takes it, and it adds
// only to the member's side; an offer the club takes fills as itself.
func TestFillMakesItWork(t *testing.T) {
	for _, v := range valuations {
		t.Run(v.name, func(t *testing.T) {
			p := testPack(t, v.mutate)
			r := rand.New(rand.NewPCG(3, 3))
			filled, kept := 0, 0
			for range 400 {
				d := newDraft(p, r.Uint64())
				from, with := randomPair(d, r)
				d.st.Members = []string{from}
				s := randomOffer(d, r, from, with)
				pv := d.preview(s.offer, true)
				if pv.Outlook == nil {
					continue
				}
				if *pv.Outlook == apitypes.NFLDraftOutlookLikelyYes {
					kept++
					if pv.Fill == nil || !reflect.DeepEqual(*pv.Fill, s.offer) {
						t.Fatalf("an offer the club takes fills as %+v", pv.Fill)
					}
					continue
				}
				if !reflect.DeepEqual(pv.Fill, d.counter(s)) {
					t.Fatalf("fill %+v is not the counter %+v", pv.Fill, d.counter(s))
				}
				if pv.Fill == nil {
					continue
				}
				filled++
				checkCounter(t, d, s.offer, *pv.Fill)
				again := d.preview(*pv.Fill, false)
				if again.Outlook == nil || *again.Outlook != apitypes.NFLDraftOutlookLikelyYes {
					t.Fatalf("the filled offer %+v reads %v", *pv.Fill, again.Outlook)
				}
			}
			if filled < 20 || kept == 0 {
				t.Fatalf("filled %d and kept %d of 400 offers", filled, kept)
			}
		})
	}
}

// TestSuitorsOnlyOnTheClock: the preview names the computer's suitors for
// the member's pick on the clock, and none when the member is not on it.
func TestSuitorsOnlyOnTheClock(t *testing.T) {
	p := testPack(t, nil)
	for _, team := range p.idx.teamOrder {
		d := newDraft(p, 1, team)
		overall, onClock, _ := d.onClock()
		got := *d.preview(offerOf(team, otherTeam(p, team), nil, nil), false).Suitors
		if onClock != team {
			if len(got) != 0 {
				t.Fatalf("%s is not on the clock and has suitors %+v", team, got)
			}
			continue
		}
		want := d.suitors(overall, team, offerWindow(overall), true)
		if len(got) != len(want) {
			t.Fatalf("%d suitors, want %d", len(got), len(want))
		}
		for i, up := range want {
			if got[i].Team != up.team || got[i].Pick != up.pick || got[i].ProspectId != up.target.ProspectID || got[i].Need == apitypes.NFLDraftNeedLevelLow {
				t.Fatalf("suitor %+v, want %s at %d for %s with a need", got[i], up.team, up.pick, up.target.Name)
			}
		}
	}
}

func otherTeam(p *Pack, team string) string {
	for _, other := range p.idx.teamOrder {
		if other != team {
			return other
		}
	}
	return ""
}
