package nfldraft

import (
	"math"
	"math/rand/v2"
	"reflect"
	"slices"
	"strings"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// farmImbalance is the neutral overpay an offer asks of a computer team in
// the anti-farming test: a quarter of the larger side.
const farmImbalance = 0.25

// randomOffer is from's random offer to with: up to two of its assets for
// one or two of with's, drawn from what each holds now.
func randomOffer(d draft, r *rand.Rand, from, with string) sides {
	draw := func(team string, lo, hi int) []apitypes.NFLDraftAsset {
		pool := append(d.teamPicks(team), d.teamPlayers(team)...)
		r.Shuffle(len(pool), func(i, j int) { pool[i], pool[j] = pool[j], pool[i] })
		n := min(len(pool), lo+r.IntN(hi-lo+1))
		out := make([]apitypes.NFLDraftAsset, 0, n)
		for _, a := range pool[:n] {
			out = append(out, a.ref)
		}
		return out
	}
	return d.resolveOffer(offerOf(from, with, draw(from, 0, 2), draw(with, 1, 2)))
}

// randomPair is a member team and a computer team, drawn.
func randomPair(d draft, r *rand.Rand) (string, string) {
	teams := d.p.idx.teamOrder
	from := teams[r.IntN(len(teams))]
	with := from
	for with == from {
		with = teams[r.IntN(len(teams))]
	}
	return from, with
}

// imbalance is how much the computer team gives up in the neutral frame,
// dead money included, as a share of the larger side. A trade can gain
// both sides in the neutral frame (a received contract sheds its bonus), so
// the member's own neutral gain is not what farming takes from the team.
func imbalance(d draft, s sides) float64 {
	n := d.p.idx.neutral
	in, out := 0.0, 0.0
	for _, a := range s.gives {
		in += d.p.assetValue(n, a, true)
	}
	for _, a := range s.gets {
		out += d.p.assetValue(n, a, false)
	}
	return -d.p.frameGain(n, s.gives, s.gets) / math.Max(math.Abs(in), math.Abs(out))
}

// TestSameOfferSameAnswer: an offer's answer is fixed by the seed, the team
// and the offer, so asking twice, in a fresh session with the same seed, or
// with the assets listed in another order, gets the same answer.
func TestSameOfferSameAnswer(t *testing.T) {
	for _, v := range valuations {
		t.Run(v.name, func(t *testing.T) {
			p := testPack(t, v.mutate)
			r := rand.New(rand.NewPCG(7, 7))
			for range 200 {
				d := newDraft(p, 42)
				from, with := randomPair(d, r)
				d.st.Members = []string{from}
				s := randomOffer(d, r, from, with)
				first, firstCounter := d.decide(s), d.counter(s)
				again := newDraft(p, 42, from)
				second, secondCounter := again.decide(again.resolveOffer(s.offer)), again.counter(again.resolveOffer(s.offer))
				if !reflect.DeepEqual(first, second) || !reflect.DeepEqual(firstCounter, secondCounter) {
					t.Fatalf("offer %+v answered %+v then %+v", s.offer, first, second)
				}
				shuffled := s.offer
				shuffled.Give, shuffled.Get = slices.Clone(s.offer.Give), slices.Clone(s.offer.Get)
				slices.Reverse(shuffled.Give)
				slices.Reverse(shuffled.Get)
				third := d.decide(d.resolveOffer(shuffled))
				if third.accepted != first.accepted || math.Abs(third.gain-first.gain) > 1e-9 {
					t.Fatalf("offer %+v reordered answered %v (%.6f), want %v (%.6f)", s.offer, third.accepted, third.gain, first.accepted, first.gain)
				}
			}
		})
	}
}

// TestNoFarming: 100 legal offers that ask a computer team to give up a
// quarter more than it gets in the neutral frame are all declined, need
// and window notwithstanding.
func TestNoFarming(t *testing.T) {
	for _, v := range valuations {
		t.Run(v.name, func(t *testing.T) {
			p := testPack(t, v.mutate)
			r := rand.New(rand.NewPCG(11, 11))
			tried := 0
			for attempts := 0; tried < 100; attempts++ {
				if attempts > 200_000 {
					t.Fatalf("found %d lopsided legal offers in %d attempts, want 100", tried, attempts)
				}
				d := newDraft(p, r.Uint64())
				from, with := randomPair(d, r)
				d.st.Members = []string{from}
				s := randomOffer(d, r, from, with)
				if imbalance(d, s) < farmImbalance || len(d.problems(s)) > 0 {
					continue
				}
				tried++
				if verdict := d.decide(s); verdict.accepted {
					t.Fatalf("%s accepted %+v, giving up %.0f%% in the neutral frame", with, s.offer, 100*imbalance(d, s))
				}
				if ok, reasons, _ := d.propose(s.offer); ok || len(reasons) == 0 || reasons[0].Text == "" {
					t.Fatalf("propose %+v answered %v with reasons %+v", s.offer, ok, reasons)
				}
			}
		})
	}
}

// TestCountersClearTheMargin: a counter adds only the member's own assets,
// asks for nothing more, is legal, and the computer team accepts it by
// more than its margin.
func TestCountersClearTheMargin(t *testing.T) {
	for _, v := range valuations {
		t.Run(v.name, func(t *testing.T) {
			p := testPack(t, v.mutate)
			r := rand.New(rand.NewPCG(3, 3))
			found := 0
			for range 400 {
				d := newDraft(p, r.Uint64())
				from, with := randomPair(d, r)
				d.st.Members = []string{from}
				s := randomOffer(d, r, from, with)
				if len(d.problems(s)) > 0 || d.decide(s).accepted {
					continue
				}
				c := d.counter(s)
				if c == nil {
					continue
				}
				found++
				checkCounter(t, d, s.offer, *c)
			}
			if found < 20 {
				t.Fatalf("only %d counters in 400 offers", found)
			}
		})
	}
}

func checkCounter(t *testing.T, d draft, asked, c apitypes.NFLDraftOffer) {
	t.Helper()
	if c.FromTeam != asked.FromTeam || c.WithTeam != asked.WithTeam || !reflect.DeepEqual(c.Get, asked.Get) {
		t.Fatalf("counter %+v changes more than the member's side of %+v", c, asked)
	}
	added := len(c.Give) - len(asked.Give)
	if added < 1 || added > 2 || !reflect.DeepEqual(c.Give[:len(asked.Give)], asked.Give) {
		t.Fatalf("counter %+v adds %d assets to %+v, want one or two", c, added, asked)
	}
	askedPlayers := hasPlayer(d.resolveOffer(asked))
	for _, ref := range c.Give[len(asked.Give):] {
		if ref.Kind == apitypes.NFLDraftAssetKindPlayer && (!askedPlayers || strings.HasPrefix(*ref.PlayerId, prospectPrefix)) {
			t.Fatalf("counter %+v asks for player %s, the offer carried players %v", c, *ref.PlayerId, askedPlayers)
		}
	}
	s := d.resolveOffer(c)
	if problems := d.problems(s); len(problems) > 0 {
		t.Fatalf("counter %+v is illegal: %+v", c, problems)
	}
	if v := d.decide(s); !v.accepted || v.gain <= v.margin {
		t.Fatalf("counter %+v answered %v, gain %.2f against margin %.2f", c, v.accepted, v.gain, v.margin)
	}
}

// TestDeclinesCarryReasons: every decline says why in words, the largest
// term of the trade among them.
func TestDeclinesCarryReasons(t *testing.T) {
	d := newDraft(testPack(t, nil), 1, "TEN")
	ok, reasons, _ := d.propose(offerOf("TEN", "CLE", assets(pickOf(2027, 2, "TEN")), assets(pickOf(2027, 1, "CLE"))))
	if ok || len(reasons) != 2 {
		t.Fatalf("answered %v with %+v, want a decline with a lead and the largest term", ok, reasons)
	}
	if reasons[0].Code != apitypes.NFLDraftReasonCodeValueShort || reasons[0].Amount == nil || *reasons[0].Amount <= 0 {
		t.Fatalf("lead reason %+v, want value_short with the points missing", reasons[0])
	}
	for _, r := range reasons {
		if r.Text == "" || r.Team != "CLE" {
			t.Fatalf("reason %+v, want words about CLE", r)
		}
	}
}

// TestPreviewHidesTheVerdict: a preview reads the same whether the team
// would say yes or no.
func TestPreviewHidesTheVerdict(t *testing.T) {
	d := newDraft(testPack(t, nil), 1, "TEN")
	preview := d.preview(offerOf("TEN", "CLE", assets(pickOf(2027, 2, "TEN")), assets(pickOf(2027, 1, "CLE"))))
	if !preview.Legal || len(preview.Problems) != 0 {
		t.Fatalf("preview %+v, want legal with no problems", preview)
	}
	for _, r := range preview.Problems {
		if r.Code == apitypes.NFLDraftReasonCodeValueShort || r.Code == apitypes.NFLDraftReasonCodeFrameGain {
			t.Fatalf("preview reveals the verdict: %+v", r)
		}
	}
}
