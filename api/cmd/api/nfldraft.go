package main

import (
	"context"
	"log/slog"
	"math/rand/v2"
	"time"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5/pgxpool"

	"github.com/jhunthrop/commish/api/internal/config"
	"github.com/jhunthrop/commish/api/internal/nfldraft"
	"github.com/jhunthrop/commish/api/internal/runs"
)

// nflDraft is the NFL mock draft's handler: packs from the runs bucket
// (the latest loaded now, in the background, and re-read every 15
// minutes), sessions in app.nfl_draft_sessions. With no runs bucket the
// routes answer 503.
func nflDraft(ctx context.Context, cfg config.API, pool *pgxpool.Pool, now func() time.Time, log *slog.Logger) *nfldraft.Handler {
	var packs nfldraft.Packs = nfldraft.NewStaticPacks()
	grader := nfldraft.NewGrader()
	if cfg.Runs.Configured() {
		objects, err := runs.NewR2Objects(cfg.Runs)
		if err != nil {
			log.Error("nfldraft: runs bucket", "err", err)
		} else {
			r2 := &nfldraft.R2Packs{Objects: objects, Now: now, Log: log,
				OnCurrent: func(p *nfldraft.Pack) { grader.Warm(ctx, p, log) }}
			go func() {
				if _, err := r2.Current(context.WithoutCancel(ctx)); err != nil {
					log.Warn("nfldraft: no pack at start", "err", err)
				}
			}()
			packs = r2
		}
	}
	return &nfldraft.Handler{
		Packs: packs, Store: &nfldraft.PGStore{Pool: pool}, Grader: grader,
		Now: now, NewID: uuid.New, Seed: rand.Uint64, Log: log,
	}
}
