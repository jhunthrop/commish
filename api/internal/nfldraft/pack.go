package nfldraft

import (
	"encoding/json"
	"errors"
	"fmt"
	"slices"
)

// The pack's schema version this engine reads (contracts §1).
const packSchema = 1

// fallbackTradeMargin is the fallback piece that puts current picks back on
// slot_value in every frame (contracts §2, amended by Lane 312).
const fallbackTradeMargin = "trade:margin"

// pointsPerDollar turns dollars into points: 1 point = $1M.
const pointsPerDollar = 1e-6

// rookieDealSeasons is the rookie deal's length the pick rule values over.
const rookieDealSeasons = 4

// Pack is the draft pack research writes (contracts §1), as read.
type Pack struct {
	Schema      int           `json:"schema"`
	Version     string        `json:"version"`
	BuiltAt     string        `json:"built_at"`
	DraftYear   int           `json:"draft_year"`
	LeagueYear  int           `json:"league_year"`
	Seasons     []int         `json:"seasons"`
	Cap         []LeagueCap   `json:"cap"`
	Fallbacks   []Fallback    `json:"fallbacks"`
	Order       Order         `json:"order"`
	FuturePicks []FuturePick  `json:"future_picks"`
	SlotValue   []SlotValue   `json:"slot_value"`
	RookieScale []RookieScale `json:"rookie_scale"`
	Teams       []Team        `json:"teams"`
	Players     []Player      `json:"players"`
	// PendingFreeAgents are players whose deal ended the season before the
	// draft: on no cap and not tradeable, each with his club's re-sign
	// chance (contracts §1, Lane 318; optional).
	PendingFreeAgents []PendingFreeAgent `json:"pending_free_agents"`
	Prospects         []Prospect         `json:"prospects"`
	// TeamsMedianByPosition and NeedDepthWeights are the need rule's
	// league median and depth slot weights by position (contracts §1, Lane
	// 324; optional). With both the engine reads need live after every
	// pick and trade; without, need stays the pack's.
	TeamsMedianByPosition map[string]float64   `json:"teams_median_by_position,omitempty"`
	NeedDepthWeights      map[string][]float64 `json:"need_depth_weights,omitempty"`
	// PositionPremium is p[pos], the multiplier on worth at a position in
	// the upgrade rule, measured on real veteran trades (contracts §1, Lane
	// 332; optional, 1 everywhere when absent).
	PositionPremium map[string]float64 `json:"position_premium,omitempty"`
	// FreeAgencyShare is the share of the draft-year cap a club still turns
	// into wins after April (contracts §1, Lanes 331 and 332; optional, 1
	// when absent): the cap a club saves by sending a player in the draft
	// window counts at it.
	FreeAgencyShare *float64 `json:"free_agency_share,omitempty"`
	// SellerRule is how a rebuild club reads an old veteran it sends
	// (contracts §1, Lane 333; optional, no discount when absent).
	SellerRule *SellerRule `json:"seller_rule,omitempty"`

	idx index
}

// SellerRule: a rebuild club reads a veteran it sends, aged at least
// RebuildAge at the pack's first season, at RebuildDiscount times his held
// worth in every season past the first, and never holds him below
// GoingRateFloor times his going rate (Lane 333, the floor by amendment A3;
// absent, no floor).
type SellerRule struct {
	RebuildDiscount float64 `json:"rebuild_discount"`
	RebuildAge      float64 `json:"rebuild_age"`
	GoingRateFloor  float64 `json:"going_rate_floor,omitempty"`
}

// LeagueCap is one season's salary cap.
type LeagueCap struct {
	Season    int   `json:"season"`
	Cap       int64 `json:"cap"`
	Projected bool  `json:"projected"`
}

// Fallback is one piece running on a fallback, with the words shown for it.
type Fallback struct {
	Piece string `json:"piece"`
	Label string `json:"label"`
}

// Order is this draft's order.
type Order struct {
	Final bool        `json:"final"`
	Picks []OrderPick `json:"picks"`
}

// OrderPick is one pick of this draft as the pack has it.
type OrderPick struct {
	Overall      int     `json:"overall"`
	Round        int     `json:"round"`
	PickInRound  int     `json:"pick_in_round"`
	OriginalTeam string  `json:"original_team"`
	OwnerTeam    string  `json:"owner_team"`
	Comp         bool    `json:"comp"`
	TieBrokenBy  *string `json:"tie_broken_by"`
}

