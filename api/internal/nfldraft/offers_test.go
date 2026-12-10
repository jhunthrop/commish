package nfldraft

import (
	"strings"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// The offer gate (Lane 322 brief): over 200 seeded drafts on a real pack,
// round 1 member turns see an offer on at least half and 0.8 to 2.5 on
// average, rounds 2 and 3 on at least a quarter, rounds 4 to 7 less often
// than round 1.
const (
	roundOneShare     = 0.50
	roundOneMeanFloor = 0.8
	roundOneMeanCap   = 2.5
	dayTwoShare       = 0.25
)

// offerTally is offers per member turn, by round.
type offerTally struct {
	turns, withOffer, offers map[int]int
}

func (o offerTally) share(rounds ...int) float64 {
	turns, with := 0, 0
	for _, r := range rounds {
		turns += o.turns[r]
		with += o.withOffer[r]
	}
	if turns == 0 {
		return 0
	}
	return float64(with) / float64(turns)
}

func (o offerTally) mean(round int) float64 {
	if o.turns[round] == 0 {
		return 0
	}
	return float64(o.offers[round]) / float64(o.turns[round])
}

// memberDraft is run i of a member draft on a pack: one team, run i's seed,
// every round, the member taking the computer's choice for its team. Each
// member turn reports its offers to turn, which names an offer to accept
// or none ("") to decline them all by picking.
func memberDraft(t testing.TB, p *Pack, i int, turn func(d draft, overall int, offers []apitypes.NFLDraftEvent) string) draft {
	t.Helper()
	member := p.idx.teamOrder[i%len(p.idx.teamOrder)]
	st := newState(p, []string{member}, p.rounds(), string(apitypes.NFLDraftSessionCreateSpeedInstant), rng(uint64(i), "member-run", p.Version).Uint64())
	d := draft{p: p, st: &st}
	events := d.offerMember()
	for !d.done() {
		overall, team, _ := d.onClock()
		if !d.isMember(team) {
			got, err := d.advance(apitypes.NFLDraftAdvanceInputUntilMember)
			if err != nil {
				t.Fatal(err)
			}
			events = got
			continue
		}
		if accept := turn(d, overall, offersIn(events)); accept != "" {
			if err := d.answer(accept, true); err != nil {
				t.Fatal(err)
			}
			events = nil
			continue
		}
		got, err := d.pickMember(d.choose(team, overall, nil).ProspectID)
		if err != nil {
			t.Fatal(err)
		}
		events = got
	}
	return d
}

func offersIn(events []apitypes.NFLDraftEvent) []apitypes.NFLDraftEvent {
	var out []apitypes.NFLDraftEvent
	for _, e := range events {
		if e.Kind == apitypes.NFLDraftEventKindOffer {
			out = append(out, e)
		}
	}
	return out
}

// TestOffersReachTheMember: the computer calls the member on the clock as
// often as the gate asks, round by round, and every offer reads right.
func TestOffersReachTheMember(t *testing.T) {
	p := realPack(t)
	tally := offerTally{turns: map[int]int{}, withOffer: map[int]int{}, offers: map[int]int{}}
	for i := range gradeRuns {
		memberDraft(t, p, i, func(d draft, overall int, offers []apitypes.NFLDraftEvent) string {
			round := p.Order.Picks[overall-1].Round
			tally.turns[round]++
			tally.offers[round] += len(offers)
			if len(offers) > 0 {
				tally.withOffer[round]++
			}
			if len(offers) != len(d.st.Pending) || len(offers) > maxOffers {
				t.Fatalf("pick %d: %d offer events, %d pending", overall, len(offers), len(d.st.Pending))
			}
			for _, po := range d.st.Pending {
				checkOfferWords(t, d, overall, po)
			}
			return ""
		})
	}
	for r := 1; r <= p.rounds(); r++ {
		t.Logf("round %d: %d member turns, an offer on %.0f%%, %.2f offers a turn", r, tally.turns[r], 100*tally.share(r), tally.mean(r))
	}
	if s := tally.share(1); s < roundOneShare {
		t.Errorf("round 1: an offer on %.0f%% of turns, want %.0f%% or more", 100*s, 100*roundOneShare)
	}
	if m := tally.mean(1); m < roundOneMeanFloor || m > roundOneMeanCap {
		t.Errorf("round 1: %.2f offers a turn, want %.1f to %.1f", m, roundOneMeanFloor, roundOneMeanCap)
	}
	for _, r := range []int{2, 3} {
		if s := tally.share(r); s < dayTwoShare {
			t.Errorf("round %d: an offer on %.0f%% of turns, want %.0f%% or more", r, 100*s, 100*dayTwoShare)
		}
	}
	if late := tally.share(4, 5, 6, 7); late >= tally.share(1) {
		t.Errorf("rounds 4 to 7: an offer on %.0f%%, want under round 1's %.0f%%", 100*late, 100*tally.share(1))
	}
}

// checkOfferWords: the first reason names the team, its need and the
// prospect, the second the member's gain, and the offer carries the need.
func checkOfferWords(t *testing.T, d draft, overall int, po PendingOffer) {
	t.Helper()
	if len(po.Reasons) != 2 || po.NeedPosition == "" {
		t.Fatalf("offer %s: %d reasons, need %q", po.ID, len(po.Reasons), po.NeedPosition)
	}
	first, second := po.Reasons[0].Text, po.Reasons[1].Text
	name := d.p.teamName(po.Offer.WithTeam)
	want := name + " needs " + positionWords(po.NeedPosition).withArticle + " and wants No. "
	if !strings.HasPrefix(first, want) {
		t.Fatalf("offer at %d reads %q, want it to start %q", overall, first, want)
	}
	if !strings.HasPrefix(second, "You get ") || po.Reasons[1].Amount == nil || *po.Reasons[1].Amount < points(offerPremium) {
		t.Fatalf("offer at %d: second reason %q amount %v", overall, second, po.Reasons[1].Amount)
	}
	for _, text := range []string{first, second} {
		if strings.ContainsAny(text, ";—") {
			t.Fatalf("offer words %q carry a semicolon or an em dash", text)
		}
	}
}

// TestOfferWindowWidensAtTheTop: the window is widest at pick 1 and holds
// at its base from the end of round 1.
func TestOfferWindowWidensAtTheTop(t *testing.T) {
	if offerWindow(1) <= offerWindow(20) || offerWindow(32) != offerWindowBase || offerWindow(100) != offerWindowBase {
		t.Fatalf("windows %d, %d, %d, %d", offerWindow(1), offerWindow(20), offerWindow(32), offerWindow(100))
	}
}
