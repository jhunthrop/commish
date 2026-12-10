package nfldraft

import (
	"math"
	"testing"
)

// The live need gates (Lane 324 brief), on a real pack: the start's need
// matches the pack's, a club that takes a first-round quarterback seldom
// takes a second one by round 3, and the computer's draft by position
// stays near the 2012 to 2026 history.
const (
	needParityTolerance = 0.001
	maxDoubleQBShare    = 0.05
	doubleQBLastRound   = 3
	positionTolerance   = 0.25
)

// historyShare is each position group's share of the picks in the 2012 to
// 2026 drafts (research.nfl_draft_outcomes on dev, 3841 picks, positions
// mapped by research/draftsim/value/teams_codes.py). History labels 229
// linemen only "OL" and 295 defensive backs only "DB", so the tackle and
// guard split and the corner and safety split are not in it: the gate
// reads the offensive line and the secondary whole. Specialists keep Lane
// 319's bounds (specialistBounds): a quarter of 0.6 long snappers a draft
// is no gate.
var historyShare = map[string]float64{
	"QB": 0.0450, "RB": 0.0846, "WR": 0.1271, "TE": 0.0573, "OL": 0.1716,
	"EDGE": 0.1067, "IDL": 0.0940, "LB": 0.0932, "DB": 0.2028,
}

// positionGroup is the group a position is gated in.
var positionGroup = map[string]string{"OT": "OL", "IOL": "OL", "CB": "DB", "S": "DB"}

func groupOf(pos string) string {
	if g, ok := positionGroup[pos]; ok {
		return g
	}
	return pos
}

// gateGroups is the order the gate reports in.
var gateGroups = []string{"QB", "RB", "WR", "TE", "OL", "EDGE", "IDL", "LB", "DB", "K", "P", "LS"}

// livePack is the real pack with its need rule; the test skips when the
// pack predates it.
func livePack(t *testing.T) *Pack {
	t.Helper()
	p := realPack(t)
	if p.idx.need == nil {
		t.Skipf("pack %s carries no need rule (teams_median_by_position, need_depth_weights)", p.Version)
	}
	return p
}

// staticNeeds is the pack read as before Lane 324: need fixed all draft.
func staticNeeds(p *Pack) *Pack {
	out := *p
	out.TeamsMedianByPosition, out.NeedDepthWeights = nil, nil
	out.idx = buildIndex(&out)
	return &out
}

// TestNeedParity: at the draft's start the rule gives every club the
// pack's need at every position.
func TestNeedParity(t *testing.T) {
	p := livePack(t)
	worst := 0.0
	for _, team := range p.Teams {
		for _, pos := range draftPositions {
			want := (frame{need: team.Need}).needOf(pos)
			got := p.idx.frames[team.Team].needOf(pos)
			worst = max(worst, math.Abs(got-want))
			if math.Abs(got-want) > needParityTolerance {
				t.Errorf("%s %s: the rule reads %.4f, the pack %.4f", team.Team, pos, got, want)
			}
		}
	}
	t.Logf("pack %s: the largest gap from the pack's need is %.4f", p.Version, worst)
}

// doubleQBShare is the share of 200 computer drafts in which a club takes a
// quarterback in round 1 and another by round 3.
func doubleQBShare(p *Pack) float64 {
	doubled := 0
	for i := range gradeRuns {
		d := computerDraft(p, p.rounds(), i)
		first, early := map[string]bool{}, map[string]int{}
		for _, dr := range d.st.Drafted {
			round := p.Order.Picks[dr.Overall-1].Round
			if p.idx.prospects[dr.ProspectID].Position != "QB" || round > doubleQBLastRound {
				continue
			}
			early[dr.Team]++
			if round == 1 {
				first[dr.Team] = true
			}
		}
		for team := range first {
			if early[team] > 1 {
				doubled++
				break
			}
		}
	}
	return float64(doubled) / gradeRuns
}