// FuturePick is a pick in one of the two drafts after this one.
type FuturePick struct {
	Season          int       `json:"season"`
	Round           int       `json:"round"`
	OriginalTeam    string    `json:"original_team"`
	OwnerTeam       string    `json:"owner_team"`
	ExpectedOverall float64   `json:"expected_overall"`
	SurplusBySeason []float64 `json:"surplus_by_season"`
}

// SlotValue is the expected surplus of a pick at an overall slot.
type SlotValue struct {
	Overall         int       `json:"overall"`
	SurplusBySeason []float64 `json:"surplus_by_season"`
}

// RookieScale is the cap a pick at an overall slot costs, from the draft year.
type RookieScale struct {
	Overall     int     `json:"overall"`
	CapBySeason []int64 `json:"cap_by_season"`
}

// Team is one team's frame, cap and general manager.
type Team struct {
	Team          string             `json:"team"`
	Name          string             `json:"name"`
	Window        string             `json:"window"`
	SeasonWeights []float64          `json:"season_weights"`
	Need          map[string]float64 `json:"need"`
	Cap           []TeamCap          `json:"cap"`
	GM            GM                 `json:"gm"`
}

// TeamCap is a team's cap position in one season.
type TeamCap struct {
	Season         int   `json:"season"`
	CommittedTop51 int64 `json:"committed_top51"`
	Dead           int64 `json:"dead"`
	Space          int64 `json:"space"`
	// ExpectedResigns is the expected cap cost of the club's re-signings in
	// the season (Lane 318; nil in a pack without it). Not taken off Space.
	ExpectedResigns *int64 `json:"expected_resigns,omitempty"`
}

// GM is a team's general manager profile, fitted from its past trades.
type GM struct {
	Margin    float64            `json:"margin"`
	TradeRate float64            `json:"trade_rate"`
	UpBias    float64            `json:"up_bias"`
	PosPref   map[string]float64 `json:"pos_pref"`
}

// Player is a veteran under contract.
type Player struct {
	PlayerID      string    `json:"player_id"`
	Name          string    `json:"name"`
	Team          string    `json:"team"`
	Position      string    `json:"position"`
	Age           float64   `json:"age"`
	WorthBySeason []float64 `json:"worth_by_season"`
	// TradeWorthBySeason is a veteran's contract-blended worth, what the
	// trade valuation reads (Lane 332; absent for a rookie deal, which
	// reads WorthBySeason).
	TradeWorthBySeason []float64 `json:"trade_worth_by_season,omitempty"`
	// VeteranBySeason marks the seasons that read as a veteran's, where the
	// position premium applies (Lane 333): a first-round pick's original
	// five-year term reads as a rookie deal. Absent, every season with trade
	// worth is a veteran's.
	VeteranBySeason []bool         `json:"veteran_by_season,omitempty"`
	Contract        []ContractYear `json:"contract"`
	// Resign is his club's chance to re-sign him when his deal ends inside
	// the horizon (Lane 318; nil otherwise).
	Resign *Resign `json:"resign,omitempty"`
}

// Resign is a club's chance to re-sign a player whose deal ends, the new
// deal's APY in whole dollars, and the horizon seasons it counts in.
type Resign struct {
	Probability float64 `json:"probability"`
	ExpectedAPY int64   `json:"expected_apy"`
	Seasons     []int   `json:"seasons"`
}

// PendingFreeAgent is a player whose deal ended before the draft's league
// year, with his club's chance to re-sign him.
type PendingFreeAgent struct {
	PlayerID      string    `json:"player_id"`
	Name          string    `json:"name"`
	Team          string    `json:"team"`
	Position      string    `json:"position"`
	Age           float64   `json:"age"`
	WorthBySeason []float64 `json:"worth_by_season"`
	// TradeWorthBySeason is his contract-blended worth (Lane 332; optional).
	TradeWorthBySeason []float64 `json:"trade_worth_by_season,omitempty"`
	Resign             Resign    `json:"resign"`
}

