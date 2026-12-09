package nfldraft

import (
	"fmt"
	"math"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

// Words for reasons and offers: plain, no em dashes, no semicolons.

var roundWords = []string{"", "first", "second", "third", "fourth", "fifth", "sixth", "seventh"}

func (p *Pack) teamName(code string) string {
	if t := p.team(code); t != nil {
		return t.Name
	}
	return code
}

// label names an asset in a sentence: "the No. 14 pick", "Dallas's 2028
// second-round pick", a player's name.
func (p *Pack) label(a asset) string {
	switch {
	case a.player != nil:
		return a.player.Name
	case a.overall > 0:
		return fmt.Sprintf("the No. %d pick", a.overall)
	default:
		round := fmt.Sprintf("round %d", a.future.Round)
		if a.future.Round < len(roundWords) {
			round = roundWords[a.future.Round] + "-round"
		}
		return fmt.Sprintf("%s's %d %s pick", p.teamName(a.future.OriginalTeam), a.future.Season, round)
	}
}

// points rounds to one decimal for the words and the amounts.
func points(x float64) float64 { return math.Round(x*10) / 10 }

func millions(dollars int64) string { return fmt.Sprintf("$%.1fM", float64(dollars)/1e6) }

func reason(code apitypes.NFLDraftReasonCode, team, text string, amount *float64) apitypes.NFLDraftReason {
	return apitypes.NFLDraftReason{Code: code, Team: team, Text: text, Amount: amount}
}

func amountOf(x float64) *float64 {
	v := points(x)
	return &v
}
