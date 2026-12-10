package nfldraft

import (
	"context"
	"fmt"
	"log/slog"
	"slices"
	"strings"
	"sync"
	"time"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

const (
	// graderVersions is how many packs' distributions the grader keeps, as
	// many as the pack source keeps by version.
	graderVersions = packsKeptByID
	// warmBudget bounds one pack's warm-up: every draft length's runs.
	warmBudget = 3 * time.Minute
)

// Grader places members' drafts among the computer's (design §8.2), keeping
// each pack's runs once computed and warming a new pack's in the background.
type Grader struct {
	mu       sync.Mutex
	runs     map[string]*distribution
	versions []string
	// cancelWarm stops the warm-up under way, when a newer pack replaces it;
	// warmDone closes when that warm-up has stopped.
	cancelWarm context.CancelFunc
	warmDone   chan struct{}
}

// distribution is every team's scores over the computer's runs at one pack
// and draft length, sorted; computed once, by the warm-up or a request.
type distribution struct {
	mu     sync.Mutex
	scores map[string][]float64
}

// NewGrader is an empty grader.
func NewGrader() *Grader { return &Grader{runs: map[string]*distribution{}} }

// entry is the distribution slot for a pack and length; a new pack's first
// entry drops the oldest pack's when more than graderVersions are held.
func (g *Grader) entry(version string, rounds int) *distribution {
	g.mu.Lock()
	defer g.mu.Unlock()
	if !slices.Contains(g.versions, version) {
		g.versions = append(g.versions, version)
		for len(g.versions) > graderVersions {
			old := g.versions[0]
			for key := range g.runs {
				if strings.HasPrefix(key, old+"/") {
					delete(g.runs, key)
				}
			}
			g.versions = g.versions[1:]
		}
	}
	key := fmt.Sprintf("%s/%d", version, rounds)
	dist, ok := g.runs[key]
	if !ok {
		dist = &distribution{}
		g.runs[key] = dist
	}
	return dist
}

// distribution is the computer's runs of a pack at a length, computed on
// first need. A caller that arrives while another computes waits for it; a
// cancelled computation stores nothing.
func (g *Grader) distribution(ctx context.Context, p *Pack, rounds int) (map[string][]float64, error) {
	dist := g.entry(p.Version, rounds)
	dist.mu.Lock()
	defer dist.mu.Unlock()
	if dist.scores != nil {
		return dist.scores, nil
	}
	scores, err := computerRuns(ctx, p, rounds)
	if err != nil {
		return nil, err
	}
	dist.scores = scores
	return scores, nil
}

// Warm computes a pack's distributions for every draft length in the
// background, within warmBudget, stopping the warm-up of any older pack and
// stopping when ctx ends, so no member waits on the first grades request.
func (g *Grader) Warm(ctx context.Context, p *Pack, log *slog.Logger) {
	ctx, cancel := context.WithTimeout(ctx, warmBudget)
	done := make(chan struct{})
	g.mu.Lock()
	if g.cancelWarm != nil {
		g.cancelWarm()
	}
	g.cancelWarm, g.warmDone = cancel, done
	g.mu.Unlock()
	go func() {
		defer close(done)
		defer cancel()
		start := time.Now()
		for rounds := p.rounds(); rounds >= 1; rounds-- {
			if _, err := g.distribution(ctx, p, rounds); err != nil {
				log.Warn("nfldraft: grade warm-up stopped", "version", p.Version, "rounds", rounds, "err", err)
				return
			}
		}
		log.Info("nfldraft: grades warm", "version", p.Version, "took", time.Since(start).Round(time.Millisecond))
	}()
}

// computerRuns is gradeRuns computer drafts of every team at a length, each
// seeded by its index so the distribution is the same on every instance.
func computerRuns(ctx context.Context, p *Pack, rounds int) (map[string][]float64, error) {
	out := map[string][]float64{}
	for i := range gradeRuns {
		if err := ctx.Err(); err != nil {
			return nil, fmt.Errorf("nfldraft: computer runs of %s at %d rounds: %w", p.Version, rounds, err)
		}
		d := computerDraft(p, rounds, i)
		for _, team := range p.idx.teamOrder {
			out[team] = append(out[team], d.score(team).total())
		}
	}
	for team := range out {
		slices.Sort(out[team])
	}
	return out, nil
}

// computerDraft is the computer's run number i of a pack at a length, every
// team picking by its noisy rule, seeded so each instance draws the same.
func computerDraft(p *Pack, rounds, i int) draft {
	st := newState(p, nil, rounds, string(apitypes.NFLDraftSessionCreateSpeedInstant), rng(uint64(i), "grade-run", p.Version).Uint64())
	d := draft{p: p, st: &st}
	_, _ = d.advance(apitypes.NFLDraftAdvanceInputUntilMember)
	return d
}

func percentile(sorted []float64, x float64) float64 {
	below, equal := 0, 0
	for _, v := range sorted {
		switch {
		case v < x:
			below++
		case v == x:
			equal++
		}
	}
	return points(100 * (float64(below) + 0.5*float64(equal)) / float64(len(sorted)))
}

// grades is every member team's grade.
func (g *Grader) grades(ctx context.Context, d draft) (apitypes.NFLDraftGrades, error) {
	dist, err := g.distribution(ctx, d.p, d.st.Rounds)
	if err != nil {
		return apitypes.NFLDraftGrades{}, err
	}
	start := newState(d.p, d.st.Members, d.st.Rounds, d.st.Speed, d.st.Seed)
	before := draft{p: d.p, st: &start}
	out := apitypes.NFLDraftGrades{Teams: []apitypes.NFLDraftTeamGrade{}}
	for _, team := range d.st.Members {
		sc := d.score(team)
		space := d.capSpace(team)
		out.Teams = append(out.Teams, apitypes.NFLDraftTeamGrade{
			Team: team, Letter: letterFor(scoreBands, sc.total()), Percentile: percentile(dist[team], sc.total()),
			Picks: d.pickGrades(team), Trades: d.tradeGrades(team),
			RosterValueChange: points(sc.roster), CapChange: space - before.capSpace(team), SpaceAfter: &space,
			Parts: apitypes.NFLDraftGradeParts{Picks: points(sc.picks), Trades: points(sc.trades), Cap: points(sc.cap)},
		})
	}
	return out, nil
}
