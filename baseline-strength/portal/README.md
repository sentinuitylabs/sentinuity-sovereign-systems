# Baseline Strength client portal

A separate Cloudflare Pages project. The public website doesn't depend on it.

**Mode:** `demo`. The server accepts only made-up adults with `@example.com` addresses. Don't switch `MODE` to `live` until every item under "Before real clients" is done.

## Structure
- `public/`: the app. No framework, no third-party scripts.
- `functions/api/[[path]].js`: sends every `/api/*` request to `src/app.js`.
- `src/app.js`: sessions, roles, ownership checks, consent, screening gate, approval, logging.
- `src/engine.js`: programming rules, validation, progression. Deterministic, no AI.
- `src/catalogue.js`: exercises, equipment and demands.
- `migrations/`: D1 schema.

## Settings (Pages project)
- D1 binding `DB`
- Secret `PEPPER`: 64 random characters. Changing it makes every password stop working.
- Variable `MODE`

## Test
`npm run build` runs syntax checks and the test suite (Node 22.13 or later, no install). `test/e2e.py` is the browser walkthrough against a local server.

## Where the rules live
| Rule | Code |
|---|---|
| Client data is keyed to the signed-in user | `src/app.js`, "Client" section |
| Coach access goes through `coach_id` | `src/app.js`, "Coach" section |
| Screening, consent and intake gate | `gate()` in `src/app.js`, `screeningState()` in `src/engine.js` |
| Only approved programs reach clients | `prog` query and unique index `one_approved` |
| Limits a coach can't override | `exclusion()` and `validate()` in `src/engine.js` |

## Before real clients
1. Privacy notice, consent wording and overseas hosting reviewed by a qualified adviser.
2. A second sign-in step for the coach account.
3. Independent security review.
4. Tested backup and restore, a breach plan and a seven-year retention process.
5. Current insurance, first aid and registration confirmed.
6. A new, empty live database. Never reuse the demo one.
