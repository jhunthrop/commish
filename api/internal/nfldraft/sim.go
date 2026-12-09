package nfldraft

import (
	"errors"
	"fmt"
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
	// offerRate is the chance a team behind the member, whose target is
	// likely gone before its own pick, offers to move up.
	offerRate = 0.25
	// tradeWindow is how far behind the pick on the clock a team moving up
	// may sit.
	tradeWindow = 10
	// maxOffers caps the computer's offers at one member turn.
	maxOffers = 2
	// offerPremium is what a computer offer gives the member in a neutral
	// frame, at least, so it reads as a real offer.
	offerPremium = 0.5
	// sweetenDepth is how many of the payer's picks are tried as additions.
	sweetenDepth = 8
)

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

// movingUp is a team behind overall whose target is likely gone before its
// own pick, with that pick.
type movingUp struct {
	team string
	pick int
}

// suitors are the computer teams within the window behind overall whose
// top target at overall ranks ahead of their own pick.
func (d draft) suitors(overall int, onClock string) []movingUp {
	var out []movingUp
	for _, team := range d.p.idx.teamOrder {
		if team == onClock || d.isMember(team) {
			continue
		}
		own := d.firstPickAfter(team, overall, tradeWindow)
		if own == 0 {
			continue
		}
		if target := d.choose(team, overall, nil); target != nil && target.BoardRank < own {
			out = append(out, movingUp{team: team, pick: own})
		}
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
	for _, up := range d.suitors(overall, team) {
		theirs := d.pickAsset(d.p.idx.pickKeys[up.pick-1])
		base := sides{offer: apitypes.NFLDraftOffer{WithTeam: team, FromTeam: up.team,
			Give: []apitypes.NFLDraftAsset{theirs.ref}, Get: []apitypes.NFLDraftAsset{current.ref}},
			gives: []asset{theirs}, gets: []asset{current}}
		upMargin := d.margin(up.team)
		s, ok := d.sweeten(base, true, func(s sides) bool {
			upGain := d.p.frameGain(d.p.idx.frames[up.team], s.gets, s.gives)
			return upGain > -upMargin && d.decide(s).accepted && len(d.problems(s)) == 0
		})
		if ok {
			return s, true
		}
	}
	return sides{}, false
}

// offerMember is the computer's offers to the member on the clock: teams
// moving up for a target likely gone, each at its general manager's rate,
// each offer worth at least offerPremium to the member in a neutral frame.
func (d draft) offerMember() []apitypes.NFLDraftEvent {
	overall, member, ok := d.onClock()
	if !ok || d.st.OffersAt == overall {
		return nil
	}
	d.st.OffersAt = overall
	current := d.pickAsset(d.p.idx.pickKeys[overall-1])
	var events []apitypes.NFLDraftEvent
	for _, up := range d.suitors(overall, member) {
		if len(events) == maxOffers {
			break
		}
		gm := d.p.team(up.team).GM
		if rng(d.st.Seed, "offer", overall, up.team).Float64() >= offerRate*gm.TradeRate*(1+gm.UpBias) {
			continue
		}
		theirs := d.pickAsset(d.p.idx.pickKeys[up.pick-1])
		base := sides{offer: apitypes.NFLDraftOffer{WithTeam: up.team, FromTeam: member,
			Give: []apitypes.NFLDraftAsset{current.ref}, Get: []apitypes.NFLDraftAsset{theirs.ref}},
			gives: []asset{current}, gets: []asset{theirs}}
		upMargin := d.margin(up.team)
		s, ok := d.sweeten(base, false, func(s sides) bool {
			upGain := d.p.frameGain(d.p.idx.frames[up.team], s.gives, s.gets)
			return d.neutralBalance(s) >= offerPremium && upGain > -upMargin && len(d.problems(s)) == 0
		})
		if !ok {
			continue
		}
		events = append(events, d.addPending(s, overall))
	}
	return events
}

func (d draft) addPending(s sides, overall int) apitypes.NFLDraftEvent {
	d.st.OfferSeq++
	id := fmt.Sprintf("o%d", d.st.OfferSeq)
	target := d.choose(s.offer.WithTeam, overall, nil)
	reasons := []apitypes.NFLDraftReason{
		reason(apitypes.NFLDraftReasonCodeFrameGain, s.offer.WithTeam,
			fmt.Sprintf("%s wants to move up to No. %d for %s", d.p.teamName(s.offer.WithTeam), overall, target.Name), nil),
		reason(apitypes.NFLDraftReasonCodeFrameGain, s.offer.FromTeam,
			fmt.Sprintf("In a neutral view you gain %.1f points", points(d.neutralBalance(s))), amountOf(d.neutralBalance(s))),
	}
	d.st.Pending = append(d.st.Pending, PendingOffer{ID: id, Offer: s.offer, Reasons: reasons})
	offer := s.offer
	return apitypes.NFLDraftEvent{Kind: apitypes.NFLDraftEventKindOffer, Team: s.offer.WithTeam, OfferId: &id, Trade: &offer}
}

// sweeten adds the smallest of the payer's other picks (up to two) that
// makes ok hold. The payer is from_team when inGives, else with_team.
func (d draft) sweeten(base sides, inGives bool, ok func(sides) bool) (sides, bool) {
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
	extras = extras[:min(len(extras), sweetenDepth)]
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
