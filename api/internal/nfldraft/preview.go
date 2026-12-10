package nfldraft

import (
	"math"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// The outlook's close band (Lane 325): an offer with_team turns down is
// close when its shortfall is within closeFloor points or closeShare of the
// larger side, whichever is more.
const (
	closeFloor = 3.0
	closeShare = 0.15
)

// preview is an offer's legality, its neutral balance for the member, the
// neutral points of every asset either club holds, the clubs that want to
// move up when the member is on the clock, and with_team's outlook as a band
// (contracts §3, Lane 325). It never carries with_team's own numbers. With
// fill, it adds the counter's smallest addition from the member's side.
func (d draft) preview(o apitypes.NFLDraftOffer, fill bool) apitypes.NFLDraftTradePreview {
	s := d.resolveOffer(o)
	problems := d.problems(s)
	values, suitors := d.assetValues(o.FromTeam, o.WithTeam), d.suitorsFor(o.FromTeam)
	out := apitypes.NFLDraftTradePreview{
		Legal: len(problems) == 0, Problems: problems, NeutralBalance: points(d.neutralBalance(s)),
		Values: &values, Suitors: &suitors,
	}
	if !out.Legal || len(s.gives)+len(s.gets) == 0 {
		return out
	}
	v := d.decide(s)
	outlook := d.outlook(s, v)
	out.Outlook = &outlook
	if fill {
		out.Fill = d.fill(s, v)
	}
	return out
}

// outlook is with_team's answer as a band: likely_yes when it takes the
// offer, close when its shortfall is within the close band, else unlikely.
func (d draft) outlook(s sides, v verdict) apitypes.NFLDraftOutlook {
	if v.accepted {
		return apitypes.NFLDraftOutlookLikelyYes
	}
	shortfall := d.neutralShort(s)
	if v.gain <= v.margin {
		shortfall = v.margin - v.gain
	}
	if shortfall <= math.Max(closeFloor, closeShare*d.neutralSize(s)) {
		return apitypes.NFLDraftOutlookClose
	}
	return apitypes.NFLDraftOutlookUnlikely
}

// neutralSize is the larger side of a trade in the neutral frame.
func (d draft) neutralSize(s sides) float64 {
	n := d.p.idx.neutral
	in, out := 0.0, 0.0
	for _, a := range s.gives {
		in += d.p.assetValue(n, a, true)
	}
	for _, a := range s.gets {
		out += d.p.assetValue(n, a, false)
	}
	return math.Max(math.Abs(in), math.Abs(out))
}

// fill is the offer with the counter's smallest addition from the member's
// side, the offer itself when with_team already takes it, nil when nothing
// within reach does.
func (d draft) fill(s sides, v verdict) *apitypes.NFLDraftOffer {
	if v.accepted {
		offer := s.offer
		return &offer
	}
	return d.counter(s)
}

// assetValues is every asset from and with hold, in neutral points as each
// side of a trade counts it: from's as sent (its dead money included), with's
// as received, so the get side less the give side is the neutral balance.
func (d draft) assetValues(from, with string) []apitypes.NFLDraftAssetValue {
	n := d.p.idx.neutral
	out := []apitypes.NFLDraftAssetValue{}
	add := func(team string, receiving bool) {
		for _, a := range append(d.teamPicks(team), d.teamPlayers(team)...) {
			v := d.p.assetValue(n, a, receiving)
			if !receiving && a.player != nil {
				v += n.weights[0] * deadPoints(a.player)
			}
			out = append(out, apitypes.NFLDraftAssetValue{Team: team, Asset: a.ref, Points: points(v)})
		}
	}
	add(from, false)
	add(with, true)
	return out
}

// suitorsFor is the computer clubs that want to move up to the pick team is
// on the clock with: the clubs the computer's offers come from, before the
// draw. Empty when team is not on the clock.
func (d draft) suitorsFor(team string) []apitypes.NFLDraftSuitor {
	out := []apitypes.NFLDraftSuitor{}
	overall, onClock, ok := d.onClock()
	if !ok || onClock != team {
		return out
	}
	for _, up := range d.suitors(overall, team, offerWindow(overall), true) {
		out = append(out, apitypes.NFLDraftSuitor{
			Team: up.team, Pick: up.pick, ProspectId: up.target.ProspectID, Name: up.target.Name,
			Position: apitypes.NFLDraftPosition(up.target.Position), Need: needLevel(d.p.idx.frames[up.team].needOf(up.target.Position)),
		})
	}
	return out
}
