package nfldraft

import (
	"errors"
	"fmt"
	"math"
	"slices"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// Engine errors the handlers answer 409 for.
var (
	ErrNotMemberTurn = errors.New("nfldraft: it is not a member team's turn")
	ErrMemberTurn    = errors.New("nfldraft: a member team is on the clock")
	ErrTaken         = errors.New("nfldraft: that prospect is taken or not on the board")
	ErrDone          = errors.New("nfldraft: the draft is over")
)

// Trade rates (design §7.5), scaled by each general manager's trade_rate,
// which is relative to the league's mean (1.0).
const (
	// cpuTradeRate is the chance a computer team on the clock looks to move
	// down, per pick.
	cpuTradeRate = 0.06
	// tradeWindow is how far behind the pick on the clock a computer team
	// moving up in a computer trade may sit.
	tradeWindow = 10
	// maxOffers caps the computer's offers at one member turn.
	maxOffers = 3
	// offerPremium is what a computer offer gives the member in a neutral
	// frame, at least, so it reads as a real offer.
	offerPremium = 0.5
	// sweetenDepth is how many of the payer's picks a computer trade down
	// tries as additions. An offer to the member tries them all
	// (offerSweetenDepth): moving up to the top of the draft costs a club
	// its better picks, which the cheapest eight never reach (Lane 324).
	sweetenDepth      = 8
	offerSweetenDepth = math.MaxInt
)

// Offers to the member (Lane 322). A suitor is a team behind the member,
// within offerWindowBase picks plus (offerWindowTop - overall) /
// offerWindowStep (so the window widens at the top of the draft), with a
// high or medium need at the position of the prospect it would take at the
// member's pick, who is ranked ahead of its own pick. Each suitor calls at
// its round's rate x trade_rate x (1 + up_bias).
const (
	offerWindowBase = 10
	offerWindowTop  = 32
	offerWindowStep = 3
)

// offerRates is the chance a suitor calls, by round (index 0 unused); past
// the last entry the last rate holds. Tuned on the 2027 dev pack against
// the 200-draft gate (Lane 322 report).
var offerRates = []float64{0, 0.40, 0.25, 0.20, 0.12}

// offerRate is a round's chance a suitor calls.
func offerRate(round int) float64 { return offerRates[min(round, len(offerRates)-1)] }

// offerWindow is how far behind overall a suitor may sit.
func offerWindow(overall int) int {
	return offerWindowBase + max(0, offerWindowTop-overall)/offerWindowStep
}

// advance runs computer turns: to the member's next turn (until member) or
// one pick (until next). A member turn reached starts with the computer's
// offers to the member.
func (d draft) advance(until apitypes.NFLDraftAdvanceInputUntil) ([]apitypes.NFLDraftEvent, error) {
	events := []apitypes.NFLDraftEvent{}
	if _, team, ok := d.onClock(); !ok {
		return events, ErrDone
	} else if d.isMember(team) {
		return events, ErrMemberTurn
	}
	for {
		overall, team, ok := d.onClock()
		if !ok {
			return events, nil
		}
		if d.isMember(team) {
			return append(events, d.offerMember()...), nil
		}
		events = append(events, d.computerTurn(overall, team)...)
		if until == apitypes.NFLDraftAdvanceInputUntilNext {
			if _, next, ok := d.onClock(); ok && d.isMember(next) {
				events = append(events, d.offerMember()...)
			}
			return events, nil
		}
	}
}

// computerTurn is one computer pick, maybe after a trade down.
func (d draft) computerTurn(overall int, team string) []apitypes.NFLDraftEvent {
	var events []apitypes.NFLDraftEvent
	if s, ok := d.tradeDown(overall, team); ok {
		d.trade(s, false)
		offer := s.offer
		events = append(events, apitypes.NFLDraftEvent{Kind: apitypes.NFLDraftEventKindTrade, Team: team, Trade: &offer})
		team = s.offer.FromTeam
	}
	pr := d.choose(team, overall, rng(d.st.Seed, "pick", overall))
	dr := d.record(overall, team, pr)
	return append(events, pickEvent(dr))
}

func pickEvent(dr Drafted) apitypes.NFLDraftEvent {
	overall, id := dr.Overall, dr.ProspectID
	return apitypes.NFLDraftEvent{Kind: apitypes.NFLDraftEventKindPick, Team: dr.Team, Overall: &overall, ProspectId: &id}
}

// pickMember makes the member's pick; the computer's open offers lapse.
func (d draft) pickMember(prospectID string) ([]apitypes.NFLDraftEvent, error) {
	overall, team, ok := d.onClock()
	if !ok {
		return nil, ErrDone
	}
	if !d.isMember(team) {
		return nil, ErrNotMemberTurn
	}
	pr, known := d.p.idx.prospects[prospectID]
	if !known || d.taken()[prospectID] {
		return nil, ErrTaken
	}
	d.st.Pending = []PendingOffer{}
	events := []apitypes.NFLDraftEvent{pickEvent(d.record(overall, team, pr))}
	if _, next, ok := d.onClock(); ok && d.isMember(next) {
		events = append(events, d.offerMember()...)
	}
	return events, nil
}

// movingUp is a team behind overall that wants a prospect likely gone
// before its own pick, with that pick and the prospect.
type movingUp struct {
	team   string
	pick   int
	target *Prospect
}

// suitors are the computer teams within window behind overall whose top
// target at overall ranks ahead of their own pick; with needed, only those
// with a high or medium need at the target's position.
func (d draft) suitors(overall int, onClock string, window int, needed bool) []movingUp {
	var out []movingUp
	for _, team := range d.p.idx.teamOrder {
		if team == onClock || d.isMember(team) {
			continue
		}
		own := d.firstPickAfter(team, overall, window)
		if own == 0 {
			continue
		}
		target := d.choose(team, overall, nil)
		if target == nil || target.BoardRank >= own {
			continue
		}
		if needed && d.frame(team).needOf(target.Position) < needMedium {
			continue
		}
		out = append(out, movingUp{team: team, pick: own, target: target})
	}
	slices.SortStableFunc(out, func(a, b movingUp) int { return a.pick - b.pick })
	return out
}

// tradeDown is the trade a computer team on the clock makes with a team
// moving up, when the draw says it looks and a deal clears both: the team
// on the clock by its margin, the one moving up within its own margin.
func (d draft) tradeDown(overall int, team string) (sides, bool) {
	rate := cpuTradeRate * d.p.team(team).GM.TradeRate
	if rng(d.st.Seed, "trade-down", overall).Float64() >= rate {
		return sides{}, false
	}
	current := d.pickAsset(d.p.idx.pickKeys[overall-1])
	for _, up := range d.suitors(overall, team, tradeWindow, false) {
		theirs := d.pickAsset(d.p.idx.pickKeys[up.pick-1])
		base := sides{offer: apitypes.NFLDraftOffer{WithTeam: team, FromTeam: up.team,
			Give: []apitypes.NFLDraftAsset{theirs.ref}, Get: []apitypes.NFLDraftAsset{current.ref}},
			gives: []asset{theirs}, gets: []asset{current}}
		upMargin, upFrame := d.margin(up.team), d.frame(up.team)
		s, ok := d.sweeten(base, true, sweetenDepth, func(s sides) bool {
			upGain := d.p.frameGain(upFrame, s.gets, s.gives)
			return upGain > -upMargin && d.decide(s).accepted && len(d.problems(s)) == 0
		})
		if ok {
			return s, true
		}
	}
	return sides{}, false
}

// offerMember is the computer's offers to the member on the clock: teams
// behind with a need at the position of a prospect they would take here,
// likely gone before their own pick, each at its round's rate and its
// general manager's. A suitor counts what that prospect is worth to it at
// its need over what its frame credits the pick with (targetPremium), so an
// offer pays the member at least offerPremium in a neutral frame while the
// suitor, the prospect counted, loses no more than its margin.
func (d draft) offerMember() []apitypes.NFLDraftEvent {
	overall, member, ok := d.onClock()
	if !ok || !d.isMember(member) || d.st.OffersAt == overall {
		return nil
	}
	d.st.OffersAt = overall
	current := d.pickAsset(d.p.idx.pickKeys[overall-1])
	rate := offerRate(d.p.Order.Picks[overall-1].Round)
	var events []apitypes.NFLDraftEvent
	for _, up := range d.suitors(overall, member, offerWindow(overall), true) {
		if len(events) == maxOffers {
			break
		}
		gm := d.p.team(up.team).GM
		if rng(d.st.Seed, "offer", overall, up.team).Float64() >= rate*gm.TradeRate*(1+gm.UpBias) {
			continue
		}
		theirs := d.pickAsset(d.p.idx.pickKeys[up.pick-1])
		base := sides{offer: apitypes.NFLDraftOffer{WithTeam: up.team, FromTeam: member,
			Give: []apitypes.NFLDraftAsset{current.ref}, Get: []apitypes.NFLDraftAsset{theirs.ref}},
			gives: []asset{current}, gets: []asset{theirs}}
		f := d.frame(up.team)
		premium, upMargin := d.targetPremium(f, up.target, current), d.margin(up.team)
		s, ok := d.sweeten(base, false, offerSweetenDepth, func(s sides) bool {
			upGain := d.p.frameGain(f, s.gives, s.gets) + premium
			return d.neutralBalance(s) >= offerPremium && upGain > -upMargin && len(d.problems(s)) == 0
		})
		if !ok {
			continue
		}
		events = append(events, d.addPending(s, overall, up.target))
	}
	return events
}

// targetPremium is what a team's frame misses when it moves up for a
// prospect: his rookie-deal worth at its need over the rookie scale at the
// pick, less what the frame credits the pick with; 0 when the frame
// already credits the pick with as much.
func (d draft) targetPremium(f frame, target *Prospect, pick asset) float64 {
	rookie := 0.0
	for s := range rookieDealSeasons {
		rookie += f.weights[s] * float64(d.p.rookieCap(pick.overall, s)) * pointsPerDollar
	}
	return max(0, f.needOf(target.Position)*rookieWorth(f, target)-rookie-d.p.pickValue(f, pick))
}

func (d draft) addPending(s sides, overall int, target *Prospect) apitypes.NFLDraftEvent {
	d.st.OfferSeq++
	id := fmt.Sprintf("o%d", d.st.OfferSeq)
	gain := d.neutralBalance(s)
	reasons := []apitypes.NFLDraftReason{
		reason(apitypes.NFLDraftReasonCodeFrameGain, s.offer.WithTeam,
			fmt.Sprintf("%s needs %s and wants No. %d for %s.", d.p.teamName(s.offer.WithTeam),
				positionWords(target.Position).withArticle, overall, target.Name), nil),
		reason(apitypes.NFLDraftReasonCodeFrameGain, s.offer.FromTeam,
			fmt.Sprintf("You get %s for No. %d, %.1f points more than you give.", d.p.labels(s.gets), overall, points(gain)), amountOf(gain)),
	}
	d.st.Pending = append(d.st.Pending, PendingOffer{ID: id, Offer: s.offer, Reasons: reasons, NeedPosition: target.Position})
	offer := s.offer
	return apitypes.NFLDraftEvent{Kind: apitypes.NFLDraftEventKindOffer, Team: s.offer.WithTeam, OfferId: &id, Trade: &offer}
}

// sweeten adds the smallest of the payer's other picks (up to two, from
// its depth cheapest) that makes ok hold. The payer is from_team when
// inGives, else with_team.
func (d draft) sweeten(base sides, inGives bool, depth int, ok func(sides) bool) (sides, bool) {
	if ok(base) {
		return base, true
	}
	payer, have := base.offer.WithTeam, base.gets
	if inGives {
		payer, have = base.offer.FromTeam, base.gives
	}
	n := d.p.idx.neutral
	var extras []asset
	for _, a := range d.teamPicks(payer) {
		if !slices.ContainsFunc(have, func(h asset) bool { return h.key == a.key }) {
			extras = append(extras, a)
		}
	}
	slices.SortStableFunc(extras, func(x, y asset) int {
		return -cmpDesc(d.p.assetValue(n, x, false), d.p.assetValue(n, y, false))
	})
	extras = extras[:min(len(extras), depth)]
	with := func(add ...asset) sides {
		s := base
		for _, a := range add {
			if inGives {
				s.gives = append(slices.Clone(s.gives), a)
				s.offer.Give = append(slices.Clone(s.offer.Give), a.ref)
			} else {
				s.gets = append(slices.Clone(s.gets), a)
				s.offer.Get = append(slices.Clone(s.offer.Get), a.ref)
			}
		}
		return s
	}
	for _, a := range extras {
		if s := with(a); ok(s) {
			return s, true
		}
	}
	for i := range extras {
		for j := i + 1; j < len(extras); j++ {
			if s := with(extras[i], extras[j]); ok(s) {
				return s, true
			}
		}
	}
	return sides{}, false
}
