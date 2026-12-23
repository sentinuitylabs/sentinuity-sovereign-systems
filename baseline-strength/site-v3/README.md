# baselinestrength.com: production release, 23 December 2026

Exact contents of Cloudflare Pages deployment `d7d77386-2dc5-4401-886d-15871468a75b` (project `baselinestrength`, branch `production`).
This is the live site. The older files in the parent folder are the September release.

- `dist/`: every static file, byte for byte. `RELEASE_MANIFEST.json` lists the Pages hash of each.
- `_worker.js`, `_routes.json`: router. Form posts go to the `baselinestrength-forms` Worker through the `FORMS` service binding. It also adds the new links and gold header emblem to `/` and `/open`.
- `build-pages.mjs`: source for `/methodology` and `/foundation-01`.

To redeploy, copy `_worker.js` and `_routes.json` into `dist/` and upload that folder to the `production` branch.
Rollback point: `a5437a4b-6116-4045-b265-a1dd79ada0a2`.
