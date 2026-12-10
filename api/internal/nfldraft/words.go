package nfldraft

import (
	"fmt"
	"math"
	"strings"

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

// labels names a set of assets in a sentence: "the No. 7 pick and the
// No. 39 pick", three or more with commas.
func (p *Pack) labels(as []asset) string { return p.labelsWith(as, p.label) }

// labelsWith names a set of assets in a sentence, each by name.
func (p *Pack) labelsWith(as []asset, name func(asset) string) string {
	names := make([]string, len(as))
	for i, a := range as {
		names[i] = name(a)
	}
	switch len(names) {
	case 0:
		return "nothing"
	case 1:
		return names[0]
	}
	return strings.Join(names[:len(names)-1], ", ") + " and " + names[len(names)-1]
}

// position is a position in words: the bare noun and the noun with its
// article.
type position struct {
	noun, withArticle string
}

var positionNames = map[string]position{
	"QB": {"quarterback", "a quarterback"}, "RB": {"running back", "a running back"},
	"WR": {"wide receiver", "a wide receiver"}, "TE": {"tight end", "a tight end"},
	"OT": {"offensive tackle", "an offensive tackle"}, "IOL": {"interior offensive line", "an interior lineman"},
	"EDGE": {"edge rusher", "an edge rusher"}, "IDL": {"interior defensive line", "a defensive tackle"},
	"LB": {"linebacker", "a linebacker"}, "CB": {"cornerback", "a cornerback"}, "S": {"safety", "a safety"},
	"K": {"kicker", "a kicker"}, "P": {"punter", "a punter"}, "LS": {"long snapper", "a long snapper"},
}

// positionWords is a position in words, its code when the list has none.
func positionWords(code string) position {
	if w, ok := positionNames[code]; ok {
		return w
	}
	return position{noun: code, withArticle: code}
}

// ordinal is 1st, 2nd, 3rd, 11th, 22nd.
func ordinal(n int) string {
	suffix := "th"
	if n%100 < 11 || n%100 > 13 {
		switch n % 10 {
		case 1:
			suffix = "st"
		case 2:
			suffix = "nd"
		case 3:
			suffix = "rd"
		}
	}
	return fmt.Sprintf("%d%s", n, suffix)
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