// TestOneFirstRoundQuarterback: a club that takes a quarterback in round 1
// takes a second by round 3 in under 5% of drafts.
func TestOneFirstRoundQuarterback(t *testing.T) {
	p := livePack(t)
	before, after := doubleQBShare(staticNeeds(p)), doubleQBShare(p)
	t.Logf("a second quarterback by round 3 after a first-round one: %.1f%% of drafts with need fixed, %.1f%% live", 100*before, 100*after)
	if after >= maxDoubleQBShare {
		t.Errorf("%.1f%% of drafts, want under %.0f%%", 100*after, 100*maxDoubleQBShare)
	}
}

// Quarterbacks in round 1 a draft, conditioned on the class (Lane 334,
// founder ruling A2): history's chance that a quarterback the board ranks
// in each band goes in round 1 (2012 to 2026, research.prospect_board_ranks
// cfbd_predraft against research.nfl_draft_outcomes), summed over the
// pack's board quarterbacks, plus or minus the leave-one-year-out residual
// standard deviation of that prediction (0.728 a draft). It replaces the
// fixed 2.35 to 3.92 band, which history reads as too few for a class
// with six quarterbacks in the board's top 32.
var firstRoundQBChance = []struct {
	lastRank int
	chance   float64
}{
	{10, 23.0 / 23}, {20, 8.0 / 9}, {32, 8.0 / 12}, {50, 5.0 / 17}, {75, 1.0 / 19}, {100, 1.0 / 12},
}

const firstRoundQBSpread = 0.728

// firstRoundQBFloor is the count's floor since Lane 334 amendment A7, a
// founder ruling: a club starting its quarterback on his rookie deal does
// not take another high (Tennessee and New Orleans), which the class band
// cannot see, so the band's floor (4.56 on the 2027 pack, read 4.50) is
// waived down to history's all-class mean, 3.13 a draft. The ceiling stands.
const firstRoundQBFloor = 3.13

// expectedFirstRoundQBs is history's round-1 quarterbacks for a class with
// this pack's board.
func expectedFirstRoundQBs(p *Pack) float64 {
	total := 0.0
	for _, pr := range p.idx.byRank {
		if pr.Position != quarterback {
			continue
		}
		for _, band := range firstRoundQBChance {
			if pr.BoardRank <= band.lastRank {
				total += band.chance
				break
			}
		}
	}
	return total
}

// TestFirstRoundQuarterbacksMatchHistory: the computer's drafts take about
// as many quarterbacks in round 1 as history took from a class like this.
func TestFirstRoundQuarterbacksMatchHistory(t *testing.T) {
	p := livePack(t)
	taken := 0
	for i := range gradeRuns {
		for _, dr := range computerDraft(p, p.rounds(), i).st.Drafted {
			if p.idx.prospects[dr.ProspectID].Position == quarterback && p.Order.Picks[dr.Overall-1].Round == 1 {
				taken++
			}
		}
	}
	mean, want := float64(taken)/gradeRuns, expectedFirstRoundQBs(p)
	low, high := min(want-firstRoundQBSpread, firstRoundQBFloor), want+firstRoundQBSpread
	t.Logf("first-round quarterbacks a draft: %.2f (history for this class %.2f, band %.2f to %.2f)", mean, want, low, high)
	if mean < low || mean > high {
		t.Errorf("%.2f first-round quarterbacks a draft, want %.2f to %.2f", mean, low, high)
	}
}

// The first pick (Lane 330): the club at No. 1 takes the board's first
// prospect in at least this share of the seeds. Main took him in 94%.
const (
	firstPickSeeds    = 2000
	firstPickMinShare = 0.85
)

