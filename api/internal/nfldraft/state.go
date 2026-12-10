package nfldraft

import (
	"maps"
	"slices"
	"strings"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// State is a session's draft as it stands, kept whole in the session row.
type State struct {
	Seed    uint64   `json:"seed"`
	Members []string `json:"members"`
	Rounds  int      `json:"rounds"`
	Speed   string   `json:"speed"`
	// Made is how many picks are made: the pick on the clock is Made + 1.
	Made int `json:"made"`
	// PickOwner is every pick's holder, this draft and the next two.
	PickOwner map[string]string `json:"pick_owner"`
	// PlayerTeam is each player who changed teams in the session, drafted
	// prospects included, with his team now.
	PlayerTeam map[string]string `json:"player_team"`
	// Committed is each team's change in committed cap by season (the
	// pack's seasons) from players traded in the session.
	Committed map[string][]int64 `json:"committed"`
	// Dead is each team's dead money from players it traded, all of it on
	// the league year (the draft is before June 1).
	Dead     map[string]int64 `json:"dead"`
	Drafted  []Drafted        `json:"drafted"`
	Trades   []TradeRecord    `json:"trades"`
	Pending  []PendingOffer   `json:"pending"`
	OfferSeq int              `json:"offer_seq"`
	// OffersAt is the overall the computer last made offers to the member at.
	OffersAt int `json:"offers_at"`
}

// Drafted is one pick made.
type Drafted struct {
	Overall    int    `json:"overall"`
	Team       string `json:"team"`
	ProspectID string `json:"prospect_id"`
	Via        string `json:"via"`
	// Need is the team's need at his position at the moment of the pick
	// (Lane 324), what the grade's need fit reads; nil in a state stored
	// before it.
	Need *float64 `json:"need,omitempty"`
}

// TradeRecord is one trade done in the session, before the pick at Overall,
// with what each side gained, measured when it was made.
type TradeRecord struct {
	Offer   apitypes.NFLDraftOffer `json:"offer"`
	Overall int                    `json:"overall"`
	Member  bool                   `json:"member"`
	Sides   []TradeSide            `json:"sides"`
}

// TradeSide is one team's side of a trade, in points.
type TradeSide struct {
	Team string `json:"team"`
	// Frame is the gain in the team's frame before the dead money it creates.
	Frame float64 `json:"frame"`
	// Neutral is the gain in the neutral frame, dead money included.
	Neutral float64 `json:"neutral"`
	// Dead is the weighted dead money the team created.
	Dead float64 `json:"dead"`
	// Roster is the change in its roster value over the grade's seasons.
	Roster float64 `json:"roster"`
}

// PendingOffer is a computer team's offer to the member, open until answered
// or the member's pick is made.
type PendingOffer struct {
	ID      string                    `json:"id"`
	Offer   apitypes.NFLDraftOffer    `json:"offer"`
	Reasons []apitypes.NFLDraftReason `json:"reasons"`
	// NeedPosition is the position of the prospect the team wants, empty
	// in a state stored before Lane 322.
	NeedPosition string `json:"need_position,omitempty"`
}

// newState is a draft at its first pick.
func newState(p *Pack, members []string, rounds int, speed string, seed uint64) State {
	owners := map[string]string{}
	for i, pick := range p.Order.Picks {
		owners[p.idx.pickKeys[i]] = pick.OwnerTeam
	}
	for _, f := range p.FuturePicks {
		owners[pickKey(f.Season, f.Round, f.OriginalTeam, 0)] = f.OwnerTeam
	}
	return State{
		Seed: seed, Members: members, Rounds: rounds, Speed: speed, PickOwner: owners,
		PlayerTeam: map[string]string{}, Committed: map[string][]int64{}, Dead: map[string]int64{},
		Drafted: []Drafted{}, Trades: []TradeRecord{}, Pending: []PendingOffer{},
	}
}

// draft is a session's state read against its pack.
type draft struct {
	p  *Pack
	st *State
}

// clone is a deep copy, so a trial (a counter, a simulated run) never
// touches the state it starts from.
func (s State) clone() State {
	out := s
	out.Members = append([]string(nil), s.Members...)
	out.PickOwner = maps.Clone(s.PickOwner)
	out.PlayerTeam = maps.Clone(s.PlayerTeam)
	out.Committed = make(map[string][]int64, len(s.Committed))
	for team, by := range s.Committed {
		out.Committed[team] = slices.Clone(by)
	}
	out.Dead = maps.Clone(s.Dead)
	out.Drafted = append([]Drafted{}, s.Drafted...)
	out.Trades = append([]TradeRecord{}, s.Trades...)
	out.Pending = append([]PendingOffer{}, s.Pending...)
	return out
}

// lastPick is the session's last overall: the end of its last round.
func (d draft) lastPick() int {
	last := 0
	for _, pick := range d.p.Order.Picks {
		if pick.Round <= d.st.Rounds {
			last = pick.Overall
		}
	}
	return last
}

func (d draft) done() bool { return d.st.Made >= d.lastPick() }

// onClock is the overall on the clock and its holder; ok false when done.
func (d draft) onClock() (int, string, bool) {
	if d.done() {
		return 0, "", false
	}
	overall := d.st.Made + 1
	return overall, d.st.PickOwner[d.p.idx.pickKeys[overall-1]], true
}

func (d draft) isMember(team string) bool {
	for _, m := range d.st.Members {
		if m == team {
			return true
		}
	}
	return false
}

// taken is the set of prospects already drafted.
func (d draft) taken() map[string]bool {
	out := make(map[string]bool, len(d.st.Drafted))
	for _, dr := range d.st.Drafted {
		out[dr.ProspectID] = true
	}
	return out
}

// asset is a reference resolved against the pack and the state.
type asset struct {
	ref     apitypes.NFLDraftAsset
	key     string
	overall int // a current pick's overall, else 0
	future  *FuturePick
	player  *Player
}

// resolve reads an asset reference; ok false when the pack has no such
// pick or player.
func (d draft) resolve(ref apitypes.NFLDraftAsset) (asset, bool) {
	if ref.Kind == apitypes.NFLDraftAssetKindPick {
		return d.resolvePick(ref)
	}
	if ref.PlayerId == nil {
		return asset{}, false
	}
	pl, ok := d.player(*ref.PlayerId)
	return asset{ref: ref, key: *ref.PlayerId, player: pl}, ok
}

func (d draft) resolvePick(ref apitypes.NFLDraftAsset) (asset, bool) {
	if ref.Season == nil || ref.Round == nil || ref.OriginalTeam == nil {
		return asset{}, false
	}
	seq := 0
	if ref.CompSeq != nil {
		seq = *ref.CompSeq
	}
	key := pickKey(*ref.Season, *ref.Round, *ref.OriginalTeam, seq)
	if overall, ok := d.p.idx.overall[key]; ok {
		return asset{ref: ref, key: key, overall: overall}, true
	}
	if f, ok := d.p.idx.future[key]; ok {
		return asset{ref: ref, key: key, future: f}, true
	}
	return asset{}, false
}

// player is a player as the session has him. One traded in the session
// carries no prorated bonus any more (it stayed with his first team), and a
// drafted prospect is on his rookie deal.
func (d draft) player(id string) (*Player, bool) {
	if pid, ok := strings.CutPrefix(id, prospectPrefix); ok {
		for _, dr := range d.st.Drafted {
			if dr.ProspectID == pid {
				pl := d.p.draftedPlayer(d.p.idx.prospects[pid], d.st.PlayerTeam[id], dr.Overall)
				return &pl, true
			}
		}
		return nil, false
	}
	base, ok := d.p.idx.players[id]
	if !ok {
		return nil, false
	}
	team, moved := d.st.PlayerTeam[id]
	if !moved {
		return base, true
	}
	pl := *base
	pl.Team = team
	pl.Contract = make([]ContractYear, len(base.Contract))
	for i, c := range base.Contract {
		c.CapNumber -= c.ProratedBonus
		c.ProratedBonus = 0
		pl.Contract[i] = c
	}
	return &pl, true
}

// holder is the team holding an asset now.
func (d draft) holder(a asset) string {
	if a.player != nil {
		return a.player.Team
	}
	return d.st.PickOwner[a.key]
}

// used reports a current pick already made.
func (d draft) used(a asset) bool { return a.overall > 0 && a.overall <= d.st.Made }

// rosterSize is a team's players now: the pack's, moved by trades, plus
// the prospects it drafted.
func (d draft) rosterSize(team string) int {
	n := d.p.idx.roster[team]
	for id, now := range d.st.PlayerTeam {
		from := ""
		if base, ok := d.p.idx.players[id]; ok {
			from = base.Team
		}
		if from == team && now != team {
			n--
		}
		if now == team && from != team {
			n++
		}
	}
	return n
}

// capTotal is a team's league-year cap: committed top 51 (players moved
// and drafted in the session included), dead money, and the rookie pool for
// the picks it still holds.
func (d draft) capTotal(team string) int64 {
	return d.contracts(team) + d.rookiePool(team)
}

// contracts is a team's league-year contract money, committed and dead,
// without the rookie pool of the picks it holds.
func (d draft) contracts(team string) int64 { return d.committed(team, 0) + d.dead(team, 0) }

// committed is a team's committed cap in the season at index s: the pack's,
// moved by trades, plus the rookie deals of the prospects it drafted.
func (d draft) committed(team string, s int) int64 {
	total := d.p.team(team).Cap[s].CommittedTop51
	if line := d.st.Committed[team]; s < len(line) {
		total += line[s]
	}
	for _, dr := range d.st.Drafted {
		if dr.Team == team {
			total += d.p.rookieCap(dr.Overall, s)
		}
	}
	return total
}

// dead is a team's dead money in the season at index s: the pack's, and in
// the league year what its trades accelerated.
func (d draft) dead(team string, s int) int64 {
	total := d.p.team(team).Cap[s].Dead
	if s == 0 {
		total += d.st.Dead[team]
	}
	return total
}

// rookiePool is the league-year rookie cap of the current picks a team
// holds and has not used.
func (d draft) rookiePool(team string) int64 {
	var total int64
	for i, key := range d.p.idx.pickKeys {
		if i+1 > d.st.Made && d.st.PickOwner[key] == team {
			total += d.p.rookieCap(i+1, 0)
		}
	}
	return total
}

// capSpace is the room under the league-year cap, negative when over.
func (d draft) capSpace(team string) int64 { return d.p.capIn(0) - d.capTotal(team) }

// teamPicks is every pick a team holds and has not used, this draft first.
func (d draft) teamPicks(team string) []asset {
	var out []asset
	for i, key := range d.p.idx.pickKeys {
		if i+1 > d.st.Made && d.st.PickOwner[key] == team {
			out = append(out, d.pickAsset(key))
		}
	}
	for _, f := range d.p.FuturePicks {
		key := pickKey(f.Season, f.Round, f.OriginalTeam, 0)
		if d.st.PickOwner[key] == team {
			out = append(out, d.pickAsset(key))
		}
	}
	return out
}

// teamPlayers is every player a team holds now.
func (d draft) teamPlayers(team string) []asset {
	var out []asset
	for i := range d.p.Players {
		id := d.p.Players[i].PlayerID
		if pl, _ := d.player(id); pl.Team == team {
			out = append(out, playerAsset(pl))
		}
	}
	for _, dr := range d.st.Drafted {
		id := prospectPrefix + dr.ProspectID
		if pl, _ := d.player(id); pl.Team == team {
			out = append(out, playerAsset(pl))
		}
	}
	return out
}

func playerAsset(pl *Player) asset {
	id := pl.PlayerID
	return asset{ref: apitypes.NFLDraftAsset{Kind: apitypes.NFLDraftAssetKindPlayer, PlayerId: &id}, key: id, player: pl}
}

// pickAsset is the asset for a pick key the pack has.
func (d draft) pickAsset(key string) asset {
	if overall, ok := d.p.idx.overall[key]; ok {
		pick := d.p.Order.Picks[overall-1]
		ref := pickRef(d.p.DraftYear, pick.Round, pick.OriginalTeam, key)
		ref.Overall = &overall
		return asset{ref: ref, key: key, overall: overall}
	}
	f := d.p.idx.future[key]
	return asset{ref: pickRef(f.Season, f.Round, f.OriginalTeam, key), key: key, future: f}
}

func pickRef(season, round int, original, key string) apitypes.NFLDraftAsset {
	seq := 0
	if i := strings.LastIndexByte(key, '-'); i >= 0 && key[i+1:] != "0" {
		for _, c := range key[i+1:] {
			seq = seq*10 + int(c-'0')
		}
	}
	return apitypes.NFLDraftAsset{Kind: apitypes.NFLDraftAssetKindPick, Season: &season, Round: &round, OriginalTeam: &original, CompSeq: &seq}
}
