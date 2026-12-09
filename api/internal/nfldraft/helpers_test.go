package nfldraft

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"github.com/jhunthrop/commish/api/internal/apitypes"
)

const smallPackPath = "../../../shared/fixtures/nfl-draft/pack-small.json"

// testPack is the fixture pack, changed by mutate (when given) before it
// is checked and indexed, so a test can bend one fact of it.
func testPack(t testing.TB, mutate func(*Pack)) *Pack {
	t.Helper()
	raw, err := os.ReadFile(filepath.Clean(smallPackPath))
	if err != nil {
		t.Fatal(err)
	}
	if mutate != nil {
		var p Pack
		if err := json.Unmarshal(raw, &p); err != nil {
			t.Fatal(err)
		}
		mutate(&p)
		if raw, err = json.Marshal(&p); err != nil {
			t.Fatal(err)
		}
	}
	p, err := ParsePack(raw)
	if err != nil {
		t.Fatal(err)
	}
	return p
}

// withTradeMargin is the fallback real packs carry while the trade gate
// fails: every frame values picks by slot_value.
func withTradeMargin(p *Pack) {
	p.Fallbacks = append(p.Fallbacks, Fallback{Piece: fallbackTradeMargin, Label: "Trade values use the slot chart this week"})
}

// valuations are the two pick rules of contracts §2, each test running
// under both.
var valuations = []struct {
	name   string
	mutate func(*Pack)
}{
	{"target rule", nil},
	{"trade margin fallback", withTradeMargin},
}

func newDraft(p *Pack, seed uint64, members ...string) draft {
	st := newState(p, members, 2, string(apitypes.NFLDraftSessionCreateSpeedInstant), seed)
	return draft{p: p, st: &st}
}

func pickOf(season, round int, original string) apitypes.NFLDraftAsset {
	seq := 0
	return apitypes.NFLDraftAsset{Kind: apitypes.NFLDraftAssetKindPick, Season: &season, Round: &round, OriginalTeam: &original, CompSeq: &seq}
}

func playerOf(id string) apitypes.NFLDraftAsset {
	return apitypes.NFLDraftAsset{Kind: apitypes.NFLDraftAssetKindPlayer, PlayerId: &id}
}

func offerOf(from, with string, give, get []apitypes.NFLDraftAsset) apitypes.NFLDraftOffer {
	return apitypes.NFLDraftOffer{FromTeam: from, WithTeam: with, Give: give, Get: get}
}

func assets(refs ...apitypes.NFLDraftAsset) []apitypes.NFLDraftAsset { return refs }
