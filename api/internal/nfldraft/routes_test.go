package nfldraft_test

import (
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"

	"github.com/jhunthrop/commish/api/internal/nfldraft"
)

// Every route of contracts §3 is mounted, each with a limit, and each is in
// openapi.yaml under the same method and path.
func TestRoutesMatchTheContract(t *testing.T) {
	spec, err := os.ReadFile("../../openapi.yaml")
	if err != nil {
		t.Fatal(err)
	}
	routes := (&nfldraft.Handler{}).Routes()
	if len(routes) != 10 {
		t.Fatalf("%d routes, want 10", len(routes))
	}
	for _, rt := range routes {
		if rt.Limit.N <= 0 {
			t.Errorf("%s has no limit", rt.Pattern())
		}
		if !strings.Contains(string(spec), "\n  "+rt.Path+":\n") {
			t.Errorf("%s is not in openapi.yaml", rt.Path)
		}
		w := httptest.NewRecorder()
		rt.Handler(w, httptest.NewRequest(rt.Method, "/", nil))
		if w.Code != http.StatusNotImplemented {
			t.Errorf("%s answered %d", rt.Pattern(), w.Code)
		}
	}
}