// TestFirstPickTakesTheBoardsFirst: the club on the clock at No. 1 takes
// the prospect the board ranks first, not another position's need.
func TestFirstPickTakesTheBoardsFirst(t *testing.T) {
	p := livePack(t)
	team, first := p.Order.Picks[0].OwnerTeam, p.idx.byRank[0]
	took, others := 0, map[string]int{}
	for i := range firstPickSeeds {
		pr := newDraft(p, uint64(i)).choose(team, 1, rng(uint64(i), "probe", p.Version))
		if pr.ProspectID == first.ProspectID {
			took++
		} else {
			others[pr.Name]++
		}
	}
	share := float64(took) / firstPickSeeds
	t.Logf("%s at No. 1 take %s in %d of %d seeds (%.1f%%), otherwise %v", team, first.Name, took, firstPickSeeds, 100*share, others)
	if share < firstPickMinShare {
		t.Errorf("%s took %s in %.1f%% of seeds, want at least %.0f%%", team, first.Name, 100*share, 100*firstPickMinShare)
	}
}

// positionCounts is the mean picks a draft by position group over 200
// computer drafts of every round.
func positionCounts(p *Pack) map[string]float64 {
	out := map[string]float64{}
	for i := range gradeRuns {
		for _, dr := range computerDraft(p, p.rounds(), i).st.Drafted {
			out[groupOf(p.idx.prospects[dr.ProspectID].Position)] += 1.0 / gradeRuns
		}
	}
	return out
}

// TestPositionCountsMatchHistory: each position group's picks a draft stay
// within a quarter of history's share of the pack's picks.
func TestPositionCountsMatchHistory(t *testing.T) {
	p := livePack(t)
	picks := float64(len(p.Order.Picks))
	before, after := positionCounts(staticNeeds(p)), positionCounts(p)
	for _, pos := range gateGroups {
		share, ok := historyShare[pos]
		if !ok {
			bounds := specialistBounds[pos]
			t.Logf("%-4s fixed %5.2f live %5.2f, Lane 319 bounds %.1f to %.1f", pos, before[pos], after[pos], bounds[0], bounds[1])
			if after[pos] < bounds[0] || after[pos] > bounds[1] {
				t.Errorf("%s: %.2f a draft, want %.1f to %.1f", pos, after[pos], bounds[0], bounds[1])
			}
			continue
		}
		want := share * picks
		t.Logf("%-4s fixed %5.2f live %5.2f history %5.2f (%+.0f%%)", pos, before[pos], after[pos], want, 100*(after[pos]/want-1))
		if math.Abs(after[pos]/want-1) > positionTolerance {
			t.Errorf("%s: %.2f a draft, history %.2f", pos, after[pos], want)
		}
	}
}

// TestJetsQuarterbackNeed: the founder's case. The Jets read a high
// quarterback need at the start and a lower one after taking a first-round
// quarterback.
func TestJetsQuarterbackNeed(t *testing.T) {
	p := livePack(t)
	d := newDraft(p, 1)
	start := d.frame("NYJ").needOf("QB")
	var qb *Prospect
	for _, pr := range p.idx.byRank {
		if pr.Position == "QB" {
			qb = pr
			break
		}
	}
	d.record(4, "NYJ", qb)
	after := d.frame("NYJ").needOf("QB")
	t.Logf("NYJ quarterback need %.3f (%s) at the start, %.3f (%s) after %s", start, needLevel(start), after, needLevel(after), qb.Name)
	if needLevel(start) != "high" || after >= needMedium {
		t.Errorf("NYJ quarterback need %.3f then %.3f", start, after)
	}
}

// TestOffersAtTheFirstPick: a member on the clock when the session starts
// (the Chargers at No. 1) hears offers for most seeds.
func TestOffersAtTheFirstPick(t *testing.T) {
	p := realPack(t)
	member := p.Order.Picks[0].OwnerTeam
	with := 0
	for i := range gradeRuns {
		st := newState(p, []string{member}, 1, "instant", rng(uint64(i), "member-run", p.Version).Uint64())
		if len(draft{p: p, st: &st}.offerMember()) > 0 && len(st.Pending) > 0 {
			with++
		}
	}
	t.Logf("%s at No. 1: an offer in %d of %d sessions", member, with, gradeRuns)
	if 2*with <= gradeRuns {
		t.Errorf("%s at No. 1 heard an offer in %d of %d sessions", member, with, gradeRuns)
	}
}
