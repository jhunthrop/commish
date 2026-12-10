package nfldraft_test

import (
	"net/http"
	"os"
	"strings"
	"testing"
	"time"

	"github.com/jhunthrop/commish/api/internal/httpx"
	"github.com/jhunthrop/commish/api/internal/nfldraft"
)

// Every route of contracts §3 is mounted, each with a limit, and each is in
// openapi.yaml under the same path.
func TestRoutesMatchTheContract(t *testing.T) {
	spec, err := os.ReadFile("../../openapi.yaml")
	if err != nil {
		t.Fatal(err)
	}
	routes := (&nfldraft.Handler{}).Routes()
	if len(routes) != 11 {
		t.Fatalf("%d routes, want 11", len(routes))
	}
	for _, rt := range routes {
		if rt.Limit.N <= 0 {
			t.Errorf("%s has no limit", rt.Pattern())
		}
		if !strings.Contains(string(spec), "\n  "+rt.Path+":\n") {
			t.Errorf("%s is not in openapi.yaml", rt.Path)
		}
	}
}

// minCreatesPerMinute is the brief's floor: a client may start at least
// ten drafts a minute (Lane 322).
const minCreatesPerMinute = 10

// TestCreateAllowsTenAMinute: one client starting a draft every six
// seconds for two minutes, then ten more at once, is never refused, and a
// flood past the limit is.
func TestCreateAllowsTenAMinute(t *testing.T) {
	var create httpx.Route
	for _, rt := range (&nfldraft.Handler{}).Routes() {
		if rt.Method == http.MethodPost && rt.Path == "/nfl-draft/sessions" {
			create = rt
		}
	}
	now := time.Date(2026, 12, 9, 18, 0, 0, 0, time.UTC)
	l := httpx.NewLimiter(create.Limit, func() time.Time { return now })
	for i := range 2 * minCreatesPerMinute {
		if ok, _ := l.Allow("ip:client"); !ok {
			t.Fatalf("draft %d at a draft every 6 seconds refused", i+1)
		}
		now = now.Add(time.Minute / minCreatesPerMinute)
	}
	for i := range minCreatesPerMinute {
		if ok, _ := l.Allow("ip:burst"); !ok {
			t.Fatalf("draft %d of a burst of %d refused", i+1, minCreatesPerMinute)
		}
	}
	refused := false
	for range create.Limit.N + 1 {
		if ok, _ := l.Allow("ip:flood"); !ok {
			refused = true
		}
	}
	if !refused {
		t.Fatal("a flood of creates was never refused")
	}
}
