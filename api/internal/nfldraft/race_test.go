//go:build race

package nfldraft

// raceSlowdown widens time budgets under the race detector, which runs the
// engine several times slower than production.
const raceSlowdown = 10
