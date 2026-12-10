package nfldraft

import (
	"errors"
	"fmt"
	"slices"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// maxAssetsPerSide bounds an offer, as the contract's schema does.
const maxAssetsPerSide = 12

// ErrOfferNotFound is an offer id the session holds no open offer for.
var ErrOfferNotFound = errors.New("nfldraft: no such open offer")

// checkOffer is a member's offer read for shape: from a team the member
// runs, to a computer team, something on at least one side, no asset twice.
// The answer names the field at fault, nil when the shape is right.
func (d draft) checkOffer(o apitypes.NFLDraftOffer) map[string]string {
	switch {
	case !d.isMember(o.FromTeam):
		return map[string]string{"from_team": "must be a team you run"}
	case d.p.team(o.WithTeam) == nil || d.isMember(o.WithTeam):
		return map[string]string{"with_team": "must be a team the computer runs"}
	case len(o.Give)+len(o.Get) == 0:
		return map[string]string{"give": "an offer needs at least one asset"}
	case len(o.Give) > maxAssetsPerSide || len(o.Get) > maxAssetsPerSide:
		return map[string]string{"give": fmt.Sprintf("at most %d assets a side", maxAssetsPerSide)}
	}
	seen := map[string]bool{}
	for _, ref := range slices.Concat(o.Give, o.Get) {
		key := refKey(ref)
		if seen[key] {
			return map[string]string{"give": "an asset appears twice"}
		}
		seen[key] = true
	}
	return nil
}

func refKey(ref apitypes.NFLDraftAsset) string {
	if ref.Kind == apitypes.NFLDraftAssetKindPlayer {
		if ref.PlayerId == nil {
			return "player:"
		}
		return "player:" + *ref.PlayerId
	}
	v := func(p *int) int {
		if p == nil {
			return 0
		}
		return *p
	}
	team := ""
	if ref.OriginalTeam != nil {
		team = *ref.OriginalTeam
	}
	return pickKey(v(ref.Season), v(ref.Round), team, v(ref.CompSeq))
}

// preview is an offer's legality and its neutral balance for the member;
// never the computer team's answer.
func (d draft) preview(o apitypes.NFLDraftOffer) apitypes.NFLDraftTradePreview {
	s := d.resolveOffer(o)
	problems := d.problems(s)
	return apitypes.NFLDraftTradePreview{Legal: len(problems) == 0, Problems: problems, NeutralBalance: points(d.neutralBalance(s))}
}

// propose is the computer team's answer to a member's offer, made at once
// when accepted. A declined legal offer may carry a counter.
func (d draft) propose(o apitypes.NFLDraftOffer) (bool, []apitypes.NFLDraftReason, *apitypes.NFLDraftOffer) {
	s := d.resolveOffer(o)
	if problems := d.problems(s); len(problems) > 0 {
		return false, problems, nil
	}
	v := d.decide(s)
	if !v.accepted {
		return false, v.reasons, d.counter(s)
	}
	d.trade(s, true)
	d.offerMember()
	return true, v.reasons, nil
}

// trade makes a legal trade and drops the computer's open offers it made
// impossible. A member's accepted trade is followed by offerMember: a trade
// that puts the member on the clock at a new pick brings the computer's
// offers there (Lane 324).
func (d draft) trade(s sides, member bool) {
	measured := d.tradeSides(s)
	d.apply(s)
	d.st.Trades = append(d.st.Trades, TradeRecord{Offer: s.offer, Overall: d.st.Made + 1, Member: member, Sides: measured})
	open := d.st.Pending[:0:0]
	for _, p := range d.st.Pending {
		if len(d.problems(d.resolveOffer(p.Offer))) == 0 {
			open = append(open, p)
		}
	}
	d.st.Pending = open
}

// answer accepts or declines a computer team's open offer.
func (d draft) answer(offerID string, accept bool) error {
	i := slices.IndexFunc(d.st.Pending, func(p PendingOffer) bool { return p.ID == offerID })
	if i < 0 {
		return ErrOfferNotFound
	}
	offer := d.st.Pending[i].Offer
	d.st.Pending = slices.Delete(slices.Clone(d.st.Pending), i, i+1)
	if !accept {
		return nil
	}
	s := d.resolveOffer(offer)
	if len(d.problems(s)) > 0 {
		return ErrOfferNotFound
	}
	d.trade(s, true)
	d.offerMember()
	return nil
}
