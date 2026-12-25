// Backup and restore drill for a D1 export. Usage:
//   node scripts/backup.mjs verify export.sql [counts.json]   restore into a new empty database and check it
// Take the export with: npx wrangler d1 export <database> --remote --output export.sql
import { DatabaseSync } from 'node:sqlite'; import { readFileSync } from 'node:fs';
const [, , cmd, file, want] = process.argv; if (cmd !== 'verify' || !file) { console.error('Usage: node scripts/backup.mjs verify export.sql [counts.json]'); process.exit(2); }
export const TABLES = ['users', 'consents', 'screenings', 'intakes', 'observations', 'programs', 'logs', 'checkins', 'requests', 'reviews', 'movement_reports', 'rest_days', 'videos', 'video_consents', 'deletion_requests', 'mfa', 'mfa_recovery', 'audit'];
const db = new DatabaseSync(':memory:'); db.exec(readFileSync(file, 'utf8'));
const integrity = db.prepare('PRAGMA integrity_check').get().integrity_check, orphans = db.prepare('PRAGMA foreign_key_check').all().length, n = Object.fromEntries(TABLES.map((t) => [t, db.prepare(`SELECT COUNT(*) n FROM ${t}`).get().n]));
for (const p of db.prepare('SELECT data FROM programs').all()) JSON.parse(p.data);
const diff = want ? Object.entries(JSON.parse(readFileSync(want, 'utf8'))).filter(([t, v]) => n[t] !== v) : [];
console.log(JSON.stringify({ integrity, orphans, counts: n, mismatches: diff }, null, 1)); process.exit(integrity === 'ok' && !orphans && !diff.length ? 0 : 1);