// ContractYear is one season of a player's contract.
type ContractYear struct {
	Season           int   `json:"season"`
	CapNumber        int64 `json:"cap_number"`
	BaseSalary       int64 `json:"base_salary"`
	ProratedBonus    int64 `json:"prorated_bonus"`
	GuaranteedSalary int64 `json:"guaranteed_salary"`
	Void             bool  `json:"void"`
}

// Prospect is a draft prospect on the consensus board.
type Prospect struct {
	ProspectID    string    `json:"prospect_id"`
	Name          string    `json:"name"`
	Position      string    `json:"position"`
	School        string    `json:"school"`
	BoardRank     int       `json:"board_rank"`
	PositionRank  int       `json:"position_rank"`
	WorthBySeason []float64 `json:"worth_by_season"`
}

// ParsePack reads and checks a pack, then indexes it.
func ParsePack(raw []byte) (*Pack, error) {
	var p Pack
	if err := json.Unmarshal(raw, &p); err != nil {
		return nil, fmt.Errorf("nfldraft: parse pack: %w", err)
	}
	if err := p.validate(); err != nil {
		return nil, fmt.Errorf("nfldraft: pack %s: %w", p.Version, err)
	}
	p.idx = buildIndex(&p)
	return &p, nil
}

// HasFallback reports whether piece runs on a fallback in this pack.
func (p *Pack) HasFallback(piece string) bool {
	return slices.ContainsFunc(p.Fallbacks, func(f Fallback) bool { return f.Piece == piece })
}

func (p *Pack) validate() error {
	if p.Schema != packSchema {
		return fmt.Errorf("schema %d, this engine reads %d", p.Schema, packSchema)
	}
	n := len(p.Seasons)
	if n < rookieDealSeasons || p.Seasons[0] != p.LeagueYear || p.DraftYear != p.LeagueYear {
		return errors.New("seasons must start at the league year, the draft's, and cover the rookie deal")
	}
	if len(p.Cap) != n || len(p.Order.Picks) == 0 || len(p.Teams) < 2 {
		return errors.New("cap, order or teams missing")
	}
	for i, pick := range p.Order.Picks {
		if pick.Overall != i+1 {
			return fmt.Errorf("order pick %d has overall %d", i+1, pick.Overall)
		}
	}
	last := len(p.Order.Picks)
	if len(p.SlotValue) != last || len(p.RookieScale) != last {
		return errors.New("slot_value and rookie_scale must cover every pick")
	}
	return p.validateSeries(n)
}

func (p *Pack) validateSeries(n int) error {
	check := func(what string, got int) error {
		if got != n {
			return fmt.Errorf("%s has %d seasons, want %d", what, got, n)
		}
		return nil
	}
	var errs []error
	for i, s := range p.SlotValue {
		errs = append(errs, check(fmt.Sprintf("slot_value %d", i+1), len(s.SurplusBySeason)))
		if s.Overall != i+1 || p.RookieScale[i].Overall != i+1 {
			errs = append(errs, fmt.Errorf("slot %d out of order", i+1))
		}
		errs = append(errs, check(fmt.Sprintf("rookie_scale %d", i+1), len(p.RookieScale[i].CapBySeason)))
	}
	for _, f := range p.FuturePicks {
		errs = append(errs, check("future pick "+f.OriginalTeam, len(f.SurplusBySeason)))
	}
	for _, t := range p.Teams {
		errs = append(errs, check("team "+t.Team+" weights", len(t.SeasonWeights)), check("team "+t.Team+" cap", len(t.Cap)))
	}
	for _, pl := range p.Players {
		errs = append(errs, check("player "+pl.PlayerID, len(pl.WorthBySeason)))
		if pl.TradeWorthBySeason != nil {
			errs = append(errs, check("player "+pl.PlayerID+" trade worth", len(pl.TradeWorthBySeason)))
		}
		if pl.VeteranBySeason != nil {
			errs = append(errs, check("player "+pl.PlayerID+" veteran seasons", len(pl.VeteranBySeason)))
		}
	}
	for _, fa := range p.PendingFreeAgents {
		if fa.TradeWorthBySeason != nil {
			errs = append(errs, check("pending free agent "+fa.PlayerID+" trade worth", len(fa.TradeWorthBySeason)))
		}
	}
	for _, pr := range p.Prospects {
		errs = append(errs, check("prospect "+pr.ProspectID, len(pr.WorthBySeason)))
	}
	return errors.Join(errs...)
}
