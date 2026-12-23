# baselinestrength.com: production release source

Source of the live Cloudflare Pages site (project `baselinestrength`, branch `production`). See `DEPLOYMENTS.md` for release IDs and rollback points.

- `dist/`: every static file, byte for byte. `RELEASE_MANIFEST.json` lists the Pages hash of each.
- `_worker.js`, `_routes.json`: router. Form posts go to the `baselinestrength-forms` Worker through the `FORMS` service binding. It also adds the nav links and gold header emblem to `/` and `/open`, and the "Built to adapt" section (`/#built-to-adapt`) to `/`.
- `build-pages.mjs`: source for `/methodology` and `/foundation-01`.

To redeploy, copy `_worker.js` and `_routes.json` into `dist/` and upload that folder to the `production` branch.
