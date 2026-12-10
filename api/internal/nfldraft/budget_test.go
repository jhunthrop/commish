package nfldraft

import (
	"fmt"
	"math"
	"testing"
	"time"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// tradeBudget is the brief's bound on one trade evaluation: legality, the
// answer and, on a decline, the counter search.
const tradeBudget = 300 * time.Millisecond

// League size for the budget: a real pack's shape (Lane 312 lists 2,548
// rostered players across 32 teams).
const (
	leagueRounds     = 7
	playersPerTeam   = 80
	prospectsOnBoard = 320
)

var leagueTeams = []string{"ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE", "DAL", "DEN", "DET", "GB",
	"HOU", "IND", "JAX", "KC", "LA", "LAC", "LV", "MIA", "MIN", "NE", "NO", "NYG",
	"NYJ", "PHI", "PIT", "SEA", "SF", "TB", "TEN", "WAS"}

// leaguePack scales the fixture to a full league: each team, player and
// prospect a copy of the fixture's, the order seven rounds of 32.
func leaguePack(p *Pack) {
	small := *p
	p.Teams, p.Players, p.Prospects, p.FuturePicks = nil, nil, nil, nil
	p.Order.Picks, p.SlotValue, p.RookieScale = nil, nil, nil
	for i, code := range leagueTeams {
		t := small.Teams[i%len(small.Teams)]
		t.Team, t.Name = code, code
		p.Teams = append(p.Teams, t)
		for j := range playersPerTeam {
			pl := small.Players[(i+j)%len(small.Players)]
			pl.PlayerID, pl.Team = fmt.Sprintf("00-%02d%05d", i, j), code
			p.Players = append(p.Players, pl)
		}
		for _, season := range []int{p.DraftYear + 1, p.DraftYear + 2} {
			for round := 1; round <= leagueRounds; round++ {
				f := small.FuturePicks[min(round, 2)*len(small.Teams)-1]
				f.Season, f.Round, f.OriginalTeam, f.OwnerTeam = season, round, code, code
				p.FuturePicks = append(p.FuturePicks, f)
			}
		}
	}
	last := len(small.Order.Picks)
	for o := 1; o <= leagueRounds*len(leagueTeams); o++ {
		code := leagueTeams[(o-1)%len(leagueTeams)]
		round := (o-1)/len(leagueTeams) + 1
		p.Order.Picks = append(p.Order.Picks, OrderPick{Overall: o, Round: round, PickInRound: (o-1)%len(leagueTeams) + 1, OriginalTeam: code, OwnerTeam: code})
		slot, scale := small.SlotValue[min(o, last)-1], math.Pow(0.985, float64(max(0, o-last)))
		surplus := make([]float64, len(slot.SurplusBySeason))
		for s, v := range slot.SurplusBySeason {
			surplus[s] = v * scale
		}
		p.SlotValue = append(p.SlotValue, SlotValue{Overall: o, SurplusBySeason: surplus})
		rookie := small.RookieScale[min(o, last)-1]
		p.RookieScale = append(p.RookieScale, RookieScale{Overall: o, CapBySeason: rookie.CapBySeason})
	}
	for i := range prospectsOnBoard {
		pr := small.Prospects[i%len(small.Prospects)]
		pr.ProspectID, pr.BoardRank = fmt.Sprintf("cfbd:%07d", i+1), i+1
		worth := make([]float64, len(pr.WorthBySeason))
		for s, v := range pr.WorthBySeason {
			worth[s] = v * math.Pow(0.995, float64(i))
		}
		pr.WorthBySeason = worth
		p.Prospects = append(p.Prospects, pr)
	}
}

// heaviestOffer is the slowest member offer to answer: one the team
// declines and no addition meets, with a player on it, so the counter
// search runs its singles and every pair over the picks, then again over
// the picks and the players (Lane 322).
func heaviestOffer() apitypes.NFLDraftOffer {
	return offerOf("ARI", "ATL", assets(pickOf(2027, 7, "ARI"), playerOf("00-0000079")),
		assets(pickOf(2027, 1, "ATL"), pickOf(2027, 2, "ATL"), pickOf(2028, 1, "ATL"), pickOf(2029, 1, "ATL")))
}

func evaluate(d draft, o apitypes.NFLDraftOffer) {
	_ = d.preview(o, true)
	_, _, _ = d.propose(o)
}

func TestTradeEvaluationBudget(t *testing.T) {
	for _, v := range valuations {
		t.Run(v.name, func(t *testing.T) {
			p := testPack(t, func(p *Pack) {
				leaguePack(p)
				if v.mutate != nil {
					v.mutate(p)
				}
			})
			d := newDraft(p, 1, "ARI")
			if ok, _, counter := d.propose(heaviestOffer()); ok || counter != nil {
				t.Fatalf("the heaviest offer answered %v with counter %v, want a decline the pair search cannot meet", ok, counter)
			}
			start := time.Now()
			evaluate(d, heaviestOffer())
			if took := time.Since(start); took > tradeBudget*raceSlowdown {
				t.Fatalf("one evaluation took %s, over the %s budget", took, tradeBudget*raceSlowdown)
			}
		})
	}
}

func BenchmarkTradeEvaluation(b *testing.B) {
	for _, v := range valuations {
		b.Run(v.name, func(b *testing.B) {
			p := testPack(b, func(p *Pack) {
				leaguePack(p)
				if v.mutate != nil {
					v.mutate(p)
				}
			})
			d := newDraft(p, 1, "ARI")
			o := heaviestOffer()
			b.ResetTimer()
			for b.Loop() {
				evaluate(d, o)
			}
		})
	}
}
