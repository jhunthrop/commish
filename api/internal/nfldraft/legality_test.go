package nfldraft

import (
	"fmt"
	"slices"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// fullTEN fills TEN's roster to the limit with copies of one of its players.
func fullTEN(p *Pack) {
	template := p.Players[slices.IndexFunc(p.Players, func(pl Player) bool { return pl.PlayerID == "00-0099003" })]
	have := 0
	for _, pl := range p.Players {
		if pl.Team == "TEN" {
			have++
		}
	}
	for i := have; i < rosterLimit; i++ {
		pl := template
		pl.PlayerID = fmt.Sprintf("00-0098%03d", i)
		p.Players = append(p.Players, pl)
	}
}

type problem struct {
	code apitypes.NFLDraftReasonCode
	team string
}

func problemsOf(rs []apitypes.NFLDraftReason) []problem {
	out := []problem{}
	for _, r := range rs {
		out = append(out, problem{r.Code, r.Team})
	}
	return out
}

// TestProblems is every legality rule of contracts §2, each passing and
// failing case.
func TestProblems(t *testing.T) {
	cases := []struct {
		name   string
		mutate func(*Pack)
		made   int
		offer  apitypes.NFLDraftOffer
		want   []problem
	}{
		{
			name:  "a pick the team does not hold",
			offer: offerOf("TEN", "NYG", assets(pickOf(2027, 1, "CHI")), nil),
			want:  []problem{{apitypes.NFLDraftReasonCodeNotOwned, "TEN"}},
		},
		{
			name:  "a pick acquired in a trade before the draft is held",
			offer: offerOf("CHI", "NYG", assets(pickOf(2027, 2, "DAL")), assets(pickOf(2028, 2, "NYG"))),
			want:  []problem{},
		},
		{
			name:  "a player on another team",
			offer: offerOf("TEN", "NYG", assets(playerOf("00-0099008")), nil),
			want:  []problem{{apitypes.NFLDraftReasonCodeNotOwned, "TEN"}},
		},
		{
			name:  "a player the pack has no record of",
			offer: offerOf("TEN", "NYG", assets(playerOf("00-0000000")), nil),
			want:  []problem{{apitypes.NFLDraftReasonCodeNotOwned, "TEN"}},
		},
		{
			name:  "a pick already made",
			made:  1,
			offer: offerOf("TEN", "NYG", assets(pickOf(2027, 1, "TEN")), assets(pickOf(2027, 2, "NYG"))),
			want:  []problem{{apitypes.NFLDraftReasonCodePickUsed, "TEN"}},
		},
		{
			name:  "a pick on the clock is still held",
			made:  0,
			offer: offerOf("TEN", "NYG", assets(pickOf(2027, 1, "TEN")), assets(pickOf(2027, 1, "NYG"))),
			want:  []problem{},
		},
		{
			name:  "taking a contract past the cap",
			offer: offerOf("TEN", "DAL", assets(playerOf("00-0099001")), nil),
			want:  []problem{{apitypes.NFLDraftReasonCodeOverCap, "DAL"}},
		},
		{
			name:  "void years accelerate onto the sender's cap",
			offer: offerOf("CLE", "TEN", assets(playerOf("00-0099005")), nil),
			want:  []problem{{apitypes.NFLDraftReasonCodeOverCap, "CLE"}},
		},
		{
			name:  "a team already over may trade down its total",
			offer: offerOf("KC", "TEN", assets(pickOf(2027, 2, "KC")), nil),
			want:  []problem{},
		},
		{
			name:  "a team already over may take picks, they carry no contract",
			offer: offerOf("TEN", "KC", assets(pickOf(2027, 2, "TEN")), nil),
			want:  []problem{},
		},
		{
			name:  "a team already over may not take a contract",
			offer: offerOf("TEN", "KC", assets(playerOf("00-0099003")), nil),
			want:  []problem{{apitypes.NFLDraftReasonCodeOverCap, "KC"}},
		},
		{
			name:   "a roster at 90 cannot take a player",
			mutate: fullTEN,
			offer:  offerOf("NYG", "TEN", assets(playerOf("00-0099009")), nil),
			want:   []problem{{apitypes.NFLDraftReasonCodeRosterLimit, "TEN"}},
		},
		{
			name:   "a roster at 90 can swap one player for one",
			mutate: fullTEN,
			offer:  offerOf("NYG", "TEN", assets(playerOf("00-0099009")), assets(playerOf("00-0099003"))),
			want:   []problem{},
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			d := newDraft(testPack(t, tc.mutate), 1)
			d.st.Made = tc.made
			got := problemsOf(d.problems(d.resolveOffer(tc.offer)))
			if !slices.Equal(got, tc.want) {
				t.Fatalf("problems %v, want %v", got, tc.want)
			}
		})
	}
}

