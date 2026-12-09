package nfldraft

import "github.com/jhunthrop/commish/api/internal/apitypes"

const (
	// gradeSeasons is the roster value's horizon (design §8.2).
	gradeSeasons = 3
	// gradeRuns is how many computer drafts each letter is placed among.
	gradeRuns = 200
)

// band is the floor of one letter.
type band struct {
	floor  float64
	letter string
}

// percentileBands place a team's percentile among the computer's drafts.
var percentileBands = []band{{97, "A+"}, {90, "A"}, {85, "A-"}, {75, "B+"}, {60, "B"}, {50, "B-"},
	{40, "C+"}, {30, "C"}, {22, "C-"}, {15, "D+"}, {10, "D"}, {5, "D-"}}

// pointBands grade one pick (points over the slot) or one trade (points
// gained in the team's frame).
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
	return frame{weights: w, need: f.need}
}

// tradeSides measures each side of a trade before it is made.
func (d draft) tradeSides(s sides) []TradeSide {
	side := func(team string, in, out []asset) TradeSide {
		f := d.p.idx.frames[team]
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

// teamScore is a team's draft in points: what its picks added, what its
// trades added, what they cost in dead money, and its roster's change.
type teamScore struct {
	picks, trades, cap, roster float64
}

func (t teamScore) total() float64 { return t.picks + t.trades + t.cap }

func (d draft) score(team string) teamScore {
	f := d.p.idx.frames[team]
	short := shortFrame(f)
	var out teamScore
	for _, dr := range d.st.Drafted {
		if dr.Team != team {
			continue
		}
		pl := d.p.draftedPlayer(d.p.idx.prospects[dr.ProspectID], team, dr.Overall)
		out.picks += d.p.playerValue(f, &pl, false)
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

// pickGrades grade each pick against its slot in the neutral frame, and
// its fit to the team's need.
func (d draft) pickGrades(team string) []apitypes.NFLDraftPickGrade {
	n := d.p.idx.neutral
	need := d.p.idx.frames[team]
	out := []apitypes.NFLDraftPickGrade{}
	for _, dr := range d.st.Drafted {
		if dr.Team != team {
			continue
		}
		pr := d.p.idx.prospects[dr.ProspectID]
		v := rookieWorth(n, pr) - weighted(n.weights, d.p.SlotValue[dr.Overall-1].SurplusBySeason)
		for s := range rookieDealSeasons {
			v -= n.weights[s] * float64(d.p.rookieCap(dr.Overall, s)) * pointsPerDollar
		}
		out = append(out, apitypes.NFLDraftPickGrade{Overall: dr.Overall, ProspectId: dr.ProspectID,
			ValueVsSlot: points(v), NeedFit: needLevel(need.needOf(pr.Position)), Letter: letterFor(pointBands, v)})
	}
	return out
}

// tradeGrades grade each trade the team made by its frame's gain.
func (d draft) tradeGrades(team string) []apitypes.NFLDraftTradeGrade {
	out := []apitypes.NFLDraftTradeGrade{}
	for _, t := range d.st.Trades {
		for _, s := range t.Sides {
			if s.Team != team {
				continue
			}
			gain := s.Frame - s.Dead
			out = append(out, apitypes.NFLDraftTradeGrade{Offer: t.Offer, FrameGain: points(gain),
				NeutralGain: points(s.Neutral), Letter: letterFor(pointBands, gain)})
		}
	}
	return out
}
