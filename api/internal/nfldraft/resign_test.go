package nfldraft

import (
	"math"
	"testing"
)

// finalYearSafety is the fixture's LV safety in the last year of his deal
// (2027). The fixture re-signs him at $5.4M, more than he is worth past
// 2028; most tests here set a cheaper deal so his rights carry value.
const finalYearSafety = "00-0099013"

// withResign sets one player's re-sign chance, or removes it when r is nil.
func withResign(id string, r *Resign) func(*Pack) {
	return func(p *Pack) {
		for i := range p.Players {
			if p.Players[i].PlayerID == id {
				p.Players[i].Resign = r
			}
		}
	}
}

// cheapResign re-signs the safety at $3.0M for 2028 to 2030, under his
// worth (5.5, 5.0, 4.5 points) every season.
var cheapResign = withResign(finalYearSafety, &Resign{Probability: 0.61, ExpectedAPY: 3000000, Seasons: []int{2028, 2029, 2030}})

// resignReference is the amended §2 term written out plainly: in each of
// his re-sign seasons, probability x (worth - expected APY in points), none
// when the new deal would cost more than he is worth, times the season's
// weight and the frame's need at his position.
func resignReference(p *Pack, f frame, pl *Player) float64 {
	total := 0.0
	for _, season := range pl.Resign.Seasons {
		s := season - p.Seasons[0]
		surplus := max(0, pl.WorthBySeason[s]-float64(pl.Resign.ExpectedAPY)*pointsPerDollar)
		total += f.weights[s] * f.needOf(pl.Position) * pl.Resign.Probability * surplus
	}
	return total
}

// TestResignRightsCarryValue: a player's value in every frame is his
// contract's surplus plus the re-sign term, held or received alike.
func TestResignRightsCarryValue(t *testing.T) {
	with, without := testPack(t, cheapResign), testPack(t, withResign(finalYearSafety, nil))
	pl := with.idx.players[finalYearSafety]
	for name, f := range allFrames(with) {
		plain := without.idx.frames[name]
		if name == "neutral" {
			plain = without.idx.neutral
		}
		for _, receiving := range []bool{false, true} {
			got := with.playerValue(f, pl, receiving) - without.playerValue(plain, without.idx.players[finalYearSafety], receiving)
			if want := resignReference(with, f, pl); math.Abs(got-want) > 1e-9 || want <= 0 {
				t.Fatalf("%s (receiving %v): re-sign rights add %.6f, want %.6f > 0", name, receiving, got, want)
			}
		}
	}
}

// TestFinalYearWorthMoreToNeedyAcquirer: trading for a player in his final
// year, the re-sign rights move with him, and they are worth more to a club
// with a need at his position than to the same club without it.
func TestFinalYearWorthMoreToNeedyAcquirer(t *testing.T) {
	needy := testPack(t, cheapResign)
	plainNeed := testPack(t, func(p *Pack) {
		cheapResign(p)
		for i := range p.Teams {
			if p.Teams[i].Team == "DAL" {
				delete(p.Teams[i].Need, "S")
			}
		}
	})
	noRights := testPack(t, withResign(finalYearSafety, nil))
	gain := func(p *Pack) float64 {
		d := newDraft(p, 1, "DAL")
		s := d.resolveOffer(offerOf("DAL", "LV", nil, assets(playerOf(finalYearSafety))))
		return p.frameGain(p.idx.frames["DAL"], s.gets, s.gives)
	}
	if needy.idx.frames["DAL"].needOf("S") <= 1 {
		t.Fatal("the fixture's DAL needs a safety for this test")
	}
	withNeed, withoutNeed, before := gain(needy), gain(plainNeed), gain(noRights)
	if withNeed <= before {
		t.Fatalf("DAL gains %.4f with his re-sign rights, %.4f without: the rights did not move with him", withNeed, before)
	}
	if withNeed <= withoutNeed {
		t.Fatalf("DAL gains %.4f needing a safety, %.4f not: need did not raise the rights", withNeed, withoutNeed)
	}
}

// TestNoResignChanceIsTheOldValue: a player with probability 0 is worth
// what he was before re-sign rights counted, in every frame.
func TestNoResignChanceIsTheOldValue(t *testing.T) {
	zero := testPack(t, withResign(finalYearSafety, &Resign{Probability: 0, ExpectedAPY: 3000000, Seasons: []int{2028, 2029, 2030}}))
	none := testPack(t, withResign(finalYearSafety, nil))
	for _, team := range zero.idx.teamOrder {
		a, b := zero.idx.frames[team], none.idx.frames[team]
		for _, receiving := range []bool{false, true} {
			x := zero.playerValue(a, zero.idx.players[finalYearSafety], receiving)
			y := none.playerValue(b, none.idx.players[finalYearSafety], receiving)
			if x != y {
				t.Fatalf("%s values him %.6f at p = 0 and %.6f with no re-sign entry", team, x, y)
			}
		}
	}
}

// TestNeutralBalanceCountsResignRights: the trade preview's neutral read
// uses the same rule.
func TestNeutralBalanceCountsResignRights(t *testing.T) {
	o := offerOf("DAL", "LV", nil, assets(playerOf(finalYearSafety)))
	with, without := newDraft(testPack(t, cheapResign), 1, "DAL"), newDraft(testPack(t, withResign(finalYearSafety, nil)), 1, "DAL")
	a, b := with.neutralBalance(with.resolveOffer(o)), without.neutralBalance(without.resolveOffer(o))
	want := resignReference(with.p, with.p.idx.neutral, with.p.idx.players[finalYearSafety])
	if math.Abs((a-b)-want) > 1e-9 || want <= 0 {
		t.Fatalf("neutral balance moved %.6f with the rights, want %.6f", a-b, want)
	}
}

// TestDearResignCountsNothing: a season where the new deal would cost more
// than he is worth adds nothing, as the club holding his rights can let him
// go. The fixture's own $5.4M deal clears only in 2028 (5.5 points).
func TestDearResignCountsNothing(t *testing.T) {
	dear, none := testPack(t, nil), testPack(t, withResign(finalYearSafety, nil))
	f, g := dear.idx.frames["DAL"], none.idx.frames["DAL"]
	got := dear.playerValue(f, dear.idx.players[finalYearSafety], true)
	want := none.playerValue(g, none.idx.players[finalYearSafety], true)
	extra := f.weights[1] * f.needOf("S") * 0.61 * (5.5 - 5.4)
	if math.Abs(got-want-extra) > 1e-9 {
		t.Fatalf("DAL values him %.6f, want %.6f (only 2028's surplus counts)", got, want+extra)
	}
}
