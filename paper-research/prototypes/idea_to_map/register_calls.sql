-- Idea-to-map extension of the Public Setup Register (PROTOTYPE R5.1, 7 Dec 2026).
-- Loaded AFTER ../public_setup_register/schema.sql into the register's own database file.
-- Never the engine databases. Every call is a HYPOTHESIS for human review; nothing here places an order,
-- ranks a source for entry, or lets a mention spike trigger anything.
PRAGMA foreign_keys = ON;

-- One stated trade idea, exactly as published. Raw text is the excerpt (<= 300 chars) from psr_snapshot.
CREATE TABLE psr_call (
  call_id                 INTEGER PRIMARY KEY AUTOINCREMENT,
  setup_id                INTEGER NOT NULL REFERENCES psr_setup(setup_id),
  snapshot_id             INTEGER NOT NULL REFERENCES psr_snapshot(snapshot_id),
  source_handle           TEXT NOT NULL,              -- as shown on the platform (synthetic in fixtures)
  source_cluster          TEXT NOT NULL,              -- operator cluster: overlapping accounts share one
  source_published_at_utc TEXT NOT NULL CHECK (source_published_at_utc LIKE '____-__-__T__:__:__%Z'),
  version_no              INTEGER NOT NULL DEFAULT 1, -- 1 = as first published; edits are new versions
  raw_text                TEXT NOT NULL CHECK (length(raw_text) <= 300),
  instrument              TEXT,                       -- normalised, e.g. 'SOL/USDC'; NULL if not stated
  direction               TEXT CHECK (direction IN ('long','short')),
  entry_low               REAL, entry_high REAL,      -- stated entry as a range
  invalidation            REAL,                       -- stated invalidation price
  horizon_sec             INTEGER,                    -- stated holding horizon
  flags                   TEXT NOT NULL DEFAULT '[]', -- JSON: AMBIGUOUS_ENTRY, EDITED_LATER, DISCLOSED_INTEREST, ...
  eligible                INTEGER NOT NULL DEFAULT 0, -- 1 only if every field above is stated and unambiguous enough to replay
  ineligible_reason       TEXT,
  UNIQUE (snapshot_id, version_no)
);

-- Later edits are kept, never applied to the replay of version 1.
CREATE TABLE psr_call_edit (
  edit_id                 INTEGER PRIMARY KEY AUTOINCREMENT,
  call_id                 INTEGER NOT NULL REFERENCES psr_call(call_id),
  source_edited_at_utc    TEXT NOT NULL,
  edited_text             TEXT NOT NULL CHECK (length(edited_text) <= 300),
  changed_fields          TEXT NOT NULL               -- JSON list, e.g. ["horizon_sec"]
);

-- Raw mention stream (synthetic in fixtures). Reposts point at their original; accounts carry a cluster.
CREATE TABLE psr_mention (
  mention_id              INTEGER PRIMARY KEY,
  instrument              TEXT NOT NULL,
  account                 TEXT NOT NULL,
  source_cluster          TEXT NOT NULL,
  mentioned_at_utc        TEXT NOT NULL CHECK (mentioned_at_utc LIKE '____-__-__T__:__:__%Z'),
  repost_of               INTEGER REFERENCES psr_mention(mention_id)
);
CREATE INDEX psr_mention_inst_ts ON psr_mention(instrument, mentioned_at_utc);

-- Frozen replay inputs. Written once; the sha256 is over the canonical JSON. No update, no delete.
CREATE TABLE psr_replay_input (
  input_id                INTEGER PRIMARY KEY AUTOINCREMENT,
  call_id                 INTEGER NOT NULL UNIQUE REFERENCES psr_call(call_id),
  inputs_json             TEXT NOT NULL,
  inputs_sha256           TEXT NOT NULL UNIQUE CHECK (length(inputs_sha256) = 64),
  frozen_at_utc           TEXT NOT NULL
);
CREATE TRIGGER psr_replay_input_no_update BEFORE UPDATE ON psr_replay_input BEGIN SELECT RAISE(ABORT, 'replay inputs are immutable'); END;
CREATE TRIGGER psr_replay_input_no_delete BEFORE DELETE ON psr_replay_input BEGIN SELECT RAISE(ABORT, 'replay inputs are immutable'); END;

-- Paper replay outcome, bound to the exact frozen inputs.
CREATE TABLE psr_replay_result (
  inputs_sha256           TEXT PRIMARY KEY REFERENCES psr_replay_input(inputs_sha256),
  outcome                 TEXT NOT NULL CHECK (outcome IN ('RESOLVED','NO_FILL','UNRESOLVED_DATA_GAP','NOT_ELIGIBLE')),
  fill_at_utc TEXT, fill_price REAL, exit_at_utc TEXT, exit_price REAL, exit_reason TEXT,
  net_return              REAL,                       -- after costs, fraction
  bench_net_return        REAL,                       -- matched benchmark after the same costs
  excess_return           REAL,                       -- net_return - bench_net_return
  detail                  TEXT NOT NULL DEFAULT '{}'
);
CREATE TRIGGER psr_replay_result_no_update BEFORE UPDATE ON psr_replay_result BEGIN SELECT RAISE(ABORT, 'replay results are append-only'); END;