// TestVoidYearsAccelerate checks the dead money's size: the sender carries
// every remaining season's prorated bonus, void years included, less the
// cap number it sheds, and the receiver takes the cap number less the bonus.
func TestVoidYearsAccelerate(t *testing.T) {
	d := newDraft(testPack(t, nil), 1)
	d.apply(d.resolveOffer(offerOf("CLE", "TEN", assets(playerOf("00-0099005")), nil)))
	// 00-0099005: 37M a season to 2029, 9M prorated in each of five seasons,
	// 2030 and 2031 void.
	if got, want := d.st.Dead["CLE"], int64(5*9_000_000); got != want {
		t.Fatalf("CLE dead money %d, want %d", got, want)
	}
	if got, want := d.st.Committed["CLE"], []int64{-37e6, -37e6, -37e6, -9e6, -9e6}; !slices.Equal(got, want) {
		t.Fatalf("CLE committed change %v, want %v", got, want)
	}
	if got, want := d.st.Committed["TEN"], []int64{28e6, 28e6, 28e6, 0, 0}; !slices.Equal(got, want) {
		t.Fatalf("TEN committed change %v, want %v", got, want)
	}
	if got, want := d.capTotal("CLE")-newDraft(d.p, 1).capTotal("CLE"), int64(45e6-37e6); got != want {
		t.Fatalf("CLE league-year total moved %d, want %d", got, want)
	}
	pl, _ := d.player("00-0099005")
	if pl.Team != "TEN" || deadDollars(pl) != 0 {
		t.Fatalf("the traded player is %s with %d bonus left, want TEN with none", pl.Team, deadDollars(pl))
	}
}

// TestOverTeamStaysOver pins the "already over" case to a team that is
// still over after the trade, so the rule tested is the lowering one.
func TestOverTeamStaysOver(t *testing.T) {
	d := newDraft(testPack(t, nil), 1)
	if d.capSpace("KC") >= 0 {
		t.Fatalf("KC starts %d under the cap, want over", d.capSpace("KC"))
	}
	before := d.capTotal("KC")
	d.apply(d.resolveOffer(offerOf("KC", "TEN", assets(pickOf(2027, 2, "KC")), nil)))
	if d.capSpace("KC") >= 0 || d.capTotal("KC") >= before {
		t.Fatalf("KC after the trade: space %d, total %d from %d", d.capSpace("KC"), d.capTotal("KC"), before)
	}
}

// TestProblemsWordsAreMoney checks an over_cap reason carries its amount in
// dollars and its words name the team.
func TestProblemsWordsAreMoney(t *testing.T) {
	d := newDraft(testPack(t, nil), 1)
	rs := d.problems(d.resolveOffer(offerOf("TEN", "DAL", assets(playerOf("00-0099001")), nil)))
	if len(rs) != 1 || rs[0].Amount == nil || *rs[0].Amount <= 0 || rs[0].Text == "" {
		t.Fatalf("over_cap reason %+v", rs)
	}
}

// TestPickOnlyTradeIgnoresTheCap pins the founder's report: Tampa Bay,
// over its December projection, may still move up for picks alone.
func TestPickOnlyTradeIgnoresTheCap(t *testing.T) {
	d := newDraft(realPack(t), 1)
	if d.capSpace("TB") >= 0 {
		t.Skipf("TB starts %d under the cap, the case needs it over", d.capSpace("TB"))
	}
	offer := offerOf("LAC", "TB", assets(pickOf(2027, 1, "LAC")), assets(pickOf(2027, 1, "TB"), pickOf(2027, 2, "TB")))
	if got := problemsOf(d.problems(d.resolveOffer(offer))); len(got) != 0 {
		t.Fatalf("problems %v, want none", got)
	}
}
