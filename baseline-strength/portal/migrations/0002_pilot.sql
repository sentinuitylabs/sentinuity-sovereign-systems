CREATE TABLE mfa (user_id TEXT PRIMARY KEY REFERENCES users(id), secret TEXT NOT NULL, enabled_at TEXT, last_step INTEGER NOT NULL DEFAULT 0);
CREATE TABLE mfa_recovery (hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), used_at INTEGER);
CREATE TABLE mfa_sessions (hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), at INTEGER NOT NULL);
CREATE TABLE reviews (id TEXT PRIMARY KEY, client_id TEXT NOT NULL REFERENCES users(id), stage TEXT NOT NULL, data TEXT NOT NULL, by_id TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE video_consents (id TEXT PRIMARY KEY, client_id TEXT NOT NULL REFERENCES users(id), version TEXT NOT NULL, agreed INTEGER NOT NULL, at TEXT NOT NULL);
CREATE TABLE videos (id TEXT PRIMARY KEY, client_id TEXT NOT NULL REFERENCES users(id), exercise_id TEXT NOT NULL, type TEXT NOT NULL, size INTEGER NOT NULL, note TEXT, feedback TEXT, expires INTEGER NOT NULL, at TEXT NOT NULL);
CREATE TABLE deletion_requests (id TEXT PRIMARY KEY, client_id TEXT NOT NULL REFERENCES users(id), at TEXT NOT NULL, closed_at TEXT);
CREATE INDEX i_rev ON reviews(client_id); CREATE INDEX i_vid ON videos(client_id); CREATE INDEX i_vcon ON video_consents(client_id);
