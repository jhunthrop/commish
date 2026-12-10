package nfldraft

import (
	"fmt"
	"math"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

const (
	// gradeSeasons is the roster value's horizon (design §8.2).
	gradeSeasons = 3
	// gradeRuns is how many computer drafts each "better than" figure is
	// placed among.
	gradeRuns = 200
)

// The pick grade (contracts §5, Lane 322): a pick's score is how far past
// his consensus rank the prospect was taken, in units of slideScale at the
// slot (more room deeper in the draft), held within [reachFloor,
// slideCeiling], plus the need bonus. It rises with both, so the letter
// does too.
const (
	slideScaleBase = 4.0
	slideScaleRate = 0.04
	slideCeiling   = 3.0
	reachFloor     = -4.0
	// unitFloor is the fewest points one score unit is worth at a slot,
	// so a late pick still counts.
	unitFloor = 0.25
)

// needBonus is a pick's score for the need it fills.
var needBonus = map[apitypes.NFLDraftNeedLevel]float64{
	apitypes.NFLDraftNeedLevelHigh: 0.5, apitypes.NFLDraftNeedLevelMedium: 0.25, apitypes.NFLDraftNeedLevelLow: 0,
}

// band is the floor of one letter.
type band struct {
	floor  float64
	letter string
}

// scoreBands grade one pick's score and a team's draft score, which is in
// the same units (its points over the points a score unit is worth at its
// picks).
var scoreBands = []band{{2, "A+"}, {1.5, "A"}, {1, "A-"}, {0.5, "B+"}, {0, "B"}, {-0.5, "B-"},
	{-1, "C+"}, {-1.5, "C"}, {-2, "C-"}, {-2.5, "D+"}, {-3, "D"}, {-3.5, "D-"}}

// pointBands grade one trade (points gained in the team's frame).
var pointBands = []band{{4, "A+"}, {2.5, "A"}, {1.5, "A-"}, {0.75, "B+"}, {0.25, "B"}, {-0.25, "B-"},
	{-0.75, "C+"}, {-1.5, "C"}, {-2.5, "C-"}, {-3.5, "D+"}, {-5, "D"}, {-6.5, "D-"}}

func letterFor(bands []band, x float64) apitypes.NFLDraftLetter {
	for _, b := range bands {
		if x >= b.floor {
			return apitypes.NFLDraftLetter(b.letter)
		}
	}
	return apitypes.NFLDraftLetterF
}

// slideScale is how many spots one score unit is at a slot.
func slideScale(overall int) float64 { return slideScaleBase + slideScaleRate*float64(overall) }

// pickGradeScore is a pick's score: rank against slot and need.
func pickGradeScore(rank, overall int, need apitypes.NFLDraftNeedLevel) float64 {
	v := float64(overall-rank) / slideScale(overall)
	return math.Min(slideCeiling, math.Max(reachFloor, v)) + needBonus[need]
}

// slotCurve is the neutral frame's expected value at each slot, never
// rising with the slot.
func slotCurve(p *Pack, n frame) []float64 {
	out := make([]float64, len(p.SlotValue))
	for i, sv := range p.SlotValue {
		out[i] = weighted(n.weights, sv.SurplusBySeason)
		if i > 0 {
			out[i] = math.Min(out[i], out[i-1])
		}
	}
	return out
}

// scoreUnit is the points one score unit is worth at a slot: what the
// slot curve loses over slideScale spots there.
func (p *Pack) scoreUnit(overall int) float64 {
	curve := p.idx.slotCurve
	later := min(len(curve), overall+int(math.Round(slideScale(overall))))
	return math.Max(unitFloor, curve[overall-1]-curve[later-1])
}

// gradesReady reports the last member pick made: the draft is over or no
// member team holds a pick still to make in it.
func (d draft) gradesReady() bool {
	if d.done() {
		return true
	}
	for o := d.st.Made + 1; o <= d.lastPick(); o++ {
		if d.isMember(d.st.PickOwner[d.p.idx.pickKeys[o-1]]) {
			return false
		}
	}
	return true
}

// shortFrame is a frame cut to the grade's seasons.
func shortFrame(f frame) frame {
	w := make([]float64, len(f.weights))
	copy(w, f.weights[:min(gradeSeasons, len(w))])
	return frame{weights: w, need: f.need, club: f.club}
}

// tradeSides measures each side of a trade before it is made.
func (d draft) tradeSides(s sides) []TradeSide {
	side := func(team string, in, out []asset) TradeSide {
		f := d.frame(team)
		dead := 0.0
		for _, a := range out {
			if a.player != nil {
				dead += f.weights[0] * deadPoints(a.player)
			}
		}
		short := shortFrame(f)
		roster := 0.0
		for _, a := range in {
			if a.overall == 0 {
				roster += d.p.assetValue(short, a, true)
			}
		}
		for _, a := range out {
			if a.overall == 0 {
				roster -= d.p.assetValue(short, a, false)
			}
		}
		return TradeSide{Team: team, Frame: d.p.frameGain(f, in, out) + dead, Dead: dead,
			Neutral: d.p.frameGain(d.p.idx.neutral, in, out), Roster: roster}
	}
	return []TradeSide{side(s.offer.FromTeam, s.gets, s.gives), side(s.offer.WithTeam, s.gives, s.gets)}
}

// teamScore is a team's draft in points, the parts the grade card shows:
// what its picks added over their slots, what its trades added, what they
// cost in dead money; units is the points a score unit is worth at its
// picks, and roster its roster's change over the grade's seasons.
type teamScore struct {
	picks, trades, cap, roster, units float64
}

// sum is the card's parts added.
func (t teamScore) sum() float64 { return t.picks + t.trades + t.cap }

// total is the draft's score, the parts over the units: the letter and the
// "better than" figure both read it.
func (t teamScore) total() float64 { return t.sum() / math.Max(1, t.units) }

// pickPart is one pick's grade: its score, its points and its need level.
type pickPart struct {
	pr     *Prospect
	need   apitypes.NFLDraftNeedLevel
	score  float64
	points float64
}

func (d draft) pickPart(team string, dr Drafted) pickPart {
	pr := d.p.idx.prospects[dr.ProspectID]
	need := needLevel(d.needAtPick(team, dr, pr))
	score := pickGradeScore(pr.BoardRank, dr.Overall, need)
	return pickPart{pr: pr, need: need, score: score, points: score * d.p.scoreUnit(dr.Overall)}
}

// needAtPick is the team's need at the prospect's position when the pick
// was made; a state stored before Lane 324 reads the draft's start.
func (d draft) needAtPick(team string, dr Drafted, pr *Prospect) float64 {
	if dr.Need != nil {
		return *dr.Need
	}
	return d.p.idx.frames[team].needOf(pr.Position)
}

func (d draft) score(team string) teamScore {
	f := d.p.idx.frames[team]
	short := shortFrame(f)
	var out teamScore
	for _, dr := range d.st.Drafted {
		if dr.Team != team {
			continue
		}
		part := d.pickPart(team, dr)
		out.picks += part.points
		out.units += d.p.scoreUnit(dr.Overall)
		pl := d.p.draftedPlayer(part.pr, team, dr.Overall)
		out.roster += d.p.playerValue(short, &pl, false)
	}
	for _, t := range d.st.Trades {
		for _, s := range t.Sides {
			if s.Team == team {
				out.trades += s.Frame
				out.cap -= s.Dead
				out.roster += s.Roster
			}
		}
	}
	return out
}

// pickGrades grade each pick by its consensus rank against the slot and the
// need it fills, with the points it adds and a sentence saying why.
func (d draft) pickGrades(team string) []apitypes.NFLDraftPickGrade {
	out := []apitypes.NFLDraftPickGrade{}
	for _, dr := range d.st.Drafted {
		if dr.Team != team {
			continue
		}
		part := d.pickPart(team, dr)
		rank, why := part.pr.BoardRank, pickReason(part, dr.Overall)
		out = append(out, apitypes.NFLDraftPickGrade{Overall: dr.Overall, ProspectId: dr.ProspectID,
			ValueVsSlot: points(part.points), NeedFit: part.need, Letter: letterFor(scoreBands, part.score),
			BoardRank: &rank, Reason: &why})
	}
	return out
}

// pickReason is "Ranked 6th, taken 11th, fills a high need at linebacker".
func pickReason(part pickPart, overall int) string {
	pos := positionWords(part.pr.Position).noun
	need := fmt.Sprintf("fills a %s need at %s", part.need, pos)
	if part.need == apitypes.NFLDraftNeedLevelLow {
		need = "a low need at " + pos
	}
	return fmt.Sprintf("Ranked %s, taken %s, %s", ordinal(part.pr.BoardRank), ordinal(overall), need)
}

// tradeGrades grade each trade the team made by its frame's gain, with a
// sentence saying what it gave, what it got and what that was worth.
func (d draft) tradeGrades(team string) []apitypes.NFLDraftTradeGrade {
	out := []apitypes.NFLDraftTradeGrade{}
	for _, t := range d.st.Trades {
		for _, s := range t.Sides {
			if s.Team != team {
				continue
			}
			gain := s.Frame - s.Dead
			why := d.tradeReason(team, t.Offer, gain)
			out = append(out, apitypes.NFLDraftTradeGrade{Offer: t.Offer, FrameGain: points(gain),
				NeutralGain: points(s.Neutral), Letter: letterFor(pointBands, gain), Reason: &why})
		}
	}
	return out
}

// tradeReason is "You gave up No. 4 and got No. 7 and No. 39, worth 22
// more points to your team".
func (d draft) tradeReason(team string, o apitypes.NFLDraftOffer, gain float64) string {
	gave, got := o.Give, o.Get
	if team != o.FromTeam {
		gave, got = o.Get, o.Give
	}
	worth := fmt.Sprintf("worth %.0f more points to your team", gain)
	switch {
	case math.Round(gain) == 0:
		worth = "about even for your team"
	case gain < 0:
		worth = fmt.Sprintf("worth %.0f fewer points to your team", -gain)
	}
	return fmt.Sprintf("You gave up %s and got %s, %s", d.shortLabels(gave), d.shortLabels(got), worth)
}

// shortLabels names assets the way a fan says them: "No. 7", a future
// pick by its team and round, a player by name.
func (d draft) shortLabels(refs []apitypes.NFLDraftAsset) string {
	as := make([]asset, 0, len(refs))
	for _, ref := range refs {
		if a, ok := d.resolve(ref); ok {
			as = append(as, a)
		}
	}
	return d.p.labelsWith(as, func(a asset) string {
		if a.overall > 0 {
			return fmt.Sprintf("No. %d", a.overall)
		}
		return d.p.label(a)
	})
}
