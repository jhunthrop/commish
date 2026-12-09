//go:build !race

package nfldraft

// raceSlowdown is 1 outside the race detector: the budget as written.
const raceSlowdown = 1
