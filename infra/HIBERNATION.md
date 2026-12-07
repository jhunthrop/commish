# Hibernation, 2026-12-06

Founder 2026-12-06: spin down all Commish infrastructure, look at it again next year. Ruling: pause and keep data (nothing deleted), site offline.

## What was turned off, and how to turn it back on

### GitHub
- `web.yml` disabled (it rebuilt and redeployed the site hourly). Restore: `gh workflow enable web.yml -R jhunthrop/commish`.

### Cloudflare (zone trycommish.app, 704792f55d2ebfc79e24c618bbfd0c9b)
Kept: MX, SPF and google-site-verification records (email), the zone, both R2 buckets and their data, the `commish-web` Worker script.
Removed (recreate exactly):
- Worker custom domain `trycommish.app` -> service `commish-web`, environment production. (Redeploying web.yml with wrangler also reattaches it from `web/wrangler.jsonc`.)
- Worker custom domain `www.trycommish.app` -> `commish-web`, production.
- R2 custom domain `images.trycommish.app` on bucket `commish-images` (disabled, minTLS 1.2).
- DNS CNAME `api.trycommish.app` -> `ghs.googlehosted.com`, DNS only, TTL auto.
- DNS CNAME `room.trycommish.app` -> `ghs.googlehosted.com`, DNS only, TTL auto.
- The `commish-web` workers.dev address and its preview URLs (disabled; `workers_dev` in wrangler.jsonc turns it back on at deploy).
- The proxied AAAA `100::` records on the apex and www went with the Worker custom domains (Cloudflare manages them).

### Google Cloud (project trycommish)
- All 21 Cloud Scheduler jobs in us-east1 PAUSED (research-*, espn-week-reads-*, api-notify, warm-*). Restore: `gcloud scheduler jobs resume <job> --location us-east1` for each (list with `gcloud scheduler jobs list --location us-east1`). Mind the seasonal ones: warm-advisor and warm-boards only matter in August and September.
- Cloud Run services `api`, `room`, `boards`, `advisor` set to `--ingress internal` (were `all`). Restore: `gcloud run services update <svc> --region us-east1 --ingress all`, then recreate the api/room CNAMEs above. A deploy from api.yml or research.yml does not reset ingress, so set it by hand.
- All 14 alert policies disabled (Monitoring API `enabled: false`). Restore: `infra/research-alerts.sh enable-absence` and `infra/service-alerts.sh apply`, or PATCH each back to enabled.
- The three uptime checks (api, room, web front page) are left in place. The API has no disable flag; they are free and their alert policies are off.
- Cloud Run jobs, Artifact Registry images and Secret Manager secrets are untouched (no cost at rest beyond image storage).

### Cloud SQL: left RUNNING on purpose
Founder 2026-12-06: leave the database, Forever Sixty uses it. Instance `commish-pg` holds the `foreversixty` database (user `foreversixty_app`) beside `commish`. Do not stop or delete it as part of Commish work. The `commish` database keeps its data as of 2026-12-06.

### Outside our infrastructure (founder's to cancel)
Tank01 stats plan (RapidAPI), the odds API plan, any Apple Developer enrolment. Keep the Namecheap renewal of trycommish.app and the Google email on the domain.
