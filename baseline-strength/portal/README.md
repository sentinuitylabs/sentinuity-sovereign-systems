# Baseline Strength client portal

A separate Cloudflare Pages project. The public website doesn't depend on it.

**Mode:** `demo`. The server accepts only made-up adults with `@example.com` addresses. Don't switch `MODE` to `live` until every item under "Before real clients" is done.

## Structure
- `public/`: the app. No framework, no third-party scripts.
- `functions/api/[[path]].js`: sends every `/api/*` request to `src/app.js`.
- `src/app.js`: sessions, roles, ownership checks, consent, screening gate, approval, logging.
- `src/engine.js`: programming rules, validation, progression. Deterministic, no AI.
- `src/catalogue.js`, `src/details.js`: exercises, equipment, demands, set-up, common errors, preparation and coach checks.
- `src/transfer.js`: the Baseline Transfer Framework (exercise links, evidence labels, profiles). The public exercise map is built from it.
- `src/resources.js`: the Movement Preparation Library and check-in wording. To publish a video, set `status: 'ready'`, `url`, `reviewed_by` and `reviewed_on`. All four are needed.
- `src/mfa.js`: the coach's second sign-in step (authenticator app codes and recovery codes).
- `migrations/`: D1 schema.

## Settings (Pages project)
- D1 binding `DB`
- Secret `PEPPER`: 64 random characters. Changing it makes every password stop working.
- Variable `MODE`
- R2 binding `VIDEOS` (optional, private bucket). Without it, technique videos stay switched off.

## Test
`npm run build` runs syntax checks and the test suite (Node 22.13 or later, no install). `test/e2e.py` is the browser walkthrough against a local server.

## Backup and restore
1. `npx wrangler d1 export <database> --remote --output export.sql`
2. `node scripts/backup.mjs verify export.sql` restores it into an empty database and checks integrity, links and row counts.
3. To roll back recent changes in place, use D1 Time Travel. Export files contain personal records: store them encrypted and delete them on schedule. Videos in R2 aren't in the export.

## Where the rules live
| Rule | Code |
|---|---|
| Client data is keyed to the signed-in user | `src/app.js`, "Client" section |
| Coach access goes through `coach_id` | `src/app.js`, "Coach" section |
| Screening, consent and intake gate | `gate()` in `src/app.js`, `screeningState()` in `src/engine.js` |
| Only approved programs reach clients | `prog` query and unique index `one_approved` |
| Limits a coach can't override | `exclusion()` and `validate()` in `src/engine.js` |

| Pyramids, back-offs and pauses | `SCHEMES`, `validate()` in `src/engine.js` |
| Coach second step before any client data | "Coaches need a second step" in `src/app.js` |

## Before real clients
1. Privacy notice, consent wording and overseas hosting reviewed by a qualified adviser.
2. The second sign-in step set up on the real coach account, with recovery codes stored safely. (Built; tested with made-up accounts.)
3. Independent security review.
4. A restore drill on the live database (the local drill passes), a breach plan and a seven-year retention process.
5. Current insurance, first aid and registration confirmed.
6. A new, empty live database. Never reuse the demo one.
