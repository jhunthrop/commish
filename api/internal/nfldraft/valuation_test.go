package nfldraft

import (
	"math"
	"testing"
)

// targetReference is the amended contracts §2 rule written out plainly: at
// a slot, among prospects with board_rank >= slot, the highest need x
// weighted rookie-deal worth (ties to the better board rank); the pick is
// worth that prospect's weighted worth less the slot's weighted rookie cap.
func targetReference(p *Pack, f frame, slot int) (float64, bool) {
	var chosen *Prospect
	best := 0.0
	for i := range p.Prospects {
		pr := &p.Prospects[i]
		if pr.BoardRank < slot {
			continue
		}
		score := f.needOf(pr.Position) * rookieWorth(f, pr)
		if chosen == nil || score > best || (score == best && pr.BoardRank < chosen.BoardRank) {
			chosen, best = pr, score
		}
	}
	if chosen == nil {
		return 0, false
	}
	value := rookieWorth(f, chosen)
	for s := range rookieDealSeasons {
		value -= f.weights[s] * float64(p.rookieCap(slot, s)) * pointsPerDollar
	}
	return value, true
}

func allFrames(p *Pack) map[string]frame {
	out := map[string]frame{"neutral": p.idx.neutral}
	for team, f := range p.idx.frames {
		out[team] = f
	}
	return out
}

// TestTargetRule: without the fallback each current pick is worth the
// prospect the team's rule would take there, need choosing him but never
// multiplying the pick, and that differs from slot_value somewhere.
func TestTargetRule(t *testing.T) {
	p := testPack(t, nil)
	differs := false
	for name, f := range allFrames(p) {
		if f.pickValue == nil {
			t.Fatalf("%s has no target values without the trade:margin fallback", name)
		}
		for slot := 1; slot <= len(p.Order.Picks); slot++ {
			want, ok := targetReference(p, f, slot)
			if !ok {
				t.Fatalf("%s slot %d has no prospect in the fixture", name, slot)
			}
			a := asset{overall: slot}
			if got := p.pickValue(f, a); math.Abs(got-want) > 1e-9 {
				t.Fatalf("%s slot %d valued %.6f, want %.6f", name, slot, got, want)
			}
			if math.Abs(want-weighted(f.weights, p.SlotValue[slot-1].SurplusBySeason)) > 0.05 {
				differs = true
			}
		}
	}
	if !differs {
		t.Fatal("the target rule matched slot_value at every slot, so the test cannot tell them apart")
	}
}

// TestTargetRuleFallsBackPastTheBoard: a slot with no prospect left on the
// board takes slot_value.
func TestTargetRuleFallsBackPastTheBoard(t *testing.T) {
	p := testPack(t, func(p *Pack) { p.Prospects = p.Prospects[:5] })
	f := p.idx.frames["KC"]
	last := len(p.Order.Picks)
	if got, want := p.pickValue(f, asset{overall: last}), weighted(f.weights, p.SlotValue[last-1].SurplusBySeason); got != want {
		t.Fatalf("slot %d past the board valued %.6f, want slot_value %.6f", last, got, want)
	}
}

// TestTradeMarginFallback: with the fallback every frame values every
// current pick by slot_value.
func TestTradeMarginFallback(t *testing.T) {
	p := testPack(t, withTradeMargin)
	for name, f := range allFrames(p) {
		if f.pickValue != nil {
			t.Fatalf("%s carries target values under the trade:margin fallback", name)
		}
		for slot := 1; slot <= len(p.Order.Picks); slot++ {
			want := weighted(f.weights, p.SlotValue[slot-1].SurplusBySeason)
			if got := p.pickValue(f, asset{overall: slot}); got != want {
				t.Fatalf("%s slot %d valued %.6f, want slot_value %.6f", name, slot, got, want)
			}
		}
	}
}

// TestFuturePicksAndPlayersAgree: the pick rule changes current picks only.
func TestFuturePicksAndPlayersAgree(t *testing.T) {
	target, margin := testPack(t, nil), testPack(t, withTradeMargin)
	d := newDraft(target, 1)
	for _, team := range target.idx.teamOrder {
		ft, fm := target.idx.frames[team], margin.idx.frames[team]
		for _, a := range append(d.teamPicks(team), d.teamPlayers(team)...) {
			if a.overall > 0 {
				continue
			}
			if x, y := target.assetValue(ft, a, true), margin.assetValue(fm, a, true); x != y {
				t.Fatalf("%s %s valued %.6f and %.6f under the two rules", team, a.key, x, y)
			}
		}
	}
}

// TestNeedMultipliesPlayersNotPicks: doubling a team's need at a position
// doubles the on-field worth a receiving team credits a player there with,
// his cap cost unchanged (contracts §2, Lane 322), and leaves its future
// picks alone.
func TestNeedMultipliesPlayersNotPicks(t *testing.T) {
	base := testPack(t, withTradeMargin)
	doubled := testPack(t, func(p *Pack) {
		withTradeMargin(p)
		for i := range p.Teams {
			if p.Teams[i].Team == "TEN" {
				p.Teams[i].Need = map[string]float64{"WR": 2 * base.idx.frames["TEN"].needOf("WR")}
			}
		}
	})
	pl := base.idx.players["00-0099001"]
	fb, fd := base.idx.frames["TEN"], doubled.idx.frames["TEN"]
	worth := 0.0
	for _, c := range pl.Contract {
		worth += fb.weights[c.Season-base.Seasons[0]] * pl.WorthBySeason[c.Season-base.Seasons[0]]
	}
	x, y := base.playerValue(fb, pl, true), doubled.playerValue(fd, pl, true)
	if want := x + fb.needOf("WR")*worth; math.Abs(y-want) > 1e-9 {
		t.Fatalf("WR value %.6f with need doubled, want %.6f (%.6f plus the added need's worth)", y, want, x)
	}
	d := newDraft(base, 1)
	for _, a := range d.teamPicks("TEN") {
		if x, y := base.pickValue(fb, a), doubled.pickValue(fd, a); x != y {
			t.Fatalf("pick %s valued %.6f then %.6f when need changed", a.key, x, y)
		}
	}
}

// TestValuationsDecideDifferently: the two rules are wired through to the
// answer, so at least one offer gets a different gain under each.
func TestValuationsDecideDifferently(t *testing.T) {
	target, margin := newDraft(testPack(t, nil), 5, "TEN"), newDraft(testPack(t, withTradeMargin), 5, "TEN")
	o := offerOf("TEN", "CLE", assets(pickOf(2027, 2, "TEN")), assets(pickOf(2027, 1, "CLE")))
	a, b := target.decide(target.resolveOffer(o)), margin.decide(margin.resolveOffer(o))
	if a.gain == b.gain {
		t.Fatalf("both rules gain %.6f on %+v", a.gain, o)
	}
	if a.margin != b.margin {
		t.Fatalf("the margin moved with the pick rule: %.6f and %.6f", a.margin, b.margin)
	}
}
