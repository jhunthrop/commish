package nfldraft

import (
	"fmt"
	"hash/fnv"
	"math/rand/v2"
)

// rng is a generator fixed by the session seed and a purpose, so every
// draw in a session (a computer pick, an offer, a margin) replays exactly.
func rng(seed uint64, parts ...any) *rand.Rand {
	h := fnv.New64a()
	for _, p := range parts {
		_, _ = fmt.Fprint(h, p, "|")
	}
	return rand.New(rand.NewPCG(seed, h.Sum64()))
}
