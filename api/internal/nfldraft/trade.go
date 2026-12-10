package nfldraft

import (
	"fmt"
	"math"
	"slices"
	"strings"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

const (
	// rosterLimit is the offseason roster limit.
	rosterLimit = 90
	// neutralTolerance is the most a computer team gives up in a neutral
	// frame, as a share of the larger side: past it the trade only works
	// through need or window, and a real front office sees the overpay.
	neutralTolerance = 0.10
	// marginJitter spreads each team's margin by session, ± half of it.
	marginJitter = 0.30
)

// sides is an offer resolved: what from_team gives and gets.
type sides struct {
	offer      apitypes.NFLDraftOffer
	gives      []asset
	gets       []asset
	unresolved []apitypes.NFLDraftReason
}

// resolveOffer reads both sides; a reference the pack has no asset for is a
// not_owned problem.
func (d draft) resolveOffer(o apitypes.NFLDraftOffer) sides {
	s := sides{offer: o}
	read := func(refs []apitypes.NFLDraftAsset, holder string) []asset {
		var out []asset
		for _, ref := range refs {
			a, ok := d.resolve(ref)
			if !ok {
				s.unresolved = append(s.unresolved, reason(apitypes.NFLDraftReasonCodeNotOwned, holder,
					d.p.teamName(holder)+" has no such pick or player", nil))
				continue
			}
			out = append(out, a)
		}
		return out
	}
	s.gives = read(o.Give, o.FromTeam)
	s.gets = read(o.Get, o.WithTeam)
	return s
}

// problems is every legality check the trade fails (contracts §2): assets
// not held, picks already made, a contract taken over the league year's
// cap or a roster over 90 after the trade (unless the trade lowers it).
func (d draft) problems(s sides) []apitypes.NFLDraftReason {
	out := append([]apitypes.NFLDraftReason{}, s.unresolved...)
	own := func(as []asset, team string) {
		for _, a := range as {
			switch {
			case d.used(a):
				out = append(out, reason(apitypes.NFLDraftReasonCodePickUsed, team, fmt.Sprintf("Pick %d has already been made", a.overall), nil))
			case d.holder(a) != team:
				out = append(out, reason(apitypes.NFLDraftReasonCodeNotOwned, team,
					fmt.Sprintf("%s does not hold %s", d.p.teamName(team), d.p.label(a)), nil))
			}
		}
	}
	own(s.gives, s.offer.FromTeam)
	own(s.gets, s.offer.WithTeam)
	if len(out) > 0 {
		return out
	}
	after := d.st.clone()
	ad := draft{p: d.p, st: &after}
	ad.apply(s)
	for _, team := range []string{s.offer.FromTeam, s.offer.WithTeam} {
		out = append(out, d.capProblem(ad, team)...)
		if n, before := ad.rosterSize(team), d.rosterSize(team); n > rosterLimit && n > before {
			out = append(out, reason(apitypes.NFLDraftReasonCodeRosterLimit, team,
				fmt.Sprintf("%s would have %d players, over the %d-player limit", d.p.teamName(team), n, rosterLimit), nil))
		}
	}
	return out
}

// capProblem fails a trade only when it adds contract money to a team that
// ends over the cap. Picks carry no contract, so a pick-only trade never
// fails it: the rookie pool a pick brings is signed later, after the club
// has made room, as every club over the December projection does.
func (d draft) capProblem(after draft, team string) []apitypes.NFLDraftReason {
	total, before := after.capTotal(team), d.capTotal(team)
	over := total - d.p.capIn(0)
	if over <= 0 || total < before || after.contracts(team) <= d.contracts(team) {
		return nil
	}
	amount := float64(over)
	return []apitypes.NFLDraftReason{reason(apitypes.NFLDraftReasonCodeOverCap, team,
		fmt.Sprintf("%s would be %s over the %d cap", d.p.teamName(team), millions(over), d.p.LeagueYear), &amount)}
}

// apply makes a legal trade: picks change hands, players change teams, the
// sender's remaining prorated bonus accelerates onto its league year and
// the receiver takes the cap number less the bonus.
func (d draft) apply(s sides) {
	move := func(as []asset, from, to string) {
		for _, a := range as {
			if a.player == nil {
				d.st.PickOwner[a.key] = to
				continue
			}
			d.st.Dead[from] += deadDollars(a.player)
			for _, c := range a.player.Contract {
				s := c.Season - d.p.Seasons[0]
				if s < 0 || s >= len(d.p.Seasons) {
					continue
				}
				d.addCommitted(from, s, -c.CapNumber)
				d.addCommitted(to, s, c.CapNumber-c.ProratedBonus)
			}
			d.st.PlayerTeam[a.key] = to
		}
	}
	move(s.gives, s.offer.FromTeam, s.offer.WithTeam)
	move(s.gets, s.offer.WithTeam, s.offer.FromTeam)
}

// addCommitted changes a team's committed cap in the season at index s,
// copying its line first so a cloned state never shares it.
func (d draft) addCommitted(team string, s int, dollars int64) {
	line := make([]int64, len(d.p.Seasons))
	copy(line, d.st.Committed[team])
	line[s] += dollars
	d.st.Committed[team] = line
}

// verdict is a computer team's answer to an offer.
type verdict struct {
	accepted bool
	gain     float64
	margin   float64
	reasons  []apitypes.NFLDraftReason
}

// margin is a team's bar in this session: its general manager's margin,
// spread by the session seed so drafts differ, fixed per team so the same
// offer always meets the same bar.
func (d draft) margin(team string) float64 {
	u := rng(d.st.Seed, "margin", team).Float64()
	return d.p.team(team).GM.Margin * (1 + marginJitter*(u-0.5))
}

// neutralShort is how far past the neutral tolerance the receiving team
// (with_team) would give up value; 0 when within it.
func (d draft) neutralShort(s sides) float64 {
	gain := d.p.neutralGain(s.gives, s.gets)
	allowed := neutralTolerance * d.neutralSize(s)
	return math.Max(0, -gain-allowed)
}

// decide is with_team's answer: yes when its frame gains more than its
// margin and the neutral frame does not show it overpaying. It depends on
// the state, the seed and the offer alone, never on a roll, so the same
// offer gets the same answer.
func (d draft) decide(s sides) verdict {
	team := s.offer.WithTeam
	f := d.frame(team)
	v := verdict{gain: d.p.frameGain(f, s.gives, s.gets), margin: d.margin(team)}
	short := d.neutralShort(s)
	v.accepted = v.gain > v.margin && short == 0
	name := d.p.teamName(team)
	var lead apitypes.NFLDraftReason
	switch {
	case v.accepted:
		lead = reason(apitypes.NFLDraftReasonCodeFrameGain, team, fmt.Sprintf("%s gains %.1f points by its own measure", name, points(v.gain)), amountOf(v.gain))
	case v.gain <= v.margin:
		lead = reason(apitypes.NFLDraftReasonCodeValueShort, team, fmt.Sprintf("%s wants %.1f more points of value", name, points(v.margin-v.gain)), amountOf(v.margin-v.gain))
	default:
		lead = reason(apitypes.NFLDraftReasonCodeValueShort, team, fmt.Sprintf("%s will not overpay by %.1f points for a fit", name, points(short)), amountOf(short))
	}
	v.reasons = append([]apitypes.NFLDraftReason{lead}, d.largestTerm(f, s))
	return v
}

// largestTerm is the frame's largest single term of the trade for with_team.
func (d draft) largestTerm(f frame, s sides) apitypes.NFLDraftReason {
	team, name := s.offer.WithTeam, d.p.teamName(s.offer.WithTeam)
	best, text := 0.0, ""
	for _, a := range s.gives {
		if v := d.p.assetValue(f, a, true); math.Abs(v) > math.Abs(best) || text == "" {
			best, text = v, fmt.Sprintf("%s values %s at %.1f points", name, d.p.label(a), points(v))
		}
	}
	for _, a := range s.gets {
		v := d.p.assetValue(f, a, false)
		if a.player != nil {
			v += f.weights[0] * deadPoints(a.player)
		}
		if math.Abs(v) > math.Abs(best) || text == "" {
			best, text = v, fmt.Sprintf("Giving up %s costs %s %.1f points", d.p.label(a), name, points(v))
		}
	}
	return reason(apitypes.NFLDraftReasonCodeFrameGain, team, text, amountOf(best))
}

// neutralBalance is from_team's gain in the neutral frame.
func (d draft) neutralBalance(s sides) float64 {
	return d.p.neutralGain(s.gets, s.gives)
}

// counterSearch bounds the counter's search: the singles tried and the
// best few paired.
const (
	counterSingles = 40
	counterPairs   = 10
)

// counter is the smallest addition from from_team's assets that makes
// with_team say yes, trying first the assets with_team values most
// relative to from_team. It asks for picks first (Lane 322): a player only
// when no picks will do and the member's own offer already carried a
// player, and never a prospect drafted in this session. Nil when none
// within reach does.
func (d draft) counter(s sides) *apitypes.NFLDraftOffer {
	if c := d.counterFrom(s, d.teamPicks(s.offer.FromTeam)); c != nil || !hasPlayer(s) {
		return c
	}
	var veterans []asset
	for _, a := range d.teamPlayers(s.offer.FromTeam) {
		if !strings.HasPrefix(a.key, prospectPrefix) {
			veterans = append(veterans, a)
		}
	}
	return d.counterFrom(s, append(d.teamPicks(s.offer.FromTeam), veterans...))
}

// hasPlayer reports a player on either side of an offer.
func hasPlayer(s sides) bool {
	isPlayer := func(a asset) bool { return a.player != nil }
	return slices.ContainsFunc(s.gives, isPlayer) || slices.ContainsFunc(s.gets, isPlayer)
}

// counterFrom is the smallest addition from pool that makes with_team say
// yes, nil when none within reach does.
func (d draft) counterFrom(s sides, pool []asset) *apitypes.NFLDraftOffer {
	from, with := s.offer.FromTeam, s.offer.WithTeam
	fFrom, fWith := d.frame(from), d.frame(with)
	type cand struct {
		a          asset
		cost, gain float64
	}
	var cands []cand
	for _, a := range pool {
		if slices.ContainsFunc(s.gives, func(g asset) bool { return g.key == a.key }) {
			continue
		}
		gain := d.p.assetValue(fWith, a, true)
		if gain <= 0 {
			continue
		}
		cands = append(cands, cand{a: a, cost: math.Max(0.1, d.p.assetValue(fFrom, a, false)), gain: gain})
	}
	slices.SortStableFunc(cands, func(x, y cand) int { return cmpDesc(x.gain/x.cost, y.gain/y.cost) })
	cands = cands[:min(len(cands), counterSingles)]
	try := func(add ...cand) (float64, bool) {
		trial := s
		trial.gives = slices.Clone(s.gives)
		cost := 0.0
		for _, c := range add {
			trial.gives = append(trial.gives, c.a)
			cost += c.cost
		}
		return cost, d.decide(trial).accepted && len(d.problems(trial)) == 0
	}
	var best []cand
	bestCost := math.Inf(1)
	for _, c := range cands {
		if cost, ok := try(c); ok && cost < bestCost {
			best, bestCost = []cand{c}, cost
		}
	}
	if best == nil {
		top := cands[:min(len(cands), counterPairs)]
		for i := range top {
			for j := i + 1; j < len(top); j++ {
				if cost, ok := try(top[i], top[j]); ok && cost < bestCost {
					best, bestCost = []cand{top[i], top[j]}, cost
				}
			}
		}
	}
	if best == nil {
		return nil
	}
	out := s.offer
	out.Give = slices.Clone(s.offer.Give)
	for _, c := range best {
		out.Give = append(out.Give, c.a.ref)
	}
	return &out
}

func cmpDesc(a, b float64) int {
	switch {
	case a > b:
		return -1
	case a < b:
		return 1
	}
	return 0
}
