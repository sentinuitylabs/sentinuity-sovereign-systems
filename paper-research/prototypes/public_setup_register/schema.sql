-- Public-setup register schema (PROTOTYPE R5, 6 Dec 2026). Own database file; never the engine databases.
PRAGMA foreign_keys = ON;

CREATE TABLE psr_setup (
  setup_id            INTEGER PRIMARY KEY AUTOINCREMENT,
  canonical_key       TEXT NOT NULL UNIQUE,                 -- from 5_scout_quality leads.lead_key_for()
  kind                TEXT NOT NULL CHECK (kind IN ('repo','post','page','thread','other')),
  title               TEXT,
  family              TEXT CHECK (family IN ('trend','breakout','mean_reversion','copy_trade','market_making','other')),
  markets             TEXT,                                  -- free text, e.g. "SOL/USDC spot"
  venue               TEXT,
  timeframe           TEXT,
  evidence_level      TEXT NOT NULL DEFAULT 'CLAIM_ONLY'
                      CHECK (evidence_level IN ('CLAIM_ONLY','PINNED_REVISION','REPRODUCIBLE_LOGS','REPLAY_EVIDENCE')),
  status              TEXT NOT NULL DEFAULT 'NEW'
                      CHECK (status IN ('NEW','TRIAGED','UNDER_REVIEW','ACCEPTED_AS_RESEARCH_INPUT','REJECTED','DUPLICATE','QUARANTINED')),
  duplicate_of        INTEGER REFERENCES psr_setup(setup_id),
  first_seen_utc      TEXT,                                  -- derived from sightings, never hand-edited
  last_seen_utc       TEXT,
  created_by          TEXT NOT NULL,
  created_at_utc      TEXT NOT NULL,
  CHECK ((status = 'DUPLICATE') = (duplicate_of IS NOT NULL))
);

CREATE TABLE psr_sighting (
  sighting_id         INTEGER PRIMARY KEY AUTOINCREMENT,
  setup_id            INTEGER NOT NULL REFERENCES psr_setup(setup_id),
  raw_url             TEXT NOT NULL,
  canonical_url       TEXT NOT NULL,
  platform            TEXT NOT NULL,
  access_mode         TEXT NOT NULL CHECK (access_mode IN ('authorised_api','public_link','manual_intake')),
  sq_attempt_id       INTEGER,                               -- 5_scout_quality sq_attempts.attempt_id, when a scout found it
  entered_by          TEXT,                                  -- person, when entered by hand
  captured_at_utc     TEXT NOT NULL CHECK (captured_at_utc LIKE '____-__-__T__:__:__%Z'),
  capture_clock       TEXT NOT NULL,                         -- e.g. "HP system clock (NTP)"
  source_published_at_utc TEXT,                              -- copied from the platform; NULL if absent; never inferred
  source_edited_at_utc    TEXT,
  CHECK (sq_attempt_id IS NOT NULL OR entered_by IS NOT NULL),
  UNIQUE (setup_id, raw_url, captured_at_utc)
);

CREATE TABLE psr_snapshot (
  snapshot_id         INTEGER PRIMARY KEY AUTOINCREMENT,
  sighting_id         INTEGER NOT NULL REFERENCES psr_sighting(sighting_id),
  content_sha256      TEXT NOT NULL CHECK (length(content_sha256) = 64),
  simhash64           TEXT,                                  -- 16 hex digits over normalised text
  excerpt             TEXT CHECK (excerpt IS NULL OR length(excerpt) <= 300),
  excerpt_offset      INTEGER,
  commit_sha          TEXT,                                  -- pinned revision for repos
  screening           TEXT NOT NULL DEFAULT '[]',            -- JSON list of matched safety pattern names
  captured_at_utc     TEXT NOT NULL
);

CREATE TABLE psr_claim (
  claim_id            INTEGER PRIMARY KEY AUTOINCREMENT,
  setup_id            INTEGER NOT NULL REFERENCES psr_setup(setup_id),
  snapshot_id         INTEGER NOT NULL REFERENCES psr_snapshot(snapshot_id),
  claim_kind          TEXT NOT NULL CHECK (claim_kind IN ('performance','risk','method','other')),
  claimed_text        TEXT NOT NULL CHECK (length(claimed_text) <= 300),
  test_status         TEXT NOT NULL DEFAULT 'NOT_TESTED'
                      CHECK (test_status IN ('NOT_TESTED','REPRODUCED','NOT_REPRODUCED','NOT_REPRODUCIBLE')),
  test_note           TEXT
);

CREATE TABLE psr_duplicate_candidate (
  a_setup_id          INTEGER NOT NULL REFERENCES psr_setup(setup_id),
  b_setup_id          INTEGER NOT NULL REFERENCES psr_setup(setup_id),
  basis               TEXT NOT NULL CHECK (basis IN ('content_sha256','simhash')),
  distance            INTEGER,
  status              TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','MERGED','DISTINCT')),
  decided_by          TEXT,
  decided_at_utc      TEXT,
  PRIMARY KEY (a_setup_id, b_setup_id, basis),
  CHECK (a_setup_id < b_setup_id)
);

CREATE TABLE psr_review_event (                              -- append-only
  event_id            INTEGER PRIMARY KEY AUTOINCREMENT,
  setup_id            INTEGER NOT NULL REFERENCES psr_setup(setup_id),
  from_status         TEXT NOT NULL,
  to_status           TEXT NOT NULL,
  actor               TEXT NOT NULL,
  actor_role          TEXT NOT NULL CHECK (actor_role IN ('human','agent')),
  reason              TEXT NOT NULL CHECK (length(reason) >= 20),
  decided_at_utc      TEXT NOT NULL,
  -- agents may only create or triage; every decision is a human's
  CHECK (actor_role = 'human' OR to_status IN ('NEW','TRIAGED'))
);
CREATE TRIGGER psr_review_event_no_update BEFORE UPDATE ON psr_review_event BEGIN SELECT RAISE(ABORT, 'review log is append-only'); END;
CREATE TRIGGER psr_review_event_no_delete BEFORE DELETE ON psr_review_event BEGIN SELECT RAISE(ABORT, 'review log is append-only'); END;
CREATE TRIGGER psr_setup_no_delete BEFORE DELETE ON psr_setup BEGIN SELECT RAISE(ABORT, 'setups are never deleted; mark DUPLICATE or REJECTED'); END;
CREATE INDEX psr_sighting_setup ON psr_sighting(setup_id, captured_at_utc);
CREATE INDEX psr_snapshot_sha ON psr_snapshot(content_sha256);
